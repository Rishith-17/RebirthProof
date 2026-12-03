import { lazy, Suspense, createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { api, Project, Rule } from "./api";
import { Autopsy, Conversion, Rules, Runs, Twin } from "./Core";
import Verification from "./Verification";
import { Adaptive, ApiPlayground, Ask, Docs, GeneratedApp, JobsAI, Planner, Security } from "./Enterprise";
import { DataMigration, Impact, InventoryDemo, PolicyManager, Readiness, TimeMachine } from "./Business";
import CommandCenter from "./CommandCenter";
import Studio from "./Studio";
import PassportViewer from "./Passport";
import DemoGuide from "./Demo";
import Intro from "./Intro";
const DependencyMap = lazy(() => import("./DepMap")); // @xyflow/react is loaded only when the map opens
import { Group, GROUP_META, GROUPS, hashFor, parseHash, Route, RouteId, ROUTES, routeKey } from "./routes";
import Entry from "./Entry";
import Intelligence from "./Intelligence";
import Contracts from "./Contracts";
import MigrationHistory from "./History";
import { ago, Badge, Button, ConfirmHost, cx, Empty, Evidence, Icon, Kbd, Notice, notify, PageHeader, Panel, Skeleton, useNotes } from "./ui";

type Health = { execution: { isolated: boolean; mode: string; java_worker?: boolean }; mode: string; public_demo?: boolean };
export type Ctx = {
  project: Project | null; projects: Project[]; health: Health | null;
  refresh: () => Promise<void>; open: (id: string) => Promise<Project | null>; loadDemo: (kind: DemoKind) => Promise<Project | null>;
  run: (fn: () => Promise<void>) => Promise<void>; busy: boolean;
  go: (id: RouteId, anchor?: string, q?: string) => void;
  target: "python" | "java"; setTarget: (t: "python" | "java") => void;
  replayId: number | null; setReplayId: (n: number | null) => void;
  jobsTick: number; watchJobs: () => void;
};
export type DemoKind = "wholesale" | "payroll" | "inventory" | "security";
const DEMO_NAMES: Record<DemoKind, string> = {
  wholesale: "Wholesale billing demo (bundled)", payroll: "Payroll policy demo (bundled)",
  inventory: "Inventory control demo (bundled)", security: "Security fixtures (bundled, synthetic credentials)",
};
const DEMO_URL: Record<DemoKind, string> = { wholesale: "/api/demo", payroll: "/api/demo/payroll", inventory: "/api/demo/inventory", security: "/api/demo/security" };
export const AppCtx = createContext<Ctx>(null as unknown as Ctx);
export const useApp = () => useContext(AppCtx);

const store = { get: (k: string, d: string) => localStorage.getItem(`rp.${k}`) ?? d, set: (k: string, v: string) => localStorage.setItem(`rp.${k}`, v) };
export const THEMES = [["resurrection", "Resurrection"], ["dark", "Dark"], ["light", "Light"]] as const;
const validTheme = (t: string) => (THEMES.some(([id]) => id === t) ? t : "resurrection");

export default function App() {
  const [health, setHealth] = useState<Health | null>(null);
  const [projects, setProjects] = useState<Project[]>([]);
  const [project, setProject] = useState<Project | null>(null);
  const [loc, setLoc] = useState(parseHash(location.hash));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [theme, setTheme] = useState(validTheme(store.get("theme", "resurrection")));
  const [intro, setIntro] = useState(false);
  const [entry, setEntry] = useState(() => store.get("entered", "") !== "1" && (location.hash === "" || location.hash === "#" || location.hash === "#/"));
  const [collapsed, setCollapsed] = useState(store.get("sidebar", window.innerWidth < 1100 ? "collapsed" : "open") === "collapsed");
  const [palette, setPalette] = useState(false);
  const [settings, setSettings] = useState(false);
  const [demo, setDemo] = useState(store.get("demo", "off") === "on");
  const [target, setTargetState] = useState<"python" | "java">(store.get("target", "python") as "python" | "java");
  const [replayId, setReplayId] = useState<number | null>(null);
  const [jobsTick, setJobsTick] = useState(0);

  useEffect(() => { document.documentElement.dataset.theme = theme; store.set("theme", theme); }, [theme]);
  useEffect(() => { const f = () => { if (window.innerWidth < 1100) setCollapsed(true); }; window.addEventListener("resize", f); return () => window.removeEventListener("resize", f); }, []);
  useEffect(() => { const f = () => setLoc(parseHash(location.hash)); window.addEventListener("hashchange", f); return () => window.removeEventListener("hashchange", f); }, []);
  useEffect(() => { if (loc.anchor) setTimeout(() => document.getElementById(loc.anchor!)?.scrollIntoView({ behavior: "smooth", block: "start" }), 250); }, [loc.id, loc.anchor, project?.id]);

  const refresh = useCallback(async () => { setProjects(await api.get<Project[]>("/api/projects")); }, []);
  const open = useCallback(async (id: string) => {
    try { const p = await api.get<Project>(`/api/projects/${id}`); setProject(p); store.set("project", id); return p; }
    catch { return null; }
  }, []);
  useEffect(() => {
    api.get<Health>("/api/health").then(setHealth).catch(() => setError("API unreachable. Start the server with run.ps1 and reload."));
    refresh().then(() => { const last = store.get("project", ""); if (last) open(last); });
  }, []);

  const run = useCallback(async (fn: () => Promise<void>) => {
    setError(null); setBusy(true);
    try { await fn(); } catch (e) { const m = (e as Error).message; setError(m); notify("bad", "Action failed", m); }
    finally { setBusy(false); setJobsTick((t) => t + 1); }
  }, []);
  const go = useCallback((id: RouteId, anchor?: string, q?: string) => { location.hash = hashFor(id, anchor, q); }, []);
  const loadDemo = useCallback(async (kind: DemoKind) => {
    const list = await api.get<Project[]>("/api/projects");
    const existing = list.find((p) => p.name === DEMO_NAMES[kind]);
    const id = existing ? existing.id : (await api.post<{ project_id: string }>(DEMO_URL[kind])).project_id;
    await refresh();
    if (!existing) notify("ok", `Loaded ${kind} demo`, "Fresh project created from bundled samples.");
    return open(id);
  }, [refresh, open]);
  const setTarget = (t: "python" | "java") => { setTargetState(t); store.set("target", t); };

  // keyboard: Ctrl/Cmd+K palette, Esc closes overlays
  useEffect(() => {
    const k = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setPalette((v) => !v); }
      if (e.key === "Escape") { setPalette(false); setSettings(false); }
    };
    window.addEventListener("keydown", k); return () => window.removeEventListener("keydown", k);
  }, []);

  // Demo mode: Resurrection theme automatically, plus the intro once per browser session. Verification results are untouched.
  const openDemo = () => {
    setDemo(true); store.set("demo", "on"); setTheme("resurrection");
    if (sessionStorage.getItem("rp.intro") !== "seen") { sessionStorage.setItem("rp.intro", "seen"); setIntro(true); }
  };
  const ctx: Ctx = { project, projects, health, refresh, open, loadDemo, run, busy, go, target, setTarget, replayId, setReplayId,
    jobsTick, watchJobs: () => setJobsTick((t) => t + 1) };
  const route = ROUTES.find((r) => r.id === loc.id && (r.anchor ?? undefined) === (loc.anchor ?? undefined)) ?? ROUTES.find((r) => r.id === loc.id)!;

  const enter = () => { store.set("entered", "1"); setEntry(false); };
  if (entry) return <AppCtx.Provider value={ctx}><Entry onEnter={enter} /><ConfirmHost /></AppCtx.Provider>;
  return <AppCtx.Provider value={ctx}>
    <div className="flex h-screen overflow-hidden">
      <Sidebar collapsed={collapsed} setCollapsed={(c) => { setCollapsed(c); store.set("sidebar", c ? "collapsed" : "open"); }} current={route} />
      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar route={route} onPalette={() => setPalette(true)} onSettings={() => setSettings(true)} demo={demo}
          onDemo={() => { if (!demo) openDemo(); else { setDemo(false); store.set("demo", "off"); } }} />
        <div className="flex min-h-0 flex-1">
          <main className="rp-scroll min-w-0 flex-1 overflow-y-auto px-6 py-5">
            {health?.public_demo && <div className="mb-3"><Notice tone="info"><b>Public demo.</b> Bundled wholesale, payroll and inventory samples only, scoped to your browser. Uploads, repair generation, approvals, releases and AI requests are disabled here; run RebirthProof locally for full functionality.</Notice></div>}
            {error && <div className="mb-3"><Notice tone="bad"><b>Error.</b> {error} <button className="ml-2 underline" onClick={() => setError(null)}>dismiss</button></Notice></div>}
            {busy && <div className="fixed bottom-4 left-1/2 z-40 -translate-x-1/2 rounded border border-[var(--rp-border-strong)] bg-[var(--rp-surface)] px-3 py-1.5 text-xs text-[var(--rp-muted)] shadow-lg">
              <span className="mr-2 inline-block h-2 w-2 animate-pulse rounded-full bg-[var(--rp-accent)]" />Working in isolated workers… the UI stays usable.</div>}
            <Suspense fallback={<Panel><Skeleton lines={6} /></Panel>}><Page id={loc.id} q={loc.q} /></Suspense>
          </main>
          {demo && <DemoGuide onClose={() => { setDemo(false); store.set("demo", "off"); }} />}
        </div>
      </div>
      {palette && <Palette onClose={() => setPalette(false)} theme={theme} setTheme={setTheme} openDemo={openDemo} playIntro={() => setIntro(true)} />}
      {settings && <Settings onClose={() => setSettings(false)} theme={theme} setTheme={setTheme} />}
      <ConfirmHost />
      {intro && <Intro onDone={() => setIntro(false)} />}
    </div>
  </AppCtx.Provider>;
}

