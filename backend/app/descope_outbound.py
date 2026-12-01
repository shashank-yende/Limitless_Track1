"""Fetch per-user OAuth tokens for Descope Outbound Apps (same approach as the reference repo)."""
import time

import httpx

from .config import (DESCOPE_BASE_URL, DESCOPE_MANAGEMENT_KEY,
                     DESCOPE_PROJECT_ID, OUTBOUND_APPS)


APP_NAMES = {"github": "GitHub", "gdrive": "Google Drive", "slack": "Slack",
             "gmail": "Gmail", "gcalendar": "Google Calendar"}


class NotConnected(Exception):
    """state: not_connected | expired | unavailable | setup"""

    def __init__(self, provider: str, detail: str = "", state: str = "not_connected"):
        name = APP_NAMES.get(provider, provider)
        detail = detail or f"{name} isn't connected yet. Connecting it is optional."
        super().__init__(detail)
        self.provider, self.state, self.detail = provider, state, detail


_cache: dict[tuple[str, str], tuple[str, float]] = {}
_granted: dict[tuple[str, str], list[str]] = {}
_app_scopes: tuple[float, dict] = (0.0, {})
# Not real OAuth scopes for these providers; ignore them when comparing.
_IGNORED_SCOPES = {"read", "write", "view"}


def configured_scopes() -> dict[str, list[str]]:
    """Scopes each outbound app requests in Descope (cached for 5 minutes)."""
    global _app_scopes
    if _app_scopes[0] > time.time():
        return _app_scopes[1]
    r = httpx.get(f"{DESCOPE_BASE_URL}/v1/mgmt/outbound/apps",
                  headers={"Authorization": f"Bearer {DESCOPE_PROJECT_ID}:{DESCOPE_MANAGEMENT_KEY}"}, timeout=15)
    r.raise_for_status()
    data = {a["id"]: list(a.get("defaultScopes") or []) for a in r.json().get("apps", [])}
    _app_scopes = (time.time() + 300, data)
    return data


def _short(scope: str) -> str:
    return scope.rsplit("/", 1)[-1]


def missing_scopes(provider: str, user_id: str) -> list[str]:
    """Scopes configured in Descope that this user's token was not granted (needs a reconnect)."""
    try:
        wanted = {_short(s) for s in configured_scopes().get(OUTBOUND_APPS[provider], [])} - _IGNORED_SCOPES
    except Exception:  # noqa: BLE001
        return []
    have = {_short(s) for s in _granted.get((OUTBOUND_APPS[provider], user_id), [])}
    if provider == "gmail" and any("mail.google.com" in s for s in _granted.get((OUTBOUND_APPS[provider], user_id), [])):
        return []  # full mailbox access already covers read, modify, compose and send
    if provider in ("gdrive", "gcalendar", "gmail"):
        # broader Google scopes cover narrower ones (e.g. calendar covers calendar.events)
        wanted = {w for w in wanted if not any(w.startswith(h + ".") or w == h for h in have)}
        return sorted(w for w in wanted if w not in have and "mail.google.com" not in w)
    return sorted(wanted - have)


def _extract(token_json: dict) -> tuple[str | None, float | None]:
    tok = token_json.get("token") if isinstance(token_json.get("token"), dict) else token_json
    access = None
    for k in ("accessToken", "access_token", "token", "tokenString"):
        if isinstance(tok.get(k), str) and tok.get(k):
            access = tok[k]
            break
    exp = tok.get("accessTokenExpiry") or tok.get("expiry")
    try:
        exp = float(exp) if exp else None
    except (TypeError, ValueError):
        exp = None
    return access, exp


