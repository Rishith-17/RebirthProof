import { Fragment, useEffect, useMemo, useState } from "react";
import { api, Diff, Domain, ExecResult, Field, Mapping, Project, Rule, Target } from "./api";
import Verification from "./Verification";
import Enterprise from "./Enterprise";
import Business from "./Business";

type Health = { execution: { isolated: boolean; mode: string }; mode: string };
const TABS = ["Autopsy", "Business DNA", "Conversion", "Digital Twin", "Verification", "Enterprise", "Business", "Runs"] as const;
type Tab = (typeof TABS)[number];

const btn = "rounded bg-indigo-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-indigo-500 disabled:opacity-50";
const card = "rounded-lg border border-slate-200 bg-white p-4 shadow-sm";

export default function App() {
  const [health, setHealth] = useState<Health | null>(null);
  const [projects, setProjects] = useState<Project[]>([]);
  const [project, setProject] = useState<Project | null>(null);
  const [tab, setTab] = useState<Tab>("Autopsy");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const refresh = () => api.get<Project[]>("/api/projects").then(setProjects).catch((e) => setError(e.message));
  const open = (id: string) => api.get<Project>(`/api/projects/${id}`).then(setProject).catch((e) => setError(e.message));
  useEffect(() => {
    api.get<Health>("/api/health").then(setHealth);
    refresh();
  }, []);

  const run = async (fn: () => Promise<void>) => {
    setError(""); setBusy(true);
    try { await fn(); } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  };

  const onUpload = (ev: React.FormEvent<HTMLFormElement>) => {
    ev.preventDefault();
    const fd = new FormData(ev.currentTarget);
    run(async () => {
      const r = await api.upload<{ project_id: string }>("/api/projects", fd);
      await refresh(); await open(r.project_id); setTab("Autopsy");
    });
  };

  return (
    <div className="min-h-screen">
      <header className="flex items-center justify-between border-b bg-slate-900 px-6 py-3 text-white">
        <div><span className="text-lg font-semibold">RebirthProof</span>
          <span className="ml-3 text-sm text-slate-300">verification-first legacy modernization · Phase 1</span></div>
        {health && <div className="flex gap-2 text-xs">
          <span className={`rounded px-2 py-1 ${health.execution.isolated ? "bg-emerald-700" : "bg-amber-700"}`}>
            execution: {health.execution.mode}</span>
          <span className="rounded bg-slate-700 px-2 py-1">AI: {health.mode}</span></div>}
      </header>
      <div className="grid grid-cols-[280px_1fr] gap-4 p-4">
        <aside className="space-y-4">
          <form onSubmit={onUpload} className={card + " space-y-2"}>
            <h2 className="font-semibold">Upload legacy source</h2>
            <input name="name" placeholder="Project name" className="w-full rounded border px-2 py-1 text-sm" />
            <input name="file" type="file" required accept=".cbl,.cob,.cpy,.py,.txt,.zip" className="w-full text-sm" />
            <p className="text-xs text-slate-500">.cbl/.cob/.py or .zip · max 2 MB</p>
            <div className="flex gap-2">
              <button className={btn} disabled={busy}>Upload</button>
              <button type="button" className={btn + " bg-slate-600 hover:bg-slate-500"} disabled={busy}
                onClick={() => run(async () => { const r = await api.post<{ project_id: string }>("/api/demo"); await refresh(); await open(r.project_id); })}>
                Load demo</button>
              <button type="button" className={btn + " bg-slate-600 hover:bg-slate-500"} disabled={busy}
                onClick={() => run(async () => { const r = await api.post<{ project_id: string }>("/api/demo/payroll"); await refresh(); await open(r.project_id); })}>
                Payroll demo</button>
              <button type="button" className={btn + " bg-slate-600 hover:bg-slate-500"} disabled={busy}
                onClick={() => run(async () => { const r = await api.post<{ project_id: string }>("/api/demo/security"); await refresh(); await open(r.project_id); })}>
                Security demo</button>
              <button type="button" className={btn + " bg-slate-600 hover:bg-slate-500"} disabled={busy}
                onClick={() => run(async () => { const r = await api.post<{ project_id: string }>("/api/demo/inventory"); await refresh(); await open(r.project_id); })}>
                Inventory demo</button>
            </div>
          </form>
          <div className={card}>
            <h2 className="mb-2 font-semibold">Projects</h2>
            <ul className="space-y-1 text-sm">
              {projects.map((p) => <li key={p.id}>
                <button onClick={() => open(p.id)} className={`w-full truncate rounded px-2 py-1 text-left hover:bg-slate-100 ${project?.id === p.id ? "bg-indigo-50 font-medium" : ""}`}>
                  {p.name}{p.trusted ? " ★" : ""}</button></li>)}
              {!projects.length && <li className="text-slate-500">No projects yet</li>}
            </ul>
          </div>
        </aside>
        <main className="space-y-4">
          {error && <div className="rounded border border-red-300 bg-red-50 p-3 text-sm text-red-800">{error}</div>}
          {busy && <div className="text-sm text-slate-500">Working… (isolated execution can take ~30 s)</div>}
          {!project ? <div className={card}>Upload COBOL source or load the bundled wholesale billing demo.</div> : <>
            <div className="flex items-end justify-between">
              <div><h1 className="text-xl font-semibold">{project.name}</h1>
                <p className="text-xs text-slate-500">{project.id} · {project.files.length} files</p></div>
              <nav className="flex gap-1">{TABS.map((t) =>
                <button key={t} onClick={() => setTab(t)} className={`rounded px-3 py-1.5 text-sm ${tab === t ? "bg-slate-900 text-white" : "bg-white border"}`}>{t}</button>)}</nav>
            </div>
            {tab === "Autopsy" && <Autopsy p={project} run={run} />}
            {tab === "Business DNA" && <Rules p={project} run={run} />}
            {tab === "Conversion" && <Conversion p={project} run={run} />}
            {tab === "Digital Twin" && <Twin p={project} run={run} />}
            {tab === "Verification" && <Verification key={project.id} p={project} run={run} />}
            {tab === "Enterprise" && <Enterprise key={project.id} p={project} run={run} />}
            {tab === "Business" && <Business key={project.id} p={project} run={run} />}
            {tab === "Runs" && <Runs p={project} />}
          </>}
        </main>
      </div>
    </div>
  );
}

