import { useEffect, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  GitCommitHorizontal, FileText, PackagePlus, ShieldCheck, ShieldAlert, Loader2, ExternalLink, Check, X, Sparkles,
} from "lucide-react";
import { api } from "../api";

const PREFIX_STYLE = {
  whack: "bg-indigo-50 text-indigo-700", unbreak: "bg-red-50 text-red-700", polish: "bg-pink-50 text-pink-700",
  brainwave: "bg-violet-50 text-violet-700", experiment: "bg-amber-50 text-amber-700", blueprint: "bg-sky-50 text-sky-700",
  scribble: "bg-emerald-50 text-emerald-700", tune: "bg-orange-50 text-orange-700", checkpoint: "bg-teal-50 text-teal-700",
};

function Prefix({ p }) {
  if (!p) return null;
  return <span className={`rounded-md px-1.5 py-0.5 font-mono text-[11px] font-bold ${PREFIX_STYLE[p] || "bg-canvas text-body"}`}>{p}</span>;
}

function Section({ icon: Icon, title, sub, children }) {
  return (
    <div className="rounded-2xl border border-line bg-white p-4">
      <div className="flex items-start gap-3">
        <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-brand-50 text-brand"><Icon size={17} /></span>
        <div className="min-w-0 flex-1">
          <div className="font-bold text-ink">{title}</div>
          <p className="text-xs leading-relaxed text-body">{sub}</p>
        </div>
      </div>
      <div className="mt-3">{children}</div>
    </div>
  );
}

