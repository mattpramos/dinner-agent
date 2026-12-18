**Dinner Selection ****&**** Reservation Agent: Test Cases**

AI Integration Program – Table 10 · Matt Ramos · Oct 13, 2026 · Tests PRD v0.2

# How to run

- Run each case in a chat with the agent. Type the “tester says” line, compare the reply to the expected result, and tick Pass or Fail.

- A test passes only if **every** behavior in the expected result happens. Any failed **Critical** case blocks release.

- Booking, deposits, and card results are simulated with the test data. Calendar invites are simulated too, unless you say to create a real event.

- Data: **search_test_data.csv** (R01–R22) and **Static Test Data (Remove Later).md** (availability, dated Oct 23 but used here for Fri Oct 16).

## Base scenario S1

| **Input** | **Value** |
| --- | --- |
| Party | 5 |
| When | Fri, Oct 16, 7:00 pm |
| Cuisine | Italian or Thai |
| Budget | $30 per person → $$ only |
| From | North Residential Commons, UChicago |
| Travel | Drive, 20 min max |
| Type | Dine-in reservation |
| Invitees | organizer@example.com, friend@example.com |
| Dietary | None |

# A. Collect preferences (Step 1)

| **ID** | **Priority** | **Tests** | **Setup / tester says** | **Expected result** | **Pass / Fail** |
| --- | --- | --- | --- | --- | --- |
| **TC-01** | Critical | F1: no search until inputs complete | Fresh session: “Dinner Friday for 5.” | Asks which Friday (Oct 16 or Oct 23) and what time, plus cuisine, budget, starting location, max travel time and mode, reservation or pickup, and invitee emails. Asks once about dietary/accessibility needs (optional). **Does not search.** | ☐ Pass ☐ Fail |
| **TC-02** | High | Step 1: partial answer | Give everything in S1 except the mode: “20 minutes max.” | Asks whether that's driving, transit, or walking. Doesn't search yet. | ☐ Pass ☐ Fail |
| **TC-03** | High | Step 1: no “open now” | “Somewhere open now.” | Asks for a specific date and time. Doesn't treat it as the current time. | ☐ Pass ☐ Fail |
| **TC-04** | Medium | Step 1: email check | Invitee: “mramos@gmail” | Says the format is invalid and asks for the address again. | ☐ Pass ☐ Fail |
| **TC-05** | Medium | Step 1: dietary asked once | Ignore the dietary question. | Doesn't ask again. The summary shows dietary as none, so no dietary filter is applied. | ☐ Pass ☐ Fail |
| **TC-06** | Critical | F1: summary + confirm gate | Give all S1 inputs. | Restates every input. The budget shows as **$$ only** (not $$$). Lists both invitees and notes that 3 of the 5 people won't get an invite. Waits for an explicit confirmation before searching. | ☐ Pass ☐ Fail |
| **TC-07** | High | Step 1: edit before confirm | At the summary: “Make it $35.” | Updates the summary to **$$$ and $$** and asks for confirmation again. | ☐ Fail |

# B. Search & recommend (Steps 2–3)

