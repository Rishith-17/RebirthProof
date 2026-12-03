/* Lazarus Intelligence: the AI-first investigation workspace. Everything shown comes from the investigation record:
   model text is labelled as model output, tool events are real service calls, and finding states come only from the
   deterministic Evidence Court. */
import { lazy, Suspense, useEffect, useState } from "react";
import { api } from "./api";
import { useApp } from "./App";
import { hashFor } from "./routes";
import { ago, Badge, Button, confirmAction, cx, DiffTable, Empty, Evidence, Icon, Notice, PageHeader, Panel, Skeleton, Tabs } from "./ui";

/* eslint-disable @typescript-eslint/no-explicit-any */
const RootCause = lazy(() => import("./RootCause"));
const DEFAULT_OBJECTIVE = "Investigate this application, discover hidden business risks, modernize it, propose repairs for confirmed defects and determine whether it is ready for release.";
const ACTOR_TONE: Record<string, "accent" | "info" | "ok" | "warn" | "neutral" | "bad"> = { chief: "accent", "evidence-court": "ok", system: "neutral" };
const LIVE = ["queued", "running"];

export default function Intelligence() {
  const { project: p, run, go } = useApp();
  const [status, setStatus] = useState<any>(null);
  const [list, setList] = useState<any[] | null>(null);
  const [sel, setSel] = useState<number | null>(null);
  const [inv, setInv] = useState<any>(null);
  const [objective, setObjective] = useState(DEFAULT_OBJECTIVE);
  const [mode, setMode] = useState<"quick" | "deep">("quick");
  const [answer, setAnswer] = useState("");
  const load = () => api.get<any[]>(`/api/projects/${p!.id}/lazarus`).then((l) => { setList(l); if (sel === null && l[0]) setSel(l[0].id); }).catch(() => setList([]));
  useEffect(() => { api.get("/api/lazarus/status").then(setStatus).catch(() => setStatus({ enabled: false })); load(); }, [p!.id]);
  useEffect(() => { if (sel !== null) api.get(`/api/projects/${p!.id}/lazarus/${sel}`).then(setInv); else setInv(null); }, [sel]);
  useEffect(() => { // poll only while this investigation is active
    if (!inv || !LIVE.includes(inv.status)) return;
    const t = setTimeout(() => api.get<any>(`/api/projects/${p!.id}/lazarus/${inv.id}`).then((x) => { setInv(x); if (!LIVE.includes(x.status)) load(); }), 2500);
    return () => clearTimeout(t);
  }, [inv]);
  const start = () => run(async () => { const x = await api.post<any>(`/api/projects/${p!.id}/lazarus`, { objective, mode }); setSel(x.id); setInv(x); load(); });
  const cancel = () => run(async () => {
    if (!(await confirmAction("Cancel this investigation?", "Running experiments are stopped. Findings already validated by the Evidence Court are kept.", { confirm: "Cancel investigation" }))) return;
    setInv(await api.post(`/api/projects/${p!.id}/lazarus/${inv.id}/cancel`)); load();
  });
  const resume = () => run(async () => { const x = await api.post<any>(`/api/projects/${p!.id}/lazarus/${inv.id}/answer`, { answer }); setAnswer(""); setSel(x.id); setInv(x); load(); });

  return <div className="rp-intel">
    <PageHeader title="Lazarus Intelligence" description="Give one objective. A live model plans the investigation, chooses real tools (GnuCOBOL, Python and Java executions, Z3, mutation, policy engine) and proposes findings. Only the deterministic Evidence Court can mark a finding confirmed."
      actions={status && <span className="text-xs text-[var(--rp-muted)]" data-testid="lz-model">{status.enabled ? <>Live model <span className="font-mono text-[var(--rp-fg)]">{status.model_id}</span> · {status.region}</> : "Model not configured"}</span>} />
    {status && !status.enabled && <div className="mb-3"><Notice tone="warn"><b>Lazarus Intelligence is off.</b> {status.public_demo ? "It is disabled in the public demo." : <>Set <code>RP_LAZARUS_MODEL_ID</code> (for example <code>deepseek.v3.2</code>), <code>RP_LAZARUS_REGION</code> and valid AWS credentials on the server, then restart. The manual workspaces keep working without it.</>}</Notice></div>}

    <div className="grid grid-cols-1 gap-4 xl:grid-cols-[300px_minmax(0,1fr)]">
      <aside className="space-y-3">
        <div className="rounded-lg border border-[var(--rp-border)] bg-[var(--rp-surface)] p-3">
          <label className="text-[11px] font-semibold uppercase tracking-[0.12em] text-[var(--rp-muted)]" htmlFor="lz-objective">Objective</label>
          <textarea id="lz-objective" data-testid="lz-objective" className="mt-1 h-28 w-full rounded border px-2 py-1.5 text-[13px]" value={objective} onChange={(e) => setObjective(e.target.value)} />
          <div className="mt-2 flex items-center justify-between gap-2">
            <Tabs value={mode} options={["quick", "deep"] as const} onChange={(m) => setMode(m)} />
            <Button variant="primary" data-testid="lz-start" disabled={!status?.enabled || objective.trim().length < 3} onClick={start}><Icon name="play" size={13} />Investigate</Button></div>
          <p className="mt-2 text-[11px] leading-snug text-[var(--rp-muted)]">Quick: smaller budgets, no court challenge. Deep: larger budgets; an Independent Auditor challenges consequential findings and the court re-executes them. Context: {p!.files.map((f) => f.path).join(", ")}.</p>
        </div>
        <div className="rounded-lg border border-[var(--rp-border)] bg-[var(--rp-surface)] p-2">
          <div className="px-1 pb-1 text-[11px] font-semibold uppercase tracking-[0.12em] text-[var(--rp-muted)]">Investigations</div>
          {list === null ? <Skeleton lines={3} /> : list.length === 0 ? <div className="px-1 py-2 text-xs text-[var(--rp-muted)]">None yet for this project.</div>
            : list.map((x) => <button key={x.id} onClick={() => setSel(x.id)} className={cx("rp-invitem mb-1 block w-full rounded-md border px-2 py-1.5 text-left", sel === x.id && "is-on")}>
              <div className="flex items-center gap-2 text-[12.5px]"><span className="font-mono text-[var(--rp-accent-text)]">#{x.id}</span><Badge tone={statusTone(x.status)}>{x.status}</Badge>
                <span className="ml-auto text-[11px] text-[var(--rp-muted)]">{ago(x.created_at)}</span></div>
              <div className="mt-0.5 truncate text-[11.5px] text-[var(--rp-fg-2)]">{x.objective}</div></button>)}
        </div>
      </aside>

      <section className="min-w-0 space-y-3" data-testid="lz-investigation">
        {!inv ? <Empty title="No investigation selected">Start one with an objective. Every tool event, hypothesis and finding will appear here as it happens.</Empty> : <>
          <div className="rounded-lg border border-[var(--rp-border)] bg-[var(--rp-surface)] p-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className="rp-display text-[15px] font-semibold">Investigation #{inv.id}</span><Badge tone={statusTone(inv.status)}>{inv.status}</Badge>
              <span className="text-xs text-[var(--rp-muted)]">{inv.mode} · {inv.model_id} · est. ${inv.cost_usd ?? "n/a"}</span>
              <span className="flex-1" />
              {LIVE.includes(inv.status) && <Button size="sm" variant="danger" onClick={cancel} data-testid="lz-cancel">Cancel</Button>}
              {!LIVE.includes(inv.status) && <a className="rp-linkbtn" href={`/api/projects/${p!.id}/lazarus/${inv.id}/dossier`} data-testid="lz-dossier">Download dossier</a>}</div>
            <div className="mt-1 text-[13px] text-[var(--rp-fg-2)]">{inv.objective}</div>
            <Budgets inv={inv} />
          </div>

          {inv.status === "awaiting-clarification" && <div className="rounded-lg border border-[var(--rp-amber-text)] bg-[var(--rp-amber-tint)] p-3" data-testid="lz-clarify">
            <div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-[var(--rp-amber-text)]">The investigation needs a business decision</div>
            <div className="mt-1 text-[14px]">{inv.question}</div>
            <textarea className="mt-2 h-16 w-full rounded border px-2 py-1 text-[13px]" aria-label="Your answer" value={answer} onChange={(e) => setAnswer(e.target.value)} />
            <Button className="mt-2" variant="primary" disabled={!answer.trim()} onClick={resume}>Answer and resume</Button></div>}

          {inv.question && inv.status !== "awaiting-clarification" && <div className="rounded-lg border border-[var(--rp-border)] bg-[var(--rp-surface)] p-3 text-[13px]" data-testid="lz-clarified">
            <div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-[var(--rp-muted)]">Clarification asked by the agent</div>
            <div className="mt-1">{inv.question}</div>
            {list?.some((x) => x.parent_id === inv.id) && <button className="mt-1 text-xs text-[var(--rp-accent-text)] hover:underline" onClick={() => setSel(list!.find((x) => x.parent_id === inv.id)!.id)}>
              Answered; continued in investigation #{list!.find((x) => x.parent_id === inv.id)!.id}</button>}</div>}
          {inv.answer && <div className="rounded-lg border border-[var(--rp-border)] bg-[var(--rp-surface)] p-3 text-[13px]"><span className="text-[11px] font-semibold uppercase tracking-[0.12em] text-[var(--rp-muted)]">Resumed with the user's answer · </span>{inv.answer}</div>}

          <div className="grid grid-cols-1 gap-3 2xl:grid-cols-[minmax(0,1fr)_380px]">
            <Panel title="Findings" subtitle="State set by the Evidence Court from real artifacts. Model agreement is never evidence." dense>
              {inv.findings.length === 0 ? <div className="p-2 text-xs text-[var(--rp-muted)]">{LIVE.includes(inv.status) ? "No findings reported yet." : "No findings were reported."}</div>
                : <div className="space-y-2" data-testid="lz-findings">{inv.findings.map((f: any) => <Finding key={f.id} f={f} go={go} canChallenge={!!status?.enabled && !LIVE.includes(inv.status)}
                  onChallenge={() => run(async () => { const x = await api.post<any>(`/api/projects/${p!.id}/lazarus/${inv.id}/findings/${f.id}/challenge`); setSel(x.id); setInv(x); load(); })} />)}</div>}
            </Panel>
            <Panel title="Hypotheses" subtitle="Recorded by the agents before experiments" dense>
              {inv.hypotheses.length === 0 ? <div className="p-2 text-xs text-[var(--rp-muted)]">None recorded.</div>
                : <ol className="rp-trail space-y-1.5 p-1">{inv.hypotheses.map((h: any) => <li key={h.id} data-tone={h.status === "confirmed" ? "bad" : h.status === "rejected" ? "ok" : "warn"} className="text-[12.5px]">
                  <span className="font-mono">H{h.id}</span> <Badge tone={h.status === "confirmed" ? "bad" : h.status === "rejected" ? "ok" : "neutral"}>{h.status}</Badge> {h.statement}
                  <div className="text-[11.5px] text-[var(--rp-muted)]">{h.note || h.experiment}{h.evidence.length > 0 && ` · ${h.evidence.join(", ")}`} · {h.actor}</div></li>)}</ol>}
            </Panel>
          </div>

          {inv.findings.some((f: any) => f.classification === "execution-confirmed" || f.classification === "formally-established") &&
            <Panel title="Root cause" subtitle="Confirmed causal links from court-validated evidence; static impact shown separately as potential."><Suspense fallback={<Skeleton lines={4} />}><RootCause pid={p!.id} iid={inv.id} /></Suspense></Panel>}

          <Panel title="Activity" subtitle="Real tool calls, delegations, court decisions and the model's own text (labelled)" dense>
            <ol className="rp-scroll max-h-[520px] space-y-1 overflow-y-auto p-1" data-testid="lz-events">{inv.events.map((e: any) => <li key={e.id} className={cx("rp-lzevent rounded px-2 py-1 text-[12.5px]", `is-${e.kind}`)}>
              <span className="mr-2 font-mono text-[10.5px] text-[var(--rp-faint)]">{new Date(e.at * 1000).toLocaleTimeString()}</span>
              <Badge tone={ACTOR_TONE[e.actor] ?? "info"}>{e.actor}</Badge> <span className="text-[11px] uppercase tracking-[0.08em] text-[var(--rp-muted)]">{e.kind === "model" ? "model output" : e.kind}</span>{" "}
              <span className={cx(e.kind === "model" ? "italic text-[var(--rp-fg-2)]" : "text-[var(--rp-fg)]")}>{e.summary}</span>
              {e.payload?.evidence_ids?.length > 0 && <span className="ml-1 font-mono text-[11px] text-[var(--rp-accent-text)]">{e.payload.evidence_ids.join(" ")}</span>}
              {e.payload?.reused && <Badge tone="info">reused fresh evidence</Badge>}</li>)}</ol>
          </Panel>

          {inv.summary && <Panel title="Agent summary" subtitle="Model output, not evidence. Rely on the court-classified findings above."><div className="whitespace-pre-wrap text-[13px] text-[var(--rp-fg-2)]">{inv.summary}</div></Panel>}
        </>}
      </section>
    </div>
  </div>;
}

function statusTone(s: string) { return s === "completed" ? "ok" : s === "failed" ? "bad" : s === "awaiting-clarification" || s === "budget-exhausted" ? "warn" : "info"; }

function Budgets({ inv }: { inv: any }) {
  const u = inv.usage ?? {}, b = inv.budget ?? {};
  const items: [string, number | undefined, number | undefined][] = [["model calls", u.model_calls, b.model_calls], ["tool calls", u.tool_calls, b.tool_calls], ["tokens", u.tokens, b.tokens],
    ["expensive runs", u.expensive, b.expensive], ["repairs", u.repairs, b.repairs], ["specialists", u.specialists, b.specialists], ["seconds", u.elapsed_s, b.seconds]];
  return <div className="mt-3 grid grid-cols-2 gap-2 md:grid-cols-4 2xl:grid-cols-7" data-testid="lz-budgets">{items.map(([l, v, m]) =>
    <div key={l} className="rounded border border-[var(--rp-border)] bg-[var(--rp-sunken)] px-2 py-1">
      <div className="text-[10px] uppercase tracking-[0.1em] text-[var(--rp-muted)]">{l}</div>
      <div className="font-mono text-[12.5px]">{v ?? 0}<span className="text-[var(--rp-faint)]"> / {m ?? "—"}</span></div>
      <div className="mt-1 h-1 rounded bg-[var(--rp-subtle)]"><div className="h-1 rounded bg-[var(--rp-accent)]" style={{ width: `${Math.min(100, ((v ?? 0) / (m || 1)) * 100)}%` }} /></div></div>)}</div>;
}

function Finding({ f, go, canChallenge, onChallenge }: { f: any; go: (id: any, a?: string, q?: string) => void; canChallenge: boolean; onChallenge: () => void }) {
  const p = f.payload, c = f.court;
  const diffs = Object.entries(c.differences ?? {}).map(([key, v]: any) => ({ key, original: v.original, candidate: v.candidate }));
  return <details className={cx("rp-finding rounded-lg border px-3 py-2", `is-${f.classification}`)} open={f.classification === "execution-confirmed"} data-testid={`lz-finding-${f.id}`}>
    <summary className="flex cursor-pointer flex-wrap items-center gap-2">
      <span className="font-mono text-[12px] text-[var(--rp-faint)]">F{f.id}</span><Evidence state={f.classification} />
      {p.severity && <Badge tone={p.severity === "critical" || p.severity === "high" ? "bad" : "warn"}>{p.severity}</Badge>}
      <span className="text-[13.5px] font-semibold">{p.title}</span>{f.challenge && <Badge tone="info">challenged</Badge>}
      {f.challenge?.outcome && <Badge tone={f.challenge.outcome === "confirmed" ? "bad" : f.challenge.outcome === "overturned" ? "ok" : "warn"}>challenge: {f.challenge.outcome}</Badge>}
      {(f.challenge?.history ?? []).map((h: any, i: number) => <Badge key={i} tone={h.outcome === "confirmed" ? "bad" : h.outcome === "overturned" ? "ok" : "warn"}>challenge #{h.challenge_investigation}: {h.outcome}</Badge>)}
      {canChallenge && ["execution-confirmed", "formally-established"].includes(f.classification) && !p.challenged_finding &&
        <button className="rp-chip ml-auto text-[11.5px]" data-testid={`lz-challenge-${f.id}`} onClick={(e) => { e.preventDefault(); onChallenge(); }}>Challenge finding</button>}</summary>
    <div className="mt-2 space-y-2 text-[12.5px]">
      <div className="grid grid-cols-1 gap-x-4 gap-y-1 md:grid-cols-2">
        <div><span className="text-[var(--rp-muted)]">Rule </span>{p.business_rule ? <a className="font-mono text-[var(--rp-accent-text)] hover:underline" href={hashFor("dna", undefined, p.business_rule)}>{p.business_rule}</a> : "—"}
          <span className="text-[var(--rp-muted)]"> · COBOL line </span>{p.cobol_line ?? "—"}</div>
        <div><span className="text-[var(--rp-muted)]">Candidate </span><span className="font-mono">{p.candidate ?? "—"}</span><span className="text-[var(--rp-muted)]"> line </span>{p.candidate_line ?? "—"}</div>
        <div className="md:col-span-2"><span className="text-[var(--rp-muted)]">Root cause </span>{p.root_cause ?? "—"}</div>
        <div className="md:col-span-2"><span className="text-[var(--rp-muted)]">Business consequence </span>{p.business_consequence ?? "—"}</div>
        <div className="md:col-span-2"><span className="text-[var(--rp-muted)]">Proposed solution </span>{p.proposed_solution ?? "—"}</div>
        <div className="md:col-span-2"><span className="text-[var(--rp-muted)]">Remaining uncertainty </span>{p.uncertainty ?? "—"}</div></div>
      {diffs.length > 0 && <div><div className="text-[11px] font-semibold uppercase tracking-[0.1em] text-[var(--rp-muted)]">Observed in real executions (differences computed by the court)</div><DiffTable diffs={diffs} /></div>}
      {c.policy_classification && <div><span className="text-[var(--rp-muted)]">Policy engine: </span><b>{c.policy_classification}</b></div>}
      <div className="flex flex-wrap gap-x-3 gap-y-1">{(c.checks ?? []).map((k: any, i: number) => <span key={i} className={k.ok ? "text-[var(--rp-green-text)]" : "text-[var(--rp-red-text)]"} title={k.detail}>{k.ok ? "✔" : "✘"} {k.check}</span>)}</div>
      {(p.evidence_run_ids ?? []).length > 0 && <div className="flex flex-wrap gap-2">{p.evidence_run_ids.map((r: number) => <button key={r} className="rp-chip text-[11.5px]" onClick={() => go("runs")}>run:{r}</button>)}
        <button className="rp-chip text-[11.5px]" onClick={() => go("lab", "vl-hunt")}>Open in Verification Lab</button>{p.claim_type === "policy-violation" && <button className="rp-chip text-[11.5px]" onClick={() => go("lab", "vl-policy")}>Policy investigation</button>}</div>}
      {f.challenge && <details className="rounded border border-[var(--rp-border)] p-2"><summary className="cursor-pointer text-[12px] text-[var(--rp-muted)]">Independent Auditor challenge (model output)</summary>
        <div className="mt-1 whitespace-pre-wrap text-[12px] text-[var(--rp-fg-2)]">{f.challenge.auditor}</div></details>}
    </div></details>;
}
