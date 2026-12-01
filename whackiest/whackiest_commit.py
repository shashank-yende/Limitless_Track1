#!/usr/bin/env python3
"""wHACKiest commit classifier and git hooks.

Inspects staged changes, classifies them with the wHACKiest commit convention and
suggests a `<prefix>: <description>` message that the developer reviews, edits and
approves before the commit is created.

Usage
  python whackiest_commit.py install            # install hooks in the current repo
  python whackiest_commit.py suggest            # print a suggestion for staged changes
  python whackiest_commit.py hook <name> [...]  # called by the git hooks

Standard library only. Optional AI wording via GEMINI_API_KEY or OPENAI_API_KEY
(set WHACKIEST_AI=off to disable). Skip once with WHACKIEST_SKIP=1 or --no-verify.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath

PREFIXES = {
    "whack": "New features",
    "unbreak": "Bug fixes",
    "polish": "UI/UX improvements",
    "brainwave": "AI/ML implementations",
    "experiment": "Experiments and prototypes",
    "blueprint": "Architecture and refactoring",
    "scribble": "Documentation",
    "tune": "Performance improvements",
    "checkpoint": "Testing and validation",
}
MESSAGE_RE = re.compile(r"^(%s): \S.*" % "|".join(PREFIXES))
PASSTHROUGH_RE = re.compile(r"^(Merge |Revert \"|fixup! |squash! |amend! |Initial commit$)")
MAX_SUBJECT = 72

# ----------------------------------------------------------------------------------------------
# Signals
# ----------------------------------------------------------------------------------------------
DOC_EXT = {".md", ".mdx", ".rst", ".adoc", ".txt"}
DOC_NAMES = {"readme", "changelog", "contributing", "license", "authors", "code_of_conduct", "security"}
UI_EXT = {".css", ".scss", ".sass", ".less", ".styl", ".html", ".svg", ".png", ".jpg", ".jpeg", ".gif",
          ".webp", ".ico", ".vue", ".svelte"}
UI_DIRS = {"components", "ui", "styles", "pages", "views", "layouts", "screens", "theme", "assets", "public"}
TEST_RE = re.compile(r"(^|/)(tests?|__tests__|spec|specs|e2e|cypress|playwright)/|(^|/)(test_[^/]+|[^/]+_test\.\w+|"
                     r"[^/]+\.(test|spec)\.\w+|conftest\.py)$")
EXPERIMENT_RE = re.compile(r"(^|/)(experiments?|sandbox|playground|prototypes?|poc|scratch|spikes?|notebooks?)/"
                           r"|\.ipynb$")
ML_FILE_RE = re.compile(r"\.(ipynb|pt|pth|onnx|h5|pkl|joblib|safetensors|tflite)$|(^|/)(models?|ml|ai|training|"
                        r"inference|pipelines?|prompts?|embeddings?|agents?)/")
ARCH_FILES = {"dockerfile", "docker-compose.yml", "docker-compose.yaml", "makefile", "tsconfig.json",
              "vite.config.js", "vite.config.ts", "webpack.config.js", "pyproject.toml", "setup.cfg",
              "package.json", "requirements.txt", "go.mod", "cargo.toml", "pom.xml", "build.gradle"}
CI_RE = re.compile(r"(^|/)\.github/workflows/|(^|/)\.gitlab-ci|(^|/)\.circleci/|jenkinsfile$", re.I)

KEYWORDS = {
    "brainwave": r"\b(torch|tensorflow|keras|sklearn|scikit|transformers|huggingface|openai|anthropic|gemini|"
                 r"genai|langchain|llama|embedding|vector|predict|inference|fine.?tun|train(ing)?_?|model\.fit|"
                 r"prompt|llm|neural|classifier|regression|dataset|tokeniz)\w*",
    "unbreak": r"\b(fix(es|ed)?|bug|hotfix|crash|regression|workaround|patch(ed)?|resolve[sd]?|"
               r"null|undefined|none check|off.by.one|edge case|try:|except|catch\s*\(|raise_for_status|"
               r"is None|!= null|\?\.|guard)\b",
    "tune": r"\b(cache[ds]?|lru_cache|memo(ize|ise)?|usememo|usecallback|debounce|throttle|lazy|batch(ed|ing)?|"
            r"concurren\w*|parallel|async|await|pool(ing)?|index(es|ing)?|optimi[sz]\w*|perf(ormance)?|"
            r"faster|speed ?up|latency|o\(n\)|prefetch|pagination|stream(ing)?)\b",
    "polish": r"\b(classname|style[sd]?|css|tailwind|layout|padding|margin|color|colour|font|theme|"
              r"responsive|animation|transition|hover|aria-|a11y|accessib\w*|tooltip|icon|spacing|align|"
              r"ux|ui|dark ?mode|placeholder|toast)\b",
    "blueprint": r"\b(refactor\w*|restructur\w*|rename[sd]?|extract(ed)?|move[sd]?|interface|abstract|"
                 r"architecture|module|decouple|cleanup|clean up|reorgani[sz]\w*|deprecat\w*|"
                 r"dependency injection|middleware|router|schema|migration)\b",
    "experiment": r"\b(experiment\w*|prototype|poc|proof of concept|spike|wip|try(ing)? out|playground|"
                  r"draft|hack(y)?|temporary|tmp)\b",
    "checkpoint": r"\b(assert\w*|expect\(|describe\(|it\(|pytest|unittest|jest|vitest|mocha|mock\w*|fixture|"
                  r"coverage|test case|should )\b",
    "scribble": r"\b(docstring|readme|documentation|docs?|usage|guide|tutorial|comment)\b",
}
KEYWORD_RES = {k: re.compile(v, re.I) for k, v in KEYWORDS.items()}
ML_IMPORT_RE = re.compile(r"^\+\s*(?:import|from)\s+(torch|tensorflow|keras|sklearn|transformers|xgboost|lightgbm|"
                          r"openai|anthropic|google\.genai|google\.generativeai|langchain\w*|llama_index|"
                          r"sentence_transformers|spacy|nltk|cv2|onnxruntime|jax|datasets)\b"
                          r"|^\+.*(?:require|from)\s*\(?[\"'](@tensorflow|openai|@anthropic-ai|@google/genai|"
                          r"langchain|@xenova/transformers|onnxruntime)", re.M)
# Words developers use in their own messages -> category (used when a message is supplied with -m)
MESSAGE_HINTS = [(r"\b(fix|fixes|fixed|bug|crash|broken|resolve|patch|error|issue)\b", "unbreak"),
                 (r"\b(polish|ui|ux|style|styling|layout|design|css|responsive|theme)\b", "polish"),
                 (r"\b(doc|docs|readme|documentation|guide|typo|comment)\b", "scribble"),
                 (r"\b(test|tests|testing|spec|coverage|validate)\b", "checkpoint"),
                 (r"\b(refactor|restructure|rename|move|cleanup|architecture|reorganize)\b", "blueprint"),
                 (r"\b(perf|performance|optimi[sz]e|faster|speed|cache|latency)\b", "tune"),
                 (r"\b(model|ml|ai|llm|predict|train|embedding|prompt|inference)\b", "brainwave"),
                 (r"\b(experiment|prototype|poc|spike|try|trial)\b", "experiment"),
                 (r"\b(add|adds|added|new|feature|implement|introduce|support)\b", "whack")]


def message_hint(text: str) -> str | None:
    for rx, cat in MESSAGE_HINTS:
        if re.search(rx, text, re.I):
            return cat
    return None


DEF_RE = re.compile(r"^\+\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?(?:def|class|function|func|fn|interface|"
                    r"type|const|let|var)\s+([A-Za-z_][\w]*)", re.M)
ROUTE_RE = re.compile(r"^\+.*?(?:@(?:app|router|bp|api)\.(?:get|post|put|patch|delete|route)|"
                      r"\b(?:app|router)\.(?:get|post|put|patch|delete))\(\s*[\"']([^\"']+)", re.M)
BRANCH_HINTS = [(r"^(feat|feature|whack)[/-]", "whack"), (r"^(fix|bug|hotfix|unbreak)[/-]", "unbreak"),
                (r"^(ui|ux|style|polish)[/-]", "polish"), (r"^(ml|ai|model|brainwave)[/-]", "brainwave"),
                (r"^(exp|spike|poc|experiment)[/-]", "experiment"), (r"^(refactor|arch|blueprint|chore)[/-]", "blueprint"),
                (r"^(docs?|scribble)[/-]", "scribble"), (r"^(perf|tune|optimi[sz]e)[/-]", "tune"),
                (r"^(test|tests|qa|checkpoint)[/-]", "checkpoint")]


# ----------------------------------------------------------------------------------------------
# Reading staged changes
# ----------------------------------------------------------------------------------------------
def git(*args: str, cwd: str | None = None) -> str:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace").stdout


def staged_changes(cwd: str | None = None) -> list[dict]:
    """[{path, old_path, status, patch, added, removed}] for everything staged."""
    files = []
    for line in git("diff", "--cached", "--name-status", "-M", cwd=cwd).splitlines():
        parts = line.split("\t")
        if len(parts) < 2:
            continue
        status = parts[0][0]
        path = parts[-1]
        old = parts[1] if status == "R" and len(parts) > 2 else None
        files.append({"path": path, "old_path": old, "status": status})
    for f in files:
        patch = git("diff", "--cached", "-M", "--unified=1", "--", f["path"], *( [f["old_path"]] if f["old_path"] else []), cwd=cwd)
        f["patch"] = patch[:20000]
    return files


def _count(patch: str) -> tuple[int, int]:
    add = rem = 0
    for ln in patch.splitlines():
        if ln.startswith("+") and not ln.startswith("+++"):
            add += 1
        elif ln.startswith("-") and not ln.startswith("---"):
            rem += 1
    return add, rem


def _changed_text(patch: str) -> str:
    return "\n".join(ln[1:] for ln in patch.splitlines()
                     if (ln.startswith("+") and not ln.startswith("+++")) or (ln.startswith("-") and not ln.startswith("---")))


def _is_comment_only(patch: str) -> bool:
    lines = [ln[1:].strip() for ln in patch.splitlines()
             if ln[:1] in "+-" and not ln.startswith(("+++", "---")) and ln[1:].strip()]
    return bool(lines) and all(l.startswith(("#", "//", "/*", "*", "<!--", '"""', "'''")) for l in lines)


