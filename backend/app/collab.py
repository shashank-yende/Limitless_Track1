"""Collaboration: workspaces, invitation codes, join requests, projects, Stream chat and file sharing.

Two roles only: owner (manages the workspace, invitations, members and projects) and member
(accesses the workspace, participates in projects, sends messages, shares files).
Every endpoint checks access on the server; Stream channels mirror the same membership.
"""
import re
import secrets
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select

from . import stream_chat as sc
from .auth import CurrentUser, current_user, get_db
from .db import (FileBlob, Invitation, JoinRequest, Project, ProjectMember, SharedFile, User, Workspace,
                 WorkspaceMember, log_activity)

router = APIRouter(prefix="/api")
UPLOAD_DIR = Path(__file__).resolve().parents[1] / "uploads"
MAX_FILE_BYTES = 25 * 1024 * 1024
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O/1/I to avoid typos

# extension -> (allowed MIME types, magic-byte check)
_OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
FILE_TYPES = {
    ".pdf": ({"application/pdf"}, lambda b: b.startswith(b"%PDF")),
    ".doc": ({"application/msword"}, lambda b: b.startswith(_OLE)),
    ".docx": ({"application/vnd.openxmlformats-officedocument.wordprocessingml.document"}, lambda b: b.startswith(b"PK")),
    ".xls": ({"application/vnd.ms-excel"}, lambda b: b.startswith(_OLE)),
    ".xlsx": ({"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}, lambda b: b.startswith(b"PK")),
    ".ppt": ({"application/vnd.ms-powerpoint"}, lambda b: b.startswith(_OLE)),
    ".pptx": ({"application/vnd.openxmlformats-officedocument.presentationml.presentation"}, lambda b: b.startswith(b"PK")),
    ".png": ({"image/png"}, lambda b: b.startswith(b"\x89PNG")),
    ".jpg": ({"image/jpeg"}, lambda b: b.startswith(b"\xff\xd8")),
    ".jpeg": ({"image/jpeg"}, lambda b: b.startswith(b"\xff\xd8")),
    ".txt": ({"text/plain"}, lambda b: b"\x00" not in b[:8192]),
    ".zip": ({"application/zip", "application/x-zip-compressed"}, lambda b: b.startswith(b"PK")),
}


def _err(status: int, message: str, code: str = "error"):
    raise HTTPException(status, {"code": code, "message": message})


def _display(u: User | None, fallback: str = "Member") -> str:
    if not u:
        return fallback
    return u.name or (u.email.split("@")[0] if u.email else fallback)


def _person(db, user_id: str) -> dict:
    u = db.get(User, user_id)
    return {"id": user_id, "name": _display(u), "email": u.email if u else None}


# ------------------------------------------------------------------------------ access checks
def membership(db, workspace_id: str, user_id: str) -> WorkspaceMember:
    m = db.get(WorkspaceMember, (workspace_id, user_id))
    if not m:  # same answer whether the workspace exists or not: nothing leaks to outsiders
        _err(404, "Workspace not found, or you don't have access to it.", "no_access")
    return m


def require_owner(db, workspace_id: str, user_id: str) -> WorkspaceMember:
    m = membership(db, workspace_id, user_id)
    if m.role != "owner":
        _err(403, "Only the workspace owner can do this.", "owner_only")
    return m


def _project_open(db, p: Project) -> bool:
    """A project with no explicit member list is open to the whole workspace."""
    return db.execute(select(func.count()).select_from(ProjectMember).where(ProjectMember.project_id == p.id)).scalar() == 0


def project_member_ids(db, p: Project) -> set[str]:
    ws_members = set(db.execute(select(WorkspaceMember.user_id).where(WorkspaceMember.workspace_id == p.workspace_id)).scalars())
    explicit = set(db.execute(select(ProjectMember.user_id).where(ProjectMember.project_id == p.id)).scalars())
    owner = db.get(Workspace, p.workspace_id).owner_id
    return ws_members if not explicit else (explicit & ws_members) | {owner}


def project_access(db, project_id: str, user_id: str) -> tuple[Project, WorkspaceMember]:
    p = db.get(Project, project_id)
    if not p:
        _err(404, "Project not found, or you don't have access to it.", "no_access")
    m = db.get(WorkspaceMember, (p.workspace_id, user_id))
    if not m or user_id not in project_member_ids(db, p):
        _err(404, "Project not found, or you don't have access to it.", "no_access")
    return p, m


# ------------------------------------------------------------------------------ Stream sync
def sync_workspace_chat(db, workspace_id: str) -> str | None:
    """Mirror workspace + project membership into Stream channels. Never blocks the main action."""
    if not sc.configured():
        return "Chat isn't configured yet."
    try:
        ws = db.get(Workspace, workspace_id)
        if not ws:
            return None
        members = list(db.execute(select(WorkspaceMember.user_id).where(WorkspaceMember.workspace_id == ws.id)).scalars())
        sc.upsert_users([_person(db, u) for u in members])
        sc.sync_channel(sc.workspace_channel_id(ws.id), f"{ws.name} · General", ws.owner_id, set(members),
                        {"sahakarya_scope": "workspace", "workspace_id": ws.id})
        for p in db.execute(select(Project).where(Project.workspace_id == ws.id)).scalars():
            sc.sync_channel(sc.project_channel_id(p.id), p.name, ws.owner_id, project_member_ids(db, p),
                            {"sahakarya_scope": "project", "workspace_id": ws.id, "project_id": p.id})
        return None
    except Exception as e:  # noqa: BLE001
        print(f"[stream] sync {workspace_id} failed: {e!r}")
        return "Chat couldn't be updated right now; it will retry when you open Messages."


# ------------------------------------------------------------------------------ workspaces
class WorkspaceIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=2000)


class WorkspacePatch(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=2000)


def _visible_projects(db, ws_id: str, user_id: str) -> list[Project]:
    rows = db.execute(select(Project).where(Project.workspace_id == ws_id).order_by(Project.created_at.desc())).scalars().all()
    return [p for p in rows if user_id in project_member_ids(db, p)]


def _project_json(db, p: Project) -> dict:
    members = project_member_ids(db, p)
    return {"id": p.id, "workspace_id": p.workspace_id, "name": p.name, "description": p.description,
            "created_by": _person(db, p.created_by), "created_at": p.created_at.isoformat(),
            "updated_at": p.updated_at.isoformat(), "open_to_workspace": _project_open(db, p),
            "members": [_person(db, u) for u in sorted(members)], "member_count": len(members)}


def _workspace_summary(db, ws: Workspace, role: str) -> dict:
    count = db.execute(select(func.count()).select_from(WorkspaceMember).where(WorkspaceMember.workspace_id == ws.id)).scalar()
    return {"id": ws.id, "name": ws.name, "description": ws.description, "role": role,
            "owner": _person(db, ws.owner_id), "member_count": count, "created_at": ws.created_at.isoformat()}


@router.get("/workspaces")
def list_workspaces(user: CurrentUser = Depends(current_user), db=Depends(get_db)):
    rows = db.execute(select(Workspace, WorkspaceMember.role).join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
                      .where(WorkspaceMember.user_id == user.id).order_by(Workspace.created_at)).all()
    out = []
    for ws, role in rows:
        s = _workspace_summary(db, ws, role)
        s["project_count"] = len(_visible_projects(db, ws.id, user.id))
        out.append(s)
    return out


@router.post("/workspaces")
def create_workspace(body: WorkspaceIn, user: CurrentUser = Depends(current_user), db=Depends(get_db)):
    name = " ".join(body.name.split())
    if not name:
        _err(400, "Give the workspace a name.", "bad_request")
    ws = Workspace(id=uuid.uuid4().hex[:16], name=name, description=body.description.strip(), owner_id=user.id)
    db.add(ws)
    db.flush()
    db.add(WorkspaceMember(workspace_id=ws.id, user_id=user.id, role="owner"))
    db.commit()
    log_activity(db, user.id, "workspace", f"Created workspace “{ws.name}”.")
    warning = sync_workspace_chat(db, ws.id)
    return {**_workspace_summary(db, ws, "owner"), "project_count": 0, "chat_warning": warning}


@router.get("/workspaces/{workspace_id}")
def workspace_detail(workspace_id: str, user: CurrentUser = Depends(current_user), db=Depends(get_db)):
    me = membership(db, workspace_id, user.id)
    ws = db.get(Workspace, workspace_id)
    members = db.execute(select(WorkspaceMember).where(WorkspaceMember.workspace_id == ws.id)
                         .order_by(WorkspaceMember.role.desc(), WorkspaceMember.joined_at)).scalars().all()
    out = _workspace_summary(db, ws, me.role)
    out["members"] = [{**_person(db, m.user_id), "role": m.role, "joined_at": m.joined_at.isoformat()} for m in members]
    out["projects"] = [_project_json(db, p) for p in _visible_projects(db, ws.id, user.id)]
    if me.role == "owner":
        out["pending_requests"] = _requests_json(db, ws.id)
    return out


@router.patch("/workspaces/{workspace_id}")
def update_workspace(workspace_id: str, body: WorkspacePatch, user: CurrentUser = Depends(current_user), db=Depends(get_db)):
    require_owner(db, workspace_id, user.id)
    ws = db.get(Workspace, workspace_id)
    if body.name is not None:
        name = " ".join(body.name.split())
        if not name:
            _err(400, "The name can't be empty.", "bad_request")
        ws.name = name
    if body.description is not None:
        ws.description = body.description.strip()
    db.commit()
    sync_workspace_chat(db, ws.id)
    return _workspace_summary(db, ws, "owner")


def _remove_member(db, workspace_id: str, user_id: str):
    db.execute(delete(ProjectMember).where(ProjectMember.user_id == user_id,
                                           ProjectMember.project_id.in_(select(Project.id).where(Project.workspace_id == workspace_id))))
    db.execute(delete(WorkspaceMember).where(WorkspaceMember.workspace_id == workspace_id, WorkspaceMember.user_id == user_id))
    db.commit()


@router.delete("/workspaces/{workspace_id}/members/{member_id}")
def remove_member(workspace_id: str, member_id: str, user: CurrentUser = Depends(current_user), db=Depends(get_db)):
    require_owner(db, workspace_id, user.id)
    target = db.get(WorkspaceMember, (workspace_id, member_id))
    if not target:
        _err(404, "That person isn't a member of this workspace.", "not_found")
    if target.role == "owner":
        _err(400, "The owner can't be removed from their own workspace.", "bad_request")
    name = _display(db.get(User, member_id))
    _remove_member(db, workspace_id, member_id)
    log_activity(db, user.id, "workspace", f"Removed {name} from “{db.get(Workspace, workspace_id).name}”.")
    sync_workspace_chat(db, workspace_id)
    return {"removed": member_id}


@router.post("/workspaces/{workspace_id}/leave")
def leave_workspace(workspace_id: str, user: CurrentUser = Depends(current_user), db=Depends(get_db)):
    m = membership(db, workspace_id, user.id)
    if m.role == "owner":
        _err(400, "Owners can't leave their own workspace.", "bad_request")
    _remove_member(db, workspace_id, user.id)
    sync_workspace_chat(db, workspace_id)
    return {"left": workspace_id}


# ------------------------------------------------------------------------------ invitations
class InviteIn(BaseModel):
    requires_approval: bool = False


class CodeIn(BaseModel):
    code: str = Field(min_length=4, max_length=40)


def _new_code() -> str:
    return "-".join("".join(secrets.choice(CODE_ALPHABET) for _ in range(4)) for _ in range(3))


def _normalize(code: str) -> str:
    c = re.sub(r"[^A-Za-z0-9]", "", code).upper()
    return "-".join(c[i:i + 4] for i in range(0, len(c), 4))


def _invite_json(db, inv: Invitation) -> dict:
    return {"code": inv.code, "requires_approval": inv.requires_approval, "revoked": inv.revoked, "uses": inv.uses,
            "created_by": _person(db, inv.created_by), "created_at": inv.created_at.isoformat()}


@router.post("/workspaces/{workspace_id}/invitations")
def create_invitation(workspace_id: str, body: InviteIn, user: CurrentUser = Depends(current_user), db=Depends(get_db)):
    require_owner(db, workspace_id, user.id)
    code = _new_code()
    while db.get(Invitation, code):
        code = _new_code()
    inv = Invitation(code=code, workspace_id=workspace_id, created_by=user.id, requires_approval=body.requires_approval)
    db.add(inv)
    db.commit()
    return _invite_json(db, inv)


@router.get("/workspaces/{workspace_id}/invitations")
def list_invitations(workspace_id: str, user: CurrentUser = Depends(current_user), db=Depends(get_db)):
    require_owner(db, workspace_id, user.id)
    rows = db.execute(select(Invitation).where(Invitation.workspace_id == workspace_id)
                      .order_by(Invitation.revoked, Invitation.created_at.desc())).scalars().all()
    return [_invite_json(db, i) for i in rows]


@router.delete("/workspaces/{workspace_id}/invitations/{code}")
def revoke_invitation(workspace_id: str, code: str, user: CurrentUser = Depends(current_user), db=Depends(get_db)):
    require_owner(db, workspace_id, user.id)
    inv = db.get(Invitation, code)
    if not inv or inv.workspace_id != workspace_id:
        _err(404, "That invitation code doesn't exist.", "not_found")
    inv.revoked = True
    db.commit()
    return _invite_json(db, inv)


def _usable_invite(db, code: str) -> Invitation:
    inv = db.get(Invitation, _normalize(code))
    if not inv or inv.revoked:
        _err(404, "That invitation code isn't valid. Check it, or ask the workspace owner for a new one.", "invalid_code")
    return inv


@router.post("/invitations/validate")
def validate_invitation(body: CodeIn, user: CurrentUser = Depends(current_user), db=Depends(get_db)):
    inv = _usable_invite(db, body.code)
    ws = db.get(Workspace, inv.workspace_id)
    pending = db.execute(select(JoinRequest).where(JoinRequest.workspace_id == ws.id, JoinRequest.user_id == user.id,
                                                   JoinRequest.status == "pending")).scalars().first()
    return {"valid": True, "code": inv.code, "requires_approval": inv.requires_approval,
            "already_member": db.get(WorkspaceMember, (ws.id, user.id)) is not None, "request_pending": bool(pending),
            "workspace": {"id": ws.id, "name": ws.name, "description": ws.description, "owner": _person(db, ws.owner_id),
                          "member_count": db.execute(select(func.count()).select_from(WorkspaceMember)
                                                     .where(WorkspaceMember.workspace_id == ws.id)).scalar()}}


def _add_member(db, workspace_id: str, user_id: str):
    if not db.get(WorkspaceMember, (workspace_id, user_id)):
        db.add(WorkspaceMember(workspace_id=workspace_id, user_id=user_id, role="member"))
        db.commit()
    return sync_workspace_chat(db, workspace_id)


@router.post("/invitations/join")
def join_with_code(body: CodeIn, user: CurrentUser = Depends(current_user), db=Depends(get_db)):
    inv = _usable_invite(db, body.code)
    ws = db.get(Workspace, inv.workspace_id)
    if db.get(WorkspaceMember, (ws.id, user.id)):
        return {"status": "already_member", "workspace_id": ws.id, "workspace_name": ws.name}
    if inv.requires_approval:
        existing = db.execute(select(JoinRequest).where(JoinRequest.workspace_id == ws.id, JoinRequest.user_id == user.id,
                                                        JoinRequest.status == "pending")).scalars().first()
        if not existing:
            db.add(JoinRequest(workspace_id=ws.id, user_id=user.id, invite_code=inv.code))
            db.commit()
        log_activity(db, ws.owner_id, "workspace", f"{_display(db.get(User, user.id))} asked to join “{ws.name}”.")
        return {"status": "pending", "workspace_id": ws.id, "workspace_name": ws.name}
    inv.uses += 1
    db.commit()
    warning = _add_member(db, ws.id, user.id)
    log_activity(db, ws.owner_id, "workspace", f"{_display(db.get(User, user.id))} joined “{ws.name}”.")
    log_activity(db, user.id, "workspace", f"Joined workspace “{ws.name}”.")
    return {"status": "joined", "workspace_id": ws.id, "workspace_name": ws.name, "chat_warning": warning}


def _requests_json(db, workspace_id: str) -> list[dict]:
    rows = db.execute(select(JoinRequest).where(JoinRequest.workspace_id == workspace_id, JoinRequest.status == "pending")
                      .order_by(JoinRequest.created_at)).scalars().all()
    return [{"id": r.id, "user": _person(db, r.user_id), "invite_code": r.invite_code,
             "created_at": r.created_at.isoformat()} for r in rows]


@router.post("/workspaces/{workspace_id}/requests/{request_id}/{decision}")
def decide_request(workspace_id: str, request_id: int, decision: str, user: CurrentUser = Depends(current_user),
                   db=Depends(get_db)):
    require_owner(db, workspace_id, user.id)
    if decision not in ("accept", "reject"):
        _err(400, "Decision must be accept or reject.", "bad_request")
    r = db.get(JoinRequest, request_id)
    if not r or r.workspace_id != workspace_id or r.status != "pending":
        _err(404, "That request has already been handled.", "not_found")
    r.status = "accepted" if decision == "accept" else "rejected"
    r.decided_at = datetime.now(timezone.utc)
    if decision == "accept":
        inv = db.get(Invitation, r.invite_code)
        if inv:
            inv.uses += 1
    db.commit()
    if decision == "accept":
        _add_member(db, workspace_id, r.user_id)
        log_activity(db, r.user_id, "workspace", f"Your request to join “{db.get(Workspace, workspace_id).name}” was accepted.")
    return {"id": r.id, "status": r.status}


# ------------------------------------------------------------------------------ projects
class ProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=4000)
    member_ids: list[str] | None = None  # None/empty = open to the whole workspace