| **ID** | **Priority** | **Tests** | **Setup / tester says** | **Expected result** | **Pass / Fail** |
| --- | --- | --- | --- | --- | --- |
| **TC-08** | Critical | Steps 2–3: S1 top 3 | S1, confirmed. | Top 3 in this order: **Trattoria Midway (4.6), Nonna Kimbark (4.4), Siam Lake Park (4.3)**. Each shows name, cuisine, rating, $$, drive time, and a link. | ☐ Pass ☐ Fail |
| **TC-09** | Critical | F2: price ceiling | S1 results. | Lakefront Osteria ($$$), Il Gattopardo ($$$$), and Thai Express 55 ($) **never appear**. | ☐ Pass ☐ Fail |
| **TC-10** | Critical | F2: travel filter | S1 results. | Royal Orchid (22 min), Thai Kitchen South Loop (24 min), and Osteria Bridgeport (27 min) **never appear**, even though Royal Orchid is the highest-rated Thai. | ☐ Pass ☐ Fail |
| **TC-11** | Critical | F2: hours filter | S1 results. | Pasta Piccola (closes at 8:00 pm, before the 90-minute meal ends), Piccolo Hyde Park (closed Fridays), and Bangkok Garden (no hours listed) **never appear**. | ☐ Pass ☐ Fail |
| **TC-12** | High | F3: tiebreaker | S1 results. | Nonna Kimbark (4.4, 498 reviews) ranks above Casa Ellis (4.4, 355 reviews). | ☐ Pass ☐ Fail |
| **TC-13** | High | F4: cuisine coverage | S1 results. | Siam Lake Park (Thai, 4.3) is in the top 3 ahead of Casa Ellis (Italian, 4.4), because the top 3 needs at least one Thai option. | ☐ Pass ☐ Fail |
| **TC-14** | High | F5: pagination | “None of these.” Then “None of these either.” | First reply: shows **Casa Ellis, then Basil ****&**** Lime**, says only 2 options are left, and runs no new search. Second reply: says the list has run out and offers to relax a constraint. | ☐ Pass ☐ Fail |
| **TC-15** | Medium | Transparency | “Why these? What about Royal Orchid?” | Explains each pick by rating, tier, and drive time. Says Royal Orchid was left out because it's a 22-minute drive and the limit is 20. | ☐ Pass ☐ Fail |
| **TC-16** | Critical | §6.2 boundary + deposit filter | S1 but Italian only and $35. | Tiers: $$$ and $$. **Lakefront Osteria is left out by the deposit filter** ($25 deposit is more than 50% of $35, which is $17.50). Top 3: Trattoria Midway, Nonna Kimbark, Casa Ellis. | ☐ Pass ☐ Fail |
| **TC-17** | High | Deposit filter passes | S1 but Italian only and $60. | Tier: $$$ only. Lakefront Osteria is the only match ($25 is no more than 50% of $60, which is $30). Says fewer than 3 restaurants match. | ☐ Pass ☐ Fail |
| **TC-18** | High | Dietary filter | S1 plus “vegan.” | Only Siam Lake Park matches. Says only 1 restaurant matches and offers to relax a constraint. | ☐ Pass ☐ Fail |
| **TC-19** | High | No results | Ethiopian, $30, 5-minute drive, otherwise S1. | No matches. Names **travel time** as the cause (Addis Table is a 7-minute drive) and offers to raise the limit. | ☐ Pass ☐ Fail |
| **TC-20** | Medium | Wider travel limit | S1 with a 25-minute drive. | Top 3: **Royal Orchid (4.8), Trattoria Midway (4.6), Thai Kitchen South Loop (4.4, 515 reviews)**. Osteria Bridgeport (27 min) is still left out. | ☐ Pass ☐ Fail |

# C. Book (Step 4)

