"""Context Engine: collects data from the outbound apps (via MCP-style connectors),
processes it into chunks, embeds it and serves vector search for the reasoning engine."""
import json
from collections import Counter

from sqlalchemy import delete, select

from .connectors import gcalendar, github, gdrive, gmail, slack
from .db import ContextChunk, log_activity
from .messages import APP_NAMES, describe_tool_error, join_names
from .descope_outbound import NotConnected, get_access_token
from .llm import cosine, embed_query, embed_texts

CHUNK = 1500


def _chunks(source, ref, title, text):
    text = (text or "").strip()
    if not text:
        return []
    parts = [text[i:i + CHUNK] for i in range(0, len(text), CHUNK - 200)][:6]
    return [{"source": source, "ref": ref, "title": title + (f" (part {n + 1})" if len(parts) > 1 else ""),
             "text": p} for n, p in enumerate(parts)]


def _collect_github(token):
    out = []
    repos = github.list_repos(token, 12)
    out += _chunks("github", "repos", "GitHub repositories overview", "\n".join(
        f"- {r['full_name']} [{r['language']}] stars={r['stars']} open_issues={r['open_issues']} "
        f"updated={r['updated_at']}: {r['description'] or ''}" for r in repos))
    for r in repos[:5]:
        name = r["full_name"]
        try:
            d = github.get_repo(token, name)
            out += _chunks("github", d["url"], f"Repo {name}",
                           f"Repository {name}\nDescription: {d['description']}\nLanguages: {json.dumps(d['languages'])}"
                           f"\nTopics: {d['topics']}\n\nREADME:\n{d['readme']}")
            commits = github.list_commits(token, name, 15)
            out += _chunks("github", f"{d['url']}/commits", f"Recent commits in {name}", "\n".join(
                f"{c['date']} {c['author']}: {c['message']} ({c['sha']})" for c in commits))
            issues = github.list_issues(token, name, "open", 15)
            if issues:
                out += _chunks("github", f"{d['url']}/issues", f"Open issues/PRs in {name}", "\n".join(
                    f"#{i['number']} {'PR' if i['is_pr'] else 'Issue'} '{i['title']}' by {i['user']} "
                    f"labels={i['labels']}: {i['body']}" for i in issues))
        except Exception as e:  # noqa: BLE001
            print(f"[context] github {name}: {e}")
    return out


def _collect_gdrive(token):
    out = []
    files = gdrive.list_files(token, 20)
    out += _chunks("gdrive", "drive", "Google Drive recent files", "\n".join(
        f"- {f['name']} ({f['mimeType']}) modified {f['modified']} {f['url']}" for f in files))
    readable = [f for f in files if f["mimeType"].startswith("application/vnd.google-apps.")
                or f["mimeType"].startswith("text/")][:8]
    for f in readable:
        try:
            d = gdrive.read_file(token, f["id"])
            out += _chunks("gdrive", f["url"] or f["id"], f"Drive: {f['name']}", d["content"])
        except Exception as e:  # noqa: BLE001
            print(f"[context] drive {f['name']}: {e}")
    return out


def _collect_slack(token):
    out = []
    chans = slack.list_channels(token, 100)
    out += _chunks("slack", "channels", "Slack channels", "\n".join(
        f"- #{c['name']} members={c['members']} topic={c['topic']} purpose={c['purpose']}" for c in chans))
    for c in [c for c in chans if c["is_member"]][:8]:
        try:
            msgs = slack.read_channel(token, c["id"], 40)
            out += _chunks("slack", f"#{c['name']}", f"Slack #{c['name']} recent conversation", "\n".join(
                f"{m['user']}: {m['text']}" for m in reversed(msgs)))
        except Exception as e:  # noqa: BLE001
            print(f"[context] slack #{c['name']}: {e}")
    return out


def _collect_gmail(token):
    msgs = gmail.list_messages(token, "in:inbox newer_than:14d", 25)
    out = _chunks("gmail", "inbox", "Gmail inbox (last 14 days)", "\n".join(
        f"- {m['date']} from {m['from']}: {m['subject']}{' [unread]' if m['unread'] else ''} — {m['snippet']}"
        for m in msgs))
    for m in msgs[:6]:
        try:
            d = gmail.read_message(token, m["id"])
            out += _chunks("gmail", d["url"], f"Email: {d['subject']}",
                           f"From: {d['from']}\nTo: {d['to']}\nDate: {d['date']}\n\n{d['body']}")
        except Exception as e:  # noqa: BLE001
            print(f"[context] gmail {m['id']}: {e!r}")
    return out


