import { useEffect, useState } from "react";
import { api } from "./api";
import { useApp } from "./App";
import { ago, Badge, Button, Empty, Evidence, Notice, PageHeader, Panel, Skeleton, Stat, Tabs } from "./ui";

/* eslint-disable @typescript-eslint/no-explicit-any */
type Data = { autopsy: any; rules: any[]; runs: any[]; targets: any[]; releases: any[]; replays: any[]; audit: any; policies: any[]; repairs: any[]; jobs: any[] };

export default function CommandCenter() {
  const { project: p, go, run, loadDemo, jobsTick } = useApp();
  const [d, setD] = useState<Data | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [view, setView] = useState<"Engineering" | "Business">("Engineering");
  const [gates, setGates] = useState<any>(null);
  const [gateCand, setGateCand] = useState("generated:python");
  const fid = p?.files.find((f) => f.language === "cobol")?.id;
  useEffect(() => {
    if (!p) return;
    setD(null); setErr(null);
    const g = <T,>(u: string, dflt: T) => api.get<T>(u).catch(() => dflt);
    Promise.all([g(`/api/projects/${p.id}/autopsy`, null), g(`/api/projects/${p.id}/rules`, []), g(`/api/projects/${p.id}/runs`, []),
      fid ? g(`/api/projects/${p.id}/targets?file_id=${fid}`, []) : Promise.resolve([]), g(`/api/projects/${p.id}/releases`, []),
      g(`/api/projects/${p.id}/replays`, []), g(`/api/projects/${p.id}/history/audit`, { events: [], chain: {} }), g(`/api/projects/${p.id}/policies`, []),
      g(`/api/projects/${p.id}/repairs`, []), g(`/api/projects/${p.id}/jobs`, [])])
      .then(([autopsy, rules, runs, targets, releases, replays, audit, policies, repairs, jobs]) =>
        setD({ autopsy, rules, runs, targets, releases, replays, audit, policies, repairs, jobs } as Data))
      .catch((e) => setErr(e.message));
  }, [p?.id, jobsTick]);
  if (!p) return <><PageHeader title="Command Center" />
    <Empty title="Start with a bundled project" action={<>
      <Button variant="primary" onClick={() => run(async () => { await loadDemo("wholesale"); })}>Open wholesale billing demo</Button>
      <Button onClick={() => go("projects")}>Upload source</Button></>}>
      RebirthProof analyses COBOL, translates it to Python or Java, and verifies behaviour against real GnuCOBOL execution.</Empty></>;
  if (err) return <Notice tone="bad">{err}</Notice>;
  if (!d) return <><PageHeader title="Command Center" description={p.name} /><div className="grid grid-cols-4 gap-3">{[0, 1, 2, 3].map((i) => <Panel key={i}><Skeleton /></Panel>)}</div></>;

  const prog = d.autopsy?.programs?.[0];
  const runs = d.runs;
  const current = runs.filter((r: any) => !r.stale), stale = runs.filter((r: any) => r.stale);
  const failing = current.filter((r: any) => (r.summary.mismatches ?? r.summary.outcomes?.["behavioral-mismatch"] ?? 0) > 0);
  const reviewed = d.rules.filter((r: any) => r.review_status !== "unreviewed").length;
  const openRepairs = d.repairs.filter((r: any) => ["proposed", "testing", "awaiting-business-approval"].includes(r.status));
  const activeRelease = d.releases.find((r: any) => r.active);
  const risks: { tone: any; text: string; to: () => void }[] = [];
  if (prog && !prog.supported) risks.push({ tone: "bad", text: `Unsupported COBOL at line ${prog.first_blocker?.line}: ${prog.first_blocker?.message}`, to: () => go("autopsy") });
  failing.slice(0, 4).forEach((r: any) => risks.push({ tone: "bad", text: `${r.kind} run #${r.id} (${r.candidate}) has ${r.summary.mismatches ?? r.summary.outcomes?.["behavioral-mismatch"]} mismatches`, to: () => go("lab", "vl-hunt") }));
  if (stale.length) risks.push({ tone: "warn", text: `${stale.length} recorded run(s) are stale (source, translator, worker image or limits changed)`, to: () => go("runs") });
  openRepairs.forEach((r: any) => risks.push({ tone: "warn", text: `Repair #${r.id} (${r.target}) is ${r.status}: needs review`, to: () => go("lab", "vl-repair") }));
  d.replays.filter((r: any) => r.summary.discrepancies).slice(0, 2).forEach((r: any) => risks.push({ tone: "bad", text: `Replay #${r.id} found ${r.summary.discrepancies} historical discrepancies (net ${r.summary.net_money_difference})`, to: () => go("timemachine") }));
  const reconciles = d.audit.events.filter((e: any) => e.event === "reconciliation");
  reconciles.filter((e: any) => e.evidence.status !== "RECONCILED").slice(0, 2).forEach((e: any) => risks.push({ tone: "bad", text: `Reconciliation of ${e.subject}: ${e.evidence.status}`, to: () => go("datamig") }));

  return <>
    <PageHeader title="Command Center" description={<>{p.name} · {p.files.length} files · opened {ago(p.created_at)}</>}
      actions={<Tabs value={view} options={["Engineering", "Business"] as const} onChange={setView} />} />
    {view === "Engineering" ? <>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        <Stat label="Program" value={prog?.program_id ?? "—"} hint={prog ? (prog.supported ? "within supported subset" : "unsupported syntax") : "no COBOL"} tone={prog && !prog.supported ? "bad" : undefined} />
        <Stat label="Business rules" value={d.rules.length} hint={`${reviewed} reviewed · ${d.rules.filter((r: any) => r.criticality === "high").length} high criticality`} />
        <Stat label="Recorded runs" value={runs.length} hint={`${current.length} current · ${stale.length} stale`} tone={stale.length ? "warn" : undefined} />
        <Stat label="Open issues" value={failing.length + openRepairs.length} hint="current mismatching runs + repairs awaiting review" tone={failing.length ? "bad" : "ok"} />
        <Stat label="Active release" value={activeRelease ? `#${activeRelease.id}` : "none"} hint={activeRelease ? `${activeRelease.kind} · ${activeRelease.target} · ${ago(activeRelease.created_at)}` : "controlled demo releases only"} />
      </div>
      <div className="mt-4 grid grid-cols-[1.4fr_1fr] gap-4">
        <Panel title="Migration progress by target" subtitle="Latest generated artifact and latest differential verification of that generated code. Uploaded candidates appear in the evidence log.">
          {d.targets.length === 0 ? <Empty title="No targets" /> : <table className="w-full text-[13px]"><thead className="text-left text-[11px] uppercase text-[var(--rp-muted)]"><tr><th className="pb-2">Target</th><th>Generated</th><th>Differential</th><th>Freshness</th><th /></tr></thead>
            <tbody>{d.targets.map((t: any) => { const v = t.latest_verification; return <tr key={t.id} className="border-t border-[var(--rp-border)]">
              <td className="py-2 font-medium">{t.name}</td>
              <td>{t.status === "planned" ? <Badge>planned</Badge> : t.artifact ? <span className="font-mono text-xs">{t.artifact.name}</span> : <span className="text-xs text-[var(--rp-muted)]">not converted</span>}</td>
              <td>{v ? <span className="text-xs">{v.summary.cases} cases · <b className={v.summary.mismatches ? "text-[var(--rp-red-text)]" : "text-[var(--rp-green-text)]"}>{v.summary.mismatches} mismatches</b></span> : t.status === "planned" ? "—" : <Evidence state="missing" />}</td>
              <td>{v ? <Evidence state={v.stale ? "stale" : "tested"} /> : "—"}</td>
              <td className="text-right">{t.status !== "planned" && <Button size="sm" variant="ghost" onClick={() => go("studio")}>Open</Button>}</td></tr>; })}</tbody></table>}
        </Panel>
        <Panel title="Unresolved risks" subtitle="Derived from recorded evidence only">
          {risks.length === 0 ? <div className="text-xs text-[var(--rp-muted)]">No unresolved risks in recorded evidence. Missing evidence is not a pass: check release readiness.</div> :
            <ul className="space-y-1.5">{risks.slice(0, 8).map((r, i) => <li key={i}><button onClick={r.to} className="flex w-full items-start gap-2 text-left text-xs hover:underline"><Badge tone={r.tone}>{r.tone === "bad" ? "issue" : "check"}</Badge><span>{r.text}</span></button></li>)}</ul>}
        </Panel>
      </div>
      <div className="mt-4 grid grid-cols-[1fr_1.4fr] gap-4">
        <Panel title="Release readiness" subtitle="Gates evaluated on demand from current evidence"
          actions={<><select className="h-7 rounded border px-1 text-xs" value={gateCand} onChange={(e) => { setGateCand(e.target.value); setGates(null); }}>
            <option value="generated:python">Generated Python</option><option value="generated:java">Generated Java</option></select>
            <Button size="sm" variant="primary" disabled={!fid} onClick={() => run(async () => setGates(await api.get(`/api/projects/${p.id}/gates?file_id=${fid}&candidate=${gateCand}`)))}>Evaluate</Button></>}>
          {!gates ? <div className="text-xs text-[var(--rp-muted)]">Not evaluated. Evaluation checks differential freshness, rule coverage, formal results, policy, security, reconciliation, open defects and approval.</div> : <>
            <div className={`mb-2 text-[13px] font-semibold ${gates.ready ? "text-[var(--rp-green-text)]" : "text-[var(--rp-red-text)]"}`}>{gates.ready ? "Ready for controlled demo release" : `Blocked by ${gates.blocking.length} gate(s)`}</div>
            <div className="grid grid-cols-2 gap-1">{gates.gates.map((g: any) => <div key={g.gate} className="flex items-center justify-between rounded-sm bg-[var(--rp-sunken)] px-2 py-1 text-xs"><span className="font-mono">{g.gate}</span><Evidence state={g.status} /></div>)}</div>
            <Button size="sm" className="mt-2" onClick={() => go("guardian")}>Open Deployment Guardian</Button></>}
        </Panel>
        <Panel title="Recent activity" subtitle={<>Audit trail · hash chain {d.audit.chain?.intact ? "intact" : "check failed"} (tamper-evident, not tamper-proof)</>}>
          {d.audit.events.length === 0 ? <div className="text-xs text-[var(--rp-muted)]">No events yet.</div> :
            <table className="w-full text-xs"><tbody>{d.audit.events.slice(0, 10).map((e: any) => <tr key={e.id} className="border-t border-[var(--rp-border)] first:border-0">
              <td className="py-1 text-[var(--rp-muted)]">{ago(e.created_at)}</td><td className="font-mono">{e.event}</td><td className="truncate">{e.subject}</td><td className="text-[var(--rp-muted)]">{e.actor}</td></tr>)}</tbody></table>}
        </Panel>
      </div>
    </> : <>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="Historical replays" value={d.replays.length} hint={`${d.replays.filter((r: any) => r.summary.discrepancies).length} with discrepancies`} />
        <Stat label="Observed net difference" value={d.replays[0]?.summary.net_money_difference ?? "—"} hint={d.replays[0] ? `latest replay #${d.replays[0].id} · ${d.replays[0].summary.money_key} · OBSERVED` : "no replay yet"} tone={d.replays[0]?.summary.discrepancies ? "bad" : undefined} />
        <Stat label="Data reconciliations" value={reconciles.length} hint={reconciles[0] ? `latest: ${reconciles[0].evidence.status}` : "none"} tone={reconciles[0] && reconciles[0].evidence.status !== "RECONCILED" ? "bad" : undefined} />
        <Stat label="Policy versions" value={d.policies.length} hint={d.policies.find((v: any) => v.status === "approved") ? `active v${d.policies.find((v: any) => v.status === "approved").version}` : "none approved"} />
      </div>
      <div className="mt-4 grid grid-cols-2 gap-4">
        <Panel title="Historical replays (observed)" subtitle="Exact sums over replayed transactions; synthetic datasets are labelled" actions={<Button size="sm" onClick={() => go("timemachine")}>Time Machine</Button>}>
          {d.replays.length === 0 ? <div className="text-xs text-[var(--rp-muted)]">No replays. Run one from the Time Machine.</div> :
            <table className="w-full text-xs"><tbody>{d.replays.slice(0, 8).map((r: any) => <tr key={r.id} className="border-t border-[var(--rp-border)] first:border-0">
              <td className="py-1">#{r.id} {r.domain}</td><td>{r.candidate}</td><td>{r.summary.transactions} txns</td>
              <td className={r.summary.discrepancies ? "text-[var(--rp-red-text)]" : "text-[var(--rp-green-text)]"}>{r.summary.discrepancies} discrepancies</td>
              <td className="font-mono">{r.summary.net_money_difference}</td><td>{r.summary.dataset.synthetic && <Badge>synthetic</Badge>}</td></tr>)}</tbody></table>}
          <Button size="sm" className="mt-2" onClick={() => go("impact")}>Financial impact scenarios</Button>
        </Panel>
        <Panel title="Reconciliation, policies and releases">
          <div className="space-y-3 text-xs">
            <div><div className="mb-1 font-medium">Reconciliations</div>{reconciles.length ? reconciles.slice(0, 4).map((e: any) => <div key={e.id} className="flex justify-between"><span>{e.subject} → {e.evidence.target}</span><Badge tone={e.evidence.status === "RECONCILED" ? "ok" : "bad"}>{e.evidence.status}</Badge></div>) : <span className="text-[var(--rp-muted)]">none</span>}</div>
            <div><div className="mb-1 font-medium">Policy versions</div>{d.policies.length ? d.policies.map((v: any) => <div key={v.id} className="flex justify-between"><span>{v.policy_id} v{v.version} · {v.author}</span><Badge tone={v.status === "approved" ? "ok" : "neutral"}>{v.status}</Badge></div>) : <span className="text-[var(--rp-muted)]">none registered</span>}</div>
            <div><div className="mb-1 font-medium">Releases</div>{d.releases.length ? d.releases.slice(0, 5).map((r: any) => <div key={r.id} className="flex justify-between"><span>#{r.id} {r.kind}{r.rollback_of ? ` of #${r.rollback_of}` : ""} · {r.target}</span>{r.active ? <Badge tone="ok">active</Badge> : <Badge>{ago(r.created_at)}</Badge>}</div>) : <span className="text-[var(--rp-muted)]">none</span>}</div>
          </div>
        </Panel>
      </div>
    </>}
  </>;
}
