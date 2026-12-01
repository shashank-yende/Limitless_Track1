"""Thin wrapper over the official Stream Chat Python SDK.

The API secret stays on the server: the browser only ever receives a per-user token.
Channel membership is reconciled from Sahakarya's database (the source of truth), so
Stream enforces the same access rules (members-only `messaging` channels).
"""
from functools import lru_cache

from .config import _env

STREAM_API_KEY = _env("STREAM_API_KEY")
STREAM_API_SECRET = _env("STREAM_API_SECRET")
CHANNEL_TYPE = "messaging"


class StreamNotConfigured(RuntimeError):
    pass


def configured() -> bool:
    return bool(STREAM_API_KEY and STREAM_API_SECRET)


@lru_cache(maxsize=1)
def client():
    if not configured():
        raise StreamNotConfigured("Chat isn't set up yet: add STREAM_API_KEY and STREAM_API_SECRET to backend/.env.")
    from stream_chat import StreamChat
    return StreamChat(api_key=STREAM_API_KEY, api_secret=STREAM_API_SECRET, timeout=15)


def workspace_channel_id(workspace_id: str) -> str:
    return f"ws-{workspace_id}"


def project_channel_id(project_id: str) -> str:
    return f"pj-{project_id}"


def upsert_users(users: list[dict]):
    """users: [{id, name}]"""
    if users:
        client().upsert_users([{"id": u["id"], "name": u["name"]} for u in users])


def user_token(user_id: str) -> str:
    return client().create_token(user_id)


def sync_channel(channel_id: str, name: str, created_by: str, member_ids: set[str], extra: dict | None = None):
    """Create the channel if needed, keep its name, and make its members match `member_ids` exactly."""
    c = client()
    ch = c.channel(CHANNEL_TYPE, channel_id, data={"name": name, **(extra or {})})
    ch.create(created_by)  # idempotent: returns the existing channel if it already exists
    state = ch.query(members={"limit": 300}, watch=False, state=True, messages={"limit": 0})
    current = {m["user_id"] for m in state.get("members", [])}
    if state.get("channel", {}).get("name") != name:
        ch.update_partial(to_set={"name": name})
    add, remove = sorted(member_ids - current), sorted(current - member_ids)
    if add:
        ch.add_members(add)
    if remove:
        ch.remove_members(remove)
    return {"added": add, "removed": remove}


def delete_channel(channel_id: str):
    try:
        client().channel(CHANNEL_TYPE, channel_id).delete()
    except Exception as e:  # noqa: BLE001 - already gone is fine
        print(f"[stream] delete {channel_id}: {e!r}")


def send_message(channel_id: str, user_id: str, text: str, attachments: list[dict] | None = None) -> str:
    ch = client().channel(CHANNEL_TYPE, channel_id)
    res = ch.send_message({"text": text, "attachments": attachments or []}, user_id)
    return res["message"]["id"]
