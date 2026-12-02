import { useEffect, useMemo, useState } from "react";
import { Background, Controls, MiniMap, ReactFlow, type Edge, type Node } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { api, Project } from "./api";
import { confirmAction } from "./ui";

/* eslint-disable @typescript-eslint/no-explicit-any */
type Run = (fn: () => Promise<void>) => Promise<void>;
const btn = "inline-flex h-8 items-center whitespace-nowrap rounded border border-transparent bg-[var(--rp-accent)] px-3 text-[13px] font-medium text-white hover:bg-[var(--rp-accent-hover)] disabled:cursor-not-allowed disabled:opacity-45";
const card = "rounded-md border border-[var(--rp-border)] bg-[var(--rp-surface)] p-4 text-[13px] space-y-2";
const pre = "code max-h-96 overflow-auto rounded border border-[var(--rp-border)] bg-[var(--rp-code-deep)] p-2 text-xs text-[#c3cbd5]";
const PANELS = ["Dependency Map", "Ask Your Legacy", "Documentation", "Planner", "Security", "API Playground",
  "Generated App", "Adaptive Tests", "Jobs & AI"] as const;
const COLS: Record<string, number> = { paragraph: 0, rule: 1, condition: 2, data: 3, output: 4 };
const COLORS: Record<string, string> = { paragraph: "#c7d2fe", rule: "#fde68a", condition: "#fbcfe8", data: "#bbf7d0", output: "#fecaca" };

export function Picker({ p, fid, setFid }: { p: Project; fid: number | null; setFid: (n: number) => void }) {
  const files = p.files.filter((f) => f.language === "cobol");
  useEffect(() => { if (fid === null && files.length) setFid(files[0].id); }, [p.id]);
  return <select className="rounded border px-2 py-1 text-sm" value={fid ?? ""} onChange={(e) => setFid(Number(e.target.value))}>
    {files.map((f) => <option key={f.id} value={f.id}>{f.path}</option>)}</select>;
}

export function Cite({ c }: { c: any }) {
  return c.type === "source" ? <span className="rounded bg-sky-100 px-1 font-mono">{c.file}:{c.start_line}-{c.end_line}</span>
    : <span className="rounded bg-amber-100 px-1 font-mono">{c.table}#{c.id}</span>;
}

