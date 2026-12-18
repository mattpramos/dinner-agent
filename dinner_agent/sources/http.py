"""Tiny stdlib HTTP helper so the core package has no dependencies."""

from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request
from typing import Any, Callable

# The OpenStreetMap servers refuse vague User-Agents (Overpass answers 406), so
# name the app and where it lives. Set DINNER_AGENT_USER_AGENT to add your contact.
DEFAULT_UA = "dinner-agent/1.0 (+https://github.com/mattpramos/dinner-agent)"
Fetch = Callable[..., Any]


def user_agent() -> str:
    return os.environ.get("DINNER_AGENT_USER_AGENT", DEFAULT_UA)


def fetch_json(
    url: str,
    *,
    params: dict[str, str] | None = None,
    data: dict[str, str] | bytes | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 30,
) -> Any:
    if params:
        url = f"{url}?{urllib.parse.urlencode(params)}"
    body = None
    if isinstance(data, dict):
        body = urllib.parse.urlencode(data).encode()
    elif isinstance(data, bytes):
        body = data
    req = urllib.request.Request(url, data=body, headers={"User-Agent": user_agent(), **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))
