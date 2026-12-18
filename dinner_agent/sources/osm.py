"""Live restaurant data from OpenStreetMap. Free: no account, key or card.

Nominatim turns the area text into coordinates; Overpass returns the
restaurants around that point. OpenStreetMap has names, addresses, cuisines,
opening hours and diet tags, but no star ratings and no prices, so those score
a neutral value and are flagged in the fit notes.

Data (c) OpenStreetMap contributors, ODbL. Be polite to the public servers:
one geocode per search, a clear User-Agent, and modest result limits.
"""

from __future__ import annotations

import os
import time
import urllib.error

from ..models import Restaurant
from .hours import availability_from_intervals, parse_osm_opening_hours
from .http import Fetch, fetch_json

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
OVERPASS_URL = "https://overpass-api.de/api/interpreter"
# Free public Overpass servers that need no key (wiki.openstreetmap.org/wiki/Overpass_API).
# The main one is often overloaded (502/504), so fall back to the others in order.
# Override with DINNER_AGENT_OVERPASS_URLS="https://a/api/interpreter,https://b/api/interpreter".
OVERPASS_URLS = (
    OVERPASS_URL,
    "https://overpass.private.coffee/api/interpreter",
    "https://maps.vk.com/osm/tools/overpass/api/interpreter",
)
_RETRY_STATUS = {429, 500, 502, 503, 504}
OVERPASS_TIMEOUT = 90  # seconds; the busy main server often takes 30-40 s to answer
ATTRIBUTION = "Restaurant data (c) OpenStreetMap contributors (ODbL)."

_DIET_TAGS = {"diet:vegetarian": "vegetarian", "diet:vegan": "vegan", "diet:gluten_free": "gluten-free"}


class AreaNotFound(LookupError):
    pass


class OSMUnavailable(RuntimeError):
    pass


def _retriable(e: Exception) -> bool:
    if isinstance(e, urllib.error.HTTPError):
        return e.code in _RETRY_STATUS
    return isinstance(e, (OSError, ValueError))  # network errors, timeouts, bad JSON


def overpass_urls() -> tuple[str, ...]:
    env = os.environ.get("DINNER_AGENT_OVERPASS_URLS", "")
    urls = tuple(u.strip() for u in env.split(",") if u.strip().startswith("https://"))
    return urls or OVERPASS_URLS


def fetch_overpass(query: str, fetch: Fetch = fetch_json, urls: tuple[str, ...] | None = None) -> dict:
    """Ask each public server in turn until one answers with real data."""
    errors: list[str] = []
    for url in urls or overpass_urls():
        try:
            data = fetch(url, data={"data": query}, timeout=OVERPASS_TIMEOUT)
        except Exception as e:
            if not _retriable(e):
                raise
            errors.append(f"{url.split('/')[2]}: {e}")
            continue
        if "elements" in data and not (data.get("remark") and not data["elements"]):
            return data
        errors.append(f"{url.split('/')[2]}: {data.get('remark', 'no data')}")  # e.g. a server-side timeout
    raise OSMUnavailable(
        "All OpenStreetMap servers are busy right now (" + "; ".join(errors) + "). Try again in a minute, or use the sample data."
    )


def geocode(area: str, fetch: Fetch = fetch_json, retry_wait: float = 2.0) -> tuple[float, float, str]:
    params = {"q": area, "format": "jsonv2", "limit": "1"}
    try:
        hits = fetch(NOMINATIM_URL, params=params)
    except Exception as e:
        if not _retriable(e):
            raise
        time.sleep(retry_wait)  # one polite retry; Nominatim allows 1 request a second
        hits = fetch(NOMINATIM_URL, params=params)
    if not hits:
        raise AreaNotFound(f"OpenStreetMap couldn't find '{area}'. Try a neighborhood and city.")
    h = hits[0]
    return float(h["lat"]), float(h["lon"]), h.get("display_name", area)


def overpass_query(lat: float, lon: float, radius_m: int, limit: int) -> str:
    return (
        "[out:json][timeout:25];"
        f'nwr["amenity"="restaurant"]["name"](around:{radius_m},{lat},{lon});'
        f"out center tags {limit};"
    )


def _address(tags: dict[str, str]) -> str:
    street = " ".join(p for p in (tags.get("addr:housenumber"), tags.get("addr:street")) if p)
    parts = [p for p in (street, tags.get("addr:city")) if p]
    return ", ".join(parts) or "Address not listed"


def element_to_restaurant(el: dict) -> Restaurant:
    tags = el.get("tags", {})
    cuisines = tuple(
        c.strip().replace("_", " ").title() for c in tags.get("cuisine", "").split(";") if c.strip()
    )
    diet = tuple(v for k, v in _DIET_TAGS.items() if tags.get(k) in ("yes", "only"))
    return Restaurant(
        id=f"osm-{el['type']}-{el['id']}",
        name=tags.get("name", "Unnamed"),
        cuisines=cuisines,
        address=_address(tags),
        availability=availability_from_intervals(parse_osm_opening_hours(tags.get("opening_hours"))),
        dietary_tags=diet,
        source="openstreetmap",
        url=f"https://www.openstreetmap.org/{el['type']}/{el['id']}",
        availability_simulated=True,
    )


def load(area: str, *, radius_m: int = 1500, limit: int = 150, fetch: Fetch = fetch_json) -> list[Restaurant]:
    lat, lon, _ = geocode(area, fetch)
    data = fetch_overpass(overpass_query(lat, lon, radius_m, limit), fetch)
    return [element_to_restaurant(el) for el in data.get("elements", []) if el.get("tags", {}).get("name")]
