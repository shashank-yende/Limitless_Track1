"""LLM and embedding providers using OpenAI-compatible chat clients."""
import hashlib
import math
import re

from openai import OpenAI

from .config import (DEFAULT_LLM_PROVIDER, GEMINI_API_KEY, GEMINI_EMBED_MODEL,
                     GEMINI_MODEL, OPENAI_API_KEY, OPENAI_EMBED_MODEL,
                     OPENAI_MODEL, OPENROUTER_API_KEY, OPENROUTER_MODEL)

GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta/openai/"
OPENROUTER_BASE = "https://openrouter.ai/api/v1"
GROQ_BASE = "https://api.groq.com/openai/v1"


def available_providers() -> list[str]:
    """Providers with at least one key, in preference order (Groq first)."""
    from .config import PROVIDER_KEYS, PROVIDER_ORDER
    return [p for p in PROVIDER_ORDER if PROVIDER_KEYS.get(p)]


def resolve_provider(requested: str | None) -> str:
    avail = available_providers()
    if not avail:
        raise RuntimeError(
            "No AI provider configured. Set GEMINI_API_KEY, OPENAI_API_KEY, "
            "and/or OPENROUTER_API_KEY.")
    for p in (requested, "groq", DEFAULT_LLM_PROVIDER):
        if p in avail:
            return p
    return avail[0]


def models_for(provider: str) -> list[str]:
    """Main model first, then fallbacks used when it's out of quota or overloaded."""
    from .config import (GEMINI_FALLBACK_MODELS, GROQ_FALLBACK_MODELS, OPENAI_FALLBACK_MODELS,
                         OPENROUTER_FALLBACK_MODELS)
    main = client_for(provider)[1]
    extra = {"gemini": GEMINI_FALLBACK_MODELS, "openai": OPENAI_FALLBACK_MODELS, "groq": GROQ_FALLBACK_MODELS,
             "openrouter": OPENROUTER_FALLBACK_MODELS}.get(provider, [])
    return list(dict.fromkeys([main, *extra]))


def is_capacity_error(e: Exception) -> bool:
    """Quota exhausted, rate limited, overloaded or model retired: worth trying another model."""
    return getattr(e, "status_code", None) in (402, 404, 429, 503) or "timed out" in str(e).lower()


def client_for(provider: str, key: str | None = None) -> tuple[OpenAI, str]:
    from .config import PROVIDER_KEYS
    key = key or (PROVIDER_KEYS.get(provider) or [""])[0]
    if provider == "gemini":
        return OpenAI(api_key=key, base_url=GEMINI_BASE), GEMINI_MODEL
    if provider == "openai":
        return OpenAI(api_key=key), OPENAI_MODEL
    if provider == "openrouter":
        return OpenAI(api_key=key, base_url=OPENROUTER_BASE), OPENROUTER_MODEL
    if provider == "groq":
        from .config import GROQ_MODEL
        return OpenAI(api_key=key, base_url=GROQ_BASE), GROQ_MODEL
    raise ValueError(f"Unknown AI provider: {provider}")


# ---------------- routing across keys and models ----------------
class Route:
    """One way to answer: a provider + one of its API keys + a model."""

    def __init__(self, provider: str, key_index: int, key: str, model: str, key_count: int):
        self.provider, self.key_index, self.key, self.model = provider, key_index, key, model
        self.key_count = key_count

    @property
    def id(self) -> tuple:
        return (self.provider, self.key_index, self.model)

    @property
    def label(self) -> str:
        from .messages import MODEL_NAMES
        k = f" · key {self.key_index + 1}" if self.key_count > 1 else ""
        return f"{MODEL_NAMES.get(self.provider, self.provider)} ({self.model}{k})"

    def client(self, timeout: float = 90, retries: int = 0) -> OpenAI:
        return client_for(self.provider, self.key)[0].with_options(timeout=timeout, max_retries=retries)


# route id -> (resting until, reason). Exhausted routes are skipped until they've rested.
_resting: dict[tuple, tuple[float, str]] = {}


def all_routes(first: str | None = None) -> list[Route]:
    from .config import PROVIDER_KEYS
    avail = available_providers()
    # Groq always leads when configured; the chosen provider comes next, then the rest.
    lead = [p for p in ("groq", first) if p in avail]
    order = list(dict.fromkeys(lead + avail))
    out = []
    for p in order:
        keys = PROVIDER_KEYS.get(p) or []
        for m in models_for(p):
            for ki, key in enumerate(keys):
                out.append(Route(p, ki, key, m, len(keys)))
    return out


