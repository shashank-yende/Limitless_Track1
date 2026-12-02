import { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  Send, Loader2, Bot, User, Plus, Check, X, Sparkles, CheckCircle2, Clock, AlertCircle,
  ExternalLink, KeyRound, RefreshCw, History as HistoryIcon, Pin, Archive, Repeat,
  Mic, Square, Volume2, VolumeX, Loader as LoaderIcon,
} from "lucide-react";
import { api, APP_NAMES } from "../api";
import HistoryDrawer, { ConversationMenu, RenameField, useConversations } from "./History";
import { useVoice } from "./voice";

const SUGGESTIONS = [
  { app: "github", text: "What are the open issues in my most recently updated repo?" },
  { app: "github", text: "Summarize the latest commits across my repositories" },
  { app: "gdrive", text: "Find docs in my Drive about the project roadmap and summarize them" },
  { app: "slack", text: "What has my team been discussing in Slack this week?" },
  { app: "gmail", text: "Summarize my unread emails and flag anything urgent" },
  { app: "gcalendar", text: "What meetings do I have in the next 3 days?" },
];

const MODEL_NAMES = { groq: "Groq", gemini: "Gemini", openai: "OpenAI", openrouter: "OpenRouter" };

/** Fallback for history saved before labels existed: "github_list_repos" -> "List repos". */
function humanize(tool = "") {
  const words = tool.split("_").slice(1).join(" ");
  return words ? words[0].toUpperCase() + words.slice(1) : tool;
}

