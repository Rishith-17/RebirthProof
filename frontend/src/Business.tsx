import { useEffect, useState } from "react";
import { api, Project } from "./api";
import { confirmAction } from "./ui";

/* eslint-disable @typescript-eslint/no-explicit-any */
type Run = (fn: () => Promise<void>) => Promise<void>;
const btn = "inline-flex h-8 items-center whitespace-nowrap rounded border border-transparent bg-[var(--rp-accent)] px-3 text-[13px] font-medium text-[var(--rp-on-accent)] hover:bg-[var(--rp-accent-hover)] disabled:cursor-not-allowed disabled:opacity-45";
const btn2 = "inline-flex h-7 items-center whitespace-nowrap rounded border border-[var(--rp-border-strong)] bg-[var(--rp-surface-2)] px-2 text-xs hover:bg-[var(--rp-subtle)] disabled:opacity-45";
const card = "rounded-md border border-[var(--rp-border)] bg-[var(--rp-surface)] p-4 text-[13px] space-y-2";
const pre = "code max-h-80 overflow-auto rounded border border-[var(--rp-border)] bg-[var(--rp-code-deep)] p-2 text-xs text-[#c3cbd5]";
const PANELS = ["Database Migration", "Inventory Demo", "Time Machine", "Financial Impact", "Policy Manager",
  "History & Rollback", "Deployment Readiness"] as const;
const STATUS: Record<string, string> = { pass: "bg-emerald-100 text-emerald-800", fail: "bg-red-100 text-red-800", missing: "bg-amber-100 text-amber-900",
  stale: "bg-orange-100 text-orange-900", waived: "bg-sky-100 text-sky-900", "not-applicable": "bg-slate-100 text-slate-600" };

export function useDatasets(p: Project) {
  const [ds, setDs] = useState<any[]>([]);
  const load = () => api.get<any[]>(`/api/projects/${p.id}/datasets`).then(setDs);
  useEffect(() => { load(); }, [p.id]);
  return { ds, load };
}

export function useJob(onDone: (j: any) => void) {
  const [job, setJob] = useState<any>(null);
  useEffect(() => {
    if (!job || !["queued", "running"].includes(job.status)) return;
    const t = setInterval(async () => { const j = await api.get<any>(`/api/jobs/${job.id}`); setJob(j); if (!["queued", "running"].includes(j.status)) onDone(j); }, 1000);
    return () => clearInterval(t);
  }, [job?.id, job?.status]);
  return [job, setJob] as const;
}

export function JobBar({ job, run, setJob }: { job: any; run: Run; setJob: (j: any) => void }) {
  if (!job) return null;
  return <div className="space-y-1 text-xs">
    <div>{job.mode?.label ?? job.kind} #{job.id}: <b>{job.status}</b> · {job.message}</div>
    <div className="h-2 w-full rounded bg-slate-200"><div className="h-2 rounded bg-indigo-600" style={{ width: `${Math.round(job.progress * 100)}%` }} /></div>
    {["queued", "running"].includes(job.status) && <button className={btn2} onClick={() => run(async () => setJob(await api.post(`/api/jobs/${job.id}/cancel`)))}>Cancel</button>}
    {job.error && <div className="text-red-700">{job.error.split("\n")[0]}</div>}
  </div>;
}

