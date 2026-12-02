import { useCallback, useEffect, useState } from "react";
import { Descope, useDescope, useSession, useUser } from "@descope/react-sdk";
import {
  Bot, LayoutDashboard, FolderGit2, CheckCircle2, LogOut, ArrowRight, Github, HardDrive, Slack,
  ShieldCheck, Database, Brain, Zap, MessageSquareText, Inbox, KeyRound, Lock, Menu, X, Mail, CalendarDays,
  Building2, FolderKanban, MessagesSquare, ChevronsUpDown, Crown, Plus, Gauge,
} from "lucide-react";
import { api } from "./api";
import Dashboard from "./components/Dashboard";
import Chat from "./components/Chat";
import Sources from "./components/Sources";
import Actions from "./components/Actions";
import Workspaces from "./components/Workspaces";
import Projects from "./components/Projects";
import Messages from "./components/Messages";
import Observability from "./components/Observability";
import { Logo } from "./components/ui";

const TABS = [
  { id: "dashboard", label: "Dashboard", Icon: LayoutDashboard },
  { id: "chat", label: "AI Assistant", Icon: Bot },
  { id: "workspaces", label: "Workspaces", Icon: Building2 },
  { id: "projects", label: "Projects", Icon: FolderKanban },
  { id: "messages", label: "Messages", Icon: MessagesSquare },
  { id: "sources", label: "Sources", Icon: FolderGit2 },
  { id: "actions", label: "Actions & Feedback", Icon: CheckCircle2 },
  { id: "observability", label: "Observability", Icon: Gauge },
];
const NAV_GROUPS = [
  { label: "Overview", items: ["dashboard", "chat"] },
  { label: "Collaborate", items: ["workspaces", "projects", "messages"] },
  { label: "Tools", items: ["sources", "actions", "observability"] },
];
const APPS = [["github", Github, "GitHub"], ["gdrive", HardDrive, "Google Drive"], ["slack", Slack, "Slack"],
  ["gmail", Mail, "Gmail"], ["gcalendar", CalendarDays, "Google Calendar"]];

export default function App() {
  const { isAuthenticated, isSessionLoading } = useSession();
  if (isSessionLoading) {
    return (
      <div className="grid h-screen place-items-center">
        <div className="flex items-center gap-3 text-sm text-muted"><Logo /> Loading workspace…</div>
      </div>);
  }
  if (window.location.pathname.startsWith("/observability")) {
    return (
      <div className="min-h-screen bg-canvas p-4 sm:p-8">
        <a href="/" className="mb-4 inline-flex items-center gap-2 text-sm font-semibold text-body"><Logo /> Sahakarya</a>
        <Observability />
      </div>);
  }
  return isAuthenticated ? <Shell /> : <Landing />;
}

/* ----------------------------------------------------------------- landing */
const STAGES = [
  { n: "01", t: "Input", d: "Team activity, conversations or a request enters through the dashboard.", Icon: Inbox },
  { n: "02", t: "Context", d: "MCP connectors gather code, docs and conversations from your tools.", Icon: Database },
  { n: "03", t: "Processing", d: "Content is chunked, embedded and ranked with vector search.", Icon: MessageSquareText },
  { n: "04", t: "Reasoning", d: "Gemini or OpenAI understands intent and plans tool calls.", Icon: Brain },
  { n: "05", t: "Action", d: "Reads run instantly; anything that writes waits for your approval.", Icon: Zap },
  { n: "06", t: "Feedback", d: "Results flow back to the dashboard and the connected workflow.", Icon: CheckCircle2 },
];

const INTEGRATIONS = [
  { name: "GitHub", Icon: Github, d: "Repositories, commits, issues, pull requests and notifications.", tags: ["repo", "notifications", "read"] },
  { name: "Google Drive", Icon: HardDrive, d: "Docs, Sheets and Slides read as text; new docs created on request.", tags: ["drive"] },
  { name: "Slack", Icon: Slack, d: "Channel history, members and approved posts to your team.", tags: ["channels", "chat:write"] },
  { name: "Gmail", Icon: Mail, d: "Search and read email threads; drafts and sends only after approval.", tags: ["readonly", "compose"] },
  { name: "Google Calendar", Icon: CalendarDays, d: "See what's coming up and schedule meetings with Meet links.", tags: ["events"] },
];

