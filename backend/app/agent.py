"""AI Reasoning Engine: context + intent + LLM with MCP-style tool calling.
Read tools execute immediately; write tools become PendingActions that need approval.
Only tools for apps the user has connected are offered; connecting apps is optional."""
import json
from datetime import datetime, timezone

from sqlalchemy import select

from . import context_engine
from .connectors import TOOLS, run_tool
from .db import ChatMessage, PendingAction, log_activity, touch_conversation
from .descope_outbound import NotConnected, connected_providers
from .llm import describe_error, mark_ok, plan_routes, rest_route, resolve_provider
from .messages import APP_NAMES, MODEL_NAMES, describe_tool_error, join_names, tool_label

MAX_STEPS = 8

SYSTEM = """You are Sahakarya, an AI teammate that helps a team using their work tools (GitHub, Google
Drive, Slack, Gmail and Google Calendar), connected through Descope Outbound Apps. Today is {today}.

Connected apps you can use right now: {connected}.
Apps NOT connected: {missing}. Connecting apps is optional. If the user asks about an app that isn't
connected, say so briefly and mention they can connect it from the Overview page, then help with what
you can.

How you work:
1. Use the PROJECT CONTEXT below (retrieved by vector search from synced data) when it answers the question.
2. When you need fresher or more specific data, call the tools. You may combine results across apps.
3. Tools that change something (create issue, comment, post Slack message, create channel, create doc,
   draft or send email, create calendar event)
   are NOT executed immediately: they are queued for the user's approval. After calling one, tell the
   user what you prepared and that they can approve it right below your message or on the Actions page.
4. If a tool returns an error, explain it in plain words. Never show raw error codes or tool names.
Be concise, use markdown, cite sources (repo, file, channel) and include links when available.

PROJECT CONTEXT:
{context}
"""

NO_APPS_NOTE = ("\nNo apps are connected yet, so you have no tools. Answer general questions, and suggest "
                "connecting GitHub, Google Drive, Slack, Gmail or Google Calendar from Overview.")


class ChatFailed(RuntimeError):
    """Every configured AI provider failed before producing an answer."""

    def __init__(self, problems: list[dict]):
        super().__init__("The assistant couldn't reach any AI model.")
        self.problems = problems


def _fmt_context(hits):
    if not hits:
        return "(nothing synced yet — use tools, and suggest the user clicks 'Sync context' on Overview)"
    return "\n\n".join(f"[{h['source']}] {h['title']} ({h['ref']}) score={h['score']}\n{h['text']}" for h in hits)


def _exec_tool(db, user_id, name, args, trace, queued):
    t = TOOLS.get(name)
    if not t:
        return {"error": "That capability isn't available."}
    entry = {"tool": name, "label": t.label, "app": APP_NAMES[t.provider], "args": args}
    if t.write:
        summary = t.label
        pa = PendingAction(user_id=user_id, tool=name, args=args, summary=summary)
        db.add(pa)
        db.commit()
        queued.append({"id": pa.id, "tool": name, "label": t.label, "app": APP_NAMES[t.provider],
                       "args": args, "summary": summary, "status": "pending"})
        trace.append({**entry, "status": "awaiting_approval", "action_id": pa.id})
        return {"status": "queued_for_user_approval", "action_id": pa.id}
    try:
        res = run_tool(name, user_id, args)
        trace.append({**entry, "status": "ok"})
        return res
    except NotConnected as e:
        trace.append({**entry, "status": "not_connected", "message": e.detail})
        return {"error": e.detail}
    except Exception as e:  # noqa: BLE001
        msg = describe_tool_error(t.provider, e)
        print(f"[agent] {name} failed: {e!r}")
        trace.append({**entry, "status": "error", "message": msg})
        return {"error": msg}


def _portable(messages: list[dict]) -> list[dict]:
    """Strip provider-only fields (e.g. Gemini thought signatures) so another provider accepts the history."""
    out = []
    for m in messages:
        if m.get("role") == "assistant" and m.get("tool_calls"):
            out.append({"role": "assistant", "content": m.get("content") or "", "tool_calls": [
                {"id": c["id"], "type": "function",
                 "function": {"name": c["function"]["name"], "arguments": c["function"].get("arguments") or "{}"}}
                for c in m["tool_calls"]]})
        else:
            out.append({k: v for k, v in m.items() if k in ("role", "content", "tool_call_id", "name")})
    return out


