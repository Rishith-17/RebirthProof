import { useEffect, useMemo, useRef, useState } from "react";
import { api, Mapping, Target } from "./api";
import { useApp } from "./App";
import { GeneratedApp } from "./Enterprise";
import { ago, Badge, Button, confirmAction, cx, Empty, Notice, PageHeader, Panel, Skeleton, Terminal } from "./ui";

/* eslint-disable @typescript-eslint/no-explicit-any */
type Conv = { artifact_id: number; mapping_artifact_id: number; name: string; code: string; source: string; mapping: Mapping[]; translator_version: string; target: string };

function SourcePane({ title, text, hl, onLine, reveal, testid }: { title: string; text: string; hl: [number, number] | null; onLine?: (n: number) => void; reveal?: boolean; testid?: string }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => { if (hl) ref.current?.querySelector(`[data-line="${hl[0]}"]`)?.scrollIntoView({ block: "center", behavior: "smooth" }); }, [hl?.[0]]);
  return <div className="flex min-w-0 flex-col overflow-hidden rounded-md border border-[var(--rp-border)]">
    <div className="border-b border-[#1d242d] bg-[#0d1117] px-3 py-1.5 font-mono text-[11px] text-[#8b96a5]">{title}</div>
    <div ref={ref} data-testid={testid} className="code rp-scroll h-[430px] overflow-auto bg-[var(--rp-code-deep)] py-1 text-[#c3cbd5]">
      {text.split("\n").map((l, i) => { const n = i + 1; const on = hl && n >= hl[0] && n <= hl[1];
        return <div key={n} data-line={n} onClick={() => onLine?.(n)} style={reveal ? { animationDelay: `${Math.min(n, 60) * 12}ms` } : undefined}
          className={cx("px-2", reveal && "rp-reveal", on && "bg-[#123b38]", onLine && "cursor-pointer hover:bg-[#151b23]")}>
          <span className="mr-3 inline-block w-8 select-none text-right text-[#4b5563]">{n}</span>{l || " "}</div>; })}</div></div>;
}

