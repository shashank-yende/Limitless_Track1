"""Who is connected? Fetches the account behind each outbound-app token (cached briefly)."""
import time

import httpx

_cache: dict[tuple[str, str], tuple[float, dict | None]] = {}


def _get(url, token, **params):
    r = httpx.get(url, headers={"Authorization": f"Bearer {token}", "User-Agent": "sahakarya"}, params=params, timeout=10)
    r.raise_for_status()
    return r.json()


def _fetch(provider: str, token: str) -> dict | None:
    if provider == "github":
        u = _get("https://api.github.com/user", token)
        return {"label": "GitHub ID", "value": u.get("login"), "name": u.get("name"), "url": u.get("html_url"),
                "avatar": u.get("avatar_url")}
    if provider == "gdrive":
        u = _get("https://www.googleapis.com/drive/v3/about", token, fields="user(emailAddress,displayName,photoLink)")["user"]
        return {"label": "Google account", "value": u.get("emailAddress"), "name": u.get("displayName"),
                "avatar": u.get("photoLink")}
    if provider == "gmail":
        u = _get("https://gmail.googleapis.com/gmail/v1/users/me/profile", token)
        return {"label": "Gmail address", "value": u.get("emailAddress")}
    if provider == "gcalendar":
        u = _get("https://www.googleapis.com/calendar/v3/calendars/primary", token)
        return {"label": "Calendar", "value": u.get("id"), "name": u.get("summary")}
    if provider == "slack":
        r = httpx.post("https://slack.com/api/auth.test", headers={"Authorization": f"Bearer {token}"}, timeout=10).json()
        if not r.get("ok"):
            return None
        host = (r.get("url") or "").replace("https://", "").rstrip("/")
        return {"label": "Slack workspace", "value": r.get("team"), "name": host, "url": r.get("url")}
    return None


def account(provider: str, user_id: str, token: str) -> dict | None:
    key = (provider, user_id)
    hit = _cache.get(key)
    if hit and hit[0] > time.time():
        return hit[1]
    try:
        info = _fetch(provider, token)
    except Exception as e:  # noqa: BLE001 - identity is nice-to-have, never break the status call
        print(f"[identity] {provider}: {e!r}")
        info = None
    _cache[key] = (time.time() + (600 if info else 60), info)
    return info


def forget(provider: str, user_id: str):
    _cache.pop((provider, user_id), None)
