"""Live restaurant data from OpenStreetMap. Free: no account, key or card.

Nominatim turns the area text into coordinates; Overpass returns the
restaurants around that point. OpenStreetMap has names, addresses, cuisines,
opening hours and diet tags, but no star ratings and no prices, so those score
a neutral value and are flagged in the fit notes.

Data (c) OpenStreetMap contributors, ODbL. Be polite to the public servers:
one geocode per search, a clear User-Agent, and modest result limits.
"""

from __future__ import annotations

from ..models import Restaurant
from .hours import availability_from_intervals, parse_osm_opening_hours
from .http import Fetch, fetch_json

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
OVERPASS_URL = "https://overpass-api.de/api/interpreter"
ATTRIBUTION = "Restaurant data (c) OpenStreetMap contributors (ODbL)."

_DIET_TAGS = {"diet:vegetarian": "vegetarian", "diet:vegan": "vegan", "diet:gluten_free": "gluten-free"}


class AreaNotFound(LookupError):
    pass


def geocode(area: str, fetch: Fetch = fetch_json) -> tuple[float, float, str]:
    hits = fetch(NOMINATIM_URL, params={"q": area, "format": "jsonv2", "limit": "1"})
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
    data = fetch(OVERPASS_URL, data={"data": overpass_query(lat, lon, radius_m, limit)})
    return [element_to_restaurant(el) for el in data.get("elements", []) if el.get("tags", {}).get("name")]
