import { ReactNode, useEffect, useMemo, useRef, useState } from "react";
import { api, Mapping, Target } from "./api";
import { useApp } from "./App";
import { GeneratedApp } from "./Enterprise";
import { ago, Badge, Button, confirmAction, Cube, CubeState, cx, DiffTable, Empty, Icon, Notice, PageHeader, Panel, Skeleton, Terminal } from "./ui";

/* eslint-disable @typescript-eslint/no-explicit-any */
type Conv = { artifact_id: number; mapping_artifact_id: number; name: string; code: string; source: string; mapping: Mapping[]; translator_version: string; target: string };

function SourcePane({ title, text, hl, onLine, reveal, testid, kind, chrome }: { title: string; text: string; hl: [number, number] | null; onLine?: (n: number) => void;
  reveal?: boolean; testid?: string; kind?: "legacy" | "modern"; chrome?: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => { if (hl) ref.current?.querySelector(`[data-line="${hl[0]}"]`)?.scrollIntoView({ block: "center", behavior: "smooth" }); }, [hl?.[0]]);
  return <div className={cx("rp-window flex min-w-0 flex-col overflow-hidden rounded-lg border border-[var(--rp-border)]", kind && `rp-pane-${kind}`, reveal && "rp-reconstruct")}>
    <div className="rp-window-bar flex items-center gap-2 border-b border-[#1d242d] bg-[#0b0e13] px-3 py-1.5 font-mono text-[11px] text-[#8b96a5]">
      <span className="flex gap-1" aria-hidden="true"><i className="rp-dot" /><i className="rp-dot" /><i className="rp-dot" /></span>
      <span className="min-w-0 flex-1 truncate">{title}</span>{chrome}</div>
    <div ref={ref} data-testid={testid} tabIndex={0} aria-label={title} className="code rp-scroll h-[440px] overflow-auto bg-[var(--rp-code-deep)] py-1 text-[#c3cbd5] focus-visible:outline-2">
      {text.split("\n").map((l, i) => { const n = i + 1; const on = hl && n >= hl[0] && n <= hl[1];
        return <div key={n} data-line={n} onClick={() => onLine?.(n)} style={reveal ? { animationDelay: `${Math.min(n, 60) * 12}ms` } : undefined}
          className={cx("px-2", reveal && "rp-reveal", on && "rp-traced bg-[#123b38]", onLine && "cursor-pointer hover:bg-[#151b23]")}>
          <span className="mr-3 inline-block w-8 select-none text-right text-[#4b5563]">{n}</span>{l || " "}</div>; })}</div></div>;
}

