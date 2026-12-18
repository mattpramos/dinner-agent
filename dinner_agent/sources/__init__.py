"""Restaurant data sources: sample CSV (default), OpenStreetMap, Google (opt-in)."""

from __future__ import annotations

from ..models import Restaurant

SOURCES = ("sample", "osm", "google")


def get_restaurants(source: str = "sample", *, area: str | None = None, cuisines: tuple[str, ...] = ()) -> list[Restaurant]:
    if source == "sample":
        from . import sample

        return sample.load()
    if not area:
        raise ValueError(f"The '{source}' source needs an area, e.g. 'Hyde Park, Chicago'.")
    if source == "osm":
        from . import osm

        return osm.load(area)
    if source == "google":
        from . import google_places

        return google_places.load(area, cuisines)
    raise ValueError(f"Unknown source '{source}'. Choose from: {', '.join(SOURCES)}.")
