/* Root-cause graph (lazy chunk with @xyflow/react). Solid edges = confirmed by court-validated executions, policy results or
   recorded replays; dashed edges = potential static impact only. */
import { useEffect, useMemo, useState } from "react";
import { Background, Controls, ReactFlow, type Edge, type Node } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { api } from "./api";
import { Skeleton } from "./ui";

/* eslint-disable @typescript-eslint/no-explicit-any */
const COL: Record<string, number> = { finding: 0, rule: 1, policy: 1, source: 2, output: 3, history: 3 };

export default function RootCause({ pid, iid }: { pid: string; iid: number }) {
  const [g, setG] = useState<any>(null);
  useEffect(() => { api.get(`/api/projects/${pid}/lazarus/${iid}/rootcause`).then(setG).catch(() => setG({ nodes: [], edges: [] })); }, [iid]);
  const { nodes, edges } = useMemo(() => {
    if (!g) return { nodes: [] as Node[], edges: [] as Edge[] };
    const rows: Record<number, number> = {};
    const nodes: Node[] = g.nodes.map((n: any) => { const c = COL[n.kind] ?? 3; const r = (rows[c] = (rows[c] ?? -1) + 1);
      return { id: n.id, position: { x: c * 260, y: r * 64 }, data: { label: n.label }, className: `rp-node rp-rc-${n.kind}`, style: { fontSize: 11, width: 220 } }; });
    const edges: Edge[] = g.edges.map((e: any, i: number) => ({ id: `e${i}`, source: e.source, target: e.target, label: e.label, labelStyle: { fontSize: 9 },
      className: e.kind === "confirmed" ? "rp-rc-confirmed" : "rp-rc-potential" }));
    return { nodes, edges };
  }, [g]);
  if (!g) return <Skeleton lines={4} />;
  if (!g.nodes.length) return <div className="text-xs text-[var(--rp-muted)]">No confirmed findings yet, so there is no causal chain to draw.</div>;
  return <div>
    <div className="mb-2 flex flex-wrap gap-4 text-[11.5px] text-[var(--rp-muted)]"><span><i className="rp-rc-key is-confirmed" /> confirmed: {g.legend.confirmed}</span>
      <span><i className="rp-rc-key is-potential" /> potential: {g.legend.potential}</span></div>
    <div className="rp-graph h-[420px] rounded-lg border" data-testid="lz-rootcause"><ReactFlow nodes={nodes} edges={edges} fitView minZoom={0.2}><Background /><Controls /></ReactFlow></div>
  </div>;
}