export function DependencyMap({ p, fid, run }: { p: Project; fid: number; run: Run }) {
  const [g, setG] = useState<any>(null);
  const [kinds, setKinds] = useState<Record<string, boolean>>({ paragraph: true, data: true, output: true, condition: false, rule: false });
  const [sel, setSel] = useState<string | null>(null);
  const [impact, setImpact] = useState<any>(null);
  const [src, setSrc] = useState<string[]>([]);
  useEffect(() => { run(async () => { setG(await api.get(`/api/projects/${p.id}/graph?file_id=${fid}`)); setSrc((await api.get<any>(`/api/projects/${p.id}/files/${fid}`)).text.split("\n")); }); }, [fid]);
  const { nodes, edges } = useMemo(() => {
    if (!g) return { nodes: [] as Node[], edges: [] as Edge[] };
    const rows: Record<string, number> = {};
    const keep = g.nodes.filter((n: any) => kinds[n.kind]).sort((a: any, b: any) => (a.line ?? 0) - (b.line ?? 0));
    const hl = new Set<string>(impact ? [impact.node, ...impact.downstream.data, ...impact.downstream.outputs, ...impact.downstream.rules, ...impact.downstream.conditions] : []);
    const up = new Set<string>(impact ? [...impact.upstream.data, ...impact.upstream.paragraphs] : []);
    const nodes: Node[] = keep.map((n: any) => {
      const r = (rows[n.kind] = (rows[n.kind] ?? -1) + 1);
      return { id: n.id, position: { x: COLS[n.kind] * 240, y: r * 46 }, data: { label: n.label },
        style: { background: COLORS[n.kind], fontSize: 11, width: 200, border: n.id === sel ? "3px solid #111" : hl.has(n.id) ? "2px solid #dc2626" : up.has(n.id) ? "2px dashed #2563eb" : "1px solid #94a3b8" } };
    });
    const ids = new Set(nodes.map((n) => n.id));
    const edges: Edge[] = g.edges.filter((e: any) => ids.has(e.source) && ids.has(e.target) && e.kind !== "GOVERNS" && e.kind !== "FALLS_THROUGH")
      .map((e: any, i: number) => ({ id: `e${i}`, source: e.source, target: e.target, label: e.kind.toLowerCase(), labelStyle: { fontSize: 8 },
        animated: e.kind === "PERFORMS", style: { stroke: e.kind === "PERFORMS" ? "#4f46e5" : e.kind === "DISPLAYS" ? "#dc2626" : "#94a3b8" } }));
    return { nodes, edges };
  }, [g, kinds, impact, sel]);
  const node = g?.nodes.find((n: any) => n.id === sel);
  const click = (id: string) => run(async () => { setSel(id); setImpact(await api.get(`/api/projects/${p.id}/graph/impact?file_id=${fid}&node=${encodeURIComponent(id)}`)); });
  if (!g) return null;
  return <div className="space-y-2">
    <div className="flex flex-wrap items-center gap-3 text-xs">
      <span>{g.stats.nodes} nodes · {g.stats.edges} edges · migration order (callees first): <b>{g.migration_order.join(" → ")}</b></span>
      {Object.keys(kinds).map((k) => <label key={k}><input type="checkbox" checked={kinds[k]} onChange={(e) => setKinds({ ...kinds, [k]: e.target.checked })} /> {k}</label>)}
      <span className="text-slate-500">External modules: {g.external_modules.status}</span>
    </div>
    <div className="grid grid-cols-[1fr_360px] gap-3">
      <div className="h-[560px] rounded border"><ReactFlow nodes={nodes} edges={edges} fitView onNodeClick={(_, n) => click(n.id)} minZoom={0.1}><Background /><Controls /><MiniMap /></ReactFlow></div>
      <div className="space-y-2 text-xs">
        {!node && <p className="text-slate-500">Click a node to see its source and change impact. Red = downstream (affected), blue dashed = upstream (depends on).</p>}
        {node && <>
          <div className="font-semibold">{node.id} <span className="text-slate-500">line {node.line}{node.end_line ? `-${node.end_line}` : ""}</span></div>
          <pre className={pre}>{src.slice((node.line ?? 1) - 1, node.end_line ?? node.line ?? 1).join("\n")}</pre>
          {impact && <div>
            <div><b>Change impact (downstream)</b></div>
            <div>Outputs: {impact.downstream.outputs.map((x: string) => x.split(":")[1]).join(", ") || "none"}</div>
            <div>Data: {impact.downstream.data.map((x: string) => x.split(":")[1]).join(", ") || "none"}</div>
            <div>Rules: {impact.downstream.rules.map((x: string) => x.split(":")[1]).join(", ") || "none"}</div>
            <div className="mt-1"><b>Upstream</b>: {[...impact.upstream.data, ...impact.upstream.paragraphs].map((x: string) => x.split(":")[1]).join(", ") || "none"}</div>
            <div className="mt-1 text-slate-500">{impact.method}</div></div>}
        </>}
      </div>
    </div>
  </div>;
}

