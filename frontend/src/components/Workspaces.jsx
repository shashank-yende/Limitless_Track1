import { useEffect, useState } from "react";
import {
  Plus, LogIn, Users, Crown, Copy, Check, Trash2, KeyRound, Loader2, FolderKanban, ShieldCheck, X, Pencil, UserMinus,
  Building2, ArrowRight,
} from "lucide-react";
import { api } from "../api";
import { PageHeader } from "./ui";

export function Avatar({ name = "?", small = false }) {
  const initials = name.split(/[\s@.()]+/).filter(Boolean).slice(0, 2).map((s) => s[0].toUpperCase()).join("");
  return <span className={`grid shrink-0 place-items-center rounded-full bg-brand-100 font-bold text-brand ${small ? "h-6 w-6 text-[9px] ring-2 ring-white" : "h-8 w-8 text-[11px]"}`}>{initials || "?"}</span>;
}

const fmtDate = (iso) => new Date(iso).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });

function Notice({ kind = "error", children, onClose }) {
  const cls = kind === "error" ? "border-red-200 bg-red-50 text-red-800" : kind === "ok" ? "border-emerald-200 bg-emerald-50 text-emerald-800"
    : "border-amber-200 bg-amber-50 text-amber-900";
  return (
    <div className={`flex items-start justify-between gap-3 rounded-xl border px-4 py-2.5 text-sm ${cls}`}>
      <span>{children}</span>
      {onClose && <button onClick={onClose} aria-label="Dismiss"><X size={14} /></button>}
    </div>
  );
}

/* --------------------------------------------------------------- create / join */
function CreateWorkspace({ onCreated }) {
  const [name, setName] = useState("");
  const [desc, setDesc] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState(null);
  async function submit(e) {
    e.preventDefault();
    setBusy(true); setErr(null);
    try {
      const ws = await api("/api/workspaces", { method: "POST", body: { name, description: desc } });
      setName(""); setDesc(""); onCreated(ws);
    } catch (e2) { setErr(e2.message); }
    setBusy(false);
  }
  return (
    <form onSubmit={submit} className="card space-y-3">
      <div className="flex items-center gap-2 font-bold"><Plus size={17} className="text-brand" /> Create a workspace</div>
      <input className="field w-full" placeholder="Workspace name, e.g. Limitless" value={name} maxLength={120}
        onChange={(e) => setName(e.target.value)} required />
      <textarea className="field w-full resize-y" rows={2} placeholder="What is this workspace for? (optional)" value={desc}
        maxLength={2000} onChange={(e) => setDesc(e.target.value)} />
      {err && <Notice onClose={() => setErr(null)}>{err}</Notice>}
      <button className="btn-primary w-full" disabled={busy || !name.trim()}>
        {busy ? <Loader2 size={15} className="animate-spin" /> : <Plus size={15} />} Create workspace
      </button>
    </form>
  );
}

