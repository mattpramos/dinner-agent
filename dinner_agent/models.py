"""Core data types shared by every part of the agent."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from enum import Enum

WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


class AvailStatus(str, Enum):
    SLOTS = "slots"  # a list of bookable start times
    CLOSED = "closed"  # restaurant does not open that day
    FULL = "full"  # open, but nothing bookable
    UNKNOWN = "unknown"  # availability not recorded


@dataclass(frozen=True)
class DayAvailability:
    status: AvailStatus
    slots: tuple[dt.time, ...] = ()

    @classmethod
    def unknown(cls) -> "DayAvailability":
        return cls(AvailStatus.UNKNOWN)


@dataclass(frozen=True)
class Restaurant:
    id: str
    name: str
    cuisines: tuple[str, ...]
    address: str
    availability: dict[str, DayAvailability]  # keyed by WEEKDAYS
    rating: float | None = None
    review_count: int | None = None
    adjusted_score: float | None = None
    price_tier: int | None = None  # 1..4 ($..$$$$); None = unknown
    deposit_pp: float | None = None
    online_max: int | None = None
    dietary_tags: tuple[str, ...] = ()
    source: str = "sample"
    url: str | None = None
    # True when slots were generated from opening hours, not a reservation system.
    availability_simulated: bool = False

    def day(self, weekday: str) -> DayAvailability:
        return self.availability.get(weekday, DayAvailability.unknown())


@dataclass(frozen=True)
class SearchRequest:
    party_size: int
    date: dt.date
    time: dt.time
    cuisines: tuple[str, ...]
    budget_pp: float
    dietary: tuple[str, ...] = ()

    @property
    def weekday(self) -> str:
        return WEEKDAYS[self.date.weekday()]


@dataclass
class ScoredRestaurant:
    restaurant: Restaurant
    compatibility: float
    components: dict[str, float]
    nearby_slots: tuple[dt.time, ...]
    exact_time_available: bool
    effective_tier: int | None
    fit_notes: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass
class Exclusion:
    restaurant: Restaurant
    reason: str  # "availability" or "party_size"
    detail: str


@dataclass
class SearchResult:
    request: SearchRequest
    ranked: list[ScoredRestaurant]
    excluded: list[Exclusion]

    @property
    def main_exclusion_reason(self) -> str | None:
        if not self.excluded:
            return None
        counts: dict[str, int] = {}
        for e in self.excluded:
            counts[e.reason] = counts.get(e.reason, 0) + 1
        return max(sorted(counts), key=lambda k: counts[k])