export default function Chat({ providers, connections, workspace }) {
  const [provider, setProvider] = useState(() => {
    try { return localStorage.getItem("sk_provider_v2") || "groq"; } catch { return "groq"; }
  });
  const [conversationId, setConversationId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [opening, setOpening] = useState(false);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [renamingTitle, setRenamingTitle] = useState(false);
  const [llmStatus, setLlmStatus] = useState(null);
  const [checking, setChecking] = useState(false);
  const voice = useVoice();
  const [readAloud, setReadAloud] = useState(() => { try { return localStorage.getItem("sk_read_aloud") === "1"; } catch { return false; } });
  useEffect(() => { try { localStorage.setItem("sk_read_aloud", readAloud ? "1" : "0"); } catch { /* ignore */ } }, [readAloud]);
  const store = useConversations();
  const endRef = useRef(null);
  const inputRef = useRef(null);

  const checkModels = async (refresh = false) => {
    setChecking(true);
    try { setLlmStatus(await api(`/api/llm/status${refresh ? "?refresh=true" : ""}`)); } catch (e) { console.error(e); }
    setChecking(false);
  };
  useEffect(() => { checkModels(); }, []);
  useEffect(() => { try { localStorage.setItem("sk_provider_v2", provider); } catch { /* ignore */ } }, [provider]);
  useEffect(() => { endRef.current?.scrollIntoView({ behavior: "smooth" }); }, [messages, loading]);
  useEffect(() => { // auto-grow the composer
    const el = inputRef.current;
    if (el) { el.style.height = "auto"; el.style.height = `${Math.min(el.scrollHeight, 160)}px`; }
  }, [input]);

  const working = llmStatus ? Object.keys(llmStatus).filter((p) => llmStatus[p]?.ok) : null;
  const noModel = llmStatus !== null && working.length === 0;
  useEffect(() => {
    if (working?.length && !working.includes(provider)) setProvider(working[0]);
  }, [llmStatus]); // eslint-disable-line react-hooks/exhaustive-deps

  const current = [...store.active, ...store.archived].find((c) => c.id === conversationId);

  function newChat() {
    setConversationId(null); setMessages([]); setRenamingTitle(false);
    setTimeout(() => inputRef.current?.focus(), 50);
  }

  async function openConvo(c) {
    setConversationId(c.id); setRenamingTitle(false); setOpening(true);
    try { setMessages(await api(`/api/chat/${c.id}`)); } catch (e) { console.error(e); }
    setOpening(false);
  }

  const abortRef = useRef(null);
  function stop() { abortRef.current?.abort(); }

  async function send(text, spoken = false) {
    const msg = (text ?? input).trim();
    if (!msg || loading) return;
    setInput("");
    setMessages((m) => [...m, { role: "user", content: msg }]);
    setLoading(true);
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    try {
      const r = await api("/api/chat", { method: "POST", signal: ctrl.signal, body: { message: msg, conversation_id: conversationId, provider, workspace_id: workspace?.id || null } });
      setConversationId(r.conversation_id);
      const replyId = `r-${Date.now()}`;
      setMessages((m) => [...m, { role: "assistant", content: r.reply, meta: r, id: replyId }]);
      if ((spoken || readAloud) && voice.configured && r.reply) voice.speak(replyId, r.reply);
      if (r.provider && r.provider !== provider) setProvider(r.provider); // follow the automatic switch
      if (r.switched_from?.length) checkModels();
      store.reload();
    } catch (e) {
      if (e?.name === "AbortError") {
        setMessages((m) => [...m, { role: "assistant", content: "_Response stopped._", id: `s-${Date.now()}` }]);
        setLoading(false); abortRef.current = null; inputRef.current?.focus();
        return;
      }
      setMessages((m) => [...m, { role: "assistant", error: { message: e.message, code: e.code, problems: e.data?.problems } }]);
      if (e.code === "no_ai_model") checkModels(true);
    }
    setLoading(false);
  }

  const connected = connections ? Object.keys(connections).filter((k) => connections[k].connected) : [];
  const suggestions = connected.length
    ? connected.flatMap((c) => SUGGESTIONS.filter((s) => s.app === c).slice(0, 1))
        .concat(SUGGESTIONS.filter((s) => connected.includes(s.app))).filter((s, i, a) => a.indexOf(s) === i).slice(0, 4)
    : [];

  return (
    <div className="relative flex h-full min-h-0 flex-col bg-canvas">
      <HistoryDrawer open={historyOpen} onClose={() => setHistoryOpen(false)} store={store} currentId={conversationId}
        onSelect={openConvo} onNew={newChat} onDeleted={(id) => { if (id === conversationId) newChat(); }} />

      {/* header */}
      <header className="flex flex-wrap items-center gap-3 border-b border-line bg-white px-4 py-3 sm:px-6">
        <button onClick={() => setHistoryOpen(true)} className="btn-ghost px-3 py-2 text-[13px]" aria-label="Open conversation history">
          <HistoryIcon size={16} /> History
          {store.active.length > 0 && <span className="rounded-full bg-brand-50 px-1.5 text-[11px] text-brand">{store.active.length}</span>}
        </button>

        <div className="min-w-0 flex-1">
          {current && renamingTitle ? (
            <div className="max-w-md">
              <RenameField initial={current.title} onCancel={() => setRenamingTitle(false)}
                onSave={async (title) => { await store.patch(current.id, { title }); setRenamingTitle(false); }} />
            </div>
          ) : (
            <div className="flex min-w-0 items-center gap-1.5">
              <div className="min-w-0">
                <div className="text-[10px] font-bold uppercase tracking-[0.18em] text-muted">
                  {current ? (current.archived ? "Archived conversation" : "Conversation") : "AI Assistant"}
                </div>
                <h1 className="flex min-w-0 items-center gap-1.5 text-[15px] font-extrabold tracking-tight">
                  {current?.pinned && <Pin size={13} className="shrink-0 text-brand" />}
                  {current?.archived && <Archive size={13} className="shrink-0 text-muted" />}
                  <span className="truncate" title={current?.title}>{current ? current.title : "New conversation"}</span>
                </h1>
              </div>
              {current && (
                <ConversationMenu conv={current} align="left" onPatch={store.patch}
                  onDelete={async (id) => { await store.remove(id); newChat(); }} onRename={() => setRenamingTitle(true)} />)}
            </div>)}
        </div>

        {workspace && (
          <span className="hidden items-center gap-1.5 rounded-full border border-line bg-canvas px-2.5 py-1 text-xs font-semibold text-body lg:inline-flex" title="The assistant knows this workspace's members, projects and shared files">
            <span className="grid h-4 w-4 place-items-center rounded bg-brand text-[9px] font-extrabold text-white">{workspace.name[0].toUpperCase()}</span>
            {workspace.name}
          </span>)}
        {voice.configured && (
          <button type="button" onClick={() => { if (readAloud) voice.stopSpeaking(); setReadAloud(!readAloud); }}
            className={`btn px-3 py-2 text-[13px] ${readAloud ? "bg-brand-50 text-brand ring-1 ring-brand-100" : "border border-line bg-white text-body hover:text-ink"}`}
            title={readAloud ? "Answers are read aloud (ElevenLabs)" : "Read answers aloud"} aria-pressed={readAloud}>
            {readAloud ? <Volume2 size={15} /> : <VolumeX size={15} />} <span className="hidden xl:inline">Read aloud</span>
          </button>)}
        <ModelPicker providers={providers} status={llmStatus} value={provider} onChange={setProvider} />
        <button onClick={newChat} className="btn-primary px-3 py-2 text-[13px]" aria-label="New conversation"><Plus size={15} /> <span className="hidden sm:inline">New chat</span></button>
      </header>

      {/* conversation */}
      <div className="min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto w-full max-w-3xl space-y-6 px-4 py-8 sm:px-6">
          {noModel && <ModelSetup status={llmStatus} onRecheck={() => checkModels(true)} checking={checking} />}

          {opening && <div className="flex items-center justify-center gap-2 py-10 text-sm text-muted"><Loader2 size={15} className="animate-spin" /> Opening conversation…</div>}

          {!opening && messages.length === 0 && !noModel && (
            <div>
              <div className="relative overflow-hidden rounded-3xl border border-line bg-white px-6 py-10 text-center sm:px-10">
                <div className="rings -right-20 -top-24 h-72 w-72" />
                <span className="relative mx-auto grid h-12 w-12 place-items-center rounded-2xl bg-brand-50 text-brand"><Sparkles size={22} /></span>
                <h2 className="relative mt-4 text-2xl font-extrabold tracking-tight sm:text-3xl">
                  Ask across your tools. <span className="text-brand">Act on the answer.</span>
                </h2>
                <p className="relative mx-auto mt-2 max-w-md text-sm leading-relaxed text-body">
                  {connected.length
                    ? <>Working with <b className="text-ink">{connected.map((c) => APP_NAMES[c]).join(", ")}</b>. Anything that changes your tools waits for your approval.</>
                    : <>No apps connected yet. You can still ask general questions, or connect GitHub, Google Drive, Slack, Gmail or Google Calendar from Overview. Each one is optional.</>}
                </p>
                {store.active.length > 0 && (
                  <button onClick={() => setHistoryOpen(true)} className="relative mt-4 inline-flex items-center gap-1.5 text-[13px] font-semibold text-brand hover:underline">
                    <HistoryIcon size={14} /> Continue a previous conversation
                  </button>)}
              </div>
              {suggestions.length > 0 && (
                <div className="mt-4 grid gap-3 sm:grid-cols-2">
                  {suggestions.map((s) => (
                    <button key={s.text} onClick={() => send(s.text)}
                      className="group flex min-h-[84px] flex-col justify-between rounded-2xl border border-line bg-white p-4 text-left transition hover:border-brand-100 hover:bg-brand-50/50">
                      <span className="text-sm leading-snug text-ink">{s.text}</span>
                      <span className="mt-2 text-[11px] font-semibold uppercase tracking-wider text-muted group-hover:text-brand">{APP_NAMES[s.app]} →</span>
                    </button>))}
                </div>)}
            </div>)}

          {!opening && messages.map((m, i) => <Message key={i} m={m} id={m.id || `m-${i}`} voice={voice} />)}
          {loading && (
            <div className="flex items-center gap-3">
              <Avatar />
              <div className="flex items-center gap-2 rounded-2xl border border-line bg-white px-4 py-3 text-sm text-body">
                <Loader2 className="animate-spin text-brand" size={15} /> Looking through your connected apps…
              </div>
            </div>)}
          <div ref={endRef} />
        </div>
      </div>

      {/* composer */}
      <form onSubmit={(e) => { e.preventDefault(); send(); }} className="border-t border-line bg-white px-4 pb-4 pt-3">
        {current?.archived && (
          <p className="mx-auto mb-2 max-w-3xl text-center text-xs text-muted">This conversation is archived. Sending a message restores it.</p>)}
        <div className={`mx-auto flex max-w-3xl items-end gap-2 rounded-2xl border border-line bg-white p-2 shadow-[0_8px_24px_-16px_rgba(29,33,51,0.25)] focus-within:border-brand focus-within:ring-4 focus-within:ring-brand-50 ${noModel ? "opacity-60" : ""}`}>
          {voice.configured && !voice.recording && (
            <button type="button" onClick={() => voice.start()} disabled={noModel || loading || voice.transcribing}
              className="grid h-10 w-10 shrink-0 place-items-center rounded-xl text-muted transition hover:bg-brand-50 hover:text-brand disabled:opacity-40"
              title="Ask by voice" aria-label="Ask by voice">
              {voice.transcribing ? <LoaderIcon size={17} className="animate-spin text-brand" /> : <Mic size={18} />}
            </button>)}
          {voice.recording ? (
            <div className="flex flex-1 items-center gap-3 px-2 py-1.5 animate-fade-in">
              <span className="relative grid h-9 w-9 place-items-center">
                <span className="absolute inset-0 animate-ping rounded-full bg-red-400/40" />
                <span className="relative h-3 w-3 rounded-full bg-red-500" />
              </span>
              <div className="flex-1">
                <div className="text-sm font-semibold text-ink">Listening… <span className="font-mono text-muted">{`${Math.floor(voice.seconds / 60)}:${String(voice.seconds % 60).padStart(2, "0")}`}</span></div>
                <div className="text-[11px] text-muted">Ask your question, then press stop to send it</div>
              </div>
              <button type="button" onClick={() => voice.cancel()} className="btn-ghost px-3 py-1.5 text-[13px]">Cancel</button>
              <button type="button" aria-label="Stop and send"
                onClick={async () => { const t = await voice.stop(); if (t) send(t, true); }}
                className="grid h-10 w-10 place-items-center rounded-xl bg-red-500 text-white shadow-[0_6px_16px_-6px_rgba(239,68,68,0.7)] transition hover:bg-red-600 active:scale-95">
                <Square size={14} fill="currentColor" />
              </button>
            </div>
          ) : (
          <textarea ref={inputRef} value={input} onChange={(e) => setInput(e.target.value)} rows={1} disabled={noModel}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } }}
            placeholder={noModel ? "Set up an AI model above to start chatting" : "Ask about your repos, docs, channels, email or calendar…"}
            className="max-h-40 flex-1 resize-none bg-transparent px-3 py-2.5 text-sm leading-relaxed text-ink outline-none placeholder:text-muted disabled:cursor-not-allowed" />)}
          {!voice.recording && (loading
            ? <button type="button" onClick={stop} className="btn-primary h-10 w-10 shrink-0 p-0" aria-label="Stop response" title="Stop response"><Square size={14} fill="currentColor" /></button>
            : <button className="btn-primary h-10 w-10 shrink-0 p-0" disabled={noModel || !input.trim()} aria-label="Send"><Send size={16} /></button>)}
        </div>
        {voice.error && (
          <div className="mx-auto mt-2 flex max-w-3xl items-start justify-between gap-2 rounded-xl bg-amber-50 px-3 py-2 text-[13px] text-amber-900 animate-fade-in">
            <span>{voice.error}</span><button type="button" onClick={() => voice.setError(null)} aria-label="Dismiss"><X size={13} /></button>
          </div>)}
        <p className="meta mx-auto mt-2 flex max-w-3xl flex-wrap items-center justify-center gap-x-3 gap-y-1 text-center">
          <span>Enter to send · Shift + Enter for a new line</span>
          <span className="inline-flex items-center gap-1"><Repeat size={11} /> Switches to the next available model if one runs out of credits</span>
        </p>
      </form>
    </div>
  );
}

