import { useEffect, useState } from "react";
import {
  Plus, FolderKanban, ArrowLeft, Pencil, Trash2, Loader2, Users, FileText, Download, MessageSquare, Lock, Globe2, X, ArrowRight,
} from "lucide-react";
import { api, apiDownload, formatBytes } from "../api";
import { PageHeader } from "./ui";
import { Avatar } from "./Workspaces";

const fmtDate = (iso) => new Date(iso).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });

function MemberPicker({ members, value, onChange }) {
  // value: null = whole workspace, array = selected ids
  const open = value === null;
  return (
    <div className="space-y-2">
      <div className="grid grid-cols-2 gap-1 rounded-xl border border-line bg-canvas p-1 text-[13px] font-semibold">
        <button type="button" onClick={() => onChange(null)} className={`flex items-center justify-center gap-1.5 rounded-lg py-1.5 ${open ? "bg-white text-brand shadow-sm" : "text-body"}`}><Globe2 size={14} /> Whole workspace</button>
        <button type="button" onClick={() => onChange(value || [])} className={`flex items-center justify-center gap-1.5 rounded-lg py-1.5 ${!open ? "bg-white text-brand shadow-sm" : "text-body"}`}><Lock size={14} /> Selected members</button>
      </div>
      {!open && (
        <div className="max-h-44 space-y-1 overflow-y-auto rounded-xl border border-line p-2">
          {members.map((m) => (
            <label key={m.id} className="flex cursor-pointer items-center gap-2.5 rounded-lg px-2 py-1.5 text-sm hover:bg-canvas">
              <input type="checkbox" className="accent-[#5b5bf0]" disabled={m.role === "owner"}
                checked={m.role === "owner" || value.includes(m.id)}
                onChange={(e) => onChange(e.target.checked ? [...value, m.id] : value.filter((x) => x !== m.id))} />
              <Avatar name={m.name} small /> <span className="flex-1 truncate">{m.name}</span>
              {m.role === "owner" && <span className="meta">always included</span>}
            </label>))}
        </div>)}
    </div>
  );
}