type P = { p: Project; run: (fn: () => Promise<void>) => Promise<void> };
const cobolFiles = (p: Project) => p.files.filter((f) => f.language === "cobol");

function FilePicker({ p, value, onChange }: { p: Project; value: number | null; onChange: (v: number) => void }) {
  const files = cobolFiles(p);
  useEffect(() => { if (value === null && files.length) onChange(files[0].id); }, [p.id]);
  return <select className="rounded border px-2 py-1 text-sm" value={value ?? ""} onChange={(e) => onChange(Number(e.target.value))}>
    {files.map((f) => <option key={f.id} value={f.id}>{f.path}</option>)}</select>;
}

function Autopsy({ p }: P) {
  const [a, setA] = useState<any>(null);
  useEffect(() => { api.get(`/api/projects/${p.id}/autopsy`).then(setA); }, [p.id]);
  if (!a) return null;
  return <div className="space-y-4">
    <div className={card}><h2 className="mb-2 font-semibold">Inventory</h2>
      <table className="w-full text-sm"><thead className="text-left text-slate-500"><tr><th>Path</th><th>Language</th><th>Lines</th><th>Bytes</th><th>SHA-256</th></tr></thead>
        <tbody>{a.inventory.map((f: { file_id: number; path: string; language: string; lines: number; size: number; sha256: string }) =>
          <tr key={f.file_id} className="border-t"><td>{f.path}</td><td>{f.language}</td><td>{f.lines}</td><td>{f.size}</td><td className="code">{f.sha256.slice(0, 16)}…</td></tr>)}</tbody></table></div>
    {a.programs.map((pr: { file_id: number; path: string; supported: boolean; program_id?: string; lines: Record<string, number>; metrics?: Record<string, unknown>; first_blocker?: { line: number; message: string }; lexical_findings: { line: number; construct: string; description: string }[] }) =>
      <div key={pr.file_id} className={card}>
        <div className="flex items-center gap-2"><h2 className="font-semibold">{pr.program_id ?? pr.path}</h2>
          <span className={`rounded px-2 text-xs ${pr.supported ? "bg-emerald-100 text-emerald-800" : "bg-red-100 text-red-800"}`}>
            {pr.supported ? "within supported subset" : "unsupported syntax"}</span></div>
        <p className="text-sm text-slate-600">Lines: {Object.entries(pr.lines).map(([k, v]) => `${k} ${v}`).join(" · ")}</p>
        {pr.metrics && <div className="mt-2 grid grid-cols-4 gap-2 text-sm">{Object.entries(pr.metrics).filter(([k]) => k !== "verbs").map(([k, v]) =>
          <div key={k} className="rounded bg-slate-50 p-2"><div className="text-xs text-slate-500">{k.replace(/_/g, " ")}</div><div className="font-semibold">{String(v)}</div></div>)}</div>}
        {pr.metrics && <p className="mt-2 text-xs text-slate-500">Verbs: {Object.entries(pr.metrics.verbs as Record<string, number>).map(([k, v]) => `${k}×${v}`).join(", ")}</p>}
        {pr.first_blocker && <p className="mt-2 text-sm text-red-700">Blocked at line {pr.first_blocker.line}: {pr.first_blocker.message}</p>}
        {pr.lexical_findings.length > 0 && <ul className="mt-2 text-sm text-amber-800">{pr.lexical_findings.map((f, i) => <li key={i}>L{f.line}: {f.construct} ({f.description})</li>)}</ul>}
      </div>)}
  </div>;
}

