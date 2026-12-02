import { ReactNode, useEffect, useState } from "react";
import { api } from "./api";
import { useApp } from "./App";
import { ago, Badge, Button, Empty, Evidence, Notice, PageHeader, Panel, Skeleton, Stat } from "./ui";

/* eslint-disable @typescript-eslint/no-explicit-any */
type Opt = { value: string; label: string };

function Chapter({ n, title, subtitle, children, open }: { n: number; title: ReactNode; subtitle?: ReactNode; children: ReactNode; open?: boolean }) {
  return <details className="rp-chapter rounded-lg border border-[var(--rp-border)] bg-[var(--rp-surface)]" open={open ?? n <= 2}>
    <summary className="flex cursor-pointer items-baseline gap-3 px-4 py-3"><span className="font-mono text-[11px] text-[var(--rp-gold)]">{["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII"][n - 1] ?? n}</span>
      <span className="rp-display text-[14px] font-semibold text-[var(--rp-fg)]">{title}</span>{subtitle && <span className="truncate text-xs text-[var(--rp-muted)]">{subtitle}</span>}</summary>
    <div className="border-t border-[var(--rp-border)] px-4 py-3">{children}</div></details>;
}

const KV = ({ k, v }: { k: string; v: ReactNode }) => <div className="grid grid-cols-[180px_1fr] gap-2 border-t border-[var(--rp-border)] py-1 text-xs first:border-t-0">
  <span className="text-[var(--rp-muted)]">{k}</span><span className="min-w-0 break-all font-mono">{v ?? <span className="text-[var(--rp-muted)]">not recorded</span>}</span></div>;

