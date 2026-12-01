import httpx

from .registry import S, tool

API = "https://slack.com/api"


class SlackError(Exception):
    pass


def _call(token, method, http="GET", **params):
    h = {"Authorization": f"Bearer {token}"}
    if http == "GET":
        r = httpx.get(f"{API}/{method}", headers=h, params=params, timeout=20)
    else:
        r = httpx.post(f"{API}/{method}", headers={**h, "Content-Type": "application/json; charset=utf-8"},
                       json=params, timeout=20)
    r.raise_for_status()
    j = r.json()
    if not j.get("ok"):
        raise SlackError(f"Slack {method} failed: {j.get('error')} {j.get('needed', '')}".strip())
    return j


_user_cache: dict[str, str] = {}


def _user_name(token, uid):
    if not uid:
        return None
    if uid not in _user_cache:
        try:
            u = _call(token, "users.info", user=uid)["user"]
            _user_cache[uid] = u.get("real_name") or u.get("name") or uid
        except Exception:
            _user_cache[uid] = uid
    return _user_cache[uid]


@tool("slack_list_channels", "slack", "List Slack channels in the workspace.",
      {"limit": S("Max channels (default 50)", "integer")})
def list_channels(token, limit: int = 50):
    try:
        j = _call(token, "conversations.list", types="public_channel,private_channel",
                  exclude_archived="true", limit=min(int(limit), 200))
    except SlackError:
        j = _call(token, "conversations.list", exclude_archived="true", limit=min(int(limit), 200))
    return [{"id": c["id"], "name": c["name"], "is_private": c.get("is_private"), "is_member": c.get("is_member"),
             "members": c.get("num_members"), "topic": (c.get("topic") or {}).get("value"),
             "purpose": (c.get("purpose") or {}).get("value")} for c in j.get("channels", [])]


def _resolve_channel(token, channel: str) -> str:
    if channel and channel[0] in "CGD" and channel.isupper():
        return channel
    name = channel.lstrip("#")
    for c in list_channels(token, 200):
        if c["name"] == name:
            return c["id"]
    raise SlackError(f"Channel '{channel}' not found")


@tool("slack_read_channel", "slack", "Read recent messages from a Slack channel (by id or #name).",
      {"channel": S("Channel id or #name"), "limit": S("Max messages (default 30)", "integer")}, ["channel"])
def read_channel(token, channel: str, limit: int = 30):
    cid = _resolve_channel(token, channel)
    j = _call(token, "conversations.history", channel=cid, limit=min(int(limit), 200))
    return [{"ts": m["ts"], "user": _user_name(token, m.get("user")) or m.get("username") or m.get("bot_id"),
             "text": m.get("text", ""), "replies": m.get("reply_count", 0)} for m in j.get("messages", [])]


@tool("slack_post_message", "slack", "Post a message to a Slack channel (requires user approval).",
      {"channel": S("Channel id or #name"), "text": S("Message text (Slack mrkdwn)")}, ["channel", "text"], write=True)
def post_message(token, channel: str, text: str):
    cid = _resolve_channel(token, channel)
    j = _call(token, "chat.postMessage", http="POST", channel=cid, text=text)
    return {"channel": cid, "ts": j.get("ts")}


@tool("slack_create_channel", "slack", "Create a Slack channel (requires user approval).",
      {"name": S("Lowercase channel name, no spaces"), "is_private": S("Private channel?", "boolean")},
      ["name"], write=True)
def create_channel(token, name: str, is_private: bool = False):
    j = _call(token, "conversations.create", http="POST", name=name.lower().replace(" ", "-"),
              is_private=bool(is_private))
    return {"id": j["channel"]["id"], "name": j["channel"]["name"]}
