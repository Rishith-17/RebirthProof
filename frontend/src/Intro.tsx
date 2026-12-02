import { useEffect } from "react";
import { Button } from "./ui";

export const TAGLINE = "Resurrect the code. Preserve the intelligence. Prove the correctness.";

/** Optional competition intro. Shown at most once per browser session, only when the demo guide is opened;
 *  the application keeps loading underneath and the overlay never gates any request. */
export default function Intro({ onDone }: { onDone: () => void }) {
  useEffect(() => {
    const t = setTimeout(onDone, 4200);
    const opened = performance.now(); // ignore the keystroke that opened the intro (e.g. Enter in the palette)
    const k = (e: KeyboardEvent) => { if (performance.now() - opened > 300 && (e.key === "Escape" || e.key === "Enter" || e.key === " ")) onDone(); };
    window.addEventListener("keydown", k);
    return () => { clearTimeout(t); window.removeEventListener("keydown", k); };
  }, []);
  return <div className="rp-intro fixed inset-0 z-[60] flex items-center justify-center" role="dialog" aria-modal="true" aria-label="RebirthProof introduction"
    data-testid="intro" onClick={onDone}>
    <div className="rp-intro-inner text-center">
      <svg viewBox="0 0 120 120" className="rp-rings rp-intro-rings mx-auto h-40 w-40" aria-hidden="true">
        <circle className="rp-ring rp-ring-1" cx="60" cy="60" r="54" /><circle className="rp-ring rp-ring-2" cx="60" cy="60" r="43" />
        <circle className="rp-ring rp-ring-3" cx="60" cy="60" r="32" /><circle className="rp-core" cx="60" cy="60" r="14" />
      </svg>
      <div className="mt-6 text-[11px] font-semibold uppercase tracking-[0.32em] text-[var(--rp-muted)]">RebirthProof</div>
      <h1 className="rp-intro-title mt-2 text-3xl font-semibold tracking-tight text-[var(--rp-fg)]">The Resurrection Lab</h1>
      <p className="rp-intro-tag mx-auto mt-4 max-w-xl text-[15px] text-[var(--rp-fg-2)]">{TAGLINE}</p>
      <Button className="mt-8" variant="ghost" data-testid="intro-skip" onClick={(e) => { e.stopPropagation(); onDone(); }}>Skip intro</Button>
    </div>
  </div>;
}
