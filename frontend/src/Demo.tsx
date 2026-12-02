import { ReactNode, useEffect, useState } from "react";
import { api, Rule } from "./api";
import { useApp } from "./App";
import { ago, Badge, Button, confirmAction, cx, Evidence, Notice } from "./ui";

/* eslint-disable @typescript-eslint/no-explicit-any */
/** Guided demo: every step calls the real API. Slow evidence is reused from persisted runs and labelled with its
 *  recording time and freshness; nothing is simulated. */
const FAULTY = { python: "faulty_migration_whlbill.py", java: "FaultyMigrationWhlbill.java" } as const;
const DEFECT_INPUT = { "IN-CUST-TYPE": "S", "IN-QTY": "100", "IN-UNIT-PRICE": "100.00", "IN-TAX-FLAG": "N", "IN-FREIGHT-FLAG": "N" };

function Step({ n, title, done, children }: { n: number; title: string; done?: boolean; children: ReactNode }) {
  return <li className="border-t border-[var(--rp-border)] px-4 py-3 first:border-t-0" data-testid={`demo-step-${n}`}>
    <div className="mb-1.5 flex items-center gap-2">
      <span className={cx("flex h-5 w-5 items-center justify-center rounded-full border text-[10px] font-semibold",
        done ? "border-transparent bg-[var(--rp-accent)] text-white" : "border-[var(--rp-border-strong)] text-[var(--rp-muted)]")}>{done ? "✓" : n}</span>
      <span className="text-[13px] font-medium">{title}</span></div>
    <div className="space-y-2 pl-7 text-xs text-[var(--rp-fg-2)]">{children}</div></li>;
}