# ----------------------------------------------------------------------------------------------
# Classification
# ----------------------------------------------------------------------------------------------
def classify_file(f: dict) -> Counter:
    """Score one changed file against every category."""
    path = f["path"].replace("\\", "/")
    p = PurePosixPath(path.lower())
    name, ext, parts = p.name, p.suffix, set(p.parts[:-1])
    patch = f.get("patch", "")
    added, removed = _count(patch)
    f["added"], f["removed"] = added, removed
    weight = 1.0 + min(added + removed, 400) / 40.0
    s: Counter = Counter()

    # --- path-based evidence (strong) ---
    if ext in DOC_EXT or p.stem in DOC_NAMES or "docs" in parts or "doc" in parts:
        s["scribble"] += 6
    if TEST_RE.search(path.lower()):
        s["checkpoint"] += 6
    if EXPERIMENT_RE.search(path.lower()):
        s["experiment"] += 5
    if ML_FILE_RE.search(path.lower()):
        s["brainwave"] += 4
    if ext in UI_EXT or parts & UI_DIRS:
        s["polish"] += 3
    if name in ARCH_FILES or CI_RE.search(path):
        s["blueprint"] += 3
    if f["status"] == "R":
        s["blueprint"] += 5
    if f["status"] == "D":
        s["blueprint"] += 2
    if f["status"] == "A" and ext not in DOC_EXT | UI_EXT and not TEST_RE.search(path.lower()):
        s["whack"] += 4
    if _is_comment_only(patch):
        s["scribble"] += 4

    # --- content evidence ---
    text = _changed_text(patch)
    added_text = "\n".join(ln[1:] for ln in patch.splitlines() if ln.startswith("+") and not ln.startswith("+++"))
    for cat, rx in KEYWORD_RES.items():
        hits = len(rx.findall(text))
        if hits:
            s[cat] += min(hits, 8) * 0.6
    ml_imports = ML_IMPORT_RE.findall(patch)
    if ml_imports:
        s["brainwave"] += 6 + 2 * min(len(ml_imports), 4)
    new_defs = DEF_RE.findall(patch)
    new_routes = ROUTE_RE.findall(patch)
    if new_routes:
        s["whack"] += 3 + len(new_routes)
    if new_defs and f["status"] == "M":
        s["whack"] += min(len(new_defs), 5) * 0.8
    if f["status"] == "M" and added and removed and abs(added - removed) <= max(3, 0.25 * (added + removed)) \
            and added + removed <= 30 and not new_defs:
        s["unbreak"] += 2.5  # small, balanced edits to existing code look like fixes
    if f["status"] == "M" and added > 3 * max(removed, 1) and added > 15:
        s["whack"] += 2
    if removed > 2 * max(added, 1) and removed > 20:
        s["blueprint"] += 2
    if "polish" in s and re.search(r"class(Name)?=|style=|sx=", added_text):
        s["polish"] += 2

    for k in list(s):
        s[k] *= weight
    f["scores"] = dict(s)
    f["category"] = s.most_common(1)[0][0] if s else "whack"
    return s


