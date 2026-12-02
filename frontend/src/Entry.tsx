import { useEffect, useState } from "react";
import { useApp } from "./App";
import { Button, Cube, CubeState, Icon } from "./ui";

/** First-visit entry screen (Project Lazarus). Shown once; deep links and returning users skip it.
 *  It makes no claims beyond what the product does and shows only the live health status. */
export default function Entry({ onEnter }: { onEnter: () => void }) {
  const { loadDemo, run, go, health, busy } = useApp();
  const [cube, setCube] = useState<CubeState>("fragmented");
  useEffect(() => { const t = setTimeout(() => setCube("assembled"), 80); return () => clearTimeout(t); }, []); // one-time assembly, no loop
  const start = (kind: "wholesale" | "payroll" | "inventory", to: () => void) => run(async () => { await loadDemo(kind); onEnter(); to(); });
  return <div className="rp-entry relative flex min-h-screen flex-col overflow-hidden" data-testid="entry">
    <header className="relative z-10 flex items-center gap-3 px-10 pt-8">
      <div className="rp-logo grid h-9 w-9 place-items-center rounded-lg"><Icon name="modernize" size={20} /></div>
      <div className="leading-tight"><div className="rp-display text-[15px] font-semibold tracking-tight text-[var(--rp-fg)]">RebirthProof</div>
        <div className="text-[11px] font-semibold uppercase tracking-[0.22em] text-[var(--rp-gold)]">Project Lazarus</div></div>
      <div className="ml-auto text-xs text-[var(--rp-muted)]">{health ? (health.execution.isolated ? `Isolated GnuCOBOL workers ready${health.execution.java_worker ? " · Java worker ready" : ""}` : "Workers unavailable: bundled trusted samples only") : "Checking workers…"}</div>
    </header>
    <main className="relative z-10 mx-auto grid w-full max-w-6xl flex-1 grid-cols-1 items-center gap-10 px-10 py-10 lg:grid-cols-[1.1fr_0.9fr]">
      <section>
        <div className="mb-4 text-[11px] font-semibold uppercase tracking-[0.24em] text-[var(--rp-accent-text)]">Verified COBOL modernization</div>
        <h1 className="rp-display rp-entry-title text-[clamp(40px,5.4vw,68px)] font-semibold leading-[1.02] tracking-[-0.035em] text-[var(--rp-fg)]">Dead code.<br /><span className="text-[var(--rp-gold)]">Living business.</span></h1>
        <p className="mt-6 max-w-xl text-[16px] leading-relaxed text-[var(--rp-fg-2)]">
          RebirthProof reconstructs COBOL programs in Python or Java, then runs the original under GnuCOBOL and the reconstruction side by side on identical inputs.
          Every finding is a recorded execution you can inspect, repair and reproduce.</p>
        <div className="mt-8 flex flex-wrap items-center gap-3">
          <Button variant="primary" className="rp-cta" data-testid="entry-begin" disabled={busy} onClick={() => start("wholesale", () => go("studio"))}>
            <Icon name="play" size={14} />{busy ? "Loading wholesale billing…" : "Begin Resurrection"}</Button>
          <Button className="rp-cta" data-testid="entry-explore" onClick={() => { onEnter(); go("command"); }}>Explore Workspace</Button>
        </div>
        <div className="mt-8 grid max-w-xl grid-cols-1 gap-2 sm:grid-cols-2">
          <button className="rp-entry-demo" disabled={busy} onClick={() => start("payroll", () => go("lab", "vl-policy"))}>
            <span className="text-[13px] font-semibold text-[var(--rp-fg)]">Payroll policy case</span>
            <span className="text-xs text-[var(--rp-muted)]">A legacy defect a faithful migration inherits</span></button>
          <button className="rp-entry-demo" disabled={busy} onClick={() => start("inventory", () => go("inventory"))}>
            <span className="text-[13px] font-semibold text-[var(--rp-fg)]">Inventory control case</span>
            <span className="text-xs text-[var(--rp-muted)]">Stateful reorder boundary and data reconciliation</span></button>
        </div>
      </section>
      <section className="flex flex-col items-center">
        <Cube state={cube} size={150} label="RebirthProof reconstruction cube" />
        <ol className="mt-8 grid w-full max-w-md grid-cols-3 gap-3 text-center">
          {[["Examine", "Parse COBOL, recover the business rules"], ["Reconstruct", "Deterministic Python or Java with a source map"], ["Prove", "Execute both and compare actual outputs"]].map(([h, d], i) =>
            <li key={h} className="rp-entry-step"><div className="font-mono text-[10px] text-[var(--rp-faint)]">0{i + 1}</div>
              <div className="rp-display mt-1 text-[14px] font-semibold text-[var(--rp-fg)]">{h}</div><div className="mt-1 text-[11.5px] leading-snug text-[var(--rp-muted)]">{d}</div></li>)}
        </ol>
      </section>
    </main>
    <footer className="relative z-10 px-10 pb-6 text-[11px] text-[var(--rp-faint)]">Demo samples are synthetic. Hashes prove integrity, not correctness; tests cover recorded inputs only.</footer>
  </div>;
}
