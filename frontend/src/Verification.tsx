import { Fragment, useEffect, useState } from "react";
import { api, Diff, Project } from "./api";
import { ago, Badge, confirmAction, DiffTable as EvidenceDiff, DiffView, Evidence, Icon, infoDialog, promptAction } from "./ui";
import { hashFor } from "./routes";

/* eslint-disable @typescript-eslint/no-explicit-any */
type Run = (fn: () => Promise<void>) => Promise<void>;
const btn = "inline-flex h-8 items-center whitespace-nowrap rounded border border-transparent bg-[var(--rp-accent)] px-3 text-[13px] font-medium text-[var(--rp-on-accent)] hover:bg-[var(--rp-accent-hover)] disabled:cursor-not-allowed disabled:opacity-45";
const card = "rounded-md border border-[var(--rp-border)] bg-[var(--rp-surface)] p-4 text-[13px] space-y-2";
const pre = "code max-h-80 overflow-auto rounded border border-[var(--rp-border)] bg-[var(--rp-code-deep)] p-2 text-xs text-[#c3cbd5]";
const STATE_COLORS: Record<string, string> = {
  "formally-verified": "bg-emerald-200 text-emerald-900", tested: "bg-emerald-100 text-emerald-800",
  mapped: "bg-sky-100 text-sky-800", discovered: "bg-slate-100", missing: "bg-red-200 text-red-900",
  disproven: "bg-red-300 text-red-950", unsupported: "bg-amber-100 text-amber-900",
};
const CLS_COLORS: Record<string, string> = {
  compliant: "text-emerald-700", "inherited-legacy-defect": "text-amber-700 font-semibold",
  "migration-defect": "text-red-700 font-semibold", "approved-intentional-change": "text-sky-700", unresolved: "text-red-600",
};

const INV = [
  ["vl-hunt", "Counterexample hunt", "Boundary, random and invalid inputs; minimal failing case"],
  ["vl-formal", "Symbolic proof", "Bounded Z3 equivalence over a declared domain"],
  ["vl-repair", "Repair review", "Proposed patch, regression evidence, approval"],
  ["vl-coverage", "Ghost rules", "Which business rules have behavioural evidence"],
  ["vl-policy", "Legacy policy defects", "Inherited defects versus migration defects"],
  ["vl-mutation", "Mutation experiment", "Would the tests notice a changed program?"],
  ["vl-passport", "Evidence export", "Bundle the recorded evidence"],
] as const;
const anchorNow = () => location.hash.split("?")[0].split("/")[2] ?? "";

function DiffTable({ diffs }: { diffs: Diff[] }) {
  return <table className="text-xs"><thead><tr className="text-left text-slate-500"><th className="pr-4">Output</th><th className="pr-4">Original</th><th>Candidate</th></tr></thead>
    <tbody>{diffs.map((d) => <tr key={d.key}><td className="pr-4 font-mono">{d.key}</td><td className="pr-4 font-mono">{d.original}</td><td className="font-mono text-red-700">{d.candidate}</td></tr>)}</tbody></table>;
}