function Rules({ p, run }: P) {
  const [rules, setRules] = useState<Rule[]>([]);
  const [open, setOpen] = useState<string | null>(null);
  const load = () => api.get<Rule[]>(`/api/projects/${p.id}/rules`).then(setRules);
  useEffect(() => { load(); }, [p.id]);
  const review = (r: Rule, status: string) => run(async () => {
    await api.patch(`/api/projects/${p.id}/rules/${r.rule_id}`, { file_id: r.file_id, status, note: r.review_note }); await load();
  });
  const crit: Record<string, string> = { high: "bg-red-100 text-red-800", medium: "bg-amber-100 text-amber-800", low: "bg-slate-100" };
  return <div className={card}>
    <h2 className="mb-2 font-semibold">Business DNA · {rules.length} rules</h2>
    <table className="w-full text-sm"><thead className="text-left text-slate-500"><tr><th>ID</th><th>Category</th><th>Condition / formula</th><th>Actions</th><th>Evidence</th><th>Criticality</th><th>Review</th></tr></thead>
      <tbody>{rules.map((r) => <Fragment key={r.rule_id}>
        <tr className="cursor-pointer border-t align-top hover:bg-slate-50" onClick={() => setOpen(open === r.rule_id ? null : r.rule_id)}>
          <td className="font-mono">{r.rule_id}</td><td>{r.category}</td>
          <td className="font-mono text-xs">{r.condition ?? r.formula}</td>
          <td className="font-mono text-xs">{r.actions.join("; ")}</td>
          <td className="text-xs">{r.evidence.file}:{r.evidence.start_line}{r.evidence.end_line !== r.evidence.start_line ? `-${r.evidence.end_line}` : ""}</td>
          <td><span className={`rounded px-2 text-xs ${crit[r.criticality]}`}>{r.criticality}</span></td>
          <td onClick={(e) => e.stopPropagation()}><select value={r.review_status} onChange={(e) => review(r, e.target.value)} className="rounded border text-xs">
            {["unreviewed", "approved", "rejected", "needs-clarification"].map((s) => <option key={s}>{s}</option>)}</select></td>
        </tr>
        {open === r.rule_id && <tr><td colSpan={7} className="bg-slate-50 p-3 text-xs">
          {r.condition_english && <p><b>Meaning:</b> {r.condition_english}</p>}
          {r.precedence.length > 0 && <p><b>Only when:</b> {r.precedence.join(" AND ")}</p>}
          {r.else_actions.length > 0 && <p><b>Otherwise:</b> {r.else_actions.join("; ")}</p>}
          <p><b>Fields:</b> {r.fields.join(", ")}</p>
          <pre className="code mt-2 overflow-x-auto rounded bg-slate-900 p-2 text-slate-100">{r.evidence.snippet}</pre></td></tr>}
      </Fragment>)}</tbody></table>
  </div>;
}

