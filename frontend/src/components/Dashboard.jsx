import { useEffect, useState } from "react";
import { useDescope } from "@descope/react-sdk";
import { Github, HardDrive, Slack, Mail, CalendarDays, RefreshCw, Unplug, Database, Loader2, Link2, CheckCircle2, ArrowRight, ExternalLink } from "lucide-react";
import { api, OUTBOUND } from "../api";
import { PageHeader } from "./ui";

export const PROVIDERS = [
  { id: "github", name: "GitHub", appUrl: "https://github.com", desc: "Repos, commits, issues, PRs, notifications", Icon: Github, color: "text-ink" },
  { id: "gdrive", name: "Google Drive", appUrl: "https://drive.google.com", desc: "Docs, sheets, slides & files", Icon: HardDrive, color: "text-emerald-600" },
  { id: "slack", name: "Slack", appUrl: "https://app.slack.com/client/", desc: "Channels, conversations & messaging", Icon: Slack, color: "text-fuchsia-600" },
  { id: "gmail", name: "Gmail", appUrl: "https://mail.google.com", desc: "Inbox, threads, drafts & sending email", Icon: Mail, color: "text-red-500" },
  { id: "gcalendar", name: "Google Calendar", appUrl: "https://calendar.google.com", desc: "Upcoming events, meetings & Meet links", Icon: CalendarDays, color: "text-sky-600" },
];

const STAGES = [
  ["Input", "Requests and team activity enter here."],
  ["Context", "Connectors and vector search gather what matters."],
  ["Intelligence", "Gemini or OpenAI reasons over intent."],
  ["Action", "Tools run; writes wait for your approval."],
  ["Feedback", "Results return to you and your tools."],
];