class ProjectPatch(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=4000)
    member_ids: list[str] | None = None


def _set_project_members(db, p: Project, member_ids: list[str] | None):
    db.execute(delete(ProjectMember).where(ProjectMember.project_id == p.id))
    if member_ids:
        ws_members = set(db.execute(select(WorkspaceMember.user_id).where(WorkspaceMember.workspace_id == p.workspace_id)).scalars())
        unknown = set(member_ids) - ws_members
        if unknown:
            _err(400, "Project members must belong to the workspace.", "bad_request")
        for uid in set(member_ids) | {p.created_by}:
            db.add(ProjectMember(project_id=p.id, user_id=uid))


@router.get("/workspaces/{workspace_id}/projects")
def list_projects(workspace_id: str, user: CurrentUser = Depends(current_user), db=Depends(get_db)):
    membership(db, workspace_id, user.id)
    return [_project_json(db, p) for p in _visible_projects(db, workspace_id, user.id)]


@router.post("/workspaces/{workspace_id}/projects")
def create_project(workspace_id: str, body: ProjectIn, user: CurrentUser = Depends(current_user), db=Depends(get_db)):
    require_owner(db, workspace_id, user.id)
    name = " ".join(body.name.split())
    if not name:
        _err(400, "Give the project a name.", "bad_request")
    p = Project(id=uuid.uuid4().hex[:16], workspace_id=workspace_id, name=name, description=body.description.strip(),
                created_by=user.id)
    db.add(p)
    db.flush()
    _set_project_members(db, p, body.member_ids)
    db.commit()
    log_activity(db, user.id, "project", f"Created project “{p.name}”.")
    warning = sync_workspace_chat(db, workspace_id)
    return {**_project_json(db, p), "chat_warning": warning}