export default function WhackiestPanel({ repo }) {
  const enc = encodeURIComponent(repo);
  const [status, setStatus] = useState(null);
  const [statusErr, setStatusErr] = useState(null);
  const [commits, setCommits] = useState(null);
  const [busy, setBusy] = useState(null);
  const [err, setErr] = useState(null);
  const [problem, setProblem] = useState("");
  const [preview, setPreview] = useState(null);
  const [committed, setCommitted] = useState(null);
  const [confirmInstall, setConfirmInstall] = useState(false);
  const [installed, setInstalled] = useState(null);

  useEffect(() => {
    setStatus(null); setStatusErr(null); setCommits(null); setPreview(null); setCommitted(null); setInstalled(null); setErr(null);
    api(`/api/github/whackiest/status?repo=${enc}`).then(setStatus).catch((e) => setStatusErr(e.message));
  }, [enc]);

  async function run(key, fn) {
    setBusy(key); setErr(null);
    try { await fn(); } catch (e) { setErr({ key, message: e.message }); }
    setBusy(null);
  }
  const missingWorkflow = status?.missing?.some((m) => m.scope === "workflow");

  return (
    <div className="space-y-3 border-t border-line pt-4">
      <div>
        <div className="eyebrow"><span className="eyebrow-dot" />wHACKiest · Brownie Challenge 1</div>
        <h3 className="mt-1 text-lg font-extrabold tracking-tight">Commit convention & README generator</h3>
      </div>

      {/* permission check */}
      {statusErr && <p className="rounded-xl bg-amber-50 px-3 py-2 text-xs text-amber-800">{statusErr}</p>}
      {status && (
        <div className={`rounded-xl px-3 py-2.5 text-xs ${status.missing.length ? "bg-amber-50 text-amber-900" : "bg-emerald-50 text-emerald-800"}`}>
          <div className="flex items-center gap-2 font-semibold">
            {status.missing.length ? <ShieldAlert size={14} /> : <ShieldCheck size={14} />}
            GitHub permissions: {status.scopes.join(", ") || "none"}
          </div>
          {missingWorkflow && (
            <p className="mt-1 leading-relaxed">
              Missing <b>workflow</b>, which is needed to add the README GitHub Action. In Descope → Outbound Apps → GitHub, add the
              <code className="mx-1 rounded bg-white/70 px-1">workflow</code> scope, then reconnect GitHub on Overview.
              The commit hooks can be installed without it.
            </p>)}
          {status.installed && <p className="mt-1">✓ The kit is already installed in this repository.</p>}
        </div>)}

      {/* classify commits */}
      <Section icon={GitCommitHorizontal} title="Classify recent commits"
        sub="Checks existing commit messages against the convention and suggests a compliant prefix for each.">
        <button className="btn-ghost px-3 py-2 text-[13px]" disabled={busy === "commits"}
          onClick={() => run("commits", async () => setCommits(await api(`/api/github/whackiest/commits?repo=${enc}&limit=10`)))}>
          {busy === "commits" ? <Loader2 className="animate-spin" size={14} /> : <GitCommitHorizontal size={14} />} Analyse commits
        </button>
        {err?.key === "commits" && <p className="mt-2 text-xs text-red-700">{err.message}</p>}
        {commits && commits.length === 0 && <p className="mt-2 text-xs text-muted">No commits yet.</p>}
        {commits && commits.length > 0 && (
          <div className="mt-3 space-y-1.5">
            <div className="meta">{commits.filter((c) => c.compliant).length} of {commits.length} already follow the convention</div>
            {commits.map((c) => (
              <div key={c.sha} className="rounded-lg border border-line px-3 py-2 text-xs">
                <div className="flex items-center gap-2">
                  <a href={c.url} target="_blank" rel="noreferrer" className="font-mono text-brand">{c.sha}</a>
                  {c.compliant ? <Check size={13} className="text-emerald-500" /> : <Prefix p={c.prefix} />}
                  <span className={`min-w-0 flex-1 truncate ${c.compliant ? "text-ink" : "text-muted line-through"}`}>{c.original}</span>
                </div>
                {!c.compliant && c.suggested && (
                  <div className="mt-1 pl-14 font-mono text-[12px] text-ink">→ {c.suggested}
                    {c.alternatives?.length > 0 && <span className="ml-2 font-sans text-muted">(or {c.alternatives.join(", ")})</span>}
                  </div>)}
              </div>))}
          </div>)}
      </Section>

      {/* README */}
      <Section icon={FileText} title="Personalised README"
        sub="Reads the problem statement and the code, detects the project type and writes sections that fit it. Your existing docs are kept.">
        <textarea value={problem} onChange={(e) => setProblem(e.target.value)} rows={2}
          placeholder="Hackathon problem statement (optional, otherwise PROBLEM_STATEMENT.md or the repo description is used)"
          className="field w-full resize-y text-[13px]" />
        <div className="mt-2 flex flex-wrap gap-2">
          <button className="btn-primary px-3 py-2 text-[13px]" disabled={busy === "preview"}
            onClick={() => run("preview", async () => { setCommitted(null); setPreview(await api("/api/github/whackiest/readme/preview", { method: "POST", body: { repo, problem_statement: problem || null } })); })}>
            {busy === "preview" ? <Loader2 className="animate-spin" size={14} /> : <Sparkles size={14} />} {busy === "preview" ? "Analysing repository…" : "Generate preview"}
          </button>
        </div>
        {err?.key === "preview" && <p className="mt-2 text-xs text-red-700">{err.message}</p>}
        {preview && (
          <div className="mt-3 space-y-2">
            <div className="flex flex-wrap items-center gap-1.5 text-xs">
              <span className="rounded-full bg-brand px-2.5 py-1 font-semibold text-white">{preview.category_label}</span>
              {preview.technologies.slice(0, 8).map((t) => <span key={t} className="chip">{t}</span>)}
              <span className="meta ml-auto">{preview.mode === "ai" ? "Written with AI" : "Built from detected facts"}</span>
            </div>
            <div className="prose-chat max-h-96 overflow-y-auto rounded-xl border border-line bg-canvas p-4 text-[13px]">
              <ReactMarkdown remarkPlugins={[remarkGfm]}>{preview.readme.replace(/<!--[\s\S]*?-->/g, "")}</ReactMarkdown>
            </div>
            {committed ? (
              <div className="flex items-center justify-between rounded-xl bg-emerald-50 px-3 py-2 text-xs text-emerald-800">
                <span>README committed ({committed.commit}).</span>
                <a href={committed.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-semibold underline">Open <ExternalLink size={11} /></a>
              </div>
            ) : (
              <div className="flex gap-2">
                <button className="btn-primary px-3 py-2 text-[13px]" disabled={busy === "commit"}
                  onClick={() => run("commit", async () => setCommitted(await api("/api/github/whackiest/readme/commit", { method: "POST", body: { repo, content: preview.readme } })))}>
                  {busy === "commit" ? <Loader2 className="animate-spin" size={14} /> : <Check size={14} />} Commit to {repo.split("/")[1]}
                </button>
                <button className="btn-ghost px-3 py-2 text-[13px]" onClick={() => setPreview(null)}><X size={14} /> Discard</button>
              </div>)}
            {err?.key === "commit" && <p className="text-xs text-red-700">{err.message}</p>}
          </div>)}
      </Section>

      {/* install */}
      <Section icon={PackagePlus} title="Install into this repository"
        sub="Adds the commit hooks and the README GitHub Action in one commit, so every push keeps the README current.">
        {installed ? (
          <div className="space-y-1 rounded-xl bg-emerald-50 px-3 py-2.5 text-xs text-emerald-800">
            <div className="flex items-center justify-between">
              <span>Installed in commit {installed.commit} on {installed.branch}{installed.workflow_installed ? "" : " (hooks only; README Action needs the workflow permission)"}.</span>
              <a href={installed.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-semibold underline">View <ExternalLink size={11} /></a>
            </div>
            <div>Next, each developer runs once: <code className="rounded bg-white/70 px-1">python .whackiest/whackiest_commit.py install</code></div>
          </div>
        ) : confirmInstall ? (
          <div className="rounded-xl border border-brand-100 bg-brand-50/60 p-3 text-xs text-ink">
            <p>This adds a commit to <b>{repo}</b> on its default branch with <code>.whackiest/</code>
              {missingWorkflow ? " (the README Action will be skipped until the workflow permission is granted)" : " and .github/workflows/whackiest-readme.yml"}
              {problem ? " and PROBLEM_STATEMENT.md" : ""}.</p>
            <div className="mt-2 flex gap-2">
              <button className="btn-primary px-3 py-1.5 text-[13px]" disabled={busy === "install"}
                onClick={() => run("install", async () => { setInstalled(await api("/api/github/whackiest/install", { method: "POST", body: { repo, problem_statement: problem || null } })); setConfirmInstall(false); })}>
                {busy === "install" ? <Loader2 className="animate-spin" size={14} /> : <Check size={14} />} Install
              </button>
              <button className="btn-ghost px-3 py-1.5 text-[13px]" onClick={() => setConfirmInstall(false)}>Cancel</button>
            </div>
          </div>
        ) : (
          <button className="btn-ghost px-3 py-2 text-[13px]" onClick={() => setConfirmInstall(true)}>
            <PackagePlus size={14} /> {status?.installed ? "Update kit" : "Install kit"}
          </button>)}
        {err?.key === "install" && <p className="mt-2 text-xs text-red-700">{err.message}</p>}
      </Section>
    </div>
  );
}
