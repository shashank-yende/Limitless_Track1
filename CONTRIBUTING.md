# Contributing to Sahakarya

Thanks for helping out! This guide covers local setup, the commit convention and what to check before opening a
pull request.

## Local setup

Follow [Getting started](README.md#getting-started) in the README. In short:

```bash
# backend
cd backend && python -m venv .venv && pip install -r requirements.txt && cp .env.example .env
uvicorn app.main:app --port 8000

# frontend (new terminal)
cd frontend && npm install && cp .env.example .env && npm run dev
```

**Never commit real keys.** `.env` files are git-ignored. Only add placeholder values to `.env.example`.

## Commit convention (wHACKiest)

Commits use `<prefix>: <description>`, in lowercase and imperative mood:

| Prefix | Use for |
|---|---|
| `whack` | New features |
| `unbreak` | Bug fixes |
| `polish` | UI/UX improvements |
| `brainwave` | AI/ML work |
| `experiment` | Experiments and prototypes |
| `blueprint` | Architecture and refactoring |
| `scribble` | Documentation |
| `tune` | Performance |
| `checkpoint` | Tests and validation |

Examples: `whack: add calendar event approval`, `unbreak: handle empty github repositories`.

The repo ships hooks that suggest these messages automatically:

```bash
python whackiest/whackiest_commit.py install .
```

## Before opening a pull request

- The backend imports cleanly: `cd backend && python -c "import app.main"`
- The frontend builds: `cd frontend && npm run build`
- User-facing errors are plain language (see `backend/app/messages.py`); don't show raw status codes.
- New tools that **change** something in a connected app must be registered with `write=True`, so they go through
  the approval queue.
- Access checks for workspaces, projects and files stay on the server.

CI runs the same checks on every pull request.
