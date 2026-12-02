/* Migration History Time Machine. Ancestry comes only from recorded `parent_id` links (same kind + ref lineage);
   releases attach to the version whose content hash they carry; rollbacks use the recorded `rollback_of`. */
import { Fragment, useEffect, useMemo, useState } from "react";
import { api, Project } from "./api";
import { ago, Badge, Button, confirmAction, cx, DiffView, Empty, Icon, Inspector, Skeleton } from "./ui";

/* eslint-disable @typescript-eslint/no-explicit-any */
type Run = (fn: () => Promise<void>) => Promise<void>;
const STEP = 64, LANE = 52, LEFT = 230;

export default function MigrationHistory({ p, run, go }: { p: Project; run: Run; go: (id: any, anchor?: string) => void }) {
  const [vs, setVs] = useState<any[] | null>(null);
  const [rels, setRels] = useState<any[]>([]);
  const [audit, setAudit] = useState<any>(null);
  const [view, setView] = useState<"timeline" | "releases" | "evidence">(location.hash.includes("/history/releases") ? "releases" : "timeline");
  const [sel, setSel] = useState<number | null>(null);
  const [a, setA] = useState<number | null>(null);
  const [b, setB] = useState<number | null>(null);
  const [cmp, setCmp] = useState<any>(null);
  const [actor, setActor] = useState("");
  const [rb, setRb] = useState<any>(null);
  const load = async () => {
    const [v, r, au] = await Promise.all([api.get<any[]>(`/api/projects/${p.id}/history/versions`), api.get<any[]>(`/api/projects/${p.id}/releases`), api.get<any>(`/api/projects/${p.id}/history/audit`)]);
    setVs(v); setRels(r); setAudit(au);
  };
  useEffect(() => { load(); }, [p.id]);
  useEffect(() => { const f = () => { if (location.hash.includes("/history/releases")) setView("releases"); }; window.addEventListener("hashchange", f); return () => window.removeEventListener("hashchange", f); }, []);

  const g = useMemo(() => {
    const list = [...(vs ?? [])].sort((x, y) => x.id - y.id);
    const lanes: string[] = [];
    for (const v of list) { const k = `${v.kind} · ${v.ref}`; if (!lanes.includes(k)) lanes.push(k); }
    const pos = new Map<number, { x: number; y: number }>();
    list.forEach((v, i) => pos.set(v.id, { x: LEFT + i * STEP, y: 30 + lanes.indexOf(`${v.kind} · ${v.ref}`) * LANE }));
    const bySha = new Map<string, any[]>();
    for (const v of list) bySha.set(v.sha256, [...(bySha.get(v.sha256) ?? []), v]);
    const relAt = (r: any) => (bySha.get(r.candidate_sha256) ?? []).at(-1) ?? null;
    return { list, lanes, pos, relAt, width: LEFT + Math.max(list.length, 1) * STEP + 40, height: 30 + Math.max(lanes.length, 1) * LANE };
  }, [vs]);
  const v = g.list.find((x) => x.id === sel);
  const vRels = v ? rels.filter((r) => g.relAt(r)?.id === v.id) : [];
  const compare = (x: number, y: number) => run(async () => { setA(x); setB(y); setCmp(await api.get(`/api/projects/${p.id}/history/compare?a=${x}&b=${y}`)); });
  const rollback = (r: any) => run(async () => {
    if (!(await confirmAction(`Roll back to release #${r.id}?`, "Gates are re-evaluated on current evidence; stale differential evidence is re-run on the restored artifact. A new rollback release becomes active if the gates pass.", { confirm: "Roll back" }))) return;
    try { setRb(await api.post(`/api/projects/${p.id}/releases/${r.id}/rollback`, { actor })); } catch (e) { setRb({ error: (e as Error).message }); }
    await load();
  });

  const tabs = [["timeline", "Version timeline"], ["releases", `Releases (${rels.length})`], ["evidence", "Audit evidence"]] as const;
  return <div className="rp-history space-y-3">
    <div className="flex flex-wrap items-center gap-3">
      <div role="tablist" aria-label="History views" className="rp-tabs flex gap-1">{tabs.map(([k, l]) =>
        <button key={k} role="tab" aria-selected={view === k} onClick={() => setView(k)} className={cx("rp-tab", view === k && "is-on")} data-testid={`history-${k}`}>{l}</button>)}</div>
      {vs && <span className="text-xs text-[var(--rp-muted)]">{g.list.length} immutable versions · {g.lanes.length} lineages · {rels.length} releases
        {audit && <> · audit chain {audit.chain.intact ? <span className="text-[var(--rp-green-text)]">intact ({audit.chain.checked} events)</span> : <span className="text-[var(--rp-red-text)]">BROKEN at event #{audit.chain.broken_at}</span>}</>}</span>}
      <span className="flex-1" /><Button size="sm" onClick={() => run(load)}>Refresh</Button>
    </div>

    {vs === null && <div className="rounded-lg border border-[var(--rp-border)] bg-[var(--rp-surface)] p-4"><Skeleton lines={5} /></div>}

    {vs && view === "timeline" && (g.list.length === 0 ? <EventTimeline audit={audit} /> : <div className="grid grid-cols-1 gap-3 xl:grid-cols-[minmax(0,1fr)_360px]">
      <div className="min-w-0 space-y-3">
        <div className="rp-branchgraph rp-scroll overflow-x-auto rounded-lg border border-[var(--rp-border)] bg-[var(--rp-surface)]" data-testid="branch-graph">
          <svg width={g.width} height={g.height} role="group" aria-label="Version ancestry">
            {g.lanes.map((l, i) => <g key={l}><line className="rp-lane" x1={LEFT - 20} x2={g.width - 20} y1={30 + i * LANE} y2={30 + i * LANE} />
              <text x={14} y={34 + i * LANE} className="rp-lane-label">{l.length > 28 ? `${l.slice(0, 27)}…` : l}</text></g>)}
            {g.list.filter((x) => x.parent_id && g.pos.has(x.parent_id)).map((x) => { const s = g.pos.get(x.parent_id)!, t = g.pos.get(x.id)!;
              return <path key={`p${x.id}`} className="rp-ancestry" d={`M ${s.x} ${s.y} C ${s.x + STEP / 2} ${s.y}, ${t.x - STEP / 2} ${t.y}, ${t.x} ${t.y}`} />; })}
            {rels.filter((r) => r.rollback_of).map((r) => { const s = g.relAt(rels.find((o) => o.id === r.rollback_of)), t = g.relAt(r);
              if (!s || !t) return null; const ps = g.pos.get(s.id)!, pt = g.pos.get(t.id)!;
              return <path key={`rb${r.id}`} className="rp-rollback" d={`M ${pt.x} ${pt.y - 10} Q ${(ps.x + pt.x) / 2} ${Math.min(ps.y, pt.y) - 34} ${ps.x} ${ps.y - 10}`}><title>{`release #${r.id} rolled back to #${r.rollback_of}`}</title></path>; })}
            {g.list.map((x) => { const q = g.pos.get(x.id)!; const rs = rels.filter((r) => g.relAt(r)?.id === x.id); const act = rs.some((r) => r.active);
              return <g key={x.id} className={cx("rp-vnode", sel === x.id && "is-sel", (a === x.id || b === x.id) && "is-cmp", rs.length > 0 && "has-release", act && "is-active")} tabIndex={0} role="button"
                aria-label={`version ${x.id} ${x.kind} ${x.ref}${rs.length ? `, release ${rs.map((r) => r.id).join(" ")}` : ""}`} data-testid={`vnode-${x.id}`}
                onClick={() => setSel(x.id)} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setSel(x.id); } }}>
                {rs.length > 0 && <circle cx={q.x} cy={q.y} r={13} className="rp-vrelease" />}
                <circle cx={q.x} cy={q.y} r={7} className="rp-vdot" />
                <text x={q.x} y={q.y + 24} textAnchor="middle" className="rp-vlabel">v{x.id}</text>
                {rs.length > 0 && <text x={q.x} y={q.y - 18} textAnchor="middle" className="rp-vrel">{rs.map((r) => `R${r.id}`).join(" ")}{act ? " ●" : ""}</text>}</g>; })}
          </svg>
        </div>
        <div className="grid grid-cols-1 gap-2 md:grid-cols-2 2xl:grid-cols-3">{[...g.list].reverse().slice(0, 6).map((x) =>
          <button key={x.id} onClick={() => setSel(x.id)} className={cx("rp-vcard rounded-lg border p-3 text-left", sel === x.id && "is-sel")}>
            <div className="flex items-center gap-2"><span className="font-mono text-[12px] text-[var(--rp-accent-text)]">v{x.id}</span><span className="truncate text-[13px] font-semibold">{x.kind}</span>
              <span className="ml-auto text-[11px] text-[var(--rp-muted)]">{ago(x.created_at)}</span></div>
            <div className="mt-1 truncate text-xs text-[var(--rp-fg-2)]">{x.ref}</div>
            <div className="mt-1 font-mono text-[11px] text-[var(--rp-faint)]">sha {x.sha256.slice(0, 16)}… {x.parent_id ? `· parent v${x.parent_id}` : "· root"}</div></button>)}</div>
        {cmp && <div className="rounded-lg border border-[var(--rp-border)] bg-[var(--rp-surface)]" data-testid="version-compare">
          <div className="grid grid-cols-2 border-b border-[var(--rp-border)] text-xs">
            {[cmp.a, cmp.b].map((s: any, i: number) => <div key={i} className={cx("px-4 py-2", i === 1 && "border-l border-[var(--rp-border)]")}>
              <div className="text-[10px] font-semibold uppercase tracking-[0.14em] text-[var(--rp-muted)]">{i ? "B" : "A"}</div>
              <div><span className="font-mono text-[var(--rp-accent-text)]">v{s.id}</span> {s.kind} · {s.ref}</div><div className="font-mono text-[11px] text-[var(--rp-faint)]">{s.sha256}</div></div>)}</div>
          <div className="px-4 py-2 text-xs text-[var(--rp-muted)]">{cmp.identical ? "Identical content." : `${cmp.changed_lines} changed lines`}</div>
          {!cmp.identical && <div className="px-2 pb-2"><DiffView patch={cmp.diff} /></div>}</div>}
      </div>
      <Inspector title={v ? `Version v${v.id}` : "Select a version"} subtitle={v ? `${v.kind} · ${v.ref}` : "Click a node or card"} onClose={v ? () => setSel(null) : undefined}>
        {!v ? <p className="text-[13px] text-[var(--rp-muted)]">Every conversion, repair, policy and release artifact is stored immutably with its hash. Lines join versions of the same artifact (recorded parent links); rings mark releases; dashed arcs are recorded rollbacks.</p>
          : <div className="space-y-3 text-[13px]" data-testid="version-inspector">
            <dl className="grid grid-cols-[90px_1fr] gap-x-2 gap-y-1 text-xs">
              <dt className="text-[var(--rp-muted)]">recorded</dt><dd>{new Date(v.created_at * 1000).toLocaleString()} ({ago(v.created_at)})</dd>
              <dt className="text-[var(--rp-muted)]">sha256</dt><dd className="break-all font-mono">{v.sha256}</dd>
              <dt className="text-[var(--rp-muted)]">parent</dt><dd>{v.parent_id ? <button className="text-[var(--rp-accent-text)] hover:underline" onClick={() => setSel(v.parent_id)}>v{v.parent_id}</button> : "none (first of its lineage)"}</dd>
              {Object.entries(v.meta ?? {}).slice(0, 10).map(([k, val]) => <Fragment key={k}><dt className="text-[var(--rp-muted)]">{k}</dt><dd className="break-all font-mono">{typeof val === "object" ? JSON.stringify(val) : String(val)}</dd></Fragment>)}
            </dl>
            <div className="flex flex-wrap gap-2">
              {v.parent_id && <Button size="sm" variant="primary" onClick={() => compare(v.parent_id, v.id)} data-testid="compare-parent">Compare with parent</Button>}
              <Button size="sm" onClick={() => { setA(v.id); if (b) compare(v.id, b); }}>Set as A</Button>
              <Button size="sm" onClick={() => { setB(v.id); if (a) compare(a, v.id); }}>Set as B</Button></div>
            {vRels.length > 0 && <div><div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-[var(--rp-muted)]">Releases of this content</div>
              {vRels.map((r) => <div key={r.id} className="mt-1 text-xs">R{r.id} · {r.kind}{r.rollback_of ? ` of R${r.rollback_of}` : ""} · {r.target} {r.active && <Badge tone="ok">active</Badge>}</div>)}</div>}
          </div>}
      </Inspector>
    </div>)}

    {vs && view === "releases" && <div id="releases" className="space-y-3">
      <div className="flex flex-wrap items-center gap-2 rounded-lg border border-[var(--rp-border)] bg-[var(--rp-surface)] px-3 py-2 text-xs">
        <input className="h-8 rounded border px-2 text-[13px]" placeholder="your name (for rollback)" aria-label="Your name" value={actor} onChange={(e) => setActor(e.target.value)} />
        <span className="text-[var(--rp-muted)]">Local demo identity: typed names are recorded, not authenticated. Releases are controlled demo copies; nothing is deployed.</span></div>
      {rels.length === 0 ? <Empty title="No releases recorded" action={<Button onClick={() => go("guardian")}>Open Deployment Guardian</Button>}>
        Releases are created in the Deployment Guardian, and only when every mandatory gate passes for the exact candidate.</Empty>
        : <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">{rels.map((r) => <div key={r.id} className={cx("rp-relcard rounded-lg border p-4", r.active && "is-active")}>
          <div className="flex items-center gap-2"><Icon name="release" size={16} /><span className="rp-display text-[15px] font-semibold">Release #{r.id}</span>
            <Badge tone={r.kind === "rollback" ? "info" : "neutral"}>{r.kind}{r.rollback_of ? ` of #${r.rollback_of}` : ""}</Badge>{r.active && <Badge tone="ok">ACTIVE</Badge>}
            <span className="ml-auto text-xs text-[var(--rp-muted)]">{ago(r.created_at)}</span></div>
          <div className="mt-2 text-xs text-[var(--rp-fg-2)]">{r.candidate} · {r.target}</div>
          <div className="mt-1 break-all font-mono text-[11px] text-[var(--rp-faint)]">{r.candidate_sha256}</div>
          {!r.active && <Button className="mt-3" size="sm" disabled={!actor} onClick={() => rollback(r)} title={actor ? undefined : "Enter your name first"}>Roll back to this release</Button>}</div>)}</div>}
      {rb && <div className="text-xs">{rb.error ? <span className="text-[var(--rp-red-text)]">Rollback blocked: {rb.error}</span> : <>Rolled back: new release #{rb.id} restores release #{rb.rollback_of} (artifact sha {rb.candidate_sha256.slice(0, 12)}…, integrity {JSON.stringify(rb.integrity)}). {rb.rollback_notes?.join(" ")}</>}</div>}
    </div>}

    {vs && view === "evidence" && audit && <div className="grid grid-cols-1 gap-3 xl:grid-cols-[320px_minmax(0,1fr)]">
      <div className={cx("rp-chain rounded-lg border p-4", audit.chain.intact ? "is-ok" : "is-bad")}>
        <div className="text-[10px] font-semibold uppercase tracking-[0.14em] text-[var(--rp-muted)]">Audit chain</div>
        <div className="rp-display mt-1 text-[18px] font-semibold">{audit.chain.intact ? "Intact" : `Broken at event #${audit.chain.broken_at}`}</div>
        <div className="mt-1 text-xs text-[var(--rp-muted)]">{audit.chain.checked} events checked. {audit.chain.note}</div></div>
      <div className="rp-scroll max-h-[560px] overflow-auto rounded-lg border border-[var(--rp-border)] bg-[var(--rp-surface)] p-3">
        <table className="w-full text-xs"><thead><tr><th className="text-left">Time</th><th className="text-left">Event</th><th className="text-left">Subject</th><th className="text-left">Actor</th><th className="text-left">Hash</th></tr></thead>
          <tbody>{audit.events.slice(0, 200).map((e: any) => <tr key={e.id} className="border-t"><td>{new Date(e.created_at * 1000).toLocaleString()}</td><td className="font-mono">{e.event}</td><td>{e.subject}</td><td>{e.actor}</td><td className="font-mono">{e.hash.slice(0, 10)}</td></tr>)}</tbody></table></div>
    </div>}
  </div>;
}

function EventTimeline({ audit }: { audit: any }) {
  if (!audit || audit.events.length === 0) return <Empty title="No history recorded yet">Versions are recorded when code is generated, repaired or released. Run a conversion in the Resurrection Studio to start the lineage.</Empty>;
  return <div className="rounded-lg border border-[var(--rp-border)] bg-[var(--rp-surface)] p-4">
    <div className="mb-2 text-xs text-[var(--rp-muted)]">No versions recorded, so no ancestry is drawn. Chronological audit events:</div>
    <ol className="rp-trail space-y-1.5">{audit.events.slice(0, 40).map((e: any) => <li key={e.id} className="text-[12.5px]"><span className="font-mono">{e.event}</span> <span className="text-[var(--rp-muted)]">{e.subject} · {e.actor} · {ago(e.created_at)}</span></li>)}</ol>
  </div>;
}
