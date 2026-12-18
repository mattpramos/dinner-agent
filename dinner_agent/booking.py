"""Simulated booking, deposits and invites, with guardrails enforced in code.

The language model decides *what* to ask for, but these rules hold no matter
what the model does:

  * You can only book a restaurant that passed the last search, at a time
    in its list for that day.
  * A human approves every booking, and types the exact deposit amount,
    through callbacks the model can't answer for itself.
  * A declined card is reported, never retried.
  * Invites go only after a confirmed booking, and only to the emails
    given with the search.

Nothing here contacts a restaurant, charges a card or sends email.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Callable

from .models import AvailStatus, ScoredRestaurant, SearchResult
from .scoring import fmt_date, fmt_time, valid_email

ApproveBooking = Callable[[str], bool]
ApproveDeposit = Callable[[str, float], bool]


class GuardrailError(Exception):
    """An action was refused because a rule wasn't met. Nothing was charged or booked."""


class CardDeclined(Exception):
    pass


@dataclass
class Booking:
    confirmation: str
    restaurant_name: str
    address: str
    date: dt.date
    time: dt.time
    party_size: int
    deposit_total: float
    availability_note: str | None = None
    invite_sent: bool = False

    def summary(self) -> dict:
        return {
            "confirmation": f"{self.confirmation} (simulated)",
            "restaurant": self.restaurant_name,
            "address": self.address,
            "date": fmt_date(self.date),
            "time": fmt_time(self.time),
            "party_size": self.party_size,
            "deposit_charged": f"${self.deposit_total:,.2f} (simulated)" if self.deposit_total else "none",
            "availability_note": self.availability_note,
        }


class BookingSession:
    def __init__(
        self,
        approve_booking: ApproveBooking,
        approve_deposit: ApproveDeposit,
        *,
        card_declines: bool = False,
    ):
        self.approve_booking = approve_booking
        self.approve_deposit = approve_deposit
        self.card_declines = card_declines
        self.last_search: SearchResult | None = None
        self.invitees: tuple[str, ...] = ()
        self.bookings: dict[str, Booking] = {}
        self._next = 1001

    # ------------------------------------------------------------ search state

    def record_search(self, result: SearchResult, invitees: list[str]) -> None:
        bad = [e for e in invitees if not valid_email(e)]
        if bad:
            raise GuardrailError(f"Invalid email(s): {', '.join(bad)}. Ask the organizer again.")
        self.last_search = result
        self.invitees = tuple(e.strip() for e in invitees)

    def _find(self, restaurant_id: str) -> ScoredRestaurant:
        if not self.last_search:
            raise GuardrailError("No approved search yet.")
        for s in self.last_search.ranked:
            if s.restaurant.id == restaurant_id:
                return s
        raise GuardrailError(f"{restaurant_id} isn't in the current results, so it can't be booked.")

    def deposit_total(self, restaurant_id: str) -> float:
        s = self._find(restaurant_id)
        return (s.restaurant.deposit_pp or 0) * self.last_search.request.party_size

    # ------------------------------------------------------------ booking

    def book(self, restaurant_id: str, time: dt.time) -> Booking:
        s = self._find(restaurant_id)
        req = self.last_search.request
        r = s.restaurant
        day = r.day(req.weekday)

        note = None
        if day.status is AvailStatus.UNKNOWN:
            note = "Availability not recorded; simulated as open (LIVE LATER)."
        elif time not in day.slots:
            options = ", ".join(fmt_time(t) for t in s.nearby_slots) or "none"
            raise GuardrailError(
                f"{fmt_time(time)} isn't available at {r.name} on {req.weekday.title()}. "
                f"Listed times within 60 min: {options}."
            )

        prompt = f"Book {r.name} on {fmt_date(req.date)} at {fmt_time(time)} for {req.party_size}?"
        if not self.approve_booking(prompt):
            raise GuardrailError("The organizer didn't approve this booking. Nothing was booked.")

        total = (r.deposit_pp or 0) * req.party_size
        if total:
            msg = (
                f"Deposit for {r.name}: ${r.deposit_pp:g} per person x {req.party_size} = ${total:,.2f}. "
                "Cancellation policy: needs a decision (not in the sample file)."
            )
            if not self.approve_deposit(msg, total):
                raise GuardrailError("Deposit not approved. Nothing was charged or booked.")
            if self.card_declines:
                raise CardDeclined("The card was declined (simulated). Not retrying. Ask how to proceed.")

        conf = f"SIM-{self._next}"
        self._next += 1
        b = Booking(conf, r.name, r.address, req.date, time, req.party_size, total, note)
        self.bookings[conf] = b
        return b

    # ------------------------------------------------------------ invites

    def send_invite(self, confirmation: str, *, simulate_failure: bool = False) -> dict:
        conf = confirmation.replace("(simulated)", "").strip()
        b = self.bookings.get(conf)
        if not b:
            raise GuardrailError("No confirmed booking with that number, so no invite was sent.")
        if not self.invitees:
            raise GuardrailError("No invitee emails were given with the search.")
        if simulate_failure:
            return {"sent": False, "message": "Invite failed (simulated). The booking still stands. Retry?"}
        b.invite_sent = True
        return {
            "sent": True,
            "to": list(self.invitees),
            "invite": {
                "title": f"Dinner at {b.restaurant_name}",
                "where": b.address,
                "when": f"{fmt_date(b.date)} at {fmt_time(b.time)}",
                "party_size": b.party_size,
                "confirmation": f"{b.confirmation} (simulated)",
            },
            "note": "Invite simulated. Real Google Calendar invites: LIVE LATER.",
        }