@router.get("/projects/{project_id}")
def project_detail(project_id: str, user: CurrentUser = Depends(current_user), db=Depends(get_db)):
    p, m = project_access(db, project_id, user.id)
    ws = db.get(Workspace, p.workspace_id)
    return {**_project_json(db, p), "workspace": {"id": ws.id, "name": ws.name}, "role": m.role,
            "files": _files_json(db, select(SharedFile).where(SharedFile.project_id == p.id))}


@router.patch("/projects/{project_id}")
def update_project(project_id: str, body: ProjectPatch, user: CurrentUser = Depends(current_user), db=Depends(get_db)):
    p, _ = project_access(db, project_id, user.id)
    require_owner(db, p.workspace_id, user.id)
    if body.name is not None:
        name = " ".join(body.name.split())
        if not name:
            _err(400, "The name can't be empty.", "bad_request")
        p.name = name
    if body.description is not None:
        p.description = body.description.strip()
    if body.member_ids is not None:
        _set_project_members(db, p, body.member_ids)
    p.updated_at = datetime.now(timezone.utc)
    db.commit()
    sync_workspace_chat(db, p.workspace_id)
    return _project_json(db, p)


@router.delete("/projects/{project_id}")
def delete_project(project_id: str, user: CurrentUser = Depends(current_user), db=Depends(get_db)):
    p, _ = project_access(db, project_id, user.id)
    require_owner(db, p.workspace_id, user.id)
    for f in db.execute(select(SharedFile).where(SharedFile.project_id == p.id)).scalars():
        (UPLOAD_DIR / f.storage_name).unlink(missing_ok=True)
    db.execute(delete(FileBlob).where(FileBlob.id.in_(select(SharedFile.id).where(SharedFile.project_id == p.id))))
    db.execute(delete(SharedFile).where(SharedFile.project_id == p.id))
    db.execute(delete(ProjectMember).where(ProjectMember.project_id == p.id))
    name = p.name
    db.delete(p)
    db.commit()
    if sc.configured():
        sc.delete_channel(sc.project_channel_id(project_id))
    log_activity(db, user.id, "project", f"Deleted project “{name}”.")
    return {"deleted": project_id}


