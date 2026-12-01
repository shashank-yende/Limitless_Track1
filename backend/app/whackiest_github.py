"""wHACKiest (Brownie Challenge 1) inside Sahakarya.

Uses the user's GitHub token from the Descope outbound app to:
  * classify a repository's recent commits with the wHACKiest convention,
  * preview / commit a personalised README (same generator the GitHub Action runs),
  * install the commit hooks + README Action into a repository in a single commit.
"""
import base64
import sys
from pathlib import Path

import httpx

KIT_DIR = Path(__file__).resolve().parents[2] / "whackiest"
sys.path.insert(0, str(KIT_DIR))
import generate_readme as kit_readme  # noqa: E402
import whackiest_commit as kit_commit  # noqa: E402

API = "https://api.github.com"
REQUIRED_SCOPES = {"repo": "read code, commit files and README", "workflow": "add the README GitHub Action"}


class NeedsPermission(Exception):
    def __init__(self, scope: str, message: str):
        super().__init__(message)
        self.scope = scope


def _h(token):
    return {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "sahakarya-whackiest"}


def _req(token, method, path, **kw):
    r = httpx.request(method, f"{API}{path}", headers=_h(token), timeout=30, **kw)
    if r.status_code >= 400:
        text = r.text.lower()
        if "workflow" in text and "scope" in text:
            raise NeedsPermission("workflow", "GitHub needs the 'workflow' permission to add the README Action. "
                                              "Add the workflow scope to the GitHub app in Descope and reconnect GitHub.")
        r.raise_for_status()
    return r.json() if r.content else {}


def token_scopes(token) -> list[str]:
    r = httpx.get(f"{API}/user", headers=_h(token), timeout=20)
    r.raise_for_status()
    return [s.strip() for s in (r.headers.get("x-oauth-scopes") or "").split(",") if s.strip()]


def status(token, repo: str) -> dict:
    scopes = token_scopes(token)
    missing = [s for s in REQUIRED_SCOPES if s not in scopes]
    installed = readme_managed = False
    try:
        _req(token, "GET", f"/repos/{repo}/contents/.whackiest/whackiest_commit.py")
        installed = True
    except (httpx.HTTPStatusError, NeedsPermission):
        pass
    try:
        rd = _req(token, "GET", f"/repos/{repo}/contents/README.md")
        readme_managed = kit_readme.START in base64.b64decode(rd.get("content", "")).decode("utf-8", "replace")
    except (httpx.HTTPStatusError, NeedsPermission):
        pass
    return {"scopes": scopes, "missing": [{"scope": s, "why": REQUIRED_SCOPES[s]} for s in missing],
            "installed": installed, "readme_managed": readme_managed}


# ------------------------------------------------------------------------------- commits
def classify_commits(token, repo: str, limit: int = 8) -> list[dict]:
    try:
        commits = _req(token, "GET", f"/repos/{repo}/commits", params={"per_page": min(int(limit), 20)})
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 409:  # empty repository
            return []
        raise
    out = []
    for c in commits:
        detail = _req(token, "GET", f"/repos/{repo}/commits/{c['sha']}")
        files = [{"path": f["filename"], "old_path": f.get("previous_filename"),
                  "status": {"added": "A", "removed": "D", "renamed": "R"}.get(f["status"], "M"),
                  "patch": (f.get("patch") or "")[:20000]} for f in detail.get("files", [])[:60]]
        original = c["commit"]["message"].split("\n")[0]
        compliant = bool(kit_commit.MESSAGE_RE.match(original) or kit_commit.PASSTHROUGH_RE.match(original))
        r = kit_commit.classify(files, message=None if compliant else original) if files else None
        suggested = original if compliant else (
            f"{r['prefix']}: {original[0].lower() + original[1:]}" if r and original else None)
        out.append({"sha": c["sha"][:7], "url": c["html_url"], "original": original, "compliant": compliant,
                    "prefix": (original.split(":")[0] if kit_commit.MESSAGE_RE.match(original) else None) if compliant else (r["prefix"] if r else None),
                    "suggested": suggested, "confidence": r["confidence"] if r else None,
                    "alternatives": r["alternatives"] if r else [], "mixed": r["mixed"] if r else False,
                    "author": (c.get("author") or {}).get("login") or c["commit"]["author"]["name"],
                    "date": c["commit"]["author"]["date"]})
    return out