def plan_routes(first: str | None = None) -> list[Route]:
    """Routes in preference order; ones that recently ran out of credits are moved to the end."""
    import time
    now = time.time()
    routes = all_routes(first)
    ready = [r for r in routes if _resting.get(r.id, (0, ""))[0] <= now]
    resting = [r for r in routes if _resting.get(r.id, (0, ""))[0] > now]
    return ready + resting


def rest_route(route: Route, e: Exception):
    """Remember that a route failed so the next requests skip it for a while."""
    import time
    status = getattr(e, "status_code", None)
    text = str(e).lower()
    try:
        text += " " + e.response.text.lower()  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001
        pass
    credits = any(w in text for w in ("quota", "credit", "billing", "insufficient", "limit exceeded", "key limit"))
    if status in (401, 403) and not credits:
        secs, scope, why = 3600, "key", "key rejected"
    elif status in (402, 403, 429) and credits:
        # Gemini free quota is counted per model; OpenAI / OpenRouter credits are per account key.
        secs, scope, why = 1800, ("model" if route.provider == "gemini" else "key"), "out of credits"
    elif status == 429:
        secs, scope, why = 60, "model", "rate limited"
    elif status == 404:
        secs, scope, why = 3600, "model", "model unavailable"
    else:
        secs, scope, why = 45, "model", "temporarily unavailable"
    until = time.time() + secs
    if scope == "key":
        for r in all_routes():
            if r.provider == route.provider and r.key_index == route.key_index:
                _resting[r.id] = (until, why)
    else:
        _resting[route.id] = (until, why)
    return why


def mark_ok(route: Route):
    _resting.pop(route.id, None)


# ---------------- embeddings ----------------
HASH_DIM = 512
_tok = re.compile(r"[a-z0-9_]+")


def hash_embed(text: str) -> list[float]:
    """Offline fallback: hashed bag-of-words (+ bigrams) vector."""
    v = [0.0] * HASH_DIM
    toks = _tok.findall(text.lower())
    for t in toks + [a + "_" + b for a, b in zip(toks, toks[1:])]:
        h = int(hashlib.md5(t.encode()).hexdigest(), 16)
        v[h % HASH_DIM] += 1.0 if (h >> 9) & 1 else -1.0
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


def embed_texts(texts: list[str], prefer: str | None = None) -> tuple[list[list[float]], str]:
    """Returns (vectors, kind). Tries the preferred API provider, falls back to hashing."""
    order = [p for p in [prefer, *available_providers()] if p in {"gemini", "openai"}
             and p in available_providers()]
    for p in dict.fromkeys(order):
        try:
            client, _ = client_for(p)
            model = GEMINI_EMBED_MODEL if p == "gemini" else OPENAI_EMBED_MODEL
            vecs = []
            for i in range(0, len(texts), 64):
                resp = client.embeddings.create(model=model, input=[t[:8000] for t in texts[i:i + 64]])
                vecs.extend(d.embedding for d in resp.data)
            return vecs, f"{p}:{model}"
        except Exception as e:  # noqa: BLE001
            print(f"[embed] {p} failed, falling back: {e}")
    return [hash_embed(t) for t in texts], "hash"


def embed_query(text: str, kind: str) -> list[float]:
    if kind == "hash":
        return hash_embed(text)
    provider, model = kind.split(":", 1)
    client, _ = client_for(provider)
    return client.embeddings.create(model=model, input=[text]).data[0].embedding


def cosine(a: list[float], b: list[float]) -> float:
    if len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(y * y for y in b)) or 1.0
    return dot / (na * nb)


# ---------------- provider diagnostics ----------------
def describe_error(provider: str, e: Exception) -> dict:
    """Structured, plain-language description of a provider failure."""
    from .messages import describe_llm_error
    return describe_llm_error(provider, e)


_check_cache: dict[str, tuple[float, dict]] = {}


def check_providers(ttl: float = 600) -> dict[str, dict]:
    """Per provider: is any of its keys/models able to answer right now? (cached)"""
    import time
    from .messages import MODEL_NAMES
    out = {}
    for p in available_providers():
        cached = _check_cache.get(p)
        if cached and cached[0] > time.time():
            out[p] = cached[1]
            continue
        res = None
        for route in [r for r in plan_routes(p) if r.provider == p]:
            try:
                route.client(timeout=30).chat.completions.create(
                    model=route.model, max_tokens=5, messages=[{"role": "user", "content": "ping"}])
                mark_ok(route)
                res = {"ok": True, "model": route.model, "name": MODEL_NAMES.get(p, p), "route": route.label}
                break
            except Exception as e:  # noqa: BLE001
                rest_route(route, e)
                res = res or {"ok": False, "model": route.model, **describe_error(p, e)}
        _check_cache[p] = (time.time() + (ttl if res and res["ok"] else 60), res)
        out[p] = res
    return out