def _branch_hint(cwd: str | None) -> str | None:
    branch = git("rev-parse", "--abbrev-ref", "HEAD", cwd=cwd).strip().lower()
    for rx, cat in BRANCH_HINTS:
        if re.search(rx, branch):
            return cat
    return None


def classify(files: list[dict], branch_hint: str | None = None, message: str | None = None) -> dict:
    """Classify a change set. Works on staged changes or on commits fetched from GitHub.
    `message` is the developer's own wording (if any); it is weighed as strong evidence."""
    total: Counter = Counter()
    for f in files:
        total.update(classify_file(f))
    if branch_hint:
        total[branch_hint] += 4
    hint = message_hint(message) if message else None
    if hint:
        top_now = max(total.values(), default=0)
        total[hint] += max(6.0, 0.9 * top_now)
    if not total:
        total["whack"] = 1
    ranked = total.most_common()
    top, top_score = ranked[0]
    norm = sum(v for _, v in ranked) or 1
    confidence = round(top_score / norm, 2)
    alternatives = [c for c, v in ranked[1:4] if v >= 0.55 * top_score]

    groups: dict[str, list[str]] = defaultdict(list)
    for f in files:
        groups[f["category"]].append(f["path"])
    lines_by_cat = Counter()
    for f in files:
        lines_by_cat[f["category"]] += f.get("added", 0) + f.get("removed", 0) + 1
    all_lines = sum(lines_by_cat.values()) or 1
    significant = [c for c, n in lines_by_cat.most_common() if n / all_lines >= 0.25]
    mixed = len(significant) >= 2 and len(files) >= 2

    return {
        "prefix": top, "confidence": confidence, "alternatives": alternatives,
        "ambiguous": bool(alternatives) or confidence < 0.4, "mixed": mixed,
        "groups": {c: groups[c] for c in significant} if mixed else {},
        "scores": {c: round(v, 1) for c, v in ranked},
        "description": describe(top, files),
    }


