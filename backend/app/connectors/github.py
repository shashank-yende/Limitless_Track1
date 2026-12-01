import base64

import httpx

from .registry import S, tool, truncate

API = "https://api.github.com"


def _h(token):
    return {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "sahakarya"}


def _get(token, path, **params):
    r = httpx.get(f"{API}{path}", headers=_h(token), params=params, timeout=20)
    r.raise_for_status()
    return r.json()


def _post(token, path, body):
    r = httpx.post(f"{API}{path}", headers=_h(token), json=body, timeout=20)
    r.raise_for_status()
    return r.json()


@tool("github_get_me", "github", "Get the authenticated GitHub user's profile.")
def get_me(token):
    u = _get(token, "/user")
    return {k: u.get(k) for k in ("login", "name", "bio", "public_repos", "followers", "html_url", "avatar_url")}


@tool("github_list_repos", "github", "List the user's GitHub repositories, most recently updated first.",
      {"limit": S("Max repos (default 20)", "integer")})
def list_repos(token, limit: int = 20):
    repos = _get(token, "/user/repos", sort="updated", per_page=min(int(limit), 100))
    return [{"full_name": r["full_name"], "description": r.get("description"), "language": r.get("language"),
             "private": r["private"], "stars": r["stargazers_count"], "open_issues": r["open_issues_count"],
             "updated_at": r["updated_at"], "url": r["html_url"]} for r in repos]


@tool("github_get_repo", "github", "Get details, languages and README of a repository.",
      {"repo": S("owner/name")}, ["repo"])
def get_repo(token, repo: str):
    r = _get(token, f"/repos/{repo}")
    langs = _get(token, f"/repos/{repo}/languages")
    try:
        rd = _get(token, f"/repos/{repo}/readme")
        readme = base64.b64decode(rd["content"]).decode("utf-8", "ignore")
    except httpx.HTTPStatusError:
        readme = ""
    return {"full_name": r["full_name"], "description": r.get("description"), "default_branch": r["default_branch"],
            "topics": r.get("topics"), "languages": langs, "stars": r["stargazers_count"],
            "forks": r["forks_count"], "open_issues": r["open_issues_count"], "url": r["html_url"],
            "readme": truncate(readme, 3000)}


@tool("github_list_issues", "github", "List issues of a repository.",
      {"repo": S("owner/name"), "state": S("open|closed|all", enum=["open", "closed", "all"]),
       "limit": S("Max items", "integer")}, ["repo"])
def list_issues(token, repo: str, state: str = "open", limit: int = 20):
    items = _get(token, f"/repos/{repo}/issues", state=state, per_page=min(int(limit), 100))
    return [{"number": i["number"], "title": i["title"], "state": i["state"], "user": i["user"]["login"],
             "labels": [l["name"] for l in i.get("labels", [])], "is_pr": "pull_request" in i,
             "created_at": i["created_at"], "url": i["html_url"], "body": truncate(i.get("body"), 500)}
            for i in items]


@tool("github_list_pulls", "github", "List pull requests of a repository.",
      {"repo": S("owner/name"), "state": S("open|closed|all", enum=["open", "closed", "all"])}, ["repo"])
def list_pulls(token, repo: str, state: str = "open"):
    items = _get(token, f"/repos/{repo}/pulls", state=state, per_page=30)
    return [{"number": p["number"], "title": p["title"], "state": p["state"], "user": p["user"]["login"],
             "draft": p.get("draft"), "head": p["head"]["ref"], "base": p["base"]["ref"],
             "url": p["html_url"]} for p in items]


@tool("github_list_commits", "github", "List recent commits of a repository.",
      {"repo": S("owner/name"), "limit": S("Max commits", "integer")}, ["repo"])
def list_commits(token, repo: str, limit: int = 20):
    try:
        items = _get(token, f"/repos/{repo}/commits", per_page=min(int(limit), 100))
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 409:  # empty repository: no commits yet
            return []
        raise
    return [{"sha": c["sha"][:7], "message": c["commit"]["message"].split("\n")[0],
             "author": (c.get("author") or {}).get("login") or c["commit"]["author"]["name"],
             "date": c["commit"]["author"]["date"], "url": c["html_url"]} for c in items]


@tool("github_get_file", "github", "Read a file from a repository.",
      {"repo": S("owner/name"), "path": S("File path"), "ref": S("Branch/sha (optional)")}, ["repo", "path"])
def get_file(token, repo: str, path: str, ref: str | None = None):
    params = {"ref": ref} if ref else {}
    f = _get(token, f"/repos/{repo}/contents/{path}", **params)
    if isinstance(f, list):
        return {"type": "dir", "entries": [{"name": e["name"], "type": e["type"], "path": e["path"]} for e in f]}
    return {"path": f["path"], "content": truncate(base64.b64decode(f.get("content", "")).decode("utf-8", "ignore"), 6000)}


@tool("github_list_notifications", "github", "List the user's unread GitHub notifications.")
def list_notifications(token):
    items = _get(token, "/notifications", per_page=30)
    return [{"repo": n["repository"]["full_name"], "type": n["subject"]["type"], "title": n["subject"]["title"],
             "reason": n["reason"], "updated_at": n["updated_at"]} for n in items]


@tool("github_create_issue", "github", "Create an issue in a repository (requires user approval).",
      {"repo": S("owner/name"), "title": S("Issue title"), "body": S("Markdown body"),
       "labels": {"type": "array", "items": {"type": "string"}}}, ["repo", "title"], write=True)
def create_issue(token, repo: str, title: str, body: str = "", labels: list | None = None):
    i = _post(token, f"/repos/{repo}/issues", {"title": title, "body": body, "labels": labels or []})
    return {"number": i["number"], "url": i["html_url"]}


@tool("github_comment_issue", "github", "Comment on an issue or pull request (requires user approval).",
      {"repo": S("owner/name"), "number": S("Issue/PR number", "integer"), "body": S("Comment markdown")},
      ["repo", "number", "body"], write=True)
def comment_issue(token, repo: str, number: int, body: str):
    c = _post(token, f"/repos/{repo}/issues/{int(number)}/comments", {"body": body})
    return {"url": c["html_url"]}
