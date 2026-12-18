import datetime as dt

import pytest

from dinner_agent.models import SearchRequest
from dinner_agent.sources import sample

TODAY = dt.date(2026, 12, 18)
FRIDAY = dt.date(2027, 1, 15)
SATURDAY = dt.date(2027, 1, 16)
SEVEN_PM = dt.time(19, 0)


@pytest.fixture(scope="session")
def restaurants():
    return sample.load()


def make_request(**overrides) -> SearchRequest:
    """Base scenario S1: party of 5, Fri 7:00 pm, Italian or Thai, $30/person."""
    base = dict(
        party_size=5,
        date=FRIDAY,
        time=SEVEN_PM,
        cuisines=("Italian", "Thai"),
        budget_pp=30,
        dietary=(),
    )
    base.update(overrides)
    return SearchRequest(**base)