# ----------------------------------------------------------------------------------------------
# Descriptions
# ----------------------------------------------------------------------------------------------
def _humanize(token: str) -> str:
    token = re.sub(r"\.(\w+)$", "", token)
    token = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", token)
    return re.sub(r"[_\-.]+", " ", token).strip().lower()


def _area(files: list[dict]) -> str:
    stems = Counter()
    for f in files:
        p = PurePosixPath(f["path"].replace("\\", "/"))
        stem = p.stem if p.stem.lower() not in {"index", "main", "__init__", "app", "mod"} else (p.parent.name or p.stem)
        stems[_humanize(stem)] += f.get("added", 0) + f.get("removed", 0) + 1
    if not stems:
        return "project"
    names = [n for n, _ in stems.most_common(2) if n]
    return " and ".join(names) if len(names) == 2 and len(files) <= 3 else names[0]


def describe(prefix: str, files: list[dict]) -> str:
    focus = [f for f in files if f.get("category") == prefix] or files
    area = _area(focus)
    defs = []
    for f in focus:
        defs += [d for d in DEF_RE.findall(f.get("patch", "")) if len(d) > 2 and not d.isupper()]
    routes = []
    for f in focus:
        routes += ROUTE_RE.findall(f.get("patch", ""))
    added_files = [f for f in focus if f["status"] == "A"]
    renamed = [f for f in focus if f["status"] == "R"]

    if prefix == "whack":
        if routes:
            d = f"add {routes[0]} endpoint" + (f" and {len(routes) - 1} more" if len(routes) > 1 else "")
        elif added_files and len(added_files) <= 2:
            d = "add " + " and ".join(_humanize(PurePosixPath(f["path"]).stem) for f in added_files)
        elif defs:
            d = f"add {_humanize(defs[0])} to {area}"
        else:
            d = f"add {area} functionality"
    elif prefix == "unbreak":
        d = f"fix {_humanize(defs[0])} in {area}" if defs else f"fix {area} handling"
    elif prefix == "polish":
        d = f"improve {area} layout and styling"
    elif prefix == "brainwave":
        d = f"implement {area} pipeline" if not defs else f"implement {_humanize(defs[0])} for {area}"
    elif prefix == "experiment":
        d = f"prototype {area}"
    elif prefix == "blueprint":
        if renamed:
            r = renamed[0]
            d = f"move {_humanize(PurePosixPath(r['old_path']).name)} to {PurePosixPath(r['path']).parent.as_posix() or 'root'}"
        else:
            d = f"restructure {area}"
    elif prefix == "scribble":
        d = f"update {area} docs" if "readme" not in area else "update readme"
    elif prefix == "tune":
        d = f"speed up {area}"
    elif prefix == "checkpoint":
        tested = _humanize(re.sub(r"^test_|_test$|\.(test|spec)$", "", PurePosixPath(focus[0]["path"]).stem))
        d = f"add tests for {tested}" if added_files else f"update tests for {tested}"
    else:
        d = f"update {area}"
    return d[: MAX_SUBJECT - len(prefix) - 2]


