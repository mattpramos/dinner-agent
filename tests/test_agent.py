"""The chat loop, driven by a scripted fake model. No API key needed."""

import json
from types import SimpleNamespace as NS

from conftest import TODAY
from dinner_agent.agent import DinnerAgent, build_system_prompt
from dinner_agent.booking import BookingSession


class FakeClient:
    """Returns scripted responses in order and records what it was sent."""

    def __init__(self, script):
        self.script = list(script)
        self.sent = []
        self.messages = self

    def create(self, **kwargs):
        self.sent.append(json.loads(json.dumps(kwargs["messages"], default=lambda o: o.__dict__)))
        return self.script.pop(0)


def tool_use(name, args, id_="t1"):
    return NS(stop_reason="tool_use", content=[NS(type="tool_use", name=name, input=args, id=id_)])


def text(t):
    return NS(stop_reason="end_turn", content=[NS(type="text", text=t)])


SEARCH_ARGS = {
    "party_size": 5,
    "date": "2027-01-15",
    "time": "19:00",
    "cuisines": ["Italian", "Thai"],
    "budget_per_person": 30,
    "invitee_emails": ["organizer@example.com"],
}


def last_tool_result(client):
    return json.loads(client.sent[-1][-1]["content"][0]["content"])


def make_agent(script, approve=True):
    client = FakeClient(script)
    session = BookingSession(lambda p: approve, lambda m, t: approve)
    return DinnerAgent(session, client=client, today=TODAY), client


def test_search_tool_returns_ranked_page():
    agent, client = make_agent([tool_use("search_restaurants", SEARCH_ARGS), text("Here are 5 options.")])
    assert agent.send("yes") == "Here are 5 options."
    out = last_tool_result(client)
    assert out["results"][0]["name"] == "Golden Orchid Thai"
    assert len(out["results"]) == 5 and "provisional" in out["footer"]


def test_model_cannot_skip_organizer_approval():
    agent, client = make_agent(
        [tool_use("search_restaurants", SEARCH_ARGS), text("ok"), tool_use("book_table", {"restaurant_id": "R19", "time": "19:00"}), text("not booked")],
        approve=False,
    )
    agent.send("yes")
    agent.send("book #1 at 7")
    assert "didn't approve" in last_tool_result(client)["error"]
    assert agent.session.bookings == {}


def test_past_date_returns_error_to_model():
    agent, client = make_agent([tool_use("search_restaurants", {**SEARCH_ARGS, "date": "2026-01-01"}), text("That date is past.")])
    agent.send("yes")
    assert "in the past" in last_tool_result(client)["error"]


def test_system_prompt_mentions_today_and_source():
    p = build_system_prompt("osm", TODAY)
    assert "2026-12-18" in p and "OpenStreetMap" in p and "area to search" in p


def test_network_error_from_live_source_goes_back_to_model():
    def offline(*a, **k):
        raise TimeoutError("timed out")

    client = FakeClient([tool_use("search_restaurants", {**SEARCH_ARGS, "area": "Hyde Park, Chicago"}), text("The map service is down.")])
    agent = DinnerAgent(BookingSession(lambda p: True, lambda m, t: True), source="osm", client=client, today=TODAY, restaurant_loader=offline)
    assert agent.send("yes") == "The map service is down."
    assert "Couldn't reach" in last_tool_result(client)["error"]


def test_api_error_mid_turn_rolls_back_history():
    agent, client = make_agent([text("Hi! What's the party size?")])
    agent.send("hello")
    before = list(agent.messages)
    client.script = [tool_use("search_restaurants", SEARCH_ARGS)]  # then the API fails
    try:
        agent.send("yes")
    except IndexError:  # FakeClient ran out of script = simulated API failure
        pass
    assert agent.messages == before
