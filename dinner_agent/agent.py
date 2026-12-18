"""Chat agent: Claude handles the conversation, Python handles the rules.

Claude collects inputs and talks to the organizer. Every search, score, booking
and invite goes through a tool backed by the deterministic code in this
package, so the model can't invent a restaurant, a time or a charge.
"""

from __future__ import annotations

import datetime as dt
import json
import os
from pathlib import Path
from typing import Any, Callable

from . import render, scoring
from .booking import BookingSession, CardDeclined, GuardrailError
from .models import SearchRequest
from .sources import get_restaurants

DEFAULT_MODEL = "claude-sonnet-5-5"
MAX_TOKENS = 16000  # room for thinking plus a full results list; 2000 could cut a tool call off
PROMPT_PATH = Path(__file__).resolve().parents[1] / "prompts" / "agent_system_prompt.md"

SOURCE_DESCRIPTIONS = {
    "sample": "the fictional demo file data/sample_restaurants.csv. Every restaurant in it is made up.",
    "osm": "live OpenStreetMap data (no ratings or prices; times are simulated from opening hours). "
    "Credit: (c) OpenStreetMap contributors.",
    "google": "live Google Places data (times are simulated from opening hours).",
}

TOOLS: list[dict] = [
    {
        "name": "search_restaurants",
        "description": "Run the approved search. Applies the hard requirements, scores and ranks, and returns the top 5.",
        "input_schema": {
            "type": "object",
            "properties": {
                "party_size": {"type": "integer", "minimum": 1},
                "date": {"type": "string", "description": "YYYY-MM-DD"},
                "time": {"type": "string", "description": "24-hour HH:MM"},
                "cuisines": {"type": "array", "items": {"type": "string"}, "minItems": 1},
                "budget_per_person": {"type": "number"},
                "dietary": {"type": "array", "items": {"type": "string"}},
                "invitee_emails": {"type": "array", "items": {"type": "string"}, "minItems": 1},
                "area": {"type": "string", "description": "Neighborhood and city. Live sources only."},
            },
            "required": ["party_size", "date", "time", "cuisines", "budget_per_person", "invitee_emails"],
        },
    },
    {
        "name": "show_more",
        "description": "Show the next 5 results from the same ranked list. No new search.",
        "input_schema": {"type": "object", "properties": {"start_rank": {"type": "integer", "minimum": 1}}, "required": ["start_rank"]},
    },
    {
        "name": "explain_restaurant",
        "description": "Explain why a restaurant ranked where it did or was excluded.",
        "input_schema": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]},
    },
    {
        "name": "book_table",
        "description": "Book (simulated) after the organizer named one restaurant and a listed time. The program asks the organizer to confirm and approve any deposit.",
        "input_schema": {
            "type": "object",
            "properties": {"restaurant_id": {"type": "string"}, "time": {"type": "string", "description": "24-hour HH:MM"}},
            "required": ["restaurant_id", "time"],
        },
    },
    {
        "name": "send_invite",
        "description": "Send the (simulated) calendar invite for a confirmed booking to the emails from the search.",
        "input_schema": {"type": "object", "properties": {"confirmation": {"type": "string"}}, "required": ["confirmation"]},
    },
]


def build_system_prompt(source: str, today: dt.date) -> str:
    area_req = ", and the area to search (neighborhood and city)" if source != "sample" else ""
    return (
        PROMPT_PATH.read_text()
        .replace("{today}", f"{scoring.fmt_date(today)} ({today.isoformat()})")
        .replace("{source_description}", SOURCE_DESCRIPTIONS[source])
        .replace("{area_requirement}", area_req)
    )


class DinnerAgent:
    def __init__(
        self,
        session: BookingSession,
        *,
        source: str = "sample",
        client: Any = None,
        model: str | None = None,
        today: dt.date | None = None,
        restaurant_loader: Callable[..., list] = get_restaurants,
    ):
        self.session = session
        self.source = source
        self.today = today or dt.date.today()
        self.model = model or os.environ.get("ANTHROPIC_MODEL", DEFAULT_MODEL)
        self.loader = restaurant_loader
        if client is None:
            import anthropic  # optional dependency: pip install dinner-agent[agent]

            client = anthropic.Anthropic()
        self.client = client
        self.system = build_system_prompt(source, self.today)
        self.messages: list[dict] = []

    # ------------------------------------------------------------ tools

    def run_tool(self, name: str, args: dict) -> dict:
        try:
            if name == "search_restaurants":
                req = SearchRequest(
                    party_size=int(args["party_size"]),
                    date=dt.date.fromisoformat(args["date"]),
                    time=dt.time.fromisoformat(args["time"]),
                    cuisines=tuple(args["cuisines"]),
                    budget_pp=float(args["budget_per_person"]),
                    dietary=tuple(args.get("dietary") or ()),
                )
                scoring.validate_request(req, self.today)
                restaurants = self.loader(self.source, area=args.get("area"), cuisines=req.cuisines)
                result = scoring.search(restaurants, req)
                self.session.record_search(result, list(args["invitee_emails"]))
                return render.result_to_dict(result)
            if name == "show_more":
                if not self.session.last_search:
                    return {"error": "No search yet."}
                return render.result_to_dict(self.session.last_search, start=int(args["start_rank"]) - 1)
            if name == "explain_restaurant":
                if not self.session.last_search:
                    return {"error": "No search yet."}
                return {"explanation": scoring.explain(self.session.last_search, args["name"])}
            if name == "book_table":
                booking = self.session.book(args["restaurant_id"], dt.time.fromisoformat(args["time"]))
                return {"booked": True, **booking.summary()}
            if name == "send_invite":
                return self.session.send_invite(args["confirmation"])
            return {"error": f"Unknown tool {name}"}
        except (GuardrailError, CardDeclined, scoring.InvalidRequest, ValueError, LookupError, RuntimeError) as e:
            return {"error": str(e)}
        except OSError as e:  # network failure or timeout from a live source (URLError, HTTPError, TimeoutError)
            return {"error": f"Couldn't reach the restaurant data source: {e}. Try again, or use the sample data."}

    # ------------------------------------------------------------ loop

    def send(self, user_text: str) -> str:
        checkpoint = len(self.messages)
        try:
            return self._send(user_text)
        except BaseException:
            # Drop the half-finished turn (e.g. an API error mid tool loop) so the
            # history stays valid and the organizer can simply try again.
            del self.messages[checkpoint:]
            raise

    def _send(self, user_text: str) -> str:
        self.messages.append({"role": "user", "content": user_text})
        while True:
            resp = self.client.messages.create(
                model=self.model, max_tokens=MAX_TOKENS, system=self.system, tools=TOOLS, messages=self.messages
            )
            self.messages.append({"role": "assistant", "content": resp.content})
            if resp.stop_reason != "tool_use":
                return "".join(getattr(b, "text", "") for b in resp.content if getattr(b, "type", "") == "text")
            results = []
            for block in resp.content:
                if getattr(block, "type", "") == "tool_use":
                    out = self.run_tool(block.name, dict(block.input))
                    results.append({"type": "tool_result", "tool_use_id": block.id, "content": json.dumps(out)})
            self.messages.append({"role": "user", "content": results})