# ----------------------------------------------------------------------------------------------
# Optional AI wording (keeps the heuristic prefix unless the model is confident)
# ----------------------------------------------------------------------------------------------
def _llm_config():
    if os.getenv("WHACKIEST_AI", "on").lower() in {"off", "0", "false", "no"}:
        return None
    if os.getenv("GEMINI_API_KEY"):
        main = os.getenv("WHACKIEST_GEMINI_MODEL") or os.getenv("GEMINI_MODEL") or "gemini-3-flash-preview"
        fallbacks = (os.getenv("GEMINI_FALLBACK_MODELS") or "gemini-flash-lite-latest,gemini-3.5-flash-lite").split(",")
        return ("https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
                os.environ["GEMINI_API_KEY"], list(dict.fromkeys([main, *[m.strip() for m in fallbacks if m.strip()]])))
    if os.getenv("OPENAI_API_KEY"):
        return ("https://api.openai.com/v1/chat/completions", os.environ["OPENAI_API_KEY"],
                [os.getenv("WHACKIEST_OPENAI_MODEL") or "gpt-4o-mini"])
    return None


def llm_chat(system: str, user: str, timeout: int = 25, json_mode: bool = False) -> str | None:
    cfg = _llm_config()
    if not cfg:
        return None
    import urllib.error
    url, key, models = cfg
    err: Exception | None = None
    for model in models:  # quota / overload is per model: try the next, lighter one
        body = {"model": model, "temperature": 0.2,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read())["choices"][0]["message"]["content"]
        except urllib.error.HTTPError as e:
            err = e
            if e.code not in (404, 429, 503):
                break
        except Exception as e:  # noqa: BLE001 - AI is optional; fall back silently
            err = e
    if os.getenv("WHACKIEST_DEBUG"):
        print(f"[whackiest] AI unavailable, using offline analysis: {err}", file=sys.stderr)
    return None