/* ---- pages ------------------------------------------------------------------------------------- */
function NeedProject() {
  const { loadDemo, run, go } = useApp();
  return <Empty title="No project open" action={<>
    <Button variant="primary" onClick={() => run(async () => { await loadDemo("wholesale"); })}>Open wholesale billing demo</Button>
    <Button onClick={() => go("projects")}>Upload or choose a project</Button></>}>
    Every view works on a project. Open a bundled demo or upload COBOL source.</Empty>;
}

function cobolId(p: Project) { return p.files.find((f) => f.language === "cobol")?.id ?? null; }

/* Resurrection-theme section labels (hidden in the dark and light themes); feature names stay unchanged. */
const KICKER: Partial<Record<RouteId, string>> = {
  intelligence: "Autonomous investigation", command: "Mission control", autopsy: "Forensic examination", dna: "Recovered intelligence", ask: "Interrogate the archive",
  depmap: "Software DNA explorer", docs: "Recovered knowledge", planner: "Resurrection plan", security: "Forensic security sweep",
  studio: "Reconstruction chamber", targets: "Source-to-target trace", api: "Living interface", app: "Reanimated interface",
  datamig: "Data transfusion", lab: "Investigation room", twin: "Twin execution", adaptive: "Survivor investigation", jobs: "Experiment queue",
  timemachine: "Historical investigation", impact: "Measured consequences", policies: "Codified intent", inventory: "Stateful specimen",
  history: "Migration time machine", passport: "Evidence dossier", guardian: "Containment gate", runs: "Evidence vault",
};
function Page({ id, q }: { id: RouteId; q?: string }) {
  return <div className="rp-feature" data-feature={id} key={id}>
    {KICKER[id] && <div className="rp-kicker" aria-hidden="true">{KICKER[id]}</div>}
    <PageBody id={id} q={q} /></div>;
}
function PageBody({ id, q }: { id: RouteId; q?: string }) {
  const app = useApp();
  const { project: p, run, replayId, setReplayId } = app;
  const [latestReplay, setLatestReplay] = useState<number | null>(null);
  useEffect(() => {
    if (id === "impact" && p && replayId === null)
      api.get<{ id: number }[]>(`/api/projects/${p.id}/replays`).then((r) => setLatestReplay(r[0]?.id ?? null)).catch(() => setLatestReplay(null));
  }, [id, p?.id, replayId]);
  if (id === "projects") return <Projects />;
  if (!p) return <><PageHeader title={ROUTES.find((r) => r.id === id)?.label ?? ""} /><NeedProject /></>;
  const fid = cobolId(p);
  const head = (title: string, d?: React.ReactNode) => <PageHeader title={title} description={d} />;
  const needCobol = (el: React.ReactNode) => fid === null ? <Empty title="This project has no COBOL program">Upload a .cbl file to use this view.</Empty> : el;
  switch (id) {
    case "intelligence": return <Intelligence />;
    case "command": return <CommandCenter />;
    case "autopsy": return <>{head("Legacy Autopsy", "File inventory, language detection, metrics and the supported-syntax report from the deterministic parser.")}<Autopsy p={p} run={run} /></>;
    case "dna": return <>{head("Business DNA", "Rules extracted from the parsed COBOL, with source evidence, criticality and review status. Click a row for its evidence.")}<Rules p={p} run={run} /><Contracts p={p} run={run} /></>;
    case "ask": return <>{head("Ask Your Legacy", "Source-grounded search over code, rules and stored evidence. Every excerpt is a validated citation.")}<Ask key={q} p={p} run={run} initial={q} /></>;
    case "depmap": return <>{head("Dependency Map", "Parser-derived graph. Click a node for its source and change impact.")}{needCobol(<DependencyMap p={p} fid={fid!} run={run} />)}</>;
    case "docs": return <>{head("Documentation", "Generated from analysis artifacts; regenerated when source or evidence changes.")}{needCobol(<Docs p={p} fid={fid!} run={run} />)}</>;
    case "planner": return <>{head("Modernization Planner", "Evidence-based recommendation. No cost or savings estimates.")}{needCobol(<Planner p={p} fid={fid!} run={run} />)}</>;
    case "security": return <>{head("Security Autopsy", "Pattern-based static checks. Confirmed findings are separated from suggestions; secrets are redacted.")}<Security p={p} run={run} /></>;
    case "studio": return needCobol(<Studio />);
    case "targets": return <>{head("Code & Mappings", "Deterministic translation, target recommendation, source-to-target mapping and downloads.")}<Conversion p={p} run={run} /></>;
    case "api": return <>{head("API Playground", "Validated contract around the business function; every call runs in an isolated worker.")}{needCobol(<ApiPlayground p={p} fid={fid!} run={run} />)}</>;
    case "app": return <>{head("Generated App", "Form generated from the parsed input/output schema, executed against legacy and modern engines.")}{needCobol(<GeneratedApp p={p} fid={fid!} run={run} />)}</>;
    case "datamig": return <>{head("Database Migration", "CSV and SQLite only. Typed mapping, transactional writes, exact record-level reconciliation.")}<DataMigration p={p} run={run} /></>;
    case "lab": return <VerificationLab />;
    case "twin": return <>{head("Digital Twin", "Original GnuCOBOL and candidate executed independently on identical inputs.")}<Twin p={p} run={run} /></>;
    case "adaptive": return <>{head("Adaptive Tests", "Bounded investigation of surviving mutants: boundary probes, then symbolic search, validated by execution.")}{needCobol(<Adaptive p={p} fid={fid!} run={run} />)}</>;
    case "jobs": return <>{head("Jobs & Modes", "Quick Investigation samples (never complete verification). Full Verification runs the whole evidence pipeline.")}{needCobol(<JobsAI p={p} fid={fid!} run={run} />)}</>;
    case "timemachine": return <>{head("Time Machine", "Chronological replay of historical transactions against GnuCOBOL and a candidate. Demo datasets are synthetic.")}<TimeMachine p={p} run={run} onReplay={setReplayId} /></>;
    case "impact": return <>{head("Financial Impact", "Observed totals are exact sums over replayed transactions. Projections are hypothetical and need explicit assumptions.")}<Impact p={p} run={run} replayId={replayId ?? latestReplay} /></>;
    case "policies": return <>{head("Policy Manager", "Versioned executable business policies with business-owner approval (local demo identity).")}<PolicyManager p={p} run={run} /></>;
    case "inventory": return <>{head("Inventory Demo", "Stateful inventory control through an external state adapter (not native COBOL file migration).")}<InventoryDemo p={p} run={run} /></>;
    case "history": return <>{head("Migration History", "Immutable versions with their recorded ancestry, releases and rollback. Audit chain: tamper-evident, not tamper-proof.")}<MigrationHistory p={p} run={run} go={app.go} /></>;
    case "passport": return needCobol(<PassportViewer />);
    case "guardian": return <>{head("Deployment Guardian", "Evidence-based release gates. Mandatory gates cannot be bypassed; waivers are documented and never count as verified.")}<Readiness p={p} run={run} /></>;
    case "runs": return <>{head("Evidence Log", "Every persisted run with target, toolchain and freshness.")}<Runs key={app.jobsTick} p={p} /></>;
  }
}

