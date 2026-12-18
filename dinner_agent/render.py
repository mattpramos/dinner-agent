"""Turn search results into the v7 list format (text for people, dicts for the model)."""

from __future__ import annotations

from .models import ScoredRestaurant, SearchResult
from .scoring import TIER_LABELS, budget_tier, fmt_date, fmt_time

PROVISIONAL = (
    "Scores are provisional (weights, rating source and confidence level need a decision). "
    "Nothing is booked. To approve a booking, name the restaurant and time, e.g. 'Book #2 at 6:00 pm'."
)
REASON_LABELS = {"availability": "no availability near that time", "party_size": "party over the online booking limit"}


def deposit_line(s: ScoredRestaurant, party: int) -> str:
    d = s.restaurant.deposit_pp
    if not d:
        return "Deposit: none"
    return (
        f"Deposit: ${d:g} per person x {party} = ${d * party:,.2f} "
        "(cancellation policy: needs a decision, not in the sample file)"
    )


def times_line(s: ScoredRestaurant, result: SearchResult) -> str:
    req = result.request
    if not s.nearby_slots:
        return f"Times on {req.weekday.title()}: not listed"
    parts = [fmt_time(t) + (" ✓" if t == req.time else "") for t in s.nearby_slots]
    line = f"Times on {req.weekday.title()}: {', '.join(parts)}"
    if not s.exact_time_available:
        line += f" ({fmt_time(req.time)} not available)"
    return line


def scored_to_dict(rank: int, s: ScoredRestaurant, result: SearchResult) -> dict:
    r = s.restaurant
    return {
        "rank": rank,
        "id": r.id,
        "name": r.name,
        "cuisine": "/".join(r.cuisines) or "unknown",
        "rating": r.rating,
        "review_count": r.review_count,
        "adjusted_score": r.adjusted_score,
        "compatibility": s.compatibility,
        "effective_tier": TIER_LABELS.get(s.effective_tier, "unknown"),
        "address": r.address,
        "url": r.url,
        "fit_notes": s.fit_notes,
        "deposit": deposit_line(s, result.request.party_size),
        "times": times_line(s, result),
        "listed_times_within_60_min": [t.strftime("%H:%M") for t in s.nearby_slots],
        "warnings": s.warnings,
        "source": r.source,
    }


def result_to_dict(result: SearchResult, start: int = 0, count: int = 5) -> dict:
    req = result.request
    page = result.ranked[start : start + count]
    return {
        "request": {
            "party_size": req.party_size,
            "date": fmt_date(req.date),
            "weekday": req.weekday,
            "time": fmt_time(req.time),
            "cuisines": list(req.cuisines),
            "budget_per_person": req.budget_pp,
            "budget_tier": TIER_LABELS[budget_tier(req.budget_pp)],
            "dietary": list(req.dietary) or ["none"],
        },
        "total_passing": len(result.ranked),
        "showing": f"{start + 1}-{start + len(page)}" if page else "none",
        "results": [scored_to_dict(start + i + 1, s, result) for i, s in enumerate(page)],
        "excluded": [{"name": e.restaurant.name, "reason": e.reason, "detail": e.detail} for e in result.excluded],
        "main_exclusion_reason": REASON_LABELS.get(result.main_exclusion_reason or "", None),
        "footer": PROVISIONAL,
    }


def result_to_text(result: SearchResult, start: int = 0, count: int = 5) -> str:
    req = result.request
    if not result.ranked:
        why = REASON_LABELS.get(result.main_exclusion_reason or "", "no restaurants found")
        return (
            f"No restaurant passed the requirements for {fmt_date(req.date)} at {fmt_time(req.time)} "
            f"(party of {req.party_size}). Most were removed by: {why}. "
            "Want to change the day, time or party size?"
        )
    lines: list[str] = []
    for i, s in enumerate(result.ranked[start : start + count], start + 1):
        r = s.restaurant
        rating = f"{r.rating} ({r.review_count} reviews, adjusted {r.adjusted_score})" if r.rating else "no rating"
        lines += [
            f"{i}. {r.name} - {'/'.join(r.cuisines) or 'cuisine unknown'} - {rating}",
            f"   Compatibility {s.compatibility:.3f} | {TIER_LABELS.get(s.effective_tier, 'price unknown')} | {r.address}",
            f"   Fit: {'; '.join(s.fit_notes)}",
            f"   {deposit_line(s, req.party_size)}",
            f"   {times_line(s, result)}",
        ]
        lines += [f"   ⚠ {w}" for w in s.warnings]
        if r.url:
            lines.append(f"   {r.url}")
        lines.append("")
    lines.append(PROVISIONAL)
    return "\n".join(lines)
