"""Live sources are tested with recorded-style fake responses. No network, no keys, no cost."""

import datetime as dt
import json

import pytest

from dinner_agent.models import AvailStatus
from dinner_agent.sources import google_places, osm
from dinner_agent.sources.hours import parse_osm_opening_hours, slots_for_day

# ---------------------------------------------------------------- opening hours


def test_osm_common_formats():
    iv = parse_osm_opening_hours("Mo-Fr 11:00-14:00,17:00-22:00; Sa,Su 12:00-23:00; Tu off")
    assert iv["mon"] == [(660, 840), (1020, 1320)]
    assert iv["tue"] == []
    assert iv["sun"] == [(720, 1380)]


def test_osm_past_midnight_and_247():
    assert parse_osm_opening_hours("Fr 18:00-02:00")["fri"] == [(1080, 1560)]
    assert parse_osm_opening_hours("24/7")["wed"] == [(0, 1440)]


@pytest.mark.parametrize("value", [None, "", "Jan-Mar Mo 10:00-12:00", "sunrise-sunset", '"call ahead"'])
def test_osm_unparseable_is_unknown(value):
    assert parse_osm_opening_hours(value) is None


# Real values seen in a live Overpass response for Hyde Park, Chicago (Dec 2026).
def test_osm_comma_separated_rules():
    iv = parse_osm_opening_hours("Tu-We 07:00-14:30, Th-Sa 07:00-21:00, Su 07:00-14:30")
    assert iv["wed"] == [(420, 870)] and iv["fri"] == [(420, 1260)] and "mon" not in iv


def test_osm_day_list_comma_is_not_a_rule_break():
    iv = parse_osm_opening_hours("Su-Mo,We-Th 17:00-21:00; Fr-Sa 17:00-22:00")
    assert iv["mon"] == [(1020, 1260)] and iv["thu"] == [(1020, 1260)] and "tue" not in iv


def test_osm_public_holiday_in_day_list_is_ignored():
    assert parse_osm_opening_hours("Mo-Su,PH 07:00-22:00")["fri"] == [(420, 1320)]
    assert parse_osm_opening_hours("PH off") is None


def test_osm_closed_and_midnight_close():
    assert parse_osm_opening_hours("closed")["fri"] == []
    assert parse_osm_opening_hours("Mo-Su 10:30-00:00")["sat"] == [(630, 1440)]


def test_slots_leave_room_for_meal():
    day = slots_for_day([(17 * 60, 22 * 60)])
    assert day.slots[0] == dt.time(17, 0) and day.slots[-1] == dt.time(20, 30)


def test_short_shift_is_full_not_closed():
    assert slots_for_day([(11 * 60, 12 * 60)]).status is AvailStatus.FULL
    assert slots_for_day([]).status is AvailStatus.CLOSED


# ---------------------------------------------------------------- OpenStreetMap


def fake_osm_fetch(url, params=None, data=None, headers=None, **kwargs):
    if "nominatim" in url:
        return [{"lat": "41.79", "lon": "-87.59", "display_name": "Hyde Park, Chicago"}]
    assert "around:1500,41.79,-87.59" in data["data"]
    return {
        "elements": [
            {
                "type": "node",
                "id": 1,
                "tags": {
                    "name": "Test Trattoria",
                    "cuisine": "italian;pizza",
                    "opening_hours": "Mo-Su 17:00-22:00",
                    "addr:housenumber": "5",
                    "addr:street": "Main St",
                    "diet:vegetarian": "yes",
                },
            },
            {"type": "way", "id": 2, "tags": {"name": "Mystery Spot"}},
            {"type": "node", "id": 3, "tags": {"amenity": "restaurant"}},  # no name: skipped
        ]
    }


def test_osm_mapping():
    rs = osm.load("Hyde Park, Chicago", fetch=fake_osm_fetch)
    assert [r.name for r in rs] == ["Test Trattoria", "Mystery Spot"]
    t = rs[0]
    assert t.cuisines == ("Italian", "Pizza")
    assert t.address == "5 Main St"
    assert t.dietary_tags == ("vegetarian",)
    assert t.rating is None and t.price_tier is None
    assert t.availability_simulated and dt.time(19, 0) in t.day("fri").slots
    assert rs[1].day("fri").status is AvailStatus.UNKNOWN


def test_osm_area_not_found():
    with pytest.raises(osm.AreaNotFound):
        osm.geocode("nowhere", fetch=lambda *a, **k: [])


# ---------------------------------------------------------------- Google (opt-in)

PLACE = {
    "id": "abc",
    "displayName": {"text": "Real Thai"},
    "formattedAddress": "1 Real Rd, Chicago",
    "rating": 4.5,
    "userRatingCount": 400,
    "priceLevel": "PRICE_LEVEL_MODERATE",
    "primaryType": "thai_restaurant",
    "types": ["thai_restaurant", "restaurant"],
    "regularOpeningHours": {
        "periods": [{"open": {"day": 5, "hour": 17, "minute": 0}, "close": {"day": 5, "hour": 22, "minute": 0}}]
    },
}