export default function Dashboard({ connections, refreshConnections, me, goTo }) {
  const sdk = useDescope();
  const [stats, setStats] = useState(null);
  const [syncing, setSyncing] = useState(false);
  const [syncReport, setSyncReport] = useState(null);
  const [activity, setActivity] = useState([]);
  const [busy, setBusy] = useState(null);
  const [notice, setNotice] = useState(null);
  const [confirmOff, setConfirmOff] = useState(null);

  const load = () => {
    api("/api/context/stats").then(setStats).catch(console.error);
    api("/api/activity").then(setActivity).catch(console.error);
  };
  useEffect(load, []);
  useEffect(() => {
    // Refresh when the user comes back to this tab, or when the callback tab signals completion.
    const onStorage = (e) => { if (e.key === "sk_outbound_return") refreshConnections(); };
    window.addEventListener("focus", refreshConnections);
    window.addEventListener("storage", onStorage);
    return () => {
      window.removeEventListener("focus", refreshConnections);
      window.removeEventListener("storage", onStorage);
    };
  }, [refreshConnections]);

  // While a connect tab is open, poll status so the card flips to "connected" on its own.
  function pollConnections() {
    let n = 0;
    const id = setInterval(() => { refreshConnections(); if (++n >= 20) clearInterval(id); }, 4000);
  }

  async function disconnect(provider) {
    setBusy(provider);
    try { await api(`/api/connections/${provider}/disconnect`, { method: "POST" }); await refreshConnections(); }
    catch (e) { setNotice(e.message); }
    setBusy(null); setConfirmOff(null);
  }

  async function connect(provider) {
    const authWindow = window.open("about:blank", "_blank");
    if (!authWindow) {
      setNotice("Your browser blocked the sign-in window. Allow pop-ups for this site and try again.");
      return;
    }
    authWindow.opener = null;
    setBusy(provider);
    try {
      const appId = OUTBOUND[provider];
      const redirect = new URL("/outbound-callback.html", window.location.origin).href;
      const res = await sdk.outbound.connect(appId, { redirectUrl: redirect, redirectURL: redirect });
      if (res?.data?.url) { authWindow.location.href = res.data.url; pollConnections(); }
      else throw new Error(res?.error?.errorDescription || "No authorization URL returned");
    } catch (e) {
      authWindow.close();
      setNotice(`Couldn't start connecting ${PROVIDERS.find((x) => x.id === provider)?.name}. Please try again in a moment.`);
    } finally {
      setBusy(null);
    }
  }

  async function sync() {
    setSyncing(true);
    try { setSyncReport(await api("/api/context/sync", { method: "POST", body: {} })); load(); }
    catch (e) { setNotice(e.message); }
    setSyncing(false);
  }

  const connectedCount = connections ? Object.values(connections).filter((c) => c.connected).length : 0;
  const firstName = (me?.name || "").split(" ")[0];

  return (
    <div className="mx-auto max-w-6xl space-y-8 px-4 py-8 sm:px-8">
      <PageHeader eyebrow="Workspace overview" title={firstName ? `Welcome back, ${firstName}.` : "Welcome back."}
        accent="Let's get to work." subtitle="Connect your tools, sync shared context, then ask the assistant anything about your projects.">
        <button className="btn-primary" onClick={() => goTo("chat")}>Open AI Assistant <ArrowRight size={16} /></button>
      </PageHeader>

      {notice && (
        <div className="flex items-start justify-between gap-3 rounded-2xl border border-amber-200 bg-amber-50 px-5 py-3 text-sm text-amber-900">
          <span>{notice}</span>
          <button className="text-amber-700 hover:text-amber-900" onClick={() => setNotice(null)} aria-label="Dismiss">✕</button>
        </div>)}

      {/* pipeline */}
      <section className="stagger grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-5">
        {STAGES.map(([t, d], i) => (
          <div key={t} className={`rounded-2xl border p-4 ${i === 3 ? "border-brand bg-brand text-white shadow-[0_10px_24px_-12px_rgba(91,91,240,0.7)]" : "border-line bg-white"}`}>
            <div className={`text-[10px] font-bold uppercase tracking-[0.18em] ${i === 3 ? "text-white/80" : "text-brand"}`}>{String(i + 1).padStart(2, "0")} · {t}</div>
            <div className={`mt-2 text-xs leading-relaxed ${i === 3 ? "text-white/90" : "text-body"}`}>{d}</div>
          </div>))}
      </section>

      {/* outbound apps */}
      <section>
        <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
          <div>
            <div className="eyebrow"><span className="eyebrow-dot" />Outbound apps</div>
            <h2 className="mt-2 text-2xl font-extrabold tracking-tight">Connected tools {connectedCount > 0 && <span className="text-brand">· {connectedCount} active</span>}</h2>
            <p className="mt-1 max-w-2xl text-sm text-body">Connect only the tools you use. Every app is optional, and the assistant works with whichever ones are connected. Sign-in opens in a new tab.</p>
          </div>
          <button className="btn-ghost" onClick={refreshConnections}><RefreshCw size={14} /> Refresh status</button>
        </div>
        <div className="stagger grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {PROVIDERS.map(({ id, name, appUrl, desc, Icon }) => {
            const c = connections?.[id];
            return (
              <div key={id} className="card card-hover flex flex-col">
                <div className="flex items-start justify-between">
                  <span className="grid h-12 w-12 place-items-center rounded-2xl border border-line bg-canvas text-ink"><Icon size={22} /></span>
                  <StatusBadge c={c} loading={!connections} />
                </div>
                <h3 className="mt-5 text-lg font-bold">{name}</h3>
                <p className="mt-1 text-sm leading-relaxed text-body">{desc}</p>
                {c?.connected && c.account?.value ? (
                  <div className="meta mt-2 truncate" title={c.account.name || c.account.value}>
                    {c.account.label} · <span className="font-mono text-ink">{c.account.value}</span>
                  </div>
                ) : c?.connected ? (
                  <div className="meta mt-2">Connected via Descope</div>
                ) : (
                  <div className="meta mt-2">Not connected · optional</div>)}
                {c?.state === "needs_update" && (
                  <p className="mt-2 text-xs leading-relaxed text-amber-700">New permissions are available. Disconnect and connect again to grant them.</p>)}
                {c && !c.connected && c.state && c.state !== "not_connected" && (
                  <p className="mt-2 text-xs leading-relaxed text-amber-700">{c.detail}</p>)}
                <div className="mt-auto flex gap-2 pt-5">
                  {confirmOff === id ? (
                    <div className="flex flex-1 flex-col gap-2 rounded-xl border border-red-200 bg-red-50 p-3 text-xs text-red-900 animate-fade-in">
                      <span>Disconnect {name}? The assistant stops using it until you connect again.</span>
                      <div className="flex gap-2">
                        <button className="flex-1 rounded-lg bg-red-600 px-3 py-1.5 font-semibold text-white transition hover:bg-red-700 disabled:opacity-60"
                          disabled={busy === id} onClick={() => disconnect(id)}>
                          {busy === id ? "Disconnecting…" : "Disconnect"}
                        </button>
                        <button className="flex-1 rounded-lg border border-red-200 bg-white px-3 py-1.5 font-semibold" onClick={() => setConfirmOff(null)}>Cancel</button>
                      </div>
                    </div>
                  ) : c?.connected ? (
                    <button className="btn-ghost flex-1 hover:border-red-200 hover:bg-red-50 hover:text-red-700"
                      onClick={() => setConfirmOff(id)}><Unplug size={14} /> Disconnect</button>
                  ) : (
                    <button className="btn-primary flex-1" disabled={!connections || busy === id} onClick={() => connect(id)}>
                      {busy === id ? <Loader2 className="animate-spin" size={14} /> : <Link2 size={14} />} {`Connect ${name}`}
                    </button>)}
                  <a className="btn-ghost px-3" href={appUrl} target="_blank" rel="noopener noreferrer" title={`Open ${name}`}><ExternalLink size={15} /></a>
                </div>
              </div>);
          })}
        </div>
      </section>

      {/* context + activity */}
      <section className="grid gap-4 xl:grid-cols-[1.4fr_1fr]">
        <div className="card">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <div className="eyebrow"><Database size={12} />Context engine</div>
              <h2 className="mt-2 text-xl font-extrabold tracking-tight">Shared project knowledge</h2>
            </div>
            <button className="btn-orange" disabled={syncing || !connectedCount} onClick={sync}>
              {syncing ? <Loader2 className="animate-spin" size={14} /> : <RefreshCw size={14} />} {syncing ? "Syncing…" : "Sync context"}
            </button>
          </div>
          <div className="mt-5 grid grid-cols-3 gap-3 md:grid-cols-6">
            <Stat label="Total items" value={stats?.total ?? "–"} highlight />
            <Stat label="GitHub" value={stats?.by_source?.github ?? 0} />
            <Stat label="Drive" value={stats?.by_source?.gdrive ?? 0} />
            <Stat label="Slack" value={stats?.by_source?.slack ?? 0} />
            <Stat label="Gmail" value={stats?.by_source?.gmail ?? 0} />
            <Stat label="Calendar" value={stats?.by_source?.gcalendar ?? 0} />
          </div>
          {!connectedCount && connections && <p className="mt-4 text-sm text-body">Connect at least one tool above to build shared context.</p>}
          <div className="meta mt-4 flex flex-wrap gap-x-4 gap-y-1">
            <span>Search · {(stats?.embedding || []).map((e) => e === "hash" ? "keyword vectors" : e.split(":")[0] === "gemini" ? "Gemini embeddings" : "OpenAI embeddings").join(", ") || "—"}</span>
            <span>Last sync · {stats?.last_sync ? new Date(stats.last_sync).toLocaleString() : "never"}</span>
          </div>
          {syncReport && (
            <div className="mt-4 space-y-1.5 rounded-xl border border-line bg-canvas p-3 text-xs">
              {Object.entries(syncReport).map(([k, v]) => (
                <div key={k} className="flex gap-2">
                  <span className={`mt-1 h-1.5 w-1.5 shrink-0 rounded-full ${v.status === "ok" ? "bg-emerald-500" : v.status === "skipped" ? "bg-line" : "bg-amber-500"}`} />
                  <span className="text-body">{v.message || (v.status === "ok" ? `Indexed ${v.chunks} items.` : "Skipped.")}</span>
                </div>))}
            </div>)}
        </div>
        <div className="card">
          <div className="eyebrow"><span className="eyebrow-dot" />Feedback</div>
          <h2 className="mt-2 text-xl font-extrabold tracking-tight">Recent activity</h2>
          <ul className="mt-4 max-h-64 space-y-3 overflow-y-auto">
            {activity.length === 0 && <li className="text-sm text-muted">No activity yet. Sync context or chat with the assistant.</li>}
            {activity.map((a) => (
              <li key={a.id} className="flex gap-3 text-sm">
                <span className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-brand ring-4 ring-brand-50" />
                <div className="min-w-0 flex-1">
                  <div className="text-ink">{a.message}</div>
                  <div className="meta mt-0.5"><span className="uppercase tracking-wider">{a.kind}</span> · {new Date(a.created_at).toLocaleString()}</div>
                </div>
              </li>))}
          </ul>
        </div>
      </section>
    </div>
  );
}

function Stat({ label, value, highlight }) {
  return (
    <div className={`rounded-2xl border p-4 ${highlight ? "border-brand-100 bg-brand-50" : "border-line bg-canvas"}`}>
      <div className={`text-2xl font-extrabold tracking-tight ${highlight ? "text-brand" : "text-ink"}`}>{value}</div>
      <div className="meta mt-0.5">{label}</div>
    </div>
  );
}

function StatusBadge({ c, loading }) {
  if (loading) return <span className="chip">Checking…</span>;
  if (c?.connected) return <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-700"><CheckCircle2 size={13} /> Connected</span>;
  if (c?.state === "expired") return <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-50 px-2.5 py-1 text-xs font-semibold text-amber-700"><span className="h-1.5 w-1.5 rounded-full bg-amber-500" /> Needs reconnecting</span>;
  if (c?.state === "setup" || c?.state === "unavailable") return <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-50 px-2.5 py-1 text-xs font-semibold text-amber-700"><span className="h-1.5 w-1.5 rounded-full bg-amber-500" /> Unavailable</span>;
  return <span className="inline-flex items-center gap-1.5 rounded-full border border-line bg-canvas px-2.5 py-1 text-xs font-semibold text-muted">Optional</span>;
}