function CodePane({ title, text, hl, onLine }: { title: string; text: string; hl: [number, number] | null; onLine?: (n: number) => void }) {
  return <div className="min-w-0"><div className="mb-1 text-sm font-semibold">{title}</div>
    <div className="code h-[560px] overflow-auto rounded border bg-slate-950 text-slate-200">
      {text.split("\n").map((l, i) => { const n = i + 1; const on = hl && n >= hl[0] && n <= hl[1];
        return <div key={n} id={`${title}-${n}`} onClick={() => onLine?.(n)} className={`px-2 ${on ? "bg-indigo-700" : ""} ${onLine ? "cursor-pointer hover:bg-slate-800" : ""}`}>
          <span className="mr-3 inline-block w-8 select-none text-right text-slate-500">{n}</span>{l}</div>; })}</div></div>;
}

function useTargets() {
  const [ts, setTs] = useState<Target[]>([]);
  useEffect(() => { api.get<Target[]>("/api/targets").then(setTs); }, []);
  return ts;
}

const PRIORITIES = ["type-safety", "enterprise-integration", "long-running-service", "rapid-iteration", "data-analytics", "scripting-batch"];

function Recommend({ p, onPick }: { p: Project; onPick: (t: string) => void }) {
  const [team, setTeam] = useState("");
  const [platform, setPlatform] = useState("any");
  const [prios, setPrios] = useState<string[]>([]);
  const [rec, setRec] = useState<{ recommended: string | null; ranking: { target: string; score: number; available: boolean; reasons: string[] }[] } | null>(null);
  const ask = async () => {
    const r = await api.post<NonNullable<typeof rec>>("/api/targets/recommend", { project_id: p.id, team_languages: team.split(",").map((s) => s.trim()).filter(Boolean), platform, priorities: prios });
    setRec(r); if (r.recommended) onPick(r.recommended);
  };
  return <div className="flex flex-wrap items-center gap-2 text-xs">
    <span className="font-semibold">Recommend:</span>
    <input placeholder="team languages, e.g. java" className="rounded border px-2 py-1" value={team} onChange={(e) => setTeam(e.target.value)} />
    <select className="rounded border px-1 py-1" value={platform} onChange={(e) => setPlatform(e.target.value)}>
      {["any", "jvm", "python"].map((x) => <option key={x}>{x}</option>)}</select>
    {PRIORITIES.map((x) => <label key={x}><input type="checkbox" checked={prios.includes(x)} onChange={(e) => setPrios(e.target.checked ? [...prios, x] : prios.filter((y) => y !== x))} /> {x}</label>)}
    <button className="rounded border px-2 py-1" onClick={ask}>Recommend</button>
    {rec && <span>→ <b>{rec.recommended ?? "none available"}</b> ({rec.ranking.map((r) => `${r.target} ${r.score}${r.available ? "" : " unavailable"}`).join(", ")}) <span className="text-slate-500" title={rec.ranking.map((r) => `${r.target}: ${r.reasons.join("; ")}`).join("\n")}>why?</span></span>}
  </div>;
}