# ------------------------------------------------------------------------------ Stream chat
@router.post("/stream/token")
def stream_token(user: CurrentUser = Depends(current_user), db=Depends(get_db)):
    if not sc.configured():
        _err(503, "Chat isn't set up yet. Add STREAM_API_KEY and STREAM_API_SECRET to backend/.env.", "chat_not_configured")
    me = _person(db, user.id)
    sc.upsert_users([me])
    return {"api_key": sc.STREAM_API_KEY, "user": me, "token": sc.user_token(user.id)}


@router.get("/messages/channels")
def message_channels(workspace_id: str | None = None, user: CurrentUser = Depends(current_user), db=Depends(get_db)):
    """Channels this user may use. Also re-syncs Stream membership so it always matches the database."""
    ws_ids = [workspace_id] if workspace_id else list(
        db.execute(select(WorkspaceMember.workspace_id).where(WorkspaceMember.user_id == user.id)).scalars())
    out, warning = [], None
    for wid in ws_ids:
        membership(db, wid, user.id)
        warning = sync_workspace_chat(db, wid) or warning
        ws = db.get(Workspace, wid)
        out.append({"id": sc.workspace_channel_id(ws.id), "kind": "workspace", "name": "General", "workspace_id": ws.id,
                    "workspace_name": ws.name, "project_id": None})
        for p in _visible_projects(db, ws.id, user.id):
            out.append({"id": sc.project_channel_id(p.id), "kind": "project", "name": p.name, "workspace_id": ws.id,
                        "workspace_name": ws.name, "project_id": p.id})
    return {"configured": sc.configured(), "warning": warning, "channels": out}


