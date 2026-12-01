"""Voice mode for the AI Assistant, powered by ElevenLabs.

  POST /api/voice/transcribe  audio recording -> text   (Speech-to-Text, Scribe)
  POST /api/voice/speak       text -> spoken MP3        (Text-to-Speech, Flash model)

The API key never leaves the server. Replies are condensed to a short spoken summary
(the full answer stays on screen) to keep credit usage low.
"""
import re

import httpx
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from .auth import CurrentUser, current_user
from .config import _env

router = APIRouter(prefix="/api/voice")
API = "https://api.elevenlabs.io/v1"
API_KEY = _env("ELEVENLABS_API_KEY")
VOICE_ID = _env("ELEVENLABS_VOICE_ID", "JBFqnCBsd6RMkjVDRZzb")
TTS_MODEL = _env("ELEVENLABS_TTS_MODEL", "eleven_flash_v2_5")  # fast, ~half the credits of the top model
STT_MODEL = _env("ELEVENLABS_STT_MODEL", "scribe_v1")
MAX_AUDIO_BYTES = 10 * 1024 * 1024  # ~2 minutes of compressed speech
MAX_SPOKEN_CHARS = 600
AUDIO_TYPES = {"audio/webm", "audio/ogg", "audio/mpeg", "audio/mp4", "audio/wav", "audio/x-wav", "audio/m4a", "video/webm"}
# Words speech recognition tends to mishear in this app.
FIXES = {r"\bsaha ?kar(i|y)a\b": "Sahakarya", r"\bgit ?hub\b": "GitHub", r"\bg ?mail\b": "Gmail",
         r"\bdescope\b|\bdes ?scope\b": "Descope"}


def _err(status: int, message: str, code: str = "voice_error"):
    raise HTTPException(status, {"code": code, "message": message})


def _require_key():
    if not API_KEY:
        _err(503, "Voice isn't set up yet: add ELEVENLABS_API_KEY to backend/.env.", "voice_not_configured")


def _upstream_error(r: httpx.Response):
    try:
        detail = r.json().get("detail") or {}
        msg = (detail.get("message") if isinstance(detail, dict) else str(detail)) or ""
    except ValueError:
        msg = ""
    low = msg.lower()
    print(f"[voice] ElevenLabs {r.status_code}: {msg[:200]}")
    if r.status_code == 401 and "permission" in low:
        _err(502, "The ElevenLabs key is missing a permission (needs Text to Speech and Speech to Text).")
    if r.status_code == 401:
        _err(502, "The ElevenLabs key was rejected. Check ELEVENLABS_API_KEY in backend/.env.")
    if r.status_code in (402, 429) or "quota" in low or "credit" in low:
        _err(502, "ElevenLabs credits are used up or limited for this key.", "voice_quota")
    _err(502, "ElevenLabs couldn't process that right now. Please try again.")


@router.get("/status")
def status(user: CurrentUser = Depends(current_user)):
    return {"configured": bool(API_KEY), "tts_model": TTS_MODEL, "stt_model": STT_MODEL}


@router.post("/transcribe")
async def transcribe(file: UploadFile = File(...), user: CurrentUser = Depends(current_user)):
    _require_key()
    data = await file.read(MAX_AUDIO_BYTES + 1)
    if not data:
        _err(400, "No audio was recorded. Check your microphone and try again.", "empty_audio")
    if len(data) > MAX_AUDIO_BYTES:
        _err(400, "That recording is too long. Keep questions under about two minutes.", "audio_too_long")
    ctype = (file.content_type or "").split(";")[0].strip()
    if ctype and ctype not in AUDIO_TYPES:
        _err(400, "That audio format isn't supported.", "audio_type")
    async with httpx.AsyncClient(timeout=60) as client:
        r = await client.post(f"{API}/speech-to-text", headers={"xi-api-key": API_KEY}, data={"model_id": STT_MODEL},
                              files={"file": (file.filename or "question.webm", data, ctype or "audio/webm")})
    if r.status_code != 200:
        _upstream_error(r)
    text = " ".join((r.json().get("text") or "").split())
    text = re.sub(r"\(.*?\)|\[.*?\]", "", text).strip()  # drop sound tags like (laughs) / [music]
    for pattern, fixed in FIXES.items():
        text = re.sub(pattern, fixed, text, flags=re.I)
    if not text:
        _err(422, "I couldn't hear any speech. Try again a little closer to the microphone.", "no_speech")
    return {"text": text}


def speakable(markdown: str, limit: int = MAX_SPOKEN_CHARS) -> str:
    """Turn a markdown answer into a short, natural spoken summary."""
    t = re.sub(r"```.*?```", " ", markdown, flags=re.S)  # code blocks aren't spoken
    lines = []
    for line in t.splitlines():
        s = line.strip()
        if not s or re.fullmatch(r"[|:\- ]+", s):
            continue
        if s.startswith("|"):  # table row -> "a, b, c"
            cells = [c.strip() for c in s.strip("|").split("|") if c.strip().strip("#")]
            s = ", ".join(cells)
        s = re.sub(r"^#+\s*|^[-*•]\s+|^\d+[.)]\s+", "", s)
        lines.append(s if s.endswith((".", "!", "?", ":")) else s + ".")
    t = " ".join(lines)
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", t)                 # images
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)             # links -> text
    t = re.sub(r"https?://\S+", "", t)                         # bare URLs
    t = re.sub(r"[*_`~>#]", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    if len(t) <= limit:
        return t
    cut, total = [], 0
    for sentence in re.split(r"(?<=[.!?])\s+", t):
        if total + len(sentence) > limit and cut:
            break
        cut.append(sentence)
        total += len(sentence) + 1
    out = " ".join(cut)[:limit].rstrip()
    return out + " The full answer is on screen."


class SpeakIn(BaseModel):
    text: str = Field(min_length=1, max_length=20000)
    summarize: bool = True


@router.post("/speak")
async def speak(body: SpeakIn, user: CurrentUser = Depends(current_user)):
    _require_key()
    text = speakable(body.text) if body.summarize else body.text.strip()[:MAX_SPOKEN_CHARS * 2]
    if not text:
        _err(400, "There's nothing to read aloud.", "empty_text")
    async with httpx.AsyncClient(timeout=60) as client:
        r = await client.post(f"{API}/text-to-speech/{VOICE_ID}", params={"output_format": "mp3_44100_64"},
                              headers={"xi-api-key": API_KEY},
                              json={"text": text, "model_id": TTS_MODEL,
                                    "voice_settings": {"stability": 0.5, "similarity_boost": 0.75}})
    if r.status_code != 200:
        _upstream_error(r)
    return Response(content=r.content, media_type="audio/mpeg",
                    headers={"Cache-Control": "private, no-store", "X-Spoken-Characters": str(len(text))})
