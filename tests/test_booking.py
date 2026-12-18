import datetime as dt

import pytest

from conftest import make_request
from dinner_agent import scoring
from dinner_agent.booking import BookingSession, CardDeclined, GuardrailError

EMAILS = ["organizer@example.com", "friend@example.com"]


def id_of(result, name):
    return next(s.restaurant.id for s in result.ranked if s.restaurant.name == name)


def session_for(restaurants, req=None, *, book=True, deposit=True, declines=False, calls=None):
    calls = calls if calls is not None else []

    def approve_booking(prompt):
        calls.append(("booking", prompt))
        return book

    def approve_deposit(msg, total):
        calls.append(("deposit", total))
        return deposit

    s = BookingSession(approve_booking, approve_deposit, card_declines=declines)
    result = scoring.search(restaurants, req or make_request())
    s.record_search(result, EMAILS)
    return s, result


def test_clean_booking_then_invite(restaurants):
    calls = []
    s, result = session_for(restaurants, calls=calls)
    b = s.book(id_of(result, "Nonna Brambley"), dt.time(19, 0))
    assert b.confirmation == "SIM-1001"
    assert [c[0] for c in calls] == ["booking"]  # no deposit asked
    invite = s.send_invite("SIM-1001 (simulated)")
    assert invite["sent"] and invite["to"] == EMAILS
    assert "(simulated)" in invite["invite"]["confirmation"]


def test_confirmation_numbers_increment(restaurants):
    s, result = session_for(restaurants)
    s.book(id_of(result, "Nonna Brambley"), dt.time(19, 0))
    assert s.book(id_of(result, "Golden Orchid Thai"), dt.time(19, 0)).confirmation == "SIM-1002"


def test_booking_refused_without_organizer_ok(restaurants):
    s, result = session_for(restaurants, book=False)
    with pytest.raises(GuardrailError):
        s.book(id_of(result, "Nonna Brambley"), dt.time(19, 0))
    assert s.bookings == {}


def test_time_must_be_listed(restaurants):
    s, result = session_for(restaurants)
    with pytest.raises(GuardrailError, match="6:15 pm, 7:45 pm"):
        s.book(id_of(result, "Trattoria Aurelia"), dt.time(19, 0))


def test_deposit_needs_exact_approval(restaurants):
    calls = []
    s, result = session_for(restaurants, deposit=False, calls=calls)
    rid = id_of(result, "Harborlight Osteria")
    assert s.deposit_total(rid) == 125  # $25 x 5
    with pytest.raises(GuardrailError, match="Nothing was charged"):
        s.book(rid, dt.time(19, 0))
    assert ("deposit", 125) in calls and s.bookings == {}


def test_declined_card_not_retried(restaurants):
    calls = []
    s, result = session_for(restaurants, declines=True, calls=calls)
    with pytest.raises(CardDeclined):
        s.book(id_of(result, "Harborlight Osteria"), dt.time(19, 0))
    assert sum(1 for c in calls if c[0] == "deposit") == 1
    assert s.bookings == {}


def test_cannot_book_excluded_restaurant(restaurants):
    s, result = session_for(restaurants)
    excluded_id = next(e.restaurant.id for e in result.excluded if e.restaurant.name == "Basil & Ginger")
    with pytest.raises(GuardrailError, match="isn't in the current results"):
        s.book(excluded_id, dt.time(19, 0))


def test_blank_availability_books_with_note(restaurants):
    s, result = session_for(restaurants)
    b = s.book(id_of(result, "Lotus Garden Thai"), dt.time(19, 0))
    assert "LIVE LATER" in b.availability_note


def test_no_invite_without_booking(restaurants):
    s, _ = session_for(restaurants)
    with pytest.raises(GuardrailError):
        s.send_invite("SIM-1001")


def test_invite_failure_keeps_booking(restaurants):
    s, result = session_for(restaurants)
    s.book(id_of(result, "Nonna Brambley"), dt.time(19, 0))
    out = s.send_invite("SIM-1001", simulate_failure=True)
    assert not out["sent"] and "still stands" in out["message"]
    assert "SIM-1001" in s.bookings


def test_invalid_email_rejected(restaurants):
    s = BookingSession(lambda p: True, lambda m, t: True)
    with pytest.raises(GuardrailError, match="mramos@gmail"):
        s.record_search(scoring.search(restaurants, make_request()), ["mramos@gmail"])