function Landing() {
  const [menu, setMenu] = useState(false);
  const links = [["How it works", "#how"], ["Integrations", "#integrations"], ["Security", "#security"]];
  return (
    <div className="min-h-screen">
      {/* nav */}
      <header className="sticky top-0 z-30 border-b border-line/70 bg-canvas/80 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-4 sm:px-6">
          <a href="#top"><Logo /></a>
          <nav className="hidden items-center gap-8 text-sm font-medium text-body md:flex">
            {links.map(([l, h]) => <a key={h} href={h} className="hover:text-ink">{l}</a>)}
          </nav>
          <div className="hidden md:block"><a href="#signin" className="btn-primary">Sign in <ArrowRight size={16} /></a></div>
          <button className="md:hidden" onClick={() => setMenu(!menu)} aria-label="Menu">{menu ? <X /> : <Menu />}</button>
        </div>
        {menu && (
          <div className="border-t border-line bg-white px-4 py-3 md:hidden">
            {links.map(([l, h]) => <a key={h} href={h} onClick={() => setMenu(false)} className="block py-2 text-sm font-medium text-body">{l}</a>)}
            <a href="#signin" onClick={() => setMenu(false)} className="btn-primary mt-2 w-full">Sign in</a>
          </div>)}
      </header>

      {/* hero */}
      <section id="top" className="mx-auto max-w-6xl px-4 pt-10 sm:px-6 md:pt-16">
        <div className="relative overflow-hidden rounded-[28px] border border-line bg-gradient-to-br from-white via-white to-brand-50/60 px-6 py-14 shadow-[0_20px_60px_-30px_rgba(29,33,51,0.25)] sm:px-12 md:py-20">
          <div className="rings -right-40 -top-40 h-[560px] w-[560px]" />
          <div className="rings -bottom-56 right-40 h-[380px] w-[380px] opacity-60" />
          <div className="relative grid items-center gap-12 lg:grid-cols-[1.25fr_1fr]">
            <div>
              <div className="eyebrow"><span className="eyebrow-dot" />LIMITLESS · wHACKiest 2026</div>
              <h1 className="mt-5 text-[44px] font-extrabold leading-[1.03] tracking-[-0.03em] text-ink sm:text-6xl xl:text-[68px]">
                Connecting context.<br /><span className="text-brand">Enabling action.</span>
              </h1>
              <p className="mt-6 max-w-xl text-lg leading-relaxed text-body">
                Shared project knowledge, gathered from the tools your team already uses, and carried
                forward into work you can act on.
              </p>
              <div className="mt-8 flex flex-wrap gap-3">
                <a href="#signin" className="btn-primary px-6 py-3">Get started <ArrowRight size={16} /></a>
                <a href="#how" className="btn-ghost px-6 py-3">See how it works</a>
              </div>
              <div className="mt-10 flex flex-wrap items-center gap-4">
                <span className="text-[11px] font-bold uppercase tracking-[0.18em] text-brand">Make MCP Matter</span>
                <span className="hidden h-4 w-px bg-line sm:block" />
                <span className="meta">GitHub · Drive · Slack · Gmail · Calendar</span>
                <span className="hidden h-4 w-px bg-line sm:block" />
                <span className="meta">Secured by Descope</span>
              </div>
            </div>
            <div id="signin" className="scroll-mt-28">
              <div className="rounded-3xl border border-line bg-white p-2 shadow-[0_24px_60px_-28px_rgba(29,33,51,0.35)]">
                <div className="px-5 pb-1 pt-5">
                  <div className="eyebrow"><span className="eyebrow-dot" />Workspace access</div>
                  <h2 className="mt-2 text-xl font-bold text-ink">Sign in to Sahakarya</h2>
                </div>
                <Descope flowId={import.meta.env.VITE_DESCOPE_FLOW_ID || "sign-up-or-in"} theme="light"
                  onError={(e) => console.error("Descope login error", e)} />
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* stats strip */}
      <section className="mx-auto max-w-6xl px-4 py-12 sm:px-6">
        <div className="grid grid-cols-2 gap-6 md:grid-cols-4">
          {[["5", "Connected tools"], ["24", "MCP tools"], ["2", "AI models"], ["100%", "Human-approved writes"]].map(([v, l]) => (
            <div key={l} className="border-l-2 border-brand-100 pl-4">
              <div className="text-3xl font-extrabold tracking-tight text-ink">{v}</div>
              <div className="meta mt-1">{l}</div>
            </div>))}
        </div>
      </section>

      {/* how it works */}
      <section id="how" className="mx-auto max-w-6xl scroll-mt-24 px-4 py-16 sm:px-6">
        <SectionTitle eyebrow="Process flow" title="From scattered signals" accent="to decisions." sub="Six stages turn what's happening across your tools into answers and actions — with you in control at every write." />
        <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {STAGES.map(({ n, t, d, Icon }, i) => (
            <div key={n} className={`card relative overflow-hidden ${i === 4 ? "border-brand-100 bg-brand-50/60" : ""}`}>
              <div className="flex items-center justify-between">
                <span className="grid h-10 w-10 place-items-center rounded-xl bg-brand-50 text-brand"><Icon size={20} /></span>
                <span className="text-sm font-bold tracking-wider text-muted">{n}</span>
              </div>
              <h3 className="mt-5 text-lg font-bold text-ink">{t}</h3>
              <p className="mt-1.5 text-sm leading-relaxed text-body">{d}</p>
            </div>))}
        </div>
      </section>

      {/* integrations */}
      <section id="integrations" className="mx-auto max-w-6xl scroll-mt-24 px-4 py-16 sm:px-6">
        <SectionTitle eyebrow="Integrations" title="Works with the tools" accent="you already use." sub="Each tool is a Descope Outbound App. Connect once with OAuth; Sahakarya never sees your passwords." />
        <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {INTEGRATIONS.map(({ name, Icon, d, tags }) => (
            <div key={name} className="card">
              <span className="grid h-12 w-12 place-items-center rounded-2xl border border-line bg-canvas text-ink"><Icon size={22} /></span>
              <h3 className="mt-5 text-lg font-bold">{name}</h3>
              <p className="mt-1.5 text-sm leading-relaxed text-body">{d}</p>
              <div className="mt-4 flex flex-wrap gap-1.5">{tags.map((t) => <span key={t} className="chip">{t}</span>)}</div>
            </div>))}
        </div>
      </section>

      {/* security */}
      <section id="security" className="mx-auto max-w-6xl scroll-mt-24 px-4 py-16 sm:px-6">
        <div className="relative overflow-hidden rounded-[28px] bg-ink px-8 py-14 text-white sm:px-12">
          <div className="rings -right-32 -top-32 h-[420px] w-[420px] opacity-70" />
          <div className="relative grid gap-10 lg:grid-cols-2">
            <div>
              <div className="eyebrow text-brand-100"><span className="h-2 w-2 rounded-full bg-brand-100" />Security</div>
              <h2 className="mt-4 text-4xl font-extrabold leading-tight tracking-tight">Your tokens stay<br /><span className="text-[#a5a5ff]">on the server.</span></h2>
              <p className="mt-4 max-w-md text-[15px] leading-relaxed text-white/70">Sessions are verified against Descope's signing keys on every request. Provider tokens are fetched server-side per user and never reach the browser.</p>
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              {[[ShieldCheck, "Verified sessions", "JWT signature checked on each API call."], [KeyRound, "Outbound Apps", "Per-user OAuth tokens managed by Descope."],
                [Lock, "Approval gate", "Issues, posts and docs run only after you approve."], [Database, "Your context", "Synced data stays scoped to your account."]].map(([I, t, d]) => (
                <div key={t} className="rounded-2xl border border-white/10 bg-white/5 p-5">
                  <I size={20} className="text-[#a5a5ff]" />
                  <div className="mt-3 font-semibold">{t}</div>
                  <div className="mt-1 text-sm text-white/60">{d}</div>
                </div>))}
            </div>
          </div>
        </div>
      </section>

      <footer className="border-t border-line">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-4 py-8 sm:px-6">
          <Logo />
          <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
            <a href="/privacy.html" className="text-sm font-semibold text-body hover:text-brand">Privacy Policy</a>
            <a href="/terms.html" className="text-sm font-semibold text-body hover:text-brand">Terms of Service</a>
              <a href="/observability" className="text-sm font-semibold text-body hover:text-brand">Live status</a>
            <span className="meta">wHACKiest 2026 · Team LIMITLESS · Track: Make MCP Matter</span>
          </div>
        </div>
      </footer>
    </div>
  );
}