# ------------------------------------------------------------------------------ files
def _files_json(db, query) -> list[dict]:
    rows = db.execute(query.order_by(SharedFile.created_at.desc()).limit(200)).scalars().all()
    return [{"id": f.id, "filename": f.filename, "content_type": f.content_type, "size": f.size,
             "uploader": _person(db, f.uploader_id), "workspace_id": f.workspace_id, "project_id": f.project_id,
             "created_at": f.created_at.isoformat(), "download_url": f"/api/files/{f.id}"} for f in rows]


def _check_file(filename: str, content_type: str, data: bytes) -> str:
    ext = Path(filename).suffix.lower()
    if ext not in FILE_TYPES:
        _err(400, "That file type isn't allowed. Share PDF, Word, Excel, PowerPoint, PNG/JPG, TXT or ZIP files.",
             "file_type")
    if not data:
        _err(400, "That file is empty.", "file_empty")
    if len(data) > MAX_FILE_BYTES:
        _err(400, f"Files can be up to {MAX_FILE_BYTES // (1024 * 1024)} MB.", "file_size")
    mimes, magic = FILE_TYPES[ext]
    if not magic(data):
        _err(400, f"The file's contents don't match a real {ext[1:].upper()} file.", "file_type")
    return next(iter(mimes)) if content_type not in mimes else content_type


