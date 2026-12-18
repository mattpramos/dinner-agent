"""A small local web page for searching: `dinner-agent web`.

Standard library only. It listens on 127.0.0.1 (this computer only), needs no
API key and costs nothing: it offers the free sources (OpenStreetMap and the
sample file), never Google. It ranks restaurants; booking stays in the
terminal tools, where the organizer approves every step.
"""

from __future__ import annotations

import datetime as dt
import json
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import render, scoring
from .models import SearchRequest
from .sources import get_restaurants

WEB_SOURCES = ("osm", "sample")  # free sources only; Google is never offered here
_cache: dict[tuple[str, str], list] = {}
_cache_lock = threading.Lock()


def _restaurants(source: str, area: str, loader=get_restaurants) -> list:
    key = (source, area.strip().lower() if source != "sample" else "")
    with _cache_lock:
        if key not in _cache:
            _cache[key] = loader(source, area=area.strip() or None)
        return _cache[key]


def _split(value) -> tuple[str, ...]:
    if isinstance(value, list):
        items = value
    else:
        items = str(value or "").replace(";", ",").split(",")
    return tuple(s.strip() for s in items if str(s).strip())


def run_search(payload: dict, *, today: dt.date | None = None, loader=get_restaurants) -> dict:
    """Validate the form, rank restaurants and return the same dict the chat agent sees."""
    source = payload.get("source", "osm")
    if source not in WEB_SOURCES:
        return {"error": f"Choose one of: {', '.join(WEB_SOURCES)}."}
    try:
        req = SearchRequest(
            party_size=int(payload["party"]),
            date=dt.date.fromisoformat(payload["date"]),
            time=dt.time.fromisoformat(payload["time"]),
            cuisines=_split(payload.get("cuisines")),
            budget_pp=float(payload["budget"]),
            dietary=_split(payload.get("dietary")),
        )
        scoring.validate_request(req, today or dt.date.today())
        area = str(payload.get("area") or "")
        if source != "sample" and not area.strip():
            return {"error": "Enter a neighborhood and city, e.g. Hyde Park, Chicago."}
        restaurants = _restaurants(source, area, loader)
    except (KeyError, TypeError) as e:
        return {"error": f"Missing or invalid field: {e}"}
    except (ValueError, LookupError, RuntimeError) as e:  # includes "all OSM servers busy"
        return {"error": str(e)}
    except OSError as e:
        return {"error": f"Couldn't reach OpenStreetMap ({e}). Try again in a minute, or use the sample data."}
    result = scoring.search(restaurants, req)
    out = render.result_to_dict(result, int(payload.get("start", 0) or 0), 5)
    out["footer"] = "Scores are provisional. Nothing is booked from this page."
    if source == "osm":
        out["attribution"] = "Restaurant data © OpenStreetMap contributors (ODbL)."
    return out