function Conversion({ p, run }: P) {
  const [fid, setFid] = useState<number | null>(null);
  const ts = useTargets();
  const [target, setTarget] = useState("python");
  const [conv, setConv] = useState<{ artifact_id: number; mapping_artifact_id: number; name: string; code: string; source: string; mapping: Mapping[]; translator_version: string; target: string } | null>(null);
  const [sel, setSel] = useState<Mapping | null>(null);
  const tgtLines = (m: Mapping) => m.target ?? m.python;
  const pick = (line: number) => {
    const cands = (conv?.mapping ?? []).filter((m) => m.cobol[0] <= line && line <= m.cobol[1]);
    const best = cands.sort((a, b) => (a.cobol[1] - a.cobol[0]) - (b.cobol[1] - b.cobol[0]))[0] ?? null;
    setSel(best);
    if (best) document.getElementById(`Target (${conv!.name})-${tgtLines(best)[0]}`)?.scrollIntoView({ block: "center" });
  };
  return <div className="space-y-3">
    <div className={card + " space-y-2"}><div className="flex items-center gap-3">
      <FilePicker p={p} value={fid} onChange={setFid} />
      <select className="rounded border px-2 py-1 text-sm" value={target} onChange={(e) => setTarget(e.target.value)}>
        {ts.map((t) => <option key={t.id} value={t.id} disabled={!t.available}>{t.name}{t.status === "planned" ? " (planned, not implemented)" : t.available ? "" : " (worker unavailable)"}</option>)}</select>
      <button className={btn} disabled={!fid || !ts.find((t) => t.id === target)?.available} onClick={() => run(async () => { setConv(await api.post(`/api/projects/${p.id}/convert`, { file_id: fid, target })); setSel(null); })}>Convert (deterministic)</button></div>
      <Recommend p={p} onPick={(t) => { if (ts.find((x) => x.id === t)?.available) setTarget(t); }} />
      {conv && <><a className="text-sm text-indigo-700 underline" href={`/api/projects/${p.id}/artifacts/${conv.artifact_id}/download`}>Download {conv.name}</a>
        <a className="text-sm text-indigo-700 underline" href={`/api/projects/${p.id}/artifacts/${conv.mapping_artifact_id}/download`}>Download mapping</a>
        <span className="text-xs text-slate-500">translator v{conv.translator_version} · {conv.mapping.length} mapped spans · click a COBOL line</span></>}
    </div>
    {conv && <div className="grid grid-cols-2 gap-3">
      <CodePane title="COBOL source" text={conv.source} hl={sel?.cobol ?? null} onLine={pick} />
      <CodePane title={`Target (${conv.name})`} text={conv.code} hl={sel ? tgtLines(sel) : null} />
    </div>}
  </div>;
}

function Outputs({ o, c, diffs, label }: { o: ExecResult; c: ExecResult; diffs: Diff[]; label: string }) {
  const bad = new Set(diffs.map((d) => d.key));
  const pane = (t: string, r: ExecResult) => <div><div className="text-sm font-semibold">{t} <span className="text-xs font-normal text-slate-500">exit {r.exit_code}{r.timed_out ? " · timed out" : ""}</span></div>
    <div className="code rounded border bg-slate-950 p-2 text-slate-200">{r.stdout.split("\n").map((l, i) =>
      <div key={i} className={bad.has(l.split("=")[0]) ? "bg-red-800" : ""}>{l || " "}</div>)}</div>
    {r.stderr && <div className="code mt-1 text-xs text-red-700">{r.stderr}</div>}</div>;
  return <div className="grid grid-cols-2 gap-3">{pane("Original COBOL (GnuCOBOL)", o)}{pane(`Candidate: ${label}`, c)}</div>;
}

