import base64
import re
from email.message import EmailMessage
from html import unescape

import httpx

from .registry import S, tool, truncate

API = "https://gmail.googleapis.com/gmail/v1/users/me"


def _h(token):
    return {"Authorization": f"Bearer {token}"}


def _get(token, path, **params):
    r = httpx.get(f"{API}{path}", headers=_h(token), params=params, timeout=20)
    r.raise_for_status()
    return r.json()


def _post(token, path, body):
    r = httpx.post(f"{API}{path}", headers=_h(token), json=body, timeout=20)
    r.raise_for_status()
    return r.json()


def _headers(msg) -> dict:
    return {h["name"].lower(): h["value"] for h in msg.get("payload", {}).get("headers", [])}


def _summary(msg) -> dict:
    h = _headers(msg)
    return {"id": msg["id"], "thread_id": msg.get("threadId"), "from": h.get("from"), "to": h.get("to"),
            "subject": h.get("subject") or "(no subject)", "date": h.get("date"),
            "snippet": unescape(msg.get("snippet", "")), "unread": "UNREAD" in msg.get("labelIds", []),
            "url": f"https://mail.google.com/mail/u/0/#all/{msg.get('threadId', msg['id'])}"}


def _body_text(payload) -> str:
    """Walk the MIME tree; prefer text/plain, fall back to stripped text/html."""
    plain, html = [], []

    def walk(p):
        mime = p.get("mimeType", "")
        data = p.get("body", {}).get("data")
        if data:
            text = base64.urlsafe_b64decode(data + "===").decode("utf-8", "ignore")
            (plain if mime == "text/plain" else html if mime == "text/html" else plain).append(text)
        for part in p.get("parts", []) or []:
            walk(part)

    walk(payload)
    if plain:
        return "\n".join(plain)
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", "\n".join(html), flags=re.S | re.I)
    text = re.sub(r"<br\s*/?>|</p>|</div>", "\n", text, flags=re.I)
    return unescape(re.sub(r"<[^>]+>", " ", text))


def _list(token, query: str, limit: int):
    res = _get(token, "/messages", q=query, maxResults=min(int(limit), 50))
    out = []
    for m in res.get("messages", []):
        full = _get(token, f"/messages/{m['id']}", format="metadata",
                    metadataHeaders=["From", "To", "Subject", "Date"])
        out.append(_summary(full))
    return out


@tool("gmail_list_messages", "gmail",
      "List recent Gmail messages. Supports Gmail search syntax, e.g. 'is:unread', 'from:alice', "
      "'subject:release newer_than:7d'.",
      {"query": S("Gmail search query (default: inbox)"), "limit": S("Max messages (default 15)", "integer")})
def list_messages(token, query: str = "in:inbox", limit: int = 15):
    return _list(token, query or "in:inbox", limit)


@tool("gmail_read_message", "gmail", "Read the full content of one Gmail message by id.",
      {"message_id": S("Message id from gmail_list_messages")}, ["message_id"])
def read_message(token, message_id: str):
    msg = _get(token, f"/messages/{message_id}", format="full")
    return {**_summary(msg), "body": truncate(_body_text(msg.get("payload", {})).strip(), 6000)}


def _raw(to: str, subject: str, body: str, cc: str | None = None) -> str:
    m = EmailMessage()
    m["To"] = to
    if cc:
        m["Cc"] = cc
    m["Subject"] = subject
    m.set_content(body)
    return base64.urlsafe_b64encode(m.as_bytes()).decode()


@tool("gmail_create_draft", "gmail", "Create a Gmail draft (requires user approval). Safer than sending.",
      {"to": S("Recipient email(s), comma separated"), "subject": S("Subject"), "body": S("Plain-text body"),
       "cc": S("Cc email(s), optional")}, ["to", "subject", "body"], write=True)
def create_draft(token, to: str, subject: str, body: str, cc: str | None = None):
    d = _post(token, "/drafts", {"message": {"raw": _raw(to, subject, body, cc)}})
    return {"draft_id": d["id"], "url": "https://mail.google.com/mail/u/0/#drafts"}


@tool("gmail_send_email", "gmail", "Send an email from the user's Gmail (requires user approval).",
      {"to": S("Recipient email(s), comma separated"), "subject": S("Subject"), "body": S("Plain-text body"),
       "cc": S("Cc email(s), optional")}, ["to", "subject", "body"], write=True)
def send_email(token, to: str, subject: str, body: str, cc: str | None = None):
    m = _post(token, "/messages/send", {"raw": _raw(to, subject, body, cc)})
    return {"message_id": m["id"], "url": f"https://mail.google.com/mail/u/0/#sent/{m.get('threadId', m['id'])}"}