def refine_with_ai(result: dict, files: list[dict]) -> dict:
    diff = "\n".join(f"### {f['status']} {f['path']}\n{f.get('patch', '')[:3000]}" for f in files)[:14000]
    system = ("You write git commit messages using the wHACKiest convention. Prefixes: "
              + "; ".join(f"{k} = {v}" for k, v in PREFIXES.items())
              + ". Reply with JSON: {\"prefix\": one prefix, \"description\": imperative, lowercase, no trailing "
                "period, at most 60 characters, specific to the change, \"reason\": one short sentence}.")
    user = (f"Heuristic analysis: prefix={result['prefix']}, scores={result['scores']}, "
            f"mixed={result['mixed']}.\nStaged diff:\n{diff}")
    raw = llm_chat(system, user, json_mode=True)
    if not raw:
        return result
    try:
        data = json.loads(re.sub(r"^```(json)?|```$", "", raw.strip(), flags=re.M))
    except json.JSONDecodeError:
        return result
    prefix = str(data.get("prefix", "")).strip().lower()
    desc = re.sub(r"\s+", " ", str(data.get("description", ""))).strip().rstrip(".")
    if prefix in PREFIXES and desc:
        if prefix != result["prefix"] and prefix not in result["alternatives"]:
            result["alternatives"] = ([result["prefix"]] + result["alternatives"])[:3]
        result["prefix"] = prefix
        result["description"] = desc[0].lower() + desc[1:MAX_SUBJECT - len(prefix) - 2]
        result["reason"] = str(data.get("reason", ""))[:200]
        result["ai"] = True
    return result


def suggest(cwd: str | None = None, use_ai: bool = True, message: str | None = None) -> dict | None:
    files = staged_changes(cwd)
    if not files:
        return None
    result = classify(files, _branch_hint(cwd), message)
    if use_ai:
        result = refine_with_ai(result, files)
    result["message"] = f"{result['prefix']}: {result['description']}"
    result["files"] = [{"path": f["path"], "status": f["status"], "category": f["category"],
                        "added": f.get("added", 0), "removed": f.get("removed", 0)} for f in files]
    return result


# ----------------------------------------------------------------------------------------------
# Hooks
# ----------------------------------------------------------------------------------------------
def _git_dir() -> Path:
    return Path(git("rev-parse", "--git-dir").strip() or ".git")


def _cache_path() -> Path:
    return _git_dir() / "whackiest-suggestion.json"


def _staged_fingerprint() -> str:
    import hashlib
    return hashlib.sha1(git("diff", "--cached", "-M").encode("utf-8", "replace")).hexdigest()


def _explain(r: dict) -> list[str]:
    out = ["# ── wHACKiest suggestion ──────────────────────────────────────────",
           f"# Classified as '{r['prefix']}' ({PREFIXES[r['prefix']]}) · confidence {int(r['confidence'] * 100)}%"
           + (" · worded by AI" if r.get("ai") else "")]
    if r.get("reason"):
        out.append(f"# Why: {r['reason']}")
    if r["alternatives"]:
        out.append("# Could also be: " + ", ".join(f"{a} ({PREFIXES[a]})" for a in r["alternatives"]))
    if r["mixed"]:
        out.append("# This commit mixes several kinds of change. Consider splitting it:")
        for cat, paths in r["groups"].items():
            shown = " ".join(paths[:4]) + (" …" if len(paths) > 4 else "")
            out.append(f"#   {cat:<11} git add {shown}")
    out += ["#", "# Edit the first line if needed. Format: <prefix>: <description>",
            "# Prefixes: " + ", ".join(PREFIXES),
            "# Save and close to commit · empty message aborts · WHACKIEST_SKIP=1 skips the hook",
            "# ───────────────────────────────────────────────────────────────────"]
    return out