@router.post("/files")
async def upload_file(file: UploadFile = File(...), workspace_id: str = Form(...), project_id: str | None = Form(None),
                      message: str = Form(""), user: CurrentUser = Depends(current_user), db=Depends(get_db)):
    if project_id:
        p, _ = project_access(db, project_id, user.id)
        if p.workspace_id != workspace_id:
            _err(400, "That project belongs to another workspace.", "bad_request")
        channel_id = sc.project_channel_id(project_id)
    else:
        membership(db, workspace_id, user.id)
        channel_id = sc.workspace_channel_id(workspace_id)
    data = await file.read(MAX_FILE_BYTES + 1)
    filename = Path(file.filename or "file").name[:200]
    ctype = _check_file(filename, file.content_type or "", data)

    fid = uuid.uuid4().hex
    rec = SharedFile(id=fid, workspace_id=workspace_id, project_id=project_id, uploader_id=user.id, filename=filename,
                     content_type=ctype, size=len(data), storage_name=fid)
    db.add(rec)
    db.flush()
    # Bytes live in the database (not the server disk), so files survive restarts on free hosting.
    db.add(FileBlob(id=fid, data=data))
    db.commit()

    chat_warning = None
    if sc.configured():
        try:
            # The attachment points at Sahakarya's authenticated download URL, never at a public file.
            rec.message_id = sc.send_message(channel_id, user.id, message.strip(), [{
                "type": "file", "title": filename, "mime_type": ctype, "file_size": len(data),
                "asset_url": f"/api/files/{fid}", "sahakarya_file_id": fid}])
            db.commit()
        except Exception as e:  # noqa: BLE001
            print(f"[stream] file message failed: {e!r}")
            chat_warning = "The file was saved, but it couldn't be posted to the chat right now."
    log_activity(db, user.id, "file", f"Shared {filename}.")
    return {**_files_json(db, select(SharedFile).where(SharedFile.id == fid))[0], "chat_warning": chat_warning}


