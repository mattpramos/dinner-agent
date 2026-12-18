"""Turn opening hours into simulated bookable start times.

Live sources know when a restaurant is open, not which tables are free. We
generate a start time every 30 minutes from opening until 90 minutes before
closing (room for the meal) and mark the result as simulated.
"""

from __future__ import annotations

import datetime as dt
import re

from ..models import WEEKDAYS, AvailStatus, DayAvailability

MEAL_MINUTES = 90
SLOT_STEP = 30

Intervals = dict[str, list[tuple[int, int]]]  # weekday -> [(open_min, close_min)], close may exceed 1440


def slots_for_day(intervals: list[tuple[int, int]]) -> DayAvailability:
    if not intervals:
        return DayAvailability(AvailStatus.CLOSED)
    slots: set[dt.time] = set()
    for open_m, close_m in intervals:
        start = -(-open_m // SLOT_STEP) * SLOT_STEP  # round up to the next :00/:30
        for m in range(start, close_m - MEAL_MINUTES + 1, SLOT_STEP):
            if m < 24 * 60:
                slots.add(dt.time(m // 60, m % 60))
    if not slots:
        return DayAvailability(AvailStatus.FULL)  # open, but never long enough for a meal
    return DayAvailability(AvailStatus.SLOTS, tuple(sorted(slots)))


def availability_from_intervals(iv: Intervals | None) -> dict[str, DayAvailability]:
    if iv is None:
        return {d: DayAvailability.unknown() for d in WEEKDAYS}
    return {d: slots_for_day(iv.get(d, [])) for d in WEEKDAYS}


# ---------------------------------------------------------------- OpenStreetMap opening_hours

_OSM_DAYS = {"Mo": 0, "Tu": 1, "We": 2, "Th": 3, "Fr": 4, "Sa": 5, "Su": 6}
_TIME_RANGE = re.compile(r"^(\d{1,2}):(\d{2})-(\d{1,2}):(\d{2})$")
_HOLIDAY_TOKENS = {"PH", "SH"}
# Rules are separated by ";" or "||", and in practice often by ", " right after a
# time ("Tu-We 07:00-14:30, Th-Sa 07:00-21:00"). A comma between day names
# ("Su-Mo,We-Th") is a day list, not a rule break, so only split after a digit.
_RULE_SPLIT = re.compile(r";|\|\||(?<=\d),\s*(?=(?:Mo|Tu|We|Th|Fr|Sa|Su|PH|SH)\b)")
_DAY_TOKEN = re.compile(r"^(Mo|Tu|We|Th|Fr|Sa|Su)(?:-(Mo|Tu|We|Th|Fr|Sa|Su))?$")


def _parse_days(spec: str) -> list[int] | None:
    days: list[int] = []
    parts = [p.strip() for p in spec.split(",")]
    if all(p in _HOLIDAY_TOKENS for p in parts):
        return None
    for part in parts:
        if part in _HOLIDAY_TOKENS:  # "Mo-Su,PH": keep the weekdays, ignore holidays
            continue
        m = _DAY_TOKEN.match(part)
        if not m:
            return None
        a = _OSM_DAYS[m.group(1)]
        b = _OSM_DAYS[m.group(2)] if m.group(2) else a
        i = a
        while True:  # ranges may wrap, e.g. Fr-Mo
            days.append(i)
            if i == b:
                break
            i = (i + 1) % 7
    return days


def _parse_times(spec: str) -> list[tuple[int, int]] | None:
    out: list[tuple[int, int]] = []
    for part in spec.split(","):
        part = part.strip()
        if part.endswith("+"):  # open end: unknown close, skip
            continue
        m = _TIME_RANGE.match(part)
        if not m:
            return None
        o = int(m.group(1)) * 60 + int(m.group(2))
        c = int(m.group(3)) * 60 + int(m.group(4))
        if c <= o:
            c += 24 * 60  # closes after midnight
        out.append((o, c))
    return out


def parse_osm_opening_hours(value: str | None) -> Intervals | None:
    """Parse the common subset of OSM opening_hours. Returns None if unsure.

    Handles: "24/7", "Mo-Fr 11:00-22:00; Sa,Su 12:00-23:00", "Tu off",
    split shifts "11:00-14:00,17:00-22:00", and rules with no day list.
    Public-holiday rules (PH) are ignored. Anything else (months, weeks,
    comments, sunrise...) returns None so the caller shows "not listed".
    """
    if not value or not value.strip():
        return None
    value = value.strip()
    if value == "24/7":
        return {d: [(0, 24 * 60)] for d in WEEKDAYS}

    result: Intervals = {}
    for rule in _RULE_SPLIT.split(value):
        rule = rule.strip()
        if not rule or rule.startswith(("PH", "SH")):
            continue
        tokens = rule.split(None, 1)
        if _parse_days(tokens[0]) is not None:
            days = _parse_days(tokens[0])
            rest = tokens[1].strip() if len(tokens) > 1 else ""
        else:
            days, rest = list(range(7)), rule
        if rest.lower() in ("off", "closed"):
            times: list[tuple[int, int]] | None = []
        elif rest == "":
            times = [(0, 24 * 60)]
        else:
            times = _parse_times(rest)
        if times is None:
            return None
        for d in days:  # later rules override earlier ones for the same day
            result[WEEKDAYS[d]] = list(times)
    return result or None
