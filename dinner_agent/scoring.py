"""The v7 search rules: two hard requirements, then a compatibility score.

Preferences (cuisine, price, dietary, rating) are SOFT: they change a
restaurant's score but never remove it. Only availability near the requested
time and the online party-size limit are pass/fail.

Every constant below is provisional ("needs a decision") and lives here so the
team can tune it in one place.
"""

from __future__ import annotations

import datetime as dt
import math
import re

from .models import (
    AvailStatus,
    Exclusion,
    Restaurant,
    ScoredRestaurant,
    SearchRequest,
    SearchResult,
)

WEIGHTS = {"cuisine": 0.30, "price": 0.25, "reliability": 0.20, "time": 0.15, "dietary": 0.10}
WINDOW_MINUTES = 60
PRICE_STEP_UNDER = 0.2  # penalty per tier below budget
PRICE_STEP_OVER = 0.4  # penalty per tier above budget
Z_95 = 1.96
RATING_SPREAD = 1.0  # assumed std. dev. of star ratings
NEUTRAL = 0.5  # used when a live source has no data for a component

TIER_LABELS = {1: "$", 2: "$$", 3: "$$$", 4: "$$$$"}
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")


class InvalidRequest(ValueError):
    pass


# ---------------------------------------------------------------- helpers

def budget_tier(amount: float) -> int:
    """$ <= $10, $$ $11-30, $$$ $31-60, $$$$ > $60."""
    if amount <= 10:
        return 1
    if amount <= 30:
        return 2
    if amount <= 60:
        return 3
    return 4


def effective_tier(r: Restaurant) -> int | None:
    """Any restaurant that takes a deposit counts as $$$$."""
    if r.deposit_pp:
        return 4
    return r.price_tier


def adjusted_score(rating: float, review_count: int) -> float:
    """Lower bound of a 95% confidence interval on the rating."""
    if review_count <= 0:
        return 0.0
    return round(rating - Z_95 * (RATING_SPREAD / math.sqrt(review_count)), 3)


def _minutes(t: dt.time) -> int:
    return t.hour * 60 + t.minute


def fmt_time(t: dt.time) -> str:
    h = t.hour % 12 or 12
    return f"{h}:{t.minute:02d} {'am' if t.hour < 12 else 'pm'}"


def fmt_date(d: dt.date) -> str:
    return f"{d:%a %b} {d.day}, {d.year}"


def validate_request(req: SearchRequest, today: dt.date) -> None:
    if req.party_size < 1:
        raise InvalidRequest("Party size must be at least 1.")
    if req.date < today:
        raise InvalidRequest(f"{req.date.isoformat()} is in the past. Pick a future date.")
    if req.budget_pp <= 0:
        raise InvalidRequest("Budget per person must be a dollar amount above $0.")
    if not req.cuisines:
        raise InvalidRequest("List at least one cuisine.")


def valid_email(addr: str) -> bool:
    return bool(EMAIL_RE.match(addr.strip()))


# ---------------------------------------------------------------- scoring parts

def cuisine_score(r: Restaurant, req: SearchRequest) -> float:
    wanted = {c.strip().lower() for c in req.cuisines}
    have = {c.strip().lower() for c in r.cuisines}
    return 1.0 if wanted & have else 0.0


def price_score(r: Restaurant, req: SearchRequest) -> float:
    eff = effective_tier(r)
    if eff is None:
        return NEUTRAL
    diff = eff - budget_tier(req.budget_pp)
    if diff == 0:
        return 1.0
    step = PRICE_STEP_UNDER if diff < 0 else PRICE_STEP_OVER
    return max(0.0, 1.0 - step * abs(diff))


def reliability_score(r: Restaurant) -> float:
    if r.adjusted_score is None:
        return NEUTRAL
    return max(0.0, min(1.0, r.adjusted_score / 5))


def time_score(r: Restaurant, req: SearchRequest) -> float:
    day = r.day(req.weekday)
    if day.status is AvailStatus.UNKNOWN:
        return NEUTRAL
    target = _minutes(req.time)
    nearest = min(abs(_minutes(s) - target) for s in day.slots)
    return 1.0 - 0.5 * (nearest / 60)


def dietary_score(r: Restaurant, req: SearchRequest) -> float:
    needs = [d.strip().lower() for d in req.dietary if d.strip()]
    if not needs:
        return 1.0
    tags = {t.lower() for t in r.dietary_tags}
    return sum(1 for n in needs if n in tags) / len(needs)


