import datetime as dt

import pytest

from conftest import SATURDAY, TODAY, make_request
from dinner_agent import scoring
from dinner_agent.models import AvailStatus, DayAvailability, Restaurant


def names(result):
    return [s.restaurant.name for s in result.ranked]


def by_name(result, name):
    return next(s for s in result.ranked if s.restaurant.name == name)


# ---------------------------------------------------------------- helpers

@pytest.mark.parametrize("amount,tier", [(10, 1), (10.5, 2), (30, 2), (31, 3), (60, 3), (61, 4)])
def test_budget_tiers(amount, tier):
    assert scoring.budget_tier(amount) == tier


def test_adjusted_score_matches_sample_column():
    # Trattoria Aurelia: 4.6 stars, 812 reviews -> 4.531 in the CSV
    assert scoring.adjusted_score(4.6, 812) == 4.531


# ---------------------------------------------------------------- base scenario

def test_s1_top_five_order(restaurants):
    result = scoring.search(restaurants, make_request())
    assert names(result)[:5] == [
        "Golden Orchid Thai",
        "Osteria Millbrook",
        "Thai Hearth Kitchen",
        "Nonna Brambley",
        "Casa Lumina Pasta Bar",
    ]


def test_s1_top_score_by_hand(restaurants):
    # 0.30*1 + 0.25*1 + 0.20*(4.734/5) + 0.15*1 + 0.10*1 = 0.98936 -> 0.989
    assert by_name(scoring.search(restaurants, make_request()), "Golden Orchid Thai").compatibility == 0.989


def test_tie_broken_by_review_count(restaurants):
    result = scoring.search(restaurants, make_request())
    nonna, casa = by_name(result, "Nonna Brambley"), by_name(result, "Casa Lumina Pasta Bar")
    assert nonna.compatibility == casa.compatibility == 0.972
    assert names(result).index("Nonna Brambley") < names(result).index("Casa Lumina Pasta Bar")


def test_time_score_uses_nearest_slot(restaurants):
    # Trattoria Aurelia has 6:15 and 7:45 on Friday: 45 min away -> 1 - 0.5*0.75
    s = by_name(scoring.search(restaurants, make_request()), "Trattoria Aurelia")
    assert s.components["time"] == pytest.approx(0.625)
    assert not s.exact_time_available
    assert s.compatibility == 0.925


# ---------------------------------------------------------------- soft preferences never remove

def test_other_cuisines_still_listed_but_flagged(restaurants):
    result = scoring.search(restaurants, make_request())
    grill = by_name(result, "The Corner Grill")
    assert grill.components["cuisine"] == 0
    assert any("not Italian or Thai" in n for n in grill.fit_notes)


def test_deposit_counts_as_top_tier_and_is_flagged(restaurants):
    s = by_name(scoring.search(restaurants, make_request()), "Harborlight Osteria")
    assert s.effective_tier == 4
    assert s.components["price"] == pytest.approx(0.2)  # two tiers over: 1 - 0.4*2
    assert "Over budget: $$$$ because of a deposit" in s.fit_notes


def test_under_budget_costs_less_than_over(restaurants):
    result = scoring.search(restaurants, make_request())
    assert by_name(result, "Thai Quick Bites").components["price"] == pytest.approx(0.8)  # $ vs $$
    assert by_name(result, "Oakmont Supper Club").components["price"] == pytest.approx(0.2)  # $$$$ vs $$


def test_no_rating_floor(restaurants):
    result = scoring.search(restaurants, make_request())
    assert "[Synthetic] Low-Count Thai" in names(result)


def test_dietary_is_a_share_not_a_filter(restaurants):
    result = scoring.search(restaurants, make_request(dietary=("vegan", "gluten-free")))
    assert by_name(result, "Siam Meadow").components["dietary"] == 1.0
    assert by_name(result, "Thai Hearth Kitchen").components["dietary"] == 0.5
    golden = by_name(result, "Golden Orchid Thai")
    assert golden.components["dietary"] == 0.0
    assert any("Dietary not confirmed" in n for n in golden.fit_notes)


# ---------------------------------------------------------------- hard requirements

def test_closed_day_excluded(restaurants):
    result = scoring.search(restaurants, make_request())
    assert "Piccolo Rosa" not in names(result)
    assert any(e.restaurant.name == "Piccolo Rosa" and e.reason == "availability" for e in result.excluded)


def test_fully_booked_day_excluded(restaurants):
    result = scoring.search(restaurants, make_request(date=SATURDAY))
    assert "Il Falcone Oro" not in names(result)


def test_party_over_online_limit_excluded(restaurants):
    result = scoring.search(restaurants, make_request())
    for n in ("Casa Mole Azul", "Basil & Ginger"):
        assert n not in names(result)
    assert "Basil & Ginger" in names(scoring.search(restaurants, make_request(party_size=4)))


def test_blank_availability_kept_with_warning(restaurants):
    s = by_name(scoring.search(restaurants, make_request()), "Lotus Garden Thai")
    assert s.components["time"] == 0.5
    assert "Availability not listed, confirm before going." in s.warnings


def _one_slot(t):
    days = {d: DayAvailability(AvailStatus.SLOTS, (t,)) for d in ("mon", "tue", "wed", "thu", "fri", "sat", "sun")}
    return Restaurant(id="X", name="Edge", cuisines=("Italian",), address="1 Test St", availability=days)


def test_window_includes_exactly_60_minutes():
    assert scoring.search([_one_slot(dt.time(20, 0))], make_request()).ranked
    assert not scoring.search([_one_slot(dt.time(20, 30))], make_request()).ranked


def test_nothing_passes_names_main_reason(restaurants):
    result = scoring.search(restaurants, make_request(time=dt.time(3, 0)))
    # v7 keeps blank availability at any hour (with a warning), so only it survives 3 am.
    assert names(result) == ["Lotus Garden Thai"]
    known = [r for r in restaurants if r.name != "Lotus Garden Thai"]
    result = scoring.search(known, make_request(time=dt.time(3, 0)))
    assert result.ranked == []
    assert result.main_exclusion_reason == "availability"


# ---------------------------------------------------------------- validation & explain

def test_past_date_rejected():
    with pytest.raises(scoring.InvalidRequest):
        scoring.validate_request(make_request(date=dt.date(2026, 12, 1)), TODAY)


@pytest.mark.parametrize("addr,ok", [("a@example.com", True), ("mramos@gmail", False), ("no at.com", False)])
def test_email_check(addr, ok):
    assert scoring.valid_email(addr) is ok


def test_explain(restaurants):
    result = scoring.search(restaurants, make_request())
    assert "ranks #1" in scoring.explain(result, "Golden Orchid Thai")
    assert "online booking takes up to 4" in scoring.explain(result, "Basil & Ginger")
