/* Dependency Map (lazy-loaded: @xyflow/react is the largest dependency). Moved unchanged in behaviour from Enterprise.tsx;
   node and edge colours now come from theme CSS classes so the Resurrection theme can light up real impact sets. */
import { useEffect, useMemo, useState } from "react";
import { Background, Controls, MiniMap, ReactFlow, type Edge, type Node } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { api, Project } from "./api";

/* eslint-disable @typescript-eslint/no-explicit-any */
type Run = (fn: () => Promise<void>) => Promise<void>;
const pre = "code max-h-96 overflow-auto rounded border border-[var(--rp-border)] bg-[var(--rp-code-deep)] p-2 text-xs text-[#c3cbd5]";
const COLS: Record<string, number> = { paragraph: 0, rule: 1, condition: 2, data: 3, output: 4 };

export default function DependencyMap({ p, fid, run }: { p: Project; fid: number; run: Run }) {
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
      const state = n.id === sel ? "rp-node-sel" : hl.has(n.id) ? "rp-node-down" : up.has(n.id) ? "rp-node-up" : impact ? "rp-node-dim" : "";
      return { id: n.id, position: { x: COLS[n.kind] * 240, y: r * 46 }, data: { label: n.label }, className: `rp-node rp-node-${n.kind} ${state}`,
        style: { fontSize: 11, width: 200 } };
    });
    const ids = new Set(nodes.map((n) => n.id));
    const touched = new Set<string>([...hl, ...up, ...(sel ? [sel] : [])]);
    const edges: Edge[] = g.edges.filter((e: any) => ids.has(e.source) && ids.has(e.target) && e.kind !== "GOVERNS" && e.kind !== "FALLS_THROUGH")
      .map((e: any, i: number) => ({ id: `e${i}`, source: e.source, target: e.target, label: e.kind.toLowerCase(), labelStyle: { fontSize: 8 },
        animated: e.kind === "PERFORMS", className: `rp-edge rp-edge-${e.kind.toLowerCase()}${impact && touched.has(e.source) && touched.has(e.target) ? " rp-edge-hot" : ""}` }));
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
    <div className="grid grid-cols-1 gap-3 lg:grid-cols-[1fr_360px]">
      <div className="rp-graph h-[560px] rounded border" data-testid="dep-graph"><ReactFlow nodes={nodes} edges={edges} fitView onNodeClick={(_, n) => click(n.id)} minZoom={0.1}><Background /><Controls /><MiniMap /></ReactFlow></div>
      <div className="space-y-2 text-xs">
        {!node && <p className="text-slate-500">Click a node to see its source and change impact. Highlighted = downstream (affected), dashed = upstream (depends on); other nodes dim.</p>}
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
