"""OPTIONAL: Google Places (New) Text Search, for real ratings and price levels.

Off by default. Google requires a billing account, so this module is built to
stay inside Google's free monthly allowance:

  * It only runs if DINNER_AGENT_ENABLE_GOOGLE=1 and GOOGLE_PLACES_API_KEY are set.
  * ONE request per search (all cuisines in one query, max 20 results).
  * A local ledger refuses requests past a daily cap (default 25) and a monthly
    cap (default 900). The ledger stores counts only, never Google content.
  * Results are cached in memory for this run only. Google's terms limit
    storing Places content, so nothing from Google is written to disk.
  * A minimal field mask: no contact, review or "atmosphere" fields.

This local cap is a second line of defense. The first is a hard daily quota
you set in Google Cloud Console (see docs/google_places_setup.md). Budget
alerts there only email you; they don't stop charges.
"""

from __future__ import annotations

import datetime as dt
import json
import os
from pathlib import Path

from ..models import WEEKDAYS, Restaurant
from ..scoring import adjusted_score
from .hours import Intervals, availability_from_intervals
from .http import Fetch, fetch_json

SEARCH_URL = "https://places.googleapis.com/v1/places:searchText"
FIELD_MASK = ",".join(
    [
        "places.id",
        "places.displayName",
        "places.formattedAddress",
        "places.rating",
        "places.userRatingCount",
        "places.priceLevel",
        "places.regularOpeningHours",
        "places.primaryType",
        "places.types",
        "places.googleMapsUri",
    ]
)
PRICE_LEVELS = {
    "PRICE_LEVEL_FREE": 1,
    "PRICE_LEVEL_INEXPENSIVE": 1,
    "PRICE_LEVEL_MODERATE": 2,
    "PRICE_LEVEL_EXPENSIVE": 3,
    "PRICE_LEVEL_VERY_EXPENSIVE": 4,
}
DEFAULT_DAILY_CAP = 25
DEFAULT_MONTHLY_CAP = 900
LEDGER_PATH = Path(os.environ.get("DINNER_AGENT_HOME", Path.home() / ".dinner-agent")) / "google_usage.json"

_cache: dict[str, list[Restaurant]] = {}


class GoogleDisabled(RuntimeError):
    pass


class CapReached(RuntimeError):
    pass


# ---------------------------------------------------------------- guards

def require_enabled() -> str:
    if os.environ.get("DINNER_AGENT_ENABLE_GOOGLE") != "1":
        raise GoogleDisabled(
            "Google Places is off. Set DINNER_AGENT_ENABLE_GOOGLE=1 only after setting a hard "
            "daily quota in Google Cloud (docs/google_places_setup.md)."
        )
    key = os.environ.get("GOOGLE_PLACES_API_KEY", "").strip()
    if not key:
        raise GoogleDisabled("GOOGLE_PLACES_API_KEY is not set.")
    return key


class Ledger:
    """Counts requests per day and month in a small local JSON file."""

    def __init__(self, path: Path = LEDGER_PATH, daily_cap: int | None = None, monthly_cap: int | None = None):
        self.path = Path(path)
        # The environment can lower the caps but never raise them above the defaults.
        self.daily_cap = daily_cap or min(int(os.environ.get("GOOGLE_DAILY_CAP", DEFAULT_DAILY_CAP)), DEFAULT_DAILY_CAP)
        self.monthly_cap = monthly_cap or min(
            int(os.environ.get("GOOGLE_MONTHLY_CAP", DEFAULT_MONTHLY_CAP)), DEFAULT_MONTHLY_CAP
        )

    def _read(self) -> dict[str, int]:
        try:
            return json.loads(self.path.read_text())
        except (FileNotFoundError, json.JSONDecodeError):
            return {}

    def reserve(self, today: dt.date | None = None) -> None:
        """Count one request, or raise CapReached before anything is sent."""
        today = today or dt.date.today()
        counts = self._read()
        day_key, month_key = today.isoformat(), today.strftime("%Y-%m")
        day_used = counts.get(day_key, 0)
        month_used = sum(v for k, v in counts.items() if k.startswith(month_key))
        if day_used >= self.daily_cap:
            raise CapReached(f"Daily Google cap reached ({self.daily_cap}). Use OpenStreetMap or try tomorrow.")
        if month_used >= self.monthly_cap:
            raise CapReached(f"Monthly Google cap reached ({self.monthly_cap}). Use OpenStreetMap.")
        counts[day_key] = day_used + 1
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(counts, indent=1))


# ---------------------------------------------------------------- parsing

def _intervals(hours: dict | None) -> Intervals | None:
    if not hours or not hours.get("periods"):
        return None
    iv: Intervals = {}
    for p in hours["periods"]:
        o = p.get("open")
        if not o:
            continue
        day = WEEKDAYS[(o["day"] + 6) % 7]  # Google: 0 = Sunday
        start = o.get("hour", 0) * 60 + o.get("minute", 0)
        c = p.get("close")
        if c is None:  # open 24 hours
            return {d: [(0, 24 * 60)] for d in WEEKDAYS}
        end = c.get("hour", 0) * 60 + c.get("minute", 0)
        if c["day"] != o["day"] or end <= start:
            end += 24 * 60
        iv.setdefault(day, []).append((start, end))
    return iv


def _cuisines(place: dict) -> tuple[str, ...]:
    types = [place.get("primaryType", "")] + place.get("types", [])
    out: list[str] = []
    for t in types:
        if t and t.endswith("_restaurant") and t != "restaurant":
            name = t[: -len("_restaurant")].replace("_", " ").title()
            if name not in out:
                out.append(name)
    return tuple(out)


def place_to_restaurant(place: dict) -> Restaurant:
    rating = place.get("rating")
    count = place.get("userRatingCount")
    return Restaurant(
        id=f"google-{place['id']}",
        name=place.get("displayName", {}).get("text", "Unnamed"),
        cuisines=_cuisines(place),
        address=place.get("formattedAddress", "Address not listed"),
        availability=availability_from_intervals(_intervals(place.get("regularOpeningHours"))),
        rating=rating,
        review_count=count,
        adjusted_score=adjusted_score(rating, count) if rating is not None and count else None,
        price_tier=PRICE_LEVELS.get(place.get("priceLevel", "")),
        source="google",
        url=place.get("googleMapsUri"),
        availability_simulated=True,
    )


# ---------------------------------------------------------------- search

def load(
    area: str,
    cuisines: tuple[str, ...],
    *,
    fetch: Fetch = fetch_json,
    ledger: Ledger | None = None,
) -> list[Restaurant]:
    key = require_enabled()
    query = f"{' or '.join(cuisines)} restaurants in {area}"
    if query in _cache:
        return _cache[query]
    (ledger or Ledger()).reserve()
    body = json.dumps({"textQuery": query, "includedType": "restaurant", "pageSize": 20}).encode()
    data = fetch(
        SEARCH_URL,
        data=body,
        headers={
            "Content-Type": "application/json",
            "X-Goog-Api-Key": key,
            "X-Goog-FieldMask": FIELD_MASK,
        },
    )
    result = [place_to_restaurant(p) for p in data.get("places", [])]
    _cache[query] = result
    return result
