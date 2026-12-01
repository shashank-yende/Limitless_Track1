import json

import httpx

from .registry import S, tool, truncate

API = "https://www.googleapis.com/drive/v3"
UPLOAD = "https://www.googleapis.com/upload/drive/v3/files"
FIELDS = "files(id,name,mimeType,modifiedTime,webViewLink,owners(displayName)),nextPageToken"
EXPORTS = {
    "application/vnd.google-apps.document": "text/plain",
    "application/vnd.google-apps.spreadsheet": "text/csv",
    "application/vnd.google-apps.presentation": "text/plain",
}


def _h(token):
    return {"Authorization": f"Bearer {token}"}


def _files(r):
    return [{"id": f["id"], "name": f["name"], "mimeType": f["mimeType"], "modified": f.get("modifiedTime"),
             "url": f.get("webViewLink"), "owner": ((f.get("owners") or [{}])[0]).get("displayName")}
            for f in r.get("files", [])]


@tool("gdrive_list_files", "gdrive", "List the user's recent Google Drive files.",
      {"limit": S("Max files (default 20)", "integer")})
def list_files(token, limit: int = 20):
    r = httpx.get(f"{API}/files", headers=_h(token), timeout=20, params={
        "pageSize": min(int(limit), 100), "orderBy": "modifiedTime desc",
        "q": "trashed = false", "fields": FIELDS})
    r.raise_for_status()
    return _files(r.json())


@tool("gdrive_search_files", "gdrive", "Search Google Drive files by name or full text.",
      {"query": S("Search text")}, ["query"])
def search_files(token, query: str):
    q = query.replace("\\", "\\\\").replace("'", "\\'")
    r = httpx.get(f"{API}/files", headers=_h(token), timeout=20, params={
        "pageSize": 25, "fields": FIELDS,
        "q": f"trashed = false and (name contains '{q}' or fullText contains '{q}')"})
    r.raise_for_status()
    return _files(r.json())


@tool("gdrive_read_file", "gdrive", "Read the text content of a Google Drive file (Docs, Sheets, Slides, text).",
      {"file_id": S("Drive file id")}, ["file_id"])
def read_file(token, file_id: str):
    meta = httpx.get(f"{API}/files/{file_id}", headers=_h(token), timeout=20,
                     params={"fields": "id,name,mimeType,webViewLink"})
    meta.raise_for_status()
    m = meta.json()
    mime = m["mimeType"]
    if mime in EXPORTS:
        r = httpx.get(f"{API}/files/{file_id}/export", headers=_h(token), timeout=30,
                      params={"mimeType": EXPORTS[mime]})
    elif mime.startswith("text/") or mime in ("application/json", "application/xml"):
        r = httpx.get(f"{API}/files/{file_id}", headers=_h(token), timeout=30, params={"alt": "media"})
    else:
        return {"name": m["name"], "mimeType": mime, "url": m.get("webViewLink"),
                "content": "(binary file; content not readable as text)"}
    r.raise_for_status()
    return {"name": m["name"], "mimeType": mime, "url": m.get("webViewLink"), "content": truncate(r.text, 8000)}


@tool("gdrive_create_doc", "gdrive", "Create a new Google Doc with text content (requires user approval).",
      {"title": S("Document title"), "content": S("Plain text / markdown content")}, ["title", "content"], write=True)
def create_doc(token, title: str, content: str):
    boundary = "sahakarya_boundary"
    meta = json.dumps({"name": title, "mimeType": "application/vnd.google-apps.document"})
    body = (f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{meta}\r\n"
            f"--{boundary}\r\nContent-Type: text/plain; charset=UTF-8\r\n\r\n{content}\r\n--{boundary}--")
    r = httpx.post(UPLOAD, headers={**_h(token), "Content-Type": f"multipart/related; boundary={boundary}"},
                   params={"uploadType": "multipart", "fields": "id,name,webViewLink"},
                   content=body.encode("utf-8"), timeout=30)
    r.raise_for_status()
    f = r.json()
    return {"id": f["id"], "name": f["name"], "url": f.get("webViewLink")}