export default function Verification({ p, run }: { p: Project; run: Run }) {
  const cobols = p.files.filter((f) => f.language === "cobol");
  const others = p.files.filter((f) => f.language === "python" || f.language === "java");
  const [fid, setFid] = useState<number | null>(cobols[0]?.id ?? null);
  const [cand, setCand] = useState("generated:python");
  const [hunt, setHunt] = useState<any>(null);
  const [formal, setFormal] = useState<any>(null);
  const [rep, setRep] = useState<any>(null);
  const [repDetail, setRepDetail] = useState<any>(null);
  const [cov, setCov] = useState<any>(null);
  const [openRule, setOpenRule] = useState<string | null>(null);
  const [pol, setPol] = useState<any>(null);
  const [mut, setMut] = useState<any>(null);
  const [pp, setPp] = useState<any>(null);
  const [approver, setApprover] = useState("");
  const [repairs, setRepairs] = useState<any[]>([]);
  const [active, setActive] = useState<string>(INV.some(([i]) => i === anchorNow()) ? anchorNow() : "vl-hunt");
  useEffect(() => { const f = () => { const a = anchorNow(); if (INV.some(([i]) => i === a)) setActive(a); }; window.addEventListener("hashchange", f); return () => window.removeEventListener("hashchange", f); }, []);
  const [runs, setRuns] = useState<any[]>([]);
  const hasPolicy = p.files.some((f) => f.path.endsWith(".json"));
  const loadRepairs = () => api.get<any[]>(`/api/projects/${p.id}/repairs`).then(setRepairs);
  useEffect(() => { loadRepairs(); }, [p.id]);
  useEffect(() => { api.get<any[]>(`/api/projects/${p.id}/runs`).then(setRuns).catch(() => setRuns([])); }, [p.id, hunt, formal, mut, rep, cand]);
  const body = { file_id: fid, candidate: cand };
  const post = (u: string, b: unknown = body) => api.post<any>(`/api/projects/${p.id}/${u}`, b);
  const candOptions = [
    ["generated:python", "Generated Python"], ["generated:java", "Generated Java"],
    ...others.map((f) => [`file:${f.id}`, `${f.path} (${f.language})`]),
    ...repairs.map((r) => [`repair:${r.id}`, `repair ${r.id} (${r.target}, ${r.status})`]),
  ];

  const label = cand.startsWith("generated:") ? null : cand.startsWith("file:") ? `file:${others.find((f) => `file:${f.id}` === cand)?.path}` : cand;
  const mine = (r: any) => r.cobol_file_id === fid && (label ? r.candidate === label : r.candidate.startsWith("generated:") && r.target === cand.split(":")[1]);
  const candRuns = runs.filter(mine);
  const rec = candRuns.find((r) => r.kind === "hunt" || r.kind === "differential");
  const live = hunt && hunt.summary && (label ? hunt.summary.candidate === label : String(hunt.summary.candidate).startsWith("generated:") && hunt.summary.target === cand.split(":")[1]) ? hunt : null;
  const finding: any = live ? { mismatch: hunt.summary.verdict === "MISMATCH-DETECTED", verdict: live.summary.verdict, source: `hunt #${live.run_id} (this view)`, cases: live.summary.cases, when: "just now",
      diffs: live.minimal?.diffs, inputs: live.minimal?.inputs, rules: live.minimal?.rules, stale: false }
    : rec ? { mismatch: rec.summary.verdict === "MISMATCH-DETECTED", verdict: rec.summary.verdict, source: `recorded ${rec.kind} #${rec.id}`, cases: rec.summary.cases, when: ago(rec.created_at),
      diffs: (rec.summary.minimal_counterexample ?? rec.summary.headline)?.diffs, inputs: (rec.summary.minimal_counterexample ?? rec.summary.headline)?.inputs, rules: null, stale: rec.stale } : null;
  const candRepairs = repairs.filter((r) => r.file_id === fid && r.base_candidate === cand);
  const trail = [...candRuns.slice(0, 8).map((r: any) => ({ key: `r${r.id}`, at: r.created_at, label: `${r.kind} #${r.id}`, stale: r.stale,
      tone: r.summary.verdict === "MISMATCH-DETECTED" || r.summary.mismatches ? "bad" : "ok",
      detail: `${r.summary.verdict ?? (r.summary.mismatches ? `${r.summary.mismatches} mismatches` : "match")} · ${ago(r.created_at)}` })),
    ...candRepairs.map((r: any) => ({ key: `p${r.id}`, at: r.created_at, label: `repair #${r.id}`, stale: false, tone: r.status === "accepted" ? "ok" : "warn", detail: `${r.status} · ${ago(r.created_at)}` }))]
    .sort((a, b) => b.at - a.at);
  const status = (id: string): string => {
    switch (id) {
      case "vl-hunt": return live ? (finding.mismatch ? "mismatch" : "no mismatch") : candRuns.some((r) => r.kind === "hunt") ? "recorded" : "not run";
      case "vl-formal": return formal ? formal.status : "";
      case "vl-repair": return candRepairs.length ? `${candRepairs.length} recorded` : "";
      case "vl-coverage": return cov ? `${(cov.counts.disproven ?? 0) + (cov.counts.missing ?? 0)} at risk` : "";
      case "vl-policy": return hasPolicy ? (pol ? "evaluated" : "available") : "no policy";
      case "vl-mutation": return mut ? `${mut.summary.counts.survived} survived` : "";
      default: return pp ? "exported" : "";
    }
  };
  return <div className="rp-room space-y-4" data-testid="investigation-room">
    <section className={`rp-casefile rounded-lg border border-[var(--rp-border)] bg-[var(--rp-surface)]`} data-anomaly-case={finding?.mismatch ? "yes" : "no"} data-testid="case-file">
      <div className="flex flex-wrap items-center gap-3 border-b border-[var(--rp-border)] px-4 py-3">
        <div className="text-[10px] font-semibold uppercase tracking-[0.16em] text-[var(--rp-muted)]">Case file</div>
        <div className="flex flex-1 flex-wrap items-center gap-3">
      <span className="text-sm">Original:</span>
      <select className="rounded border px-2 py-1 text-sm" value={fid ?? ""} onChange={(e) => setFid(Number(e.target.value))}>
        {cobols.map((f) => <option key={f.id} value={f.id}>{f.path}</option>)}</select>
      <span className="text-sm">Candidate:</span>
      <select data-testid="lab-candidate" className="rounded border px-2 py-1 text-sm" value={cand} onChange={(e) => setCand(e.target.value)}>
        {candOptions.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
      <span className="text-xs text-slate-500">All executions run in isolated Docker workers. Long operations take 1–4 minutes.</span>
    </div>
      </div>
      <div className="grid grid-cols-1 gap-0 lg:grid-cols-[minmax(0,1fr)_320px]">
        <div className="p-4">
          {!finding ? <div className="text-[13px] text-[var(--rp-muted)]">No differential or hunt is recorded for this candidate yet. Start with the counterexample hunt below; nothing is inferred without an execution.</div> : <>
            <div className="flex flex-wrap items-baseline gap-2">
              <span className="rp-display text-[16px] font-semibold">{finding.mismatch ? "Behaviour differs from GnuCOBOL" : "No mismatch on the tested inputs"}</span>
              <Badge tone={finding.mismatch ? "bad" : "ok"}>{finding.verdict}</Badge>
              <span className="text-xs text-[var(--rp-muted)]">{finding.source} · {finding.cases} cases · {finding.when}</span>
              {finding.stale && <Evidence state="stale" />}</div>
            {finding.diffs?.length > 0 && <div className="mt-3"><EvidenceDiff diffs={finding.diffs} testid="case-diff" /></div>}
            {finding.inputs && <div className="mt-3"><div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-[var(--rp-muted)]">Counterexample input</div>
              <div className="mt-1 flex flex-wrap gap-1.5">{Object.entries(finding.inputs).map(([k, v]) => <span key={k} className="rp-chip font-mono text-[12px]">{k}=<b>{String(v)}</b></span>)}</div></div>}
            {finding.rules?.length > 0 && <div className="mt-3"><div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-[var(--rp-muted)]">Source-linked business rules</div>
              <ul className="mt-1 space-y-1">{finding.rules.slice(0, 4).map((r: any) => <li key={r.rule_id} className="text-[13px]"><span className="font-mono text-[var(--rp-accent-text)]">{r.rule_id}</span> {r.condition}
                <span className="text-xs text-[var(--rp-muted)]"> · COBOL L{r.evidence.start_line}{r.on_boundary ? " · on the boundary" : ""}</span></li>)}</ul></div>}
            {!finding.rules && finding.mismatch && <p className="mt-3 text-xs text-[var(--rp-muted)]">Rule links and the source mapping come from a hunt run in this view (they are not stored in the run summary).</p>}
          </>}
        </div>
        <aside className="border-t border-[var(--rp-border)] p-4 lg:border-l lg:border-t-0" aria-label="Evidence trail">
          <div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-[var(--rp-muted)]">Evidence trail</div>
          {trail.length === 0 ? <div className="mt-2 text-xs text-[var(--rp-muted)]">Nothing recorded for this candidate.</div>
            : <ol className="rp-trail mt-2 space-y-1.5">{trail.slice(0, 8).map((e: any) => <li key={e.key} data-tone={e.tone} className="text-[12px]">
              <span className="font-mono">{e.label}</span> <span className="text-[var(--rp-muted)]">{e.detail}</span>{e.stale && <> <Evidence state="stale" /></>}</li>)}</ol>}
        </aside>
      </div>
    </section>

    <div className="grid grid-cols-1 gap-4 lg:grid-cols-[250px_minmax(0,1fr)]">
      <nav aria-label="Investigations" className="rp-invindex rp-scroll flex gap-1 overflow-x-auto pb-1 lg:flex-col lg:overflow-visible lg:pb-0">
        {INV.map(([id, title, purpose], n) => <button key={id} data-testid={`inv-${id}`} aria-current={active === id ? "true" : undefined}
          onClick={() => { location.hash = hashFor("lab", id); setActive(id); }}
          className={`rp-invitem min-w-[210px] shrink-0 rounded-lg border px-3 py-2 text-left lg:min-w-0 ${active === id ? "is-on" : ""}`}>
          <div className="flex items-center gap-2"><span className="font-mono text-[10px] text-[var(--rp-faint)]">{String(n + 1).padStart(2, "0")}</span>
            <span className="text-[13px] font-semibold text-[var(--rp-fg)]">{title}</span>
            <span className="ml-auto text-[10.5px] text-[var(--rp-muted)]">{status(id)}</span></div>
          <div className="mt-0.5 hidden pl-6 text-[11.5px] leading-snug text-[var(--rp-muted)] lg:block">{purpose}</div></button>)}
        <a href={hashFor("adaptive")} className="mt-2 flex items-center gap-1.5 px-3 text-[12px] text-[var(--rp-accent-text)] hover:underline"><Icon name="flask" size={13} />Adaptive tests for surviving mutants</a>
      </nav>
      <div className="min-w-0 space-y-3">
      {active === "vl-hunt" && <div className={card}>
      <div className="rp-kicker" aria-hidden="true">Anomaly detection</div><h2 id="vl-hunt" className="scroll-mt-16 font-semibold">1 · Counterexample investigation (bug hunt)</h2>
      <p className="text-xs text-slate-500">Boundary values + Hypothesis-generated + precision + invalid inputs, one batched worker run per side, then minimisation.</p>
      <button className={btn} disabled={!fid} onClick={() => run(async () => setHunt(await post("hunt")))}>Hunt for bugs</button>
      {hunt && <div className="space-y-2 text-sm">
        <div><b>{hunt.summary.verdict}</b> · {hunt.summary.cases} cases · origins {JSON.stringify(hunt.summary.origins)}</div>
        <div className="flex flex-wrap gap-2 text-xs">{Object.entries(hunt.summary.outcomes).map(([k, v]) => <span key={k} className="rounded bg-slate-100 px-2">{k}: {String(v)}</span>)}</div>
        {hunt.minimal && <div className="rp-anomaly rounded border border-red-300 p-2" data-testid="hunt-anomaly">
          <div className="font-semibold">Minimal counterexample ({hunt.minimal.rounds} minimisation rounds)</div>
          <div className="code text-xs">{Object.entries(hunt.minimal.inputs).map(([k, v]) => `${k}=${v}`).join("  ")}</div>
          <DiffTable diffs={hunt.minimal.diffs} />
          <div className="mt-1 text-xs"><b>Affected rules:</b> {hunt.minimal.rules.slice(0, 4).map((r: any) => `${r.rule_id} ${r.condition}${r.on_boundary ? " (on boundary)" : ""} @L${r.evidence.start_line}`).join(" · ")}</div>
          <div className="text-xs"><b>Candidate source:</b> {hunt.minimal.source_mapping.slice(0, 2).map((m: any) => `${m.rule_id} → lines ${m.candidate_lines.map((x: number[]) => x[0]).join(",")} [${m.method}]`).join(" · ")}</div>
        </div>}
      </div>}
    </div>}
      {active === "vl-formal" && <div className={card}>
      <div className="rp-kicker" aria-hidden="true">Proof chamber</div><h2 id="vl-formal" className="scroll-mt-16 font-semibold">2 · Mathematical verification (bounded Z3)</h2>
      <button className={btn} disabled={!fid} onClick={() => run(async () => setFormal(await post("formal")))}>Run symbolic check</button>
      {formal && <div className="space-y-1 text-sm">
        <div>Status <b className={formal.status === "UNSAT" ? "text-emerald-700" : formal.status === "SAT" ? "text-red-700" : "text-amber-700"}>{formal.status}</b> · {formal.solver} · paths {JSON.stringify(formal.paths)} · {formal.pairs_checked} pairs · {formal.duration_ms} ms {formal.cached ? "(cached)" : ""}</div>
        <div className="text-xs text-slate-600">{formal.scope}</div>
        {formal.counterexample && <div className="rounded border border-red-300 p-2 text-xs">
          <div><b>Counterexample:</b> {JSON.stringify(formal.counterexample.inputs)}</div>
          <div>Confirmed by real GnuCOBOL + candidate execution: <b>{String(formal.counterexample.validation?.confirmed)}</b>; prediction matches execution: {String(formal.counterexample.validation?.prediction_matches_execution)}</div>
          {formal.counterexample.validation && <DiffTable diffs={formal.counterexample.validation.diffs} />}</div>}
        {formal.unsupported?.length > 0 && <div className="text-xs text-amber-800">Unsupported: {formal.unsupported.map((u: any) => `${u.side}: ${u.reason}${u.where ? " @" + u.where : ""}`).join("; ")}</div>}
        <details className="text-xs" open><summary className="cursor-pointer">Declared domain and assumptions (the result holds only inside them)</summary>
          <ul className="list-disc pl-5">{formal.domain.map((d: any) => <li key={d.field}>{d.field}: {d.range ?? JSON.stringify(d.values)}</li>)}</ul>
          <ul className="list-disc pl-5">{formal.assumptions.map((a: string) => <li key={a}>{a}</li>)}</ul>
          {formal.counterexample && <pre className={pre}>{JSON.stringify(formal.counterexample.formula, null, 1)}</pre>}
        </details>
      </div>}
    </div>}
      {active === "vl-repair" && <div className={card}>
      <div className="rp-kicker" aria-hidden="true">Self-healing</div><h2 id="vl-repair" className="scroll-mt-16 font-semibold">3 · Repair review (self-healing)</h2>
      <p className="text-xs text-slate-500">Deterministic operator/constant patches only, at most 2 attempts per defect; each is re-tested on failing cases, the 1001-case regression set and the symbolic check. Nothing is accepted without approval.</p>
      <button className={btn} disabled={!fid} onClick={() => run(async () => { setRep(await post("repairs")); await loadRepairs(); })}>Propose repair</button>
      {rep && <div className="text-sm">Status <b>{rep.status}</b>{rep.defect && <> · defect {rep.defect.rule_id} ({rep.defect.condition}) · lines {rep.localised_lines?.join(",")}</>} · AI fallback {rep.ai_fallback}</div>}
      <table className="w-full text-xs"><thead className="text-left text-slate-500"><tr><th>#</th><th>Base</th><th>Method</th><th>Status</th><th>Evidence</th><th></th></tr></thead>
        <tbody>{repairs.map((r) => <tr key={r.id} className="border-t align-top"><td>{r.id}</td><td>{r.base_candidate}</td><td>{r.method}</td><td>{r.status}</td>
          <td>{r.evidence.failing_cases && `fixed ${r.evidence.failing_cases.now_matching}/${r.evidence.failing_cases.rerun}`} {r.evidence.regression && `· regression ${r.evidence.regression.mismatches}/${r.evidence.regression.cases} mismatches`} {r.evidence.symbolic && `· symbolic ${r.evidence.symbolic.status}`}</td>
          <td><button className="underline" onClick={() => run(async () => setRepDetail(await api.get(`/api/projects/${p.id}/repairs/${r.id}`)))}>review</button></td></tr>)}</tbody></table>
      {repDetail && <div className="space-y-2">
        <div data-testid="repair-diff"><DiffView patch={repDetail.patch} /></div>
        <div className="flex items-center gap-2 text-sm">
          <input placeholder="Approver name" className="rounded border px-2 py-1" value={approver} onChange={(e) => setApprover(e.target.value)} />
          <button className={btn} disabled={!approver || repDetail.status !== "proposed"} onClick={() => run(async () => { if (!(await confirmAction(`Approve repair #${repDetail.id}?`, `The patched candidate becomes the accepted candidate for ${repDetail.target}. Recorded as ${approver} (local demo identity, not authenticated).`, { confirm: "Approve repair", danger: false }))) return; setRepDetail(await api.post(`/api/projects/${p.id}/repairs/${repDetail.id}/decision`, { decision: "approve", approver, role: "reviewer", note: "approved in UI" })); await loadRepairs(); })}>Approve</button>
          <button className={btn + " bg-slate-600"} disabled={!approver || !["proposed", "awaiting-business-approval"].includes(repDetail.status)} onClick={() => run(async () => { if (!(await confirmAction(`Reject repair #${repDetail.id}?`, "The repair is marked rejected and cannot be accepted later.", { confirm: "Reject" }))) return; setRepDetail(await api.post(`/api/projects/${p.id}/repairs/${repDetail.id}/decision`, { decision: "reject", approver, role: "reviewer", note: "rejected in UI" })); await loadRepairs(); })}>Reject</button>
          <span className="text-xs">status: <b>{repDetail.status}</b> · approvals {repDetail.approvals.length}</span>
        </div>
        <details className="text-xs"><summary className="cursor-pointer">Before / after</summary><div className="grid grid-cols-2 gap-2"><pre className={pre}>{repDetail.before}</pre><pre className={pre}>{repDetail.after}</pre></div></details>
      </div>}
    </div>}
      {active === "vl-coverage" && <div className={card}>
      <div className="rp-kicker" aria-hidden="true">Spectral rule scan</div><h2 id="vl-coverage" className="scroll-mt-16 font-semibold">4 · Business-rule coverage (Ghost Rule Detector)</h2>
      <p className="text-xs text-slate-500">Uses the latest differential/hunt run and symbolic result for this exact candidate. A mapping alone is never behavioural verification.</p>
      <button className={btn} disabled={!fid} onClick={() => run(async () => setCov(await api.get(`/api/projects/${p.id}/coverage?file_id=${fid}&candidate=${encodeURIComponent(cand)}`)))}>Analyse rule coverage</button>
      {cov && <div className="text-sm">
        <div className="flex flex-wrap gap-2 text-xs">{Object.entries(cov.counts).map(([k, v]) => <span key={k} data-ev={k} className={`rounded px-2 ${STATE_COLORS[k]}`}>{k}: {String(v)}</span>)}</div>
        <table className="mt-2 w-full text-xs"><tbody>{cov.rules.map((r: any) => <Fragment key={r.rule_id}>
          <tr className="cursor-pointer border-t align-top hover:bg-slate-50" onClick={() => setOpenRule(openRule === r.rule_id ? null : r.rule_id)}>
            <td className="font-mono">{r.rule_id}</td><td><span data-ev={r.state} className={`rounded px-2 ${STATE_COLORS[r.state]}`}>{r.state}</span></td>
            <td className="font-mono">{r.condition}</td><td className="text-amber-800">{r.flags.join("; ")}</td></tr>
          {openRule === r.rule_id && <tr><td colSpan={4} className="bg-slate-50 p-2">
            <div><b>COBOL</b> {r.evidence_chain.cobol.file}:{r.evidence_chain.cobol.start_line}-{r.evidence_chain.cobol.end_line}</div>
            <div><b>Candidate</b> {r.evidence_chain.candidate ? `${r.evidence_chain.candidate.method} lines ${r.evidence_chain.candidate.lines.map((x: number[]) => x.join("-")).join(", ")}` : "none"}</div>
            <div><b>Tests</b> run {r.evidence_chain.behavioural_run?.run_id ?? "-"} · TRUE {r.evidence_chain.covering_cases.true_total} ({r.evidence_chain.covering_cases.true.join(",")}) · FALSE {r.evidence_chain.covering_cases.false_total} ({r.evidence_chain.covering_cases.false.join(",")})</div>
            {r.evidence_chain.failing_cases.length > 0 && <div className="text-red-700"><b>Failing</b> {r.evidence_chain.failing_cases.join(", ")}</div>}
            {r.evidence_chain.implicating_cases.length > 0 && <div className="text-red-700"><b>Implicated by</b> {r.evidence_chain.implicating_cases.join(", ")}</div>}
            <div><b>Formal</b> {r.evidence_chain.formal ? `#${r.evidence_chain.formal.verification_id} ${r.evidence_chain.formal.status}` : "none"}</div>
            <pre className={pre}>{r.evidence_chain.cobol.snippet}</pre></td></tr>}
        </Fragment>)}</tbody></table></div>}
    </div>}
      {active === "vl-policy" && <div className={card}>
      <div className="rp-kicker" aria-hidden="true">Inherited curses</div><h2 id="vl-policy" className="scroll-mt-16 font-semibold">5 · Legacy policy violations (independent business policy)</h2>
      {!hasPolicy && <p className="text-xs text-slate-500">This project has no approved policy (.json). Load the payroll demo to see this panel in action.</p>}
      <button className={btn} disabled={!fid || !hasPolicy} onClick={() => run(async () => setPol(await post("policy", { file_id: fid, candidates: [cand, ...(cand.startsWith("generated:") ? [cand === "generated:java" ? "generated:python" : "generated:java"] : [])] })))}>Evaluate against policy</button>
      {pol && <div className="text-sm">
        <div className="text-xs">Policy {pol.policy_id} · {pol.cases} cases · original violations: {Object.entries(pol.original.results).map(([k, v]: any) => `${k} ${v.violations}/${v.applicable}`).join(", ")}</div>
        {pol.candidates.map((c: any) => <div key={c.candidate} className="mt-2"><div className="font-semibold">{c.candidate} · identical to original on {c.matches_original_cases}/{pol.cases} cases</div>
          <ul className="text-xs">{c.findings.map((f: any) => <li key={f.assertion}><span className={CLS_COLORS[f.classification]}>{f.classification}</span> · {f.assertion}: {f.statement} (orig {f.original_violations}, cand {f.candidate_violations}){f.needs_business_owner_approval && " · needs business-owner approval"}
            {f.classification === "inherited-legacy-defect" && <button className="ml-2 underline" onClick={() => run(async () => { const r = await post("policy/correction", { file_id: fid, candidate: c.candidate.startsWith("generated:") ? cand : c.candidate, assertion: f.assertion }); await loadRepairs(); await infoDialog("Correction proposed", <>Created as <code>{r.candidate}</code>. It stays <b>unresolved</b> until a business owner approves it.</>); })}>propose correction</button>}
            {f.needs_business_owner_approval && <button className="ml-2 underline" onClick={() => run(async () => { const v = await promptAction(`Business-owner approval for ${f.assertion}`, "Records an intentional change to this policy assertion. Local demo identity: the name is typed, not authenticated.", [{ name: "who", label: "Business owner name" }, { name: "note", label: "Justification", multiline: true }], { confirm: "Record approval" }); const who = v?.who.trim(); const note = v?.note.trim(); if (who && note) { await post("policy/approve", { assertion: f.assertion, candidate_sha256: c.candidate_sha256, approver: who, role: "business-owner", note }); setPol(await post("policy", { file_id: fid, candidates: [cand] })); } })}>business-owner approval</button>}</li>)}</ul></div>)}
        {Object.keys(pol.examples).length > 0 && <details className="text-xs"><summary className="cursor-pointer">Example violating cases</summary><pre className={pre}>{JSON.stringify(pol.examples, null, 1)}</pre></details>}
      </div>}
    </div>}
      {active === "vl-mutation" && <div className={card}>
      <div className="rp-kicker" aria-hidden="true">Controlled experiment</div><h2 id="vl-mutation" className="scroll-mt-16 font-semibold">6 · Mutation testing</h2>
      <button className={btn} disabled={!fid} onClick={() => run(async () => setMut(await post("mutation", { ...body, limit: 30 })))}>Run mutation tests (30 mutants)</button>
      <a className="ml-3 text-xs text-[var(--rp-accent-text)] hover:underline" href={hashFor("adaptive")}>Investigate survivors with adaptive tests</a>
      {mut && <div className="text-sm">
        <div>Score <b>{mut.summary.mutation_score ?? "n/a"}</b> = killed {mut.summary.counts.killed} / ({mut.summary.counts.killed} + survived {mut.summary.counts.survived}); invalid {mut.summary.counts.invalid} and timed-out {mut.summary.counts["timed-out"]} excluded · {mut.summary.mutants_selected} of {mut.summary.mutants_enumerated} mutants · suite {mut.summary.suite_cases} cases</div>
        <div className="text-xs text-slate-500">{mut.summary.score_definition}</div>
        <table className="mt-1 w-full text-xs"><tbody>{mut.mutants.map((m: any) => <tr key={m.id} className="border-t"><td>L{m.line}</td><td>{m.op}</td><td className="font-mono">{m.description}</td><td data-mut={m.status} className={m.status === "survived" ? "text-amber-700 font-semibold" : ""}>{m.status}</td><td>{m.killed_by ? `${m.killed_by.case} (${m.killed_by.reason})` : m.reason ?? ""}</td></tr>)}</tbody></table>
      </div>}
    </div>}
      {active === "vl-passport" && <div className={card}>
      <div className="rp-kicker" aria-hidden="true">Evidence dossier</div><h2 id="vl-passport" className="scroll-mt-16 font-semibold">7 · Proof Passport</h2>
      <p className="text-xs text-slate-500">Bundles the evidence recorded for this exact candidate. A hash proves integrity, not correctness. Verify with <code>python scripts/verify_passport.py passport.json --rerun</code>.</p>
      <button className={btn} disabled={!fid} onClick={() => run(async () => setPp(await post("passport")))}>Export Proof Passport</button>
      {pp && <div className="space-y-2 text-sm">
        <div>content sha256 <code className="text-xs">{pp.passport.integrity.content_sha256}</code> ·{" "}
          <a className="text-indigo-700 underline" href={`/api/projects/${p.id}/passport/${pp.passport.integrity.passport_id}/download`}>download JSON</a> ·{" "}
          <a className="text-indigo-700 underline" href={`/api/projects/${p.id}/passport/${pp.passport.integrity.passport_id}/download?fmt=md`}>download report</a></div>
        <div className="text-xs"><b>Unresolved risks:</b><ul className="list-disc pl-5">{pp.passport.unresolved_risks.map((r: string) => <li key={r}>{r}</li>)}</ul></div>
        <details className="text-xs"><summary className="cursor-pointer">Report preview</summary><pre className={pre}>{pp.report}</pre></details>
      </div>}
    </div>}
      </div>
    </div>
  </div>;
}