function SectionTitle({ eyebrow, title, accent, sub }) {
  return (
    <div className="max-w-2xl">
      <div className="eyebrow"><span className="eyebrow-dot" />{eyebrow}</div>
      <h2 className="mt-3 text-4xl font-extrabold leading-tight tracking-tight text-ink">{title} <span className="text-brand">{accent}</span></h2>
      <p className="mt-3 text-[15px] leading-relaxed text-body">{sub}</p>
    </div>
  );
}

/* ------------------------------------------------------------------- shell */
function WorkspaceSwitcher({ workspaces, activeId, setActive, goTo }) {
  const [open, setOpen] = useState(false);
  const active = workspaces.find((w) => w.id === activeId);
  if (!workspaces.length) return null; // nothing to switch between yet
  return (
    <div className="relative">
      <button onClick={() => setOpen((o) => !o)} aria-expanded={open}
        className={`flex w-full items-center gap-2.5 rounded-xl border px-3 py-2.5 text-left transition ${open ? "border-brand bg-white ring-4 ring-brand-50" : "border-line bg-canvas hover:border-brand-100 hover:bg-white"}`}>
        <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-gradient-to-br from-brand to-[#8b8bff] text-sm font-extrabold text-white shadow-sm">{active ? active.name[0].toUpperCase() : "?"}</span>
        <div className="min-w-0 flex-1">
          <div className="truncate text-sm font-bold text-ink">{active ? active.name : "Choose a workspace"}</div>
          <div className="truncate text-[11px] text-muted">{active ? `${active.role === "owner" ? "Owner" : "Member"} · ${active.member_count} member${active.member_count === 1 ? "" : "s"}` : `${workspaces.length} available`}</div>
        </div>
        <ChevronsUpDown size={15} className={`shrink-0 text-muted transition-transform ${open ? "rotate-180" : ""}`} />
      </button>
      {open && (
        <>
          <button className="fixed inset-0 z-30 cursor-default" aria-label="Close" onClick={() => setOpen(false)} />
          <div className="animate-pop absolute left-0 right-0 top-full z-40 mt-1.5 rounded-xl border border-line bg-white p-1.5 shadow-[0_16px_40px_-12px_rgba(29,33,51,0.35)]">
            {workspaces.map((w) => (
              <button key={w.id} onClick={() => { setActive(w.id); setOpen(false); }}
                className={`flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-sm ${w.id === activeId ? "bg-brand-50 font-bold text-brand" : "text-ink hover:bg-canvas"}`}>
                <span className="grid h-6 w-6 shrink-0 place-items-center rounded-md bg-brand-100 text-[11px] font-bold text-brand">{w.name[0].toUpperCase()}</span>
                <span className="flex-1 truncate">{w.name}</span>
                {w.role === "owner" && <Crown size={12} className="text-amber-500" />}
              </button>))}
            {workspaces.length > 0 && <div className="my-1 h-px bg-line" />}
            <button onClick={() => { setOpen(false); goTo("workspaces"); }} className="flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-sm text-brand hover:bg-brand-50">
              <Plus size={15} /> Create or join a workspace
            </button>
          </div>
        </>)}
    </div>
  );
}

function Shell() {
  const { user } = useUser();
  const { logout } = useDescope();
  const [tab, setTab] = useState(() => { try { return localStorage.getItem("sk_tab") || "dashboard"; } catch { return "dashboard"; } });
  const [nav, setNav] = useState(null);
  const [connections, setConnections] = useState(null);
  const [me, setMe] = useState(null);
  const [navOpen, setNavOpen] = useState(false);
  const [pendingActions, setPendingActions] = useState(0);
  const [workspaces, setWorkspaces] = useState([]);
  const [activeWs, setActiveWsState] = useState(() => { try { return localStorage.getItem("sk_ws") || null; } catch { return null; } });

  const refreshConnections = useCallback(async () => {
    try { setConnections(await api("/api/connections")); } catch (e) { console.error(e); }
  }, []);
  const refreshWorkspaces = useCallback(async () => {
    try {
      const list = await api("/api/workspaces");
      setWorkspaces(list);
      setActiveWsState((cur) => (list.some((w) => w.id === cur) ? cur : list[0]?.id || null));
      return list;
    } catch (e) { console.error(e); return []; }
  }, []);
  const setActiveWs = (id) => setActiveWsState(id);
  const goTo = (t, params = null) => { setTab(t); setNav(params ? { ...params, at: Date.now() } : null); setNavOpen(false); };

  useEffect(() => {
    api("/api/me").then(setMe).catch(console.error);
    refreshConnections();
    refreshWorkspaces();
  }, [refreshConnections, refreshWorkspaces]);
  useEffect(() => { try { localStorage.setItem("sk_tab", tab); } catch { /* ignore */ } }, [tab]);
  useEffect(() => { // keep the Actions badge current as you move around
    api("/api/actions").then((a) => setPendingActions(a.filter((x) => x.status === "pending").length)).catch(() => {});
  }, [tab]);
  useEffect(() => { try { if (activeWs) localStorage.setItem("sk_ws", activeWs); else localStorage.removeItem("sk_ws"); } catch { /* ignore */ } }, [activeWs]);

  const workspace = workspaces.find((w) => w.id === activeWs) || null;
  const connected = connections ? Object.values(connections).filter((c) => c.connected).length : null;
  const name = user?.name || user?.email || "Signed in";
  const initials = name.split(/[\s@.]+/).filter(Boolean).slice(0, 2).map((s) => s[0].toUpperCase()).join("");

  const sidebar = (
    <aside className="flex h-full w-[268px] shrink-0 flex-col border-r border-line bg-white">
      {/* brand */}
      <div className="flex items-center justify-between px-5 pb-4 pt-5">
        <Logo />
        <span className="rounded-md bg-brand-50 px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-brand">Beta</span>
      </div>

      <div className={workspaces.length ? "px-4" : "hidden"}><WorkspaceSwitcher workspaces={workspaces} activeId={activeWs} setActive={setActiveWs} goTo={goTo} /></div>

      {/* navigation */}
      <nav className="mt-4 min-h-0 flex-1 overflow-y-auto px-3 pb-3">
        {NAV_GROUPS.map((group) => (
          <div key={group.label} className="mb-3">
            <div className="px-3 pb-1.5 pt-2 text-[10px] font-bold uppercase tracking-[0.18em] text-muted">{group.label}</div>
            {group.items.map((id) => {
              const { label, Icon } = TABS.find((t) => t.id === id);
              const active = tab === id;
              const badge = id === "actions" ? pendingActions : id === "projects" && workspace ? workspace.project_count : null;
              return (
                <button key={id} onClick={() => goTo(id)} aria-current={active ? "page" : undefined}
                  className={`group relative flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-[13.5px] font-semibold transition-all duration-200 ${active ? "bg-brand-50 text-brand" : "text-body hover:bg-canvas hover:text-ink"}`}>
                  <span className={`absolute left-0 top-1/2 h-5 w-1 -translate-y-1/2 rounded-r-full bg-brand transition-all duration-300 ${active ? "opacity-100" : "scale-y-0 opacity-0"}`} />
                  <Icon size={18} className={`shrink-0 transition-transform duration-200 ${active ? "" : "group-hover:scale-110"}`} />
                  <span className="flex-1 text-left">{label}</span>
                  {badge ? (
                    <span className={`min-w-5 rounded-full px-1.5 py-0.5 text-center text-[10px] font-bold ${id === "actions" ? "bg-amber-500 text-white" : active ? "bg-white text-brand" : "bg-canvas text-muted"}`}>{badge}</span>
                  ) : null}
                </button>);
            })}
          </div>))}
      </nav>

      {/* connected apps */}
      <div className="mx-4 mb-3 rounded-2xl border border-line bg-gradient-to-br from-white to-canvas p-3.5">
        <div className="flex items-center justify-between">
          <span className="text-[10px] font-bold uppercase tracking-[0.18em] text-muted">Connected apps</span>
          <button onClick={() => goTo("dashboard")} className="text-[11px] font-semibold text-brand transition hover:underline">Manage</button>
        </div>
        <div className="mt-2.5 flex justify-between">
          {APPS.map(([id, I, label]) => {
            const c = connections?.[id];
            const on = c?.connected;
            const warn = c?.state === "needs_update";
            return (
              <span key={id} title={on ? `${label} · ${c.account?.value || "connected"}${warn ? " · new permissions available" : ""}` : `${label} · not connected (optional)`}
                className={`relative grid h-9 w-9 place-items-center rounded-xl border transition hover:-translate-y-0.5 ${on ? "border-brand-100 bg-white text-brand shadow-sm" : "border-dashed border-line bg-transparent text-muted/50"}`}>
                <I size={16} />
                {on && <span className={`absolute -right-0.5 -top-0.5 h-2.5 w-2.5 rounded-full ring-2 ring-white ${warn ? "bg-amber-500" : "bg-emerald-500"}`} />}
              </span>);
          })}
        </div>
        <div className="mt-2.5 h-1 overflow-hidden rounded-full bg-line">
          <div className="h-full rounded-full bg-gradient-to-r from-brand to-[#8b8bff] transition-all duration-700" style={{ width: `${((connected || 0) / APPS.length) * 100}%` }} />
        </div>
        <div className="mt-1.5 text-[11px] text-body">{connected === null ? "Checking connections…" : `${connected} of ${APPS.length} connected`}</div>
      </div>

      {/* profile */}
      <div className="border-t border-line p-3">
        <div className="group flex items-center gap-3 rounded-xl p-2 transition hover:bg-canvas">
          <span className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-gradient-to-br from-brand to-[#8b8bff] text-xs font-bold text-white shadow-sm">{initials || "U"}</span>
          <div className="min-w-0 flex-1">
            <div className="truncate text-sm font-semibold text-ink">{user?.name || "Member"}</div>
            <div className="truncate text-[11px] text-muted">{user?.email}</div>
          </div>
          <button className="rounded-lg p-2 text-muted transition hover:bg-white hover:text-red-600" title="Sign out" aria-label="Sign out" onClick={() => logout()}><LogOut size={16} /></button>
        </div>
      </div>
    </aside>
  );

  const full = tab === "chat" || tab === "messages";
  return (
    <div className="flex h-screen">
      <div className="hidden md:flex">{sidebar}</div>
      {navOpen && (
        <div className="fixed inset-0 z-40 flex md:hidden">
          {sidebar}
          <button className="flex-1 bg-ink/30" aria-label="Close menu" onClick={() => setNavOpen(false)} />
        </div>)}
      <main className="flex min-w-0 flex-1 flex-col">
        <div className="flex items-center justify-between border-b border-line bg-white px-4 py-3 md:hidden">
          <Logo />
          <button onClick={() => setNavOpen(true)} aria-label="Menu"><Menu /></button>
        </div>
        <div key={`${tab}:${activeWs}`} className={`page-enter min-h-0 flex-1 ${full ? "overflow-hidden" : "overflow-y-auto"}`}>
          {tab === "dashboard" && <Dashboard connections={connections} refreshConnections={refreshConnections} me={me} goTo={goTo} />}
          {tab === "chat" && <Chat providers={me?.llm_providers || []} connections={connections} workspace={workspace} />}
          {tab === "workspaces" && <Workspaces workspaces={workspaces} activeId={activeWs} setActive={setActiveWs} refreshWorkspaces={refreshWorkspaces} goTo={goTo} me={me} />}
          {tab === "projects" && <Projects key={activeWs} workspace={workspace} nav={nav} goTo={goTo} refreshWorkspaces={refreshWorkspaces} />}
          {tab === "messages" && <Messages key={activeWs} workspace={workspace} nav={nav} goTo={goTo} me={me} />}
          {tab === "sources" && <Sources connections={connections} />}
          {tab === "actions" && <Actions />}
          {tab === "observability" && <Observability />}
        </div>
      </main>
    </div>
  );
}
