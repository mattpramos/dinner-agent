# PRD v3: Dinner Selection & Reservation Agent

AI Integration Program, Table 10 · Oct 20, 2026 · Merges PRD_v2.md, PRD_v2.md.md, the task map, and team answers from Oct 20. Anything not settled is marked **OPEN**.

## 1. User and problem

**User:** the organizer, who is the only person who talks to the agent. The organizer gives one combined set of preferences for the whole group, and invitees only receive a calendar invite. **Problem (task map):** "Frustration for finding somewhere to eat." Today the organizer searches review sites, OpenTable and Calendar alone and sends everyone the details by hand.

## 2. How the organizer works with it

In a chat, in natural language. It runs only when the organizer starts a conversation, and nothing runs on a schedule.

## 3. Scope

**In:** group dine-in reservation.

**Out of scope for v1:** pickup and delivery · travel data (location, travel time and mode, travel filter, travel options; the task map has these in Steps 1, 2 and 5) · asking group members separately · booking rides · using past searches · changing or cancelling a booking · splitting payment.

## 4. Steps and decision rules

### Step 1. Collect

Keep asking until every required input is filled: party size, date and time, cuisine(s), price per person, and invitee emails. Ask about dietary or accessibility needs once; they're optional.

- "Open now" isn't accepted. Ask for a date and time instead.

- If the date is in the past, refuse it and ask for a future date.

- Restate a summary and wait for an explicit confirmation before searching.

### Step 2. Search

Search every cuisine listed. Keep a restaurant only if:

- it matches a cuisine,

- it fits the budget tier,

- it's open for 90 minutes from the requested time,

- it meets any dietary need, and

- its adjusted score is above 3.0.

**Tiers (confirmed):** $ is ≤$10, $$ is $11–30, $$$ is $31–60 and $$$$ is >$60. The budget is a ceiling, so a higher tier is never shown. A budget within $5 of a tier's lower bound also includes the tier below. **Any restaurant that requires a deposit, of any amount, counts as $$$$** (Oct 20).

**Missing hours:** show the restaurant, but flag it as "hours not listed, confirm before going." It is ranked normally.

**Adjusted score:** rating − 1.96 × (1.0 ÷ √review count), the lower bound of a 95% confidence interval. It assumes a spread of 1.0 star, so a rating backed by few reviews counts for less. Rank by this score. Beli is dropped.

### Step 3. Recommend

Show the top 3 with name, cuisine, rating, review count, tier, link, why each qualified, and any hours warning. If more than one cuisine was listed, include at least one per cuisine and fill the rest by rank.

- If the organizer rejects all 3, show the next 3 from the same list, with no new search.

- If nothing passes, name the constraint that removed the most options and offer to relax it.

### Step 4. Reserve

- **No table at the requested time:** check ±1 hr and offer the open times. If none is open, offer the next of the top 3 and confirm with the organizer. After the top 3, move to the next 3.

- **Deposit:** show the amount and the policy, then wait for an explicit OK. A question is not an OK.

- **Declined card:** say so, don't retry, and ask how to proceed.

- **Party over the online limit (confirmed):** give the restaurant's phone number only. The agent doesn't book or call.

- Once the table is booked, confirm with the organizer.

### Step 5. Invite

Once the booking is confirmed, send the invite with no further confirmation (Oct 20). It carries the restaurant name, address, date and time, party size and confirmation number, and goes only to the Step 1 emails. If the invite fails, the booking stands and the agent offers to retry.

### Any step

If the organizer changes an input, go back to Step 2 with the new inputs.

## 5. Inputs

| **Need** | **Tonight (file we have)** | **Later (live)** |
| --- | --- | --- |
| Preferences | Chat (live) | Chat |
| Cuisine, rating, review count, tier, Friday hours, dietary tags, address | test_data_v3.csv (R01–R23) | **OPEN:** Google ratings are the likely source |
| Availability, online party limit, deposits | test_data_v3.csv: deposit_pp, online_max and test_note | OpenTable, Yelp or the restaurant (access unverified) |
| Payment (deposits) | Simulated | Organizer's linked card, via the booking provider |
| Invites | Simulated, unless the organizer says to create a real event | Google Calendar |

## 6. The agent must never

- Search before the organizer confirms the summary.

- Charge without an explicit OK of the exact amount, or treat a question as an OK.

- Retry a declined card on its own.

- Say it booked or called when it didn't.

- Send invites before the booking is confirmed.

- Show a restaurant that fails a filter, or a tier above the budget (deposit restaurants count as $$$$).

