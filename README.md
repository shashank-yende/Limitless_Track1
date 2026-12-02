<div align="center">

# Sahakarya

### Connecting context. Enabling action.

An AI teammate that understands your team's tools (GitHub, Google Drive, Slack, Gmail and Google Calendar)
and turns that shared context into answers and **human-approved** actions.

**wHACKiest 2026 · Team LIMITLESS · Track 1: *Make MCP Matter***

**Live app: [sahakarya-al7.pages.dev](https://sahakarya-al7.pages.dev)** · API: [sahakarya-api-55nu.onrender.com](https://sahakarya-api-55nu.onrender.com/api/health)

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-backend-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![Descope](https://img.shields.io/badge/Auth-Descope-5b5bf0)
![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)

</div>

---

## Contents

- [The problem](#the-problem)
- [What Sahakarya does](#what-sahakarya-does)
- [Features](#features)
- [Architecture](#architecture)
- [How the AI assistant works](#how-the-ai-assistant-works)
- [Security model](#security-model)
- [Tech stack](#tech-stack)
- [Repository structure](#repository-structure)
- [Getting started](#getting-started)
- [Configuration reference](#configuration-reference)
- [Using the app](#using-the-app)
- [API overview](#api-overview)
- [wHACKiest kit (Brownie Challenge 1)](#whackiest-kit-brownie-challenge-1)
- [Testing](#testing)
- [Troubleshooting](#troubleshooting)
- [Known limitations](#known-limitations)
- [Team](#team)
- [License](#license)

---

## The problem

A team's knowledge is scattered across code, documents, chats, email and calendars. Finding out "what changed,
who said what and what's next" means opening five tools, and acting on it means switching between them again.
AI assistants can help, but giving one access to all those accounts raises a hard question: **how do you connect
an AI to everyone's tools securely, and keep a human in control of what it changes?**

## What Sahakarya does

Sahakarya connects to each person's tools through **Descope Outbound Apps** (per-user OAuth, with tokens kept on
the server). It gathers project context into a searchable index, and puts an **MCP-style tool layer** in front of an
LLM, so you can:

- **Ask across tools:** "What did my team discuss about the release, and which GitHub issues relate to it?"
- **Act safely:** the assistant can draft emails, post to Slack, create issues, docs and meetings, but **nothing that
  changes your tools runs until you approve it**.
- **Collaborate:** workspaces, projects, real-time chat and secure file sharing for the whole team.

---

## Features

| Area | What you get |
|---|---|
| **AI Assistant** | Chat with tool calling across 5 apps, workspace-aware answers, conversation history (pin, rename, archive, delete), automatic model fallback, and voice mode |
| **Connected tools** | GitHub, Google Drive, Slack, Gmail and Google Calendar through Descope Outbound Apps. Connect or disconnect per app; the card shows the connected account (e.g. GitHub ID) |
| **Context engine** | Syncs repos, commits, issues, docs, channels, emails and events into a vector index used to ground answers |
| **Human approval** | Write actions (create issue or comment, Slack post or channel, Drive doc, Gmail draft or send, calendar event) are queued for approval |
| **Workspaces & projects** | Create workspaces, invite people with codes (optionally needing approval), owner/member roles, projects open to the whole workspace or to selected members |
| **Real-time chat** | One General channel per workspace and one per project, on the official Stream Chat SDKs |
| **File sharing** | PDF, Office, PNG/JPG, TXT and ZIP files up to 25 MB. The type is checked by content, and files download only through authorised links |
| **Voice mode** | Ask by voice (ElevenLabs Speech-to-Text) and hear answers (ElevenLabs Text-to-Speech) |
| **Sources** | Browse GitHub, Drive, Slack, Gmail and Calendar data live |
| **Actions & Feedback** | Approve or decline proposed actions, plus a timeline of everything done on your behalf |
| **MCP server** | `backend/mcp_server.py` exposes the same tools to any MCP client |
| **wHACKiest kit** | Commit-classification git hooks and a personalised-README GitHub Action ([details](#whackiest-kit-brownie-challenge-1)) |

---

## Architecture

```mermaid
flowchart LR
    U[User / Team] --> FE[React dashboard<br/>Vite + Tailwind]
    FE -- Descope session JWT --> BE[FastAPI backend]

    subgraph Context
        CE[Context engine<br/>chunk · embed · search]
        DB[(SQL database<br/>SQLite / PostgreSQL)]
        MCP[MCP-style tool registry<br/>28 tools]
    end

    BE --> CE --> DB
    BE --> MCP
    MCP -- per-user OAuth tokens --> DS[Descope<br/>Outbound Apps]
    DS --> T1[GitHub] & T2[Google Drive] & T3[Slack] & T4[Gmail] & T5[Google Calendar]

    BE --> AG[AI reasoning engine<br/>tool calling + approvals]
    AG --> LLM[Groq → Gemini → OpenAI → OpenRouter<br/>automatic fallback]
    AG -- write actions --> AP[Approval queue] --> FE

    BE --> SC[Stream Chat<br/>workspace & project channels]
    BE --> EL[ElevenLabs<br/>speech-to-text / text-to-speech]
```

The process flow follows five stages:

| Stage | Where it happens |
|---|---|
| **Input** | `frontend/src` (React dashboard, Descope sign-in) |
| **Context** | `backend/app/connectors/*` (tool registry) and `backend/app/context_engine.py` (index and search) |
| **Intelligence** | `backend/app/agent.py` and `backend/app/llm.py` (reasoning, tool calling, model routing) |
| **Action** | Read tools run immediately; write tools become `PendingAction`s for approval |
| **Feedback** | Results in the chat, on the Actions & Feedback page and in the activity log |

---

## How the AI assistant works

1. **Context.** The question is matched against the synced context index (vector search), and the active
   workspace's members, projects and files are added.
2. **Tools.** The model only sees tools for the apps **you** have connected, and calls them as needed: listing
   repos, reading emails, checking the calendar and so on.
3. **Approval.** Any tool that would change something is turned into an approval card instead of running.
4. **Model routing.** Every *API key × model* is a route, tried in order: **Groq** (strongest model on every
   key first) → **Gemini** → **OpenAI** → **OpenRouter**. A route that runs out of credits or is rate-limited
   rests for a while. If a model fails mid-answer, the next one **continues from the data already
   gathered**, so tools never run twice.
5. **Plain language.** Errors are explained without status codes, and the answer says which model replied.

---

## Security model

- **Sign-in:** Descope flows. The backend verifies every request's **session JWT signature** against Descope's
  public keys and never trusts a user id sent by the browser.
- **Provider tokens** (GitHub, Google, Slack) are stored by Descope and fetched **server-side** per user with
  the management key. They never reach the browser.
- **Least privilege:** the assistant only gets tools for apps the user connected, and write actions need explicit
  approval.
- **Collaboration access** is checked on the server for every request. Outsiders get the same "not found or no
  access" response whether or not a workspace exists. Stream channels are members-only, with membership mirrored
  from the database.
- **Files** are validated by extension *and* content, stored privately and downloadable only through
  `/api/files/{id}` by authorised members. There are no public links.
- **Secrets** (Stream secret, ElevenLabs key, LLM keys, Descope management key) live only in `backend/.env`,
  which is git-ignored. The browser receives short-lived tokens only.

See [SECURITY.md](SECURITY.md) for reporting issues.

---

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | React 19, Vite 7, Tailwind CSS 4, lucide-react, react-markdown, `@descope/react-sdk`, `stream-chat` |
| Backend | Python 3.11+, FastAPI, SQLAlchemy 2, httpx, PyJWT, OpenAI SDK (OpenAI-compatible APIs), `stream-chat` |
| Auth & tool access | Descope (sign-in flows and Outbound Apps) |
| AI models | Groq (`openai/gpt-oss-120b`, …), Google Gemini, OpenAI, OpenRouter |
| Embeddings | Gemini / OpenAI embeddings, with an offline hashed-vector fallback |
| Real-time chat | Stream Chat |
| Voice | ElevenLabs (Scribe speech-to-text, Flash text-to-speech) |
| Database | SQLite by default; PostgreSQL via `DATABASE_URL` |

---

## Repository structure

```
.
├── backend/                 FastAPI API (see backend/README.md)
│   ├── app/
│   │   ├── main.py          API routes: chat, connections, sources, actions, activity
│   │   ├── auth.py          Descope session verification
│   │   ├── descope_outbound.py  per-user tokens, connection status, disconnect
│   │   ├── identity.py      which account each connection belongs to
│   │   ├── connectors/      GitHub, Drive, Slack, Gmail, Calendar, wHACKiest tools
│   │   ├── context_engine.py    sync, embeddings, vector search
│   │   ├── agent.py         reasoning loop, approvals, workspace context
│   │   ├── llm.py           providers, routes, fallback and rest periods
│   │   ├── collab.py        workspaces, invitations, projects, chat channels, files
│   │   ├── stream_chat.py   Stream Chat wrapper (server side)
│   │   ├── voice.py         ElevenLabs speech-to-text / text-to-speech
│   │   ├── messages.py      plain-language messages and labels
│   │   └── db.py            SQLAlchemy models
│   ├── mcp_server.py        standalone MCP server exposing the same tools
│   ├── requirements.txt
│   └── .env.example
├── frontend/                React app (see frontend/README.md)
│   ├── src/App.jsx          landing page, shell, sidebar, navigation
│   ├── src/components/      Dashboard, Chat, History, Workspaces, Projects, Messages, Sources, Actions, …
│   ├── public/outbound-callback.html   OAuth return page
│   └── .env.example
├── whackiest/               Brownie Challenge 1 kit (commit hooks + README Action)
├── .github/workflows/ci.yml CI: backend checks + frontend build
├── start.ps1                start backend and frontend on Windows
└── README.md
```

---

## Getting started

### Prerequisites

- **Python 3.11+** and **Node.js 20+**
- A **Descope** project ([descope.com](https://www.descope.com)), the only required service
- At least one AI key: **Groq** (recommended, used first), Gemini, OpenAI or OpenRouter
- Optional: **Stream** keys (chat) and an **ElevenLabs** key (voice)

### 1. Set up Descope

1. Create a project. Note its **Project ID** (*Project Settings*) and create a **Management Key**
   (*Company → Management Keys*).
2. Make sure the **`sign-up-or-in`** flow exists (it does by default).
3. Under **Connect → Outbound Apps**, add the apps you want and use these IDs and scopes:

| App ID | Scopes |
|---|---|
| `github` | `repo`, `user`, `notifications`, `workflow` |
| `google-drive` | `https://www.googleapis.com/auth/drive` |
| `slack` | `channels:read`, `channels:history`, `groups:read`, `groups:history`, `groups:write`, `im:read`, `mpim:read`, `users:read`, `chat:write`, `channels:manage` |
| `gmail` | `https://www.googleapis.com/auth/gmail.readonly`, `…/gmail.modify`, `…/gmail.compose`, `…/gmail.send` |
| `google-calendar` | `https://www.googleapis.com/auth/calendar` (or `calendar.events`) |

> Google scopes must be the **full URLs**. Short names such as `gmail.compose` are rejected by Google.
> If you add scopes later, users must disconnect and connect again to grant them.

4. If you restrict domains, add `http://localhost:5173` under *Project Settings → Approved Domains*.

### 2. Backend

```bash
cd backend
python -m venv .venv
# Windows: .\.venv\Scripts\Activate.ps1    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # Windows: copy .env.example .env
# edit .env: DESCOPE_PROJECT_ID, DESCOPE_MANAGEMENT_KEY and at least one AI key
uvicorn app.main:app --port 8000
```

The database tables are created automatically on first start (SQLite file `backend/sahakarya.db`).

### 3. Frontend

```bash
cd frontend
npm install
cp .env.example .env        # Windows: copy .env.example .env
# edit .env: VITE_DESCOPE_PROJECT_ID
npm run dev
```

Open **http://localhost:5173**. Vite forwards `/api` to the backend (`API_PROXY_TARGET`, default
`http://127.0.0.1:8000`).

On Windows you can start both with `.\start.ps1` from the repository root.

---

## Deployment (free tier)

| Part | Host | Notes |
|---|---|---|
| Frontend | **Cloudflare Pages**, project root `frontend`, build `npm run build`, output `dist` | Build variables: `VITE_DESCOPE_PROJECT_ID`, `VITE_API_BASE` (backend URL) |
| Backend | **Render** free web service from [`render.yaml`](render.yaml), Ohio region | Secrets are set in Render's dashboard (never in git); `FRONTEND_ORIGINS` = the Pages URL |
| Database | **Neon** free Postgres, same region | Set `DATABASE_URL` to Neon's direct connection string; tables are created on startup |

Both hosts redeploy automatically on every push to `main`. Render's free instance sleeps after 15 minutes idle, so
the first request after that takes up to a minute. Shared files are stored in the database, so they survive restarts.
Add the Pages domain to Descope's *Approved Domains* if your project restricts domains.

## Configuration reference

All secrets go in `backend/.env` (git-ignored). `frontend/.env` only holds public values.

### Backend (`backend/.env`)

| Variable | Required | Purpose |
|---|---|---|
| `DESCOPE_PROJECT_ID` | ✅ | Descope project |
| `DESCOPE_MANAGEMENT_KEY` | ✅ | Reads each user's outbound-app tokens (server only) |
| `OUTBOUND_*_ID` |  | Outbound app IDs if yours differ from the defaults |
| `GROQ_API_KEY_1` … `GROQ_API_KEY_N` | one AI key | Groq keys, used first and rotated automatically |
| `GEMINI_API_KEY`, `OPENAI_API_KEY`, `OPENROUTER_API_KEY` | one AI key | Further providers; each accepts several comma-separated keys |
| `*_MODEL`, `*_FALLBACK_MODELS` |  | Model choice and lighter fallbacks per provider |
| `DEFAULT_LLM_PROVIDER` |  | Preferred provider after Groq |
| `DATABASE_URL` |  | `sqlite:///./sahakarya.db` (default) or `postgresql+psycopg://…` |
| `FRONTEND_ORIGINS` |  | Allowed CORS origins |
| `STREAM_API_KEY`, `STREAM_API_SECRET` | for chat | Stream Chat app keys |
| `ELEVENLABS_API_KEY` | for voice | Key with **Text to Speech** and **Speech to Text** permissions |
| `ELEVENLABS_VOICE_ID` |  | Voice to use (a default voice if empty) |

### Frontend (`frontend/.env`)

| Variable | Purpose |
|---|---|
| `VITE_DESCOPE_PROJECT_ID` | Descope project (public value) |
| `VITE_DESCOPE_FLOW_ID` | Sign-in flow, default `sign-up-or-in` |
| `VITE_OUTBOUND_*_ID` | Outbound app IDs (must match the backend) |
| `VITE_API_BASE` | Leave empty in development |
| `API_PROXY_TARGET` | Dev only: backend URL for the Vite proxy |

---

## Using the app

1. **Sign in** with Descope.
2. **Dashboard → Connected tools:** connect the apps you use. All are optional, and each card shows the connected
   account and a **Disconnect** button.
3. **Sync context** so the assistant can ground its answers in your data.
4. **AI Assistant:** ask things like:
   - "What meetings do I have in the next 3 days?"
   - "Summarise my unread emails and flag anything urgent."
   - "What are the open issues in my most recently updated repo?"
   - "Draft a Slack update for #general about this week's commits."

   Use **History** to manage conversations, the 🎤 mic to ask by voice, and **Read aloud** to hear answers.
5. **Approve or decline** proposed actions in the chat or on **Actions & Feedback**.
6. **Workspaces:** create one, generate an invitation code and share it. Teammates join with the code.
7. **Projects → Messages:** organise work and chat in real time, sharing files with the paperclip.

---

## API overview

All routes are under `/api` and require a Descope session (`Authorization: Bearer <session JWT>`), except
`/api/health` and `/api/tools`. FastAPI serves interactive docs at **`/docs`**.

| Area | Routes |
|---|---|
| Health & user | `GET /health`, `GET /me`, `GET /llm/status` |
| Connections | `GET /connections`, `POST /connections/{app}/disconnect` |
| Sources | `/github/*`, `/gdrive/*`, `/slack/*`, `/gmail/*`, `/calendar/*` |
| Context | `POST /context/sync`, `GET /context/stats`, `GET /context/search` |
| Chat | `POST /chat`, `GET/PATCH/DELETE /chat/conversations[/{id}]`, `GET /chat/{id}` |
| Approvals & log | `GET /actions`, `POST /actions/{id}/approve|reject`, `GET /activity` |
| Workspaces | `GET/POST /workspaces`, `GET/PATCH /workspaces/{id}`, members, leave |
| Invitations | `POST/GET/DELETE /workspaces/{id}/invitations`, `POST /invitations/validate`, `POST /invitations/join`, join requests |
| Projects | `GET/POST /workspaces/{id}/projects`, `GET/PATCH/DELETE /projects/{id}` |
| Chat & files | `POST /stream/token`, `GET /messages/channels`, `POST/GET /files`, `GET /files/{id}` |
| Voice | `GET /voice/status`, `POST /voice/transcribe`, `POST /voice/speak` |
| wHACKiest | `/github/whackiest/*` (status, commit classification, README preview/commit, install) |

### Standalone MCP server

```bash
cd backend
SAHAKARYA_USER_ID=<descope user id> python mcp_server.py    # PowerShell: $env:SAHAKARYA_USER_ID="..."; python mcp_server.py
```

---

## wHACKiest kit (Brownie Challenge 1)

[`whackiest/`](whackiest/README.md) is a reusable, dependency-free kit:

- **Commit-classification hooks:** analyse staged changes and suggest messages in the wHACKiest convention
  (`whack`, `unbreak`, `polish`, `brainwave`, `experiment`, `blueprint`, `scribble`, `tune`, `checkpoint`). You
  review and edit the message before it's committed. Mixed changes get split suggestions.
- **Personalised-README GitHub Action:** detects the project type from the problem statement and code, and keeps a
  tailored README up to date while preserving existing docs.

```bash
python whackiest/whackiest_commit.py install path/to/repo
```

Inside the app, **Sources → GitHub → (repo)** can classify a repo's commits, preview and commit a README, and
install the kit, using the user's Descope GitHub token.

---

## Testing

- **CI** ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) compiles and imports the backend and builds the
  frontend on every push and pull request.
- The collaboration flow was verified end to end during development. Owner creates a workspace, a member joins by
  code, both open a project, chat in real time through Stream, and share and download a PDF. An outsider is
  refused access to the workspace, project, channel and file.
- Each integration was checked against live accounts: connection status, API calls and context sync.

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| An app shows *"new permissions are available"* | Scopes were added in Descope after you connected. **Disconnect**, then connect again. |
| Slack can't list channels (`missing_scope`) | Same as above. Also check the Slack app's *Redirect URLs* and whether your workspace requires admin approval for new scopes. |
| Google rejects a scope | Use full scope URLs (`https://www.googleapis.com/auth/...`). |
| *"No AI provider is working"* | The chat page lists each provider's reason (invalid key, out of credits, rate limited). Add or replace a key in `backend/.env` and restart. |
| Chat says Stream isn't configured | Set `STREAM_API_KEY` and `STREAM_API_SECRET`, then restart the backend. |
| Backend fails with `unsupported file format` | The SQLite file was damaged, for example by opening it in a text editor or by a sync tool. Restore a backup, and keep `backend/` out of cloud-sync folders. |
| `uvicorn --reload` hangs on Windows | Run without `--reload` and restart after code changes. |

---

## Known limitations

- Collaboration was tested with simulated second users, not two separate live Descope accounts.
- Provider free tiers (Gemini, Groq) have per-model rate limits. Sahakarya switches models automatically but can't
  exceed them.
- Uploaded files are stored on the backend's disk. For production, use persistent storage and back up the database.

---

## Team

**Team LIMITLESS**, wHACKiest 2026, Track 1: *Make MCP Matter*.

The authentication approach (Descope Outbound Apps with server-side token retrieval) was inspired by
[FutureCommit](https://github.com/SiddharthaChakrabarty/MCPHackathon).

## License

Released under the [MIT License](LICENSE).