def _workspace_context(db, user_id: str, workspace_id: str | None) -> str:
    """Describe the user's active workspace (only if they're a member) so answers can use team context."""
    if not workspace_id:
        return ""
    from sqlalchemy import select as _select
    from .collab import _display, _visible_projects, project_member_ids
    from .db import SharedFile, User, Workspace, WorkspaceMember
    m = db.get(WorkspaceMember, (workspace_id, user_id))
    ws = db.get(Workspace, workspace_id)
    if not m or not ws:
        return ""
    members = db.execute(_select(WorkspaceMember).where(WorkspaceMember.workspace_id == ws.id)).scalars().all()
    lines = [f"\nACTIVE WORKSPACE: {ws.name} (you are talking to its {m.role}). {ws.description}".rstrip(),
             "Members: " + ", ".join(f"{_display(db.get(User, x.user_id))} ({x.role})" for x in members)]
    for p in _visible_projects(db, ws.id, user_id)[:20]:
        who = ", ".join(_display(db.get(User, u)) for u in sorted(project_member_ids(db, p)))
        lines.append(f"- Project '{p.name}': {p.description or 'no description'} | members: {who}")
    visible = {p.id for p in _visible_projects(db, ws.id, user_id)}
    files = [f for f in db.execute(_select(SharedFile).where(SharedFile.workspace_id == ws.id)
                                   .order_by(SharedFile.created_at.desc()).limit(30)).scalars()
             if f.project_id is None or f.project_id in visible][:10]
    if files:
        lines.append("Recently shared files: " + "; ".join(
            f"{f.filename} by {_display(db.get(User, f.uploader_id))}" for f in files))
    lines.append("Use this when the user asks about their team, workspace or projects.")
    return "\n".join(lines)


def _flatten(messages: list[dict]) -> list[dict]:
    """Rewrite tool calls and results as plain text: every model accepts this history after a switch."""
    out, gathered = [], []
    for m in messages:
        if m.get("role") == "assistant" and m.get("tool_calls"):
            names = ", ".join(c["function"]["name"] for c in m["tool_calls"])
            gathered.append(f"(called {names})")
        elif m.get("role") == "tool":
            gathered.append(f"Result: {m.get('content', '')[:6000]}")
        else:
            out.append({"role": m["role"], "content": m.get("content") or ""})
    if gathered:
        out.append({"role": "user", "content": "Data already gathered from my connected apps for this question "
                    "(do not fetch it again unless something is missing):\n" + "\n".join(gathered)})
    return out


def _has_tool_turns(messages: list[dict]) -> bool:
    return any(m.get("role") == "tool" for m in messages)


