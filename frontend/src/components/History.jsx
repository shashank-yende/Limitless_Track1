import { useEffect, useMemo, useRef, useState } from "react";
import {
  X, Search, Pin, PinOff, Archive, ArchiveRestore, Trash2, Pencil, MoreHorizontal, Plus, MessageSquare, Loader2, Check,
} from "lucide-react";
import { api } from "../api";

export function timeAgo(iso) {
  const d = new Date(iso);
  const s = (Date.now() - d.getTime()) / 1000;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  if (s < 7 * 86400) return d.toLocaleDateString(undefined, { weekday: "short" });
  return d.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

function groupOf(c) {
  if (c.pinned) return "Pinned";
  const d = new Date(c.updated_at);
  const today = new Date(); today.setHours(0, 0, 0, 0);
  const diff = (today - new Date(d.getFullYear(), d.getMonth(), d.getDate())) / 86400000;
  if (diff <= 0) return "Today";
  if (diff === 1) return "Yesterday";
  if (diff <= 7) return "Previous 7 days";
  return "Earlier";
}
const GROUPS = ["Pinned", "Today", "Yesterday", "Previous 7 days", "Earlier"];

/** Hook that owns the conversation list and the management actions. */
export function useConversations() {
  const [active, setActive] = useState([]);
  const [archived, setArchived] = useState([]);
  const [loaded, setLoaded] = useState(false);
  const reload = async () => {
    try {
      const [a, b] = await Promise.all([api("/api/chat/conversations"), api("/api/chat/conversations?archived=true")]);
      setActive(a); setArchived(b);
    } catch (e) { console.error(e); }
    setLoaded(true);
  };
  useEffect(() => { reload(); }, []);
  const patch = async (id, body) => { await api(`/api/chat/conversations/${id}`, { method: "PATCH", body }); await reload(); };
  const remove = async (id) => { await api(`/api/chat/conversations/${id}`, { method: "DELETE" }); await reload(); };
  return { active, archived, loaded, reload, patch, remove };
}

/** ⋯ menu with Pin / Rename / Archive / Delete, shared by the drawer and the chat header. */
export function ConversationMenu({ conv, onPatch, onDelete, onRename, align = "right" }) {
  const [open, setOpen] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const ref = useRef(null);
  useEffect(() => {
    if (!open) return;
    const close = (e) => { if (ref.current && !ref.current.contains(e.target)) { setOpen(false); setConfirm(false); } };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, [open]);
  const act = async (fn) => { setBusy(true); try { await fn(); } catch (e) { alert(e.message); } setBusy(false); setOpen(false); setConfirm(false); };
  const item = "flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-[13px] text-ink hover:bg-canvas";
  return (
    <div className="relative" ref={ref} onClick={(e) => e.stopPropagation()}>
      <button type="button" aria-label="Conversation options" onClick={() => setOpen((o) => !o)}
        className="grid h-7 w-7 place-items-center rounded-lg text-muted hover:bg-white hover:text-ink">
        {busy ? <Loader2 size={14} className="animate-spin" /> : <MoreHorizontal size={16} />}
      </button>
      {open && (
        <div className={`animate-pop absolute top-8 z-30 w-52 rounded-xl border border-line bg-white p-1.5 shadow-[0_16px_40px_-12px_rgba(29,33,51,0.35)] ${align === "right" ? "right-0" : "left-0"}`}>
          {confirm ? (
            <div className="p-2">
              <p className="text-[13px] font-semibold text-ink">Delete this conversation?</p>
              <p className="mt-1 text-xs text-body">All its messages are removed for good. This can't be undone.</p>
              <div className="mt-3 flex gap-2">
                <button className="flex-1 rounded-lg bg-red-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-red-700"
                  onClick={() => act(() => onDelete(conv.id))}>Delete</button>
                <button className="flex-1 rounded-lg border border-line px-3 py-1.5 text-xs font-semibold text-ink hover:bg-canvas"
                  onClick={() => setConfirm(false)}>Cancel</button>
              </div>
            </div>
          ) : (
            <>
              {!conv.archived && (
                <button className={item} onClick={() => act(() => onPatch(conv.id, { pinned: !conv.pinned }))}>
                  {conv.pinned ? <PinOff size={15} /> : <Pin size={15} />} {conv.pinned ? "Unpin" : "Pin to top"}
                </button>)}
              <button className={item} onClick={() => { setOpen(false); onRename(conv); }}><Pencil size={15} /> Rename</button>
              <button className={item} onClick={() => act(() => onPatch(conv.id, { archived: !conv.archived }))}>
                {conv.archived ? <ArchiveRestore size={15} /> : <Archive size={15} />} {conv.archived ? "Restore from archive" : "Archive"}
              </button>
              <div className="my-1 h-px bg-line" />
              <button className={`${item} text-red-600 hover:bg-red-50`} onClick={() => setConfirm(true)}><Trash2 size={15} /> Delete</button>
            </>)}
        </div>)}
    </div>
  );
}

export function RenameField({ initial, onSave, onCancel }) {
  const [v, setV] = useState(initial);
  const [busy, setBusy] = useState(false);
  const save = async () => {
    if (!v.trim() || v.trim() === initial) return onCancel();
    setBusy(true);
    try { await onSave(v.trim()); } catch (e) { alert(e.message); }
    setBusy(false);
  };
  return (
    <form className="flex items-center gap-1" onSubmit={(e) => { e.preventDefault(); save(); }} onClick={(e) => e.stopPropagation()}>
      <input autoFocus value={v} onChange={(e) => setV(e.target.value)} maxLength={120}
        onKeyDown={(e) => { if (e.key === "Escape") onCancel(); }}
        className="min-w-0 flex-1 rounded-lg border border-brand bg-white px-2 py-1 text-[13px] text-ink outline-none ring-4 ring-brand-50" />
      <button type="submit" className="grid h-7 w-7 place-items-center rounded-lg bg-brand text-white" aria-label="Save">
        {busy ? <Loader2 size={13} className="animate-spin" /> : <Check size={14} />}
      </button>
      <button type="button" onClick={onCancel} className="grid h-7 w-7 place-items-center rounded-lg text-muted hover:bg-canvas" aria-label="Cancel"><X size={14} /></button>
    </form>
  );
}

export default function HistoryDrawer({ open, onClose, store, currentId, onSelect, onNew, onDeleted }) {
  const [tab, setTab] = useState("active");
  const [q, setQ] = useState("");
  const [renaming, setRenaming] = useState(null);
  const searchRef = useRef(null);

  useEffect(() => {
    if (!open) return;
    store.reload();
    setTimeout(() => searchRef.current?.focus(), 50);
    const onKey = (e) => { if (e.key === "Escape" && !renaming) onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]); // eslint-disable-line react-hooks/exhaustive-deps

  const list = tab === "active" ? store.active : store.archived;
  const filtered = useMemo(() => {
    const term = q.trim().toLowerCase();
    return term ? list.filter((c) => `${c.title} ${c.preview}`.toLowerCase().includes(term)) : list;
  }, [list, q]);
  const grouped = useMemo(() => {
    const g = {};
    for (const c of filtered) (g[tab === "active" ? groupOf(c) : "Archived"] ||= []).push(c);
    return g;
  }, [filtered, tab]);
  const order = tab === "active" ? GROUPS : ["Archived"];

  const remove = async (id) => { await store.remove(id); onDeleted?.(id); };

  return (
    <>
      <div className={`absolute inset-0 z-20 bg-ink/20 backdrop-blur-[1px] transition-opacity ${open ? "opacity-100" : "pointer-events-none opacity-0"}`}
        onClick={onClose} />
      <aside aria-hidden={!open}
        className={`absolute inset-y-0 left-0 z-30 flex w-[380px] max-w-[92%] flex-col border-r border-line bg-white shadow-[16px_0_40px_-20px_rgba(29,33,51,0.35)] transition-transform duration-200 ${open ? "translate-x-0" : "-translate-x-full"}`}>
        <div className="flex items-center justify-between px-5 pb-3 pt-5">
          <div>
            <div className="eyebrow"><span className="eyebrow-dot" />Conversations</div>
            <h2 className="mt-1 text-xl font-extrabold tracking-tight">History</h2>
          </div>
          <button onClick={onClose} aria-label="Close history" className="grid h-9 w-9 place-items-center rounded-xl text-muted hover:bg-canvas hover:text-ink"><X size={18} /></button>
        </div>

        <div className="space-y-3 px-5">
          <div className="relative">
            <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
            <input ref={searchRef} value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search conversations"
              className="field w-full py-2 pl-9 text-[13px]" />
          </div>
          <div className="grid grid-cols-2 gap-1 rounded-xl border border-line bg-canvas p-1 text-[13px] font-semibold">
            {[["active", "Active", store.active.length], ["archived", "Archived", store.archived.length]].map(([id, label, n]) => (
              <button key={id} onClick={() => setTab(id)}
                className={`flex items-center justify-center gap-2 rounded-lg py-1.5 transition ${tab === id ? "bg-white text-brand shadow-sm" : "text-body hover:text-ink"}`}>
                {label} <span className={`rounded-full px-1.5 text-[11px] ${tab === id ? "bg-brand-50" : "bg-white"}`}>{n}</span>
              </button>))}
          </div>
        </div>

        <div className="mt-3 min-h-0 flex-1 overflow-y-auto px-3 pb-3">
          {!store.loaded && <div className="flex items-center gap-2 px-2 py-6 text-sm text-muted"><Loader2 size={15} className="animate-spin" /> Loading…</div>}
          {store.loaded && filtered.length === 0 && (
            <div className="px-4 py-12 text-center">
              <MessageSquare className="mx-auto text-line" size={32} />
              <p className="mt-3 text-sm text-body">
                {q ? "No conversations match your search." : tab === "active" ? "No conversations yet. Start one below." : "Nothing archived."}
              </p>
            </div>)}
          {order.filter((g) => grouped[g]?.length).map((g) => (
            <div key={g} className="mb-3">
              <div className="flex items-center gap-1.5 px-2 pb-1 pt-2 text-[10px] font-bold uppercase tracking-[0.18em] text-muted">
                {g === "Pinned" && <Pin size={10} />}{g}
              </div>
              {grouped[g].map((c) => {
                const current = c.id === currentId;
                return (
                  <div key={c.id} role="button" tabIndex={0}
                    onClick={() => { if (!renaming) { onSelect(c); onClose(); } }}
                    onKeyDown={(e) => { if (e.key === "Enter" && !renaming) { onSelect(c); onClose(); } }}
                    className={`group relative mb-0.5 cursor-pointer rounded-xl px-3 py-2.5 transition ${current ? "bg-brand-50 ring-1 ring-brand-100" : "hover:bg-canvas"}`}>
                    {renaming === c.id ? (
                      <RenameField initial={c.title} onCancel={() => setRenaming(null)}
                        onSave={async (title) => { await store.patch(c.id, { title }); setRenaming(null); }} />
                    ) : (
                      <div className="flex items-start gap-2">
                        <div className="min-w-0 flex-1">
                          <div className={`truncate text-[13px] ${current ? "font-bold text-brand" : "font-semibold text-ink"}`}>{c.title}</div>
                          {c.preview && <div className="mt-0.5 line-clamp-1 text-xs text-muted">{c.preview}</div>}
                          <div className="mt-1 text-[11px] text-muted">{timeAgo(c.updated_at)} · {Math.ceil(c.messages / 2)} {Math.ceil(c.messages / 2) === 1 ? "question" : "questions"}</div>
                        </div>
                        <div className="opacity-100 transition sm:opacity-0 sm:group-hover:opacity-100 sm:group-focus-within:opacity-100">
                          <ConversationMenu conv={c} onPatch={store.patch} onDelete={remove} onRename={(x) => setRenaming(x.id)} />
                        </div>
                      </div>)}
                  </div>);
              })}
            </div>))}
        </div>

        <div className="border-t border-line p-4">
          <button className="btn-primary w-full" onClick={() => { onNew(); onClose(); }}><Plus size={15} /> New conversation</button>
        </div>
      </aside>
    </>
  );
}