/* ------------------------------------------------------------ model picker */
function ModelPicker({ providers, status, value, onChange }) {
  return (
    <div className="flex items-center gap-1 rounded-xl border border-line bg-canvas p-1">
      {Object.entries(MODEL_NAMES).filter(([p]) => providers.includes(p)).map(([p, name]) => {
        const st = status?.[p];
        const dot = !st ? "bg-line" : st.ok ? "bg-emerald-500" : "bg-red-400";
        return (
          <button key={p} type="button" onClick={() => onChange(p)} disabled={st && !st.ok}
            title={!st ? "Checking…" : st.ok ? `${name} is ready` : st.title}
            className={`inline-flex items-center gap-2 rounded-lg px-3 py-1.5 text-[13px] font-semibold transition disabled:cursor-not-allowed ${value === p && st?.ok !== false ? "bg-white text-brand shadow-sm" : "text-body hover:text-ink disabled:text-muted"}`}>
            <span className={`h-1.5 w-1.5 rounded-full ${dot}`} /> {name}
          </button>);
      })}
    </div>
  );
}

/* ------------------------------------------------------------- setup guide */
function ModelSetup({ status, onRecheck, checking }) {
  const items = Object.values(status || {});
  return (
    <div className="overflow-hidden rounded-3xl border border-line bg-white">
      <div className="relative border-b border-line px-6 py-6 sm:px-8">
        <div className="rings -right-16 -top-20 h-56 w-56" />
        <div className="relative flex items-start gap-4">
          <span className="grid h-11 w-11 shrink-0 place-items-center rounded-2xl bg-amber-50 text-amber-600"><KeyRound size={20} /></span>
          <div>
            <div className="text-[11px] font-bold uppercase tracking-[0.18em] text-amber-600">Setup needed</div>
            <h2 className="mt-1 text-xl font-extrabold tracking-tight">The assistant needs a working AI model</h2>
            <p className="mt-1 text-sm leading-relaxed text-body">
              {items.length
                ? "None of the AI models configured on the server can answer right now. Fixing any one of them is enough."
                : "No AI model is configured on the server yet. Add a Gemini, OpenAI or OpenRouter key to backend/.env."}
            </p>
          </div>
        </div>
      </div>
      {items.length > 0 && (
        <ul className="divide-y divide-line">
          {items.map((s) => (
            <li key={s.provider || s.name} className="flex flex-col gap-3 px-6 py-5 sm:flex-row sm:items-center sm:px-8">
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2 text-sm font-bold text-ink">
                  <span className="h-1.5 w-1.5 rounded-full bg-red-400" />{s.title}
                </div>
                <p className="mt-1 text-sm leading-relaxed text-body">{s.help}</p>
              </div>
              {s.link && (
                <a href={s.link} target="_blank" rel="noopener noreferrer" className="btn-ghost shrink-0 px-3 py-2 text-[13px]">
                  {s.link_label} <ExternalLink size={13} />
                </a>)}
            </li>))}
        </ul>)}
      <div className="flex flex-wrap items-center justify-between gap-3 bg-canvas px-6 py-4 sm:px-8">
        <p className="text-xs text-body">After updating <span className="font-mono text-ink">backend/.env</span>, restart the backend, then check again.</p>
        <button className="btn-primary px-3 py-2 text-[13px]" onClick={onRecheck} disabled={checking}>
          {checking ? <Loader2 className="animate-spin" size={14} /> : <RefreshCw size={14} />} Check again
        </button>
      </div>
    </div>
  );
}

