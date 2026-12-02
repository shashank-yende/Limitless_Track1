#!/usr/bin/env python3
"""wHACKiest personalised README generator.

Understands what a repository is about (hackathon problem statement + repository contents),
detects its category, technologies and key features, and writes a README whose sections fit
that kind of project. Existing documentation outside the managed block is preserved.

  python generate_readme.py [--repo PATH] [--write] [--force] [--problem-file FILE]

Runs locally or in GitHub Actions. Standard library only. Uses GEMINI_API_KEY or
OPENAI_API_KEY when available for richer writing; otherwise builds the README from the
facts it found (never from a generic template).
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parent))
from whackiest_commit import llm_chat  # noqa: E402  (shared optional AI client)

START = "<!-- whackiest:readme:start"
END = "<!-- whackiest:readme:end -->"
IGNORED_DIRS = {".git", "node_modules", "dist", "build", ".next", ".venv", "venv", "env", "__pycache__",
                ".mypy_cache", ".pytest_cache", "coverage", ".idea", ".vscode", "target", "vendor", ".whackiest",
                ".turbo", ".cache", "out", ".gradle", "Pods"}
IGNORED_FILES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock", "Cargo.lock", ".DS_Store"}
PROBLEM_FILES = ["PROBLEM_STATEMENT.md", "problem_statement.md", "PROBLEM.md", "HACKATHON.md",
                 "docs/problem-statement.md", "docs/PROBLEM_STATEMENT.md", ".github/problem-statement.md",
                 "problem_statement.txt", "PROBLEM_STATEMENT.txt"]
LANG_BY_EXT = {".py": "Python", ".js": "JavaScript", ".jsx": "JavaScript", ".ts": "TypeScript", ".tsx": "TypeScript",
               ".go": "Go", ".rs": "Rust", ".java": "Java", ".kt": "Kotlin", ".swift": "Swift", ".rb": "Ruby",
               ".php": "PHP", ".cs": "C#", ".cpp": "C++", ".c": "C", ".dart": "Dart", ".sol": "Solidity",
               ".ipynb": "Jupyter Notebook", ".r": "R", ".scala": "Scala", ".vue": "Vue", ".svelte": "Svelte",
               ".sh": "Shell", ".ps1": "PowerShell", ".html": "HTML", ".css": "CSS", ".scss": "SCSS", ".sql": "SQL"}

# dependency / keyword -> (technology label, category votes)
TECH = {
    "react": ("React", {"web-app": 3}), "next": ("Next.js", {"web-app": 3}), "vue": ("Vue", {"web-app": 3}),
    "svelte": ("Svelte", {"web-app": 3}), "@angular/core": ("Angular", {"web-app": 3}), "vite": ("Vite", {"web-app": 1}),
    "tailwindcss": ("Tailwind CSS", {"web-app": 1}), "express": ("Express", {"web-app": 2, "api-service": 2}),
    "fastapi": ("FastAPI", {"web-app": 2, "api-service": 2}), "flask": ("Flask", {"web-app": 2}),
    "django": ("Django", {"web-app": 3}), "sqlalchemy": ("SQLAlchemy", {}), "prisma": ("Prisma", {}),
    "mongoose": ("MongoDB", {}), "pymongo": ("MongoDB", {}), "psycopg": ("PostgreSQL", {}), "pg": ("PostgreSQL", {}),
    "redis": ("Redis", {}), "@descope/react-sdk": ("Descope", {"web-app": 1}), "descope": ("Descope", {}),
    "torch": ("PyTorch", {"ai-ml": 5}), "tensorflow": ("TensorFlow", {"ai-ml": 5}), "keras": ("Keras", {"ai-ml": 4}),
    "scikit-learn": ("scikit-learn", {"ai-ml": 5}), "sklearn": ("scikit-learn", {"ai-ml": 5}),
    "transformers": ("Hugging Face Transformers", {"ai-ml": 5}), "xgboost": ("XGBoost", {"ai-ml": 4}),
    "pandas": ("pandas", {"ai-ml": 1, "data": 2}), "numpy": ("NumPy", {"ai-ml": 1}),
    "openai": ("OpenAI API", {"ai-ml": 2}), "anthropic": ("Anthropic API", {"ai-ml": 2}),
    "google-generativeai": ("Gemini API", {"ai-ml": 2}), "google-genai": ("Gemini API", {"ai-ml": 2}),
    "langchain": ("LangChain", {"ai-ml": 3}), "llama-index": ("LlamaIndex", {"ai-ml": 3}),
    "mcp": ("Model Context Protocol", {"ai-ml": 1, "developer-tool": 1}),
    "stripe": ("Stripe", {"fintech": 5}), "plaid": ("Plaid", {"fintech": 5}), "razorpay": ("Razorpay", {"fintech": 5}),
    "paypal": ("PayPal", {"fintech": 4}), "web3": ("Web3", {"blockchain": 5}), "ethers": ("ethers.js", {"blockchain": 5}),
    "hardhat": ("Hardhat", {"blockchain": 5}), "react-native": ("React Native", {"mobile-app": 6}),
    "expo": ("Expo", {"mobile-app": 5}), "flutter": ("Flutter", {"mobile-app": 6}),
    "click": ("Click", {"developer-tool": 4}), "typer": ("Typer", {"developer-tool": 4}),
    "commander": ("Commander.js", {"developer-tool": 4}), "yargs": ("yargs", {"developer-tool": 4}),
    "cobra": ("Cobra", {"developer-tool": 4}), "@actions/core": ("GitHub Actions toolkit", {"developer-tool": 4}),
    "pygame": ("Pygame", {"game": 6}), "phaser": ("Phaser", {"game": 6}), "three": ("three.js", {"web-app": 1}),
    "paho-mqtt": ("MQTT", {"iot": 5}), "pyserial": ("PySerial", {"iot": 4}), "airflow": ("Airflow", {"data": 5}),
    "pyspark": ("Spark", {"data": 5}), "dbt-core": ("dbt", {"data": 5}), "streamlit": ("Streamlit", {"ai-ml": 1, "data": 1}),
}
TEXT_SIGNALS = {
    "ai-ml": r"\b(machine learning|deep learning|neural|model training|dataset|prediction|classifier|llm|"
             r"large language model|computer vision|nlp|embedding|fine-?tun|inference|ai agent|generative ai)\b",
    "fintech": r"\b(payment|transaction|banking|bank|wallet|ledger|loan|credit|upi|kyc|fraud|invest|"
               r"portfolio|trading|finance|financial|budget|expense|invoice)\b",
    "developer-tool": r"\b(cli|command line|developer tool|git hook|pre-commit|github action|sdk|plugin|"
                      r"extension|linter|code generation|devops|ci/cd|workflow automation|developer productivity)\b",
    "web-app": r"\b(web app|website|dashboard|frontend|backend|portal|platform|user interface|login|signup)\b",
    "mobile-app": r"\b(android|ios|mobile app|smartphone)\b",
    "blockchain": r"\b(blockchain|smart contract|nft|ethereum|solana|web3|defi|token)\b",
    "iot": r"\b(iot|sensor|arduino|raspberry pi|esp32|embedded|hardware)\b",
    "data": r"\b(etl|data pipeline|analytics|data warehouse|visuali[sz]ation|bi dashboard)\b",
    "game": r"\b(game|player|level design|multiplayer)\b",
    "healthtech": r"\b(health|patient|medical|clinic|hospital|diagnos\w*)\b",
    "edtech": r"\b(student|learning platform|course|education|quiz|teacher)\b",
}
CATEGORY_NAMES = {"ai-ml": "AI / ML project", "fintech": "Fintech application", "web-app": "Web application",
                  "developer-tool": "Developer tool", "mobile-app": "Mobile application", "blockchain": "Blockchain / Web3",
                  "iot": "IoT / hardware project", "data": "Data engineering / analytics", "game": "Game",
                  "api-service": "API service", "healthtech": "Healthtech application", "edtech": "Edtech platform",
                  "library": "Library"}
# Sections per project type (from the challenge brief: each type documents what matters for it)
SECTIONS = {
    "ai-ml": ["Overview", "Problem Statement", "How It Works", "Models", "Datasets", "Training & Evaluation",
              "Evaluation Metrics", "Inference / Usage", "Tech Stack", "Setup", "Project Structure"],
    "fintech": ["Overview", "Problem Statement", "Financial Use Case", "Transaction Workflow", "Security & Compliance",
                "Architecture", "Tech Stack", "Setup", "API Reference"],
    "web-app": ["Overview", "Problem Statement", "Features", "Architecture", "Tech Stack", "Installation", "Configuration",
                "Usage", "API Reference", "Project Structure"],
    "developer-tool": ["Overview", "Problem Statement", "Installation", "Commands & Usage", "Integrations", "Configuration",
                       "How It Works", "Project Structure"],
    "api-service": ["Overview", "Problem Statement", "Endpoints", "Architecture", "Installation", "Configuration", "Usage"],
    "mobile-app": ["Overview", "Problem Statement", "Features", "Screens & Flows", "Tech Stack", "Running the App"],
    "blockchain": ["Overview", "Problem Statement", "Smart Contracts", "On-chain / Off-chain Flow", "Security",
                   "Deployment", "Tech Stack"],
    "iot": ["Overview", "Problem Statement", "Hardware", "Data Flow", "Firmware / Software Setup", "Tech Stack"],
    "data": ["Overview", "Problem Statement", "Data Sources", "Pipeline", "Outputs & Dashboards", "Setup"],
    "game": ["Overview", "Gameplay", "Controls", "Features", "Running the Game", "Tech Stack"],
    "healthtech": ["Overview", "Problem Statement", "Features", "Data Privacy & Safety", "Architecture", "Setup"],
    "edtech": ["Overview", "Problem Statement", "Features", "Learning Flow", "Architecture", "Setup"],
    "library": ["Overview", "Installation", "Usage", "API", "Project Structure"],
}


# ------------------------------------------------------------------------------------------------
# Sources: local checkout or a GitHub repository (used by the Sahakarya backend)
# ------------------------------------------------------------------------------------------------
class LocalSource:
    def __init__(self, root: str):
        self.root = Path(root).resolve()
        self.name = self.root.name

    def files(self) -> list[str]:
        out = []
        for dirpath, dirnames, filenames in os.walk(self.root):
            dirnames[:] = [d for d in dirnames if d not in IGNORED_DIRS and not d.startswith(".") or d == ".github"]
            for f in filenames:
                if f in IGNORED_FILES:
                    continue
                out.append(Path(dirpath, f).relative_to(self.root).as_posix())
            if len(out) > 4000:
                break
        return sorted(out)

    def read(self, path: str, limit: int = 20000) -> str | None:
        try:
            with open(self.root / path, "r", encoding="utf-8", errors="replace") as fh:
                return fh.read(limit)
        except OSError:
            return None


class GitHubSource:
    """Reads a GitHub repository through the REST API with an OAuth token (e.g. from Descope)."""

    def __init__(self, token: str, repo: str, ref: str | None = None):
        self.token, self.repo = token, repo
        self.name = repo.split("/")[-1]
        info = self._get(f"/repos/{repo}")
        self.description = info.get("description") or ""
        self.ref = ref or info.get("default_branch") or "main"
        self._tree: list[str] | None = None

    def _get(self, path: str, raw: bool = False):
        req = urllib.request.Request(f"https://api.github.com{path}", headers={
            "Authorization": f"Bearer {self.token}", "Accept": "application/vnd.github+json", "User-Agent": "whackiest"})
        with urllib.request.urlopen(req, timeout=30) as r:
            data = r.read()
        return data if raw else json.loads(data)

    def files(self) -> list[str]:
        if self._tree is None:
            try:
                t = self._get(f"/repos/{self.repo}/git/trees/{self.ref}?recursive=1")
                self._tree = sorted(i["path"] for i in t.get("tree", []) if i["type"] == "blob"
                                    and not set(PurePosixPath(i["path"]).parts[:-1]) & IGNORED_DIRS
                                    and PurePosixPath(i["path"]).name not in IGNORED_FILES)
            except urllib.error.HTTPError:
                self._tree = []  # empty repository
        return self._tree

    def read(self, path: str, limit: int = 20000) -> str | None:
        try:
            d = self._get(f"/repos/{self.repo}/contents/{path}?ref={self.ref}")
            return base64.b64decode(d.get("content", "")).decode("utf-8", "replace")[:limit]
        except (urllib.error.HTTPError, ValueError):
            return None


# ------------------------------------------------------------------------------------------------
# Understanding the project
# ------------------------------------------------------------------------------------------------
def _deps(src, files: list[str]) -> dict[str, list[str]]:
    deps: dict[str, list[str]] = {}
    for f in files:
        name = PurePosixPath(f).name
        if f.count("/") > 2:
            continue
        txt = None
        if name == "package.json":
            txt = src.read(f)
            try:
                j = json.loads(txt or "{}")
                deps[f] = sorted({*j.get("dependencies", {}), *j.get("devDependencies", {})})
            except json.JSONDecodeError:
                pass
        elif name in {"requirements.txt", "requirements-dev.txt"}:
            txt = src.read(f) or ""
            deps[f] = [re.split(r"[<>=!~\[; ]", l.strip())[0].lower() for l in txt.splitlines()
                       if l.strip() and not l.startswith(("#", "-"))]
        elif name == "pyproject.toml":
            txt = src.read(f) or ""
            deps[f] = [m.lower() for m in re.findall(r"^\s*\"?([A-Za-z0-9_\-]+)\s*[<>=~^\"]", txt, re.M)]
        elif name in {"go.mod", "Cargo.toml", "pubspec.yaml", "Gemfile", "pom.xml", "build.gradle"}:
            txt = src.read(f) or ""
            deps[f] = [w.lower() for w in re.findall(r"[A-Za-z0-9_\-./]+", txt)][:400]
    return deps


def _scripts(src, files: list[str]) -> dict:
    out = {}
    for f in files:
        name = PurePosixPath(f).name
        if name == "package.json" and f.count("/") <= 2:
            try:
                j = json.loads(src.read(f) or "{}")
                if j.get("scripts"):
                    out[f] = j["scripts"]
                if j.get("bin"):
                    out[f + "#bin"] = j["bin"]
            except json.JSONDecodeError:
                pass
        elif name == "Makefile" and f.count("/") <= 1:
            out[f] = re.findall(r"^([a-zA-Z][\w-]*):", src.read(f) or "", re.M)[:20]
        elif name == "pyproject.toml":
            m = re.search(r"\[project\.scripts\](.*?)(\n\[|\Z)", src.read(f) or "", re.S)
            if m:
                out[f] = re.findall(r"^\s*([\w-]+)\s*=", m.group(1), re.M)
    return out


def _env_vars(src, files: list[str]) -> list[str]:
    names = []
    for f in files:
        if PurePosixPath(f).name in {".env.example", ".env.sample", "env.example", ".env.template"}:
            names += [f"{f}: " + ", ".join(re.findall(r"^([A-Z][A-Z0-9_]+)=", src.read(f) or "", re.M))]
    return names


def _features(src, files: list[str]) -> dict:
    routes, components, clis = [], [], []
    code = [f for f in files if PurePosixPath(f).suffix in {".py", ".js", ".ts", ".jsx", ".tsx", ".go"}]
    for f in code[:120]:
        txt = src.read(f, 30000) or ""
        for m in re.finditer(r"@(?:app|router|bp|api)\.(get|post|put|patch|delete|route)\(\s*[\"']([^\"']+)", txt):
            routes.append(f"{m.group(1).upper()} {m.group(2)}")
        for m in re.finditer(r"\b(?:app|router)\.(get|post|put|patch|delete)\(\s*[\"']([^\"']+)", txt):
            routes.append(f"{m.group(1).upper()} {m.group(2)}")
        if PurePosixPath(f).suffix in {".jsx", ".tsx"}:
            components += re.findall(r"export default function (\w+)", txt)
        clis += [a or b for a, b in re.findall(
            r"add_parser\(\s*[\"']([\w-]+)|@\w+\.command\(\s*(?:name=)?[\"']([\w-]+)", txt)]
    return {"routes": list(dict.fromkeys(routes))[:40], "components": list(dict.fromkeys(components))[:30],
            "cli_commands": list(dict.fromkeys(c for c in clis if c))[:30]}


def find_problem_statement(src, files: list[str], existing: str) -> str:
    env = os.getenv("PROBLEM_STATEMENT", "").strip()
    if env:
        return env[:6000]
    lower = {f.lower(): f for f in files}
    for p in PROBLEM_FILES:
        if p.lower() in lower:
            return (src.read(lower[p.lower()]) or "").strip()[:6000]
    m = re.search(r"^#+\s*(problem statement|the problem|challenge)\s*$(.*?)(?=^#+\s|\Z)", existing, re.I | re.M | re.S)
    if m:
        return m.group(2).strip()[:4000]
    return getattr(src, "description", "") or ""


def analyse(src) -> dict:
    files = src.files()
    existing = src.read("README.md") or src.read("readme.md") or ""
    managed = re.search(re.escape(START) + r".*?-->(.*?)" + re.escape(END), existing, re.S)
    human_readme = existing.replace(managed.group(0), "") if managed else existing
    problem = find_problem_statement(src, files, human_readme)

    langs = Counter()
    for f in files:
        lang = LANG_BY_EXT.get(PurePosixPath(f).suffix.lower())
        if lang:
            langs[lang] += 1
    deps = _deps(src, files)
    all_deps = {d.lower() for ds in deps.values() for d in ds}
    tech, votes = [], Counter()
    for key, (label, v) in TECH.items():
        if key in all_deps or any(d.startswith(key + "/") or d == key for d in all_deps):
            if label not in tech:
                tech.append(label)
            votes.update(v)
    paths_lower = " ".join(files).lower()
    if any(f.endswith(".ipynb") for f in files) or re.search(r"(^| )(models?|training|datasets?)/", paths_lower):
        votes["ai-ml"] += 3
    if ".github/workflows/" in paths_lower or "action.yml" in paths_lower or "hooks/" in paths_lower:
        votes["developer-tool"] += 1
    if any(f.endswith(".sol") for f in files):
        votes["blockchain"] += 5
    text = f"{problem}\n{human_readme[:4000]}".lower()
    for cat, rx in TEXT_SIGNALS.items():
        hits = len(re.findall(rx, text))
        votes[cat] += min(hits, 6) * (2.0 if problem else 1.0)
    if not votes:
        votes["library" if langs else "web-app"] = 1
    ranked = votes.most_common()
    category = ranked[0][0]
    if category not in SECTIONS:
        category = "web-app"
    secondary = [c for c, v in ranked[1:3] if v >= 0.5 * ranked[0][1] and c in SECTIONS]

    h1 = re.search(r"^#\s+(.+?)\s*$", human_readme, re.M)
    facts = {
        "name": (h1.group(1).strip() if h1 else src.name), "category": category, "category_label": CATEGORY_NAMES.get(category, category),
        "secondary_categories": secondary, "problem_statement": problem,
        "languages": [l for l, _ in langs.most_common(6)], "technologies": tech[:20],
        "dependency_files": {k: v[:40] for k, v in deps.items()}, "scripts": _scripts(src, files),
        "env_vars": _env_vars(src, files), "features": _features(src, files),
        "top_level": sorted({f.split("/")[0] + ("/" if "/" in f else "") for f in files})[:40],
        "file_count": len(files), "has_tests": bool(re.search(r"(^| )(tests?|__tests__)/|test_\w+\.py|\.test\.", paths_lower)),
        "has_docker": "dockerfile" in paths_lower or "docker-compose" in paths_lower,
        "has_ci": ".github/workflows/" in paths_lower,
    }
    key_files = [f for f in files if PurePosixPath(f).name.lower() in
                 {"main.py", "app.py", "server.py", "index.js", "index.ts", "main.ts", "app.jsx", "app.tsx",
                  "main.go", "cli.py", "__main__.py", "action.yml"}][:6]
    facts["key_file_excerpts"] = {f: (src.read(f, 2500) or "") for f in key_files}
    facts["fingerprint"] = hashlib.sha1(json.dumps(
        {k: v for k, v in facts.items() if k != "key_file_excerpts"}, sort_keys=True, default=str).encode()).hexdigest()[:12]
    return {"facts": facts, "existing": existing, "human_readme": human_readme, "managed": managed}


# ------------------------------------------------------------------------------------------------
# Writing
# ------------------------------------------------------------------------------------------------
def _ai_readme(facts: dict, human_readme: str) -> str | None:
    sections = SECTIONS[facts["category"]]
    system = (
        "You write README.md files for hackathon and open-source projects. Write ONLY from the facts given: never "
        "invent features, metrics, datasets, URLs, team members or results. If a section has no supporting facts, "
        "write one honest line on what belongs there (e.g. 'Add the evaluation results here') instead of filler. "
        "No generic badges, no 'Contributing'/'License' boilerplate unless the facts mention them. Use concise, "
        "specific language, real commands from the scripts, and real env var names. Output Markdown only, starting "
        "with a level-1 heading of the project name, then a one-line tagline in italics.")
    user = (f"Project type: {facts['category_label']} (secondary: {', '.join(facts['secondary_categories']) or 'none'}).\n"
            f"Use these sections in this order, renaming slightly if it reads better: {', '.join(sections)}. "
            "Skip 'Problem Statement' if none is given.\n\n"
            f"FACTS (JSON):\n{json.dumps(facts, indent=1, default=str)[:16000]}\n\n"
            "EXISTING HUMAN-WRITTEN README (keep every specific fact from it: links, commands, credits, demo "
            "videos, team, screenshots; it will stay below your block, so do not copy it verbatim):\n"
            f"{human_readme[:6000] or '(none)'}")
    out = llm_chat(system, user, timeout=90)
    if not out:
        return None
    out = re.sub(r"^```(markdown|md)?\s*|\s*```$", "", out.strip())
    return out if out.lstrip().startswith("#") else None


def _list(items, empty="") -> str:
    return "\n".join(f"- {i}" for i in items) if items else empty


def _facts_readme(f: dict) -> str:
    """Deterministic README built only from detected facts (used when no AI key is configured)."""
    cat = f["category"]
    feats = f["features"]
    stack = ", ".join(f["technologies"] or f["languages"]) or "—"
    if f["problem_statement"]:
        first = re.split(r"(?<=[.!?])\s", f["problem_statement"].strip().split("\n")[0])[0]
        tagline = first if len(first) <= 140 else first[:140].rsplit(" ", 1)[0] + "…"
    else:
        tagline = f"A {f['category_label'].lower()} built with {stack}."
    out = [f"# {f['name']}", "", f"_{tagline.strip('# ').strip()}_", ""]

    def sec(title, body):
        if body and body.strip():
            out.extend([f"## {title}", "", body.strip(), ""])

    commands = []
    for file, scripts in f["scripts"].items():
        base = str(PurePosixPath(file.split("#")[0]).parent)
        if isinstance(scripts, dict):
            prefix = "" if base == "." else f"cd {base} && "
            commands += [f"`{prefix}npm run {k}` — `{v}`" for k, v in list(scripts.items())[:8]]
        elif isinstance(scripts, list):
            commands += [f"`make {t}`" if "Makefile" in file else f"`{t}`" for t in scripts[:8]]
    install = []
    for file in f["dependency_files"]:
        d = str(PurePosixPath(file).parent)
        cd = "" if d == "." else f"cd {d} && "
        if file.endswith("package.json"):
            install.append(f"{cd}npm install")
        elif "requirements" in file:
            install.append(f"{cd}pip install -r {PurePosixPath(file).name}")
        elif file.endswith("pyproject.toml"):
            install.append(f"{cd}pip install -e .")
        elif file.endswith("go.mod"):
            install.append(f"{cd}go build ./...")
        elif file.endswith("Cargo.toml"):
            install.append(f"{cd}cargo build")
    install_md = ("```bash\n" + "\n".join(install) + "\n```") if install else ""
    env_md = _list(f["env_vars"])
    structure = "```\n" + "\n".join(f["top_level"]) + "\n```"

    sec("Overview", f"**{f['name']}** is {'an' if f['category_label'][0].lower() in 'aeiou' else 'a'} {f['category_label']}"
        + (f" written in {', '.join(f['languages'][:3])}" if f["languages"] else "")
        + (f" using {', '.join(f['technologies'][:6])}." if f["technologies"] else "."))
    if f["problem_statement"]:
        sec("Problem Statement", f["problem_statement"])
    feature_lines = [f"`{r}`" for r in feats["routes"][:15]]
    if cat in {"web-app", "healthtech", "edtech", "mobile-app"}:
        views = [c for c in feats["components"] if c.lower() not in {"app", "main", "root", "layout"}]
        sec("Features", _list([f"{c} view" for c in views[:12]] or feature_lines[:8],
                              "_Describe the main features here._"))
        sec("Architecture", _list([d for d in f["top_level"] if d.endswith("/")]))
    if cat in {"web-app", "api-service", "fintech"} and feature_lines:
        sec("API Reference" if cat != "api-service" else "Endpoints", _list(feature_lines))
    if cat == "ai-ml":
        sec("Models", "_Document the models used (architecture, size, source) here._")
        sec("Datasets", "_List datasets, their source and preprocessing here._")
        sec("Evaluation Metrics", "_Report accuracy / F1 / latency or other metrics here._")
    if cat == "fintech":
        sec("Financial Use Case", f["problem_statement"][:600] or "_Describe the financial problem solved._")
        sec("Transaction Workflow", "_Describe how a transaction moves through the system._")
        sec("Security & Compliance", "_Describe authentication, data protection and compliance measures._")
    if cat == "developer-tool":
        sec("Commands & Usage", _list(commands + [f"`{c}`" for c in feats["cli_commands"]]))
        sec("Integrations", _list([t for t in f["technologies"]] + (["GitHub Actions"] if f["has_ci"] else [])))
    sec("Tech Stack", _list(f["technologies"] + [l for l in f["languages"] if l not in f["technologies"]]))
    sec("Installation" if cat != "ai-ml" else "Setup", install_md)
    sec("Configuration", env_md)
    if cat != "developer-tool":
        sec("Usage", _list(commands))
    sec("Project Structure", structure)
    return "\n".join(out).strip() + "\n"


def build(src, use_ai: bool = True, force: bool = False) -> dict:
    a = analyse(src)
    facts = a["facts"]
    if a["managed"] and not force and f"fingerprint={facts['fingerprint']}" in a["existing"]:
        return {"changed": False, "readme": a["existing"], "facts": facts, "mode": "unchanged"}
    body = _ai_readme(facts, a["human_readme"]) if use_ai else None
    mode = "ai" if body else "facts"
    body = body or _facts_readme(facts)
    block = (f"{START} fingerprint={facts['fingerprint']} category={facts['category']} -->\n"
             "<!-- Generated by the wHACKiest README action. Edit outside this block; it is preserved. -->\n\n"
             f"{body.strip()}\n\n{END}")
    if a["managed"]:
        readme = a["existing"].replace(a["managed"].group(0), block)
    elif a["existing"].strip():
        readme = f"{block}\n\n---\n\n{a['existing'].strip()}\n"  # first run: keep the original docs below
    else:
        readme = block + "\n"
    return {"changed": readme != a["existing"], "readme": readme, "facts": facts, "mode": mode}


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--repo", default=".")
    ap.add_argument("--write", action="store_true", help="write README.md (default: print)")
    ap.add_argument("--force", action="store_true", help="regenerate even if nothing relevant changed")
    ap.add_argument("--no-ai", action="store_true")
    ap.add_argument("--problem-file", help="file holding the hackathon problem statement")
    ap.add_argument("--summary", help="append a Markdown run summary to this file (GitHub step summary)")
    args = ap.parse_args()
    if args.problem_file and Path(args.problem_file).exists():
        os.environ["PROBLEM_STATEMENT"] = Path(args.problem_file).read_text(encoding="utf-8")
    src = LocalSource(args.repo)
    res = build(src, use_ai=not args.no_ai, force=args.force)
    f = res["facts"]
    info = (f"category={f['category']} tech={', '.join(f['technologies'][:6]) or '-'} mode={res['mode']} "
            f"changed={res['changed']}")
    print(f"[whackiest] {info}", file=sys.stderr)
    if args.summary:
        with open(args.summary, "a", encoding="utf-8") as fh:
            fh.write(f"### wHACKiest README\n- Category: **{f['category_label']}**\n- Technologies: "
                     f"{', '.join(f['technologies']) or '—'}\n- Written with: {res['mode']}\n- Changed: {res['changed']}\n")
    if args.write:
        if res["changed"]:
            Path(args.repo, "README.md").write_text(res["readme"], encoding="utf-8", newline="\n")
    else:
        print(res["readme"])
    if os.getenv("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as fh:
            fh.write(f"changed={'true' if res['changed'] else 'false'}\ncategory={f['category']}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
