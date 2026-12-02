"""Live observability for Brownie Challenge 3.

Every real HTTP request that reaches the API is recorded by a middleware (method, route,
status, latency, an anonymous client id). Nothing is simulated and nothing is written to the
database: the numbers live in memory and describe actual traffic since the server started.
"""
import hashlib
import threading
import time
from collections import deque

import jwt
from fastapi import APIRouter, Request

router = APIRouter()

_WINDOW = 60 * 60          # keep one hour of request events
_ACTIVE = 5 * 60           # a client is "active" if seen in the last 5 minutes
_events: deque = deque(maxlen=50_000)
_lock = threading.Lock()
_started = time.time()
_SKIP = ("/api/observability",)  # don't let the dashboard's own polling inflate the numbers


def _client_id(request: Request) -> tuple[str, bool]:
    """Anonymous id: hashed Descope user id when signed in, else hashed IP + user agent."""
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        try:
            sub = jwt.decode(auth.split(" ", 1)[1], options={"verify_signature": False}).get("sub")
            if sub:
                return "u-" + hashlib.sha1(sub.encode()).hexdigest()[:10], True
        except Exception:
            pass
    ip = request.headers.get("x-forwarded-for", request.client.host if request.client else "?").split(",")[0]
    raw = ip.strip() + "|" + request.headers.get("user-agent", "")
    return "d-" + hashlib.sha1(raw.encode()).hexdigest()[:10], False


async def metrics_middleware(request: Request, call_next):
    path = request.url.path
    if request.method == "OPTIONS" or not path.startswith("/api") or path.startswith(_SKIP):
        return await call_next(request)
    start = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        ms = (time.perf_counter() - start) * 1000
        route = request.scope.get("route")
        cid, signed_in = _client_id(request)
        with _lock:
            _events.append({"t": time.time(), "method": request.method,
                            "route": getattr(route, "path", path), "status": status,
                            "ms": round(ms, 1), "client": cid, "user": signed_in})


def _pct(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    return round(s[min(len(s) - 1, int(round(p / 100 * (len(s) - 1))))], 1)


@router.get("/api/observability/metrics")
def metrics(window: int = 15):
    """Aggregates over the last `window` minutes (1-60), plus a per-minute series and live log."""
    window = max(1, min(60, window))
    now = time.time()
    with _lock:
        while _events and _events[0]["t"] < now - _WINDOW:
            _events.popleft()
        evs = [e for e in _events if e["t"] >= now - window * 60]
    errors = [e for e in evs if e["status"] >= 400]
    lat = [e["ms"] for e in evs]
    active = {e["client"] for e in evs if e["t"] >= now - _ACTIVE}
    active_users = {e["client"] for e in evs if e["t"] >= now - _ACTIVE and e["user"]}

    base = int(now // 60) * 60
    series = []
    for i in range(window - 1, -1, -1):
        lo = base - i * 60
        b = [e for e in evs if lo <= e["t"] < lo + 60]
        bl = [e["ms"] for e in b]
        series.append({"minute": lo, "requests": len(b), "errors": sum(e["status"] >= 400 for e in b),
                       "avg_ms": round(sum(bl) / len(bl), 1) if bl else 0, "p95_ms": _pct(bl, 95)})

    routes: dict[str, dict] = {}
    for e in evs:
        r = routes.setdefault(f'{e["method"]} {e["route"]}', {"count": 0, "errors": 0, "ms": []})
        r["count"] += 1
        r["errors"] += e["status"] >= 400
        r["ms"].append(e["ms"])
    top = sorted(({"route": k, "count": v["count"], "errors": v["errors"],
                   "avg_ms": round(sum(v["ms"]) / len(v["ms"]), 1), "p95_ms": _pct(v["ms"], 95)}
                  for k, v in routes.items()), key=lambda x: -x["count"])[:10]

    last_min = [e for e in evs if e["t"] >= now - 60]
    return {
        "generated_at": now, "uptime_s": round(now - _started), "window_min": window,
        "requests_total": len(evs), "requests_last_min": len(last_min),
        "rpm_avg": round(len(evs) / window, 2),
        "errors_total": len(errors), "error_rate": round(len(errors) / len(evs) * 100, 2) if evs else 0,
        "status_classes": {k: sum(1 for e in evs if str(e["status"])[0] == k[0]) for k in ("2xx", "3xx", "4xx", "5xx")},
        "avg_ms": round(sum(lat) / len(lat), 1) if lat else 0, "p95_ms": _pct(lat, 95), "p50_ms": _pct(lat, 50),
        "active_clients": len(active), "active_users": len(active_users),
        "series": series, "routes": top,
        "recent": [{k: e[k] for k in ("t", "method", "route", "status", "ms", "client")} for e in reversed(evs[-40:])],
    }
