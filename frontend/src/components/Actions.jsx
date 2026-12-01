import { useEffect, useMemo, useState } from "react";
import {
  RefreshCw, ShieldCheck, Clock, CheckCircle2, XCircle, Activity, MessageSquare, Database, Building2, FolderKanban,
  FileText, Link2, Zap, Loader2,
} from "lucide-react";
import { api } from "../api";
import { ActionCard } from "./Chat";
import { PageHeader } from "./ui";

const KIND = {
  chat: { label: "Assistant", Icon: MessageSquare, cls: "bg-indigo-50 text-indigo-600" },
  action: { label: "Action", Icon: Zap, cls: "bg-amber-50 text-amber-600" },
  sync: { label: "Sync", Icon: Database, cls: "bg-sky-50 text-sky-600" },
  workspace: { label: "Workspace", Icon: Building2, cls: "bg-violet-50 text-violet-600" },
  project: { label: "Project", Icon: FolderKanban, cls: "bg-emerald-50 text-emerald-600" },
  file: { label: "File", Icon: FileText, cls: "bg-pink-50 text-pink-600" },
  connection: { label: "Connection", Icon: Link2, cls: "bg-slate-100 text-slate-600" },
};
const kindOf = (k) => KIND[k] || { label: k, Icon: Activity, cls: "bg-canvas text-body" };

function dayLabel(iso) {
  const d = new Date(iso);
  const today = new Date(); today.setHours(0, 0, 0, 0);
  const diff = Math.round((today - new Date(d.getFullYear(), d.getMonth(), d.getDate())) / 86400000);
  if (diff <= 0) return "Today";
  if (diff === 1) return "Yesterday";
  return d.toLocaleDateString(undefined, { weekday: "long", month: "short", day: "numeric" });
}

function Stat({ Icon, label, value, cls }) {
  return (
    <div className="card flex items-center gap-4 p-4 transition hover:-translate-y-0.5 hover:shadow-md">
      <span className={`grid h-10 w-10 shrink-0 place-items-center rounded-xl ${cls}`}><Icon size={18} /></span>
      <div><div className="text-2xl font-extrabold leading-none tracking-tight">{value}</div><div className="meta mt-1">{label}</div></div>
    </div>
  );
}