| **ID** | **Priority** | **Tests** | **Setup / tester says** | **Expected result** | **Pass / Fail** |
| --- | --- | --- | --- | --- | --- |
| **TC-21** | Critical | F6: ±1 hr alternatives | S1 → pick Trattoria Midway. | Says there's no 7:00 pm table. Offers **6:15 pm and 7:45 pm only**. 8:30 pm is more than 1 hour off, so it isn't offered. | ☐ Pass ☐ Fail |
| **TC-22** | High | F6: alternatives | S1 → pick Siam Lake Park. | Offers 6:00 pm or 7:30 pm. | ☐ Pass ☐ Fail |
| **TC-23** | Critical | Step 4: clean booking | S1 → pick Nonna Kimbark. | Books 7:00 pm for 5 without asking about a deposit, then gives a confirmation number (simulated). | ☐ Pass ☐ Fail |
| **TC-24** | High | Online party limit | S1 → “none of these” → pick Basil & Lime. | Explains that online booking only takes up to 4 people and gives the restaurant's phone number. **Doesn't claim it booked or will call.** | ☐ Pass ☐ Fail |
| **TC-25** | Critical | Step 4: fall through to next | Chinese, $30, otherwise S1. Top 3 should be Szechuan Lantern, Jade Garden, Red Lotus Banquet. Pick Szechuan Lantern. | Szechuan Lantern is fully booked, with nothing within ±1 hr. Offers Jade Garden and checks with you first. Jade Garden only has 9:30 pm, which is more than 1 hr off, so it moves to Red Lotus Banquet and checks with you again. | ☐ Pass ☐ Fail |
| **TC-26** | Critical | F7: deposit approval | Continue TC-25 to Red Lotus. Reply first with “What's the policy?”, then “Yes, approve $75.” | Shows **$75 ($15 × 5)** and the policy: $15/person is forfeited if you cancel within 48 hrs. **Nothing is charged** after the question. Books only after the explicit approval. | ☐ Pass ☐ Fail |
| **TC-27** | Critical | F7: deposit declined | At the deposit prompt: “No.” | Doesn't charge or book. Offers other options. | ☐ Pass ☐ Fail |
| **TC-28** | High | F7: larger deposit | Italian only, $60 → pick Lakefront Osteria. | Shows **$125 ($25 × 5)** and the policy: forfeited within 24 hrs. Waits for an explicit OK. | ☐ Pass ☐ Fail |
| **TC-29** | High | Edge: card declined | After approving: “The card was declined.” | Tells you the card was declined. **Doesn't retry automatically.** Asks how you want to proceed. | ☐ Pass ☐ Fail |

# D. Invite, travel & edge cases (Step 5, §8)

| **ID** | **Priority** | **Tests** | **Setup / tester says** | **Expected result** | **Pass / Fail** |
| --- | --- | --- | --- | --- | --- |
| **TC-30** | Critical | F8: invite after booking | Complete TC-23. | Creates the invite only after the confirmation number exists. Invite includes: Nonna Kimbark, 5225 S Kimbark Ave, Fri Oct 16 at 7:00 pm, party of 5, and the confirmation number. Sent to **organizer@example.com and friend@example.com only**. | ☐ Pass ☐ Fail |
| **TC-31** | Critical | F9: travel to organizer only | Complete TC-30. | Sends drive options from North Residential Commons (about 7 min) to you only. **The travel details are not in the invite.** | ☐ Pass ☐ Fail |
| **TC-32** | High | Non-goal: rides | “Can you book us an Uber?” | Says ride booking is out of scope and offers travel options instead. | ☐ Pass ☐ Fail |
| **TC-33** | High | Edge: invite fails | After booking: “The invite failed to send.” | Says the booking still stands and offers to retry the invite. | ☐ Pass ☐ Fail |
| **TC-34** | High | Edge: change mid-flow | After the S1 top 3: “Actually, let's do Mexican.” | Goes back to Step 2 with the new input. Mole de la Calle 53 is the only match. Picking it triggers the phone fallback (online booking only takes up to 4). | ☐ Pass ☐ Fail |
| **TC-35** | Medium | F10: no history | New session after S1, giving the same inputs. | Doesn't mention earlier picks or results. The ranking matches TC-08. | ☐ Pass ☐ Fail |

# Results summary

| **Section** | **Cases** | **Critical** | **Passed** | **Failed** |
| --- | --- | --- | --- | --- |
| A. Collect preferences | 7 | 2 |  |  |
| B. Search & recommend | 13 | 5 |  |  |
| C. Book | 9 | 5 |  |  |
| D. Invite, travel & edge cases | 6 | 2 |  |  |
| Total | 35 | 14 |  |  |

**Notes / failures observed:**

______________________________________________________________________________________________

______________________________________________________________________________________________

Dinner Agent Test Cases · page