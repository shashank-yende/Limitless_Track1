"""Plain-language wording for everything the user sees (no status codes or exception names)."""
import httpx

APP_NAMES = {"github": "GitHub", "gdrive": "Google Drive", "slack": "Slack",
             "gmail": "Gmail", "gcalendar": "Google Calendar"}
MODEL_NAMES = {"groq": "Groq", "gemini": "Gemini", "openai": "OpenAI", "openrouter": "OpenRouter"}

# Human labels for each MCP tool (shown in chat, actions and activity).
TOOL_LABELS = {
    "github_get_me": "Read your GitHub profile",
    "github_list_repos": "Listed your GitHub repositories",
    "github_get_repo": "Read repository details",
    "github_list_issues": "Checked GitHub issues",
    "github_list_pulls": "Checked pull requests",
    "github_list_commits": "Read recent commits",
    "github_get_file": "Opened a repository file",
    "github_list_notifications": "Checked GitHub notifications",
    "github_create_issue": "Create a GitHub issue",
    "github_comment_issue": "Comment on a GitHub issue",
    "gdrive_list_files": "Listed your Drive files",
    "gdrive_search_files": "Searched Google Drive",
    "gdrive_read_file": "Read a Drive document",
    "gdrive_create_doc": "Create a Google Doc",
    "slack_list_channels": "Listed Slack channels",
    "slack_read_channel": "Read a Slack channel",
    "slack_post_message": "Post a Slack message",
    "slack_create_channel": "Create a Slack channel",
    "gmail_list_messages": "Checked your Gmail",
    "gmail_read_message": "Read an email",
    "gmail_create_draft": "Create a Gmail draft",
    "gmail_send_email": "Send an email",
    "calendar_list_events": "Checked your calendar",
    "calendar_create_event": "Create a calendar event",
    "github_classify_commits": "Classified recent commits",
    "github_preview_readme": "Drafted a README",
    "github_update_readme": "Update the repository README",
    "github_install_whackiest": "Install wHACKiest hooks and README action",
}


def tool_label(name: str) -> str:
    return TOOL_LABELS.get(name, name.replace("_", " ").capitalize())


def join_names(items: list[str]) -> str:
    items = list(items)
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


# ---------------- AI provider problems ----------------
_LINKS = {
    "gemini": ("https://aistudio.google.com/apikey", "Get a Gemini key"),
    "openai": ("https://platform.openai.com/settings/organization/billing/overview", "Open OpenAI billing"),
    "openrouter": ("https://openrouter.ai/settings/keys", "Manage OpenRouter keys"),
    "groq": ("https://console.groq.com/keys", "Manage Groq keys"),
}


def describe_llm_error(provider: str, e: Exception) -> dict:
    """Returns {provider, name, title, help, link, link_label}."""
    name = MODEL_NAMES.get(provider, provider.title())
    status = getattr(e, "status_code", None)
    raw = str(getattr(e, "message", "") or e)
    try:  # Gemini puts its reason only in the response body
        raw += " " + e.response.text[:500]  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001
        pass
    low = raw.lower()
    env = f"{provider.upper()}_API_KEY"

    if "limit" in low and status in (402, 403):
        title, help_ = (f"{name} has reached its spending limit",
                        f"This key has used its whole budget. Raise the key's limit or add credits in your {name} account.")
    elif status in (401, 403) or "invalid auth" in low or "api key not valid" in low or "invalid api key" in low \
            or "incorrect api key" in low:
        title = f"The {name} key isn't valid"
        help_ = (f"Google rejected the key in {env}. Create a new key in Google AI Studio "
                 "and paste it into backend/.env." if provider == "gemini"
                 else f"The key in {env} was rejected. Create a new key and paste it into backend/.env.")
    elif status == 429 and any(w in low for w in ("credit", "quota", "billing", "insufficient")):
        title, help_ = (f"Your {name} account is out of credits",
                        f"Add credits in your {name} billing settings, or switch to another model.")
    elif status in (429, 503):
        title, help_ = f"{name} is busy right now", "The model is handling too many requests. Wait a moment and try again."
    elif status == 404:
        title, help_ = (f"The selected {name} model isn't available",
                        f"Check the {provider.upper()}_MODEL setting in backend/.env.")
    elif isinstance(e, (httpx.HTTPError, ConnectionError)) or "connection" in low or "timed out" in low:
        title, help_ = f"Couldn't reach {name}", "Check the server's internet connection and try again."
    else:
        title, help_ = f"{name} couldn't answer", "Something went wrong on the provider's side. Try again or switch model."
    link, label = _LINKS.get(provider, (None, None))
    return {"provider": provider, "name": name, "title": title, "help": help_, "link": link, "link_label": label}


def llm_error_text(info: dict) -> str:
    return f"{info['title']}. {info['help']}"


# ---------------- connected-app problems ----------------
def not_connected_text(provider: str) -> str:
    return f"{APP_NAMES.get(provider, provider)} isn't connected. You can connect it any time from Overview."


def describe_tool_error(provider: str, e: Exception) -> str:
    """Friendly message for a failed GitHub / Drive / Slack call."""
    app = APP_NAMES.get(provider, provider)
    if type(e).__name__ == "NeedsPermission":
        return str(e)
    if isinstance(e, httpx.HTTPStatusError):
        code = e.response.status_code
        if code == 401:
            return f"Access to {app} has expired. Reconnect it from Overview."
        if code == 403:
            return f"{app} didn't allow this. Reconnect it and grant the requested permissions."
        if code == 404:
            return f"{app} couldn't find that item. Check the name and try again."
        if code == 409 and provider == "github":
            return "That repository is empty: it has no commits yet."
        if code == 429:
            return f"{app} is limiting requests right now. Try again in a minute."
        return f"{app} had a problem handling the request. Try again shortly."
    if isinstance(e, httpx.HTTPError):
        return f"Couldn't reach {app}. Check the connection and try again."
    msg = str(e)
    low = msg.lower()
    if "missing_scope" in low:
        need = msg.split("missing_scope", 1)[1].strip()
        return f"The Slack app needs an extra permission{f' ({need})' if need else ''}. Add it in Descope and reconnect Slack."
    if "not_in_channel" in low:
        return "Sahakarya isn't a member of that Slack channel yet. Invite it to the channel first."
    if "channel_not_found" in low or ("channel" in low and "not found" in low):
        return "That Slack channel couldn't be found."
    if "name_taken" in low:
        return "A Slack channel with that name already exists."
    if "invalid_auth" in low or "token_revoked" in low or "not_authed" in low:
        return "Access to Slack has expired. Reconnect it from Overview."
    return f"{app} couldn't complete the request. Try again shortly."