@pytest.fixture
def google_env(monkeypatch, tmp_path):
    monkeypatch.setenv("DINNER_AGENT_ENABLE_GOOGLE", "1")
    monkeypatch.setenv("GOOGLE_PLACES_API_KEY", "test-key")
    google_places._cache.clear()
    return google_places.Ledger(tmp_path / "usage.json", daily_cap=2, monthly_cap=3)


def test_google_off_by_default(monkeypatch):
    monkeypatch.delenv("DINNER_AGENT_ENABLE_GOOGLE", raising=False)
    with pytest.raises(google_places.GoogleDisabled):
        google_places.load("Chicago", ("Thai",), fetch=lambda *a, **k: pytest.fail("must not call"))


def test_google_mapping_and_single_request(google_env):
    calls = []

    def fetch(url, data=None, headers=None, **_):
        calls.append(json.loads(data))
        assert headers["X-Goog-FieldMask"] == google_places.FIELD_MASK
        return {"places": [PLACE]}

    rs = google_places.load("Hyde Park, Chicago", ("Italian", "Thai"), fetch=fetch, ledger=google_env)
    assert calls == [{"textQuery": "Italian or Thai restaurants in Hyde Park, Chicago", "includedType": "restaurant", "pageSize": 20}]
    r = rs[0]
    assert (r.name, r.cuisines, r.price_tier) == ("Real Thai", ("Thai",), 2)
    assert r.adjusted_score == pytest.approx(4.402)
    assert dt.time(20, 30) in r.day("fri").slots and r.day("sat").status is AvailStatus.CLOSED

    google_places.load("Hyde Park, Chicago", ("Italian", "Thai"), fetch=fetch, ledger=google_env)
    assert len(calls) == 1  # second identical search served from memory


def test_google_field_mask_has_no_pricier_fields():
    for risky in ("reviews", "nationalPhoneNumber", "websiteUri", "serves", "photos"):
        assert risky not in google_places.FIELD_MASK


def test_google_daily_cap_blocks_before_sending(google_env):
    today = dt.date(2027, 1, 15)
    google_env.reserve(today)
    google_env.reserve(today)
    with pytest.raises(google_places.CapReached, match="Daily"):
        google_env.reserve(today)


def test_google_monthly_cap(google_env):
    google_env.reserve(dt.date(2027, 1, 1))
    google_env.reserve(dt.date(2027, 1, 2))
    google_env.reserve(dt.date(2027, 1, 3))
    with pytest.raises(google_places.CapReached, match="Monthly"):
        google_env.reserve(dt.date(2027, 1, 4))


def test_google_env_can_lower_but_not_raise_caps(monkeypatch, tmp_path):
    monkeypatch.setenv("GOOGLE_DAILY_CAP", "1000")
    monkeypatch.setenv("GOOGLE_MONTHLY_CAP", "99999")
    led = google_places.Ledger(tmp_path / "u.json")
    assert (led.daily_cap, led.monthly_cap) == (25, 900)
    monkeypatch.setenv("GOOGLE_DAILY_CAP", "5")
    assert google_places.Ledger(tmp_path / "u.json").daily_cap == 5


def _http_error(code):
    import urllib.error

    return urllib.error.HTTPError("https://x", code, "err", {}, None)


def test_overpass_falls_back_to_next_server():
    tried = []

    def fetch(url, **k):
        tried.append(url)
        if len(tried) == 1:
            raise _http_error(502)
        if len(tried) == 2:
            return {"elements": [], "remark": "runtime error: Query timed out"}
        return {"elements": [{"type": "node", "id": 1, "tags": {"name": "Ok"}}]}

    data = osm.fetch_overpass("q", fetch, urls=("https://a/api", "https://b/api", "https://c/api"))
    assert data["elements"][0]["tags"]["name"] == "Ok" and len(tried) == 3


def test_overpass_all_busy_gives_clear_error():
    def fetch(url, **k):
        raise _http_error(504)

    with pytest.raises(osm.OSMUnavailable, match="busy"):
        osm.fetch_overpass("q", fetch, urls=("https://a/api", "https://b/api"))


def test_overpass_does_not_retry_bad_requests():
    calls = []

    def fetch(url, **k):
        calls.append(url)
        raise _http_error(400)

    with pytest.raises(Exception):
        osm.fetch_overpass("q", fetch, urls=("https://a/api", "https://b/api"))
    assert len(calls) == 1


def test_geocode_retries_once():
    calls = []

    def fetch(url, **k):
        calls.append(url)
        if len(calls) == 1:
            raise _http_error(502)
        return [{"lat": "1", "lon": "2", "display_name": "X"}]

    assert osm.geocode("x", fetch, retry_wait=0)[:2] == (1.0, 2.0)