function VerificationLab() {
  const { project: p, run, go } = useApp();
  return <>
    <PageHeader title="Verification Lab" description="Each investigation runs the original under GnuCOBOL and the candidate on identical inputs. No aggregate correctness percentage is shown: every piece of evidence keeps its own state, scope and age."
      actions={<Button onClick={() => go("jobs")}>Quick vs full modes</Button>} />
    <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
      <EvidenceLegend />
      <span className="text-[11.5px] text-[var(--rp-muted)]">Quick Investigation is always labelled SAMPLED. Hunt, Z3 and mutation run real isolated executions and can take minutes; results persist and are reused while fresh.</span>
    </div>
    <Verification key={p!.id} p={p!} run={run} />
  </>;
}

function EvidenceLegend() {
  const states = ["formally-verified", "tested", "mapped", "unsupported", "stale", "disproven", "waived", "unresolved"];
  return <div className="flex flex-wrap items-center gap-1 text-[11px] text-[var(--rp-muted)]">States:{states.map((s) => <span key={s}><EvidenceBadge s={s} /></span>)}</div>;
}
function EvidenceBadge({ s }: { s: string }) { return <Evidence state={s} />; }

function Projects() {
  const { projects, open, run, refresh, loadDemo, go, project } = useApp();
  const onUpload = (ev: React.FormEvent<HTMLFormElement>) => {
    ev.preventDefault();
    const fd = new FormData(ev.currentTarget);
    run(async () => { const r = await api.upload<{ project_id: string }>("/api/projects", fd); await refresh(); await open(r.project_id); go("command"); });
  };
  return <>
    <PageHeader title="Projects" description="Open a bundled demo or upload legacy source (.cbl/.cob/.py/.java/.json or .zip, max 2 MB)." />
    <div className="grid grid-cols-[1fr_360px] gap-4">
      <Panel title="All projects" subtitle={`${projects.length} project(s)`}>
        {projects.length === 0 ? <Empty title="No projects yet">Open a demo or upload source.</Empty> :
          <table className="w-full text-[13px]"><tbody>{projects.map((x) => <tr key={x.id} className={cx("border-t border-[var(--rp-border)] first:border-0", project?.id === x.id && "bg-[var(--rp-accent-tint)]")}>
            <td className="py-2"><button className="text-left font-medium hover:underline" onClick={() => run(async () => { await open(x.id); go("command"); })}>{x.name}</button></td>
            <td>{x.trusted ? <Badge tone="accent">bundled sample</Badge> : <Badge>uploaded</Badge>}</td>
            <td className="text-right text-xs text-[var(--rp-muted)]">{ago(x.created_at)}</td></tr>)}</tbody></table>}
      </Panel>
      <div className="space-y-4">
        <Panel title="Bundled demos">
          <div className="grid grid-cols-2 gap-2">{(["wholesale", "payroll", "inventory", "security"] as DemoKind[]).map((k) =>
            <Button key={k} onClick={() => run(async () => { await loadDemo(k); go("command"); })}>{k}</Button>)}</div>
          <p className="mt-2 text-xs text-[var(--rp-muted)]">Opens the existing demo project if one exists, so persisted evidence is reused.</p>
        </Panel>
        <Panel title="Upload legacy source">
          <form onSubmit={onUpload} className="space-y-2">
            <input name="name" placeholder="Project name" className="h-8 w-full rounded border px-2 text-[13px]" />
            <input name="file" type="file" required accept=".cbl,.cob,.cpy,.py,.java,.json,.txt,.zip" className="w-full text-xs" />
            <Button variant="primary" type="submit">Upload</Button>
          </form>
        </Panel>
      </div>
    </div>
  </>;
}

