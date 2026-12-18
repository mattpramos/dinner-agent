# Design decisions

## How the rules evolved

| Version | Approach | Problem it solved / created |
|---|---|---|
| Task map | Beli rating, travel-time filter, pickup or reservation | Too many data sources with no public API (Beli, travel, delivery apps) |
| PRD v3 / prompt v3 | Five hard filters: cuisine, budget ceiling, open 90 min, dietary, adjusted score > 3.0 | Often returned 0–2 options; small budget or dietary changes emptied the list |
| Prompt v5–v6 | Per-day availability columns replaced Friday-only hours | Could test any weekday |
| **v7 (current)** | Two hard requirements; everything else is a weighted score | Never leaves the organizer empty-handed; every miss is shown, not hidden |

## Key choices

**Soft preferences instead of filters.** The organizer is better served by "Chinese, not Italian, but a perfect time and on budget" than by "no results." Every mismatch is written in the fit notes, so nothing is hidden.

**Over budget costs twice as much as under.** −0.4 per tier over vs −0.2 per tier under. Going over is the more common complaint.

**Deposits count as `$$$$`.** A deposit signals a pricier, higher-commitment meal, whatever the listed tier.

**Reliability = 95% lower bound.** `rating − 1.96 × (1.0 / √reviews)`. This penalizes thin review counts without a hard rating floor.

**Two separate approvals.** Approving the search summary doesn't approve a booking, and approving a booking doesn't approve a deposit. Each is a separate, explicit step.

**Deterministic engine, LLM front end.** The no-code Claude Project (v7 prompt) proved the flow. The Python version moves the rules into tested code so the model can't miscalculate a score or skip an approval.

**OpenStreetMap as the default live source.** It's free with no account, key or card, so there's zero billing risk. Google is opt-in behind several safeguards ([setup](google_places_setup.md)).

**Neutral 0.5 for missing data.** Live sources lack some fields (OSM has no rating or price). A neutral score neither rewards nor punishes the gap, and the fit notes flag it.

## Open questions ("needs a decision")

- Weights, price steps, 60-minute window and the 95% level are provisional.
- Rating source for production (Google is likely).
- Cancellation policy for deposits (not in the sample data).
- **Blank availability passes at any hour.** v7 keeps a restaurant with no availability data even at 3 am (with a warning). Consider falling back to opening hours.
- **No rating floor means weak ratings can rank well.** A synthetic 3.4★ / 8-review restaurant ranks #10 of 20 in the base scenario because reliability is only 20% of the score.