# ------------------------------------------------------------------------------- README
def preview_readme(token, repo: str, problem_statement: str | None = None) -> dict:
    import os
    if problem_statement:
        os.environ["PROBLEM_STATEMENT"] = problem_statement
    try:
        src = kit_readme.GitHubSource(token, repo)
        res = kit_readme.build(src, use_ai=True, force=True)
    finally:
        os.environ.pop("PROBLEM_STATEMENT", None)
    f = res["facts"]
    return {"readme": res["readme"], "mode": res["mode"], "category": f["category"],
            "category_label": f["category_label"], "technologies": f["technologies"], "languages": f["languages"],
            "has_problem_statement": bool(f["problem_statement"])}


def commit_readme(token, repo: str, content: str) -> dict:
    sha = None
    try:
        sha = _req(token, "GET", f"/repos/{repo}/contents/README.md").get("sha")
    except httpx.HTTPStatusError:
        pass
    body = {"message": "scribble: refresh README with wHACKiest",
            "content": base64.b64encode(content.encode("utf-8")).decode()}
    if sha:
        body["sha"] = sha
    r = _req(token, "PUT", f"/repos/{repo}/contents/README.md", json=body)
    return {"url": r["content"]["html_url"], "commit": r["commit"]["sha"][:7]}


def update_readme(token, repo: str) -> dict:
    """Regenerate and commit in one step (used by the AI assistant after approval)."""
    return commit_readme(token, repo, preview_readme(token, repo)["readme"])


# ------------------------------------------------------------------------------- install
def kit_files(include_workflow: bool, problem_statement: str | None) -> list[dict]:
    files = [
        (".whackiest/whackiest_commit.py", (KIT_DIR / "whackiest_commit.py").read_text(encoding="utf-8"), "100644"),
        (".whackiest/generate_readme.py", (KIT_DIR / "generate_readme.py").read_text(encoding="utf-8"), "100644"),
        (".whackiest/README.md", (KIT_DIR / "README.md").read_text(encoding="utf-8"), "100644"),
        (".whackiest/.gitattributes", "hooks/* text eol=lf\n*.py text eol=lf\n", "100644"),
    ]
    for name in kit_commit.HOOK_NAMES:
        files.append((f".whackiest/hooks/{name}", kit_commit.HOOK_SHIM.format(name=name), "100755"))
    if include_workflow:
        files.append((".github/workflows/whackiest-readme.yml",
                      (KIT_DIR / "workflows" / "whackiest-readme.yml").read_text(encoding="utf-8"), "100644"))
    if problem_statement and problem_statement.strip():
        files.append(("PROBLEM_STATEMENT.md", problem_statement.strip() + "\n", "100644"))
    return [{"path": p, "mode": m, "type": "blob", "content": c} for p, c, m in files]


def install(token, repo: str, problem_statement: str | None = None) -> dict:
    scopes = token_scopes(token)
    if "repo" not in scopes and "public_repo" not in scopes:
        raise NeedsPermission("repo", "GitHub needs the 'repo' permission to add files. Reconnect GitHub.")
    include_workflow = "workflow" in scopes
    info = _req(token, "GET", f"/repos/{repo}")
    branch = info["default_branch"]
    try:
        head = _req(token, "GET", f"/repos/{repo}/git/ref/heads/{branch}")["object"]["sha"]
    except httpx.HTTPStatusError as e:
        if e.response.status_code not in (404, 409):
            raise
        # Empty repository: the Git Data API needs a first commit, so create one with the contents API.
        _req(token, "PUT", f"/repos/{repo}/contents/.whackiest/README.md", json={
            "message": "blueprint: initialise repository for wHACKiest",
            "content": base64.b64encode((KIT_DIR / "README.md").read_bytes()).decode()})
        head = _req(token, "GET", f"/repos/{repo}/git/ref/heads/{branch}")["object"]["sha"]
    base_tree = _req(token, "GET", f"/repos/{repo}/git/commits/{head}")["tree"]["sha"]
    tree = _req(token, "POST", f"/repos/{repo}/git/trees",
                json={"base_tree": base_tree, "tree": kit_files(include_workflow, problem_statement)})
    commit = _req(token, "POST", f"/repos/{repo}/git/commits", json={
        "message": "blueprint: add wHACKiest commit hooks and README action", "tree": tree["sha"], "parents": [head]})
    _req(token, "PATCH", f"/repos/{repo}/git/refs/heads/{branch}", json={"sha": commit["sha"]})
    return {"commit": commit["sha"][:7], "branch": branch, "workflow_installed": include_workflow,
            "url": f"https://github.com/{repo}/commit/{commit['sha']}",
            "next_step": "Each developer runs once after pulling: python .whackiest/whackiest_commit.py install"}