/* ---- chrome ------------------------------------------------------------------------------------ */
function Sidebar({ collapsed, setCollapsed, current }: { collapsed: boolean; setCollapsed: (c: boolean) => void; current: Route }) {
  const { go } = useApp();
  const [group, setGroup] = useState<Group>(current.group as Group);
  const [adv, setAdv] = useState(false);
  useEffect(() => { setGroup(current.group as Group); }, [current.group]);
  const items = ROUTES.filter((r) => r.group === group);
  const primary = items.filter((r) => !r.advanced), advanced = items.filter((r) => r.advanced);
  const showAdv = adv || advanced.some((r) => routeKey(r) === routeKey(current));
  const pick = (g: Group) => {
    if (g === group && !collapsed) { setCollapsed(true); return; }
    setGroup(g); setCollapsed(false);
    if (g === "Overview" && current.group !== "Overview") go("command");
  };
  const item = (r: Route) => { const active = routeKey(r) === routeKey(current);
    return <button key={routeKey(r)} onClick={() => go(r.id, r.anchor)} aria-current={active ? "page" : undefined}
      className={cx("rp-navitem flex w-full items-center gap-2 rounded-md px-2.5 py-[7px] text-left text-[13px]", active ? "is-active" : "text-[var(--rp-fg-2)] hover:bg-[var(--rp-subtle)]", r.anchor && "pl-5 text-[12.5px]")}>
      <span className="truncate">{r.label}</span></button>; };
  return <div className="flex shrink-0">
    <nav aria-label="Workspaces" className="rp-rail flex w-14 shrink-0 flex-col items-center gap-1 border-r border-[var(--rp-border)] bg-[var(--rp-surface)] py-2">
      <button onClick={() => go("command")} aria-label="RebirthProof home" title="RebirthProof · Project Lazarus" className="rp-logo mb-2 grid h-9 w-9 place-items-center rounded-lg">
        <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><path d="M12 2.5l8.2 4.7v9.6L12 21.5l-8.2-4.7V7.2z" fill="none" stroke="currentColor" strokeWidth="1.5" />
          <path d="M12 12l8.2-4.8M12 12v9.5M12 12L3.8 7.2" stroke="currentColor" strokeWidth="1.5" opacity=".55" /><circle cx="12" cy="12" r="2" fill="currentColor" /></svg></button>
      {GROUPS.map((g) => { const on = current.group === g;
        return <button key={g} onClick={() => pick(g)} title={`${g}: ${GROUP_META[g].blurb}`} aria-label={g} aria-expanded={g === group && !collapsed} data-testid={`rail-${g.toLowerCase()}`}
          className={cx("rp-railbtn relative grid h-10 w-10 place-items-center rounded-lg", on ? "is-current" : "", g === group && !collapsed ? "is-open" : "")}>
          <Icon name={GROUP_META[g].icon} size={19} /><span className="rp-raillabel">{g}</span></button>; })}
      <div className="flex-1" />
      <button onClick={() => go("projects")} title="Projects and uploads" aria-label="Projects" className={cx("rp-railbtn grid h-10 w-10 place-items-center rounded-lg", current.id === "projects" && "is-current")}><Icon name="projects" size={19} /></button>
      <button onClick={() => setCollapsed(!collapsed)} aria-label={collapsed ? "Expand navigation" : "Collapse navigation"} title={collapsed ? "Expand navigation" : "Collapse navigation"}
        className="rp-railbtn grid h-9 w-10 place-items-center rounded-lg text-[var(--rp-muted)]"><span className={cx("inline-block transition-transform", !collapsed && "rotate-180")}><Icon name="chevron" size={16} /></span></button>
    </nav>
    {!collapsed && <aside className="rp-contextnav flex w-52 shrink-0 flex-col border-r border-[var(--rp-border)] bg-[var(--rp-surface)]" aria-label={`${group} navigation`}>
      <div className="px-4 pb-3 pt-4"><div className="rp-display text-[15px] font-semibold text-[var(--rp-fg)]">{group}</div>
        <div className="mt-0.5 text-[12px] leading-snug text-[var(--rp-muted)]">{GROUP_META[group].blurb}</div></div>
      <div className="rp-scroll flex-1 space-y-0.5 overflow-y-auto px-2 pb-3">
        {primary.map(item)}
        {advanced.length > 0 && <>
          <button onClick={() => setAdv(!showAdv)} aria-expanded={showAdv} className="mt-3 flex w-full items-center gap-1.5 px-2.5 py-1 text-[11px] font-semibold uppercase tracking-[0.12em] text-[var(--rp-faint)] hover:text-[var(--rp-fg-2)]">
            <span className={cx("inline-block transition-transform", showAdv && "rotate-90")}><Icon name="chevron" size={12} /></span>Advanced ({advanced.length})</button>
          {showAdv && advanced.map(item)}</>}
      </div>
      <div className="border-t border-[var(--rp-border)] px-4 py-2.5 text-[11px] text-[var(--rp-faint)]"><Kbd>Ctrl K</Kbd> to jump anywhere</div>
    </aside>}
  </div>;
}

