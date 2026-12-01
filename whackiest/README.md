# wHACKiest kit

Make every commit count. Make every repository unique.

Two tools that drop into any repository. Both are plain Python 3.8+ with no dependencies.

| Part | What it does |
|---|---|
| **Commit hooks** (`whackiest_commit.py`) | Inspects staged changes, classifies them with the wHACKiest convention, writes a meaningful `<prefix>: <description>` message for you to review, and blocks messages that don't follow the format. |
| **README Action** (`generate_readme.py` + `.github/workflows/whackiest-readme.yml`) | On every relevant push, reads the hackathon problem statement and the code, detects the project type, technologies and features, and rewrites a managed block of `README.md` with sections that fit that kind of project. |

## Commit convention

| Prefix | Purpose | | Prefix | Purpose |
|---|---|---|---|---|
| `whack` | New features | | `blueprint` | Architecture and refactoring |
| `unbreak` | Bug fixes | | `scribble` | Documentation |
| `polish` | UI/UX improvements | | `tune` | Performance improvements |
| `brainwave` | AI/ML implementations | | `checkpoint` | Testing and validation |
| `experiment` | Experiments and prototypes | | | |

## Install

```bash
# from this kit, into any repository
python whackiest/whackiest_commit.py install path/to/repo

# teammates, after pulling a repo that already contains .whackiest/
python .whackiest/whackiest_commit.py install
```

This copies the kit into `.whackiest/`, sets `git config core.hooksPath .whackiest/hooks` and adds the
README workflow. Commit `.whackiest/` and `.github/workflows/whackiest-readme.yml` so the whole team shares them.
(Git never enables hooks automatically after a clone, which is why each clone runs `install` once.)

## How the commit hooks work

| Hook | Role |
|---|---|
| `pre-commit` | Analyses the staged diff before the commit, prints the classification and caches it. Never blocks. |
| `prepare-commit-msg` | `git commit`: opens your editor with the suggested message plus an explanation (confidence, alternatives, split advice). `git commit -m "..."`: keeps your words, adds the right prefix, and in a terminal lets you pick, edit or keep it. |
| `commit-msg` | Rejects messages that don't match `<prefix>: <description>` and shows a suggestion. Merges, reverts and fixups pass through. |

**Classification.** Each changed file is scored against all nine categories. The evidence includes:
- **Paths:** docs, tests, `components/`, `experiments/`, model files.
- **Change type:** added, renamed or deleted files.
- **Content:** imports of ML libraries, new routes and functions, `lru_cache`/`async`/`debounce`, style attributes, assertions.
- **Shape of the diff:** small balanced edits look like fixes; large additions look like features.
- **Branch name:** `fix/…`, `feat/…` and similar.
- **Your own wording:** when you pass `-m`.

**Ambiguous or mixed changes.**
- **Ambiguous:** when two categories score close together, the suggestion lists the runner-up ("Could also be: …").
- **Mixed:** when a commit mixes several significant kinds of change, the hook suggests splitting it, with a ready `git add` line per category.

**AI wording (optional).** With `GEMINI_API_KEY` or `OPENAI_API_KEY` set, the description is written by a model from the
actual diff. The offline classifier always works without one. Set `WHACKIEST_AI=off` to disable it.

```bash
python .whackiest/whackiest_commit.py suggest        # preview a suggestion for what's staged
WHACKIEST_SKIP=1 git commit ...                      # skip the hooks once (or --no-verify)
```

## How the README Action works

1. **Understands the project:**
   - Problem statement: `PROBLEM_STATEMENT.md` (or `docs/problem-statement.md`, a `PROBLEM_STATEMENT` repo variable, or a "Problem Statement" section in the README).
   - Code: dependency manifests, routes, components, CLI commands, scripts and `.env.example`.
2. **Detects the category** (AI/ML, fintech, web app, developer tool, API service, mobile, blockchain, IoT,
   data, game, healthtech, edtech, library) and picks matching sections, for example:
   - **AI/ML:** models, datasets, training & evaluation metrics.
   - **Fintech:** financial use case, transaction workflow, security & compliance.
   - **Web app:** features, architecture, installation, usage.
   - **Developer tool:** installation, commands, integrations.
3. **Writes only from facts.** Missing information becomes an explicit "add X here" line, not invented content.
4. **Preserves your docs.** Only the block between `<!-- whackiest:readme:start -->` and `<!-- whackiest:readme:end -->`
   is managed. On the first run your existing README is kept below it, and anything outside the block is never touched.
5. **Runs only when needed.** It triggers on pushes to `main`/`master`, skips when the project fingerprint hasn't
   changed, and ignores its own commits (`scribble: refresh README`).

Optional repository secrets: `GEMINI_API_KEY` or `OPENAI_API_KEY`. Without one it still produces a facts-based README.

```bash
python .whackiest/generate_readme.py --repo .            # preview
python .whackiest/generate_readme.py --repo . --write    # update README.md
```
