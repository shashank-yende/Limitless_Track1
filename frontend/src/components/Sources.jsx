import { useEffect, useState } from "react";
import { Loader2, Star, Search, ExternalLink, Hash, Link2, AlertCircle } from "lucide-react";
import { api } from "../api";
import { PROVIDERS } from "./Dashboard";
import { PageHeader } from "./ui";
import WhackiestPanel from "./Whackiest";

export default function Sources({ connections }) {
  const [tab, setTab] = useState("github");
  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-8 sm:px-8">
      <PageHeader eyebrow="Context collection" title="Browse your sources," accent="live."
        subtitle="Look at the same GitHub, Drive, Slack, Gmail and Calendar data the assistant works with, fetched through your Descope outbound apps." />
      <div className="inline-flex flex-wrap gap-1 rounded-2xl border border-line bg-white p-1">
        {PROVIDERS.map(({ id, name, Icon }) => (
          <button key={id} onClick={() => setTab(id)}
            className={`btn px-4 py-2 ${tab === id ? "bg-brand text-white shadow-[0_6px_16px_-8px_rgba(91,91,240,0.8)]" : "text-body hover:bg-canvas hover:text-ink"}`}>
            <Icon size={16} /> {name}
            {connections && !connections[id]?.connected && <span className={`h-1.5 w-1.5 rounded-full ${tab === id ? "bg-white" : "bg-amber-500"}`} title="Not connected" />}
          </button>))}
      </div>
      {tab === "github" && <GithubView />}
      {tab === "gdrive" && <DriveView />}
      {tab === "slack" && <SlackView />}
      {tab === "gmail" && <GmailView />}
      {tab === "gcalendar" && <CalendarView />}
    </div>
  );
}

function useLoad(fn, deps = []) {
  const [state, setState] = useState({ loading: true });
  useEffect(() => {
    let alive = true;
    setState({ loading: true });
    fn().then((data) => alive && setState({ data })).catch((e) => alive && setState({ error: e.message, code: e.code }));
    return () => { alive = false; };
  }, deps); // eslint-disable-line react-hooks/exhaustive-deps
  return state;
}

function Status({ s }) {
  if (s.loading) return <div className="flex items-center gap-2 py-6 text-sm text-muted"><Loader2 className="animate-spin" size={16} /> Loading…</div>;
  if (s.error) {
    const optional = s.code === "not_connected";
    return (
      <div className="card flex flex-col items-center py-12 text-center">
        <span className={`grid h-12 w-12 place-items-center rounded-2xl ${optional ? "bg-brand-50 text-brand" : "bg-amber-50 text-amber-600"}`}>
          {optional ? <Link2 size={20} /> : <AlertCircle size={20} />}
        </span>
        <h3 className="mt-4 text-lg font-bold">{optional ? "Not connected" : "Couldn't load this right now"}</h3>
        <p className="mt-1 max-w-md text-sm text-body">{optional ? `${s.error.replace(/ Connecting it is optional\.?$/, "")} It's optional — connect it from Overview whenever you need it.` : s.error}</p>
      </div>);
  }
  return null;
}

function GithubView() {
  const s = useLoad(() => api("/api/github/overview"));
  const [repo, setRepo] = useState(null);
  if (!s.data) return <Status s={s} />;
  return (
    <div className="grid gap-4 lg:grid-cols-[1fr_1.3fr]">
      <div className="card max-h-[75vh] space-y-2 overflow-y-auto">
        <div className="mb-2 flex items-center gap-3">
          {s.data.me.avatar_url && <img src={s.data.me.avatar_url} className="h-10 w-10 rounded-full" alt="" />}
          <div><div className="font-semibold">{s.data.me.name || s.data.me.login}</div><div className="text-xs text-muted">@{s.data.me.login}</div></div>
        </div>
        {s.data.repos.map((r) => (
          <button key={r.full_name} onClick={() => setRepo(r.full_name)}
            className={`block w-full rounded-xl p-3 text-left hover:bg-brand-50 ${repo === r.full_name ? "bg-brand-50" : ""}`}>
            <div className="flex items-center justify-between text-sm font-medium">{r.full_name}
              <span className="flex items-center gap-1 text-xs text-muted"><Star size={12} />{r.stars}</span></div>
            <div className="truncate text-xs text-muted">{r.description || "No description"}</div>
            <div className="mt-1 flex gap-2 text-xs">{r.language && <span className="chip">{r.language}</span>}{r.private && <span className="chip">private</span>}</div>
          </button>))}
      </div>
      <div className="card max-h-[75vh] overflow-y-auto">{repo ? <RepoDetail repo={repo} /> : <p className="text-muted">Select a repository</p>}</div>
    </div>
  );
}