function ProjectSwitcher() {
  const { project, projects, open, go, run } = useApp();
  const [menu, setMenu] = useState(false);
  return <div className="relative">
    <button data-testid="project-switcher" onClick={() => setMenu(!menu)} aria-haspopup="menu" aria-expanded={menu}
      className="flex max-w-[170px] items-center gap-2 rounded-md border xl:max-w-[260px] border-[var(--rp-border)] bg-[var(--rp-sunken)] px-2.5 py-1 text-left text-[13px] hover:border-[var(--rp-border-strong)]">
      <span className="h-1.5 w-1.5 shrink-0 rounded-full" style={{ background: project ? "var(--rp-emerald)" : "var(--rp-faint)" }} />
      <span className="truncate">{project?.name ?? "No project"}</span><span className="text-[var(--rp-muted)]">▾</span></button>
    {menu && <div role="menu" className="absolute left-0 top-9 z-40 w-72 rounded-md border border-[var(--rp-border-strong)] bg-[var(--rp-surface)] py-1 shadow-xl">
      {projects.slice(0, 12).map((x) => <button role="menuitem" key={x.id} className="block w-full truncate px-3 py-1.5 text-left text-[13px] hover:bg-[var(--rp-subtle)]"
        onClick={() => { setMenu(false); run(async () => { await open(x.id); }); }}>{x.name}</button>)}
      <div className="my-1 border-t border-[var(--rp-border)]" />
      <button role="menuitem" className="block w-full px-3 py-1.5 text-left text-[13px] text-[var(--rp-accent-text)] hover:bg-[var(--rp-subtle)]" onClick={() => { setMenu(false); go("projects"); }}>All projects / upload…</button>
    </div>}
  </div>;
}

