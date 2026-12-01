import os
from dotenv import load_dotenv

load_dotenv()


def _env(name: str, default: str = "") -> str:
    return (os.getenv(name) or default).strip()


DESCOPE_PROJECT_ID = _env("DESCOPE_PROJECT_ID")
DESCOPE_MANAGEMENT_KEY = _env("DESCOPE_MANAGEMENT_KEY")
DESCOPE_BASE_URL = _env("DESCOPE_BASE_URL", "https://api.descope.com").rstrip("/")

# Logical provider name -> Descope outbound app id
OUTBOUND_APPS = {
    "github": _env("OUTBOUND_GITHUB_ID", "github"),
    "gdrive": _env("OUTBOUND_GDRIVE_ID", "google-drive"),
    "slack": _env("OUTBOUND_SLACK_ID", "slack"),
    "gmail": _env("OUTBOUND_GMAIL_ID", "gmail"),
    "gcalendar": _env("OUTBOUND_GCALENDAR_ID", "google-calendar"),
}

GEMINI_API_KEY = _env("GEMINI_API_KEY")
GEMINI_MODEL = _env("GEMINI_MODEL", "gemini-3-flash-preview")
GEMINI_EMBED_MODEL = _env("GEMINI_EMBED_MODEL", "gemini-embedding-001")
# Tried in order when the main Gemini model is out of free quota or overloaded (quotas are per model).
GEMINI_FALLBACK_MODELS = [m.strip() for m in _env(
    "GEMINI_FALLBACK_MODELS", "gemini-flash-lite-latest,gemini-3.5-flash-lite").split(",") if m.strip()]
OPENAI_API_KEY = _env("OPENAI_API_KEY")
OPENAI_MODEL = _env("OPENAI_MODEL", "gpt-4o-mini")
OPENAI_EMBED_MODEL = _env("OPENAI_EMBED_MODEL", "text-embedding-3-small")
OPENROUTER_API_KEY = _env("OPENROUTER_API_KEY")
OPENROUTER_MODEL = _env("OPENROUTER_MODEL", "openai/gpt-4o-mini")
DEFAULT_LLM_PROVIDER = _env("DEFAULT_LLM_PROVIDER", "gemini")

DATABASE_URL = _env("DATABASE_URL", "sqlite:///./sahakarya.db")
# Hosted Postgres (Neon, Render, Supabase) gives "postgres://" or "postgresql://" URLs; use the installed psycopg 3 driver.
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = "postgresql+psycopg://" + DATABASE_URL[len("postgres://"):]
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = "postgresql+psycopg://" + DATABASE_URL[len("postgresql://"):]
FRONTEND_ORIGINS = [o.strip() for o in _env(
    "FRONTEND_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if o.strip()]


def _key_list(*names: str) -> list[str]:
    """Each *_API_KEY may hold several comma-separated keys (also *_API_KEYS); used in order."""
    keys: list[str] = []
    for n in names:
        keys += [k.strip() for k in _env(n).split(",") if k.strip()]
    return list(dict.fromkeys(keys))


PROVIDER_KEYS = {
    "gemini": _key_list("GEMINI_API_KEY", "GEMINI_API_KEYS"),
    "openai": _key_list("OPENAI_API_KEY", "OPENAI_API_KEYS"),
    "openrouter": _key_list("OPENROUTER_API_KEY", "OPENROUTER_API_KEYS"),
}
# keep single-key names pointing at the first key (embeddings, diagnostics)
GEMINI_API_KEY = (PROVIDER_KEYS["gemini"] or [""])[0]
OPENAI_API_KEY = (PROVIDER_KEYS["openai"] or [""])[0]
OPENROUTER_API_KEY = (PROVIDER_KEYS["openrouter"] or [""])[0]
OPENAI_FALLBACK_MODELS = [m.strip() for m in _env("OPENAI_FALLBACK_MODELS").split(",") if m.strip()]
OPENROUTER_FALLBACK_MODELS = [m.strip() for m in _env(
    "OPENROUTER_FALLBACK_MODELS", "openrouter/auto").split(",") if m.strip()]


def _numbered_keys(prefix: str) -> list[str]:
    """PREFIX_1, PREFIX_2, ... in numeric order (e.g. GROQ_API_KEY_1..GROQ_API_KEY_10)."""
    import re as _re
    found = []
    for name, value in os.environ.items():
        m = _re.fullmatch(prefix + r"_(\d+)", name)
        if m and value.strip():
            found.append((int(m.group(1)), value.strip()))
    return [v for _, v in sorted(found)]


PROVIDER_KEYS["groq"] = list(dict.fromkeys(_key_list("GROQ_API_KEY", "GROQ_API_KEYS") + _numbered_keys("GROQ_API_KEY")))
GROQ_API_KEY = (PROVIDER_KEYS["groq"] or [""])[0]
GROQ_MODEL = _env("GROQ_MODEL", "openai/gpt-oss-120b")
GROQ_FALLBACK_MODELS = [m.strip() for m in _env(
    "GROQ_FALLBACK_MODELS", "qwen/qwen3.8-27b,openai/gpt-oss-20b").split(",") if m.strip()]
# Groq is used first whenever its keys are configured; the rest follow in this order.
PROVIDER_ORDER = ["groq", "gemini", "openai", "openrouter"]
