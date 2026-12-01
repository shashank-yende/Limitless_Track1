# Security policy

## Reporting a vulnerability

Please **do not open a public issue** for security problems. Use GitHub's
**Security → Report a vulnerability** (private advisory) on this repository instead. Include steps to reproduce
and the impact. We aim to respond within a few days.

## How Sahakarya handles sensitive data

- **Authentication:** every API request carries a Descope session JWT, verified against Descope's public keys. User
  identity is never taken from request bodies.
- **Third-party tokens:** GitHub, Google and Slack OAuth tokens are held by Descope Outbound Apps and fetched
  server-side per user. They are never sent to the browser.
- **Secrets:** the Descope management key, LLM keys, the Stream API secret and the ElevenLabs key live only in
  `backend/.env`, which is git-ignored. The browser receives only short-lived per-user tokens.
- **Approvals:** AI-initiated changes (issues, Slack posts, emails, calendar events, documents) require explicit
  user approval.
- **Collaboration data:** workspace, project, chat-channel and file access is enforced on the server. Shared files
  are type-checked by content and are only downloadable by authorised members, never through public URLs.

## If a secret is exposed

1. Revoke or rotate it immediately at the provider (Descope, Groq, Google AI Studio, OpenAI, OpenRouter, Stream,
   ElevenLabs).
2. Remove it from git history (for example with `git filter-repo`), not only from the latest commit.