# ---------------------------------------------------------------- hard requirements

def nearby_slots(r: Restaurant, req: SearchRequest) -> tuple[dt.time, ...]:
    day = r.day(req.weekday)
    target = _minutes(req.time)
    return tuple(s for s in day.slots if abs(_minutes(s) - target) <= WINDOW_MINUTES)


def check_hard_requirements(r: Restaurant, req: SearchRequest) -> Exclusion | None:
    day = r.day(req.weekday)
    if day.status is AvailStatus.CLOSED:
        return Exclusion(r, "availability", f"closed on {req.weekday.title()}")
    if day.status is AvailStatus.FULL:
        return Exclusion(r, "availability", f"fully booked on {req.weekday.title()}")
    if day.status is AvailStatus.SLOTS and not nearby_slots(r, req):
        return Exclusion(
            r, "availability", f"no start time within {WINDOW_MINUTES} min of {fmt_time(req.time)}"
        )
    if r.online_max is not None and req.party_size > r.online_max:
        return Exclusion(
            r, "party_size", f"online booking takes up to {r.online_max}, party is {req.party_size}"
        )
    return None


# ---------------------------------------------------------------- notes

def _fit_notes(r: Restaurant, req: SearchRequest) -> list[str]:
    notes: list[str] = []
    if cuisine_score(r, req):
        notes.append(f"Cuisine matches ({'/'.join(r.cuisines)})")
    else:
        notes.append(f"{'/'.join(r.cuisines) or 'Cuisine unknown'}, not {' or '.join(req.cuisines)}")

    eff, want = effective_tier(r), budget_tier(req.budget_pp)
    if eff is None:
        notes.append("Price not listed by source")
    elif eff == want:
        notes.append(f"On budget ({TIER_LABELS[eff]})")
    elif eff < want:
        notes.append(f"Under budget ({TIER_LABELS[eff]} vs {TIER_LABELS[want]})")
    else:
        why = " because of a deposit" if r.deposit_pp else ""
        notes.append(f"Over budget: {TIER_LABELS[eff]}{why}")

    tags = {t.lower() for t in r.dietary_tags}
    missing = [d for d in req.dietary if d.lower() not in tags]
    if missing:
        notes.append(f"Dietary not confirmed: {', '.join(missing)}")
    if r.adjusted_score is None:
        notes.append("No rating from source")
    return notes


def _warnings(r: Restaurant, req: SearchRequest) -> list[str]:
    w: list[str] = []
    if r.day(req.weekday).status is AvailStatus.UNKNOWN:
        w.append("Availability not listed, confirm before going.")
    elif r.availability_simulated:
        w.append("Times generated from opening hours, not a reservation system.")
    return w


# ---------------------------------------------------------------- search

def search(restaurants: list[Restaurant], req: SearchRequest) -> SearchResult:
    ranked: list[ScoredRestaurant] = []
    excluded: list[Exclusion] = []

    for r in restaurants:
        ex = check_hard_requirements(r, req)
        if ex:
            excluded.append(ex)
            continue
        comps = {
            "cuisine": cuisine_score(r, req),
            "price": price_score(r, req),
            "reliability": reliability_score(r),
            "time": time_score(r, req),
            "dietary": dietary_score(r, req),
        }
        compat = round(sum(WEIGHTS[k] * v for k, v in comps.items()), 3)
        near = nearby_slots(r, req)
        ranked.append(
            ScoredRestaurant(
                restaurant=r,
                compatibility=compat,
                components=comps,
                nearby_slots=near,
                exact_time_available=req.time in near,
                effective_tier=effective_tier(r),
                fit_notes=_fit_notes(r, req),
                warnings=_warnings(r, req),
            )
        )

    ranked.sort(key=lambda s: (-s.compatibility, -(s.restaurant.review_count or 0), s.restaurant.name))
    return SearchResult(request=req, ranked=ranked, excluded=excluded)


def explain(result: SearchResult, name: str) -> str:
    """Answer 'why isn't X listed?' for one restaurant."""
    key = name.strip().lower()
    for i, s in enumerate(result.ranked, 1):
        if s.restaurant.name.lower() == key:
            return f"{s.restaurant.name} passed both requirements and ranks #{i} (score {s.compatibility:.3f})."
    for e in result.excluded:
        if e.restaurant.name.lower() == key:
            return f"{e.restaurant.name} failed a hard requirement: {e.detail}."
    return f"No restaurant named '{name}' in this search."