export function Ask({ p, run, initial }: { p: Project; run: Run; initial?: string }) {
  const [q, setQ] = useState(initial || "How is the quantity discount calculated?");
  const [mode, setMode] = useState("deterministic");
  const [r, setR] = useState<any>(null);
  return <div className={card}>
    <div className="flex gap-2"><input className="flex-1 rounded border px-2 py-1 text-sm" value={q} onChange={(e) => setQ(e.target.value)} />
      <select className="rounded border text-sm" value={mode} onChange={(e) => setMode(e.target.value)}><option value="deterministic">Evidence search (no AI)</option><option value="bedrock">Bedrock answer</option></select>
      <button className={btn} onClick={() => run(async () => setR(await api.post(`/api/projects/${p.id}/ask`, { question: q, mode })))}>Ask</button></div>
    <p className="text-xs text-slate-500">Uploaded source is treated as untrusted data. Every excerpt below is a validated citation (file + line range, or a stored evidence record).</p>
    {r && <div className="space-y-2 text-sm">
      <div className="text-xs"><b>{r.answer_source}</b></div>
      <pre className="whitespace-pre-wrap rounded bg-slate-50 p-2 text-xs">{r.answer}</pre>
      {r.evidence.map((h: any) => <details key={h.chunk_id} className="text-xs"><summary className="cursor-pointer"><Cite c={h.citation} /> {h.title} <span className="text-slate-400">bm25 {h.bm25}</span></summary><pre className={pre}>{h.text}</pre></details>)}
    </div>}
  </div>;
}

export function Docs({ p, fid, run }: { p: Project; fid: number; run: Run }) {
  const [d, setD] = useState<any>(null);
  const [fresh, setFresh] = useState<any>(null);
  const gen = (kind: string) => run(async () => { const x = await api.get<any>(`/api/projects/${p.id}/docs?file_id=${fid}&kind=${kind}`); setD(x); setFresh(await api.get(`/api/projects/${p.id}/artifacts/${x.artifact_id}/freshness`)); });
  return <div className={card}>
    <div className="flex flex-wrap gap-2">{["business-rules", "architecture", "technical", "onboarding", "io-contract"].map((k) => <button key={k} className={btn} onClick={() => gen(k)}>{k}</button>)}</div>
    {d && <div className="space-y-1 text-xs">
      <div>{d.name} · {d.regenerated ? "regenerated" : "reused (source and evidence unchanged)"} · fresh: <b>{String(fresh?.fresh)}</b> {fresh?.reasons?.join("; ")} ·{" "}
        <a className="text-indigo-700 underline" href={`/api/projects/${p.id}/artifacts/${d.artifact_id}/download`}>download</a></div>
      <pre className={pre + " max-h-[520px] whitespace-pre-wrap"}>{d.content}</pre></div>}
  </div>;
}