function TopBar({ route, onPalette, onSettings, demo, onDemo }: { route: Route; onPalette: () => void; onSettings: () => void; demo: boolean; onDemo: () => void }) {
  const { health } = useApp();
  return <header className="rp-topbar flex h-12 shrink-0 items-center gap-3 border-b border-[var(--rp-border)] bg-[var(--rp-surface)] px-4">
    <ProjectSwitcher />
    <nav aria-label="Breadcrumb" className="flex min-w-0 shrink items-center gap-1.5 whitespace-nowrap text-[13px] text-[var(--rp-muted)]">
      <span className="hidden 2xl:inline">{route.group}</span><span aria-hidden="true" className="hidden 2xl:inline">/</span><span className="truncate font-medium text-[var(--rp-fg)]">{route.label}</span></nav>
    <div className="ml-auto flex items-center gap-2">
      <div className="hidden lg:block"><GlobalSearch /></div>
      {health && <span className="hidden xl:inline-flex"><Badge tone={health.execution.isolated ? "ok" : "warn"} title={`Execution: ${health.execution.mode}${health.execution.java_worker ? " · Java worker ready" : ""}`}>{health.execution.isolated ? "isolated workers" : "trusted samples only"}</Badge></span>}
      {health && <span className="hidden 2xl:inline-flex"><Badge tone="neutral" title="AI mode">{health.mode === "deterministic-demo" ? "deterministic" : "bedrock"}</Badge></span>}
      <Button size="sm" variant={demo ? "primary" : "secondary"} onClick={onDemo} data-testid="demo-toggle">Demo guide</Button>
      <Notifications />
      <Button size="sm" variant="ghost" onClick={onPalette} aria-label="Command palette" className="hidden lg:inline-flex"><Kbd>Ctrl K</Kbd></Button>
      <Button size="sm" variant="ghost" onClick={onSettings} aria-label="Settings">Settings</Button>
    </div>
  </header>;
}

function useSearchIndex() {
  const { project } = useApp();
  const [rules, setRules] = useState<Rule[]>([]);
  useEffect(() => { if (project) api.get<Rule[]>(`/api/projects/${project.id}/rules`).then(setRules).catch(() => setRules([])); else setRules([]); }, [project?.id]);
  return useMemo(() => [
    ...ROUTES.map((r) => ({ kind: "page", label: r.label, sub: r.group, keys: `${r.label} ${r.group} ${r.keywords ?? ""}`.toLowerCase(), route: r as Route })),
    ...(project?.files ?? []).map((f) => ({ kind: "file", label: f.path, sub: f.language, keys: f.path.toLowerCase(), route: { id: "autopsy", label: "", group: "" } as Route })),
    ...rules.map((r) => ({ kind: "rule", label: `${r.rule_id} ${r.condition ?? r.formula ?? ""}`, sub: r.category, keys: `${r.rule_id} ${r.condition} ${r.formula} ${r.fields.join(" ")}`.toLowerCase(), route: { id: "dna", label: "", group: "" } as Route })),
  ], [rules, project?.id]);
}

