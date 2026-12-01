import { useEffect, useRef, useState } from "react";
import { StreamChat } from "stream-chat";
import {
  Hash, FolderKanban, Send, Paperclip, Loader2, Download, FileText, AlertCircle, MessagesSquare, ArrowRight, PanelRight, X,
} from "lucide-react";
import { api, apiDownload, apiUpload, formatBytes } from "../api";
import { Avatar } from "./Workspaces";
import { FileRow } from "./Projects";

const ACCEPT = ".pdf,.doc,.docx,.xls,.xlsx,.ppt,.pptx,.png,.jpg,.jpeg,.txt,.zip";
const MAX_BYTES = 25 * 1024 * 1024;

function Attachment({ a, uploader }) {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState(null);
  const id = a.sahakarya_file_id;
  return (
    <div className="mt-1.5 flex max-w-sm items-center gap-3 rounded-xl border border-line bg-white px-3 py-2.5">
      <span className="grid h-10 w-10 shrink-0 place-items-center rounded-lg bg-brand-50 text-[10px] font-extrabold uppercase text-brand">{(a.title || "").split(".").pop().slice(0, 4)}</span>
      <div className="min-w-0 flex-1">
        <div className="truncate text-sm font-semibold text-ink">{a.title}</div>
        <div className="meta truncate">{formatBytes(a.file_size)} · shared by {uploader}</div>
        {err && <div className="text-xs text-red-700">{err}</div>}
      </div>
      {id && (
        <button className="btn-ghost px-2.5 py-1.5" title="Download" disabled={busy}
          onClick={async () => { setBusy(true); setErr(null); try { await apiDownload(`/api/files/${id}`, a.title); } catch (e) { setErr(e.message); } setBusy(false); }}>
          {busy ? <Loader2 size={14} className="animate-spin" /> : <Download size={14} />}
        </button>)}
    </div>
  );
}

function sameGroup(a, b) {
  return a && b && a.user?.id === b.user?.id && new Date(b.created_at) - new Date(a.created_at) < 5 * 60 * 1000;
}