export function Planner({ p, fid, run }: { p: Project; fid: number; run: Run }) {
  const [team, setTeam] = useState("");
  const [r, setR] = useState<any>(null);
  return <div className={card}>
    <div className="flex items-center gap-2 text-sm"><input className="rounded border px-2 py-1" placeholder="team languages, e.g. java" value={team} onChange={(e) => setTeam(e.target.value)} />
      <button className={btn} onClick={() => run(async () => setR(await api.post(`/api/projects/${p.id}/plan`, { file_id: fid, team_languages: team.split(",").map((s) => s.trim()).filter(Boolean) })))}>Plan modernization</button></div>
    {r && <div className="space-y-2 text-sm">
      <div className="text-lg">Recommendation: <b className="uppercase">{r.recommendation.action}</b> <span className="text-sm text-slate-500">confidence {r.recommendation.confidence} · target {r.target.recommended ?? "none"}</span></div>
      <ul className="list-disc pl-5 text-xs">{r.recommendation.reasons.map((x: string) => <li key={x}>{x}</li>)}</ul>
      {r.recommendation.missing_evidence.length > 0 && <div className="text-xs text-amber-800">Missing evidence: {r.recommendation.missing_evidence.join("; ")}</div>}
      <table className="w-full text-xs"><thead className="text-left text-slate-500"><tr><th>Candidate</th><th>Run</th><th>Cases</th><th>Mismatches</th><th>Symbolic</th><th>Fresh</th></tr></thead>
        <tbody>{r.candidates.map((c: any) => <tr key={c.candidate + c.run_id} className="border-t"><td>{c.candidate}</td><td>{c.kind} #{c.run_id}</td><td>{c.cases}</td><td>{c.mismatches}</td><td>{c.symbolic ?? "-"}</td><td>{c.stale ? "stale" : "yes"}</td></tr>)}</tbody></table>
      <div className="text-xs"><b>Migration order</b>: {r.migration_order.map((m: any) => `${m.paragraph} (${m.rules} rules, ${m.high_criticality} high)`).join(" → ")}</div>
      {r.retire_candidates.length > 0 && <div className="text-xs"><b>Retire candidates</b>: {r.retire_candidates.map((x: any) => `${x.rule_id} lines ${x.lines.join("-")} (${x.why})`).join("; ")}</div>}
      <details className="text-xs"><summary className="cursor-pointer">Assumptions</summary><ul className="list-disc pl-5">{r.assumptions.map((a: string) => <li key={a}>{a}</li>)}</ul></details>
    </div>}
  </div>;
}

export function Security({ p, run }: { p: Project; run: Run }) {
  const [r, setR] = useState<any>(null);
  return <div className={card}>
    <button className={btn} onClick={() => run(async () => setR(await api.post(`/api/projects/${p.id}/security`)))}>Run security autopsy</button>
    {r && <div className="text-sm">
      <div>Confirmed <b>{r.counts.confirmed}</b> · suggestions {r.counts.suggestion} · tools {Object.entries(r.tools).map(([k, v]) => `${k}: ${v}`).join(", ")}</div>
      <div className="text-xs text-slate-500">{r.coverage_note}</div>
      <table className="mt-2 w-full text-xs"><thead className="text-left text-slate-500"><tr><th>Status</th><th>Severity</th><th>Rule</th><th>Location</th><th>Description</th><th>Snippet (redacted)</th></tr></thead>
        <tbody>{r.findings.map((x: any, i: number) => <tr key={i} className="border-t align-top"><td className={x.status === "confirmed" ? "font-semibold text-red-700" : "text-amber-700"}>{x.status}</td><td>{x.severity}</td><td className="font-mono">{x.rule}</td><td className="font-mono">{x.file}:{x.line}</td><td>{x.description}</td><td className="font-mono">{x.snippet}</td></tr>)}</tbody></table>
    </div>}
  </div>;
}

export function useContract(p: Project, fid: number) {
  const [c, setC] = useState<any>(null);
  useEffect(() => { api.get(`/api/projects/${p.id}/apis/${fid}/contract`).then(setC); }, [fid]);
  return c;
}

export function FormFields({ c, values, setValues }: { c: any; values: Record<string, string>; setValues: (v: Record<string, string>) => void }) {
  return <div className="flex flex-wrap gap-3">{Object.entries(c.request_schema.properties).map(([k, s]: any) =>
    <label key={k} className="text-xs">{k} <span className="text-slate-400">{s.description}</span><br />
      {s.enum ? <select className="rounded border px-2 py-1 text-sm" value={values[k] ?? ""} onChange={(e) => setValues({ ...values, [k]: e.target.value })}><option value="" />{s.enum.map((v: string) => <option key={v}>{v}</option>)}</select>
        : <input className={`w-32 rounded border px-2 py-1 text-sm ${values[k] && !new RegExp(s.pattern).test(values[k]) ? "border-red-500" : ""}`} value={values[k] ?? ""} onChange={(e) => setValues({ ...values, [k]: e.target.value })} />}</label>)}</div>;
}

export function ApiPlayground({ p, fid, run }: { p: Project; fid: number; run: Run }) {
  const c = useContract(p, fid);
  const [body, setBody] = useState("");
  const [engine, setEngine] = useState("cobol");
  const [r, setR] = useState<any>(null);
  useEffect(() => { if (c) setBody(JSON.stringify(Object.fromEntries(Object.entries(c.request_schema.properties).map(([k, s]: any) => [k, s.enum ? s.enum[0] : s.example ?? ""])), null, 1)); }, [c]);
  if (!c) return null;
  return <div className={card}>
    <div className="text-sm">POST <code>/api/projects/{p.id}/apis/{fid}/invoke?engine=</code> · <a className="text-indigo-700 underline" href={`/api/projects/${p.id}/apis/${fid}/openapi.json`} target="_blank">OpenAPI 3.1</a> · source sha256 {c.source_sha256.slice(0, 12)}…</div>
    <div className="grid grid-cols-2 gap-3">
      <div><textarea className="code h-48 w-full rounded border p-2" value={body} onChange={(e) => setBody(e.target.value)} />
        <div className="flex gap-2"><select className="rounded border text-sm" value={engine} onChange={(e) => setEngine(e.target.value)}>{["cobol", "python", "java"].map((x) => <option key={x}>{x}</option>)}</select>
          <button className={btn} onClick={() => run(async () => { try { setR(await api.post(`/api/projects/${p.id}/apis/${fid}/invoke?engine=${engine}`, JSON.parse(body))); } catch (e) { setR({ error: (e as Error).message }); } })}>Send</button></div></div>
      <pre className={pre}>{r ? JSON.stringify(r, null, 1) : "Response appears here. Invalid requests are rejected with 422 against the contract."}</pre>
    </div>
    <details className="text-xs"><summary className="cursor-pointer">Request / response schema</summary><pre className={pre}>{JSON.stringify({ request: c.request_schema, response: c.response_schema }, null, 1)}</pre></details>
  </div>;
}

export function GeneratedApp({ p, fid, run }: { p: Project; fid: number; run: Run }) {
  const c = useContract(p, fid);
  const [values, setValues] = useState<Record<string, string>>({});
  const [cmp, setCmp] = useState<any>(null);
  const [ui, setUi] = useState<any>(null);
  useEffect(() => { if (c) setValues(Object.fromEntries(Object.entries(c.request_schema.properties).map(([k, s]: any) => [k, s.enum ? s.enum[0] : s.example ?? ""]))); }, [c]);
  if (!c) return null;
  const keys = c.io.outputs.map((o: any) => o.key);
  return <div className={card}>
    <h2 className="font-semibold">Generated form for {c.program_id} (from the parsed input/output schema)</h2>
    <FormFields c={c} values={values} setValues={setValues} />
    <div className="flex gap-2"><button className={btn} onClick={() => run(async () => { try { setCmp(await api.post(`/api/projects/${p.id}/apis/${fid}/compare`, values)); } catch (e) { setCmp({ error: (e as Error).message }); } })}>Run legacy vs modern</button>
      <button className={btn + " bg-slate-600"} onClick={() => run(async () => setUi(await api.get(`/api/projects/${p.id}/apis/${fid}/ui`)))}>Generate standalone app</button>
      {ui && <a className="self-center text-sm text-indigo-700 underline" href={`/api/projects/${p.id}/artifacts/${ui.artifact_id}/download`}>download {ui.name}</a>}</div>
    {cmp?.error && <div className="text-sm text-red-700">{cmp.error}</div>}
    {cmp?.results && <table className="w-full text-xs"><thead><tr className="text-left text-slate-500"><th>Output</th>{Object.keys(cmp.results).map((e) => <th key={e}>{e === "cobol" ? "Legacy (GnuCOBOL)" : `Modern (${e})`} {cmp.identical[e] ? "✓" : "≠"}</th>)}</tr></thead>
      <tbody>{keys.map((k: string) => <tr key={k} className="border-t"><td className="font-mono">{k}</td>{Object.values(cmp.results).map((r: any, i) => <td key={i} className={`font-mono ${r.outputs[k] !== cmp.results.cobol.outputs[k] ? "text-red-700" : ""}`}>{r.outputs[k] ?? "-"}</td>)}</tr>)}</tbody></table>}
    {ui && <details className="text-xs"><summary className="cursor-pointer">Generated source</summary><pre className={pre}>{ui.content}</pre></details>}
  </div>;
}

export function Adaptive({ p, fid, run }: { p: Project; fid: number; run: Run }) {
  const [cand, setCand] = useState("generated:python");
  const [mut, setMut] = useState<any>(null);
  const [r, setR] = useState<any>(null);
  return <div className={card}>
    <div className="flex items-center gap-2 text-sm"><select className="rounded border" value={cand} onChange={(e) => setCand(e.target.value)}><option value="generated:python">Generated Python</option><option value="generated:java">Generated Java</option></select>
      <button className={btn} onClick={() => run(async () => setMut((await api.post<any>(`/api/projects/${p.id}/mutation`, { file_id: fid, candidate: cand, limit: 30 })).summary))}>1 · Mutation test (30)</button>
      <button className={btn} onClick={() => run(async () => setR(await api.post(`/api/projects/${p.id}/adaptive`, { file_id: fid, candidate: cand })))}>2 · Investigate survivors</button></div>
    {mut && <div className="text-xs">Mutation: {JSON.stringify(mut.counts)} · score {mut.mutation_score} · suite {mut.suite_cases} cases (includes adaptive regression cases)</div>}
    {r && <div className="text-xs space-y-1"><div>{JSON.stringify(r.counts)} · regression cases now {r.regression_cases}. {r.note}</div>
      {r.mutants.map((m: any) => <div key={m.id} className="rounded border p-2"><b>{m.description}</b> at line {m.line}: <code>{m.mutated_line}</code> → <b>{m.classification}</b>
        {m.distinguishing_input && <div>{m.distinguishing_input.method}: {JSON.stringify(m.distinguishing_input.inputs)} · {m.distinguishing_input.diffs.map((d: any) => `${d.key} ${d.original} vs mutant ${d.candidate}`).join(", ")} · added to regression: {String(m.added_to_regression)}</div>}
        {m.symbolic && <div>symbolic: {m.symbolic.status}</div>}</div>)}</div>}
  </div>;
}

export function JobsAI({ p, fid, run }: { p: Project; fid: number; run: Run }) {
  const [cand, setCand] = useState("generated:python");
  const [jobs, setJobs] = useState<any[]>([]);
  const [cur, setCur] = useState<any>(null);
  const [ai, setAi] = useState<any>(null);
  const [q, setQ] = useState("What changes if the freight threshold changes?");
  const [inv, setInv] = useState<any>(null);
  const load = () => api.get<any[]>(`/api/projects/${p.id}/jobs`).then(setJobs);
  useEffect(() => { load(); api.get("/api/ai/status").then(setAi); }, [p.id]);
  useEffect(() => {
    if (!cur || !["queued", "running"].includes(cur.status)) return;
    const t = setInterval(async () => { const j = await api.get<any>(`/api/jobs/${cur.id}`); setCur(j); if (!["queued", "running"].includes(j.status)) load(); }, 1000);
    return () => clearInterval(t);
  }, [cur?.id, cur?.status]);
  const start = (kind: string) => run(async () => { setCur(await api.post(`/api/projects/${p.id}/jobs`, { file_id: fid, candidate: cand, kind })); load(); });
  return <div className="space-y-3">
    <div className={card}>
      <div className="flex items-center gap-2 text-sm"><select className="rounded border" value={cand} onChange={(e) => setCand(e.target.value)}>
        {[["generated:python", "Generated Python"], ["generated:java", "Generated Java"], ...p.files.filter((f) => ["python", "java"].includes(f.language)).map((f) => [`file:${f.id}`, f.path])].map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
        <button className={btn} onClick={() => start("quick")}>Quick Investigation</button>
        <button className={btn + " bg-emerald-700"} onClick={() => start("full")}>Full Verification</button></div>
      <p className="text-xs text-slate-500">Quick = seeded sample (labelled SAMPLED, never complete). Full = hunt + Z3 + mutation + adaptive + passport, reusing cached evidence.</p>
      {cur && <div className="space-y-1 text-sm">
        <div><b>{cur.mode.label}</b> job #{cur.id}: {cur.status} · {cur.message}</div>
        <div className="h-3 w-full rounded bg-slate-200"><div className="h-3 rounded bg-indigo-600" style={{ width: `${Math.round(cur.progress * 100)}%` }} /></div>
        {["queued", "running"].includes(cur.status) && <button className={btn + " bg-red-600"} onClick={() => run(async () => { if (!(await confirmAction("Cancel this job?", "Running worker containers for this job are stopped. Evidence already recorded is kept; this step will need to be re-run.", { confirm: "Cancel job" }))) return; setCur(await api.post(`/api/jobs/${cur.id}/cancel`)); })}>Cancel</button>}
        <div className="text-xs">{cur.steps.map((s: any) => `${s.step} ${s.ms} ms`).join(" · ")}</div>
        {cur.result && <pre className={pre}>{JSON.stringify(cur.result, null, 1)}</pre>}
        {cur.error && <div className="text-xs text-red-700">{cur.error.split("\n")[0]}</div>}</div>}
      <table className="w-full text-xs"><tbody>{jobs.map((j) => <tr key={j.id} className="cursor-pointer border-t" onClick={() => run(async () => setCur(await api.get(`/api/jobs/${j.id}`)))}><td>#{j.id}</td><td>{j.label}</td><td>{j.status}</td><td>{Math.round(j.progress * 100)}%</td><td>{j.message}</td></tr>)}</tbody></table>
    </div>
    <div className={card}>
      <h2 className="font-semibold">AI integration status</h2>
      {ai && <div className="text-xs">mode <b>{ai.mode}</b> · model {ai.model_id ?? "not set"} · credentials {ai.credentials} · Strands installed {String(ai.strands_installed)} · live call: {ai.live_call}
        {ai.mode !== "bedrock-configured" && <p className="mt-1 text-slate-600">{ai.instructions}</p>}</div>}
      <div className="flex gap-2"><input className="flex-1 rounded border px-2 py-1 text-sm" value={q} onChange={(e) => setQ(e.target.value)} />
        <button className={btn} onClick={() => run(async () => setInv(await api.post(`/api/projects/${p.id}/investigate`, { file_id: fid, question: q })))}>Investigate (tools)</button></div>
      {inv && <div className="text-xs"><b>{inv.answer_source}</b> · tool calls: {inv.tool_calls.map((t: any) => t.tool).join(", ")}<pre className="whitespace-pre-wrap rounded bg-slate-50 p-2">{inv.answer}</pre>
        {inv.plan && <div>Planner: {inv.plan.action} ({inv.plan.reasons.join("; ")})</div>}</div>}
    </div>
  </div>;
}

export default function Enterprise({ p, run }: { p: Project; run: Run }) {
  const [panel, setPanel] = useState<(typeof PANELS)[number]>("Dependency Map");
  const [fid, setFid] = useState<number | null>(null);
  return <div className="space-y-3">
    <div className={card + " flex flex-wrap items-center gap-2"}><Picker p={p} fid={fid} setFid={setFid} />
      {PANELS.map((x) => <button key={x} onClick={() => setPanel(x)} className={`rounded px-2 py-1 text-xs ${panel === x ? "bg-slate-900 text-white" : "border"}`}>{x}</button>)}</div>
    {fid !== null && <>
      {panel === "Dependency Map" && <DependencyMap p={p} fid={fid} run={run} />}
      {panel === "Ask Your Legacy" && <Ask p={p} run={run} />}
      {panel === "Documentation" && <Docs p={p} fid={fid} run={run} />}
      {panel === "Planner" && <Planner p={p} fid={fid} run={run} />}
      {panel === "Security" && <Security p={p} run={run} />}
      {panel === "API Playground" && <ApiPlayground p={p} fid={fid} run={run} />}
      {panel === "Generated App" && <GeneratedApp p={p} fid={fid} run={run} />}
      {panel === "Adaptive Tests" && <Adaptive p={p} fid={fid} run={run} />}
      {panel === "Jobs & AI" && <JobsAI p={p} fid={fid} run={run} />}
    </>}
  </div>;
}