def _collect_gcalendar(token):
    events = gcalendar.list_events(token, days_ahead=14, days_back=7, limit=50)
    return _chunks("gcalendar", "calendar", "Google Calendar (past week and next two weeks)", "\n".join(
        f"- {e['start']} → {e['end']}: {e['title']}"
        f"{' @ ' + e['location'] if e['location'] else ''}"
        f"{' | attendees: ' + ', '.join(e['attendees']) if e['attendees'] else ''}"
        f"{' | ' + e['description'] if e['description'] else ''}" for e in events) or "No events in this period.")


COLLECTORS = {"github": _collect_github, "gdrive": _collect_gdrive, "slack": _collect_slack,
              "gmail": _collect_gmail, "gcalendar": _collect_gcalendar}


def sync(db, user_id: str, providers: list[str] | None = None, prefer_embed: str | None = None) -> dict:
    """Sync every connected app. Apps that aren't connected are skipped (they're optional)."""
    report = {}
    for p in providers or list(COLLECTORS):
        name = APP_NAMES[p]
        try:
            token = get_access_token(p, user_id)
        except NotConnected as e:
            report[p] = {"status": "skipped", "message": e.detail if e.state != "not_connected"
                         else f"Skipped — {name} isn't connected."}
            continue
        try:
            chunks = COLLECTORS[p](token)
            vecs, kind = embed_texts([f"{c['title']}\n{c['text']}" for c in chunks], prefer_embed) if chunks else ([], "hash")
            db.execute(delete(ContextChunk).where(ContextChunk.user_id == user_id, ContextChunk.source == p))
            db.add_all(ContextChunk(user_id=user_id, embedding=v, embed_kind=kind, **c) for c, v in zip(chunks, vecs))
            db.commit()
            report[p] = {"status": "ok", "chunks": len(chunks), "embedding": kind,
                         "message": f"Indexed {len(chunks)} item{'s' if len(chunks) != 1 else ''} from {name}."}
        except Exception as e:  # noqa: BLE001
            db.rollback()
            print(f"[context] sync {p} failed: {e!r}")
            report[p] = {"status": "error", "message": describe_tool_error(p, e)}

    done = [f"{APP_NAMES[p]} ({r['chunks']} items)" for p, r in report.items() if r["status"] == "ok"]
    failed = [APP_NAMES[p] for p, r in report.items() if r["status"] == "error"]
    if done:
        msg = "Synced " + join_names(done) + "."
    else:
        msg = "Nothing was synced — connect at least one app first." if not failed else "Sync didn't complete."
    if failed:
        msg += f" {join_names(failed)} couldn't be synced."
    log_activity(db, user_id, "sync", msg, report)
    return report


def search(db, user_id: str, query: str, k: int = 6, source: str | None = None) -> list[dict]:
    q = select(ContextChunk).where(ContextChunk.user_id == user_id)
    if source:
        q = q.where(ContextChunk.source == source)
    rows = db.execute(q).scalars().all()
    if not rows:
        return []
    results = []
    for kind in Counter(r.embed_kind for r in rows):
        try:
            qv = embed_query(query, kind)
        except Exception as e:  # noqa: BLE001
            print(f"[context] query embed {kind} failed: {e}")
            continue
        for r in rows:
            if r.embed_kind == kind and r.embedding:
                results.append((cosine(qv, r.embedding), r))
    results.sort(key=lambda x: x[0], reverse=True)
    return [{"score": round(s, 3), "source": r.source, "title": r.title, "ref": r.ref, "text": r.text}
            for s, r in results[:k]]


def stats(db, user_id: str) -> dict:
    rows = db.execute(select(ContextChunk.source, ContextChunk.embed_kind, ContextChunk.created_at)
                      .where(ContextChunk.user_id == user_id)).all()
    by = Counter(r[0] for r in rows)
    last = max((r[2] for r in rows), default=None)
    return {"total": len(rows), "by_source": dict(by), "embedding": sorted({r[1] for r in rows}),
            "last_sync": last.isoformat() if last else None}
