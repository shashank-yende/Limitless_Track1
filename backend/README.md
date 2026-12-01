# Sahakarya backend

FastAPI service behind the Sahakarya dashboard. It verifies Descope sessions, fetches each user's outbound-app tokens
from Descope, runs the AI reasoning loop with tool calling and approvals, and serves the collaboration, chat, file
and voice APIs.

## Run

```bash
python -m venv .venv
# Windows: .\.venv\Scripts\Activate.ps1    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env      # fill in the values; see the main README's configuration reference
uvicorn app.main:app --port 8000
```

Interactive API docs: **http://127.0.0.1:8000/docs**. Tables are created automatically on startup.

## Modules

| Module | Responsibility |
|---|---|
| `app/main.py` | App setup, CORS, chat/connections/sources/context/actions/activity routes |
| `app/auth.py` | Verifies the Descope session JWT (JWKS), creates and updates the user record |
| `app/descope_outbound.py` | Per-user OAuth tokens via the Descope management API; connection status, permission checks, disconnect |
| `app/identity.py` | Which account each connection belongs to (GitHub login, Google email, Slack workspace) |
| `app/connectors/` | MCP-style tool registry: `github`, `gdrive`, `slack`, `gmail`, `gcalendar`, `whackiest_tools` |
| `app/context_engine.py` | Collects data from connected apps, chunks and embeds it, and serves vector search |
| `app/agent.py` | Reasoning loop: context, tool calls, approval queue, model fallback, workspace context |
| `app/llm.py` | Providers (Groq, Gemini, OpenAI, OpenRouter), key and model routes, rest periods, embeddings |
| `app/collab.py` | Workspaces, invitation codes, join requests, projects, Stream channel sync, file sharing |
| `app/stream_chat.py` | Server-side Stream Chat wrapper (the API secret never leaves the server) |
| `app/voice.py` | ElevenLabs speech-to-text and text-to-speech, with spoken summaries |
| `app/whackiest_github.py` | Commit classification, README generation and kit install via the user's GitHub token |
| `app/messages.py` | Plain-language error and status messages, tool labels |
| `app/db.py` | SQLAlchemy models |
| `mcp_server.py` | Standalone MCP server exposing the same tools for one Descope user |

## Adding a tool

Register a function in `app/connectors/<app>.py` with the `@tool(...)` decorator. Give it a clear description and a
JSON-schema for its parameters. Pass `write=True` if it changes anything, so it goes through the approval queue. Add a
human label in `app/messages.py` (`TOOL_LABELS`).

## Database

SQLite by default (`sahakarya.db`). For PostgreSQL:

```
DATABASE_URL=postgresql+psycopg://user:password@host:5432/sahakarya
```

Don't open the SQLite file in a text editor or keep it in a cloud-sync folder; both can damage it.
