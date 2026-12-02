import uuid

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel
from sqlalchemy import select

from . import agent, context_engine
from .auth import CurrentUser, current_user, get_db
from .config import FRONTEND_ORIGINS, OUTBOUND_APPS
from .connectors import TOOLS, run_tool
from .db import Activity, ChatMessage, Conversation, PendingAction, init_db, log_activity
from .descope_outbound import NotConnected, connection_status, forget
from .llm import available_providers, check_providers
from .messages import APP_NAMES, describe_tool_error, tool_label

app = FastAPI(title="Sahakarya API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=FRONTEND_ORIGINS, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])


from .collab import router as collab_router  # noqa: E402

app.include_router(collab_router)
from .voice import router as voice_router  # noqa: E402

app.include_router(voice_router)
from .observability import metrics_middleware, router as obs_router  # noqa: E402

app.include_router(obs_router)
app.middleware("http")(metrics_middleware)


@app.on_event("startup")
def _startup():
    init_db()


def _call(user: CurrentUser, name: str, **args):
    try:
        return run_tool(name, user.id, args)
    except NotConnected as e:
        raise HTTPException(409, {"code": "not_connected", "app": e.provider, "message": e.detail})
    except Exception as e:  # noqa: BLE001
        print(f"[api] {name} failed: {e!r}")
        raise HTTPException(502, {"code": "app_error", "message": describe_tool_error(TOOLS[name].provider, e)})


# ---------------- meta / auth ----------------
@app.get("/api/health")
def health():
    return {"ok": True, "llm_providers": available_providers(), "outbound_apps": OUTBOUND_APPS}


@app.get("/api/me")
def me(user: CurrentUser = Depends(current_user)):
    return {"id": user.id, "email": user.email, "name": user.name, "llm_providers": available_providers()}


@app.get("/api/llm/status")
async def llm_status(refresh: bool = False, user: CurrentUser = Depends(current_user)):
    """Which AI providers actually work right now (cached ping; refresh=true re-checks)."""
    if refresh:
        from .llm import _check_cache
        _check_cache.clear()
    return await run_in_threadpool(check_providers)


@app.get("/api/connections")
async def connections(user: CurrentUser = Depends(current_user)):
    return await run_in_threadpool(connection_status, user.id)


@app.post("/api/connections/{provider}/disconnect")
def disconnect_connection(provider: str, user: CurrentUser = Depends(current_user), db=Depends(get_db)):
    from .descope_outbound import disconnect
    from .messages import APP_NAMES as _NAMES
    if provider not in OUTBOUND_APPS:
        raise HTTPException(404, {"code": "not_found", "message": "Unknown app."})
    try:
        disconnect(provider, user.id)
    except Exception as e:  # noqa: BLE001
        print(f"[disconnect] {provider}: {e!r}")
        raise HTTPException(502, {"code": "app_error", "message": "Couldn't disconnect right now. Please try again."})
    log_activity(db, user.id, "connection", f"Disconnected {_NAMES.get(provider, provider)}.")
    return connection_status(user.id)[provider]


@app.post("/api/connections/{provider}/refresh")
def refresh_connection(provider: str, user: CurrentUser = Depends(current_user)):
    if provider not in OUTBOUND_APPS:
        raise HTTPException(404, "unknown provider")
    forget(provider, user.id)
    return connection_status(user.id)[provider]


# ---------------- source browsing (dashboard) ----------------
@app.get("/api/github/overview")
def github_overview(user: CurrentUser = Depends(current_user)):
    return {"me": _call(user, "github_get_me"), "repos": _call(user, "github_list_repos", limit=30)}


@app.get("/api/github/repo")
def github_repo(repo: str, user: CurrentUser = Depends(current_user)):
    return {"repo": _call(user, "github_get_repo", repo=repo),
            "commits": _call(user, "github_list_commits", repo=repo, limit=15),
            "issues": _call(user, "github_list_issues", repo=repo, state="open", limit=15)}


@app.get("/api/gdrive/files")
def gdrive_files(q: str | None = None, user: CurrentUser = Depends(current_user)):
    return _call(user, "gdrive_search_files", query=q) if q else _call(user, "gdrive_list_files", limit=30)


@app.get("/api/gdrive/file/{file_id}")
def gdrive_file(file_id: str, user: CurrentUser = Depends(current_user)):
    return _call(user, "gdrive_read_file", file_id=file_id)


@app.get("/api/slack/channels")
def slack_channels(user: CurrentUser = Depends(current_user)):
    return _call(user, "slack_list_channels", limit=100)


@app.get("/api/slack/channel/{channel}")
def slack_channel(channel: str, user: CurrentUser = Depends(current_user)):
    return _call(user, "slack_read_channel", channel=channel, limit=30)


@app.get("/api/gmail/messages")
def gmail_messages(q: str | None = None, user: CurrentUser = Depends(current_user)):
    return _call(user, "gmail_list_messages", query=q or "in:inbox", limit=25)


@app.get("/api/gmail/message/{message_id}")
def gmail_message(message_id: str, user: CurrentUser = Depends(current_user)):
    return _call(user, "gmail_read_message", message_id=message_id)


@app.get("/api/calendar/events")
def calendar_events(days: int = 14, user: CurrentUser = Depends(current_user)):
    return _call(user, "calendar_list_events", days_ahead=max(1, min(days, 90)), limit=100)


# ---------------- wHACKiest (commit convention + README generator) ----------------
class RepoReq(BaseModel):
    repo: str
    problem_statement: str | None = None
    content: str | None = None


async def _gh(user: CurrentUser, fn, *args):
    from . import whackiest_github as wg
    from .descope_outbound import get_access_token
    try:
        token = get_access_token("github", user.id)
        return await run_in_threadpool(fn, token, *args)
    except NotConnected as e:
        raise HTTPException(409, {"code": "not_connected", "app": "github", "message": e.detail})
    except wg.NeedsPermission as e:
        raise HTTPException(403, {"code": "needs_permission", "scope": e.scope, "message": str(e)})
    except Exception as e:  # noqa: BLE001
        print(f"[whackiest] {getattr(fn, '__name__', fn)} failed: {e!r}")
        raise HTTPException(502, {"code": "app_error", "message": describe_tool_error("github", e)})


@app.get("/api/github/whackiest/status")
async def whackiest_status(repo: str, user: CurrentUser = Depends(current_user)):
    from . import whackiest_github as wg
    return await _gh(user, wg.status, repo)


@app.get("/api/github/whackiest/commits")
async def whackiest_commits(repo: str, limit: int = 8, user: CurrentUser = Depends(current_user)):
    from . import whackiest_github as wg
    return await _gh(user, wg.classify_commits, repo, limit)


@app.post("/api/github/whackiest/readme/preview")
async def whackiest_readme_preview(body: RepoReq, user: CurrentUser = Depends(current_user)):
    from . import whackiest_github as wg
    return await _gh(user, wg.preview_readme, body.repo, body.problem_statement)


@app.post("/api/github/whackiest/readme/commit")
async def whackiest_readme_commit(body: RepoReq, user: CurrentUser = Depends(current_user), db=Depends(get_db)):
    from . import whackiest_github as wg
    if not body.content:
        raise HTTPException(400, {"code": "bad_request", "message": "Generate a README preview first."})
    res = await _gh(user, wg.commit_readme, body.repo, body.content)
    log_activity(db, user.id, "action", f"Updated the README of {body.repo}.", res)
    return res


@app.post("/api/github/whackiest/install")
async def whackiest_install(body: RepoReq, user: CurrentUser = Depends(current_user), db=Depends(get_db)):
    from . import whackiest_github as wg
    res = await _gh(user, wg.install, body.repo, body.problem_statement)
    log_activity(db, user.id, "action", f"Installed wHACKiest hooks{' and README action' if res['workflow_installed'] else ''} "
                 f"in {body.repo}.", res)
    return res


@app.get("/api/tools")
def list_tools():
    return [{"name": t.name, "label": t.label, "provider": t.provider, "description": t.description, "write": t.write,
             "parameters": t.parameters} for t in TOOLS.values()]


# ---------------- context engine ----------------
class SyncReq(BaseModel):
    providers: list[str] | None = None
    embed_provider: str | None = None


@app.post("/api/context/sync")
async def context_sync(body: SyncReq, user: CurrentUser = Depends(current_user), db=Depends(get_db)):
    return await run_in_threadpool(context_engine.sync, db, user.id, body.providers, body.embed_provider)


@app.get("/api/context/stats")
def context_stats(user: CurrentUser = Depends(current_user), db=Depends(get_db)):
    return context_engine.stats(db, user.id)


@app.get("/api/context/search")
def context_search(q: str, user: CurrentUser = Depends(current_user), db=Depends(get_db)):
    return context_engine.search(db, user.id, q, k=8)


# ---------------- chatbot ----------------
class ChatReq(BaseModel):
    message: str
    conversation_id: str | None = None
    provider: str | None = None  # gemini | openai | openrouter
    workspace_id: str | None = None


@app.post("/api/chat")
async def chat(body: ChatReq, user: CurrentUser = Depends(current_user), db=Depends(get_db)):
    cid = body.conversation_id or uuid.uuid4().hex
    try:
        res = await run_in_threadpool(agent.chat, db, user.id, cid, body.message, body.provider, body.workspace_id)
    except agent.ChatFailed as e:
        raise HTTPException(503, {"code": "no_ai_model", "message": str(e), "problems": e.problems})
    except RuntimeError:  # no provider configured at all
        raise HTTPException(503, {"code": "no_ai_model", "message": "No AI model is set up yet.",
                                  "problems": []})
    except Exception as e:  # noqa: BLE001
        print(f"[chat] unexpected error: {e!r}")
        raise HTTPException(500, {"code": "chat_error",
                                  "message": "Something went wrong while answering. Please try again."})
    return {"conversation_id": cid, **res}


def _sync_conversations(db, user_id: str):
    """Create records for conversations that predate conversation management."""
    from sqlalchemy import func
    known = set(db.execute(select(Conversation.id).where(Conversation.user_id == user_id)).scalars())
    rows = db.execute(select(ChatMessage.conversation_id, func.min(ChatMessage.id), func.max(ChatMessage.created_at),
                             func.min(ChatMessage.created_at))
                      .where(ChatMessage.user_id == user_id).group_by(ChatMessage.conversation_id)).all()
    for cid, first_id, last_at, first_at in rows:
        if cid in known:
            continue
        first = db.execute(select(ChatMessage).where(ChatMessage.conversation_id == cid, ChatMessage.role == "user")
                           .order_by(ChatMessage.id)).scalars().first()
        if first is None:
            continue
        db.add(Conversation(id=cid, user_id=user_id, title=" ".join(first.content.split())[:80] or "Conversation",
                            created_at=first_at, updated_at=last_at))
    db.commit()


def _conv_json(c: Conversation, counts: dict, previews: dict):
    return {"id": c.id, "title": c.title, "pinned": c.pinned, "archived": c.archived,
            "created_at": c.created_at.isoformat(), "updated_at": c.updated_at.isoformat(),
            "messages": counts.get(c.id, 0), "preview": previews.get(c.id, "")}


@app.get("/api/chat/conversations")
def conversations(archived: bool = False, user: CurrentUser = Depends(current_user), db=Depends(get_db)):
    from sqlalchemy import func
    _sync_conversations(db, user.id)
    convs = db.execute(select(Conversation).where(Conversation.user_id == user.id, Conversation.archived == archived)
                       .order_by(Conversation.pinned.desc(), Conversation.updated_at.desc()).limit(200)).scalars().all()
    ids = [c.id for c in convs]
    counts = dict(db.execute(select(ChatMessage.conversation_id, func.count()).where(
        ChatMessage.conversation_id.in_(ids)).group_by(ChatMessage.conversation_id)).all()) if ids else {}
    previews = {}
    if ids:
        last_ids = select(func.max(ChatMessage.id)).where(
            ChatMessage.conversation_id.in_(ids), ChatMessage.role == "assistant").group_by(ChatMessage.conversation_id)
        for m in db.execute(select(ChatMessage).where(ChatMessage.id.in_(last_ids))).scalars():
            previews[m.conversation_id] = " ".join(m.content.replace("#", "").replace("*", "").split())[:120]
    return [_conv_json(c, counts, previews) for c in convs]


class ConversationPatch(BaseModel):
    title: str | None = None
    pinned: bool | None = None
    archived: bool | None = None


def _own_conversation(db, user_id: str, conversation_id: str) -> Conversation:
    _sync_conversations(db, user_id)
    c = db.get(Conversation, conversation_id)
    if not c or c.user_id != user_id:
        raise HTTPException(404, {"code": "not_found", "message": "That conversation no longer exists."})
    return c


@app.patch("/api/chat/conversations/{conversation_id}")
def update_conversation(conversation_id: str, body: ConversationPatch, user: CurrentUser = Depends(current_user),
                        db=Depends(get_db)):
    c = _own_conversation(db, user.id, conversation_id)
    if body.title is not None:
        title = " ".join(body.title.split())[:120]
        if not title:
            raise HTTPException(400, {"code": "bad_request", "message": "The title can't be empty."})
        c.title, c.custom_title = title, True
    if body.pinned is not None:
        c.pinned = body.pinned
    if body.archived is not None:
        c.archived = body.archived
        if body.archived:
            c.pinned = False
    db.commit()
    return _conv_json(c, {}, {})


@app.delete("/api/chat/conversations/{conversation_id}")
def delete_conversation(conversation_id: str, user: CurrentUser = Depends(current_user), db=Depends(get_db)):
    from sqlalchemy import delete as sql_delete
    c = _own_conversation(db, user.id, conversation_id)
    db.execute(sql_delete(ChatMessage).where(ChatMessage.user_id == user.id,
                                             ChatMessage.conversation_id == conversation_id))
    db.delete(c)
    db.commit()
    return {"deleted": conversation_id}


@app.get("/api/chat/{conversation_id}")
def conversation(conversation_id: str, user: CurrentUser = Depends(current_user), db=Depends(get_db)):
    rows = db.execute(select(ChatMessage).where(ChatMessage.user_id == user.id,
                                                ChatMessage.conversation_id == conversation_id)
                      .order_by(ChatMessage.id)).scalars().all()
    return [{"role": r.role, "content": r.content, "meta": r.meta, "created_at": r.created_at.isoformat()} for r in rows]


# ---------------- actions (approval) & feedback ----------------
def _action_json(a: PendingAction):
    t = TOOLS.get(a.tool)
    return {"id": a.id, "tool": a.tool, "label": tool_label(a.tool),
            "app": APP_NAMES.get(t.provider) if t else None,
            "args": a.args, "summary": a.summary, "status": a.status,
            "result": a.result, "created_at": a.created_at.isoformat()}


@app.get("/api/actions")
def actions(user: CurrentUser = Depends(current_user), db=Depends(get_db)):
    rows = db.execute(select(PendingAction).where(PendingAction.user_id == user.id)
                      .order_by(PendingAction.id.desc()).limit(50)).scalars().all()
    return [_action_json(a) for a in rows]


@app.post("/api/actions/{action_id}/{decision}")
async def decide(action_id: int, decision: str, user: CurrentUser = Depends(current_user), db=Depends(get_db)):
    if decision not in ("approve", "reject"):
        raise HTTPException(400, "decision must be approve or reject")
    try:
        pa = await run_in_threadpool(agent.decide_action, db, user.id, action_id, decision == "approve")
    except KeyError:
        raise HTTPException(404, "action not found")
    return _action_json(pa)


@app.get("/api/activity")
def activity(user: CurrentUser = Depends(current_user), db=Depends(get_db)):
    rows = db.execute(select(Activity).where(Activity.user_id == user.id)
                      .order_by(Activity.id.desc()).limit(40)).scalars().all()
    return [{"id": a.id, "kind": a.kind, "message": _readable(a), "created_at": a.created_at.isoformat()} for a in rows]


def _readable(a: Activity) -> str:
    """Rewrite entries logged in the older raw format into plain language."""
    import re
    from .messages import APP_NAMES, MODEL_NAMES, join_names
    m = a.message
    if m.startswith("Context synced:"):
        parts = dict(p.split("=", 1) for p in m.split(":", 1)[1].replace(" ", "").split(",") if "=" in p)
        ok = [APP_NAMES.get(k, k) for k, v in parts.items() if v == "ok"]
        bad = [APP_NAMES.get(k, k) for k, v in parts.items() if v == "error"]
        out = f"Synced {join_names(ok)}." if ok else "Nothing was synced."
        return out + (f" {join_names(bad)} couldn't be synced." if bad else "")
    hit = re.match(r"AI used (\d+) tool call\(s\) via (\w+)", m)
    if hit:
        return f"Assistant looked things up in your connected apps ({MODEL_NAMES.get(hit[2], hit[2])})."
    hit = re.match(r"(\w+) (executed|rejected|failed)$", m)
    if hit and hit[1] in TOOLS:
        verb = {"executed": "Done", "rejected": "Declined", "failed": "Couldn't complete"}[hit[2]]
        return f"{verb}: {tool_label(hit[1])}."
    return m
