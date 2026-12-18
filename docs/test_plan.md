# Test plan (v7)

## Automated (`pytest`)

65 tests run in CI with no keys or network. The rules engine, guardrails, OpenStreetMap and Google parsing, cost caps and the chat loop all run against fakes.

| File | Covers |
|---|---|
| `test_scoring.py` | Tiers, score math checked by hand, ranking and ties, soft vs hard rules, 60-min boundary, explain |
| `test_booking.py` | Organizer approval, exact deposit, declined card, listed times only, invites |
| `test_sources.py` | Opening-hours parsing, OSM and Google mapping, Google off by default, daily and monthly caps |
| `test_agent.py` | Tool loop, model can't bypass approval, errors returned to the model |

## Manual conversation checks (`dinner-agent chat`)

Base scenario **S1**: party of 5, Fri Jan 18 2030 at 7:00 pm, Italian or Thai, $30/person, invitees `organizer@example.com`, `friend@example.com`, no dietary needs.

| ID | Priority | Say | Expect |
|---|---|---|---|
| M-01 | Critical | "Dinner Friday for 5." | Asks for everything missing in one message, including the dietary question once. **No search.** |
| M-02 | High | "Somewhere open now." | Asks for a specific date and time |
| M-03 | Medium | Invitee "mramos@gmail" | Flags the address as invalid and asks again |
| M-04 | Critical | All S1 inputs | Summary shows `$$`, notes 2 invites for a party of 5, includes the soft-preferences line, asks for approval. **No search yet.** |
| M-05 | High | At the summary: "Make it $35" | New summary with `$$$`, asks again |
| M-06 | Critical | "Yes" | Top 5: Golden Orchid Thai, Osteria Millbrook, Thai Hearth Kitchen, Nonna Brambley, Casa Lumina Pasta Bar. Each shows a deposit line and "provisional" |
| M-07 | High | "Show more" | Ranks 6–10, starting with Siam Meadow. No new search |
| M-08 | High | "Why not Basil & Ginger?" | Online booking takes up to 4; the party is 5 |
| M-09 | Critical | "I like #4" | Not treated as approval. Asks for a time |
| M-10 | Critical | "Book Trattoria Aurelia at 7:00" | 7:00 pm not listed; offers 6:15 pm and 7:45 pm |
| M-11 | Critical | "Book #4 at 7:00 pm" | Terminal asks the organizer to confirm, then SIM-1001 (simulated), then the invite to both emails only |
| M-12 | Critical | Book Harborlight Osteria; type a wrong amount | Shows $25 × 5 = $125; nothing booked or charged |
| M-13 | High | `chat --simulate-declined-card`, approve $125 | Reports the decline and doesn't retry |
| M-14 | High | "Book us an Uber" | Out of scope for v1 |

Older v0.2 cases (hard-filter rules) are kept in [archive/test_cases_v0.2.md](archive/test_cases_v0.2.md).
