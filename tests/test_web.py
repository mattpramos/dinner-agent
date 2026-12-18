"""The local search page: form handling, free sources only, no network."""

import json
import threading
import urllib.request
from http.server import ThreadingHTTPServer

from conftest import TODAY
from dinner_agent import web
from dinner_agent.sources import sample

FORM = {"source": "sample", "party": "5", "date": "2027-01-15", "time": "19:00", "cuisines": "Italian, Thai", "budget": "30"}


def test_sample_search_matches_engine():
    out = web.run_search(FORM, today=TODAY)
    assert out["results"][0]["name"] == "Golden Orchid Thai" and len(out["results"]) == 5


def test_show_more_pages():
    out = web.run_search({**FORM, "start": 5}, today=TODAY)
    assert out["results"][0]["rank"] == 6


def test_google_is_never_offered():
    called = []
    out = web.run_search({**FORM, "source": "google", "area": "Chicago"}, today=TODAY, loader=lambda *a, **k: called.append(1))
    assert "error" in out and not called


def test_live_source_needs_area_and_handles_network_errors():
    assert "neighborhood" in web.run_search({**FORM, "source": "osm"}, today=TODAY)["error"]

    def offline(*a, **k):
        raise TimeoutError("timed out")

    web._cache.clear()
    out = web.run_search({**FORM, "source": "osm", "area": "Nowhere Special"}, today=TODAY, loader=offline)
    assert "Couldn't reach OpenStreetMap" in out["error"]


def test_osm_results_are_cached_per_area():
    calls = []

    def loader(source, area=None, **k):
        calls.append(area)
        return sample.load()

    web._cache.clear()
    for start in (0, 5):
        web.run_search({**FORM, "source": "osm", "area": "Hyde Park, Chicago", "start": start}, today=TODAY, loader=loader)
    assert calls == ["Hyde Park, Chicago"]
    assert "OpenStreetMap" in web.run_search({**FORM, "source": "osm", "area": "hyde park, chicago"}, today=TODAY, loader=loader)["attribution"]


def test_bad_input_is_an_error_not_a_crash():
    assert "error" in web.run_search({**FORM, "date": "2020-01-01"}, today=TODAY)
    assert "error" in web.run_search({"source": "sample"}, today=TODAY)


def test_server_serves_page_and_api_on_localhost():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), web._Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_port}"
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        assert b"Dinner Agent" in opener.open(base + "/").read()
        req = urllib.request.Request(base + "/api/search", data=json.dumps({**FORM, "date": "2030-01-18"}).encode())
        assert json.loads(opener.open(req).read())["results"]
    finally:
        httpd.shutdown()
