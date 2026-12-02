/* Software DNA Explorer (lazy-loaded: @xyflow/react is the largest dependency).
   Graph = the parser-derived dependency graph; rule states = the Ghost Rule coverage for the chosen candidate;
   mappings = the recorded source-to-target evidence chain. Nothing here is invented. */
import { useEffect, useMemo, useState } from "react";
import { Background, Controls, MiniMap, ReactFlow, type Edge, type Node, type ReactFlowInstance } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { api, Project } from "./api";
import { hashFor } from "./routes";
import { Badge, cx, Evidence, Inspector, Skeleton } from "./ui";

/* eslint-disable @typescript-eslint/no-explicit-any */
type Run = (fn: () => Promise<void>) => Promise<void>;
const pre = "code max-h-56 overflow-auto rounded border border-[var(--rp-border)] bg-[var(--rp-code-deep)] p-2 text-xs text-[#c3cbd5]";
const COLS: Record<string, number> = { paragraph: 0, rule: 1, condition: 2, data: 3, output: 4 };
const KINDS = ["paragraph", "rule", "condition", "data", "output"] as const;
const reduced = () => typeof matchMedia !== "undefined" && matchMedia("(prefers-reduced-motion: reduce)").matches;

export default function DependencyMap({ p, fid, run }: { p: Project; fid: number; run: Run }) {
  const [g, setG] = useState<any>(null);
  const [kinds, setKinds] = useState<Record<string, boolean>>({ paragraph: true, rule: true, data: true, output: true, condition: false });
  const [sel, setSel] = useState<string | null>(null);
  const [impact, setImpact] = useState<any>(null);
  const [src, setSrc] = useState<string[]>([]);
  const [q, setQ] = useState("");
  const [cand, setCand] = useState("generated:python");
  const [cov, setCov] = useState<any>(null);
  const [covErr, setCovErr] = useState<string | null>(null);
  const [rf, setRf] = useState<ReactFlowInstance | null>(null);
  const others = p.files.filter((f) => f.language === "python" || f.language === "java");
  useEffect(() => { run(async () => { setG(await api.get(`/api/projects/${p.id}/graph?file_id=${fid}`)); setSrc((await api.get<any>(`/api/projects/${p.id}/files/${fid}`)).text.split("\n")); }); }, [fid]);
  useEffect(() => {
    setCov(null); setCovErr(null);
    api.get<any>(`/api/projects/${p.id}/coverage?file_id=${fid}&candidate=${encodeURIComponent(cand)}`).then(setCov).catch((e) => setCovErr(String(e.message ?? e)));
  }, [fid, cand]);
  const ruleState = useMemo(() => Object.fromEntries((cov?.rules ?? []).map((r: any) => [r.rule_id, r])), [cov]);
  const ql = q.trim().toLowerCase();
  const matches = useMemo(() => !g || !ql ? new Set<string>() : new Set<string>(g.nodes.filter((n: any) =>
    `${n.id} ${n.label} ${n.condition ?? ""}`.toLowerCase().includes(ql)).map((n: any) => n.id)), [g, ql]);

  const { nodes, edges } = useMemo(() => {
    if (!g) return { nodes: [] as Node[], edges: [] as Edge[] };
    const rows: Record<string, number> = {};
    const keep = g.nodes.filter((n: any) => kinds[n.kind]).sort((a: any, b: any) => (a.line ?? 0) - (b.line ?? 0));
    const hl = new Set<string>(impact ? [impact.node, ...impact.downstream.data, ...impact.downstream.outputs, ...impact.downstream.rules, ...impact.downstream.conditions] : []);
    const up = new Set<string>(impact ? [...impact.upstream.data, ...impact.upstream.paragraphs] : []);
    const nodes: Node[] = keep.map((n: any) => {
      const r = (rows[n.kind] = (rows[n.kind] ?? -1) + 1);
      const state = n.id === sel ? "rp-node-sel" : hl.has(n.id) ? "rp-node-down" : up.has(n.id) ? "rp-node-up" : impact ? "rp-node-dim" : "";
      const rs = n.kind === "rule" ? ruleState[n.id.slice(5)]?.state : undefined;
      const label = n.kind === "rule" && n.condition ? `${n.label} · ${String(n.condition).slice(0, 20)}` : n.label;
      return { id: n.id, position: { x: COLS[n.kind] * 240, y: r * 46 }, data: { label }, ariaLabel: `${n.kind} ${n.label}${rs ? `, ${rs}` : ""}`,
        className: cx("rp-node", `rp-node-${n.kind}`, state, rs && `rp-rule-${rs}`, matches.has(n.id) && "rp-node-match"), style: { fontSize: 11, width: 200 } };
    });
    const ids = new Set(nodes.map((n) => n.id));
    const touched = new Set<string>([...hl, ...up, ...(sel ? [sel] : [])]);
    const edges: Edge[] = g.edges.filter((e: any) => ids.has(e.source) && ids.has(e.target) && e.kind !== "GOVERNS" && e.kind !== "FALLS_THROUGH")
      .map((e: any, i: number) => ({ id: `e${i}`, source: e.source, target: e.target, label: e.kind.toLowerCase(), labelStyle: { fontSize: 8 },
        animated: false, className: `rp-edge rp-edge-${e.kind.toLowerCase()}${impact && touched.has(e.source) && touched.has(e.target) ? " rp-edge-hot" : ""}` }));
    return { nodes, edges };
  }, [g, kinds, impact, sel, ruleState, matches]);

  const node = g?.nodes.find((n: any) => n.id === sel);
  const focus = (id: string) => run(async () => {
    const n = g?.nodes.find((x: any) => x.id === id);
    if (n && !kinds[n.kind]) setKinds((k) => ({ ...k, [n.kind]: true }));
    setSel(id);
    setImpact(await api.get(`/api/projects/${p.id}/graph/impact?file_id=${fid}&node=${encodeURIComponent(id)}`));
    setTimeout(() => rf?.fitView({ nodes: [{ id }], duration: reduced() ? 0 : 450, maxZoom: 0.85, padding: 2.5 }), 30);
  });
  const rules = (g?.nodes ?? []).filter((n: any) => n.kind === "rule").sort((a: any, b: any) => (a.line ?? 0) - (b.line ?? 0));
  const counts = cov?.counts ?? {};
  if (!g) return <div className="rounded-lg border border-[var(--rp-border)] bg-[var(--rp-surface)] p-4"><Skeleton lines={6} /></div>;
  const rinfo = node?.kind === "rule" ? ruleState[node.id.slice(5)] : null;
  const name = (x: string) => x.split(":")[1] ?? x;

  return <div className="rp-dna space-y-3">
    <div className="flex flex-wrap items-center gap-2 rounded-lg border border-[var(--rp-border)] bg-[var(--rp-surface)] px-3 py-2">
      <input data-testid="dna-search" aria-label="Search the graph" placeholder="Search rules, paragraphs, fields… (Enter to focus)" value={q} onChange={(e) => setQ(e.target.value)}
        onKeyDown={(e) => { if (e.key === "Enter" && matches.size) focus([...matches][0]); }} className="h-8 w-72 rounded border px-2 text-[13px]" />
      {q && <span className="text-xs text-[var(--rp-muted)]">{matches.size} match{matches.size === 1 ? "" : "es"}</span>}
      <div className="flex flex-wrap gap-1" role="group" aria-label="Node kinds">{KINDS.map((k) => <button key={k} aria-pressed={kinds[k]} onClick={() => setKinds({ ...kinds, [k]: !kinds[k] })}
        className={cx("rp-chip rp-kind-chip text-[12px]", kinds[k] && "is-on")} data-kind={k}>{k}</button>)}</div>
      <span className="flex-1" />
      <label className="flex items-center gap-1.5 text-xs text-[var(--rp-muted)]">Rule evidence for
        <select data-testid="dna-candidate" className="h-7 rounded border px-1 text-xs" value={cand} onChange={(e) => setCand(e.target.value)}>
          <option value="generated:python">Generated Python</option><option value="generated:java">Generated Java</option>
          {others.map((f) => <option key={f.id} value={`file:${f.id}`}>{f.path}</option>)}</select></label>
    </div>

    <div className="rp-helix rounded-lg border border-[var(--rp-border)] bg-[var(--rp-surface)] px-4 py-2" aria-label="Business rules by evidence state">
      <div className="flex flex-wrap items-center gap-3 text-[11.5px] text-[var(--rp-muted)]">
        <span className="font-semibold uppercase tracking-[0.12em]">Rule strand</span>
        <span>{rules.length} rules in source order</span>
        {cov ? Object.entries(counts).map(([s, n]) => <span key={s} className="inline-flex items-center gap-1"><Evidence state={s} />{String(n)}</span>)
          : covErr ? <span className="text-[var(--rp-amber-text)]">Rule evidence unavailable: {covErr}</span> : <span>loading rule evidence…</span>}
        <span className="ml-auto">{g.stats.nodes} nodes · {g.stats.edges} edges · external modules: {g.external_modules.status}</span></div>
      <svg viewBox={`0 0 ${Math.max(rules.length, 1) * 28 + 20} 54`} className="mt-1 h-[54px] w-full" preserveAspectRatio="none" role="list">
        <path className="rp-helix-strand" d={`M 10 12 ${rules.map((_: any, i: number) => `Q ${i * 28 + 24} ${i % 2 ? 0 : 54} ${i * 28 + 38} ${i % 2 ? 12 : 42}`).join(" ")}`} />
        {rules.map((r: any, i: number) => { const st = ruleState[r.label]?.state ?? "unknown"; const x = i * 28 + 24;
          return <g key={r.id} role="listitem" tabIndex={0} className={cx("rp-rung", sel === r.id && "is-sel")} data-state={st} onClick={() => focus(r.id)}
            onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); focus(r.id); } }} aria-label={`${r.label} ${st}`}>
            <title>{`${r.label} · ${st} · ${r.condition ?? ""}`}</title>
            <line x1={x} x2={x} y1={12} y2={42} /><circle cx={x} cy={12} r={3.2} /><circle cx={x} cy={42} r={3.2} /></g>; })}
      </svg>
      <div className="mt-0.5 text-[11px] text-[var(--rp-faint)]">Decorative strand; click a rung (or a node) to inspect the rule. The graph below is the functional view.</div>
    </div>

    <div className="grid grid-cols-1 gap-3 xl:grid-cols-[minmax(0,1fr)_380px]">
      <div className="rp-graph h-[600px] rounded-lg border" data-testid="dep-graph"><ReactFlow nodes={nodes} edges={edges} fitView onInit={setRf} onNodeClick={(_, n) => focus(n.id)} minZoom={0.1}>
        <Background /><Controls /><MiniMap pannable zoomable /></ReactFlow></div>
      <Inspector title={node ? `${node.kind} · ${node.label}` : "Nothing selected"} subtitle={node ? `line ${node.line}${node.end_line ? `–${node.end_line}` : ""}` : "Select a node or rung"}
        onClose={node ? () => { setSel(null); setImpact(null); } : undefined} className="max-h-[600px]">
        {!node && <div className="space-y-2 text-[13px] text-[var(--rp-muted)]"><p>The inspector shows the source span, the rule's recorded evidence and its change impact.</p>
          <p>Highlighted nodes are downstream (affected); dashed nodes are upstream (depends on); others dim. Rules with no behavioural evidence appear as faint spectral nodes.</p></div>}
        {node && <div className="space-y-3" data-testid="dna-inspector">
          {rinfo && <div className="space-y-1.5">
            <div className="flex flex-wrap items-center gap-2"><Evidence state={rinfo.state} />{node.criticality && <Badge>{node.criticality} criticality</Badge>}</div>
            <div className="font-mono text-[12.5px] text-[var(--rp-fg)]">{rinfo.condition ?? node.condition}</div>
            {rinfo.flags?.length > 0 && <ul className="list-disc pl-4 text-xs text-[var(--rp-amber-text)]">{rinfo.flags.map((f: string) => <li key={f}>{f}</li>)}</ul>}
            <div className="rounded border border-[var(--rp-border)] p-2 text-xs">
              <div className="font-semibold text-[var(--rp-fg-2)]">Source → target mapping</div>
              <div>COBOL {rinfo.evidence_chain?.cobol?.file}:{rinfo.evidence_chain?.cobol?.start_line}–{rinfo.evidence_chain?.cobol?.end_line}</div>
              <div>{rinfo.evidence_chain?.candidate ? `${cov.candidate} lines ${rinfo.evidence_chain.candidate.lines.map((x: number[]) => x.join("–")).join(", ")} (${rinfo.evidence_chain.candidate.method})` : "no candidate mapping recorded"}</div>
              <div className="mt-1 text-[var(--rp-muted)]">Covering cases: TRUE {rinfo.evidence_chain?.covering_cases?.true_total ?? 0} · FALSE {rinfo.evidence_chain?.covering_cases?.false_total ?? 0}
                {rinfo.evidence_chain?.failing_cases?.length ? <span className="text-[var(--rp-red-text)]"> · failing {rinfo.evidence_chain.failing_cases.length}</span> : null}
                {rinfo.evidence_chain?.formal ? ` · formal #${rinfo.evidence_chain.formal.verification_id} ${rinfo.evidence_chain.formal.status}` : ""}</div></div>
            <div className="flex gap-3 text-xs"><a className="text-[var(--rp-accent-text)] hover:underline" href={hashFor("dna", undefined, node.label)}>Open in Business DNA</a>
              <a className="text-[var(--rp-accent-text)] hover:underline" href={hashFor("lab", "vl-coverage")}>Ghost rules in the Lab</a></div></div>}
          <pre className={pre}>{src.slice((node.line ?? 1) - 1, node.end_line ?? node.line ?? 1).join("\n")}</pre>
          {impact && <div className="space-y-1.5 text-xs">
            <div className="font-semibold text-[var(--rp-fg-2)]">Change impact (downstream)</div>
            {([["Outputs", impact.downstream.outputs], ["Data", impact.downstream.data], ["Rules", impact.downstream.rules]] as [string, string[]][]).map(([l, xs]) =>
              <div key={l}><span className="text-[var(--rp-muted)]">{l}: </span>{xs.length ? xs.map((x) => <button key={x} className="rp-chip mr-1 mt-1 text-[11px]" onClick={() => focus(x)}>{name(x)}</button>) : "none"}</div>)}
            <div><span className="text-[var(--rp-muted)]">Upstream: </span>{[...impact.upstream.data, ...impact.upstream.paragraphs].map((x: string) => <button key={x} className="rp-chip mr-1 mt-1 text-[11px]" onClick={() => focus(x)}>{name(x)}</button>)}
              {impact.upstream.data.length + impact.upstream.paragraphs.length === 0 && "none"}</div>
            <div className="text-[var(--rp-muted)]">{impact.method}</div></div>}
        </div>}
      </Inspector>
    </div>
  </div>;
}