def _run_loop(client, model, messages, tools, db, user_id, trace, queued) -> str:
    for _ in range(MAX_STEPS):
        kwargs = {"tools": tools} if tools else {}
        resp = client.chat.completions.create(model=model, messages=messages, temperature=0.3, **kwargs)
        msg = resp.choices[0].message
        calls = msg.tool_calls or []
        if not calls:
            return msg.content or ""
        # Echo the assistant turn back verbatim (model_dump keeps provider extras such as
        # Gemini 3's thought signatures, which must be returned with each tool call).
        turn = msg.model_dump(exclude_none=True)
        turn["role"] = "assistant"
        turn["content"] = msg.content or ""
        turn.pop("refusal", None)
        turn.pop("audio", None)
        messages.append(turn)
        for c in calls:
            try:
                args = json.loads(c.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            result = _exec_tool(db, user_id, c.function.name, args, trace, queued)
            messages.append({"role": "tool", "tool_call_id": c.id,
                             "content": json.dumps(result, default=str)[:12000]})
    return ("That took more steps than I'm allowed in one go. Here's what I did so far:\n\n"
            + "\n".join(f"- {t['label']}" for t in trace))


def chat(db, user_id: str, conversation_id: str, message: str, provider: str | None = None,
         workspace_id: str | None = None) -> dict:
    first = resolve_provider(provider)

    connected = connected_providers(user_id)
    missing = [p for p in APP_NAMES if p not in connected]
    hits = context_engine.search(db, user_id, message, k=6)
    history = db.execute(select(ChatMessage).where(
        ChatMessage.user_id == user_id, ChatMessage.conversation_id == conversation_id)
        .order_by(ChatMessage.id.desc()).limit(12)).scalars().all()[::-1]

    system = SYSTEM.format(
        today=datetime.now(timezone.utc).date().isoformat(),
        connected=join_names([APP_NAMES[p] for p in connected]) or "none",
        missing=join_names([APP_NAMES[p] for p in missing]) or "none",
        context=_fmt_context(hits)) + ("" if connected else NO_APPS_NOTE) + _workspace_context(db, user_id, workspace_id)
    base = [{"role": "system", "content": system}]
    base += [{"role": m.role, "content": m.content} for m in history]
    base.append({"role": "user", "content": message})
    tools = [t.openai_schema() for t in TOOLS.values() if t.provider in connected]

    # Work through every key/model route in preference order. A route that runs out of credits (or is
    # overloaded) is rested and the next one CONTINUES the same turn: tool results already gathered stay
    # in `messages`, so tools never run twice and queued actions are never duplicated.
    messages = list(base)
    trace, queued, problems, seen_problem = [], [], [], set()
    used, reply, last_provider = None, "", None
    for route in plan_routes(first):
        if last_provider and route.provider != last_provider:
            messages = _portable(messages)  # drop provider-specific extras before switching provider
        last_provider = route.provider
        try:
            try:
                reply = _run_loop(route.client(timeout=90, retries=1), route.model, messages, tools,
                                  db, user_id, trace, queued)
            except Exception as e:  # noqa: BLE001
                # A model may reject tool-call history produced by another model: retry once with it as text.
                if getattr(e, "status_code", None) != 400 or not _has_tool_turns(messages):
                    raise
                messages = _flatten(messages)
                reply = _run_loop(route.client(timeout=90, retries=1), route.model, messages, tools,
                                  db, user_id, trace, queued)
            used = route
            mark_ok(route)
            break
        except Exception as e:  # noqa: BLE001
            print(f"[agent] {route.label} failed: {e!r}")
            reason = rest_route(route, e)
            info = describe_error(route.provider, e)
            if (route.provider, info["title"]) not in seen_problem:
                seen_problem.add((route.provider, info["title"]))
                problems.append({**info, "route": route.label, "reason": reason})
    if used is None:
        raise ChatFailed(problems)

    note = None
    if problems:
        p0 = problems[0]
        note = f"{p0['route']} is {p0['reason']}, so the assistant switched to {used.label}."
    meta = {"provider": used.provider, "provider_name": MODEL_NAMES.get(used.provider, used.provider),
            "model": used.model, "route": used.label, "trace": trace, "actions": queued,
            "fallback_note": note, "switched_from": [p["route"] for p in problems],
            "sources": [{"source": h["source"], "title": h["title"], "ref": h["ref"], "score": h["score"]} for h in hits]}
    # Save the exchange only once it succeeded, so failed attempts don't pollute history.
    db.add(ChatMessage(user_id=user_id, conversation_id=conversation_id, role="user", content=message))
    db.add(ChatMessage(user_id=user_id, conversation_id=conversation_id, role="assistant", content=reply, meta=meta))
    touch_conversation(db, user_id, conversation_id, message)
    db.commit()
    if trace:
        apps = sorted({t["app"] for t in trace})
        log_activity(db, user_id, "chat", f"Assistant used {join_names(apps)} to answer "
                     f"“{message[:60]}{'…' if len(message) > 60 else ''}”", {"tools": [t["tool"] for t in trace]})
    return {"reply": reply, **meta}


def decide_action(db, user_id: str, action_id: int, approve: bool) -> PendingAction:
    pa = db.get(PendingAction, action_id)
    if not pa or pa.user_id != user_id:
        raise KeyError("action not found")
    if pa.status != "pending":
        return pa
    pa.decided_at = datetime.now(timezone.utc)
    label = tool_label(pa.tool)
    t = TOOLS.get(pa.tool)
    if not approve:
        pa.status = "rejected"
        msg = f"Declined: {label}."
    else:
        try:
            pa.result = json.loads(json.dumps(run_tool(pa.tool, user_id, pa.args), default=str))
            pa.status = "executed"
            msg = f"Done: {label}."
        except NotConnected as e:
            pa.status, pa.result = "failed", {"message": e.detail}
            msg = f"Couldn't {label[0].lower() + label[1:]}: {e.detail}"
        except Exception as e:  # noqa: BLE001
            print(f"[actions] {pa.tool} failed: {e!r}")
            friendly = describe_tool_error(t.provider if t else "", e)
            pa.status, pa.result = "failed", {"message": friendly}
            msg = f"Couldn't {label[0].lower() + label[1:]}: {friendly}"
    db.commit()
    log_activity(db, user_id, "action", msg, {"action_id": pa.id})
    return pa
