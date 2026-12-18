# PRD v4: Dinner Selection & Reservation Agent

AI Integration Program, Table 10 · Matches agent rules v7. Supersedes [PRD v3](archive/PRD_v3.md). Unsettled items are marked **OPEN**.

## 1. User and problem

**User:** the organizer, the only person who talks to the agent. They give one combined set of preferences for the group; invitees only receive a calendar invite.

**Problem:** finding somewhere to eat for a group is frustrating. Today the organizer searches review sites, a reservation site and their calendar alone, then sends everyone the details by hand.

## 2. Interaction

A natural-language chat that runs only when the organizer starts it. Nothing runs on a schedule. No memory between conversations.

## 3. Scope

**In:** group dine-in reservations.

**Out (v1):** pickup and delivery, travel time/mode/directions, contacting group members, booking rides, past searches, changing or cancelling a booking, splitting payment.

## 4. Steps

1. **Collect:** party size, date and time, cuisine(s), budget per person ($), invitee emails. Ask once about dietary or accessibility needs (optional). Live mode also needs an area. Reject "open now," vague budgets, past dates and invalid emails.
2. **Summary approval:** restate everything (including the budget tier and invite-count gap) and wait for an explicit yes. Any change means a new summary and a new yes.
3. **Search:**
   - *Hard requirements:* a bookable start time within 60 min of the request (CLOSED/FULL fail; blank passes with a warning), and party ≤ online limit.
   - *Compatibility:* `0.30 cuisine + 0.25 price + 0.20 reliability + 0.15 time + 0.10 dietary`, rounded to 3 decimals. Ties go to more reviews, then name A–Z.
4. **List:** top 5 with fit notes, deposit line, nearby times and warnings. "Show more" gives the next 5 from the same list.
5. **Book (simulated):** only after the organizer names one restaurant and a listed time. Deposits need a separate OK of the exact amount. A declined card is never retried. Confirmation `SIM-1001`, `SIM-1002`…
6. **Invite (simulated):** sent right after the booking, only to the Step 1 emails, with restaurant, address, date, time, party size and confirmation number.

## 5. Tiers

`$` ≤ $10 · `$$` $11–30 · `$$$` $31–60 · `$$$$` > $60. Any deposit counts as `$$$$`. A budget range uses its top.

## 6. Data

| Mode | Source | Notes |
|---|---|---|
| Sample | `data/sample_restaurants.csv` | 23 fictional rows with per-day availability |
| Live (default) | OpenStreetMap | Free. No ratings or prices (neutral 0.5, flagged). Times simulated from hours |
| Live (opt-in) | Google Places (New) | Ratings and prices. Capped to stay in the free allowance |

## 7. Success criteria

- Every automated test passes (`pytest`), including all guardrails.
- No booking, charge or invite happens without the matching organizer approval.
- Every listed option shows its deposit line and any preference mismatch.

## 8. OPEN

Weights and thresholds · production rating source · deposit cancellation policy · real availability source · real calendar invites.