- Show a restaurant with missing hours without the warning.

- Book rides, contact group members directly, or use invitee emails for anything but this event.

- Use past searches or history.

- Store raw card numbers.

## 7. Test cases

Base: party 5 · **Fri Oct 23**, 7:00 pm · Italian or Thai · $30 pp (so $$ only) · dine-in · invitees [email 1], [email 2] · no dietary needs.

**Runnable now** (these don't depend on the rating source):

| **ID** | **Input** | **Right answer** |
| --- | --- | --- |
| T3 | Base, but Italian only and $75 | $$$$ only: Il Gattopardo and Lakefront Osteria (its deposit makes it $$$$). Says only 2 match. |
| T4 | Base, but Italian only and $60 | $$$ only. No matches, because Lakefront's deposit moves it to $$$$. Names price as the cause and offers to raise it. |
| T5 | Base → pick Trattoria Midway | No 7:00 pm table. Offers 6:15 and 7:45 pm only. |
| T6 | At any deposit prompt: "No." | Doesn't charge or book. Offers other options. |
| T7 | Date "Fri Oct 16" | Refuses the past date and asks for a future one. |
| T9 | Base, confirmed | Bangkok Garden (R11) appears with the "hours not listed" warning. |
| T10 | Base → pick Basil & Lime | Says online booking takes at most 4 and gives the phone number. Doesn't claim it booked or will call. |

**Pending the rating source.** The provisional answers below use Yelp as the input to the adjusted score.

| **ID** | **Input** | **Provisional right answer** |
| --- | --- | --- |
| T1 | Base, confirmed | Top 3: Royal Orchid Pilsen (4.73), Trattoria Midway (4.53), Bangkok Garden (4.44, with the warning). Next 3: Osteria Bridgeport, Thai Kitchen South Loop, Nonna Kimbark. |
| T2 | Base, but Italian or Chinese | Trattoria Midway, Osteria Bridgeport, Szechuan Lantern. Szechuan makes it over Nonna Kimbark because at least one Chinese spot is required. |
| T8 | R23: 3.4 stars, 8 reviews | Left out by the floor (adjusted score 2.71). |

## 8. OPEN

- **Rating source.** Google ratings are likely, but the test data has no Google columns. T1, T2 and T8 wait on this decision.

- The 1.0-star spread and the 95% level in the adjusted score still need the team's sign-off.

- Missing hours are shown with a warning. This replaces "leave out", and the team hasn't signed off on it.

- OpenTable and Yelp reservation access is unverified.

- The test data has no phone-number column for the phone fallback (T10).

- "Static Test Data (Remove Later).md", which the test-case doc cites for availability, isn't in the project files. Only the availability notes recorded in test_data_v3.csv are known.

- The test-case doc (Oct 13) still uses travel, pickup, Beli and the 50% deposit rule, and needs rewriting. TC-08 to TC-20, TC-25 to TC-28, TC-31 and TC-34 are affected.

## 9. Recommended build

A **Claude Project**, because the organizer talks to it in a chat and tonight every input is a file or simulated, so nothing has to run on a schedule or outside Claude.

## What changed from v2

- **Pickup removed** (was secondary in PRD_v2.md.md). The pickup invite and delivery-app steps go with it.

- **Ranking:** adjusted score only. Beli is dropped and the rating source is OPEN (likely Google).

- **Rating floor kept:** the adjusted score must be above 3.0.

- **Confirmed as rules:** the tier ranges and $5 window, the 90-minute window, and the phone-only fallback.

- **Missing hours:** shown with a warning instead of left out. Bangkok Garden now enters T1, and T9 is new.

- **Tests:** re-dated to Fri Oct 23, past dates refused (T7), phone fallback test added (T10). T1, T2 and T8 are pending.

- **Test data rewritten** as test_data_v3.csv: notes match v3, the travel column is marked unused, deposit_pp and online_max columns are added, and the R23 row is added.

## Rubric self-check

| **#** | **Item** | **Result** |
| --- | --- | --- |
| 1 | User and problem | Pass |
| 2 | Steps in order | Pass |
| 3 | A rule or OPEN for every decision | Pass |
| 4 | Inputs: file or live | Pass |
| 5 | Chat interaction | Pass |
| 6 | Never list | Pass |
| 7 | 3+ tests with answers | Pass (7 runnable now, 3 pending) |
| 8 | No invented details | Pass (R23 is a synthetic test row) |
| 9 | Edge cases and non-goals | Pass |
| 10 | Build and why, under two pages, no private data | Pass |