export default function Messages({ workspace, nav, goTo, me }) {
  const [channels, setChannels] = useState(null);
  const [configured, setConfigured] = useState(true);
  const [warning, setWarning] = useState(null);
  const [client, setClient] = useState(null);
  const [connErr, setConnErr] = useState(null);
  const [activeId, setActiveId] = useState(nav?.channelId || null);
  const [messages, setMessages] = useState([]);
  const [loadingMsgs, setLoadingMsgs] = useState(false);
  const [hasMore, setHasMore] = useState(false);
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [uploading, setUploading] = useState(null);
  const [notice, setNotice] = useState(null);
  const [files, setFiles] = useState([]);
  const [showFiles, setShowFiles] = useState(false);
  const channelRef = useRef(null);
  const endRef = useRef(null);
  const fileRef = useRef(null);
  const wsId = workspace?.id;

  // channels for the active workspace (the backend re-syncs Stream membership here)
  useEffect(() => {
    if (!wsId) return;
    setChannels(null);
    api(`/api/messages/channels?workspace_id=${wsId}`).then((r) => {
      setChannels(r.channels); setConfigured(r.configured); setWarning(r.warning);
      setActiveId((cur) => (r.channels.some((c) => c.id === cur) ? cur : nav?.channelId && r.channels.some((c) => c.id === nav.channelId) ? nav.channelId : r.channels[0]?.id));
    }).catch((e) => setConnErr(e.message));
  }, [wsId]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (nav?.channelId) setActiveId(nav.channelId); }, [nav]);

  // connect to Stream once (token issued by the backend; the secret never reaches the browser)
  useEffect(() => {
    if (!configured) return undefined;
    let c, cancelled = false;
    (async () => {
      try {
        const t = await api("/api/stream/token", { method: "POST" });
        c = new StreamChat(t.api_key);
        await c.connectUser({ id: t.user.id, name: t.user.name }, t.token);
        if (!cancelled) { setClient(c); setConnErr(null); }
      } catch (e) {
        if (e.code === "chat_not_configured") setConfigured(false);
        else setConnErr(e.message || "Couldn't connect to chat.");
      }
    })();
    return () => { cancelled = true; if (c) c.disconnectUser(); };
  }, [configured]);

  const active = channels?.find((c) => c.id === activeId);

  // files of the active channel
  const loadFiles = () => {
    if (!active) return;
    const q = `workspace_id=${active.workspace_id}${active.project_id ? `&project_id=${active.project_id}` : ""}`;
    api(`/api/files?${q}`).then(setFiles).catch(() => setFiles([]));
  };
  useEffect(() => { setFiles([]); loadFiles(); }, [activeId, channels]); // eslint-disable-line react-hooks/exhaustive-deps

  // watch the active channel in real time
  useEffect(() => {
    if (!client || !active) return undefined;
    let ch, handler;
    setLoadingMsgs(true); setMessages([]);
    (async () => {
      try {
        ch = client.channel("messaging", active.id);
        const state = await ch.watch({ messages: { limit: 40 } });
        channelRef.current = ch;
        setMessages([...ch.state.messages]);
        setHasMore((state.messages || []).length >= 40);
        handler = (ev) => {
          setMessages([...ch.state.messages]);
          if (ev.type === "message.new" && ev.message?.attachments?.some((a) => a.sahakarya_file_id)) loadFiles();
        };
        ch.on("message.new", handler); ch.on("message.updated", handler); ch.on("message.deleted", handler);
        await ch.markRead();
      } catch (e) {
        setNotice({ kind: "error", text: "Couldn't open this channel. Try again in a moment." });
        console.error(e);
      }
      setLoadingMsgs(false);
    })();
    return () => { if (ch && handler) { ch.off("message.new", handler); ch.off("message.updated", handler); ch.off("message.deleted", handler); } };
  }, [client, active?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => { endRef.current?.scrollIntoView({ behavior: "smooth" }); }, [messages.length]);

  async function loadEarlier() {
    const ch = channelRef.current;
    if (!ch || !messages.length) return;
    const res = await ch.query({ messages: { limit: 30, id_lt: messages[0].id } });
    setMessages([...ch.state.messages]);
    setHasMore((res.messages || []).length >= 30);
  }

  async function send(e) {
    e?.preventDefault();
    const body = text.trim();
    if (!body || !channelRef.current) return;
    setSending(true);
    try { await channelRef.current.sendMessage({ text: body }); setText(""); }
    catch { setNotice({ kind: "error", text: "Your message wasn't sent. Check your connection and try again." }); }
    setSending(false);
  }

  async function upload(file) {
    if (!file || !active) return;
    if (file.size > MAX_BYTES) { setNotice({ kind: "error", text: "Files can be up to 25 MB." }); return; }
    setUploading(file.name); setNotice(null);
    const fd = new FormData();
    fd.append("file", file);
    fd.append("workspace_id", active.workspace_id);
    if (active.project_id) fd.append("project_id", active.project_id);
    fd.append("message", text.trim());
    try {
      const r = await apiUpload("/api/files", fd);
      setText("");
      if (r.chat_warning) setNotice({ kind: "warn", text: r.chat_warning });
      loadFiles();
    } catch (e) { setNotice({ kind: "error", text: e.message }); }
    setUploading(null);
    if (fileRef.current) fileRef.current.value = "";
  }

  if (!wsId) {
    return (
      <div className="mx-auto max-w-6xl px-4 py-8 sm:px-8">
        <div className="card flex flex-col items-center py-16 text-center">
          <MessagesSquare size={36} className="text-line" />
          <h2 className="mt-4 text-xl font-extrabold">No workspace selected</h2>
          <p className="mt-1 text-sm text-body">Messages happen inside a workspace and its projects.</p>
          <button className="btn-primary mt-4" onClick={() => goTo("workspaces")}>Go to Workspaces <ArrowRight size={15} /></button>
        </div>
      </div>);
  }

  const wsChannels = (channels || []).filter((c) => c.kind === "workspace");
  const pjChannels = (channels || []).filter((c) => c.kind === "project");
  const chanBtn = (c, Icon) => (
    <button key={c.id} onClick={() => { setActiveId(c.id); setNotice(null); }}
      className={`flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-[13px] ${c.id === activeId ? "bg-brand-50 font-bold text-brand" : "text-body hover:bg-canvas hover:text-ink"}`}>
      <Icon size={14} className="shrink-0" /> <span className="truncate">{c.name}</span>
    </button>);

  return (
    <div className="flex h-full min-h-0 bg-canvas">
      {/* channel list */}
      <aside className="hidden w-60 shrink-0 flex-col border-r border-line bg-white p-3 md:flex">
        <div className="px-2 pb-3 pt-1">
          <div className="eyebrow"><span className="eyebrow-dot" />Messages</div>
          <div className="mt-1 truncate text-[15px] font-extrabold">{workspace.name}</div>
        </div>
        <div className="px-2 pb-1 text-[10px] font-bold uppercase tracking-[0.18em] text-muted">Workspace</div>
        {wsChannels.map((c) => chanBtn(c, Hash))}
        <div className="px-2 pb-1 pt-4 text-[10px] font-bold uppercase tracking-[0.18em] text-muted">Projects</div>
        {channels && pjChannels.length === 0 && <p className="px-3 text-xs text-muted">No project channels yet.</p>}
        {pjChannels.map((c) => chanBtn(c, FolderKanban))}
      </aside>

      {/* conversation */}
      <section className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center gap-3 border-b border-line bg-white px-4 py-3 sm:px-6">
          <select className="field py-1.5 text-[13px] md:hidden" value={activeId || ""} onChange={(e) => setActiveId(e.target.value)}>
            {(channels || []).map((c) => <option key={c.id} value={c.id}>{c.kind === "workspace" ? "# " : ""}{c.name}</option>)}
          </select>
          <div className="hidden min-w-0 flex-1 md:block">
            <div className="text-[10px] font-bold uppercase tracking-[0.18em] text-muted">{active?.kind === "project" ? "Project channel" : "Workspace channel"}</div>
            <h1 className="flex items-center gap-1.5 truncate text-[15px] font-extrabold">{active?.kind === "project" ? <FolderKanban size={14} /> : <Hash size={14} />}{active?.name || "…"}</h1>
          </div>
          <button className="btn-ghost ml-auto px-3 py-2 text-[13px]" onClick={() => setShowFiles((s) => !s)}><PanelRight size={15} /> Files ({files.length})</button>
        </header>

        <div className="min-h-0 flex-1 overflow-y-auto">
          <div className="mx-auto w-full max-w-3xl px-4 py-6 sm:px-6">
            {!configured && (
              <div className="card border-amber-200">
                <div className="flex items-start gap-3">
                  <AlertCircle size={20} className="mt-0.5 shrink-0 text-amber-600" />
                  <div className="text-sm text-body">
                    <div className="font-bold text-ink">Real-time chat needs Stream API keys</div>
                    <p className="mt-1">Add <code className="rounded bg-canvas px-1">STREAM_API_KEY</code> and <code className="rounded bg-canvas px-1">STREAM_API_SECRET</code> from your Stream dashboard to <code className="rounded bg-canvas px-1">backend/.env</code>, then restart the backend. File sharing below already works.</p>
                  </div>
                </div>
              </div>)}
            {connErr && <p className="rounded-xl bg-red-50 px-4 py-2.5 text-sm text-red-800">{connErr}</p>}
            {warning && <p className="mb-3 rounded-xl bg-amber-50 px-4 py-2.5 text-sm text-amber-900">{warning}</p>}
            {configured && !client && !connErr && <div className="flex items-center justify-center gap-2 py-10 text-sm text-muted"><Loader2 size={15} className="animate-spin" /> Connecting to chat…</div>}
            {client && loadingMsgs && <div className="flex items-center justify-center gap-2 py-10 text-sm text-muted"><Loader2 size={15} className="animate-spin" /> Loading messages…</div>}
            {client && !loadingMsgs && (
              <>
                {hasMore && <div className="mb-4 text-center"><button className="btn-ghost px-3 py-1.5 text-[13px]" onClick={loadEarlier}>Load earlier messages</button></div>}
                {messages.length === 0 && (
                  <div className="py-14 text-center">
                    <MessagesSquare size={34} className="mx-auto text-line" />
                    <p className="mt-3 text-sm text-body">No messages in {active?.kind === "project" ? active.name : "General"} yet. Say hello 👋</p>
                  </div>)}
                <div className="space-y-0.5">
                  {messages.filter((m) => m.type !== "deleted").map((m, i, arr) => {
                    const grouped = sameGroup(arr[i - 1], m);
                    const mine = m.user?.id === me?.id;
                    return (
                      <div key={m.id} className={`animate-fade-in flex gap-3 ${grouped ? "" : "mt-4"}`}>
                        <div className="w-8 shrink-0">{!grouped && <Avatar name={m.user?.name || m.user?.id || "?"} />}</div>
                        <div className="min-w-0 flex-1">
                          {!grouped && (
                            <div className="flex items-baseline gap-2">
                              <span className={`text-sm font-bold ${mine ? "text-brand" : "text-ink"}`}>{m.user?.name || m.user?.id}{mine ? " (you)" : ""}</span>
                              <span className="meta">{new Date(m.created_at).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" })}</span>
                            </div>)}
                          {m.text && <div className="whitespace-pre-wrap break-words text-sm leading-relaxed text-ink">{m.text}</div>}
                          {(m.attachments || []).map((a, k) => <Attachment key={k} a={a} uploader={m.user?.name || "someone"} />)}
                        </div>
                      </div>);
                  })}
                </div>
              </>)}
            <div ref={endRef} />
          </div>
        </div>

        {/* composer */}
        <form onSubmit={send} className="border-t border-line bg-white px-4 pb-4 pt-3">
          {notice && (
            <div className={`mx-auto mb-2 flex max-w-3xl items-start justify-between gap-2 rounded-xl px-3 py-2 text-[13px] ${notice.kind === "error" ? "bg-red-50 text-red-800" : "bg-amber-50 text-amber-900"}`}>
              <span>{notice.text}</span><button type="button" onClick={() => setNotice(null)} aria-label="Dismiss"><X size={13} /></button>
            </div>)}
          <div className="mx-auto flex max-w-3xl items-end gap-2 rounded-2xl border border-line bg-white p-2 shadow-[0_8px_24px_-16px_rgba(29,33,51,0.25)] focus-within:border-brand focus-within:ring-4 focus-within:ring-brand-50">
            <input ref={fileRef} type="file" accept={ACCEPT} className="hidden" onChange={(e) => upload(e.target.files?.[0])} />
            <button type="button" className="grid h-10 w-10 shrink-0 place-items-center rounded-xl text-muted hover:bg-canvas hover:text-brand disabled:opacity-50"
              title="Share a file (PDF, Office, PNG/JPG, TXT, ZIP · up to 25 MB)" disabled={!active || !!uploading} onClick={() => fileRef.current?.click()}>
              {uploading ? <Loader2 size={17} className="animate-spin" /> : <Paperclip size={17} />}
            </button>
            <textarea rows={1} value={text} onChange={(e) => setText(e.target.value)} disabled={!client}
              onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } }}
              placeholder={uploading ? `Uploading ${uploading}…` : client ? `Message ${active?.kind === "project" ? active.name : "# General"}` : "Chat connects once Stream keys are set"}
              className="max-h-36 flex-1 resize-none bg-transparent px-2 py-2.5 text-sm text-ink outline-none placeholder:text-muted disabled:cursor-not-allowed" />
            <button className="btn-primary h-10 w-10 shrink-0 p-0" disabled={!client || sending || !text.trim()} aria-label="Send"><Send size={16} /></button>
          </div>
          <p className="meta mx-auto mt-1.5 max-w-3xl text-center">Files are private to this {active?.kind === "project" ? "project's members" : "workspace's members"} · Enter to send</p>
        </form>
      </section>

      {/* files panel */}
      {showFiles && (
        <aside className="flex w-80 shrink-0 flex-col border-l border-line bg-white">
          <div className="flex items-center justify-between border-b border-line px-4 py-3">
            <div className="flex items-center gap-2 font-bold"><FileText size={16} className="text-brand" /> Shared files</div>
            <button onClick={() => setShowFiles(false)} aria-label="Close files"><X size={16} /></button>
          </div>
          <div className="min-h-0 flex-1 space-y-2 overflow-y-auto p-3">
            {files.length === 0 && <p className="px-1 text-sm text-muted">No files shared here yet. Use the paperclip to share one.</p>}
            {files.map((f) => <FileRow key={f.id} f={f} />)}
          </div>
        </aside>)}
    </div>
  );
}