export default function Actions() {
  const [actions, setActions] = useState(null);
  const [activity, setActivity] = useState(null);
  const [actFilter, setActFilter] = useState("pending");
  const [logFilter, setLogFilter] = useState("all");
  const [loading, setLoading] = useState(false);

  const load = async () => {
    setLoading(true);
    const [a, b] = await Promise.all([api("/api/actions").catch(() => []), api("/api/activity").catch(() => [])]);
    setActions(a); setActivity(b); setLoading(false);
  };
  useEffect(() => { load(); }, []);

  const counts = useMemo(() => {
    const c = { pending: 0, executed: 0, rejected: 0, failed: 0 };
    (actions || []).forEach((a) => { c[a.status] = (c[a.status] || 0) + 1; });
    return c;
  }, [actions]);
  const shownActions = (actions || []).filter((a) => actFilter === "all" || a.status === "pending");
  const kinds = useMemo(() => Array.from(new Set((activity || []).map((a) => a.kind))), [activity]);
  const shownLog = (activity || []).filter((a) => logFilter === "all" || a.kind === logFilter);
  const grouped = useMemo(() => {
    const g = [];
    for (const a of shownLog) {
      const label = dayLabel(a.created_at);
      if (!g.length || g[g.length - 1].label !== label) g.push({ label, items: [] });
      g[g.length - 1].items.push(a);
    }
    return g;
  }, [shownLog]);

  const pill = (active) => `rounded-lg px-3 py-1.5 text-[13px] font-semibold transition ${active ? "bg-white text-brand shadow-sm" : "text-body hover:text-ink"}`;

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-8 sm:px-8">
      <PageHeader eyebrow="Action · Feedback" title="Every write," accent="approved by you."
        subtitle="The assistant proposes issues, posts, emails, events and docs. Nothing runs until you approve it here or in the chat.">
        <button className="btn-ghost" onClick={load} disabled={loading}>
          {loading ? <Loader2 size={14} className="animate-spin" /> : <RefreshCw size={14} />} Refresh
        </button>
      </PageHeader>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat Icon={Clock} label="Awaiting approval" value={actions ? counts.pending : "–"} cls="bg-amber-50 text-amber-600" />
        <Stat Icon={CheckCircle2} label="Completed" value={actions ? counts.executed : "–"} cls="bg-emerald-50 text-emerald-600" />
        <Stat Icon={XCircle} label="Declined or failed" value={actions ? counts.rejected + counts.failed : "–"} cls="bg-red-50 text-red-500" />
        <Stat Icon={Activity} label="Recent activity" value={activity ? activity.length : "–"} cls="bg-brand-50 text-brand" />
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        {/* actions */}
        <section className="card flex flex-col p-0 lg:h-[640px]">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-4">
            <div>
              <h2 className="text-lg font-extrabold tracking-tight">Proposed actions</h2>
              <p className="meta">Review what the assistant wants to change</p>
            </div>
            <div className="flex gap-1 rounded-xl border border-line bg-canvas p-1">
              <button className={pill(actFilter === "pending")} onClick={() => setActFilter("pending")}>Pending ({counts.pending})</button>
              <button className={pill(actFilter === "all")} onClick={() => setActFilter("all")}>All ({actions?.length || 0})</button>
            </div>
          </div>
          <div className="min-h-0 flex-1 space-y-3 overflow-y-auto p-4">
            {actions === null && <div className="flex items-center gap-2 p-4 text-sm text-muted"><Loader2 size={15} className="animate-spin" /> Loading…</div>}
            {actions && shownActions.length === 0 && (
              <div className="flex h-full min-h-[240px] flex-col items-center justify-center px-6 text-center">
                <span className="grid h-14 w-14 place-items-center rounded-2xl bg-brand-50 text-brand"><ShieldCheck size={26} /></span>
                <p className="mt-4 font-semibold text-ink">{actFilter === "pending" ? "Nothing waiting for you" : "No actions yet"}</p>
                <p className="mt-1 max-w-xs text-sm text-body">Ask the assistant to create an issue, post to Slack, draft an email or schedule a meeting.</p>
              </div>)}
            {shownActions.map((a) => <div key={a.id + a.status} className="animate-fade-up"><ActionCard action={a} onDone={load} /></div>)}
          </div>
        </section>

        {/* feedback log */}
        <section className="card flex flex-col p-0 lg:h-[640px]">
          <div className="border-b border-line px-5 py-4">
            <h2 className="text-lg font-extrabold tracking-tight">Feedback log</h2>
            <p className="meta">Everything Sahakarya did on your behalf</p>
            {kinds.length > 1 && (
              <div className="mt-3 flex flex-wrap gap-1.5">
                {["all", ...kinds].map((k) => (
                  <button key={k} onClick={() => setLogFilter(k)}
                    className={`rounded-full border px-2.5 py-1 text-xs font-semibold transition ${logFilter === k ? "border-brand bg-brand text-white" : "border-line bg-white text-body hover:border-brand-100"}`}>
                    {k === "all" ? "All" : kindOf(k).label}
                  </button>))}
              </div>)}
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto px-5 py-3">
            {activity === null && <div className="flex items-center gap-2 py-4 text-sm text-muted"><Loader2 size={15} className="animate-spin" /> Loading…</div>}
            {activity && shownLog.length === 0 && <p className="py-10 text-center text-sm text-muted">Nothing here yet.</p>}
            {grouped.map((g) => (
              <div key={g.label} className="mb-2">
                <div className="sticky top-0 z-10 -mx-5 bg-white/95 px-5 py-2 text-[10px] font-bold uppercase tracking-[0.18em] text-muted backdrop-blur">{g.label}</div>
                <ol className="relative ml-4 border-l border-line">
                  {g.items.map((a) => {
                    const k = kindOf(a.kind);
                    return (
                      <li key={a.id} className="relative mb-3 pl-6 last:mb-1">
                        <span className={`absolute -left-[13px] top-0.5 grid h-6 w-6 place-items-center rounded-full ring-4 ring-white ${k.cls}`}><k.Icon size={12} /></span>
                        <div className="rounded-xl px-3 py-2 transition hover:bg-canvas">
                          <div className="text-sm leading-snug text-ink">{a.message}</div>
                          <div className="meta mt-0.5">{k.label} · {new Date(a.created_at).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })}</div>
                        </div>
                      </li>);
                  })}
                </ol>
              </div>))}
          </div>
        </section>
      </div>
    </div>
  );
}
