"""Command line: `dinner-agent search ...` (no API key needed) and `dinner-agent chat`."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys

from . import render, scoring
from .models import SearchRequest
from .sources import SOURCES, get_restaurants


def _load_env() -> None:
    try:
        from dotenv import load_dotenv  # optional

        load_dotenv()
    except ImportError:
        pass


def _add_source_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--source", choices=SOURCES, default="sample", help="sample (default), osm (free, live) or google (opt-in)")
    p.add_argument("--area", help="Neighborhood and city for live sources, e.g. 'Hyde Park, Chicago'")


def cmd_search(a: argparse.Namespace) -> int:
    req = SearchRequest(
        party_size=a.party,
        date=dt.date.fromisoformat(a.date),
        time=dt.time.fromisoformat(a.time),
        cuisines=tuple(a.cuisine),
        budget_pp=a.budget,
        dietary=tuple(a.dietary or ()),
    )
    today = dt.date.fromisoformat(a.today) if a.today else dt.date.today()
    try:
        scoring.validate_request(req, today)
        restaurants = get_restaurants(a.source, area=a.area, cuisines=req.cuisines)
    except Exception as e:  # show a clean message instead of a traceback
        print(f"Error: {e}", file=sys.stderr)
        return 2
    result = scoring.search(restaurants, req)
    if a.json:
        print(json.dumps(render.result_to_dict(result, a.start - 1, a.count), indent=2, ensure_ascii=False))
    else:
        print(render.result_to_text(result, a.start - 1, a.count))
        if a.source == "osm":
            from .sources.osm import ATTRIBUTION

            print("\n" + ATTRIBUTION)
    return 0


def _approve_booking(prompt: str) -> bool:
    return input(f"\n[ORGANIZER CHECK] {prompt} Type 'yes' to book: ").strip().lower() == "yes"


def _approve_deposit(message: str, total: float) -> bool:
    typed = input(f"\n[ORGANIZER CHECK] {message}\nType the exact amount to approve (e.g. {total:g}), or press Enter to decline: ")
    try:
        return abs(float(typed.strip().lstrip("$").replace(",", "")) - total) < 0.005
    except ValueError:
        return False


def cmd_chat(a: argparse.Namespace) -> int:
    from .agent import DinnerAgent
    from .booking import BookingSession

    try:
        agent = DinnerAgent(
            BookingSession(_approve_booking, _approve_deposit, card_declines=a.simulate_declined_card),
            source=a.source,
        )
    except Exception as e:
        print(f"Error starting chat: {e}\nInstall extras with: pip install -e '.[agent]' and set ANTHROPIC_API_KEY.", file=sys.stderr)
        return 2
    print("Dinner Agent (bookings, charges and invites are simulated). Type 'quit' to exit.\n")
    while True:
        try:
            text = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if text.lower() in {"quit", "exit"}:
            return 0
        if text:
            try:
                reply = agent.send(text)
            except KeyboardInterrupt:
                print("\n(Interrupted. That message was dropped; type it again or 'quit'.)\n")
                continue
            except Exception as e:  # API or network error: keep the session (and any booking) alive
                print(f"\n[Error talking to the model: {type(e).__name__}: {e}]\nTry again, or type 'quit'.\n", file=sys.stderr)
                continue
            print(f"\nAgent: {reply}\n")


def cmd_web(a: argparse.Namespace) -> int:
    from .web import serve

    try:
        serve(port=a.port, open_browser=not a.no_browser)
    except OSError as e:
        print(f"Error: couldn't start on port {a.port} ({e}). Try: dinner-agent web --port 8766", file=sys.stderr)
        return 2
    return 0


def main(argv: list[str] | None = None) -> int:
    _load_env()
    p = argparse.ArgumentParser(prog="dinner-agent", description="Pick a group dinner and simulate booking it.")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("search", help="Rank restaurants for one request (no API key needed with sample/osm)")
    s.add_argument("--party", type=int, required=True)
    s.add_argument("--date", required=True, help="YYYY-MM-DD")
    s.add_argument("--time", required=True, help="24-hour HH:MM")
    s.add_argument("--cuisine", action="append", required=True, help="Repeat for several cuisines")
    s.add_argument("--budget", type=float, required=True, help="Dollars per person")
    s.add_argument("--dietary", action="append", help="Repeat for several needs, e.g. vegan")
    s.add_argument("--start", type=int, default=1, help="First rank to show (for 'show more')")
    s.add_argument("--count", type=int, default=5)
    s.add_argument("--today", help="Override today's date (YYYY-MM-DD), useful for the sample demo")
    s.add_argument("--json", action="store_true")
    _add_source_args(s)
    s.set_defaults(func=cmd_search)

    c = sub.add_parser("chat", help="Talk to the agent (needs ANTHROPIC_API_KEY)")
    c.add_argument("--simulate-declined-card", action="store_true")
    _add_source_args(c)
    c.set_defaults(func=cmd_chat)

    w = sub.add_parser("web", help="Open a simple search page in your browser (free, no API key)")
    w.add_argument("--port", type=int, default=8765)
    w.add_argument("--no-browser", action="store_true", help="Don't open the browser automatically")
    w.set_defaults(func=cmd_web)

    a = p.parse_args(argv)
    return a.func(a)


if __name__ == "__main__":
    raise SystemExit(main())