function Twin({ p, run }: P) {
  const [fid, setFid] = useState<number | null>(null);
  const [cand, setCand] = useState("generated:python");
  const [layout, setLayout] = useState<{ layout: { record: string; fields: Field[] }[]; domains: Record<string, Domain> } | null>(null);
  const [inputs, setInputs] = useState<Record<string, string>>({});
  const [single, setSingle] = useState<any>(null);
  const [diff, setDiff] = useState<any>(null);
  const [seed, setSeed] = useState(20261130);
  const [rnd, setRnd] = useState(100);
  const ts = useTargets();
  const pyFiles = useMemo(() => p.files.filter((f) => ts.some((t) => t.available && t.id === f.language)), [p, ts]);
  const [bench, setBench] = useState<Bench | null>(null);
  useEffect(() => {
    if (!fid) return;
    api.get<NonNullable<typeof layout>>(`/api/projects/${p.id}/twin/layout?file_id=${fid}`).then((l) => {
      setLayout(l);
      setInputs(Object.fromEntries(Object.entries(l.domains).map(([k, d]) => [k, d.baseline])));
    });
  }, [fid]);
  return <div className="space-y-3">
    <div className={card + " flex flex-wrap items-center gap-3"}>
      <span className="text-sm">Original:</span><FilePicker p={p} value={fid} onChange={setFid} />
      <span className="text-sm">Candidate:</span>
      <select className="rounded border px-2 py-1 text-sm" value={cand} onChange={(e) => setCand(e.target.value)}>
        {ts.filter((t) => t.status !== "planned").map((t) => <option key={t.id} value={`generated:${t.id}`} disabled={!t.available}>Generated {t.name}{t.available ? "" : " (worker unavailable)"}</option>)}
        {pyFiles.map((f) => <option key={f.id} value={`file:${f.id}`}>{f.path} ({f.language})</option>)}</select>
    </div>
    {layout && <div className={card}>
      <h2 className="mb-2 font-semibold">Side-by-side execution</h2>
      {layout.layout.map((rec) => <div key={rec.record} className="flex flex-wrap gap-3">
        {rec.fields.map((f) => { const d = layout.domains[f.name];
          return <label key={f.name} className="text-xs">{f.name} <span className="text-slate-400">PIC {f.pic}</span><br />
            {d?.kind === "categorical" ? <select className="rounded border px-2 py-1 text-sm" value={inputs[f.name]} onChange={(e) => setInputs({ ...inputs, [f.name]: e.target.value })}>
              {[...d.values, ...d.invalid].map((v) => <option key={v}>{v}</option>)}</select>
              : <input className="w-28 rounded border px-2 py-1 text-sm" value={inputs[f.name] ?? ""} onChange={(e) => setInputs({ ...inputs, [f.name]: e.target.value })} />}</label>; })}
      </div>)}
      <button className={btn + " mt-3"} onClick={() => run(async () => { setSingle(await api.post(`/api/projects/${p.id}/twin/run`, { file_id: fid, candidate: cand, inputs })); })}>Run both</button>
      {single && <div className="mt-3 space-y-2">
        <p className="text-sm">stdin: <code className="code rounded bg-slate-100 px-1">{JSON.stringify(single.stdin)}</code> · isolation: {single.isolation} ·{" "}
          <b className={single.match ? "text-emerald-700" : "text-red-700"}>{single.match ? "outputs identical" : "MISMATCH"}</b></p>
        <Outputs o={single.original} c={single.candidate} diffs={single.diffs} label={single.candidate_label} /></div>}
    </div>}
    <div className={card}>
      <h2 className="mb-2 font-semibold">Differential testing (boundary values + seeded random)</h2>
      <div className="flex items-center gap-3 text-sm">
        <label>Seed <input type="number" className="w-32 rounded border px-2 py-1" value={seed} onChange={(e) => setSeed(Number(e.target.value))} /></label>
        <label>Random cases <input type="number" min={0} max={500} className="w-20 rounded border px-2 py-1" value={rnd} onChange={(e) => setRnd(Number(e.target.value))} /></label>
        <button className={btn} disabled={!fid} onClick={() => run(async () => { setDiff(await api.post(`/api/projects/${p.id}/twin/differential`, { file_id: fid, candidate: cand, seed, random_cases: rnd })); })}>Run differential</button>
      </div>
      {diff && <DiffReport d={diff} />}
    </div>
    <div className={card}>
      <h2 className="mb-2 font-semibold">Benchmark (same 1001-case workload, 3 repeated isolated runs per subject)</h2>
      <button className={btn} disabled={!fid} onClick={() => run(async () => { setBench(await api.post(`/api/projects/${p.id}/benchmark`, { file_id: fid, targets: ts.filter((t) => t.available).map((t) => t.id), repeats: 3 })); })}>Run benchmark (~3 min)</button>
      {bench && <BenchTable b={bench} />}
    </div>
  </div>;
}

type Stat = { n: number; min: number; median: number; p95: number; max: number } | null;
type Bench = { cases_per_run: number; repeats: number; definitions: Record<string, string>; subjects: Record<string, { aggregate: Record<string, Stat>; runs: { toolchain: string }[] }> };