/* ---------------------------------------------------------------- messages */
function Avatar({ user }) {
  return user
    ? <div className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-brand-100 text-brand"><User size={15} /></div>
    : <div className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-brand text-white"><Bot size={15} /></div>;
}

const STEP_STYLE = {
  ok: { Icon: CheckCircle2, cls: "border-line bg-white text-body", iconCls: "text-emerald-500" },
  awaiting_approval: { Icon: Clock, cls: "border-brand-100 bg-brand-50 text-brand", iconCls: "text-brand" },
  queued_for_approval: { Icon: Clock, cls: "border-brand-100 bg-brand-50 text-brand", iconCls: "text-brand" },
  not_connected: { Icon: AlertCircle, cls: "border-line bg-canvas text-muted", iconCls: "text-muted" },
  error: { Icon: AlertCircle, cls: "border-amber-200 bg-amber-50 text-amber-800", iconCls: "text-amber-600" },
};

function Message({ m, id, voice }) {
  if (m.role === "user") {
    return (
      <div className="animate-fade-up flex justify-end gap-3">
        <div className="max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-tr-md bg-brand px-4 py-2.5 text-sm text-white shadow-[0_8px_20px_-12px_rgba(91,91,240,0.8)]">{m.content}</div>
        <Avatar user />
      </div>);
  }
  if (m.error) {
    return (
      <div className="flex gap-3">
        <Avatar />
        <div className="min-w-0 flex-1 rounded-2xl rounded-tl-md border border-amber-200 bg-amber-50 px-4 py-3 text-sm">
          <div className="flex items-center gap-2 font-semibold text-amber-800"><AlertCircle size={15} />
            {m.error.code === "no_ai_model" ? "I couldn't reach an AI model to answer that." : m.error.message}
          </div>
          {m.error.problems?.length > 0 && (
            <ul className="mt-2 space-y-1 text-amber-900/80">
              {m.error.problems.map((p) => <li key={p.provider}>• {p.title}</li>)}
            </ul>)}
          {m.error.code === "no_ai_model" && <p className="mt-2 text-xs text-amber-800/80">See the setup steps above, then try again.</p>}
        </div>
      </div>);
  }

  const meta = m.meta || {};
  return (
    <div className="animate-fade-up flex gap-3">
      <Avatar />
      <div className="min-w-0 flex-1 space-y-2.5">
        {meta.trace?.length > 0 && (
          <div className="flex flex-wrap gap-1.5">
            {meta.trace.map((t, i) => {
              const st = STEP_STYLE[t.status] || STEP_STYLE.ok;
              const label = t.label || humanize(t.tool);
              const text = t.status === "awaiting_approval" || t.status === "queued_for_approval" ? `${label} · needs approval`
                : t.status === "not_connected" ? `${t.app || "App"} not connected` : label;
              return (
                <span key={i} title={t.message || ""} className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium ${st.cls}`}>
                  <st.Icon size={12} className={st.iconCls} /> {text}
                </span>);
            })}
          </div>)}
        <div className="prose-chat rounded-2xl rounded-tl-md border border-line bg-white px-5 py-4 text-sm leading-relaxed shadow-[0_1px_2px_rgba(29,33,51,0.04)]">
          <ReactMarkdown remarkPlugins={[remarkGfm]}
            components={{ a: (p) => <a {...p} target="_blank" rel="noreferrer" /> }}>{m.content || "_No answer was returned._"}</ReactMarkdown>
        </div>
        {meta.actions?.map((a) => <ActionCard key={a.id} action={a} />)}
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-muted">

          {voice?.configured && m.content && (
            <button type="button" onClick={() => voice.speak(id, m.content)}
              className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 font-semibold transition ${voice.speakingId === id ? "bg-brand text-white" : "bg-brand-50 text-brand hover:bg-brand-100"}`}>
              {voice.loadingId === id ? <LoaderIcon size={11} className="animate-spin" /> : voice.speakingId === id ? <Square size={9} fill="currentColor" /> : <Volume2 size={11} />}
              {voice.speakingId === id ? "Stop" : voice.loadingId === id ? "Preparing…" : "Listen"}
            </button>)}
          {meta.provider && <span>Answered by {meta.route || meta.provider_name || MODEL_NAMES[meta.provider] || meta.provider}</span>}
          {meta.fallback_note && (
            <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2 py-0.5 font-medium text-amber-800">
              <Repeat size={11} /> {meta.fallback_note}
            </span>)}
        </div>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------ action cards */
const FIELD_LABELS = {
  repo: "Repository", title: "Title", body: "Details", labels: "Labels", number: "Issue / PR", channel: "Channel",
  text: "Message", name: "Name", is_private: "Private channel", content: "Content",
  to: "To", cc: "Cc", subject: "Subject", start: "Starts", end: "Ends", attendees: "Invitees",
  add_meet: "Google Meet link", description: "Description",
};
const STATUS = {
  pending: ["Awaiting approval", "bg-amber-50 text-amber-700"],
  executed: ["Done", "bg-emerald-50 text-emerald-700"],
  rejected: ["Declined", "bg-canvas text-muted"],
  failed: ["Couldn't complete", "bg-red-50 text-red-700"],
};

function formatValue(v) {
  if (Array.isArray(v)) return v.join(", ") || "—";
  if (typeof v === "boolean") return v ? "Yes" : "No";
  if (v === null || v === undefined || v === "") return "—";
  return String(v);
}

export function ActionCard({ action, onDone }) {
  const [a, setA] = useState(action);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState(null);
  async function decide(d) {
    setBusy(true); setErr(null);
    try { const r = await api(`/api/actions/${a.id}/${d}`, { method: "POST" }); setA(r); onDone?.(r); }
    catch (e) { setErr(e.message); }
    setBusy(false);
  }
  const [statusText, statusCls] = STATUS[a.status] || [a.status, "bg-canvas text-muted"];
  const result = a.result || {};
  const failMsg = result.message || (result.error ? "The app rejected this request. Try reconnecting it from Overview." : null);
  return (
    <div className="rounded-2xl border border-brand-100 bg-white p-5 text-sm shadow-[0_8px_24px_-18px_rgba(91,91,240,0.6)]">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="text-[10px] font-bold uppercase tracking-[0.18em] text-brand">{a.app ? `${a.app} · ` : ""}Proposed action</div>
          <div className="mt-1 text-base font-bold text-ink">{a.label || humanize(a.tool)}</div>
        </div>
        <span className={`shrink-0 rounded-full px-2.5 py-1 text-xs font-semibold ${statusCls}`}>{statusText}</span>
      </div>
      <dl className="mt-4 grid gap-x-4 gap-y-2 rounded-xl border border-line bg-canvas p-4 sm:grid-cols-[120px_1fr]">
        {Object.entries(a.args || {}).map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="text-xs font-semibold text-muted">{FIELD_LABELS[k] || k}</dt>
            <dd className="whitespace-pre-wrap break-words text-[13px] text-ink">{formatValue(v)}</dd>
          </div>))}
      </dl>
      {a.status === "pending" && (
        <div className="mt-4 flex flex-wrap gap-2">
          <button className="btn-primary px-4 py-2" disabled={busy} onClick={() => decide("approve")}>
            {busy ? <Loader2 className="animate-spin" size={14} /> : <Check size={14} />} Approve & run
          </button>
          <button className="btn-ghost px-4 py-2" disabled={busy} onClick={() => decide("reject")}><X size={14} /> Decline</button>
        </div>)}
      {err && <p className="mt-3 text-xs text-red-700">{err}</p>}
      {a.status === "executed" && (
        <div className="mt-4 flex items-center justify-between gap-3 rounded-xl bg-emerald-50 px-4 py-3 text-[13px] text-emerald-800">
          <span className="inline-flex items-center gap-2"><CheckCircle2 size={15} /> Completed successfully.</span>
          {result.url && <a href={result.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-semibold underline">Open <ExternalLink size={12} /></a>}
        </div>)}
      {a.status === "failed" && failMsg && (
        <div className="mt-4 rounded-xl bg-red-50 px-4 py-3 text-[13px] text-red-800">{failMsg}</div>)}
    </div>
  );
}
