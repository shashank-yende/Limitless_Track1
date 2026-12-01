from datetime import datetime, timedelta, timezone

import httpx

from .registry import S, tool, truncate

API = "https://www.googleapis.com/calendar/v3"


def _h(token):
    return {"Authorization": f"Bearer {token}"}


def _event(e) -> dict:
    start, end = e.get("start", {}), e.get("end", {})
    return {"id": e["id"], "title": e.get("summary") or "(no title)",
            "start": start.get("dateTime") or start.get("date"), "end": end.get("dateTime") or end.get("date"),
            "all_day": "date" in start and "dateTime" not in start,
            "location": e.get("location"), "meet_link": e.get("hangoutLink"),
            "attendees": [a.get("email") for a in e.get("attendees", [])][:15],
            "organizer": (e.get("organizer") or {}).get("email"),
            "description": truncate(e.get("description"), 500), "url": e.get("htmlLink")}


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


@tool("calendar_list_events", "gcalendar",
      "List events on the user's primary Google Calendar. Defaults to the next 7 days.",
      {"days_ahead": S("How many days ahead to look (default 7)", "integer"),
       "days_back": S("How many days back to include (default 0)", "integer"),
       "query": S("Optional text to search in events"), "limit": S("Max events (default 25)", "integer")})
def list_events(token, days_ahead: int = 7, days_back: int = 0, query: str | None = None, limit: int = 25):
    now = datetime.now(timezone.utc)
    params = {"timeMin": _iso(now - timedelta(days=int(days_back))), "timeMax": _iso(now + timedelta(days=int(days_ahead))),
              "singleEvents": "true", "orderBy": "startTime", "maxResults": min(int(limit), 100)}
    if query:
        params["q"] = query
    r = httpx.get(f"{API}/calendars/primary/events", headers=_h(token), params=params, timeout=20)
    r.raise_for_status()
    return [_event(e) for e in r.json().get("items", [])]


@tool("calendar_create_event", "gcalendar",
      "Create a Google Calendar event, optionally with a Google Meet link and invitees (requires user approval). "
      "Use ISO 8601 date-times with timezone offset, e.g. 2026-12-05T15:00:00+05:30.",
      {"title": S("Event title"), "start": S("Start date-time (ISO 8601)"), "end": S("End date-time (ISO 8601)"),
       "description": S("Optional description / agenda"),
       "attendees": {"type": "array", "items": {"type": "string"}, "description": "Invitee emails"},
       "add_meet": S("Add a Google Meet link", "boolean")},
      ["title", "start", "end"], write=True)
def create_event(token, title: str, start: str, end: str, description: str = "", attendees: list | None = None,
                 add_meet: bool = True):
    body = {"summary": title, "description": description,
            "start": {"dateTime": start}, "end": {"dateTime": end},
            "attendees": [{"email": a} for a in (attendees or [])]}
    params = {"sendUpdates": "all" if attendees else "none"}
    if add_meet:
        body["conferenceData"] = {"createRequest": {"requestId": f"sk-{int(datetime.now().timestamp())}",
                                                    "conferenceSolutionKey": {"type": "hangoutsMeet"}}}
        params["conferenceDataVersion"] = 1
    r = httpx.post(f"{API}/calendars/primary/events", headers=_h(token), params=params, json=body, timeout=20)
    r.raise_for_status()
    e = r.json()
    return {"id": e["id"], "url": e.get("htmlLink"), "meet_link": e.get("hangoutLink")}