function ProjectForm({ initial, members, onSubmit, onCancel, submitLabel }) {
  const [name, setName] = useState(initial?.name || "");
  const [desc, setDesc] = useState(initial?.description || "");
  const [access, setAccess] = useState(initial && !initial.open_to_workspace ? initial.members.map((m) => m.id) : null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState(null);
  async function submit(e) {
    e.preventDefault();
    setBusy(true); setErr(null);
    try { await onSubmit({ name, description: desc, member_ids: access === null ? [] : access }); }
    catch (e2) { setErr(e2.message); }
    setBusy(false);
  }
  return (
    <form onSubmit={submit} className="space-y-3">
      <input className="field w-full" placeholder="Project name, e.g. Sahakarya Development" value={name} onChange={(e) => setName(e.target.value)} maxLength={120} required />
      <textarea className="field w-full resize-y" rows={3} placeholder="What's this project about?" value={desc} onChange={(e) => setDesc(e.target.value)} maxLength={4000} />
      <div>
        <div className="mb-1.5 text-xs font-semibold text-body">Who can access it</div>
        <MemberPicker members={members} value={access} onChange={setAccess} />
      </div>
      {err && <p className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-800">{err}</p>}
      <div className="flex gap-2">
        <button className="btn-primary" disabled={busy || !name.trim()}>{busy ? <Loader2 size={15} className="animate-spin" /> : null}{submitLabel}</button>
        <button type="button" className="btn-ghost" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
}

function ProjectPage({ projectId, workspace, onBack, onChanged, goTo }) {
  const [p, setP] = useState(null);
  const [err, setErr] = useState(null);
  const [editing, setEditing] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const load = () => api(`/api/projects/${projectId}`).then((d) => { setP(d); setErr(null); }).catch((e) => setErr(e.message));
  useEffect(() => { load(); }, [projectId]); // eslint-disable-line react-hooks/exhaustive-deps
  if (err) return <div className="space-y-3"><button className="btn-ghost" onClick={onBack}><ArrowLeft size={15} /> All projects</button><p className="card text-sm text-red-800">{err}</p></div>;
  if (!p) return <div className="flex items-center gap-2 text-sm text-muted"><Loader2 size={15} className="animate-spin" /> Loading project…</div>;
  const owner = p.role === "owner";
  async function remove() {
    try { await api(`/api/projects/${p.id}`, { method: "DELETE" }); await onChanged(); onBack(); } catch (e) { setErr(e.message); }
  }
  return (
    <div className="space-y-4">
      <button className="btn-ghost px-3 py-2 text-[13px]" onClick={onBack}><ArrowLeft size={15} /> All projects</button>
      <div className="card">
        {editing ? (
          <ProjectForm initial={p} members={workspace?.members || []} submitLabel="Save changes" onCancel={() => setEditing(false)}
            onSubmit={async (body) => { await api(`/api/projects/${p.id}`, { method: "PATCH", body }); setEditing(false); await load(); await onChanged(); }} />
        ) : (
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="min-w-0">
              <div className="eyebrow"><span className="eyebrow-dot" />{p.workspace.name} · Project</div>
              <h2 className="mt-2 text-3xl font-extrabold tracking-tight">{p.name}</h2>
              <p className="mt-1 max-w-2xl whitespace-pre-wrap text-sm text-body">{p.description || "No description yet."}</p>
              <div className="meta mt-3 flex flex-wrap gap-x-4 gap-y-1">
                <span>Created by {p.created_by.name}</span><span>{fmtDate(p.created_at)}</span>
                <span className="inline-flex items-center gap-1">{p.open_to_workspace ? <><Globe2 size={11} /> Whole workspace</> : <><Lock size={11} /> Selected members</>}</span>
              </div>
            </div>
            <div className="flex flex-wrap gap-2">
              <button className="btn-primary px-3 py-2 text-[13px]" onClick={() => goTo("messages", { channelId: `pj-${p.id}` })}><MessageSquare size={14} /> Project chat</button>
              {owner && <button className="btn-ghost px-3 py-2 text-[13px]" onClick={() => setEditing(true)}><Pencil size={14} /> Edit</button>}
              {owner && <button className="btn-ghost px-3 py-2 text-[13px] text-red-600" onClick={() => setConfirmDelete(true)}><Trash2 size={14} /> Delete</button>}
            </div>
          </div>)}
        {confirmDelete && (
          <div className="mt-4 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-900">
            <b>Delete “{p.name}”?</b> Its chat history and {p.files.length} shared file{p.files.length === 1 ? "" : "s"} are removed permanently. This can't be undone.
            <div className="mt-3 flex gap-2">
              <button className="rounded-lg bg-red-600 px-3 py-1.5 font-semibold text-white hover:bg-red-700" onClick={remove}>Delete project</button>
              <button className="btn-ghost px-3 py-1.5" onClick={() => setConfirmDelete(false)}>Cancel</button>
            </div>
          </div>)}
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="card">
          <div className="flex items-center gap-2 font-bold"><Users size={17} className="text-brand" /> Members ({p.member_count})</div>
          <div className="mt-3 divide-y divide-line">
            {p.members.map((m) => (
              <div key={m.id} className="flex items-center gap-3 py-2.5"><Avatar name={m.name} />
                <div className="min-w-0"><div className="truncate text-sm font-semibold">{m.name}</div><div className="meta truncate">{m.email}</div></div></div>))}
          </div>
        </div>
        <div className="card">
          <div className="flex items-center gap-2 font-bold"><FileText size={17} className="text-brand" /> Shared files ({p.files.length})</div>
          <div className="mt-3 space-y-2">
            {p.files.length === 0 && <p className="text-sm text-muted">No files yet. Share one from the project chat.</p>}
            {p.files.map((f) => <FileRow key={f.id} f={f} />)}
          </div>
        </div>
      </div>
    </div>
  );
}

export function FileRow({ f }) {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState(null);
  return (
    <div className="flex items-center gap-3 rounded-xl border border-line px-3 py-2.5">
      <span className="grid h-9 w-9 shrink-0 place-items-center rounded-lg bg-brand-50 text-[10px] font-extrabold uppercase text-brand">{f.filename.split(".").pop().slice(0, 4)}</span>
      <div className="min-w-0 flex-1">
        <div className="truncate text-sm font-semibold">{f.filename}</div>
        <div className="meta truncate">{formatBytes(f.size)} · {f.uploader.name} · {new Date(f.created_at).toLocaleString()}</div>
        {err && <div className="text-xs text-red-700">{err}</div>}
      </div>
      <button className="btn-ghost px-2.5 py-1.5" title="Download" disabled={busy}
        onClick={async () => { setBusy(true); setErr(null); try { await apiDownload(f.download_url, f.filename); } catch (e) { setErr(e.message); } setBusy(false); }}>
        {busy ? <Loader2 size={14} className="animate-spin" /> : <Download size={14} />}
      </button>
    </div>
  );
}

export default function Projects({ workspace, nav, goTo, refreshWorkspaces }) {
  const [projects, setProjects] = useState(null);
  const [detail, setDetail] = useState(null);
  const [creating, setCreating] = useState(false);
  const [openId, setOpenId] = useState(nav?.projectId || null);
  const [err, setErr] = useState(null);
  const wsId = workspace?.id;

  const load = async () => {
    if (!wsId) return;
    try {
      const [ps, d] = await Promise.all([api(`/api/workspaces/${wsId}/projects`), api(`/api/workspaces/${wsId}`)]);
      setProjects(ps); setDetail(d); setErr(null);
    } catch (e) { setErr(e.message); }
  };
  useEffect(() => { setProjects(null); load(); }, [wsId]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (nav?.projectId) setOpenId(nav.projectId); }, [nav]);

  if (!wsId) {
    return (
      <div className="mx-auto max-w-6xl px-4 py-8 sm:px-8">
        <div className="card flex flex-col items-center py-16 text-center">
          <FolderKanban size={36} className="text-line" />
          <h2 className="mt-4 text-xl font-extrabold">No workspace selected</h2>
          <p className="mt-1 text-sm text-body">Projects live inside a workspace.</p>
          <button className="btn-primary mt-4" onClick={() => goTo("workspaces")}>Go to Workspaces <ArrowRight size={15} /></button>
        </div>
      </div>);
  }
  const owner = detail?.role === "owner";
  const afterChange = async () => { await load(); await refreshWorkspaces(); };

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-8 sm:px-8">
      {openId ? (
        <ProjectPage projectId={openId} workspace={detail} goTo={goTo} onBack={() => setOpenId(null)} onChanged={afterChange} />
      ) : (
        <>
          <PageHeader eyebrow={`${workspace.name} · Projects`} title="Organise the work," accent="together."
            subtitle={owner ? "Create projects for your team. Each one gets its own chat and shared files." : "Projects shared with you in this workspace."}>
            {owner && !creating && <button className="btn-primary" onClick={() => setCreating(true)}><Plus size={15} /> New project</button>}
          </PageHeader>
          {err && <p className="rounded-xl bg-red-50 px-4 py-2.5 text-sm text-red-800">{err}</p>}
          {creating && detail && (
            <div className="card animate-pop">
              <div className="mb-3 flex items-center justify-between font-bold">New project<button onClick={() => setCreating(false)} aria-label="Close"><X size={16} /></button></div>
              <ProjectForm members={detail.members} submitLabel="Create project" onCancel={() => setCreating(false)}
                onSubmit={async (body) => { const p = await api(`/api/workspaces/${wsId}/projects`, { method: "POST", body }); setCreating(false); await afterChange(); setOpenId(p.id); }} />
            </div>)}
          {projects === null ? <div className="flex items-center gap-2 text-sm text-muted"><Loader2 size={15} className="animate-spin" /> Loading projects…</div>
            : projects.length === 0 ? (
              <div className="card flex flex-col items-center py-14 text-center">
                <FolderKanban size={34} className="text-line" />
                <p className="mt-3 text-sm text-body">{owner ? "No projects yet. Create the first one." : "No projects have been shared with you yet."}</p>
              </div>
            ) : (
              <div className="stagger grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
                {projects.map((p) => (
                  <div key={p.id} className="card card-hover flex flex-col">
                    <div className="flex items-start justify-between gap-2">
                      <span className="grid h-10 w-10 place-items-center rounded-xl bg-brand-50 text-brand"><FolderKanban size={19} /></span>
                      <span className="chip inline-flex items-center gap-1">{p.open_to_workspace ? <><Globe2 size={11} /> Workspace</> : <><Lock size={11} /> Private</>}</span>
                    </div>
                    <h3 className="mt-4 text-lg font-bold">{p.name}</h3>
                    <p className="mt-1 line-clamp-3 text-sm text-body">{p.description || "No description yet."}</p>
                    <div className="mt-4 flex items-center gap-2">
                      <div className="flex -space-x-1.5">{p.members.slice(0, 5).map((m) => <Avatar key={m.id} name={m.name} small />)}</div>
                      <span className="meta">{p.member_count} member{p.member_count === 1 ? "" : "s"}</span>
                    </div>
                    <div className="meta mt-1">By {p.created_by.name} · {fmtDate(p.created_at)}</div>
                    <div className="mt-auto flex gap-2 pt-5">
                      <button className="btn-primary flex-1 px-3 py-2 text-[13px]" onClick={() => setOpenId(p.id)}>Open project</button>
                      <button className="btn-ghost px-3 py-2" title="Project chat" onClick={() => goTo("messages", { channelId: `pj-${p.id}` })}><MessageSquare size={15} /></button>
                    </div>
                  </div>))}
              </div>)}
        </>)}
    </div>
  );
}