function BenchTable({ b }: { b: Bench }) {
  const keys = ["host_wall_ms", "container_roundtrip_ms", "compile_ms", "first_case_ms", "case_latency_median_ms", "compile_peak_rss_kb", "exec_peak_rss_kb"];
  const f = (s: Stat) => (s ? `${s.median} (${s.min}–${s.max})` : "n/a");
  return <div className="mt-3 text-sm">
    <table className="w-full"><thead className="text-left text-slate-500"><tr><th>Metric (median, min–max over {b.repeats} runs)</th>{Object.keys(b.subjects).map((s) => <th key={s}>{s}</th>)}</tr></thead>
      <tbody>{keys.map((k) => <tr key={k} className="border-t"><td className="font-mono text-xs">{k}</td>{Object.values(b.subjects).map((s, i) => <td key={i} className="font-mono text-xs">{f(s.aggregate[k])}</td>)}</tr>)}
        <tr className="border-t"><td className="text-xs">toolchain</td>{Object.values(b.subjects).map((s, i) => <td key={i} className="text-xs">{s.runs[0]?.toolchain}</td>)}</tr></tbody></table>
    <ul className="mt-2 list-disc pl-5 text-xs text-slate-500">{Object.entries(b.definitions).map(([k, v]) => <li key={k}><b>{k}</b>: {v}</li>)}</ul>
  </div>;
}
function DiffReport({ d }: { d: any }) {
  const s = d.summary;
  return <div className="mt-3 space-y-3 text-sm">
    <div className={`rounded p-3 ${s.mismatches ? "bg-red-50 text-red-900" : "bg-emerald-50 text-emerald-900"}`}>
      <b>{s.verdict}</b> · {s.cases} cases · {s.matches} matched · {s.mismatches} mismatched · seed {s.seed} · case-set {s.case_set_sha256.slice(0, 12)}… · {s.isolation}</div>
    {s.headline && <div className="rounded border border-red-300 p-3">
      <div className="font-semibold">Simplest counterexample ({s.headline.id})</div>
      <div className="code">{Object.entries(s.headline.inputs).map(([k, v]) => `${k}=${v}`).join("  ")}</div>
      <table className="mt-2 text-sm"><thead><tr className="text-left text-slate-500"><th className="pr-6">Output</th><th className="pr-6">Original COBOL</th><th>Candidate</th></tr></thead>
        <tbody>{s.headline.diffs.map((x: Diff) => <tr key={x.key}><td className="pr-6 font-mono">{x.key}</td><td className="pr-6 font-mono">{x.original}</td><td className="font-mono text-red-700">{x.candidate}</td></tr>)}</tbody></table></div>}
    {d.mismatches.length > 0 && <details><summary className="cursor-pointer">All mismatches ({d.mismatches.length})</summary>
      <table className="mt-2 w-full text-xs"><tbody>{d.mismatches.map((m: { id: string; inputs: Record<string, string>; diffs: Diff[] }) =>
        <tr key={m.id} className="border-t"><td className="pr-2 font-mono">{m.id}</td><td className="font-mono">{Object.values(m.inputs).join(" | ")}</td>
          <td className="font-mono">{m.diffs.map((x) => `${x.key}: ${x.original} → ${x.candidate}`).join("; ")}</td></tr>)}</tbody></table></details>}
  </div>;
}

function Runs({ p }: { p: Project }) {
  const [runs, setRuns] = useState<any[]>([]);
  useEffect(() => { api.get<typeof runs>(`/api/projects/${p.id}/runs`).then(setRuns); }, [p.id]);
  return <div className={card}><h2 className="mb-2 font-semibold">Persisted execution runs</h2>
    <table className="w-full text-sm"><thead className="text-left text-slate-500"><tr><th>#</th><th>Kind</th><th>Target</th><th>Candidate</th><th>Seed</th><th>Evidence</th><th>Result</th><th>When</th></tr></thead>
      <tbody>{runs.map((r) => <tr key={r.id} className="border-t"><td>{r.id}</td><td>{r.kind}</td><td>{r.target ?? "-"}</td><td>{r.candidate}</td><td>{r.seed ?? "-"}</td>
        <td className="text-xs" title={r.toolchain ? JSON.stringify(r.toolchain, null, 1) : ""}>{r.stale ? <span className="text-amber-700">stale: {r.stale_reasons.join("; ")}</span> : <span className="text-emerald-700">current</span>}</td>
        <td>{r.kind === "differential" ? `${r.summary.mismatches}/${r.summary.cases} mismatches` : r.summary.match ? "match" : "mismatch"}</td>
        <td>{new Date(r.created_at * 1000).toLocaleString()}</td></tr>)}</tbody></table></div>;
}