export default function PassportViewer() {
  const { project: p, run, target } = useApp();
  const fid = p!.files.find((f) => f.language === "cobol")!.id;
  const [opts, setOpts] = useState<Opt[] | null>(null);
  const [cand, setCand] = useState(`generated:${target}`);
  const [pp, setPp] = useState<{ passport: any; report: string } | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [building, setBuilding] = useState(false);

  useEffect(() => {
    setPp(null); setOpts(null);
    const g = <T,>(u: string) => api.get<T>(u).catch(() => [] as unknown as T);
    Promise.all([g<any[]>(`/api/projects/${p!.id}/repairs`), g<any[]>(`/api/projects/${p!.id}/releases`)]).then(([reps, rels]) => {
      const o: Opt[] = [{ value: "generated:python", label: "Generated Python" }, { value: "generated:java", label: "Generated Java" },
        ...p!.files.filter((f) => f.language === "python" || f.language === "java").map((f) => ({ value: `file:${f.id}`, label: `${f.path} (uploaded)` })),
        ...reps.filter((r) => r.file_id === fid).map((r) => ({ value: `repair:${r.id}`, label: `Repair #${r.id} (${r.target}, ${r.status})` })),
        ...rels.filter((r) => r.file_id === fid).map((r) => ({ value: `release:${r.id}`, label: `Release #${r.id} (${r.kind}${r.active ? ", active" : ""})` }))];
      setOpts(o);
      if (!o.some((x) => x.value === cand)) setCand(o[0].value);
    });
  }, [p!.id]);

  const build = () => run(async () => {
    setErr(null); setBuilding(true);
    try { setPp(await api.post(`/api/projects/${p!.id}/passport`, { file_id: fid, candidate: cand })); }
    catch (e) { setErr(String((e as Error).message)); throw e; }
    finally { setBuilding(false); }
  });
  const P = pp?.passport;
  const id = P?.integrity?.passport_id;

  return <>
    <PageHeader title="Proof Passport" description="A hash-sealed bundle of the evidence recorded for one exact candidate. It records what was measured and what is unresolved. It is not a safety certificate."
      actions={<>
        <select data-testid="passport-candidate" className="h-8 rounded border px-2 text-xs" value={cand} onChange={(e) => { setCand(e.target.value); setPp(null); }} disabled={!opts}>
          {(opts ?? []).map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}</select>
        <Button variant="primary" onClick={build} disabled={!opts || building} data-testid="build-passport">{building ? "Building…" : "Build passport"}</Button></>} />

    {err && <div className="mb-3"><Notice tone="bad">{err}</Notice></div>}
    {building && !P && <Panel><Skeleton lines={6} /></Panel>}
    {!P && !building && <Empty title="No passport built in this view">
      Choose a candidate and build. The passport only includes evidence already recorded for that exact candidate hash; missing evidence is listed as a risk, never filled in.</Empty>}

    {P && <div className="rp-dossier space-y-3" data-testid="passport-view">
      <section className="rp-cover relative overflow-hidden rounded-xl border" aria-label="Passport cover">
        <div className="grid grid-cols-1 gap-6 p-6 lg:grid-cols-[minmax(0,1fr)_300px]">
          <div>
            <div className="text-[10px] font-semibold uppercase tracking-[0.28em] text-[var(--rp-gold)]">RebirthProof · Proof Passport · #{id}</div>
            <h2 className="rp-display mt-3 text-[30px] font-semibold leading-tight tracking-[-0.02em] text-[var(--rp-fg)]">{P.subject.program_id}</h2>
            <div className="mt-1 text-[14px] text-[var(--rp-fg-2)]">{P.subject.cobol_file} → <span className="font-mono">{P.subject.candidate}</span> ({P.subject.target})</div>
            <dl className="mt-5 grid grid-cols-[120px_1fr] gap-x-3 gap-y-1.5 text-xs">
              <dt className="text-[var(--rp-muted)]">content sha256</dt><dd className="break-all font-mono text-[var(--rp-fg)]">{P.integrity.content_sha256}</dd>
              <dt className="text-[var(--rp-muted)]">original sha256</dt><dd className="break-all font-mono">{P.artifacts.original.sha256}</dd>
              <dt className="text-[var(--rp-muted)]">candidate sha256</dt><dd className="break-all font-mono">{P.artifacts.candidate.sha256}</dd>
              <dt className="text-[var(--rp-muted)]">format</dt><dd>passport v{P.passport_version} · {P.integrity.method}</dd></dl>
            <div className="mt-5 flex flex-wrap gap-2">
              <a data-testid="download-json" className="rp-linkbtn" href={`/api/projects/${p!.id}/passport/${id}/download`}>Download JSON</a>
              <a data-testid="download-md" className="rp-linkbtn" href={`/api/projects/${p!.id}/passport/${id}/download?fmt=md`}>Download report (Markdown)</a></div>
          </div>
          <div className="rp-stamp flex flex-col justify-between rounded-lg border p-4">
            <div><div className="text-[10px] font-semibold uppercase tracking-[0.2em] text-[var(--rp-amber-text)]">Read before relying on it</div>
              <p className="mt-2 text-[12.5px] leading-relaxed text-[var(--rp-fg-2)]"><b>Disclaimer.</b> {P.disclaimer}</p></div>
            <div className="mt-3 text-[11px] text-[var(--rp-muted)]">A hash proves the bundle was not altered after export. It says nothing about correctness.</div></div>
        </div>
        <div className="grid grid-cols-2 border-t md:grid-cols-4">
          <Stat label="Differential" value={P.differential ? `${P.differential.summary.mismatches} / ${P.differential.summary.cases}` : "none"}
            hint={P.differential ? "mismatches / cases (tested inputs only)" : P.bug_hunt ? `no differential; bug hunt #${P.bug_hunt.run_id}: ${P.bug_hunt.summary.verdict}` : "no run for this candidate"} tone={!P.differential ? "warn" : P.differential.summary.mismatches ? "bad" : "ok"} />
          <Stat label="Symbolic" value={P.symbolic?.status ?? "none"} hint={P.symbolic ? (P.symbolic.fresh ? "bounded domain, current" : "stale") : "not recorded"}
            tone={!P.symbolic ? "warn" : P.symbolic.status === "UNSAT" ? "ok" : P.symbolic.status === "SAT" ? "bad" : "warn"} />
          <Stat label="Mutants survived" value={P.mutation ? P.mutation.summary.counts.survived : "none"} hint={P.mutation ? `of ${P.mutation.summary.denominator} valid mutants (may include equivalent)` : "not recorded"}
            tone={!P.mutation ? "warn" : P.mutation.summary.counts.survived ? "warn" : "ok"} />
          <Stat label="Release gates" value={P.release_gates.ready ? "READY" : "BLOCKED"} hint={`${P.release_gates.blocking.length} blocking`} tone={P.release_gates.ready ? "ok" : "bad"} />
        </div>
      </section>

      <Chapter n={1} title="Unresolved risks" subtitle="Listed by the backend from the recorded evidence. Review all of them before relying on this candidate.">
        {P.unresolved_risks.length === 0 ? <div className="text-xs text-[var(--rp-muted)]">None listed.</div>
          : <ul className="list-disc space-y-0.5 pl-5 text-xs" data-testid="passport-risks">{P.unresolved_risks.map((r: string) => <li key={r}>{r}</li>)}</ul>}</Chapter>

      <div className="rp-chapters grid grid-cols-1 gap-3 2xl:grid-cols-2">
        <Chapter n={2} title="Subject & integrity">
          <KV k="COBOL file" v={P.subject.cobol_file} /><KV k="program" v={P.subject.program_id} /><KV k="candidate" v={P.subject.candidate} /><KV k="target" v={P.subject.target} />
          <KV k="original sha256" v={P.artifacts.original.sha256} /><KV k="candidate sha256" v={P.artifacts.candidate.sha256} />
          <KV k="content sha256" v={P.integrity.content_sha256} /><KV k="method" v={P.integrity.method} />
          <p className="mt-2 text-[11px] text-[var(--rp-muted)]">A hash proves the bundle was not altered after export. It says nothing about correctness.</p></Chapter>
        <Chapter n={3} title="Toolchain">
          <KV k="translator" v={P.toolchain.rebirthproof_translator} /><KV k="symbolic engine" v={P.toolchain.symbolic_engine} />
          <KV k="COBOL worker image" v={P.toolchain.cobol_worker_image} /><KV k="target worker image" v={P.toolchain.target_worker_image} />
          <KV k="config hash" v={P.toolchain.config_hash} /><KV k="host python" v={P.toolchain.host_python} /></Chapter>
      </div>

      <div className="rp-chapters grid grid-cols-1 gap-3 2xl:grid-cols-2">
        <Chapter n={4} title="Differential execution" subtitle="Real GnuCOBOL vs candidate on identical inputs.">
          {!P.differential ? <Evidence state="missing" /> : <>
            <KV k="run" v={`#${P.differential.run_id}`} /><KV k="verdict" v={P.differential.summary.verdict} /><KV k="seed" v={P.differential.summary.seed} />
            <KV k="case set sha256" v={P.differential.summary.case_set_sha256} />
            <KV k="freshness" v={P.freshness.differential_stale_reasons?.length ? <span><Evidence state="stale" /> {P.freshness.differential_stale_reasons.join("; ")}</span> : "current"} /></>}</Chapter>
        <Chapter n={5} title="Symbolic verification" subtitle="Bounded Z3 check over the declared input domain only.">
          {!P.symbolic ? <Evidence state="missing" /> : <>
            <KV k="status" v={P.symbolic.status} /><KV k="scope" v={typeof P.symbolic.scope === "string" ? P.symbolic.scope : JSON.stringify(P.symbolic.scope)} />
            <KV k="assumptions" v={(P.symbolic.assumptions ?? []).join("; ")} /><KV k="unsupported" v={(P.symbolic.unsupported ?? []).join("; ") || "none"} />
            <KV k="fresh" v={String(P.symbolic.fresh)} /></>}</Chapter>
      </div>

      <Chapter n={6} title="Business rules" subtitle="Per-rule evidence state. No aggregate percentage.">
        <div className="mb-2 flex flex-wrap gap-2">{Object.entries(P.business_rules.counts ?? {}).map(([s, n]) => <span key={s} className="text-xs"><Evidence state={s} /> {String(n)}</span>)}</div>
        <div className="rp-scroll max-h-64 overflow-auto"><table className="w-full text-xs"><tbody>{P.business_rules.rules.map((r: any) =>
          <tr key={r.rule_id} className="border-t border-[var(--rp-border)]"><td className="py-1 pr-2 font-mono">{r.rule_id}</td><td className="pr-2"><Evidence state={r.state} /></td>
            <td className="text-[var(--rp-fg-2)]">{r.condition}</td></tr>)}</tbody></table></div></Chapter>

      <div className="rp-chapters grid grid-cols-1 gap-3 2xl:grid-cols-2">
        <Chapter n={7} title="Repairs & approvals" subtitle="Typed-name approvals with a local demo identity. Not authenticated authorisation.">
          {P.repairs.length === 0 ? <div className="text-xs text-[var(--rp-muted)]">No repairs recorded.</div> : P.repairs.map((r: any) =>
            <KV key={r.id} k={`repair #${r.id} (${r.target})`} v={<span>{r.status} · {r.method} · {ago(r.created_at)}</span>} />)}
          {P.approvals.map((a: any) => <KV key={a.id} k={`${a.decision} · ${a.subject}`} v={`${a.approver} (${a.role}) ${ago(a.created_at)}`} />)}</Chapter>
        <Chapter n={8} title="Policy, mutation & adaptive tests">
          <KV k="policy" v={P.policy ? `${P.policy.policy_id} · ${P.policy.candidate?.findings?.length ?? 0} finding(s)` : null} />
          <KV k="mutation" v={P.mutation && Object.entries(P.mutation.summary.counts).map(([k, v]) => `${k} ${v}`).join(" · ")} />
          <KV k="adaptive tests" v={P.adaptive_tests && `${Object.entries(P.adaptive_tests.counts).map(([k, v]) => `${k} ${v}`).join(" · ")}${P.adaptive_tests.fresh ? "" : " (stale)"}`} />
          <KV k="security" v={P.security && `${Object.entries(P.security.counts).map(([k, v]) => `${k} ${v}`).join(" · ")}${P.security.fresh ? "" : " (stale)"}`} />
          <KV k="dependency graph" v={P.dependency_graph?.graph_sha256} /></Chapter>
      </div>

      <div className="rp-chapters grid grid-cols-1 gap-3 2xl:grid-cols-2">
        <Chapter n={9} title="Historical replay & data" subtitle="Observed totals only. Projections are hypothetical and excluded from the passport.">
          <KV k="replay" v={P.historical_replay && `#${P.historical_replay.replay_id} · ${P.historical_replay.summary.discrepancies ?? "?"} discrepancies${P.historical_replay.stale ? " (stale)" : ""}`} />
          <KV k="data reconciliation" v={P.data_reconciliation && `${P.data_reconciliation.status}${P.data_reconciliation.target_modified_since_migration ? " (target modified since)" : ""}`} />
          <KV k="audit chain" v={P.audit_chain && (P.audit_chain.intact ? `intact (${P.audit_chain.checked} events; tamper-evident, not tamper-proof)` : `BROKEN at event #${P.audit_chain.broken_at}`)} /></Chapter>
        <Chapter n={10} title="Release gates" subtitle={P.release_gates.note}>
          {P.release_gates.gates.map((g: any) => <div key={g.gate} className="flex items-center gap-2 border-t border-[var(--rp-border)] py-1 text-xs first:border-t-0">
            <span className="w-40 font-mono">{g.gate}</span><Evidence state={g.status} />{g.required && <Badge>required</Badge>}
            {g.waiver && <Badge tone="info">waived: not verified</Badge>}<span className="truncate text-[var(--rp-muted)]">{g.detail}</span></div>)}
          {P.releases.length > 0 && <div className="mt-2 text-xs text-[var(--rp-muted)]">Releases of this exact candidate: {P.releases.map((r: any) => `#${r.id}${r.active ? " (active)" : ""}`).join(", ")}</div>}</Chapter>
      </div>

      <Chapter n={11} title="Reproduce independently" subtitle="Anyone with the JSON can re-check hashes, and with Docker workers re-run the recorded cases.">
        <pre className="code rp-scroll overflow-auto rounded border border-[var(--rp-border)] bg-[var(--rp-code-deep)] p-3 text-[#c3cbd5]">{[P.reproduction.verify_hashes, P.reproduction.rerun_checks, P.reproduction.rerun_symbolic].join("\n")}</pre></Chapter>

      <details className="text-xs"><summary className="cursor-pointer text-[var(--rp-muted)]">Report preview (Markdown)</summary>
        <pre className="code rp-scroll mt-2 max-h-96 overflow-auto rounded border border-[var(--rp-border)] bg-[var(--rp-code-deep)] p-3 text-[#c3cbd5]">{pp!.report}</pre></details>
    </div>}
  </>;
}