export default function DemoGuide({ onClose }: { onClose: () => void }) {
  const { project: p, loadDemo, run, go, target, setTarget, watchJobs } = useApp();
  const wholesale = p?.name.startsWith("Wholesale billing demo") ?? false;
  const fid = p?.files.find((f) => f.language === "cobol")?.id;
  const faulty = p?.files.find((f) => f.path.endsWith(FAULTY[target]));
  const cand = faulty ? `file:${faulty.id}` : null;
  const [rules, setRules] = useState<Rule[]>([]);
  const [runs, setRuns] = useState<any[]>([]);
  const [repairs, setRepairs] = useState<any[]>([]);
  const [live, setLive] = useState<any>(null);
  const [job, setJob] = useState<any>(null);

  const reload = () => {
    if (!p || !wholesale) return;
    api.get<Rule[]>(`/api/projects/${p.id}/rules`).then(setRules).catch(() => setRules([]));
    api.get<any[]>(`/api/projects/${p.id}/runs`).then(setRuns).catch(() => setRuns([]));
    api.get<any[]>(`/api/projects/${p.id}/repairs`).then(setRepairs).catch(() => setRepairs([]));
  };
  useEffect(() => { setLive(null); setJob(null); reload(); }, [p?.id, target]);

  // Poll only the one job this guide started, and only while it is active.
  useEffect(() => {
    if (!job || !["queued", "running"].includes(job.status)) return;
    const t = setTimeout(() => api.get<any>(`/api/jobs/${job.id}`).then((j) => { setJob(j); if (!["queued", "running"].includes(j.status)) { reload(); watchJobs(); } }), 1500);
    return () => clearTimeout(t);
  }, [job]);

  const label = faulty ? `file:${faulty.path}` : "";
  const recorded = runs.find((r) => (r.kind === "differential" || r.kind === "hunt") && r.candidate === label);
  const qtyRules = rules.filter((r) => /IN-QTY/.test(r.condition ?? "") && /100/.test(r.condition ?? ""));
  const reps = repairs.filter((r) => r.file_id === fid && r.target === target && (r.base_candidate === cand || r.base_candidate === label));

  const runLive = () => run(async () => {
    setLive(null);
    const l = await api.get<any>(`/api/projects/${p!.id}/twin/layout?file_id=${fid}`);
    const inputs = { ...Object.fromEntries(Object.entries(l.domains).map(([k, d]: any) => [k, d.baseline])), ...DEFECT_INPUT };
    setLive(await api.post(`/api/projects/${p!.id}/twin/run`, { file_id: fid, candidate: cand, inputs }));
    reload();
  });
  const quick = () => run(async () => {
    setJob(await api.post(`/api/projects/${p!.id}/jobs`, { file_id: fid, candidate: cand, kind: "quick", sample: 150 })); watchJobs();
  });
  const propose = () => run(async () => {
    if (!(await confirmAction("Propose a repair now?", "Runs the bounded repair search with full differential re-validation in isolated workers. This typically takes 2 to 3 minutes. The proposal is NOT applied until a reviewer approves it.", { confirm: "Propose repair", danger: false }))) return;
    await api.post(`/api/projects/${p!.id}/repairs`, { file_id: fid, candidate: cand }); reload();
  });
  const total = (s: string) => s.split("\n").find((l) => l.startsWith("TOTAL"))?.trim();

  return <aside data-testid="demo-guide" className="rp-scroll w-[380px] shrink-0 overflow-y-auto border-l border-[var(--rp-border)] bg-[var(--rp-surface)]">
    <div className="sticky top-0 z-10 flex items-center justify-between border-b border-[var(--rp-border)] bg-[var(--rp-surface)] px-4 py-2.5">
      <div><div className="text-[13px] font-semibold">Guided demo</div>
        <div className="text-[11px] text-[var(--rp-muted)]">Real executions. Recorded evidence shows its timestamp.</div></div>
      <Button size="sm" variant="ghost" onClick={onClose} aria-label="Close demo guide">Close</Button></div>
    <ol>
      <Step n={1} title="Load wholesale billing" done={wholesale}>
        <p>Bundled COBOL billing program with a faulty hand migration in Python and Java. Re-opens the existing demo project so earlier evidence is reused.</p>
        <Button size="sm" variant={wholesale ? "secondary" : "primary"} data-testid="demo-load" onClick={() => run(async () => { await loadDemo("wholesale"); go("studio"); })}>
          {wholesale ? "Reload & open Studio" : "Load wholesale billing"}</Button></Step>

      {!wholesale ? <li className="px-4 py-3 text-xs text-[var(--rp-muted)]">Load the wholesale demo to continue. Secondary stories are below.</li> : <>
        <Step n={2} title="Legacy code and rules" done={rules.length > 0}>
          <p>{rules.length} rules extracted deterministically from the COBOL source.</p>
          {qtyRules.slice(0, 2).map((r) => <div key={r.rule_id} className="rounded border border-[var(--rp-border)] p-2">
            <span className="font-mono">{r.rule_id}</span> <span className="text-[var(--rp-muted)]">L{r.evidence.start_line}</span>
            <div className="mt-0.5">{r.condition_english ?? r.condition}</div></div>)}
          <div className="flex gap-2"><Button size="sm" onClick={() => go("studio")}>Legacy source in Studio</Button>
            <Button size="sm" onClick={() => go("dna", undefined, qtyRules[0]?.rule_id)}>Business DNA</Button></div></Step>

        <Step n={3} title="Choose the target" done>
          <div className="flex gap-2">{(["python", "java"] as const).map((t) =>
            <Button key={t} size="sm" data-testid={`demo-target-${t}`} variant={t === target ? "primary" : "secondary"} onClick={() => setTarget(t)}>{t === "java" ? "Java" : "Python"}</Button>)}</div>
          <p>Candidate under test: <span className="font-mono">{faulty?.path ?? "not in this project"}</span> (uploaded faulty migration).</p></Step>

        <Step n={4} title="Run the faulty migration" done={!!live && !live.match}>
          <p>Live: GnuCOBOL and the {target === "java" ? "Java" : "Python"} candidate run in separate isolated workers with quantity 100 at 100.00.</p>
          <Button size="sm" variant="primary" data-testid="demo-run" disabled={!cand} onClick={runLive}>Execute both (live)</Button>
          {live && <div data-testid="demo-live-result" className="rounded border border-[var(--rp-border)] p-2 font-mono">
            <div>COBOL&nbsp;&nbsp;&nbsp;&nbsp;{total(live.original.stdout) ?? "(no TOTAL)"}</div>
            <div>candidate {total(live.candidate.stdout) ?? "(no TOTAL)"}</div>
            <div className="mt-1">{live.match ? <Badge tone="ok">identical</Badge> : <Badge tone="bad">MISMATCH {live.diffs.map((d: any) => d.key).join(", ")}</Badge>}
              <span className="ml-2 font-sans text-[var(--rp-muted)]">run #{live.run_id}, just now</span></div></div>}
          <div className="rounded border border-[var(--rp-border)] p-2">
            <div className="mb-1 font-medium">Systematic evidence</div>
            {recorded ? <div data-testid="demo-recorded">Recorded {recorded.kind} #{recorded.id}, {ago(recorded.created_at)}: {recorded.summary.mismatches ?? recorded.summary.outcomes?.["behavioral-mismatch"]} mismatches in {recorded.summary.cases} cases{" "}
              {recorded.stale ? <Evidence state="stale" /> : <Badge tone="info">recorded, current</Badge>}</div>
              : <div className="text-[var(--rp-muted)]">No differential or hunt recorded for this candidate yet.</div>}
            <div className="mt-2 flex flex-wrap gap-2">
              <Button size="sm" data-testid="demo-quick" disabled={!cand || (job && ["queued", "running"].includes(job.status))} onClick={quick}>Quick investigation (sampled)</Button>
              <Button size="sm" variant="ghost" onClick={() => go("lab", "vl-hunt")}>Full bug hunt in the Lab</Button></div>
            {job && <div className="mt-2" data-testid="demo-job">Job #{job.id}: {job.status} {Math.round((job.progress ?? 0) * 100)}% {job.message}
              {job.status === "succeeded" && job.result && <div className="mt-1">{job.result.differential.mismatches} mismatches in {job.result.differential.cases} sampled cases. Sampled: not complete verification.</div>}</div>}</div></Step>

        <Step n={5} title="Review and approve the repair" done={reps.some((r) => r.status === "accepted")}>
          {reps.length === 0 ? <><p>No repair proposed for this candidate yet.</p>
            <Button size="sm" data-testid="demo-propose" onClick={propose}>Propose repair (about 2 to 3 min)</Button></>
            : reps.slice(0, 2).map((r) => <div key={r.id} className="rounded border border-[var(--rp-border)] p-2">
              <div>Repair #{r.id} · {r.method} · <Badge tone={r.status === "accepted" ? "ok" : r.status === "rejected" ? "bad" : "warn"}>{r.status}</Badge> · recorded {ago(r.created_at)}</div>
              <pre className="code mt-1 max-h-24 overflow-auto whitespace-pre-wrap text-[11px]">{(r.patch ?? "").split("\n").filter((l: string) => /^[+-][^+-]/.test(l)).slice(0, 4).join("\n")}</pre></div>)}
          <Button size="sm" variant="primary" onClick={() => go("lab", "vl-repair")}>Review evidence & decide in the Lab</Button>
          <p className="text-[var(--rp-muted)]">Approval uses a typed name and role (local demo identity), not authenticated authorisation.</p></Step>

        <Step n={6} title="Evidence and Proof Passport">
          <p>The passport bundles recorded evidence for one exact candidate and lists unresolved risks. It is not a safety certificate.</p>
          <div className="flex flex-wrap gap-2"><Button size="sm" variant="primary" onClick={() => go("passport")}>Open Proof Passport</Button>
            <Button size="sm" onClick={() => go("guardian")}>Release gates</Button><Button size="sm" variant="ghost" onClick={() => go("runs")}>Evidence log</Button></div></Step>
      </>}

      <Step n={7} title="Secondary stories">
        <div className="rounded border border-[var(--rp-border)] p-2">
          <div className="font-medium">Adaptive mutation testing</div>
          <p className="mt-0.5">Surviving mutants near the 500.00 freight threshold, then generated probes that kill them.</p>
          <div className="mt-1.5 flex gap-2"><Button size="sm" disabled={!wholesale} onClick={() => go("lab", "vl-mutation")}>Mutation</Button>
            <Button size="sm" disabled={!wholesale} onClick={() => go("adaptive")}>Adaptive tests</Button></div></div>
        <div className="rounded border border-[var(--rp-border)] p-2">
          <div className="font-medium">Inherited payroll defect</div>
          <p className="mt-0.5">The legacy program itself violates the approved policy; the migration faithfully copies it.</p>
          <Button className="mt-1.5" size="sm" data-testid="demo-payroll" onClick={() => run(async () => { await loadDemo("payroll"); go("lab", "vl-policy"); })}>Load payroll & investigate</Button></div>
        <Notice tone="neutral">Business totals (Time Machine, Financial Impact) separate observed discrepancies from hypothetical projections.</Notice>
      </Step>
    </ol>
  </aside>;
}
