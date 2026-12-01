# Sahakarya frontend

React 19 + Vite + Tailwind CSS 4 dashboard for Sahakarya, with Descope sign-in.

## Run

```bash
npm install
cp .env.example .env      # set VITE_DESCOPE_PROJECT_ID
npm run dev               # http://localhost:5173
npm run build             # production build in dist/
```

In development, Vite forwards `/api` to the backend (`API_PROXY_TARGET`, default `http://127.0.0.1:8000`). For a
separately hosted backend, set `VITE_API_BASE` to its URL and add the frontend origin to the backend's
`FRONTEND_ORIGINS`.

## Structure

| Path | Purpose |
|---|---|
| `src/App.jsx` | Landing page, app shell, sidebar navigation, workspace switcher |
| `src/api.js` | Authenticated fetch helpers (session token, uploads, private downloads, plain-language errors) |
| `src/components/Dashboard.jsx` | Overview, connected tools (connect/disconnect, account), context sync, activity |
| `src/components/Chat.jsx` | AI Assistant: messages, model picker, approvals, voice controls |
| `src/components/History.jsx` | Conversation history drawer: search, pin, rename, archive, delete |
| `src/components/voice.js` | Microphone recording and audio playback for voice mode |
| `src/components/Workspaces.jsx` | Workspaces, members, invitation codes, join requests |
| `src/components/Projects.jsx` | Project cards, project page, members, files |
| `src/components/Messages.jsx` | Real-time workspace and project chat (Stream) with file sharing |
| `src/components/Sources.jsx` | Live browsing of GitHub, Drive, Slack, Gmail, Calendar |
| `src/components/Whackiest.jsx` | wHACKiest panel for a GitHub repository |
| `src/components/Actions.jsx` | Approval queue and feedback timeline |
| `src/index.css` | Design tokens, components, animations (respects reduced-motion) |
| `public/outbound-callback.html` | Page shown after an outbound-app OAuth consent |

Only public values belong in `frontend/.env`. Secrets stay in the backend.
