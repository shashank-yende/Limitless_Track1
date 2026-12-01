import { useEffect, useRef, useState } from "react";
import { getSessionToken } from "@descope/react-sdk";
import { api, apiUpload, ApiError } from "../api";

const BASE = import.meta.env.VITE_API_BASE || "";
const MAX_SECONDS = 90;

/** Voice mode: record a question (ElevenLabs Speech-to-Text) and play answers (Text-to-Speech). */
export function useVoice() {
  const [configured, setConfigured] = useState(false);
  const [recording, setRecording] = useState(false);
  const [seconds, setSeconds] = useState(0);
  const [transcribing, setTranscribing] = useState(false);
  const [speakingId, setSpeakingId] = useState(null);
  const [loadingId, setLoadingId] = useState(null);
  const [error, setError] = useState(null);
  const rec = useRef(null);
  const chunks = useRef([]);
  const stream = useRef(null);
  const timer = useRef(null);
  const resolver = useRef(null);
  const audio = useRef(null);
  const urlRef = useRef(null);

  useEffect(() => {
    api("/api/voice/status").then((s) => setConfigured(!!s.configured)).catch(() => setConfigured(false));
    return () => { stopSpeaking(); cleanupStream(); clearInterval(timer.current); };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  function cleanupStream() {
    stream.current?.getTracks().forEach((t) => t.stop());
    stream.current = null;
  }

  async function start() {
    setError(null);
    stopSpeaking();
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setError("This browser can't record audio."); return false;
    }
    try {
      stream.current = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    } catch {
      setError("Microphone access was blocked. Allow it in your browser's site settings and try again."); return false;
    }
    const type = ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus", "audio/mp4"].find((t) => MediaRecorder.isTypeSupported(t));
    const r = new MediaRecorder(stream.current, type ? { mimeType: type } : undefined);
    chunks.current = [];
    r.ondataavailable = (e) => { if (e.data.size) chunks.current.push(e.data); };
    r.onstop = () => {
      const blob = new Blob(chunks.current, { type: (r.mimeType || "audio/webm").split(";")[0] });
      cleanupStream();
      resolver.current?.(blob);
      resolver.current = null;
    };
    r.start(250);
    rec.current = r;
    setSeconds(0); setRecording(true);
    timer.current = setInterval(() => setSeconds((s) => {
      if (s + 1 >= MAX_SECONDS) stop(); // hard cap keeps credits predictable
      return s + 1;
    }), 1000);
    return true;
  }

  function finish() {
    clearInterval(timer.current);
    setRecording(false);
    return new Promise((resolve) => {
      resolver.current = resolve;
      if (rec.current?.state === "recording") rec.current.stop(); else resolve(null);
    });
  }

  /** Stop recording and return the transcript (or null). */
  async function stop() {
    const blob = await finish();
    if (!blob || blob.size < 1200) { setError("That was too short. Hold on a moment longer while speaking."); return null; }
    setTranscribing(true);
    try {
      const ext = blob.type.includes("ogg") ? "ogg" : blob.type.includes("mp4") ? "m4a" : "webm";
      const fd = new FormData();
      fd.append("file", new File([blob], `question.${ext}`, { type: blob.type }));
      const r = await apiUpload("/api/voice/transcribe", fd);
      return r.text;
    } catch (e) { setError(e.message); return null; }
    finally { setTranscribing(false); }
  }

  async function cancel() {
    resolver.current = null;
    clearInterval(timer.current);
    setRecording(false);
    if (rec.current?.state === "recording") { rec.current.onstop = () => cleanupStream(); rec.current.stop(); } else cleanupStream();
  }

  function stopSpeaking() {
    if (audio.current) { audio.current.pause(); audio.current = null; }
    if (urlRef.current) { URL.revokeObjectURL(urlRef.current); urlRef.current = null; }
    setSpeakingId(null);
  }

  /** Speak a reply. Calling again with the same id stops it. */
  async function speak(id, text) {
    if (speakingId === id) { stopSpeaking(); return; }
    stopSpeaking();
    setError(null); setLoadingId(id);
    try {
      const res = await fetch(`${BASE}/api/voice/speak`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${getSessionToken()}` },
        body: JSON.stringify({ text, summarize: true }),
      });
      if (!res.ok) {
        const d = (await res.json().catch(() => null))?.detail;
        throw new ApiError(d?.message || "Couldn't read this aloud right now.", { status: res.status });
      }
      const url = URL.createObjectURL(await res.blob());
      urlRef.current = url;
      const a = new Audio(url);
      audio.current = a;
      a.onended = () => stopSpeaking();
      a.onerror = () => { stopSpeaking(); setError("Playback failed."); };
      setSpeakingId(id);
      await a.play();
    } catch (e) {
      stopSpeaking();
      setError(e.name === "NotAllowedError" ? "Click Listen to play the answer (the browser blocked autoplay)." : e.message);
    } finally { setLoadingId(null); }
  }

  return { configured, recording, seconds, transcribing, speakingId, loadingId, error, setError, start, stop, cancel, speak, stopSpeaking };
}
