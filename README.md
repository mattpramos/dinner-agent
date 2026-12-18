# Dinner Agent

**Pick a restaurant that fits the whole group, from a simple page in your browser.**

Enter the area, date, time, party size, cuisines and budget. Dinner Agent ranks nearby restaurants by how well each one fits, with honest notes on what matches and what doesn't. It's free: live data comes from OpenStreetMap, with no account or API key.

```bash
pip install -e .
dinner-agent web      # opens the search page in your browser
```

![The Dinner Agent search page showing ranked restaurants](docs/screenshot.png)

The page runs on your own computer; it isn't a hosted website. There's also a command-line search and an optional Claude-powered chat agent that walks through a simulated booking, deposit and calendar invite, where a human approves every step that would cost money or commit the group.

Built for the AI Integration Program (Table 10).

The same ranking from the command line:

```
$ dinner-agent search --party 5 --date 2030-01-18 --time 19:00 --cuisine Italian --cuisine Thai --budget 30

1. Golden Orchid Thai - Thai - 4.8 (880 reviews, adjusted 4.734)
   Compatibility 0.989 | $$ | 280 Sample Ave
   Fit: Cuisine matches (Thai); On budget ($$)
   Deposit: none
   Times on Fri: 6:00 pm, 6:30 pm, 7:00 pm ✓, 7:30 pm, 8:00 pm
...
8. Trattoria Aurelia - Italian - 4.6 (812 reviews, adjusted 4.531)
   Compatibility 0.925 | $$ | 100 Sample Ave
   Times on Fri: 6:15 pm, 7:45 pm (7:00 pm not available)
```

## Why it's built this way

**The model talks; the code decides.** Claude handles the conversation: collecting inputs, restating the summary, explaining results. Every search, score, booking and invite goes through a Python tool. The model can't invent a restaurant, a time slot or a charge.

**Guardrails live in code, not just in the prompt.**

| Rule | Where it's enforced |
|---|---|
| Only book restaurants that passed the search, at a listed time | `booking.py` |
| The organizer confirms every booking | Terminal prompt the model can't answer |
| Deposits need the organizer to type the exact amount | Terminal prompt the model can't answer |
| A declined card is never retried | `booking.py` |
| Invites go only after a confirmed booking, only to the search's emails | `booking.py` |
| Past dates and invalid emails are rejected | `scoring.py` / `booking.py` |

**Preferences shape the ranking; they don't empty it.** Only two things are pass/fail: a bookable time within 60 minutes of the request, and a party size within the restaurant's online limit. Cuisine, price, dietary needs and rating are blended into one score:

```
Compatibility = 0.30 Cuisine + 0.25 Price + 0.20 Reliability + 0.15 Time + 0.10 Dietary
```

- **Price:** 1.0 on budget, minus 0.2 per tier under and 0.4 per tier over. Any deposit counts as `$$$$`.
- **Reliability:** the lower bound of a 95% confidence interval on the rating, so 4.8★ from 8 reviews counts for less than 4.6★ from 800.
- **Time:** 1.0 for the exact time, dropping linearly to 0.5 at 60 minutes away.

All weights are provisional and live in one place (`dinner_agent/scoring.py`). See [docs/design_decisions.md](docs/design_decisions.md) for how the rules evolved from hard filters (v3) to soft scoring (v7), and why.

## What's real and what's simulated

| Part | Status |
|---|---|
| Ranking engine, rules, guardrails | **Real**, covered by tests |
| Restaurant data, sample mode | Fictional demo data (`data/sample_restaurants.csv`) |
| Restaurant data, `--source osm` | **Live** from OpenStreetMap. Free, no account or key. No ratings or prices, so those score neutral and are flagged |
| Restaurant data, `--source google` | **Live** from Google Places, opt-in only. See [cost safeguards](docs/google_places_setup.md) |
| Table availability (live sources) | Simulated from opening hours. No public reservation API exists |
| Booking, deposit, card | Simulated (`SIM-1001`…). OpenTable and Resy only offer booking APIs to partners |
| Calendar invite | Simulated. Real Google Calendar invites are a planned next step |

## Quick start

```bash
git clone https://github.com/mattpramos/dinner-agent.git
cd dinner-agent
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest                      # 76 tests, no keys or network needed
```

**Easiest: open the search page (free, no API key):**

```bash
dinner-agent web
```

Your browser opens a page with a short form (area, date, time, people, cuisines, budget). Results use live OpenStreetMap data by default, or switch to the sample restaurants. The page runs only on your computer, never uses Google, and books nothing. Press Ctrl+C in Terminal to stop it.

**Rank restaurants from the command line (no API key needed):**

```bash
# Sample data
dinner-agent search --party 5 --date 2030-01-18 --time 19:00 \
  --cuisine Italian --cuisine Thai --budget 30

# Live OpenStreetMap data (free)
dinner-agent search --source osm --area "Hyde Park, Chicago" \
  --party 4 --date 2030-01-18 --time 19:00 --cuisine Thai --budget 30
```

Add `--dietary vegan`, `--start 6` (show more), or `--json`.

**Chat with the agent (needs an Anthropic API key):**

```bash
pip install -e ".[agent]"
cp .env.example .env        # add ANTHROPIC_API_KEY
dinner-agent chat           # or: dinner-agent chat --source osm
```

## Project layout

```
dinner_agent/
  scoring.py        hard requirements, compatibility score, ranking
  booking.py        simulated booking, deposit, invite and their guardrails
  agent.py          Claude tool-use loop
  render.py         v7 list format (text and JSON)
  cli.py            `dinner-agent web` / `search` / `chat`
  web.py            local search page (standard library only)
  sources/          sample CSV, OpenStreetMap, Google Places (opt-in)
prompts/
  agent_system_prompt.md               prompt for the tool-using agent
  claude_project_instructions_v7.md    original no-code Claude Project version
data/sample_restaurants.csv            23 fictional restaurants
docs/                                  PRD, design decisions, test plan, deck
tests/                                 pytest suite (fakes for network and model)
```

## Two ways to run it

1. **No code:** paste `prompts/claude_project_instructions_v7.md` into a Claude Project and upload `data/sample_restaurants.csv`. This is how the agent was first prototyped.
2. **Code:** the Python package. Same rules, but they're enforced deterministically and covered by tests.

## Out of scope (v1)

Pickup or delivery, travel times, booking rides, contacting group members, splitting payment, and changing or cancelling bookings.

## Credits and license

AI Integration Program, Table 10. Live data in `--source osm` mode is © OpenStreetMap contributors (ODbL). MIT License, see [LICENSE](LICENSE).