function RepoDetail({ repo }) {
  const s = useLoad(() => api(`/api/github/repo?repo=${encodeURIComponent(repo)}`), [repo]);
  if (!s.data) return <Status s={s} />;
  const { repo: r, commits, issues } = s.data;
  return (
    <div className="space-y-4 text-sm">
      <div>
        <a href={r.url} target="_blank" rel="noreferrer" className="flex items-center gap-1 text-lg font-semibold">{r.full_name} <ExternalLink size={14} /></a>
        <p className="text-muted">{r.description}</p>
        <div className="mt-2 flex flex-wrap gap-1">{Object.keys(r.languages || {}).map((l) => <span key={l} className="chip">{l}</span>)}</div>
      </div>
      <div><h3 className="mb-1 font-semibold">Open issues & PRs ({issues.length})</h3>
        {issues.length === 0 && <p className="text-muted">None open.</p>}
        {issues.map((i) => <a key={i.number} href={i.url} target="_blank" rel="noreferrer" className="block py-1 text-body hover:text-brand">#{i.number} {i.is_pr ? "🔀" : "🐞"} {i.title}</a>)}
      </div>
      <div><h3 className="mb-1 font-semibold">Recent commits</h3>
        {commits.length === 0 && <p className="text-muted">No commits yet. This repository is empty.</p>}
        {commits.map((c) => <div key={c.sha} className="py-1 text-body"><span className="font-mono text-xs text-brand">{c.sha}</span> {c.message} <span className="text-xs text-muted">— {c.author}</span></div>)}
      </div>
      <WhackiestPanel repo={r.full_name} />
    </div>
  );
}

function DriveView() {
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const [file, setFile] = useState(null);
  const s = useLoad(() => api(`/api/gdrive/files${query ? `?q=${encodeURIComponent(query)}` : ""}`), [query]);
  return (
    <div className="grid gap-4 lg:grid-cols-[1fr_1.3fr]">
      <div className="card max-h-[75vh] space-y-2 overflow-y-auto">
        <form onSubmit={(e) => { e.preventDefault(); setQuery(q); }} className="flex gap-2">
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search Drive…" className="flex-1 rounded-xl border border-line bg-white px-3 py-2 text-sm outline-none" />
          <button className="btn-ghost"><Search size={14} /></button>
        </form>
        <Status s={s} />
        {s.data?.map((f) => (
          <button key={f.id} onClick={() => setFile(f.id)} className={`block w-full rounded-xl p-3 text-left text-sm hover:bg-brand-50 ${file === f.id ? "bg-brand-50" : ""}`}>
            <div className="truncate font-medium">{f.name}</div>
            <div className="text-xs text-muted">{f.mimeType.split(".").pop()} · {f.modified && new Date(f.modified).toLocaleDateString()}</div>
          </button>))}
      </div>
      <div className="card max-h-[75vh] overflow-y-auto">{file ? <FileDetail id={file} /> : <p className="text-muted">Select a file</p>}</div>
    </div>
  );
}

function FileDetail({ id }) {
  const s = useLoad(() => api(`/api/gdrive/file/${id}`), [id]);
  if (!s.data) return <Status s={s} />;
  return (
    <div className="space-y-2">
      <a href={s.data.url} target="_blank" rel="noreferrer" className="flex items-center gap-1 font-semibold">{s.data.name} <ExternalLink size={14} /></a>
      <pre className="whitespace-pre-wrap text-xs text-body">{s.data.content}</pre>
    </div>
  );
}

function SlackView() {
  const s = useLoad(() => api("/api/slack/channels"));
  const [ch, setCh] = useState(null);
  if (!s.data) return <Status s={s} />;
  return (
    <div className="grid gap-4 lg:grid-cols-[1fr_1.6fr]">
      <div className="card max-h-[75vh] space-y-1 overflow-y-auto">
        {s.data.map((c) => (
          <button key={c.id} onClick={() => setCh(c)} className={`flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-sm hover:bg-brand-50 ${ch?.id === c.id ? "bg-brand-50" : ""}`}>
            <Hash size={14} className="text-muted" /> <span className="flex-1">{c.name}</span>
            {!c.is_member && <span className="text-xs text-muted">not joined</span>}
          </button>))}
      </div>
      <div className="card max-h-[75vh] overflow-y-auto">{ch ? <ChannelDetail ch={ch} /> : <p className="text-muted">Select a channel</p>}</div>
    </div>
  );
}

function ChannelDetail({ ch }) {
  const s = useLoad(() => api(`/api/slack/channel/${ch.id}`), [ch.id]);
  if (!s.data) return <Status s={s} />;
  return (
    <div className="space-y-3 text-sm">
      <h3 className="font-semibold">#{ch.name}</h3>
      {s.data.length === 0 && <p className="text-muted">No messages.</p>}
      {[...s.data].reverse().map((m) => (
        <div key={m.ts}><span className="font-medium text-brand">{m.user}</span>
          <span className="ml-2 text-xs text-muted">{new Date(parseFloat(m.ts) * 1000).toLocaleString()}</span>
          <div className="whitespace-pre-wrap text-body">{m.text}</div></div>))}
    </div>
  );
}

/* ------------------------------------------------------------------ Gmail */
function senderName(from = "") {
  const m = from.match(/^"?([^"<]+?)"?\s*</);
  return (m ? m[1] : from).trim() || "Unknown sender";
}

function GmailView() {
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const [msg, setMsg] = useState(null);
  const s = useLoad(() => api(`/api/gmail/messages${query ? `?q=${encodeURIComponent(query)}` : ""}`), [query]);
  return (
    <div className="grid gap-4 lg:grid-cols-[1fr_1.3fr]">
      <div className="card max-h-[75vh] space-y-2 overflow-y-auto">
        <form onSubmit={(e) => { e.preventDefault(); setQuery(q); }} className="flex gap-2">
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search mail, e.g. is:unread from:alice" className="field flex-1" />
          <button className="btn-ghost px-3"><Search size={14} /></button>
        </form>
        <Status s={s} />
        {s.data?.length === 0 && <p className="py-6 text-center text-sm text-muted">No emails match.</p>}
        {s.data?.map((m) => (
          <button key={m.id} onClick={() => setMsg(m.id)}
            className={`block w-full rounded-xl p-3 text-left text-sm hover:bg-brand-50 ${msg === m.id ? "bg-brand-50" : ""}`}>
            <div className="flex items-center gap-2">
              {m.unread && <span className="h-2 w-2 shrink-0 rounded-full bg-brand" title="Unread" />}
              <span className={`flex-1 truncate ${m.unread ? "font-bold text-ink" : "font-medium text-ink"}`}>{senderName(m.from)}</span>
              <span className="shrink-0 text-xs text-muted">{m.date ? new Date(m.date).toLocaleDateString() : ""}</span>
            </div>
            <div className={`truncate ${m.unread ? "font-semibold text-ink" : "text-body"}`}>{m.subject}</div>
            <div className="truncate text-xs text-muted">{m.snippet}</div>
          </button>))}
      </div>
      <div className="card max-h-[75vh] overflow-y-auto">{msg ? <EmailDetail id={msg} /> : <p className="text-muted">Select an email</p>}</div>
    </div>
  );
}

function EmailDetail({ id }) {
  const s = useLoad(() => api(`/api/gmail/message/${id}`), [id]);
  if (!s.data) return <Status s={s} />;
  const m = s.data;
  return (
    <div className="space-y-3">
      <a href={m.url} target="_blank" rel="noreferrer" className="flex items-start gap-1 text-lg font-bold text-ink hover:text-brand">{m.subject} <ExternalLink size={14} className="mt-1.5 shrink-0" /></a>
      <div className="rounded-xl border border-line bg-canvas p-3 text-xs text-body">
        <div><span className="font-semibold text-ink">From</span> {m.from}</div>
        <div><span className="font-semibold text-ink">To</span> {m.to}</div>
        <div><span className="font-semibold text-ink">Date</span> {m.date}</div>
      </div>
      <pre className="whitespace-pre-wrap font-sans text-sm leading-relaxed text-body">{m.body || m.snippet}</pre>
    </div>
  );
}

/* --------------------------------------------------------------- Calendar */
function CalendarView() {
  const [days, setDays] = useState(14);
  const s = useLoad(() => api(`/api/calendar/events?days=${days}`), [days]);
  const groups = {};
  for (const e of s.data || []) {
    const d = new Date(e.all_day ? `${e.start}T00:00:00` : e.start);
    const key = d.toDateString();
    (groups[key] ||= { date: d, items: [] }).items.push(e);
  }
  const time = (v) => new Date(v).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm font-semibold text-body">Show the next</span>
        {[7, 14, 30].map((d) => (
          <button key={d} onClick={() => setDays(d)} className={`btn px-3 py-1.5 ${days === d ? "bg-brand text-white" : "border border-line bg-white text-body hover:bg-canvas"}`}>{d} days</button>))}
      </div>
      <Status s={s} />
      {s.data && s.data.length === 0 && <div className="card py-10 text-center text-sm text-muted">Nothing scheduled in the next {days} days.</div>}
      {Object.values(groups).map(({ date, items }) => (
        <div key={date.toDateString()} className="card">
          <div className="eyebrow"><span className="eyebrow-dot" />{date.toLocaleDateString(undefined, { weekday: "long", month: "short", day: "numeric" })}</div>
          <div className="mt-3 divide-y divide-line">
            {items.map((e) => (
              <div key={e.id} className="flex flex-col gap-1 py-3 sm:flex-row sm:items-start sm:gap-4">
                <div className="w-32 shrink-0 text-sm font-semibold text-brand">{e.all_day ? "All day" : `${time(e.start)} – ${time(e.end)}`}</div>
                <div className="min-w-0 flex-1">
                  <a href={e.url} target="_blank" rel="noreferrer" className="font-semibold text-ink hover:text-brand">{e.title}</a>
                  <div className="mt-0.5 flex flex-wrap gap-x-3 gap-y-1 text-xs text-muted">
                    {e.location && <span>{e.location}</span>}
                    {e.attendees?.length > 0 && <span>{e.attendees.length} invitee{e.attendees.length > 1 ? "s" : ""}</span>}
                    {e.meet_link && <a href={e.meet_link} target="_blank" rel="noreferrer" className="font-semibold text-brand">Join Google Meet</a>}
                  </div>
                </div>
              </div>))}
          </div>
        </div>))}
    </div>
  );
}