class _Handler(BaseHTTPRequestHandler):
    server_version = "dinner-agent"

    def _send(self, status: int, body: bytes, ctype: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        if self.path in ("/", "/index.html"):
            self._send(200, PAGE.encode(), "text/html; charset=utf-8")
        elif self.path == "/favicon.ico":
            self._send(204, b"", "image/x-icon")
        else:
            self._send(404, b"Not found", "text/plain")

    def do_POST(self) -> None:  # noqa: N802
        if self.path != "/api/search":
            self._send(404, b"Not found", "text/plain")
            return
        try:
            length = min(int(self.headers.get("Content-Length", 0)), 100_000)
            payload = json.loads(self.rfile.read(length) or b"{}")
            out = run_search(payload if isinstance(payload, dict) else {})
        except json.JSONDecodeError:
            out = {"error": "Bad request."}
        self._send(200, json.dumps(out).encode(), "application/json")

    def log_message(self, *args) -> None:  # keep the terminal quiet
        pass


def serve(port: int = 8765, open_browser: bool = True) -> None:
    httpd = ThreadingHTTPServer(("127.0.0.1", port), _Handler)
    url = f"http://127.0.0.1:{httpd.server_port}/"
    print(f"Dinner Agent is running at {url}  (press Ctrl+C to stop)")
    if open_browser:
        threading.Timer(0.5, webbrowser.open, args=(url,)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        httpd.server_close()


PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Dinner Agent</title>
<style>
  :root { --ink:#1d1d1f; --muted:#6e6e73; --line:#e3e3e8; --accent:#b5452b; --bg:#faf9f7; --ok:#2f7d4f; --warn:#9a6200; }
  * { box-sizing: border-box; }
  body { margin:0; font:16px/1.45 -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; color:var(--ink); background:var(--bg); }
  main { max-width: 760px; margin: 0 auto; padding: 32px 20px 64px; }
  h1 { font-size: 28px; margin: 0 0 4px; }
  .sub { color: var(--muted); margin: 0 0 24px; }
  form { background:#fff; border:1px solid var(--line); border-radius:14px; padding:20px; display:grid; grid-template-columns: repeat(6, 1fr); gap:14px; }
  label { display:flex; flex-direction:column; gap:4px; font-size:13px; font-weight:600; color:var(--muted); }
  input, select { font:inherit; color:var(--ink); padding:9px 10px; border:1px solid var(--line); border-radius:8px; background:#fff; min-width:0; }
  .c2 { grid-column: span 2; } .c3 { grid-column: span 3; } .c6 { grid-column: span 6; }
  button { font:inherit; font-weight:600; border:0; border-radius:10px; padding:11px 18px; cursor:pointer; background:var(--accent); color:#fff; }
  button.secondary { background:#fff; color:var(--ink); border:1px solid var(--line); }
  button:disabled { opacity:.6; cursor:default; }
  #status { margin: 18px 2px; color: var(--muted); }
  #status.error { color: #b00020; }
  .card { background:#fff; border:1px solid var(--line); border-radius:14px; padding:16px 18px; margin:12px 0; }
  .top { display:flex; justify-content:space-between; gap:12px; align-items:baseline; }
  .name { font-size:18px; font-weight:700; margin:0; }
  .name a { color:inherit; text-decoration:none; } .name a:hover { text-decoration:underline; }
  .score { font-weight:700; color:var(--accent); white-space:nowrap; }
  .meta { color:var(--muted); font-size:14px; margin:2px 0 8px; }
  .chips { display:flex; flex-wrap:wrap; gap:6px; margin:6px 0; }
  .chip { font-size:13px; padding:3px 9px; border-radius:999px; background:#f2f2f5; }
  .chip.on { background:#e6f3ea; color:var(--ok); font-weight:600; }
  .note { font-size:14px; margin:4px 0; }
  .warn { font-size:13px; color:var(--warn); margin:2px 0; }
  .foot { color:var(--muted); font-size:13px; margin-top:16px; }
  @media (max-width: 640px) { form { grid-template-columns: 1fr 1fr; } .c2,.c3 { grid-column: span 1; } .c6 { grid-column: span 2; } }
</style>
</head>
<body>
<main>
  <h1>Dinner Agent</h1>
  <p class="sub">Find a restaurant that fits the whole group. Free, nothing gets booked.</p>
  <form id="f">
    <label class="c3">Area<input name="area" value="Hyde Park, Chicago" placeholder="Neighborhood, city"></label>
    <label class="c3">Data<select name="source"><option value="osm">Live: OpenStreetMap</option><option value="sample">Demo: sample restaurants</option></select></label>
    <label class="c2">Date<input type="date" name="date" required></label>
    <label class="c2">Time<input type="time" name="time" value="19:00" step="900" required></label>
    <label class="c2">People<input type="number" name="party" value="4" min="1" max="30" required></label>
    <label class="c3">Cuisines<input name="cuisines" value="Thai, Italian" placeholder="Thai, Italian" required></label>
    <label class="c3">Budget per person ($)<input type="number" name="budget" value="30" min="1" step="1" required></label>
    <label class="c6">Dietary needs (optional)<input name="dietary" placeholder="vegan, gluten-free"></label>
    <div class="c6"><button id="go" type="submit">Find restaurants</button></div>
  </form>
  <div id="status"></div>
  <div id="results"></div>
  <div id="more"></div>
  <p class="foot" id="foot"></p>
</main>
<script>
(() => {
  const f = document.getElementById('f');
  const statusEl = document.getElementById('status');
  const results = document.getElementById('results');
  const more = document.getElementById('more');
  const foot = document.getElementById('foot');
  // Default date: the next Friday.
  const d = new Date(); d.setDate(d.getDate() + ((5 - d.getDay() + 7) % 7 || 7));
  f.date.value = d.toISOString().slice(0, 10);
  f.source.addEventListener('change', () => { f.area.disabled = f.source.value === 'sample'; });

  function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }

  function card(r) {
    const c = el('div', 'card');
    const top = el('div', 'top');
    const name = el('p', 'name');
    const label = r.rank + '. ' + r.name;
    if (r.url && r.url.startsWith('https://')) { const a = el('a', null, label); a.href = r.url; a.target = '_blank'; a.rel = 'noopener'; name.append(a); }
    else name.textContent = label;
    top.append(name, el('span', 'score', Math.round(r.compatibility * 100) + '% match'));
    const rating = r.rating ? r.rating + '★ (' + r.review_count + ' reviews)' : 'no rating';
    c.append(top, el('p', 'meta', [r.cuisine, rating, r.effective_tier === 'unknown' ? 'price unknown' : r.effective_tier, r.address].join(' · ')));
    const chips = el('div', 'chips');
    if (r.listed_times_within_60_min.length) {
      r.listed_times_within_60_min.forEach(t => {
        const [h, m] = t.split(':').map(Number);
        const txt = ((h % 12) || 12) + ':' + String(m).padStart(2, '0') + (h < 12 ? ' am' : ' pm');
        chips.append(el('span', 'chip' + (t === f.time.value ? ' on' : ''), txt));
      });
    } else chips.append(el('span', 'chip', 'times not listed'));
    c.append(chips);
    r.fit_notes.forEach(n => c.append(el('p', 'note', n)));
    if (r.deposit && r.deposit !== 'Deposit: none') c.append(el('p', 'note', r.deposit));
    r.warnings.forEach(w => c.append(el('p', 'warn', '⚠ ' + w)));
    return c;
  }

  let last = null;
  async function search(start) {
    const body = Object.fromEntries(new FormData(f).entries());
    body.source = f.source.value; body.start = start;
    const btn = document.getElementById('go');
    btn.disabled = true;
    statusEl.className = ''; statusEl.textContent = f.source.value === 'osm' ? 'Searching OpenStreetMap… this can take up to a minute.' : 'Searching…';
    if (start === 0) { results.replaceChildren(); foot.textContent = ''; }
    more.replaceChildren();
    try {
      const res = await fetch('/api/search', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
      const data = await res.json();
      if (data.error) { statusEl.className = 'error'; statusEl.textContent = data.error; return; }
      last = data;
      if (!data.results.length) {
        statusEl.textContent = start ? 'No more results.' : 'Nothing fits' + (data.main_exclusion_reason ? ' (most had ' + data.main_exclusion_reason + ')' : '') + '. Try another day, time or party size.';
        return;
      }
      const shown = start + data.results.length;
      statusEl.textContent = data.total_passing + ' restaurants fit. Showing 1-' + shown + '.';
      data.results.forEach(r => results.append(card(r)));
      if (shown < data.total_passing) {
        const b = el('button', 'secondary', 'Show more');
        b.type = 'button';
        b.addEventListener('click', () => search(shown));
        more.append(b);
      }
      foot.textContent = [data.footer, data.attribution || ''].join(' ');
    } catch (e) {
      statusEl.className = 'error'; statusEl.textContent = 'Something went wrong: ' + e;
    } finally { btn.disabled = false; }
  }
  f.addEventListener('submit', e => { e.preventDefault(); search(0); });
})();
</script>
</body>
</html>
"""