def get_access_token(provider: str, user_id: str, force: bool = False) -> str:
    app_id = OUTBOUND_APPS[provider]
    key = (app_id, user_id)
    cached = _cache.get(key)
    if cached and not force and cached[1] > time.time() + 60:
        return cached[0]
    if (not DESCOPE_PROJECT_ID or not DESCOPE_MANAGEMENT_KEY
            or DESCOPE_MANAGEMENT_KEY == "your_descope_management_key"):
        raise NotConnected(provider, "The server isn't set up to talk to Descope yet "
                                     "(DESCOPE_MANAGEMENT_KEY is missing).", "setup")
    r = httpx.post(
        f"{DESCOPE_BASE_URL}/v1/mgmt/outbound/app/user/token/latest",
        headers={"Authorization": f"Bearer {DESCOPE_PROJECT_ID}:{DESCOPE_MANAGEMENT_KEY}"},
        json={"appId": app_id, "userId": user_id, "options": {"withRefreshToken": False}},
        timeout=15,
    )
    name = APP_NAMES.get(provider, provider)
    if r.status_code != 200:
        _cache.pop(key, None)
        if r.status_code == 404:
            raise NotConnected(provider)
        if r.status_code in (401, 403):
            raise NotConnected(provider, "The server's Descope management key was rejected. "
                                         "Check DESCOPE_MANAGEMENT_KEY in backend/.env.", "setup")
        raise NotConnected(provider, f"Descope couldn't confirm the {name} connection right now. "
                                     "Try again shortly.", "unavailable")
    body = r.json()
    tok = body.get("token") if isinstance(body.get("token"), dict) else {}
    if tok.get("lastRefreshError"):
        raise NotConnected(provider, f"Access to {name} has expired. Reconnect to keep using it.", "expired")
    access, exp = _extract(body)
    if not access:
        raise NotConnected(provider)
    _granted[key] = list(tok.get("scopes") or [])
    # Descope refreshes tokens server-side; cache briefly to avoid a call per request.
    _cache[key] = (access, min(exp or 1e18, time.time() + 300))
    return access


def connection_status(user_id: str) -> dict[str, dict]:
    out = {}
    for provider, app_id in OUTBOUND_APPS.items():
        try:
            token = get_access_token(provider, user_id, force=True)
            from .identity import account
            who = account(provider, user_id, token)
            missing = missing_scopes(provider, user_id)
            if missing:
                out[provider] = {"appId": app_id, "connected": True, "state": "needs_update", "missing": missing,
                                 "account": who,
                                 "detail": f"New permissions were added since you connected ({', '.join(missing)}). "
                                           "Reconnect to grant them."}
            else:
                out[provider] = {"appId": app_id, "connected": True, "state": "connected", "account": who}
        except NotConnected as e:
            out[provider] = {"appId": app_id, "connected": False, "state": e.state, "detail": e.detail}
        except httpx.HTTPError:
            out[provider] = {"appId": app_id, "connected": False, "state": "unavailable",
                             "detail": "Couldn't reach Descope to check this connection. Try again shortly."}
    return out


def connected_providers(user_id: str) -> list[str]:
    """Providers the user has connected (uses the short token cache)."""
    ok = []
    for provider in OUTBOUND_APPS:
        try:
            get_access_token(provider, user_id)
            ok.append(provider)
        except (NotConnected, httpx.HTTPError):
            pass
    return ok


def forget(provider: str, user_id: str):
    _cache.pop((OUTBOUND_APPS[provider], user_id), None)


def disconnect(provider: str, user_id: str):
    """Delete this user's stored token for ONE outbound app in Descope (both ids always sent)."""
    app_id = OUTBOUND_APPS[provider]
    if not (app_id and user_id):
        raise ValueError("app id and user id are required")
    r = httpx.delete(f"{DESCOPE_BASE_URL}/v1/mgmt/outbound/user/tokens",
                     headers={"Authorization": f"Bearer {DESCOPE_PROJECT_ID}:{DESCOPE_MANAGEMENT_KEY}"},
                     params={"appId": app_id, "userId": user_id}, timeout=15)
    r.raise_for_status()
    forget(provider, user_id)
    from .identity import forget as forget_identity
    forget_identity(provider, user_id)