function JoinWorkspace({ onJoined }) {
  const [code, setCode] = useState("");
  const [preview, setPreview] = useState(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState(null);
  async function check(e) {
    e.preventDefault();
    setBusy(true); setMsg(null); setPreview(null);
    try { setPreview(await api("/api/invitations/validate", { method: "POST", body: { code } })); }
    catch (e2) { setMsg({ kind: "error", text: e2.message }); }
    setBusy(false);
  }
  async function join() {
    setBusy(true); setMsg(null);
    try {
      const r = await api("/api/invitations/join", { method: "POST", body: { code } });
      if (r.status === "pending") setMsg({ kind: "warn", text: `Request sent. The owner of “${r.workspace_name}” needs to approve it.` });
      else { setMsg({ kind: "ok", text: r.status === "already_member" ? `You're already in “${r.workspace_name}”.` : `You joined “${r.workspace_name}”.` }); onJoined(r.workspace_id); }
      setPreview(null); setCode("");
    } catch (e2) { setMsg({ kind: "error", text: e2.message }); }
    setBusy(false);
  }
  return (
    <div className="card space-y-3">
      <div className="flex items-center gap-2 font-bold"><LogIn size={17} className="text-brand" /> Join with an invitation code</div>
      <form onSubmit={check} className="flex gap-2">
        <input className="field min-w-0 flex-1 font-mono uppercase tracking-wider" placeholder="ABCD-EFGH-JKLM" value={code}
          onChange={(e) => { setCode(e.target.value); setPreview(null); }} maxLength={40} />
        <button className="btn-ghost shrink-0" disabled={busy || code.trim().length < 4}>
          {busy && !preview ? <Loader2 size={15} className="animate-spin" /> : null} Check
        </button>
      </form>
      {preview && (
        <div className="rounded-xl border border-brand-100 bg-brand-50/60 p-4">
          <div className="text-[10px] font-bold uppercase tracking-[0.18em] text-brand">Valid invitation</div>
          <div className="mt-1 text-lg font-extrabold">{preview.workspace.name}</div>
          {preview.workspace.description && <p className="mt-0.5 text-sm text-body">{preview.workspace.description}</p>}
          <div className="meta mt-2">Owner: {preview.workspace.owner.name} · {preview.workspace.member_count} member{preview.workspace.member_count === 1 ? "" : "s"}
            {preview.requires_approval ? " · owner approval required" : ""}</div>
          <div className="mt-3">
            {preview.already_member ? <span className="text-sm font-semibold text-emerald-700">You're already a member.</span>
              : preview.request_pending ? <span className="text-sm font-semibold text-amber-700">Your request is waiting for approval.</span>
                : <button className="btn-primary" onClick={join} disabled={busy}>
                  {busy ? <Loader2 size={15} className="animate-spin" /> : <LogIn size={15} />} {preview.requires_approval ? "Request to join" : "Join workspace"}
                </button>}
          </div>
        </div>)}
      {msg && <Notice kind={msg.kind} onClose={() => setMsg(null)}>{msg.text}</Notice>}
    </div>
  );
}

/* --------------------------------------------------------------- owner panels */
function Invitations({ wsId }) {
  const [list, setList] = useState(null);
  const [approval, setApproval] = useState(false);
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(null);
  const [err, setErr] = useState(null);
  const load = () => api(`/api/workspaces/${wsId}/invitations`).then(setList).catch((e) => setErr(e.message));
  useEffect(() => { load(); }, [wsId]); // eslint-disable-line react-hooks/exhaustive-deps
  async function generate() {
    setBusy(true); setErr(null);
    try { await api(`/api/workspaces/${wsId}/invitations`, { method: "POST", body: { requires_approval: approval } }); await load(); }
    catch (e) { setErr(e.message); }
    setBusy(false);
  }
  async function revoke(code) {
    try { await api(`/api/workspaces/${wsId}/invitations/${code}`, { method: "DELETE" }); await load(); } catch (e) { setErr(e.message); }
  }
  async function copy(code) {
    try { await navigator.clipboard.writeText(code); setCopied(code); setTimeout(() => setCopied(null), 1500); }
    catch { setErr("Couldn't copy automatically. Select the code and copy it."); }
  }
  const active = (list || []).filter((i) => !i.revoked);
  const revoked = (list || []).filter((i) => i.revoked);
  return (
    <div className="card">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2 font-bold"><KeyRound size={17} className="text-brand" /> Invitation codes</div>
        <div className="flex items-center gap-3">
          <label className="flex cursor-pointer items-center gap-2 text-xs text-body">
            <input type="checkbox" checked={approval} onChange={(e) => setApproval(e.target.checked)} className="accent-[#5b5bf0]" />
            Require my approval
          </label>
          <button className="btn-primary px-3 py-2 text-[13px]" onClick={generate} disabled={busy}>
            {busy ? <Loader2 size={14} className="animate-spin" /> : <Plus size={14} />} Generate code
          </button>
        </div>
      </div>
      <p className="mt-1 text-xs text-body">Share a code with teammates. They enter it under “Join with an invitation code”.</p>
      {err && <div className="mt-3"><Notice onClose={() => setErr(null)}>{err}</Notice></div>}
      {list === null ? <div className="mt-4 text-sm text-muted">Loading…</div> : (
        <div className="mt-4 space-y-2">
          {active.length === 0 && <p className="text-sm text-muted">No active codes. Generate one to invite people.</p>}
          {active.map((i) => (
            <div key={i.code} className="flex flex-wrap items-center gap-3 rounded-xl border border-line px-4 py-3">
              <code className="font-mono text-base font-bold tracking-wider text-ink">{i.code}</code>
              <span className="chip">{i.requires_approval ? "Needs approval" : "Joins instantly"}</span>
              <span className="meta">{i.uses} use{i.uses === 1 ? "" : "s"} · {fmtDate(i.created_at)}</span>
              <div className="ml-auto flex gap-1.5">
                <button className="btn-ghost px-3 py-1.5 text-[13px]" onClick={() => copy(i.code)}>
                  {copied === i.code ? <Check size={14} className="text-emerald-600" /> : <Copy size={14} />} {copied === i.code ? "Copied" : "Copy"}
                </button>
                <button className="btn-ghost px-3 py-1.5 text-[13px] text-red-600" onClick={() => revoke(i.code)}><Trash2 size={14} /> Revoke</button>
              </div>
            </div>))}
          {revoked.length > 0 && (
            <details className="pt-1">
              <summary className="cursor-pointer text-xs font-semibold text-muted">{revoked.length} revoked code{revoked.length === 1 ? "" : "s"}</summary>
              <div className="mt-2 space-y-1">
                {revoked.map((i) => <div key={i.code} className="font-mono text-xs text-muted line-through">{i.code}</div>)}
              </div>
            </details>)}
        </div>)}
    </div>
  );
}

function JoinRequests({ wsId, requests, onChange }) {
  const [busy, setBusy] = useState(null);
  if (!requests?.length) return null;
  async function decide(id, d) {
    setBusy(id);
    try { await api(`/api/workspaces/${wsId}/requests/${id}/${d}`, { method: "POST" }); await onChange(); } catch (e) { alert(e.message); }
    setBusy(null);
  }
  return (
    <div className="card border-amber-200">
      <div className="flex items-center gap-2 font-bold"><ShieldCheck size={17} className="text-amber-600" /> Waiting for approval ({requests.length})</div>
      <div className="mt-3 space-y-2">
        {requests.map((r) => (
          <div key={r.id} className="flex flex-wrap items-center gap-3 rounded-xl border border-line px-4 py-2.5">
            <Avatar name={r.user.name} />
            <div className="min-w-0 flex-1"><div className="font-semibold">{r.user.name}</div><div className="meta">{r.user.email}</div></div>
            <button className="btn-primary px-3 py-1.5 text-[13px]" disabled={busy === r.id} onClick={() => decide(r.id, "accept")}><Check size={14} /> Accept</button>
            <button className="btn-ghost px-3 py-1.5 text-[13px]" disabled={busy === r.id} onClick={() => decide(r.id, "reject")}><X size={14} /> Reject</button>
          </div>))}
      </div>
    </div>
  );
}

/* --------------------------------------------------------------- page */
function Stat({ Icon, value, label }) {
  return (
    <div className="flex items-center gap-3 rounded-2xl border border-line bg-white/70 px-4 py-3 backdrop-blur">
      <span className="grid h-9 w-9 place-items-center rounded-xl bg-brand-50 text-brand"><Icon size={17} /></span>
      <div><div className="text-xl font-extrabold leading-none">{value}</div><div className="meta mt-1">{label}</div></div>
    </div>
  );
}

export default function Workspaces({ workspaces, activeId, setActive, refreshWorkspaces, goTo, me }) {
  const [detail, setDetail] = useState(null);
  const [err, setErr] = useState(null);
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState({ name: "", description: "" });
  const [panel, setPanel] = useState(workspaces.length ? null : "create");
  const [tab, setTab] = useState("members");

  const load = async () => {
    if (!activeId) { setDetail(null); return; }
    try { setDetail(await api(`/api/workspaces/${activeId}`)); setErr(null); } catch (e) { setErr(e.message); setDetail(null); }
  };
  useEffect(() => { load(); setEditing(false); setTab("members"); }, [activeId]); // eslint-disable-line react-hooks/exhaustive-deps

  const owner = detail?.role === "owner";
  const pending = detail?.pending_requests?.length || 0;

  async function saveEdit(e) {
    e.preventDefault();
    try { await api(`/api/workspaces/${activeId}`, { method: "PATCH", body: form }); setEditing(false); await load(); await refreshWorkspaces(); }
    catch (e2) { setErr(e2.message); }
  }
  async function removeMember(m) {
    if (!confirm(`Remove ${m.name} from ${detail.name}? They lose access to its projects, chats and files.`)) return;
    try { await api(`/api/workspaces/${activeId}/members/${m.id}`, { method: "DELETE" }); await load(); await refreshWorkspaces(); }
    catch (e) { setErr(e.message); }
  }
  async function leave() {
    if (!confirm(`Leave ${detail.name}? You'll need a new invitation to come back.`)) return;
    try { await api(`/api/workspaces/${activeId}/leave`, { method: "POST" }); await refreshWorkspaces(); } catch (e) { setErr(e.message); }
  }

  const tabs = [["members", `Members · ${detail?.members.length ?? 0}`], ["projects", `Projects · ${detail?.projects.length ?? 0}`],
    ...(owner ? [["invites", "Invitations"]] : [])];
  const tabBtn = (id, label) => (
    <button key={id} onClick={() => setTab(id)}
      className={`relative rounded-lg px-4 py-2 text-[13px] font-semibold transition ${tab === id ? "bg-white text-brand shadow-sm" : "text-body hover:text-ink"}`}>
      {label}
      {id === "invites" && pending > 0 && <span className="absolute -right-1 -top-1 grid h-5 min-w-5 place-items-center rounded-full bg-amber-500 px-1 text-[10px] font-bold text-white">{pending}</span>}
    </button>);

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-8 sm:px-8">
      <PageHeader eyebrow="Workspaces" title="Bring people together," accent="in one place."
        subtitle="Create a workspace for your team, invite people with a code, and organise work into projects." />

      <div className="grid items-start gap-6 lg:grid-cols-[300px_1fr]">
        {/* left: list + create/join */}
        <aside className="space-y-3 lg:sticky lg:top-4">
          <div className="card p-2">
            <div className="flex items-center justify-between px-2 pb-1 pt-1">
              <span className="text-[10px] font-bold uppercase tracking-[0.18em] text-muted">Your workspaces</span>
              <span className="chip">{workspaces.length}</span>
            </div>
            {workspaces.length === 0 && <p className="px-2 py-3 text-sm text-muted">You're not in any workspace yet.</p>}
            <div className="stagger mt-1 space-y-0.5">
              {workspaces.map((w) => (
                <button key={w.id} onClick={() => setActive(w.id)}
                  className={`flex w-full items-center gap-3 rounded-xl px-2.5 py-2 text-left transition ${w.id === activeId ? "bg-brand-50 ring-1 ring-brand-100" : "hover:bg-canvas"}`}>
                  <span className={`grid h-9 w-9 shrink-0 place-items-center rounded-xl text-sm font-extrabold transition ${w.id === activeId ? "bg-brand text-white" : "bg-brand-100 text-brand"}`}>{w.name[0]?.toUpperCase()}</span>
                  <div className="min-w-0 flex-1">
                    <div className={`truncate text-sm font-bold ${w.id === activeId ? "text-brand" : "text-ink"}`}>{w.name}</div>
                    <div className="meta">{w.member_count} member{w.member_count === 1 ? "" : "s"} · {w.project_count} project{w.project_count === 1 ? "" : "s"}</div>
                  </div>
                  {w.role === "owner" && <Crown size={14} className="shrink-0 text-amber-500" />}
                </button>))}
            </div>
          </div>
          <div className="grid grid-cols-2 gap-2">
            <button className={panel === "create" ? "btn-primary" : "btn-ghost"} onClick={() => setPanel(panel === "create" ? null : "create")}><Plus size={15} /> New</button>
            <button className={panel === "join" ? "btn-primary" : "btn-ghost"} onClick={() => setPanel(panel === "join" ? null : "join")}><LogIn size={15} /> Join</button>
          </div>
          {panel === "create" && <div className="animate-pop"><CreateWorkspace onCreated={async (ws) => { await refreshWorkspaces(); setActive(ws.id); setPanel(null); }} /></div>}
          {panel === "join" && <div className="animate-pop"><JoinWorkspace onJoined={async (id) => { await refreshWorkspaces(); setActive(id); }} /></div>}
        </aside>

        {/* right: details */}
        <div className="min-w-0 space-y-4">
          {err && <Notice onClose={() => setErr(null)}>{err}</Notice>}
          {!activeId && (
            <div className="card flex flex-col items-center py-20 text-center animate-fade-up">
              <span className="grid h-16 w-16 place-items-center rounded-3xl bg-brand-50 text-brand"><Building2 size={30} /></span>
              <h2 className="mt-5 text-2xl font-extrabold">Create or join a workspace</h2>
              <p className="mt-1 max-w-sm text-sm text-body">Workspaces hold your team's members, projects, chats and shared files.</p>
              <div className="mt-5 flex gap-2">
                <button className="btn-primary" onClick={() => setPanel("create")}><Plus size={15} /> Create workspace</button>
                <button className="btn-ghost" onClick={() => setPanel("join")}><LogIn size={15} /> I have a code</button>
              </div>
            </div>)}
          {activeId && !detail && !err && <div className="card flex items-center gap-2 text-sm text-muted"><Loader2 size={15} className="animate-spin" /> Loading workspace…</div>}
          {detail && (
            <div key={detail.id} className="space-y-4 animate-fade-up">
              {/* hero */}
              <div className="relative overflow-hidden rounded-3xl border border-line bg-gradient-to-br from-white via-white to-brand-50/70 p-6 shadow-[0_8px_30px_-18px_rgba(29,33,51,0.18)] sm:p-8">
                <div className="rings -right-24 -top-28 h-80 w-80" />
                {editing ? (
                  <form onSubmit={saveEdit} className="relative space-y-3">
                    <input className="field w-full text-lg font-bold" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} maxLength={120} required />
                    <textarea className="field w-full" rows={3} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} maxLength={2000} />
                    <div className="flex gap-2"><button className="btn-primary">Save</button><button type="button" className="btn-ghost" onClick={() => setEditing(false)}>Cancel</button></div>
                  </form>
                ) : (
                  <div className="relative">
                    <div className="flex flex-wrap items-start justify-between gap-4">
                      <div className="flex min-w-0 items-start gap-4">
                        <span className="grid h-14 w-14 shrink-0 place-items-center rounded-2xl bg-brand text-2xl font-extrabold text-white shadow-[0_10px_24px_-10px_rgba(91,91,240,0.8)]">{detail.name[0]?.toUpperCase()}</span>
                        <div className="min-w-0">
                          <div className="eyebrow"><span className="eyebrow-dot" />{owner ? "You own this workspace" : `Member · owned by ${detail.owner.name}`}</div>
                          <h2 className="mt-1.5 text-3xl font-extrabold tracking-tight">{detail.name}</h2>
                          <p className="mt-1 max-w-2xl whitespace-pre-wrap text-sm leading-relaxed text-body">{detail.description || "No description yet."}</p>
                        </div>
                      </div>
                      <div className="flex gap-2">
                        {owner ? <button className="btn-ghost px-3 py-2 text-[13px]" onClick={() => { setForm({ name: detail.name, description: detail.description }); setEditing(true); }}><Pencil size={14} /> Edit</button>
                          : <button className="btn-ghost px-3 py-2 text-[13px]" onClick={leave}>Leave</button>}
                        <button className="btn-primary px-3 py-2 text-[13px]" onClick={() => goTo("messages")}>Open chat <ArrowRight size={14} /></button>
                      </div>
                    </div>
                    <div className="mt-6 grid grid-cols-2 gap-3 md:grid-cols-4">
                      <Stat Icon={Users} value={detail.members.length} label="Members" />
                      <Stat Icon={FolderKanban} value={detail.projects.length} label="Projects" />
                      <Stat Icon={ShieldCheck} value={owner ? "Owner" : "Member"} label="Your role" />
                      <Stat Icon={Building2} value={fmtDate(detail.created_at).replace(/, \d{4}$/, "")} label={`Created ${new Date(detail.created_at).getFullYear()}`} />
                    </div>
                  </div>)}
              </div>

              {owner && pending > 0 && <JoinRequests wsId={detail.id} requests={detail.pending_requests} onChange={load} />}

              {/* tabs */}
              <div className="inline-flex gap-1 rounded-xl border border-line bg-canvas p-1">{tabs.map(([id, l]) => tabBtn(id, l))}</div>

              {tab === "members" && (
                <div className="card animate-fade-in p-2">
                  {detail.members.map((m) => (
                    <div key={m.id} className="group flex items-center gap-3 rounded-xl px-3 py-2.5 transition hover:bg-canvas">
                      <Avatar name={m.name} />
                      <div className="min-w-0 flex-1">
                        <div className="truncate text-sm font-semibold">{m.name}{m.id === me?.id ? <span className="ml-1.5 text-xs font-normal text-muted">(you)</span> : null}</div>
                        <div className="meta truncate">{m.email} · joined {fmtDate(m.joined_at)}</div>
                      </div>
                      <span className={`rounded-full px-2.5 py-0.5 text-[11px] font-bold ${m.role === "owner" ? "bg-amber-50 text-amber-700" : "bg-white text-body ring-1 ring-line"}`}>
                        {m.role === "owner" ? <span className="inline-flex items-center gap-1"><Crown size={11} /> Owner</span> : "Member"}
                      </span>
                      {owner && m.role !== "owner" && (
                        <button className="rounded-lg p-1.5 text-muted opacity-100 transition hover:bg-red-50 hover:text-red-600 sm:opacity-0 sm:group-hover:opacity-100"
                          title={`Remove ${m.name}`} onClick={() => removeMember(m)}><UserMinus size={15} /></button>)}
                    </div>))}
                  {owner && detail.members.length === 1 && (
                    <div className="m-2 rounded-xl border border-dashed border-line p-4 text-center text-sm text-body">
                      Just you so far. <button className="font-semibold text-brand hover:underline" onClick={() => setTab("invites")}>Invite teammates</button> with a code.
                    </div>)}
                </div>)}

              {tab === "projects" && (
                <div className="animate-fade-in">
                  {detail.projects.length === 0 ? (
                    <div className="card py-10 text-center text-sm text-body">
                      {owner ? <>No projects yet. <button className="font-semibold text-brand hover:underline" onClick={() => goTo("projects")}>Create the first one</button>.</> : "No projects shared with you yet."}
                    </div>
                  ) : (
                    <div className="stagger grid gap-3 sm:grid-cols-2">
                      {detail.projects.map((p) => (
                        <button key={p.id} onClick={() => goTo("projects", { projectId: p.id })} className="card card-hover p-4 text-left">
                          <div className="flex items-center gap-3">
                            <span className="grid h-9 w-9 place-items-center rounded-xl bg-brand-50 text-brand"><FolderKanban size={17} /></span>
                            <div className="min-w-0 flex-1"><div className="truncate font-bold">{p.name}</div><div className="meta">{p.member_count} member{p.member_count === 1 ? "" : "s"}</div></div>
                            <ArrowRight size={15} className="text-muted" />
                          </div>
                          <p className="mt-2 line-clamp-2 text-sm text-body">{p.description || "No description"}</p>
                        </button>))}
                    </div>)}
                </div>)}

              {tab === "invites" && owner && <div className="animate-fade-in"><Invitations wsId={detail.id} /></div>}
            </div>)}
        </div>
      </div>
    </div>
  );
}