export default function Studio() {
  const { project: p, run, target, setTarget, go } = useApp();
  const fid = p!.files.find((f) => f.language === "cobol")!.id;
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
  useEffect(() => {
    api.get<Target[]>("/api/targets").then(setTargets);
    api.get<any>(`/api/projects/${p!.id}/files/${fid}`).then((f) => setSource(f.text));
    api.get<any>(`/api/projects/${p!.id}/twin/layout?file_id=${fid}`).then((l) => { setLayout(l); setInputs(Object.fromEntries(Object.entries(l.domains).map(([k, d]: any) => [k, d.baseline]))); });
    api.get<any[]>(`/api/projects/${p!.id}/benchmarks`).then((b) => setBench(b[0] ?? null)).catch(() => setBench(null));
  }, [p!.id]);
  useEffect(() => { setCand((c) => c.startsWith("generated:") ? `generated:${target}` : c); setConv(null); setSel(null); }, [target]);
  const tinfo = targets?.find((t) => t.id === target) as any;
  const resurrect = () => run(async () => { setFresh(true); setConv(await api.post<Conv>(`/api/projects/${p!.id}/convert`, { file_id: fid, target })); setSel(null); setTimeout(() => setFresh(false), 1500); });
  const pick = (line: number) => {
    const c = (conv?.mapping ?? []).filter((m) => m.cobol[0] <= line && line <= m.cobol[1]).sort((a, b) => (a.cobol[1] - a.cobol[0]) - (b.cobol[1] - b.cobol[0]));
    setSel(c[0] ?? null);
  };
  const execute = () => run(async () => { setExec(null); setExec(await api.post(`/api/projects/${p!.id}/twin/run`, { file_id: fid, candidate: cand, inputs })); });
  const diffKeys = useMemo(() => new Set<string>((exec?.diffs ?? []).map((d: any) => d.key)), [exec]);
  const tl = (m: Mapping) => m.target ?? m.python;

  return <>
    <PageHeader title="Resurrection Studio" description="Legacy COBOL on the left, its deterministic Python or Java resurrection on the right. Both sides execute for real: GnuCOBOL and the candidate run in separate isolated workers on the same input."
      actions={<><span className="text-xs text-[var(--rp-muted)]">Target</span>
        {targets === null && <span className="rp-skeleton h-7 w-40" aria-busy="true" />}
        {(targets ?? []).filter((t: any) => t.status !== "planned").map((t: any) => <Button key={t.id} size="sm" data-testid={`target-${t.id}`} variant={t.id === target ? "primary" : "secondary"}
          disabled={!t.available} title={!t.available ? "Isolated worker unavailable" : t.numeric_model}
          onClick={() => (t.id === "python" || t.id === "java") && setTarget(t.id)}>{t.name}</Button>)}</>} />
    {tinfo && <div className="mb-3 flex flex-wrap items-center gap-2 text-xs text-[var(--rp-muted)]">
      <Badge tone="accent">{tinfo.name}</Badge><span>translator v{tinfo.translator_version}</span><span>·</span><span>{tinfo.numeric_model}</span>
      {tinfo.target_specific_unsupported?.length > 0 && <><span>·</span><span>target-specific limits: {tinfo.target_specific_unsupported.join("; ")}</span></>}
      <span>·</span><span>{tinfo.packaging}</span>
      {(targets ?? []).some((t: any) => t.status === "planned") && <><span>·</span><span title="Listed in the target registry; no translator or worker exists">
        Planned, not implemented: {(targets ?? []).filter((t: any) => t.status === "planned").map((t: any) => t.name).join(", ")}</span></>}</div>}

    <div className="grid grid-cols-2 gap-3">
      {source === null ? <Panel><Skeleton lines={10} /></Panel> : <SourcePane title="legacy / COBOL source (click a line to trace it)" text={source} hl={sel?.cobol ?? null} onLine={conv ? pick : undefined} testid="cobol-source" />}
      {conv ? <SourcePane title={`modern / ${conv.name} · translator v${conv.translator_version} · ${conv.mapping.length} mapped spans`} text={conv.code} hl={sel ? tl(sel) : null} reveal={fresh} testid="modern-code" />
        : <div className="flex h-[462px] items-center justify-center rounded-md border border-dashed border-[var(--rp-border-strong)]">
          <div className="text-center"><div className="text-[13px] font-medium">No {target === "java" ? "Java" : "Python"} resurrection yet</div>
            <div className="mt-1 text-xs text-[var(--rp-muted)]">Deterministic translation (no AI), with a line-level source map.</div>
            <Button className="mt-3" variant="primary" onClick={resurrect} data-testid="resurrect">Resurrect to {target === "java" ? "Java" : "Python"}</Button></div></div>}
    </div>
    {conv && <div className="mt-2 flex items-center gap-3 text-xs">
      <Button size="sm" onClick={resurrect}>Regenerate</Button>
      <a className="text-[var(--rp-accent-text)] hover:underline" href={`/api/projects/${p!.id}/artifacts/${conv.artifact_id}/download`}>Download {conv.name}</a>
      <a className="text-[var(--rp-accent-text)] hover:underline" href={`/api/projects/${p!.id}/artifacts/${conv.mapping_artifact_id}/download`}>Download source map</a>
      {sel && <span className="text-[var(--rp-muted)]">COBOL L{sel.cobol[0]}–{sel.cobol[1]} ({sel.kind}) → {conv.target} L{tl(sel)[0]}–{tl(sel)[1]}</span>}
      <Button size="sm" variant="ghost" onClick={() => go("targets")}>Full mapping view & target recommendation</Button></div>}

    <div className="mt-4">
      <Panel title="Execute side by side" subtitle="Same input record, independent isolated executions. Highlighted keys differ."
        actions={<><select data-testid="studio-candidate" className="h-7 rounded border px-1 text-xs" value={cand} onChange={(e) => setCand(e.target.value)}>
          <option value={`generated:${target}`}>Generated {target === "java" ? "Java" : "Python"}</option>
          {uploaded.map((f) => <option key={f.id} value={`file:${f.id}`}>{f.path} (uploaded {f.language})</option>)}</select>
          <Button size="sm" variant="primary" onClick={execute} data-testid="run-both">Run both</Button></>}>
        {layout && layout.layout.length > 0 ? <div className="mb-3 flex flex-wrap gap-3">{layout.layout[0].fields.map((f: any) => { const d = layout.domains[f.name];
          return <label key={f.name} className="text-[11px] text-[var(--rp-muted)]">{f.name} <span className="font-mono">PIC {f.pic}</span><br />
            {d?.kind === "categorical" ? <select data-testid={`in-${f.name}`} className="h-7 rounded border px-1 text-xs" value={inputs[f.name]} onChange={(e) => setInputs({ ...inputs, [f.name]: e.target.value })}>{[...d.values, ...d.invalid].map((v: string) => <option key={v}>{v}</option>)}</select>
              : <input data-testid={`in-${f.name}`} className="h-7 w-28 rounded border px-2 font-mono text-xs" value={inputs[f.name] ?? ""} onChange={(e) => setInputs({ ...inputs, [f.name]: e.target.value })} />}</label>; })}</div>
          : <Empty title="Program reads no input" />}
        <div className="grid grid-cols-2 gap-3">
          <Terminal title="$ cobc -x prog.cbl && ./prog   (GnuCOBOL, isolated worker)" lines={exec ? exec.original.stdout.split("\n").filter((l: string, i: number, a: string[]) => l || i < a.length - 1) : null} highlight={diffKeys}
            status={exec && <span>exit {exec.original.exit_code}</span>} />
          <Terminal title={`$ ${cand.startsWith("generated:java") || exec?.target === "java" ? "java" : "python3"} ${exec?.candidate_label ?? cand}`} lines={exec ? exec.candidate.stdout.split("\n").filter((l: string, i: number, a: string[]) => l || i < a.length - 1) : null} highlight={diffKeys}
            status={exec && <span>exit {exec.candidate.exit_code}</span>} />
        </div>
        {exec && <div className="mt-2 flex items-center gap-2 text-xs" data-testid="run-verdict">
          {exec.match ? <Badge tone="ok">outputs identical</Badge> : <Badge tone="bad">MISMATCH: {exec.diffs.map((d: any) => `${d.key} ${d.original} → ${d.candidate}`).join(" · ")}</Badge>}
          <span className="text-[var(--rp-muted)]">stdin {JSON.stringify(exec.stdin)} · {exec.isolation} · run #{exec.run_id}. One input proves nothing in general: use the Verification Lab for systematic evidence.</span></div>}
      </Panel>
    </div>

    <div className="mt-4"><GeneratedApp p={p!} fid={fid} run={run} /></div>

    <div className="mt-4">
      <Panel title="Performance benchmark" subtitle="Measured, never estimated. Cold-process (COBOL, Python) and warm-JVM (generated Java) per-case latencies are NOT like-for-like."
        actions={<Button size="sm" onClick={() => run(async () => {
          if (!(await confirmAction("Run benchmark now?", "Runs 1001 cases x 3 repeats per subject in isolated workers (about 3 minutes). The UI stays usable.", { confirm: "Run benchmark", danger: false }))) return;
          setBench({ result: await api.post(`/api/projects/${p!.id}/benchmark`, { file_id: fid, targets: ["python", "java"], repeats: 3 }), created_at: Date.now() / 1000 });
        })}>Run benchmark</Button>}>
        {!bench ? <div className="text-xs text-[var(--rp-muted)]">No benchmark recorded for this project.</div> : <BenchSummary b={bench} />}
      </Panel>
    </div>
  </>;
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