function GlobalSearch() {
  const { go } = useApp();
  const idx = useSearchIndex();
  const [q, setQ] = useState("");
  const [openList, setOpenList] = useState(false);
  const hits = q.trim() ? idx.filter((x) => q.toLowerCase().split(/\s+/).every((t) => x.keys.includes(t))).slice(0, 8) : [];
  return <div className="relative w-52 2xl:w-72">
    <input aria-label="Global search" value={q} onChange={(e) => { setQ(e.target.value); setOpenList(true); }} onBlur={() => setTimeout(() => setOpenList(false), 150)}
      onKeyDown={(e) => { if (e.key === "Enter" && q.trim()) { if (hits[0] && hits[0].kind === "page") go(hits[0].route.id, hits[0].route.anchor); else go("ask", undefined, q); setQ(""); setOpenList(false); } }}
      placeholder="Search pages, files, rules… (Enter asks your legacy)" className="h-7 w-full rounded border px-2 text-xs" />
    {openList && q.trim() && <div className="absolute left-0 right-0 top-8 z-30 rounded border border-[var(--rp-border-strong)] bg-[var(--rp-surface)] py-1 shadow-xl">
      {hits.map((h, i) => <button key={i} onMouseDown={() => { go(h.route.id, h.route.anchor); setQ(""); }} className="flex w-full items-center justify-between px-3 py-1.5 text-left text-xs hover:bg-[var(--rp-subtle)]">
        <span className="truncate">{h.label}</span><Badge>{h.kind}</Badge></button>)}
      <button onMouseDown={() => { go("ask", undefined, q); setQ(""); }} className="block w-full px-3 py-1.5 text-left text-xs text-[var(--rp-accent-text)] hover:bg-[var(--rp-subtle)]">Ask your legacy: “{q}”</button>
    </div>}
  </div>;
}

function Palette({ onClose, theme, setTheme, openDemo, playIntro }: { onClose: () => void; theme: string; setTheme: (t: string) => void; openDemo: () => void; playIntro: () => void }) {
  const { go, run, loadDemo } = useApp();
  const idx = useSearchIndex();
  const [q, setQ] = useState("");
  const [sel, setSel] = useState(0);
  const actions = [
    { label: "Open demo guide", keys: "demo guide tour competition", act: openDemo },
    ...THEMES.filter(([id]) => id !== theme).map(([id, l]) => ({ label: `Use ${l} theme`, keys: `theme ${id} appearance`, act: () => setTheme(id) })),
    { label: "Play intro", keys: "intro cinematic tagline resurrection", act: playIntro },
    { label: "Open the Project Lazarus entry screen", keys: "entry welcome lazarus home start", act: () => { localStorage.removeItem("rp.entered"); location.hash = ""; location.reload(); } },
    ...(["wholesale", "payroll", "inventory", "security"] as DemoKind[]).map((k) => ({ label: `Open ${k} demo project`, keys: `open load demo ${k}`, act: () => run(async () => { await loadDemo(k); go("command"); }) })),
  ];
  const items = [
    ...actions.map((a) => ({ label: a.label, sub: "action", match: a.keys + " " + a.label.toLowerCase(), act: a.act })),
    ...idx.map((x) => ({ label: x.label, sub: x.kind === "page" ? x.sub : x.kind, match: x.keys, act: () => go(x.route.id, x.route.anchor) })),
  ].filter((x) => !q || q.toLowerCase().split(/\s+/).every((t) => x.match.includes(t))).slice(0, 12);
  const ref = useRef<HTMLInputElement>(null);
  useEffect(() => ref.current?.focus(), []);
  const pick = (i: number) => { items[i]?.act(); onClose(); };
  return <div className="fixed inset-0 z-50 flex items-start justify-center bg-black/40 pt-24" onClick={onClose}>
    <div role="dialog" aria-label="Command palette" className="w-[560px] overflow-hidden rounded-md border border-[var(--rp-border-strong)] bg-[var(--rp-surface)] shadow-2xl" onClick={(e) => e.stopPropagation()}>
      <input ref={ref} value={q} onChange={(e) => { setQ(e.target.value); setSel(0); }} placeholder="Type a command, page, file or rule…"
        onKeyDown={(e) => { if (e.key === "ArrowDown") setSel((s) => Math.min(s + 1, items.length - 1)); if (e.key === "ArrowUp") setSel((s) => Math.max(s - 1, 0)); if (e.key === "Enter") pick(sel); }}
        className="h-11 w-full border-0 border-b border-[var(--rp-border)] bg-transparent px-4 text-[14px] outline-none" />
      <div className="max-h-80 overflow-y-auto py-1">{items.map((it, i) => <button key={i} onMouseEnter={() => setSel(i)} onClick={() => pick(i)}
        className={cx("flex w-full items-center justify-between px-4 py-2 text-left text-[13px]", i === sel && "bg-[var(--rp-subtle)]")}>
        <span className="truncate">{it.label}</span><span className="text-[11px] text-[var(--rp-muted)]">{it.sub}</span></button>)}
        {!items.length && <div className="px-4 py-3 text-xs text-[var(--rp-muted)]">No matches.</div>}</div>
      <div className="flex gap-3 border-t border-[var(--rp-border)] px-4 py-1.5 text-[11px] text-[var(--rp-muted)]"><span><Kbd>↑↓</Kbd> navigate</span><span><Kbd>Enter</Kbd> run</span><span><Kbd>Esc</Kbd> close</span></div>
    </div></div>;
}