def _tty():
    for name in ("/dev/tty", "CONIN$"):
        try:
            return open(name, "r", encoding="utf-8", errors="replace")
        except OSError:
            continue
    return None


def _ask(prompt: str, tty) -> str:
    sys.stderr.write(prompt)
    sys.stderr.flush()
    return (tty.readline() or "").strip()


def hook_pre_commit() -> int:
    """Inspect staged changes up front and cache the suggestion (never blocks the commit)."""
    try:
        r = suggest()
    except Exception as e:  # noqa: BLE001
        print(f"[whackiest] could not analyse staged changes: {e}", file=sys.stderr)
        return 0
    if r:
        r["fingerprint"] = _staged_fingerprint()
        _cache_path().write_text(json.dumps(r), encoding="utf-8")
        note = " (mixed change — consider splitting)" if r["mixed"] else ""
        print(f"[whackiest] staged changes look like: {r['message']}{note}", file=sys.stderr)
    return 0


def _cached_or_new() -> dict | None:
    try:
        r = json.loads(_cache_path().read_text(encoding="utf-8"))
        if r.get("fingerprint") == _staged_fingerprint():
            return r
    except (OSError, json.JSONDecodeError):
        pass
    return suggest()


def hook_prepare_commit_msg(msg_file: str, source: str = "", _sha: str = "") -> int:
    if source in {"merge", "squash", "commit"}:  # merges, squashes and --amend keep their message
        return 0
    path = Path(msg_file)
    existing = path.read_text(encoding="utf-8", errors="replace")
    first = next((l for l in existing.splitlines() if l.strip() and not l.startswith("#")), "")
    if MESSAGE_RE.match(first) or PASSTHROUGH_RE.match(first):
        return 0
    r = suggest(message=first) if first else _cached_or_new()
    if not r:
        return 0

    if first:  # message given with -m / -F: offer to prefix it, keeping the developer's words
        proposed = f"{r['prefix']}: {first[0].lower() + first[1:]}"
        tty = _tty() if sys.stdin is not None else None
        choice = ""
        if tty and os.getenv("WHACKIEST_NONINTERACTIVE") is None:
            sys.stderr.write("\n" + "\n".join(_explain(r)[:4]) + "\n")
            choice = _ask(f"\n  your message : {first}\n  [1] {proposed}\n  [2] {r['message']}\n"
                          f"  [e] edit     [k] keep mine as-is\nChoose [1]: ", tty).lower()
            if choice == "e":
                choice = "1"
                edited = _ask(f"New message [{proposed}]: ", tty)
                proposed = edited or proposed
        chosen = {"2": r["message"], "k": first}.get(choice, proposed)
        lines = existing.splitlines()
        idx = lines.index(first)
        lines[idx] = chosen
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return 0

    comments = [l for l in existing.splitlines() if l.startswith("#")]
    path.write_text("\n".join([r["message"], "", *_explain(r), *comments]) + "\n", encoding="utf-8")
    return 0


def hook_commit_msg(msg_file: str) -> int:
    text = Path(msg_file).read_text(encoding="utf-8", errors="replace")
    first = next((l for l in text.splitlines() if l.strip() and not l.startswith("#")), "")
    if not first or MESSAGE_RE.match(first) or PASSTHROUGH_RE.match(first):
        return 0
    try:
        r = _cached_or_new()
    except Exception:  # noqa: BLE001
        r = None
    hint = f"\n  Suggested: {r['prefix']}: {first[0].lower() + first[1:]}" if r else ""
    sys.stderr.write(
        f"\n✖ wHACKiest: commit message must look like '<prefix>: <description>'.\n  Got: {first}{hint}\n"
        f"  Prefixes: {', '.join(PREFIXES)}\n  (bypass once with WHACKIEST_SKIP=1 or git commit --no-verify)\n\n")
    return 1