export default function Studio() {
  const { project: p, run, target, setTarget, go } = useApp();
  const fid = p!.files.find((f) => f.language === "cobol")!.id;
  const cobolPath = p!.files.find((f) => f.id === fid)!.path;
  const uploaded = p!.files.filter((f) => f.language === "python" || f.language === "java");
  const [targets, setTargets] = useState<Target[] | null>(null);
  const [source, setSource] = useState<string | null>(null);
  const [conv, setConv] = useState<Conv | null>(null);
  const [fresh, setFresh] = useState(false);
  const [sel, setSel] = useState<Mapping | null>(null);
  const [layout, setLayout] = useState<any>(null);
  const [inputs, setInputs] = useState<Record<string, string>>({});
  const [cand, setCand] = useState(`generated:${target}`);
  const [exec, setExec] = useState<any>(null);
  const [bench, setBench] = useState<any>(null);
  const [phase, setPhase] = useState<"idle" | "converting" | "executing">("idle");
  const [ruleCount, setRuleCount] = useState<number | null>(null);
  const [runs, setRuns] = useState<any[] | null>(null);
  const [rightTab, setRightTab] = useState<"code" | "app">("code");
  const loadRuns = () => api.get<any[]>(`/api/projects/${p!.id}/runs`).then(setRuns).catch(() => setRuns([]));
  useEffect(() => {
    api.get<any[]>(`/api/projects/${p!.id}/rules`).then((r) => setRuleCount(r.filter((x) => x.file_id === fid).length)).catch(() => setRuleCount(null));
    loadRuns();
    api.get<Target[]>("/api/targets").then(setTargets);
    api.get<any>(`/api/projects/${p!.id}/files/${fid}`).then((f) => setSource(f.text));
    api.get<any>(`/api/projects/${p!.id}/twin/layout?file_id=${fid}`).then((l) => { setLayout(l); setInputs(Object.fromEntries(Object.entries(l.domains).map(([k, d]: any) => [k, d.baseline]))); });
    api.get<any[]>(`/api/projects/${p!.id}/benchmarks`).then((b) => setBench(b[0] ?? null)).catch(() => setBench(null));
  }, [p!.id]);
  useEffect(() => { setCand((c) => c.startsWith("generated:") ? `generated:${target}` : c); setConv(null); setSel(null); setRightTab("code"); }, [target]);
  const tinfo = targets?.find((t) => t.id === target) as any;
  const resurrect = () => run(async () => {
    setPhase("converting");
    try { const c = await api.post<Conv>(`/api/projects/${p!.id}/convert`, { file_id: fid, target }); setFresh(true); setConv(c); setSel(null); setTimeout(() => setFresh(false), 1500); }
    finally { setPhase("idle"); }
  });
  const pick = (line: number) => {
    const c = (conv?.mapping ?? []).filter((m) => m.cobol[0] <= line && line <= m.cobol[1]).sort((a, b) => (a.cobol[1] - a.cobol[0]) - (b.cobol[1] - b.cobol[0]));
    setSel(c[0] ?? null);
  };
  const execute = () => run(async () => {
    setExec(null); setPhase("executing");
    try { setExec(await api.post(`/api/projects/${p!.id}/twin/run`, { file_id: fid, candidate: cand, inputs })); loadRuns(); }
    finally { setPhase("idle"); }
  });
  const candFile = uploaded.find((f) => `file:${f.id}` === cand);
  const recorded = (runs ?? []).find((r) => (r.kind === "differential" || r.kind === "hunt") && r.cobol_file_id === fid &&
    (candFile ? r.candidate === `file:${candFile.path}` : cand.startsWith("generated:") && r.candidate.startsWith("generated:") && r.target === target));
  const diffKeys = useMemo(() => new Set<string>((exec?.diffs ?? []).map((d: any) => d.key)), [exec]);
  const tl = (m: Mapping) => m.target ?? m.python;
  const lang = target === "java" ? "Java" : "Python";
  const stdoutLines = (s: string) => s.split("\n").filter((l: string, i: number, a: string[]) => l || i < a.length - 1);

  return <div className="rp-studio">
    <PageHeader title="Resurrection Studio" description={<>Legacy COBOL on the left, its deterministic {lang} reconstruction on the right. Both sides execute for real: GnuCOBOL and the candidate run in separate isolated workers on the same input.</>}
      actions={<><span className="text-xs text-[var(--rp-muted)]">Target</span>
        {targets === null && <span className="rp-skeleton h-7 w-40" aria-busy="true" />}
        {(targets ?? []).filter((t: any) => t.status !== "planned").map((t: any) => <Button key={t.id} size="sm" data-testid={`target-${t.id}`} variant={t.id === target ? "primary" : "secondary"}
          disabled={!t.available} title={!t.available ? "Isolated worker unavailable" : t.numeric_model} aria-pressed={t.id === target}
          onClick={() => (t.id === "python" || t.id === "java") && setTarget(t.id)}>{t.name}</Button>)}</>} />
    {tinfo && <div className="mb-3 flex flex-wrap items-center gap-2 text-xs text-[var(--rp-muted)]">
      <Badge tone="accent">{tinfo.name}</Badge><span>translator v{tinfo.translator_version}</span><span>·</span><span>{tinfo.numeric_model}</span>
      {tinfo.target_specific_unsupported?.length > 0 && <><span>·</span><span>target-specific limits: {tinfo.target_specific_unsupported.join("; ")}</span></>}
      <span>·</span><span>{tinfo.packaging}</span>
      {(targets ?? []).some((t: any) => t.status === "planned") && <><span>·</span><span title="Listed in the target registry; no translator or worker exists">
        Planned, not implemented: {(targets ?? []).filter((t: any) => t.status === "planned").map((t: any) => t.name).join(", ")}</span></>}</div>}

    <div className="@container"><div className="rp-triptych grid grid-cols-1 gap-4 @5xl:grid-cols-[minmax(0,1fr)_236px_minmax(0,1fr)]">
      {source === null ? <Panel><Skeleton lines={10} /></Panel> : <SourcePane kind="legacy" title={`legacy · ${cobolPath} · GnuCOBOL (click a line to trace it)`} text={source} hl={sel?.cobol ?? null}
        onLine={conv ? pick : undefined} testid="cobol-source" chrome={<span className="text-[#d6b17b]">{source.split("\n").length} lines</span>} />}
      <Chamber phase={phase} source={source} ruleCount={ruleCount} conv={conv} exec={exec} recorded={recorded} runsLoaded={runs !== null} target={target} traced={!!sel} />
      <div className="flex min-w-0 flex-col">
        <div role="tablist" aria-label="Modern output" className="rp-tabs mb-2 flex gap-1">
          <button role="tab" aria-selected={rightTab === "code"} onClick={() => setRightTab("code")} className={cx("rp-tab", rightTab === "code" && "is-on")}>Modern source</button>
          <button role="tab" aria-selected={rightTab === "app"} disabled={!conv} onClick={() => setRightTab("app")} title={conv ? undefined : "Available after a successful reconstruction"}
            className={cx("rp-tab", rightTab === "app" && "is-on")} data-testid="tab-app">Application preview</button></div>
        {rightTab === "app" && conv ? <div className="rp-scroll max-h-[470px] overflow-auto rounded-lg"><GeneratedApp p={p!} fid={fid} run={run} /></div>
          : conv ? <SourcePane kind="modern" title={`modern · ${conv.name} · translator v${conv.translator_version} · ${conv.mapping.length} mapped spans`} text={conv.code} hl={sel ? tl(sel) : null} reveal={fresh} testid="modern-code" />
          : <div className="rp-awaiting flex h-[466px] items-center justify-center rounded-lg border border-dashed border-[var(--rp-border-strong)]">
            <div className="max-w-xs text-center"><div className="rp-display text-[15px] font-semibold">No {lang} reconstruction yet</div>
              <div className="mt-1 text-xs text-[var(--rp-muted)]">Deterministic translation (no AI), with a line-level source map. Nothing is shown until the backend returns generated code.</div>
              <Button className="mt-4" variant="primary" onClick={resurrect} disabled={phase !== "idle"} data-testid="resurrect">{phase === "converting" ? "Reconstructing…" : `Resurrect to ${lang}`}</Button></div></div>}
      </div>
    </div></div>

    {conv && <div className="rp-tracebar mt-3 flex flex-wrap items-center gap-3 rounded-lg border border-[var(--rp-border)] bg-[var(--rp-surface)] px-3 py-2 text-xs">
      <Button size="sm" onClick={resurrect} disabled={phase !== "idle"}>Regenerate</Button>
      <a className="text-[var(--rp-accent-text)] hover:underline" href={`/api/projects/${p!.id}/artifacts/${conv.artifact_id}/download`}>Download {conv.name}</a>
      <a className="text-[var(--rp-accent-text)] hover:underline" href={`/api/projects/${p!.id}/artifacts/${conv.mapping_artifact_id}/download`}>Download source map</a>
      {sel ? <span className="font-mono text-[var(--rp-fg-2)]" data-testid="trace">COBOL L{sel.cobol[0]}–{sel.cobol[1]} ({sel.kind}) → {conv.target} L{tl(sel)[0]}–{tl(sel)[1]}</span>
        : <span className="text-[var(--rp-muted)]">Click a COBOL line to trace it into the {lang} code.</span>}
      <span className="flex-1" />
      <Button size="sm" variant="ghost" onClick={() => go("targets")}>Full mapping view</Button></div>}

    <section className="mt-5 grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,1fr)_400px]" aria-label="Twin execution">
      <Panel title="Twin execution" subtitle="Same input record, independent isolated executions. Highlighted keys differ."
        actions={<><select data-testid="studio-candidate" aria-label="Candidate" className="h-7 rounded border px-1 text-xs" value={cand} onChange={(e) => setCand(e.target.value)}>
          <option value={`generated:${target}`}>Generated {lang}</option>
          {uploaded.map((f) => <option key={f.id} value={`file:${f.id}`}>{f.path} (uploaded {f.language})</option>)}</select>
          <Button size="sm" variant="primary" onClick={execute} disabled={phase !== "idle"} data-testid="run-both">{phase === "executing" ? "Executing…" : "Run both"}</Button></>}>
        {layout && layout.layout.length > 0 ? <div className="mb-3 flex flex-wrap gap-3">{layout.layout[0].fields.map((f: any) => { const d = layout.domains[f.name];
          return <label key={f.name} className="text-[11px] text-[var(--rp-muted)]">{f.name} <span className="font-mono">PIC {f.pic}</span><br />
            {d?.kind === "categorical" ? <select data-testid={`in-${f.name}`} className="h-7 rounded border px-1 text-xs" value={inputs[f.name]} onChange={(e) => setInputs({ ...inputs, [f.name]: e.target.value })}>{[...d.values, ...d.invalid].map((v: string) => <option key={v}>{v}</option>)}</select>
              : <input data-testid={`in-${f.name}`} className="h-7 w-28 rounded border px-2 font-mono text-xs" value={inputs[f.name] ?? ""} onChange={(e) => setInputs({ ...inputs, [f.name]: e.target.value })} />}</label>; })}</div>
          : <Empty title="Program reads no input" />}
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          <Terminal variant="legacy" title="$ cobc -x prog.cbl && ./prog   (GnuCOBOL, isolated worker)" lines={exec ? stdoutLines(exec.original.stdout) : null} highlight={diffKeys}
            status={exec && <span>exit {exec.original.exit_code}</span>} />
          <Terminal variant="modern" title={`$ ${cand.startsWith("generated:java") || exec?.target === "java" ? "java" : "python3"} ${exec?.candidate_label ?? cand}`} lines={exec ? stdoutLines(exec.candidate.stdout) : null} highlight={diffKeys}
            status={exec && <span>exit {exec.candidate.exit_code}</span>} />
        </div>
      </Panel>
      <div className="rp-result rounded-lg border border-[var(--rp-border)] bg-[var(--rp-surface)] p-4" data-verdict={exec ? (exec.match ? "ok" : "bad") : "none"} aria-live="polite">
        <div className="text-[10px] font-semibold uppercase tracking-[0.16em] text-[var(--rp-muted)]">Result of this input</div>
        {!exec ? <p className="mt-2 text-[13px] text-[var(--rp-muted)]">Run both sides to compare their actual outputs. One input proves nothing in general; the Verification Lab runs systematic investigations.</p>
          : <div className="mt-2 space-y-3" data-testid="run-verdict">
            {exec.match ? <Badge tone="ok">outputs identical</Badge> : <div className="rp-display text-[15px] font-semibold text-[var(--rp-red-text)]">MISMATCH: <span className="font-mono text-[12.5px] font-normal">{exec.diffs.map((d: any) => `${d.key} ${d.original} → ${d.candidate}`).join(" · ")}</span></div>}
            {!exec.match && <DiffTable diffs={exec.diffs} testid="studio-difftable" />}
            <div className="text-[11.5px] text-[var(--rp-muted)]">stdin <span className="font-mono">{JSON.stringify(exec.stdin)}</span> · {exec.isolation} · run #{exec.run_id}. One input proves nothing in general: use the Verification Lab for systematic evidence.</div></div>}
        <Button className="mt-4 w-full justify-center" onClick={() => go("lab", "vl-hunt")} data-testid="to-lab"><Icon name="verify" size={14} />Investigate in Verification Lab</Button>
      </div>
    </section>

    <details className="rp-disclosure mt-5 rounded-lg border border-[var(--rp-border)] bg-[var(--rp-surface)]">
      <summary className="cursor-pointer px-4 py-3 text-[13px] font-semibold">Performance benchmark <span className="font-normal text-[var(--rp-muted)]">· measured, never estimated{bench ? ` · recorded ${ago(bench.created_at)}` : " · none recorded"}</span></summary>
      <div className="border-t border-[var(--rp-border)] p-4">
        <div className="mb-3 flex items-center justify-between gap-3"><p className="text-xs text-[var(--rp-muted)]">Cold-process (COBOL, Python) and warm-JVM (generated Java) per-case latencies are NOT like-for-like.</p>
          <Button size="sm" onClick={() => run(async () => {
            if (!(await confirmAction("Run benchmark now?", "Runs 1001 cases x 3 repeats per subject in isolated workers (about 3 minutes). The UI stays usable.", { confirm: "Run benchmark", danger: false }))) return;
            setBench({ result: await api.post(`/api/projects/${p!.id}/benchmark`, { file_id: fid, targets: ["python", "java"], repeats: 3 }), created_at: Date.now() / 1000 });
          })}>Run benchmark</Button></div>
        {!bench ? <div className="text-xs text-[var(--rp-muted)]">No benchmark recorded for this project.</div> : <BenchSummary b={bench} />}
      </div>
    </details>
  </div>;
}

/* ---- Reconstruction chamber ---------------------------------------------------------------------
   A view of real state only: rings and cube move only while a convert or twin request is in flight; the cube
   assembles when generated code is returned and shows the verdict of the last live run; recorded evidence is
   labelled "recorded … (not re-run)" with its age and freshness. */
type StageState = "idle" | "active" | "done" | "ok" | "bad" | "cached";
function Stage({ label, state, detail, testid }: { label: string; state: StageState; detail: ReactNode; testid: string }) {
  return <li className="rp-stage" data-state={state} data-testid={testid}>
    <span className="rp-stage-dot" aria-hidden="true" />
    <div className="min-w-0"><div className="text-[11.5px] font-medium text-[var(--rp-fg)]">{label}</div>
      <div className="text-[10.5px] leading-[14px] text-[var(--rp-muted)]">{detail}</div></div></li>;
}
function Chamber({ phase, source, ruleCount, conv, exec, recorded, runsLoaded, target, traced }: { phase: string; source: string | null; ruleCount: number | null; conv: Conv | null;
  exec: any; recorded: any; runsLoaded: boolean; target: string; traced: boolean }) {
  const verdict = exec ? (exec.match ? "ok" : "bad") : "none";
  const cube: CubeState = phase !== "idle" ? "working" : exec ? (exec.match ? "verified" : "fault") : conv ? "assembled" : "fragmented";
  return <div className="rp-chamber relative flex flex-col rounded-lg border border-[var(--rp-border)] bg-[var(--rp-surface)] p-3" data-phase={phase} data-verdict={verdict}
    data-traced={traced || undefined} data-testid="chamber" aria-live="polite" aria-label="Reconstruction chamber">
    <span className="rp-conduit rp-conduit-in" data-lit={source ? "yes" : "no"} aria-hidden="true" />
    <span className="rp-conduit rp-conduit-out" data-lit={conv ? "yes" : "no"} aria-hidden="true" />
    <div className="text-center text-[10px] font-semibold uppercase tracking-[0.16em] text-[var(--rp-muted)]">Reconstruction chamber</div>
    <div className="rp-chamber-core relative mx-auto my-1 grid h-[168px] w-[168px] place-items-center">
      <svg viewBox="0 0 120 120" className="rp-rings absolute inset-0 h-full w-full" role="img" aria-label={phase !== "idle" ? `${phase} (request in flight)` : verdict === "none" ? (conv ? "reconstructed, not yet executed" : "idle") : verdict === "ok" ? "outputs identical" : "mismatch detected"}>
        <circle className="rp-ring rp-ring-1" cx="60" cy="60" r="56" />
        <circle className="rp-ring rp-ring-2" cx="60" cy="60" r="49" />
        <circle className="rp-ring rp-ring-3" cx="60" cy="60" r="42" />
        <path className="rp-ring-tick" d="M60 0v6M60 114v6M0 60h6M114 60h6" />
        <circle className="rp-core" cx="60" cy="60" r="0" />
      </svg>
      <Cube state={cube} size={70} />
      <span className="rp-core-label absolute -bottom-4 font-mono">{phase === "converting" ? "BUILD" : phase === "executing" ? "RUN" : verdict === "ok" ? "MATCH" : verdict === "bad" ? "DIFF" : conv ? "READY" : "IDLE"}</span>
    </div>
    <ol className="mt-5 space-y-2">
      <Stage testid="stage-source" label="Legacy source" state={source === null ? "active" : "done"} detail={source === null ? "loading…" : `${source.split("\n").length} lines loaded`} />
      <Stage testid="stage-rules" label="Rules recovered" state={ruleCount ? "done" : "idle"} detail={ruleCount === null ? "unavailable" : `${ruleCount} business rules`} />
      <Stage testid="stage-code" label="Code reconstructed" state={phase === "converting" ? "active" : conv ? "done" : "idle"}
        detail={phase === "converting" ? "translating…" : conv ? `${conv.mapping.length} mapped spans` : `not yet (${target})`} />
      <Stage testid="stage-run" label="Twin execution" state={phase === "executing" ? "active" : exec ? "done" : "idle"} detail={phase === "executing" ? "isolated workers…" : exec ? `run #${exec.run_id}, live` : "not run"} />
      <Stage testid="stage-verdict" label="Verification" state={exec ? (exec.match ? "ok" : "bad") : recorded ? "cached" : "idle"}
        detail={exec ? (exec.match ? "identical on this input only" : `mismatch: ${exec.diffs.map((d: any) => d.key).join(", ")}`)
          : recorded ? `recorded ${recorded.kind} #${recorded.id}, ${ago(recorded.created_at)}${recorded.stale ? ", STALE" : ""}` : runsLoaded ? "no evidence recorded" : "…"} />
    </ol>
    {recorded && <div className="mt-2 border-t border-[var(--rp-border)] pt-2 text-[10.5px] leading-4 text-[var(--rp-muted)]" data-testid="chamber-recorded">
      Recorded evidence (not re-run): {recorded.summary.mismatches ?? recorded.summary.outcomes?.["behavioral-mismatch"] ?? "?"} mismatches in {recorded.summary.cases} cases
      {recorded.stale ? <> · <span className="text-[var(--rp-amber-text)]">stale</span></> : " · current"}</div>}
  </div>;
}

function BenchSummary({ b }: { b: any }) {
  const r = b.result;
  const keys = [["host_wall_ms", "host wall per docker run (ms)"], ["compile_ms", "compile (ms)"], ["case_latency_median_ms", "median case latency (ms)"], ["exec_peak_rss_kb", "peak RSS exec (KB)"]];
  return <div className="text-xs">
    <div className="mb-2 text-[var(--rp-muted)]">Recorded {ago(b.created_at)} · {r.cases_per_run} cases × {r.repeats} repeats · median (min–max)</div>
    <table className="w-full"><thead className="text-left text-[var(--rp-muted)]"><tr><th>Metric</th>{Object.keys(r.subjects).map((s) => <th key={s}>{s}</th>)}</tr></thead>
      <tbody>{keys.map(([k, l]) => <tr key={k} className="border-t border-[var(--rp-border)]"><td className="py-1">{l}</td>{Object.values(r.subjects).map((s: any, i) => { const v = s.aggregate[k];
        return <td key={i} className="font-mono">{v ? `${v.median} (${v.min}–${v.max})` : "n/a"}</td>; })}</tr>)}</tbody></table>
    <Notice tone="warn"><b>Methodology.</b> {r.definitions.case_latency_ms}</Notice>
  </div>;
}