export function DataMigration({ p, run }: { p: Project; run: Run }) {
  const { ds, load } = useDatasets(p);
  const [sel, setSel] = useState<number | null>(null);
  const [insp, setInsp] = useState<any>(null);
  const [mapping, setMapping] = useState("");
  const [table, setTable] = useState<string | null>(null);
  const [pv, setPv] = useState<any>(null);
  const [mig, setMig] = useState<any>(null);
  const [rec, setRec] = useState<any>(null);
  const [ext, setExt] = useState<number | "">("");
  useEffect(() => { api.get<any>("/api/datamig/demo-mapping").then((m) => setMapping(JSON.stringify(m, null, 1))); }, []);
  const inspect = (id: number) => run(async () => { setSel(id); const i = await api.get<any>(`/api/projects/${p.id}/datasets/${id}/inspect`); setInsp(i); const t = Object.keys(i.tables)[0]; setTable(t === "csv" ? null : t); });
  const body = () => ({ dataset_id: sel, table, mapping: JSON.parse(mapping) });
  const upload = (e: React.ChangeEvent<HTMLInputElement>) => { const f = e.target.files?.[0]; if (!f) return; const fd = new FormData(); fd.append("file", f); run(async () => { await api.upload(`/api/projects/${p.id}/datasets`, fd); await load(); }); };
  return <div className="space-y-3">
    <div className={card}>
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <button className={btn} onClick={() => run(async () => { await api.post(`/api/projects/${p.id}/datasets/demo`); await load(); })}>Load synthetic demo datasets</button>
        <label className="text-xs">Upload CSV / SQLite: <input type="file" accept=".csv,.sqlite,.db" onChange={upload} /></label>
        <span className="text-xs text-slate-500">CSV (UTF-8) and SQLite 3 only. Uploaded databases are opened read-only with extensions, triggers and views disabled. Originals are kept read-only.</span></div>
      <table className="w-full text-xs"><tbody>{ds.map((d) => <tr key={d.id} className={`cursor-pointer border-t ${sel === d.id ? "bg-indigo-50" : ""}`} onClick={() => inspect(d.id)}>
        <td>#{d.id}</td><td>{d.name}</td><td>{d.kind}</td><td>{d.size} B</td><td className="font-mono">{d.sha256.slice(0, 12)}…</td><td>{d.synthetic ? "SYNTHETIC" : ""}</td></tr>)}</tbody></table>
    </div>
    {insp && <div className={card}>
      <h3 className="font-semibold">Schema: {insp.dataset.name}</h3>
      {Object.entries(insp.tables).map(([t, v]: any) => <div key={t} className="text-xs"><b>{t}</b> · {v.rows} rows
        <table className="mt-1 w-full"><tbody>{v.columns.map((c: any) => <tr key={c.name} className="border-t"><td className="font-mono">{c.name}</td><td>{c.inferred_type}</td><td>nulls {c.nulls}</td><td>distinct {c.distinct}</td><td className="font-mono">{c.sample.join(" | ")}</td></tr>)}</tbody></table>
        {v.warnings.length > 0 && <div className="text-amber-800">{v.warnings.join("; ")}</div>}</div>)}
      <div className="text-xs">Column mapping (types: integer, decimal:N, text:N, date, boolean; money columns must be decimal):</div>
      <textarea className="code h-48 w-full rounded border p-2" value={mapping} onChange={(e) => setMapping(e.target.value)} />
      <div className="flex gap-2">
        <button className={btn} onClick={() => run(async () => setPv(await api.post(`/api/projects/${p.id}/migrations/preview`, body())))}>Preview (dry run)</button>
        <button className={btn + " bg-emerald-700"} onClick={() => run(async () => { setMig(await api.post(`/api/projects/${p.id}/migrations`, body())); setRec(null); })}>Execute migration</button></div>
      {pv && <div className="text-xs">Preview: {pv.source_rows} rows → {pv.would_migrate} would migrate, {pv.would_reject} rejected
        <ul className="list-disc pl-5 text-red-700">{pv.rejected.map((r: any) => <li key={r.source_row}>row {r.source_row}: {r.errors.join("; ")}</li>)}</ul></div>}
    </div>}
    {mig && <div className={card}>
      <h3 className="font-semibold">Migration #{mig.migration_id}: {mig.status}</h3>
      <div className="text-xs">{mig.source_rows} source rows · {mig.migrated} migrated · {mig.rejected} rejected {mig.error && <span className="text-red-700">· {mig.error} (rolled back: {String(mig.rolled_back)})</span>}</div>
      {mig.status === "succeeded" && <div className="flex flex-wrap items-center gap-2 text-xs">
        <a className="text-indigo-700 underline" href={`/api/projects/${p.id}/migrations/${mig.migration_id}/download`}>download migrated CSV</a>
        <a className="text-indigo-700 underline" href={`/api/projects/${p.id}/migrations/${mig.migration_id}/download?what=rejected`}>download rejected records</a>
        <button className={btn2} onClick={() => run(async () => setRec(await api.post(`/api/projects/${p.id}/migrations/${mig.migration_id}/reconcile`, {})))}>Reconcile against migrated target</button>
        <select className="rounded border" value={ext} onChange={(e) => setExt(e.target.value ? Number(e.target.value) : "")}><option value="">…or an externally migrated dataset</option>{ds.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</select>
        <button className={btn2} disabled={ext === ""} onClick={() => run(async () => setRec(await api.post(`/api/projects/${p.id}/migrations/${mig.migration_id}/reconcile`, { external_dataset_id: ext })))}>Reconcile external</button></div>}
    </div>}
    {rec && <div className={card}>
      <h3 className={`font-semibold ${rec.status === "RECONCILED" ? "text-emerald-700" : "text-red-700"}`}>{rec.status} ({rec.target})</h3>
      <div className="flex flex-wrap gap-2 text-xs">{Object.entries(rec.counts).map(([k, v]) => <span key={k} className="rounded bg-slate-100 px-2">{k}: {String(v)}</span>)}</div>
      {Object.entries(rec.money).map(([k, v]: any) => <div key={k} className="text-xs">Money <b>{k}</b>: expected {v.expected_total} · actual {v.actual_total} · difference <b className={v.difference.replace(/[0.-]/g, "") ? "text-red-700" : ""}>{v.difference}</b> (exact Decimal)</div>)}
      {rec.target_modified_since_migration && <div className="text-xs text-red-700">Target file changed after migration (hash mismatch).</div>}
      {rec.mismatches.length > 0 && <table className="w-full text-xs"><thead className="text-left text-slate-500"><tr><th>Key</th><th>Source row</th><th>Column</th><th>Expected</th><th>Actual</th></tr></thead>
        <tbody>{rec.mismatches.map((m: any, i: number) => <tr key={i} className="border-t"><td>{m.key.join(",")}</td><td>{m.source_row}</td><td>{m.column}</td><td className="font-mono">{m.expected}</td><td className="font-mono text-red-700">{m.actual}</td></tr>)}</tbody></table>}
      {(rec.missing.length > 0 || rec.unexpected.length > 0) && <div className="text-xs">Missing: {rec.missing.map((k: string[]) => k.join(",")).join(" ")} · Unexpected: {rec.unexpected.map((k: string[]) => k.join(",")).join(" ")}</div>}
    </div>}
  </div>;
}

export function cobolFid(p: Project) { return p.files.find((f) => f.language === "cobol")?.id ?? null; }

export function InventoryDemo({ p, run }: { p: Project; run: Run }) {
  const fid = cobolFid(p);
  const isInv = p.files.some((f) => f.path === "INVCTL.cbl");
  const faulty = p.files.find((f) => f.path === "faulty_migration_invctl.py");
  const [res, setRes] = useState<Record<string, any>>({});
  if (!isInv) return <div className={card}>Load the <b>Inventory demo</b> project (left panel) to use this panel.</div>;
  const verify = (cand: string) => run(async () => { const r = await api.post<any>(`/api/projects/${p.id}/twin/differential`, { file_id: fid, candidate: cand, random_cases: 100 }); setRes((x) => ({ ...x, [cand]: r.summary })); });
  const cands: [string, string][] = [["generated:python", "Generated Python"], ["generated:java", "Generated Java"], ...(faulty ? [[`file:${faulty.id}`, "Faulty migration (seeded reorder defect)"] as [string, string]] : [])];
  return <div className={card}>
    <p className="text-xs text-slate-500">INVCTL processes one transaction per run. File I/O is outside the COBOL subset, so the Time Machine uses an <b>external state adapter</b>: it supplies the current item state in the input record and persists validated outputs separately. This is not native COBOL file migration.</p>
    <div className="flex flex-wrap gap-2">{cands.map(([c, l]) => <button key={c} className={btn} onClick={() => verify(c)}>Verify {l} vs GnuCOBOL</button>)}</div>
    <table className="w-full text-xs"><tbody>{Object.entries(res).map(([c, s]: any) => <tr key={c} className="border-t align-top"><td className="font-mono">{c}</td><td>{s.cases} cases</td>
      <td className={s.mismatches ? "font-semibold text-red-700" : "text-emerald-700"}>{s.verdict} ({s.mismatches} mismatches)</td>
      <td>{s.headline && <>{JSON.stringify(s.headline.inputs)} → {s.headline.diffs.map((d: any) => `${d.key}: ${d.original} vs ${d.candidate}`).join(", ")}</>}</td></tr>)}</tbody></table>
    <p className="text-xs text-slate-500">Use the Time Machine panel for the stateful replay (opening stock + 2025 transactions).</p>
  </div>;
}

export function TimeMachine({ p, run, onReplay }: { p: Project; run: Run; onReplay: (id: number) => void }) {
  const { ds, load } = useDatasets(p);
  const fid = cobolFid(p);
  const path = p.files.find((f) => f.language === "cobol")?.path ?? "";
  const domain = path.startsWith("PAYROLL") ? "payroll" : path.startsWith("INVCTL") ? "inventory" : "billing";
  const [cand, setCand] = useState("generated:python");
  const [dsid, setDsid] = useState<number | "">("");
  const [open, setOpen] = useState<number | "">("");
  const [rep, setRep] = useState<any>(null);
  const [list, setList] = useState<any[]>([]);
  const [month, setMonth] = useState<string | null>(null);
  useEffect(() => setMonth(null), [rep?.replay_id]);
  const loadList = () => api.get<any[]>(`/api/projects/${p.id}/replays`).then(setList);
  useEffect(() => { loadList(); }, [p.id]);
  const [job, setJob] = useJob(async (j) => { if (j.result) { setRep(await api.get(`/api/projects/${p.id}/replays/${j.result.replay_id}`)); onReplay(j.result.replay_id); } loadList(); });
  useEffect(() => {
    const want = { billing: "billing_2025.csv", payroll: "payroll_2025.csv", inventory: "inventory_txns_2025.csv" }[domain];
    const d = ds.find((x) => x.name === want); if (d && dsid === "") setDsid(d.id);
    const o = ds.find((x) => x.name === "inventory_opening_2025.csv"); if (o && open === "") setOpen(o.id);
  }, [ds]);
  const cands = [["generated:python", "Generated Python"], ["generated:java", "Generated Java"], ...p.files.filter((f) => ["python", "java"].includes(f.language)).map((f) => [`file:${f.id}`, f.path])];
  const maxAbs = rep ? Math.max(1, ...rep.monthly.map((m: any) => Math.abs(Number(m.net_difference)))) : 1;
  return <div className="space-y-3">
    <div className={card}>
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span>Domain <b>{domain}</b></span>
        <select className="rounded border" value={cand} onChange={(e) => setCand(e.target.value)}>{cands.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
        <select className="rounded border" value={dsid} onChange={(e) => setDsid(Number(e.target.value))}><option value="">dataset…</option>{ds.map((d) => <option key={d.id} value={d.id}>{d.name}{d.synthetic ? " (synthetic)" : ""}</option>)}</select>
        {domain === "inventory" && <select className="rounded border" value={open} onChange={(e) => setOpen(Number(e.target.value))}><option value="">opening state…</option>{ds.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</select>}
        {ds.length === 0 && <button className={btn2} onClick={() => run(async () => { await api.post(`/api/projects/${p.id}/datasets/demo`); await load(); })}>load synthetic history</button>}
        <button className={btn} disabled={!dsid || (domain === "inventory" && !open)} onClick={() => run(async () => setJob(await api.post(`/api/projects/${p.id}/replays`, { file_id: fid, candidate: cand, dataset_id: dsid, domain, opening_dataset_id: domain === "inventory" ? open : null })))}>Replay history (job)</button></div>
      <JobBar job={job} run={run} setJob={setJob} />
      <table className="w-full text-xs"><tbody>{list.map((r) => <tr key={r.id} className="cursor-pointer border-t" onClick={() => run(async () => { setRep(await api.get(`/api/projects/${p.id}/replays/${r.id}`)); onReplay(r.id); })}>
        <td>#{r.id}</td><td>{r.domain}</td><td>{r.candidate}</td><td>{r.summary.transactions} txns</td><td className={r.summary.discrepancies ? "text-red-700" : "text-emerald-700"}>{r.summary.discrepancies} discrepancies</td><td>net {r.summary.net_money_difference}</td></tr>)}</tbody></table>
    </div>
    {rep && <div className={card}>
      <h3 className="font-semibold">Replay #{rep.replay_id}: {rep.summary.verdict} {rep.stale && <span className="text-orange-700">(STALE: {rep.stale_reasons.join("; ")})</span>}</h3>
      <div className="rp-metrics grid grid-cols-2 gap-2 md:grid-cols-4" data-testid="replay-metrics">
        {([["Transactions replayed", rep.summary.transactions, rep.summary.period?.join(" → ")], ["Observed discrepancies", rep.summary.discrepancies, rep.summary.first_discrepancy ? `first: ${rep.summary.first_discrepancy}` : "none"],
          [`Observed net ${rep.summary.money_key} difference`, rep.summary.net_money_difference, `exact Decimal · ${rep.summary.sign}`], ["Dataset", rep.summary.dataset.name, rep.summary.dataset.synthetic ? "SYNTHETIC" : "uploaded"]] as [string, any, any][]).map(([l, v, h]) =>
          <div key={l} className="rounded-md border border-[var(--rp-border)] bg-[var(--rp-sunken)] px-3 py-2"><div className="text-[10.5px] font-semibold uppercase tracking-[0.1em] text-[var(--rp-muted)]">{l}</div>
            <div className={`mt-0.5 truncate font-mono text-[17px] ${l.startsWith("Observed d") && Number(v) ? "text-red-700" : ""}`}>{String(v)}</div><div className="truncate text-[11px] text-[var(--rp-muted)]">{h}</div></div>)}</div>
      <div className="text-xs">{rep.summary.transactions} transactions {rep.summary.period?.join(" → ")} · {rep.summary.discrepancies} discrepancies · net {rep.summary.money_key} difference <b>{rep.summary.net_money_difference}</b> ({rep.summary.sign}) · dataset {rep.summary.dataset.name}{rep.summary.dataset.synthetic ? " (SYNTHETIC)" : ""} · {rep.summary.side_effects}</div>
      <div className="text-[11px] text-[var(--rp-muted)]">Observed net difference per month (click a month to drill into its transactions){month && <> · showing <b>{month}</b> <button className="underline" onClick={() => setMonth(null)}>show all</button></>}</div>
      <div className="rp-months flex h-32 items-end gap-1">{rep.monthly.map((m: any) => <button key={m.month} onClick={() => setMonth(month === m.month ? null : m.month)} aria-pressed={month === m.month}
        className={`rp-month flex h-full flex-1 flex-col items-center justify-end text-[10px] ${month && month !== m.month ? "opacity-40" : ""}`} title={`${m.month}: ${m.discrepancies}/${m.transactions} discrepancies, net ${m.net_difference}`}>
        <div className={Number(m.net_difference) >= 0 ? "w-full bg-red-400" : "w-full bg-sky-400"} style={{ height: `${Math.round(Math.abs(Number(m.net_difference)) / maxAbs * 100)}px` }} />{m.month.slice(5)}</button>)}</div>
      {rep.final_state && <div className="text-xs"><b>Final stock (original vs candidate)</b>: {rep.final_state.map((x: any) => `${x.item} ${x.original_on_hand}/${x.candidate_on_hand}${x.difference ? " ≠" : ""}`).join(" · ")}</div>}
      <details className="text-xs" open><summary className="cursor-pointer">Discrepant transactions ({rep.transactions.filter((t: any) => !t.match && (!month || String(t.txn_date).startsWith(month))).length}{month ? ` in ${month}` : ""})</summary>
        <table className="rp-timeline w-full" data-testid="replay-timeline"><thead className="text-left text-slate-500"><tr><th>Txn</th><th>Date</th><th>Group</th><th>Differences</th><th>Δ</th><th>Cumulative</th></tr></thead>
          <tbody>{rep.transactions.filter((t: any) => !t.match && (!month || String(t.txn_date).startsWith(month))).slice(0, 200).map((t: any) => <tr key={t.txn_id} className="border-t"><td>{t.txn_id}</td><td>{t.txn_date}</td><td>{t.group}</td>
            <td className="font-mono">{t.diffs.map((d: any) => `${d.key} ${d.original}→${d.candidate}`).join("; ")}</td><td className="font-mono">{t.money_difference}</td><td className="font-mono">{t.cumulative_difference}</td></tr>)}</tbody></table></details>
    </div>}
  </div>;
}

export function Impact({ p, run, replayId }: { p: Project; run: Run; replayId: number | null }) {
  const [vol, setVol] = useState("1000");
  const [src, setSrc] = useState("observed-replay");
  const [rate, setRate] = useState("0.01");
  const [assume, setAssume] = useState("");
  const [r, setR] = useState<any>(null);
  if (!replayId) return <div className={card}>Run or select a replay in the Time Machine first.</div>;
  return <div className={card}>
    <div className="flex flex-wrap items-center gap-2 text-sm">Replay #{replayId} · future monthly volume <input className="w-24 rounded border px-1" value={vol} onChange={(e) => setVol(e.target.value)} />
      <select className="rounded border" value={src} onChange={(e) => setSrc(e.target.value)}><option value="observed-replay">rate observed in replayed history</option><option value="user">user-supplied rate</option></select>
      {src === "user" && <><input className="w-20 rounded border px-1" value={rate} onChange={(e) => setRate(e.target.value)} /><input className="w-72 rounded border px-1" placeholder="written assumption (required)" value={assume} onChange={(e) => setAssume(e.target.value)} /></>}
      <button className={btn} onClick={() => run(async () => setR(await api.post(`/api/projects/${p.id}/replays/${replayId}/impact`, { monthly_volume: vol ? Number(vol) : null, rate_source: vol ? src : null, user_rate: src === "user" ? rate : null, assumption: src === "user" ? assume : null })))}>Simulate impact</button></div>
    <p className="text-xs text-slate-500">Observed totals are exact Decimal sums over the replayed transactions. Projections are hypothetical. Generated test-case failure rates are never used as customer rates.</p>
    {r && <div className="grid grid-cols-2 gap-3 text-xs">
      <div><h4 className="font-semibold">OBSERVED</h4><div className="text-slate-500">{r.observed.basis}</div>
        <table className="mt-1"><tbody>{Object.entries(r.observed).filter(([k, v]) => k !== "basis" && typeof v !== "object").map(([k, v]) => <tr key={k}><td className="pr-3">{k.replace(/_/g, " ")}</td><td className="font-mono">{String(v)}</td></tr>)}</tbody></table>
        {r.observed.per_employee && <div>Per employee: {r.observed.per_employee.map((x: any) => `${x.employee_id} ${x.difference}`).join(" · ")}</div>}
        {r.observed.final_quantity_differences?.length > 0 && <div>Stock differences: {r.observed.final_quantity_differences.map((x: any) => `${x.item} ${x.difference}`).join(" · ")}</div>}
        {r.policy_context.length > 0 && <div className="mt-1">Policy context: {r.policy_context.map((x: any) => `${x.assertion} ${x.classification}`).join("; ")}</div>}</div>
      <div><h4 className="font-semibold text-amber-800">HYPOTHETICAL PROJECTION</h4>
        {r.projection ? <><table><tbody>{Object.entries(r.projection).filter(([k, v]) => !["assumptions", "HYPOTHETICAL"].includes(k) && typeof v !== "object").map(([k, v]) => <tr key={k}><td className="pr-3">{k.replace(/_/g, " ")}</td><td className="font-mono">{String(v)}</td></tr>)}</tbody></table>
          <ul className="list-disc pl-5 text-slate-500">{r.projection.assumptions.map((a: string) => <li key={a}>{a}</li>)}</ul></> : <div>No projection requested.</div>}</div>
      <div className="col-span-2"><h4 className="font-semibold">Defect priority</h4>
        <table className="w-full"><thead className="text-left text-slate-500"><tr><th>Defect</th><th>Condition</th><th>Occurrences</th><th>|Amount|</th><th>Net</th><th>Criticality</th><th>Score</th></tr></thead>
          <tbody>{r.priorities.map((x: any) => <tr key={x.defect} className="border-t"><td>{x.defect}</td><td className="font-mono">{x.condition ?? x.outputs.join(",")}</td><td>{x.occurrences}</td><td className="font-mono">{x.abs_amount}</td><td className="font-mono">{x.net_amount}</td><td>{x.criticality}</td><td className="font-mono">{x.priority_score}</td></tr>)}</tbody></table>
        <div className="text-slate-500">{r.priorities[0]?.score_formula}</div></div>
    </div>}
  </div>;
}

export function PolicyManager({ p, run }: { p: Project; run: Run }) {
  const [vs, setVs] = useState<any[]>([]);
  const [content, setContent] = useState("");
  const [actor, setActor] = useState("");
  const [role, setRole] = useState("business-owner");
  const [diff, setDiff] = useState<any>(null);
  const [pr, setPr] = useState<any>(null);
  const load = () => api.get<any[]>(`/api/projects/${p.id}/policies`).then(setVs);
  useEffect(() => { load(); }, [p.id]);
  const fid = cobolFid(p);
  const act = (v: any, action: string) => run(async () => { if (action !== "submit" && !(await confirmAction(`${action === "approve" ? "Approve" : "Reject"} ${v.policy_id} v${v.version}?`, `Recorded as ${actor} (${role}). Local demo identity: typed name and self-declared role, not authenticated authorization.`, { confirm: action === "approve" ? "Approve" : "Reject", danger: action !== "approve" }))) return; await api.post(`/api/projects/${p.id}/policies/${v.policy_id}/${v.version}`, { action, actor, role, note: `${action} in UI` }); await load(); });
  return <div className="space-y-3">
    <div className={card}>
      <div className="flex flex-wrap items-center gap-2 text-sm"><button className={btn} onClick={() => run(async () => { await api.post(`/api/projects/${p.id}/policies/demo`); await load(); })}>Register demo payroll policy (v1, approved)</button>
        <input className="rounded border px-2 py-1" placeholder="your name" value={actor} onChange={(e) => setActor(e.target.value)} />
        <select className="rounded border" value={role} onChange={(e) => setRole(e.target.value)}><option>business-owner</option><option>analyst</option><option>reviewer</option></select>
        <span className="text-xs text-slate-500">Local demo mode: names and roles are self-declared, not authenticated.</span></div>
      <table className="w-full text-xs"><thead className="text-left text-slate-500"><tr><th>Policy</th><th>Version</th><th>Status</th><th>Author</th><th>Approvals</th><th></th></tr></thead>
        <tbody>{vs.map((v) => <tr key={v.id} className="border-t"><td>{v.policy_id}</td><td>v{v.version}</td><td><b>{v.status}</b></td><td>{v.author}</td><td>{v.approvals.map((a: any) => `${a.decision} by ${a.approver} (${a.role})`).join("; ")}</td>
          <td className="space-x-1">{v.status === "draft" && <button className={btn2} disabled={!actor} onClick={() => act(v, "submit")}>submit</button>}
            {v.status === "in-review" && <><button className={btn2} disabled={!actor} onClick={() => act(v, "approve")}>approve</button><button className={btn2} disabled={!actor} onClick={() => act(v, "reject")}>reject</button></>}
            {v.version > 1 && <button className={btn2} onClick={() => run(async () => setDiff(await api.get(`/api/projects/${p.id}/policies/${v.policy_id}/compare?a=${v.version - 1}&b=${v.version}`)))}>diff v{v.version - 1}</button>}</td></tr>)}</tbody></table>
      {diff && <pre className={pre}>{diff.diff || "identical"}</pre>}
    </div>
    <div className={card}>
      <h3 className="font-semibold">Register a new version (JSON policy with assertions)</h3>
      <div className="flex gap-2"><button className={btn2} disabled={!vs.length} onClick={() => setContent(vs[vs.length - 1].content)}>start from latest version</button></div>
      <textarea className="code h-40 w-full rounded border p-2" placeholder='{"policy_id": "...", "assertions": [{"id": "...", "statement": "...", "when": "...", "expect": "..."}]}' value={content} onChange={(e) => setContent(e.target.value)} />
      <button className={btn} disabled={!actor || !content} onClick={() => run(async () => { await api.post(`/api/projects/${p.id}/policies`, { content, author: actor, note: "registered in UI" }); setContent(""); await load(); })}>Register draft</button>
    </div>
    <div className={card}>
      <h3 className="font-semibold">Evaluate candidates against the active approved policy</h3>
      <button className={btn} disabled={!fid} onClick={() => run(async () => setPr(await api.post(`/api/projects/${p.id}/policy`, { file_id: fid, candidates: ["generated:python", "generated:java"] })))}>Evaluate generated Python and Java</button>
      {pr && <div className="text-xs">Policy {pr.policy_id} v{pr.policy_version ?? "file"} · {pr.cases} cases
        {pr.candidates.map((c: any) => <div key={c.candidate}><b>{c.candidate}</b>: {c.findings.map((f: any) => `${f.assertion} ${f.classification}`).join(" · ")}</div>)}
        <p className="text-slate-500">To make an intentional correction, use Verification → Legacy policy violations → propose correction, then business-owner approval. Approved corrections are labelled approved-intentional-change, never migration-defect.</p></div>}
    </div>
  </div>;
}

export function HistoryPanel({ p, run }: { p: Project; run: Run }) {
  const [vs, setVs] = useState<any[]>([]);
  const [a, setA] = useState<number | "">("");
  const [b, setB] = useState<number | "">("");
  const [cmp, setCmp] = useState<any>(null);
  const [audit, setAudit] = useState<any>(null);
  const [rels, setRels] = useState<any[]>([]);
  const [actor, setActor] = useState("");
  const [rb, setRb] = useState<any>(null);
  const load = async () => { setVs(await api.get(`/api/projects/${p.id}/history/versions`)); setAudit(await api.get(`/api/projects/${p.id}/history/audit`)); setRels(await api.get(`/api/projects/${p.id}/releases`)); };
  useEffect(() => { load(); }, [p.id]);
  return <div className="space-y-3">
    <div className={card}>
      <h3 className="font-semibold">Releases</h3>
      <div className="flex items-center gap-2 text-sm"><input className="rounded border px-2 py-1" placeholder="your name" value={actor} onChange={(e) => setActor(e.target.value)} /><button className={btn2} onClick={() => run(load)}>refresh</button></div>
      <table className="w-full text-xs"><tbody>{rels.map((r) => <tr key={r.id} className="border-t"><td>#{r.id}</td><td>{r.kind}{r.rollback_of ? ` of #${r.rollback_of}` : ""}</td><td>{r.candidate}</td><td>{r.target}</td><td className="font-mono">{r.candidate_sha256.slice(0, 12)}…</td><td>{r.active ? <b className="text-emerald-700">ACTIVE</b> : ""}</td>
        <td>{!r.active && <button className={btn2} disabled={!actor} onClick={() => run(async () => { if (!(await confirmAction(`Roll back to release #${r.id}?`, "Gates are re-evaluated on current evidence; stale differential evidence is re-run on the restored artifact. A new rollback release becomes active if the gates pass.", { confirm: "Roll back" }))) return; try { setRb(await api.post(`/api/projects/${p.id}/releases/${r.id}/rollback`, { actor })); } catch (e) { setRb({ error: (e as Error).message }); } await load(); })}>roll back to this</button>}</td></tr>)}</tbody></table>
      {rb && <div className="text-xs">{rb.error ? <span className="text-red-700">Rollback blocked: {rb.error}</span> : <>Rolled back: new release #{rb.id} restores release #{rb.rollback_of} (artifact sha {rb.candidate_sha256.slice(0, 12)}…, integrity {JSON.stringify(rb.integrity)}). {rb.rollback_notes?.join(" ")}</>}</div>}
    </div>
    <div className={card}>
      <h3 className="font-semibold">Immutable versions ({vs.length})</h3>
      <div className="flex gap-2 text-xs"><select className="rounded border" value={a} onChange={(e) => setA(Number(e.target.value))}><option value="">A…</option>{vs.map((v) => <option key={v.id} value={v.id}>#{v.id} {v.kind} {v.ref}</option>)}</select>
        <select className="rounded border" value={b} onChange={(e) => setB(Number(e.target.value))}><option value="">B…</option>{vs.map((v) => <option key={v.id} value={v.id}>#{v.id} {v.kind} {v.ref}</option>)}</select>
        <button className={btn2} disabled={!a || !b} onClick={() => run(async () => setCmp(await api.get(`/api/projects/${p.id}/history/compare?a=${a}&b=${b}`)))}>compare</button></div>
      {cmp && <><div className="text-xs">{cmp.identical ? "identical" : `${cmp.changed_lines} changed lines`}</div><pre className={pre}>{cmp.diff}</pre></>}
    </div>
    {audit && <div className={card}>
      <h3 className="font-semibold">Audit trail · chain {audit.chain.intact ? "intact" : `BROKEN at ${audit.chain.broken_at}`} ({audit.chain.checked} events)</h3>
      <p className="text-xs text-slate-500">{audit.chain.note}</p>
      <table className="w-full text-xs"><tbody>{audit.events.slice(0, 60).map((e: any) => <tr key={e.id} className="border-t"><td>{new Date(e.created_at * 1000).toLocaleString()}</td><td>{e.event}</td><td>{e.subject}</td><td>{e.actor}</td><td className="font-mono">{e.hash.slice(0, 10)}</td></tr>)}</tbody></table>
    </div>}
  </div>;
}

/** Containment lock: one ring segment per real gate result; the shackle opens only when the backend reports ready. */
function ContainmentLock({ gates, ready }: { gates: any[]; ready: boolean }) {
  const n = Math.max(gates.length, 1), R = 84, C = 100;
  const pt = (deg: number, r = R) => [C + r * Math.cos((deg - 90) * Math.PI / 180), C + r * Math.sin((deg - 90) * Math.PI / 180)];
  return <svg viewBox="0 0 200 200" className="rp-lock h-[200px] w-[200px]" data-open={ready ? "yes" : "no"} role="img" aria-label={ready ? "Containment lock open: gates report ready" : "Containment lock closed: release blocked"}>
    <circle cx={C} cy={C} r={R + 10} className="rp-lock-halo" />
    {gates.map((g, i) => { const a0 = (360 / n) * i + 3, a1 = (360 / n) * (i + 1) - 3; const [x0, y0] = pt(a0), [x1, y1] = pt(a1);
      return <path key={g.gate} d={`M ${x0} ${y0} A ${R} ${R} 0 ${a1 - a0 > 180 ? 1 : 0} 1 ${x1} ${y1}`} className="rp-lock-seg" data-ev={g.status}><title>{`${g.gate}: ${g.status}`}</title></path>; })}
    <g className="rp-lock-body">
      <path className="rp-lock-shackle" d="M 80 98 V 80 a 20 20 0 0 1 40 0 V 98" />
      <rect x="68" y="96" width="64" height="48" rx="8" className="rp-lock-case" />
      <circle cx="100" cy="116" r="5" className="rp-lock-key" /><rect x="98" y="118" width="4" height="12" rx="1.5" className="rp-lock-key" />
    </g>
  </svg>;
}

export function Readiness({ p, run }: { p: Project; run: Run }) {
  const fid = cobolFid(p);
  const [cand, setCand] = useState("generated:python");
  const [ev, setEv] = useState<any>(null);
  const [actor, setActor] = useState("");
  const [msg, setMsg] = useState<any>(null);
  const [reason, setReason] = useState("");
  const evalNow = () => run(async () => setEv(await api.get(`/api/projects/${p.id}/gates?file_id=${fid}&candidate=${encodeURIComponent(cand)}`)));
  const cands = [["generated:python", "Generated Python"], ["generated:java", "Generated Java"], ...p.files.filter((f) => ["python", "java"].includes(f.language)).map((f) => [`file:${f.id}`, f.path])];
  return <div className={card}>
    <div className="flex flex-wrap items-center gap-2 text-sm">
      <select className="rounded border" value={cand} onChange={(e) => { setCand(e.target.value); setEv(null); }}>{cands.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
      <button className={btn} onClick={evalNow}>Evaluate release gates</button>
      <input className="rounded border px-2 py-1" placeholder="your name" value={actor} onChange={(e) => setActor(e.target.value)} />
      <button className={btn2} disabled={!actor} onClick={() => run(async () => { if (!(await confirmAction("Record business-owner release approval?", `Recorded as ${actor}. Local demo identity: not authenticated enterprise authorization.`, { confirm: "Approve", danger: false }))) return; await api.post(`/api/projects/${p.id}/releases/approve`, { file_id: fid, candidate: cand, approver: actor, role: "business-owner", note: "approved in UI" }); evalNow(); })}>Business-owner approval</button>
      <button className={btn + " bg-emerald-700"} disabled={!actor || !ev?.ready} onClick={() => run(async () => { if (!(await confirmAction("Create a controlled demo release?", "Copies the verified artifact and manifest into data/releases and marks it active. Nothing is deployed to production.", { confirm: "Release", danger: false }))) return; try { setMsg(await api.post(`/api/projects/${p.id}/releases`, { file_id: fid, candidate: cand, actor })); } catch (e) { setMsg({ error: (e as Error).message }); } })}>Controlled demo release</button></div>
    <p className="text-xs text-slate-500">Releases copy the verified artifact and its manifest into data/releases. Nothing is deployed to production. Local demo mode: approvals are by typed name, not authenticated RBAC.</p>
    {ev && <>
      <div className="rp-containment grid grid-cols-1 items-center gap-5 md:grid-cols-[210px_minmax(0,1fr)]" data-ready={ev.ready ? "yes" : "no"} data-testid="containment">
        <ContainmentLock gates={ev.gates} ready={ev.ready} />
        <div className="min-w-0">
          <div className="text-[10px] font-semibold uppercase tracking-[0.16em] text-[var(--rp-muted)]">Containment gate · {ev.gates.length} checks · {ev.auth_mode ?? "local demo identity"}</div>
          <div className={`rp-display mt-1 text-[20px] font-semibold ${ev.ready ? "text-emerald-700" : "text-red-700"}`}>{ev.ready ? "READY for controlled release" : `BLOCKED by: ${ev.blocking.join(", ")}`}</div>
          <div className="rp-gatebar mt-3 flex flex-wrap gap-1" aria-label="Gate states">{ev.gates.map((g: any) => <span key={g.gate} data-ev={g.status} title={`${g.gate}: ${g.status}${g.required ? " (mandatory)" : ""}`} className="min-w-[96px] flex-1 truncate rounded-sm border px-1 py-0.5 text-center font-mono text-[10px]">{g.gate.replace(/_/g, " ")}</span>)}</div>
          <div className="mt-2 flex flex-wrap gap-3 text-[11.5px] text-[var(--rp-muted)]">{([["pass", "passed"], ["fail", "failed"], ["stale", "stale"], ["missing", "missing"], ["waived", "waived"], ["not-applicable", "not applicable"]] as [string, string][]).map(([s, l]) =>
            <span key={s} className="inline-flex items-center gap-1"><i className="rp-legend-dot" data-ev={s} />{l} {ev.gates.filter((g: any) => g.status === s).length}</span>)}
            <span>· unsupported behaviour: <b>{ev.gates.find((g: any) => g.gate === "unsupported_behavior")?.status ?? "n/a"}</b></span>
            <span>· unresolved defects: <b>{ev.gates.find((g: any) => g.gate === "unresolved_defects")?.status ?? "n/a"}</b></span></div>
        </div></div>
      <table className="w-full text-xs"><thead className="text-left text-slate-500"><tr><th>Gate</th><th>Status</th><th>Required</th><th>Detail</th><th></th></tr></thead>
        <tbody>{ev.gates.map((g: any) => <tr key={g.gate} className="border-t align-top"><td className="font-mono">{g.gate}</td><td><span data-ev={g.status} className={`rounded px-2 ${STATUS[g.status]}`}>{g.status}</span></td><td>{g.required ? "yes" : "no"}{g.waivable ? " · waivable" : ""}</td><td>{g.detail}</td>
          <td>{g.waivable && ["fail", "missing", "stale"].includes(g.status) && <button className={btn2} disabled={!actor || reason.length < 10} onClick={() => run(async () => { if (!(await confirmAction(`Accept risk for gate ${g.gate}?`, `The gate will show as WAIVED (never verified), recorded as ${actor} (business-owner, self-declared). New evidence voids the waiver.`, { confirm: "Accept risk" }))) return; setEv(await api.post(`/api/projects/${p.id}/gates/waive`, { file_id: fid, candidate: cand, gate: g.gate, reason, approver: actor, role: "business-owner" })); })}>accept risk</button>}</td></tr>)}</tbody></table>
      <input className="w-full rounded border px-2 py-1 text-xs" placeholder="documented risk-acceptance reason (required for waivers, >= 10 chars)" value={reason} onChange={(e) => setReason(e.target.value)} />
      <p className="text-xs text-slate-500">To satisfy gates, run the evidence in other tabs: Digital Twin differential, Verification symbolic check, Enterprise security scan, and policy evaluation where a policy exists. {ev.note}</p></>}
    {msg && <div className="text-xs">{msg.error ? <span className="text-red-700">{msg.error}</span> : <>Release #{msg.id} created ({msg.kind}); integrity {JSON.stringify(msg.integrity)}; active {String(msg.active)}</>}</div>}
  </div>;
}

export default function Business({ p, run }: { p: Project; run: Run }) {
  const [panel, setPanel] = useState<(typeof PANELS)[number]>("Database Migration");
  const [replayId, setReplayId] = useState<number | null>(null);
  return <div className="space-y-3">
    <div className={card + " flex flex-wrap gap-2"}>{PANELS.map((x) => <button key={x} onClick={() => setPanel(x)} className={`rounded px-2 py-1 text-xs ${panel === x ? "bg-slate-900 text-white" : "border"}`}>{x}</button>)}</div>
    {panel === "Database Migration" && <DataMigration p={p} run={run} />}
    {panel === "Inventory Demo" && <InventoryDemo p={p} run={run} />}
    {panel === "Time Machine" && <TimeMachine p={p} run={run} onReplay={setReplayId} />}
    {panel === "Financial Impact" && <Impact p={p} run={run} replayId={replayId} />}
    {panel === "Policy Manager" && <PolicyManager p={p} run={run} />}
    {panel === "History & Rollback" && <HistoryPanel p={p} run={run} />}
    {panel === "Deployment Readiness" && <Readiness p={p} run={run} />}
  </div>;
}