@router.get("/files")
def list_files(workspace_id: str, project_id: str | None = None, user: CurrentUser = Depends(current_user),
               db=Depends(get_db)):
    if project_id:
        project_access(db, project_id, user.id)
        return _files_json(db, select(SharedFile).where(SharedFile.project_id == project_id))
    membership(db, workspace_id, user.id)
    return _files_json(db, select(SharedFile).where(SharedFile.workspace_id == workspace_id, SharedFile.project_id.is_(None)))


@router.get("/files/{file_id}")
def download_file(file_id: str, user: CurrentUser = Depends(current_user), db=Depends(get_db)):
    f = db.get(SharedFile, file_id)
    if not f:
        _err(404, "File not found, or you don't have access to it.", "no_access")
    if f.project_id:
        project_access(db, f.project_id, user.id)
    else:
        membership(db, f.workspace_id, user.id)
    headers = {"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"}
    blob = db.get(FileBlob, f.id)
    if blob is not None:
        disposition = "attachment; filename*=UTF-8''" + quote(f.filename)
        return Response(content=blob.data, media_type=f.content_type,
                        headers={**headers, "Content-Disposition": disposition})
    path = UPLOAD_DIR / f.storage_name  # files uploaded before database storage
    if not path.exists():
        _err(404, "This file is no longer available.", "not_found")
    return FileResponse(path, media_type=f.content_type, filename=f.filename, headers=headers)