# ----------------------------------------------------------------------------------------------
# Installer
# ----------------------------------------------------------------------------------------------
HOOK_SHIM = """#!/bin/sh
# wHACKiest hook (installed by whackiest_commit.py) — do not edit
[ "$WHACKIEST_SKIP" = "1" ] && exit 0
ROOT=$(git rev-parse --show-toplevel)
for PY in python3 python py; do
  if command -v "$PY" >/dev/null 2>&1 && "$PY" -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" >/dev/null 2>&1; then
    exec "$PY" "$ROOT/.whackiest/whackiest_commit.py" hook {name} "$@"
  fi
done
echo "[whackiest] Python 3.8+ not found; skipping hook" >&2
exit 0
"""
HOOK_NAMES = ("pre-commit", "prepare-commit-msg", "commit-msg")


def install(repo: str = ".") -> int:
    root = Path(git("rev-parse", "--show-toplevel", cwd=repo).strip() or repo)
    if not (root / ".git").exists() and not git("rev-parse", "--git-dir", cwd=str(root)).strip():
        print("Not a git repository.", file=sys.stderr)
        return 1
    kit = root / ".whackiest"
    hooks = kit / "hooks"
    hooks.mkdir(parents=True, exist_ok=True)
    me = Path(__file__).resolve()
    if me != (kit / "whackiest_commit.py").resolve():
        shutil.copy2(me, kit / "whackiest_commit.py")
        readme_gen = me.parent / "generate_readme.py"
        if readme_gen.exists():
            shutil.copy2(readme_gen, kit / "generate_readme.py")
        workflow = me.parent / "workflows" / "whackiest-readme.yml"
        target = root / ".github" / "workflows" / "whackiest-readme.yml"
        if workflow.exists() and not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(workflow, target)
            print(f"✔ README action added: {target.relative_to(root).as_posix()}")
    for name in HOOK_NAMES:
        h = hooks / name
        h.write_text(HOOK_SHIM.format(name=name), encoding="utf-8", newline="\n")
        h.chmod(0o755)
    # Hooks are shell scripts: keep LF endings on Windows checkouts too.
    (kit / ".gitattributes").write_text("hooks/* text eol=lf\n*.py text eol=lf\n", encoding="utf-8", newline="\n")
    git("config", "core.hooksPath", ".whackiest/hooks", cwd=str(root))
    print(f"✔ wHACKiest hooks installed in {root}\n  Commit .whackiest/ so teammates get them; each clone runs:\n"
          f"  python .whackiest/whackiest_commit.py install")
    return 0


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    if os.getenv("WHACKIEST_SKIP") == "1":
        return 0
    if not argv or argv[0] in {"-h", "--help"}:
        print(__doc__)
        return 0
    cmd, rest = argv[0], argv[1:]
    if cmd == "install":
        return install(rest[0] if rest else ".")
    if cmd == "suggest":
        r = suggest(use_ai="--no-ai" not in rest)
        if not r:
            print("Nothing staged.")
            return 1
        if "--json" in rest:
            print(json.dumps(r, indent=2))
        else:
            print(r["message"])
            print("\n".join(l[2:] if l.startswith("# ") else l.lstrip("#") for l in _explain(r)[1:-4]))
        return 0
    if cmd == "hook" and rest:
        name, args = rest[0], rest[1:]
        if name == "pre-commit":
            return hook_pre_commit()
        if name == "prepare-commit-msg":
            return hook_prepare_commit_msg(*args)
        if name == "commit-msg":
            return hook_commit_msg(*args)
    print(f"Unknown command: {' '.join(argv)}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
