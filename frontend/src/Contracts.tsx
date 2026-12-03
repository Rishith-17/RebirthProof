/* Business regression contracts: export only human-approved rules with actual GnuCOBOL expected outputs. */
import { useEffect, useState } from "react";
import { api, Project } from "./api";
import { ago, Badge, Button, Notice, Panel } from "./ui";

/* eslint-disable @typescript-eslint/no-explicit-any */
export default function Contracts({ p, run }: { p: Project; run: (fn: () => Promise<void>) => Promise<void> }) {
  const cob = p.files.find((f) => f.language === "cobol");
  const cands = p.files.filter((f) => f.language === "python" || f.language === "java");
  const [list, setList] = useState<any[]>([]);
  const [cand, setCand] = useState<string>(cands[0] ? `file:${cands[0].id}` : "");
  const [last, setLast] = useState<any>(null);
  const load = () => api.get<any[]>(`/api/projects/${p.id}/contracts`).then(setList).catch(() => setList([]));
  useEffect(() => { load(); }, [p.id]);
  if (!cob) return null;
  return <div className="mt-4"><Panel title="Business regression contracts" subtitle="Executable contracts built only from rules a human approved above. Expected outputs are the actual GnuCOBOL outputs at export time.">
    <div className="flex flex-wrap items-center gap-2">
      <select aria-label="Check a candidate at export" className="h-8 rounded border px-2 text-xs" value={cand} onChange={(e) => setCand(e.target.value)}>
        <option value="">No candidate check</option>{cands.map((f) => <option key={f.id} value={`file:${f.id}`}>{f.path}</option>)}<option value="generated:python">Generated Python</option></select>
      <Button variant="primary" data-testid="contract-export" onClick={() => run(async () => { setLast(await api.post(`/api/projects/${p.id}/contracts`, { file_id: cob.id, candidate: cand || null })); load(); })}>Export contract</Button>
      <span className="text-xs text-[var(--rp-muted)]">Verify anywhere: <code>python scripts/verify_contract.py contract.json --candidate &lt;file&gt;</code> (see docs/CONTRACTS.md for CI)</span></div>
    {last && <div className="mt-3 text-[13px]" data-testid="contract-result">Contract <span className="font-mono">{last.contract.integrity.content_sha256.slice(0, 12)}…</span>: {last.contract.approved_rules.length} approved rule(s), {last.contract.cases.length} cases.
      {last.contract.candidate_at_export && <> Candidate at export: <Badge tone={last.contract.candidate_at_export.failing.length ? "bad" : "ok"}>{last.contract.candidate_at_export.passed}/{last.contract.candidate_at_export.cases} passed</Badge></>}</div>}
    {list.length > 0 && <table className="mt-3 w-full text-xs"><tbody>{list.map((c) => <tr key={c.id} className="border-t">
      <td className="font-mono">{c.name}</td><td>{c.meta.rules?.join(", ")}</td><td>{c.meta.cases} cases</td><td>{ago(c.created_at)}</td>
      <td>{c.stale ? <Badge tone="warn">stale: source changed</Badge> : <a className="text-[var(--rp-accent-text)] hover:underline" href={`/api/projects/${p.id}/contracts/${c.id}/download`}>download</a>}</td></tr>)}</tbody></table>}
    <div className="mt-3"><Notice tone="neutral">Approved rules record that the legacy behaviour of that rule is intended. They are not business policies; independent policies are checked by the policy engine.</Notice></div>
  </Panel></div>;
}
