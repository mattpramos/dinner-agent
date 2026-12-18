"""Load the fictional demo data in data/sample_restaurants.csv."""

from __future__ import annotations

import csv
import datetime as dt
from pathlib import Path

from ..models import WEEKDAYS, AvailStatus, DayAvailability, Restaurant

DEFAULT_PATH = Path(__file__).resolve().parents[2] / "data" / "sample_restaurants.csv"


def parse_time(s: str) -> dt.time:
    h, m = s.strip().split(":")
    return dt.time(int(h), int(m))


def parse_avail(cell: str | None) -> DayAvailability:
    cell = (cell or "").strip()
    if not cell:
        return DayAvailability.unknown()
    if cell.upper() == "CLOSED":
        return DayAvailability(AvailStatus.CLOSED)
    if cell.upper() == "FULL":
        return DayAvailability(AvailStatus.FULL)
    slots = tuple(sorted(parse_time(t) for t in cell.split(";") if t.strip()))
    return DayAvailability(AvailStatus.SLOTS, slots)


def _num(s: str | None, cast=float):
    s = (s or "").strip()
    return cast(s) if s else None


def load(path: str | Path = DEFAULT_PATH) -> list[Restaurant]:
    """Read every row. fri_hours and test_note are reference-only and ignored."""
    out: list[Restaurant] = []
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            tier = (row.get("price_tier") or "").strip()
            out.append(
                Restaurant(
                    id=row["id"].strip(),
                    name=row["name"].strip(),
                    cuisines=(row["cuisine"].strip(),),
                    address=row["address"].strip(),
                    availability={d: parse_avail(row.get(f"avail_{d}")) for d in WEEKDAYS},
                    rating=_num(row.get("rating")),
                    review_count=_num(row.get("review_count"), int),
                    adjusted_score=_num(row.get("adjusted_score")),
                    price_tier=len(tier) if tier else None,
                    deposit_pp=_num(row.get("deposit_pp")),
                    online_max=_num(row.get("online_max"), int),
                    dietary_tags=tuple(
                        t.strip().lower() for t in (row.get("dietary_tags") or "").split(";") if t.strip()
                    ),
                    source="sample",
                )
            )
    return out