function Notifications() {
  const { project, jobsTick } = useApp();
  const [notes, markRead] = useNotes();
  const [openN, setOpenN] = useState(false);
  const known = useRef<Record<number, string>>({});
  // poll job list only while a job is queued/running; otherwise re-check after user actions (jobsTick)
  useEffect(() => {
    if (!project) return;
    let stop = false, timer: number | undefined;
    const check = async () => {
      try {
        const jobs = await api.get<{ id: number; label: string; status: string; message: string }[]>(`/api/projects/${project.id}/jobs`);
        for (const j of jobs) {
          const prev = known.current[j.id];
          if (prev && prev !== j.status && !["queued", "running"].includes(j.status))
            notify(j.status === "succeeded" ? "ok" : j.status === "cancelled" ? "warn" : "bad", `${j.label} #${j.id} ${j.status}`, j.message);
          known.current[j.id] = j.status;
        }
        if (!stop && jobs.some((j) => ["queued", "running"].includes(j.status))) timer = window.setTimeout(check, 3000);
      } catch { /* project may have been switched */ }
    };
    check();
    return () => { stop = true; if (timer) clearTimeout(timer); };
  }, [project?.id, jobsTick]);
  const unread = notes.filter((n) => !n.read).length;
  return <div className="relative">
    <Button size="sm" variant="ghost" aria-label="Notifications" onClick={() => { setOpenN(!openN); if (!openN) markRead(); }}>
      Alerts{unread > 0 && <span className="rounded-sm bg-[var(--rp-accent)] px-1 text-[10px] text-white">{unread}</span>}</Button>
    {openN && <div className="absolute right-0 top-9 z-40 w-96 rounded border border-[var(--rp-border-strong)] bg-[var(--rp-surface)] shadow-xl">
      <div className="border-b border-[var(--rp-border)] px-3 py-2 text-xs font-semibold">Notifications</div>
      <div className="max-h-96 overflow-y-auto">{notes.length === 0 ? <div className="px-3 py-4 text-xs text-[var(--rp-muted)]">Job completions and errors appear here.</div> :
        notes.map((n) => <div key={n.id} className="border-b border-[var(--rp-border)] px-3 py-2 text-xs last:border-0">
          <div className="flex items-center gap-2"><Badge tone={n.tone}>{n.tone === "ok" ? "done" : n.tone === "bad" ? "error" : "info"}</Badge><span className="font-medium">{n.title}</span><span className="ml-auto text-[var(--rp-muted)]">{ago(n.at)}</span></div>
          {n.body && <div className="mt-1 line-clamp-3 text-[var(--rp-muted)]">{n.body}</div>}</div>)}</div></div>}
  </div>;
}

function Settings({ onClose, theme, setTheme }: { onClose: () => void; theme: string; setTheme: (t: string) => void }) {
  const { health } = useApp();
  return <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40" onClick={onClose}>
    <div role="dialog" aria-label="Settings" className="w-[460px] rounded-md border border-[var(--rp-border-strong)] bg-[var(--rp-surface)] shadow-2xl" onClick={(e) => e.stopPropagation()}>
      <div className="border-b border-[var(--rp-border)] px-4 py-3 text-[13px] font-semibold">Settings</div>
      <div className="space-y-4 px-4 py-4 text-[13px]">
        <div className="flex items-center justify-between"><span>Theme</span><div className="flex gap-1">{THEMES.map(([t, l]) => <Button key={t} size="sm" data-testid={`theme-${t}`} variant={theme === t ? "primary" : "secondary"} onClick={() => setTheme(t)}>{l}</Button>)}</div></div>
        <div className="flex items-center justify-between"><span>Execution</span><span className="text-xs text-[var(--rp-muted)]">{health ? `${health.execution.mode}${health.execution.java_worker ? " · Java worker ready" : ""}` : "unknown"}</span></div>
        <div className="flex items-center justify-between"><span>AI mode</span><span className="text-xs text-[var(--rp-muted)]">{health?.mode ?? "unknown"} (configure on the server; see Jobs & Modes)</span></div>
        <Notice tone="warn"><b>Identity.</b> Approvals, waivers and releases record a typed name and a self-declared role. This is local demo mode, not authenticated enterprise authorization (no RBAC).</Notice>
        <Button variant="ghost" onClick={() => { Object.keys(localStorage).filter((k) => k.startsWith("rp.")).forEach((k) => localStorage.removeItem(k)); location.reload(); }}>Reset local UI preferences</Button>
      </div>
      <div className="flex justify-end border-t border-[var(--rp-border)] px-4 py-2.5"><Button onClick={onClose}>Close</Button></div>
    </div></div>;
}
