import { useEffect, useState } from "react";
import { Activity, AlertTriangle, Timer, Users, Radio } from "lucide-react";

const BASE = import.meta.env.VITE_API_BASE || "http://localhost:8011";

function Stat({ Icon, label, value, sub, tone = "text-brand" }) {
  return (
    <div className="rounded-2xl border border-line bg-white p-5">
      <div className="flex items-center gap-2 text-sm font-semibold text-muted"><Icon size={16} className={tone} />{label}</div>
      <div className="mt-2 text-3xl font-bold text-ink">{value}</div>
      {sub && <div className="mt-1 text-xs text-muted">{sub}</div>}
    </div>);
}

function Bars({ series, k, color, unit = "" }) {
  const max = Math.max(1, ...series.map((s) => s[k]));
  return (
    <div className="flex h-28 items-end gap-1">
      {series.map((s) => (
        <div key={s.minute} className="group relative flex-1" title={`${new Date(s.minute * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}: ${s[k]}${unit}`}>
          <div className="w-full rounded-t" style={{ height: `${(s[k] / max) * 100}%`, minHeight: s[k] ? 3 : 1, background: s[k] ? color : "#e7e8f1" }} />
        </div>))}
    </div>);
}

export default function Observability() {
  const [m, setM] = useState(null);
  const [err, setErr] = useState("");
  const [window_, setWindow] = useState(15);

  useEffect(() => {
    let stop = false;
    const load = async () => {
      try {
        const r = await fetch(`${BASE}/api/observability/metrics?window=${window_}`);
        if (!r.ok) throw new Error(r.status);
        const j = await r.json();
        if (!stop) { setM(j); setErr(""); }
      } catch { if (!stop) setErr("Can't reach the API right now (it may be waking up). Retrying…"); }
    };
    load();
    const id = setInterval(load, 3000);
    return () => { stop = true; clearInterval(id); };
  }, [window_]);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-ink">Observability</h1>
          <p className="text-sm text-muted">Live metrics from real API traffic. Refreshes every 3 seconds.</p>
        </div>
        <div className="flex items-center gap-3">
          <span className="flex items-center gap-1.5 rounded-full bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-700">
            <Radio size={13} className="animate-pulse" /> Live{m ? ` · up ${Math.floor(m.uptime_s / 60)} min` : ""}
          </span>
          <select value={window_} onChange={(e) => setWindow(+e.target.value)} className="rounded-lg border border-line bg-white px-2 py-1 text-sm">
            {[5, 15, 30, 60].map((w) => <option key={w} value={w}>Last {w} min</option>)}
          </select>
        </div>
      </div>
      {err && <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-2 text-sm text-amber-800">{err}</div>}
      {!m ? <div className="text-sm text-muted">Loading metrics…</div> : (<>
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          <Stat Icon={Activity} label="Requests / min" value={m.requests_last_min} sub={`${m.requests_total} in window · avg ${m.rpm_avg}/min`} />
          <Stat Icon={AlertTriangle} label="Errors" value={m.errors_total} tone="text-rose-500"
            sub={`Error rate ${m.error_rate}% · 4xx ${m.status_classes["4xx"]} · 5xx ${m.status_classes["5xx"]}`} />
          <Stat Icon={Timer} label="Avg latency" value={`${m.avg_ms} ms`} tone="text-amber-500" sub={`P50 ${m.p50_ms} ms · P95 ${m.p95_ms} ms`} />
          <Stat Icon={Users} label="Active users / devices" value={m.active_clients} tone="text-emerald-500"
            sub={`${m.active_users} signed-in users · last 5 min`} />
        </div>
        <div className="grid gap-4 lg:grid-cols-3">
          {[["Requests per minute", "requests", "#5b5bf0", ""], ["Errors per minute", "errors", "#f43f5e", ""], ["P95 latency per minute", "p95_ms", "#f59e0b", " ms"]].map(([t, k, c, u]) => (
            <div key={k} className="rounded-2xl border border-line bg-white p-5">
              <div className="mb-3 text-sm font-semibold text-ink">{t}</div>
              <Bars series={m.series} k={k} color={c} unit={u} />
            </div>))}
        </div>
        <div className="grid gap-4 lg:grid-cols-2">
          <div className="rounded-2xl border border-line bg-white p-5">
            <div className="mb-3 text-sm font-semibold text-ink">Top endpoints</div>
            <table className="w-full text-left text-sm">
              <thead className="text-xs text-muted"><tr><th className="py-1">Endpoint</th><th>Hits</th><th>Errors</th><th>Avg</th><th>P95</th></tr></thead>
              <tbody>{m.routes.map((r) => (
                <tr key={r.route} className="border-t border-line"><td className="py-1.5 font-mono text-xs">{r.route}</td><td>{r.count}</td>
                  <td className={r.errors ? "text-rose-600" : ""}>{r.errors}</td><td>{r.avg_ms}</td><td>{r.p95_ms}</td></tr>))}
                {!m.routes.length && <tr><td colSpan={5} className="py-3 text-muted">No traffic yet. Use the app and watch it appear.</td></tr>}
              </tbody>
            </table>
          </div>
          <div className="rounded-2xl border border-line bg-white p-5">
            <div className="mb-3 text-sm font-semibold text-ink">Live request log</div>
            <div className="max-h-80 space-y-1 overflow-y-auto font-mono text-xs">
              {m.recent.map((e, i) => (
                <div key={i} className="flex gap-2 border-b border-line/60 py-1">
                  <span className="text-muted">{new Date(e.t * 1000).toLocaleTimeString()}</span>
                  <span className={e.status >= 400 ? "font-bold text-rose-600" : "font-bold text-emerald-600"}>{e.status}</span>
                  <span className="text-ink">{e.method}</span>
                  <span className="flex-1 truncate text-body">{e.route}</span>
                  <span className="text-muted">{e.ms} ms</span>
                </div>))}
            </div>
          </div>
        </div>
      </>)}
    </div>);
}
