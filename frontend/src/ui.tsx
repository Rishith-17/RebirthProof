/* RebirthProof design system: small, composable primitives built on the theme tokens in index.css. */
import { ReactNode, useEffect, useState } from "react";

export const cx = (...xs: (string | false | null | undefined)[]) => xs.filter(Boolean).join(" ");

type Variant = "primary" | "secondary" | "ghost" | "danger";
export function Button({ variant = "secondary", size = "md", className, ...p }:
  React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; size?: "sm" | "md" }) {
  const v = {
    primary: "bg-[var(--rp-accent)] text-[var(--rp-on-accent)] hover:bg-[var(--rp-accent-hover)] border-transparent",
    secondary: "bg-[var(--rp-surface-2)] text-[var(--rp-fg)] border-[var(--rp-border-strong)] hover:bg-[var(--rp-subtle)]",
    ghost: "bg-transparent text-[var(--rp-fg-2)] border-transparent hover:bg-[var(--rp-subtle)]",
    danger: "bg-[#b42330] text-white border-transparent hover:bg-[#c92a38]",
  }[variant];
  return <button {...p} className={cx("inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded border font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-45",
    size === "sm" ? "h-7 px-2 text-xs" : "h-8 px-3 text-[13px]", v, className)} />;
}

export type Tone = "neutral" | "accent" | "ok" | "warn" | "bad" | "info";
const TONES: Record<Tone, string> = {
  neutral: "bg-[var(--rp-subtle)] text-[var(--rp-muted)] border-[var(--rp-border)]",
  accent: "bg-[var(--rp-accent-tint)] text-[var(--rp-accent-text)] border-transparent",
  ok: "bg-[var(--rp-green-tint)] text-[var(--rp-green-text)] border-transparent",
  warn: "bg-[var(--rp-amber-tint)] text-[var(--rp-amber-text)] border-transparent",
  bad: "bg-[var(--rp-red-tint)] text-[var(--rp-red-text)] border-transparent",
  info: "bg-[var(--rp-blue-tint)] text-[var(--rp-blue-text)] border-transparent",
};
export function Badge({ tone = "neutral", children, title, ev }: { tone?: Tone; children: ReactNode; title?: string; ev?: string }) {
  return <span title={title} data-ev={ev} className={cx("inline-flex items-center whitespace-nowrap rounded-sm border px-1.5 py-px text-[11px] font-medium leading-4", TONES[tone])}>{children}</span>;
}

/** Evidence states used everywhere. Deliberately no aggregate "correctness %". */
export const EVIDENCE: Record<string, { tone: Tone; label: string; meaning: string }> = {
  verified: { tone: "ok", label: "verified", meaning: "Bounded Z3 check found no differing output within the declared domain." },
  "formally-verified": { tone: "ok", label: "formally verified", meaning: "Bounded Z3 UNSAT for this exact candidate (declared domain only)." },
  tested: { tone: "info", label: "tested", meaning: "Matching real GnuCOBOL executions exercised it; tested inputs only." },
  pass: { tone: "ok", label: "pass", meaning: "Gate evidence present, current and passing." },
  mapped: { tone: "neutral", label: "mapped", meaning: "Linked to candidate code only. Not behavioural evidence." },
  unsupported: { tone: "warn", label: "unsupported", meaning: "Semantics cannot be modelled or executed faithfully; no claim is made." },
  stale: { tone: "warn", label: "stale", meaning: "Source, candidate, translator, worker image or limits changed since it was recorded." },
  missing: { tone: "warn", label: "missing", meaning: "No evidence recorded yet." },
  failed: { tone: "bad", label: "failed", meaning: "Evidence shows a mismatch, counterexample or failed check." },
  fail: { tone: "bad", label: "fail", meaning: "Gate evidence shows a failure." },
  disproven: { tone: "bad", label: "disproven", meaning: "A real mismatch sits on this rule's boundary." },
  waived: { tone: "info", label: "waived", meaning: "Risk accepted by a named business owner (local demo identity). Never counted as verified." },
  unresolved: { tone: "bad", label: "unresolved", meaning: "Behaviour differs and no approval explains it." },
  "not-applicable": { tone: "neutral", label: "n/a", meaning: "Gate does not apply to this project." },
  discovered: { tone: "neutral", label: "discovered", meaning: "Extracted from COBOL; no further evidence." },
  suspected: { tone: "neutral", label: "suspected", meaning: "Proposed by an agent; no supporting evidence validated yet." },
  "source-supported": { tone: "info", label: "source-supported", meaning: "Citations checked against the source; not yet confirmed by execution." },
  "execution-confirmed": { tone: "bad", label: "execution-confirmed", meaning: "The Evidence Court found the stated difference in real GnuCOBOL vs candidate executions." },
  "formally-established": { tone: "ok", label: "formally established", meaning: "Bounded Z3 result for this exact candidate, within the declared domain and assumptions." },
  rejected: { tone: "neutral", label: "rejected", meaning: "The Evidence Court rejected it: invalid citation, missing or contradicting evidence." },
  observation: { tone: "neutral", label: "observation", meaning: "Recommendation or test-suite note. Kept visible, never counted as a defect." },
  inconclusive: { tone: "warn", label: "inconclusive", meaning: "Evidence did not reproduce or was insufficient." },
};
export function Evidence({ state }: { state: string }) {
  const e = EVIDENCE[state] ?? { tone: "neutral" as Tone, label: state, meaning: state };
  return <Badge tone={e.tone} title={e.meaning} ev={state}>{e.label}</Badge>;
}

export function Panel({ title, subtitle, actions, children, id, className, dense }:
  { title?: ReactNode; subtitle?: ReactNode; actions?: ReactNode; children?: ReactNode; id?: string; className?: string; dense?: boolean }) {
  return <section id={id} className={cx("rounded-md border border-[var(--rp-border)] bg-[var(--rp-surface)] scroll-mt-16", className)}>
    {(title || actions) && <header className="flex items-start justify-between gap-3 border-b border-[var(--rp-border)] px-4 py-2.5">
      <div className="min-w-0"><h2 className="text-[13px] font-semibold text-[var(--rp-fg)]">{title}</h2>
        {subtitle && <p className="mt-0.5 text-xs text-[var(--rp-muted)]">{subtitle}</p>}</div>
      {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}</header>}
    <div className={dense ? "p-2" : "p-4"}>{children}</div>
  </section>;
}

export function PageHeader({ title, description, actions }: { title: string; description?: ReactNode; actions?: ReactNode }) {
  return <div className="mb-4 flex items-end justify-between gap-4">
    <div><h1 className="text-[17px] font-semibold tracking-tight text-[var(--rp-fg)]">{title}</h1>
      {description && <p className="mt-1 max-w-3xl text-[13px] text-[var(--rp-muted)]">{description}</p>}</div>
    {actions && <div className="flex items-center gap-2">{actions}</div>}</div>;
}

export function Stat({ label, value, hint, tone }: { label: string; value: ReactNode; hint?: ReactNode; tone?: Tone }) {
  const color = tone === "bad" ? "text-[var(--rp-red-text)]" : tone === "ok" ? "text-[var(--rp-green-text)]" : tone === "warn" ? "text-[var(--rp-amber-text)]" : "text-[var(--rp-fg)]";
  return <div className="rounded-md border border-[var(--rp-border)] bg-[var(--rp-surface)] px-3 py-2.5">
    <div className="text-[11px] font-medium uppercase tracking-wide text-[var(--rp-muted)]">{label}</div>
    <div className={cx("mt-1 font-mono text-lg tabular-nums", color)}>{value}</div>
    {hint && <div className="mt-0.5 text-[11px] text-[var(--rp-muted)]">{hint}</div>}</div>;
}

export function Skeleton({ lines = 3 }: { lines?: number }) {
  return <div className="space-y-2" aria-busy="true">{Array.from({ length: lines }, (_, i) => <div key={i} className="rp-skeleton h-3" style={{ width: `${90 - i * 12}%` }} />)}</div>;
}

export function Empty({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return <div className="rounded-md border border-dashed border-[var(--rp-border-strong)] px-6 py-8 text-center">
    <div className="text-[13px] font-medium text-[var(--rp-fg)]">{title}</div>
    {children && <div className="mx-auto mt-1 max-w-md text-xs text-[var(--rp-muted)]">{children}</div>}
    {action && <div className="mt-3 flex justify-center gap-2">{action}</div>}</div>;
}

export function Notice({ tone = "info", children }: { tone?: Tone; children: ReactNode }) {
  return <div className={cx("rounded border px-3 py-2 text-xs", TONES[tone])}>{children}</div>;
}

export function Kbd({ children }: { children: ReactNode }) {
  return <kbd className="whitespace-nowrap rounded-sm border border-[var(--rp-border-strong)] bg-[var(--rp-sunken)] px-1 font-mono text-[10px] text-[var(--rp-muted)]">{children}</kbd>;
}

export function Tabs<T extends string>({ value, options, onChange }: { value: T; options: readonly T[] | T[]; onChange: (v: T) => void }) {
  return <div role="tablist" className="inline-flex rounded border border-[var(--rp-border)] bg-[var(--rp-sunken)] p-0.5">
    {options.map((o) => <button key={o} role="tab" aria-selected={o === value} onClick={() => onChange(o)}
      className={cx("rounded-sm px-2.5 py-1 text-xs font-medium", o === value ? "bg-[var(--rp-surface)] text-[var(--rp-fg)] shadow-sm" : "text-[var(--rp-muted)] hover:text-[var(--rp-fg)]")}>{o}</button>)}</div>;
}

export function Terminal({ title, lines, highlight, status, variant }: { title: string; lines: string[] | null; highlight?: Set<string>; status?: ReactNode; variant?: "legacy" | "modern" }) {
  return <div className={cx("overflow-hidden rounded-md border border-[var(--rp-border)]", variant && `rp-term-${variant}`)}>
    <div className="flex items-center justify-between border-b border-[#1d242d] bg-[#0d1117] px-3 py-1.5 text-[11px] text-[#8b96a5]">
      <span className="font-mono">{title}</span>{status}</div>
    <div className="rp-terminal rp-scroll min-h-[150px] overflow-auto px-3 py-2">
      {lines === null ? <span className="text-[#5d6877]">not executed yet</span>
        : lines.map((l, i) => <div key={i} data-anomaly={highlight?.has(l.split("=")[0]) || undefined} className={cx("rp-reveal whitespace-pre", highlight?.has(l.split("=")[0]) && "bg-[#5b1a20] text-[#ffd7da]")}
          style={{ animationDelay: `${Math.min(i, 20) * 25}ms` }}>{l || " "}</div>)}</div></div>;
}

export function DiffView({ patch }: { patch: string }) {
  return <div className="code rp-scroll max-h-96 overflow-auto rounded-md border border-[var(--rp-border)] bg-[var(--rp-code-deep)] py-1 text-[#c3cbd5]">
    {patch.split("\n").map((l, i) => <div key={i} data-diff={l.startsWith("+") && !l.startsWith("+++") ? "add" : l.startsWith("-") && !l.startsWith("---") ? "del" : undefined}
      style={{ animationDelay: `${Math.min(i, 40) * 18}ms` }} className={cx("rp-reveal px-3",
      l.startsWith("+") && !l.startsWith("+++") && "bg-[#0f2a1e] text-[#8be0b3]",
      l.startsWith("-") && !l.startsWith("---") && "bg-[#2a1215] text-[#f3a1a6]",
      l.startsWith("@@") && "text-[#6aa8f0]")}>{l || " "}</div>)}</div>;
}

/* ---- confirmation dialog (promise based) ------------------------------------------------------- */
export type PromptField = { name: string; label: string; placeholder?: string; multiline?: boolean };
type Pending = { title: string; body: ReactNode; confirm: string; danger: boolean; alert?: boolean; fields?: PromptField[];
  resolve: (b: boolean, values?: Record<string, string>) => void };
let pushConfirm: ((p: Pending) => void) | null = null;
export function confirmAction(title: string, body: ReactNode, opts: { confirm?: string; danger?: boolean } = {}): Promise<boolean> {
  return new Promise((resolve) => {
    if (!pushConfirm) return resolve(window.confirm(title));
    pushConfirm({ title, body, confirm: opts.confirm ?? "Confirm", danger: opts.danger ?? true, resolve });
  });
}
/** Accessible replacement for window.prompt: every field is required; resolves null on cancel. */
export function promptAction(title: string, body: ReactNode, fields: PromptField[], opts: { confirm?: string } = {}): Promise<Record<string, string> | null> {
  return new Promise((resolve) => {
    if (!pushConfirm) return resolve(null);
    pushConfirm({ title, body, fields, confirm: opts.confirm ?? "Submit", danger: false, resolve: (b, v) => resolve(b ? v ?? {} : null) });
  });
}
/** Accessible replacement for window.alert. */
export function infoDialog(title: string, body: ReactNode): Promise<void> {
  return new Promise((resolve) => {
    if (!pushConfirm) return resolve();
    pushConfirm({ title, body, confirm: "OK", danger: false, alert: true, resolve: () => resolve() });
  });
}
export function ConfirmHost() {
  const [p, setP] = useState<Pending | null>(null);
  const [vals, setVals] = useState<Record<string, string>>({});
  useEffect(() => { pushConfirm = (x) => { setVals({}); setP(x); }; return () => { pushConfirm = null; }; }, []);
  if (!p) return null;
  const done = (b: boolean) => { p.resolve(b, vals); setP(null); };
  const missing = (p.fields ?? []).some((f) => !(vals[f.name] ?? "").trim());
  return <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50" onKeyDown={(e) => e.key === "Escape" && done(false)}>
    <div role="dialog" aria-modal="true" aria-label={p.title} className="w-[440px] rounded-md border border-[var(--rp-border-strong)] bg-[var(--rp-surface)] shadow-xl">
      <div className="border-b border-[var(--rp-border)] px-4 py-3 text-[13px] font-semibold">{p.title}</div>
      <div className="px-4 py-3 text-[13px] text-[var(--rp-fg-2)]">{p.body}
        {(p.fields ?? []).map((f, i) => <label key={f.name} className="mt-3 block text-xs text-[var(--rp-muted)]">{f.label}
          {f.multiline ? <textarea autoFocus={i === 0} aria-label={f.label} className="mt-1 block h-20 w-full rounded border px-2 py-1 text-[13px]" placeholder={f.placeholder} value={vals[f.name] ?? ""} onChange={(e) => setVals({ ...vals, [f.name]: e.target.value })} />
            : <input autoFocus={i === 0} aria-label={f.label} className="mt-1 block h-8 w-full rounded border px-2 text-[13px]" placeholder={f.placeholder} value={vals[f.name] ?? ""} onChange={(e) => setVals({ ...vals, [f.name]: e.target.value })} />}</label>)}</div>
      <div className="flex justify-end gap-2 border-t border-[var(--rp-border)] px-4 py-2.5">
        {!p.alert && <Button variant="ghost" onClick={() => done(false)}>Cancel</Button>}
        <Button autoFocus={!p.fields?.length} disabled={missing} variant={p.danger ? "danger" : "primary"} onClick={() => done(true)}>{p.confirm}</Button></div></div></div>;
}

/* ---- notifications ----------------------------------------------------------------------------- */
export type Note = { id: number; tone: Tone; title: string; body?: string; at: number; read?: boolean };
let notes: Note[] = [];
const subs = new Set<(n: Note[]) => void>();
export function notify(tone: Tone, title: string, body?: string) {
  notes = [{ id: Date.now() + Math.random(), tone, title, body, at: Date.now() }, ...notes].slice(0, 50);
  subs.forEach((s) => s(notes));
}
export function useNotes(): [Note[], () => void] {
  const [n, setN] = useState(notes);
  useEffect(() => { subs.add(setN); return () => { subs.delete(setN); }; }, []);
  return [n, () => { notes = notes.map((x) => ({ ...x, read: true })); subs.forEach((s) => s(notes)); }];
}

export function ago(ts: number | string): string {
  const t = typeof ts === "number" ? (ts > 1e12 ? ts : ts * 1000) : Date.parse(ts);
  const s = Math.max(0, (Date.now() - t) / 1000);
  if (s < 60) return `${Math.round(s)}s ago`;
  if (s < 3600) return `${Math.round(s / 60)}m ago`;
  if (s < 86400) return `${Math.round(s / 3600)}h ago`;
  return new Date(t).toLocaleString();
}

/* ---- Phase 5.2 · Project Lazarus primitives ------------------------------------------------------ */
const ICONS: Record<string, string> = {
  overview: "M3 12h4l2-6 4 12 2-6h6",
  understand: "M11 4a7 7 0 1 0 0 14a7 7 0 0 0 0-14zM16.5 16.5L21 21",
  modernize: "M12 3l8 4.5v9L12 21l-8-4.5v-9L12 3zM12 12l8-4.5M12 12v9M12 12L4 7.5",
  verify: "M12 3l7 3v6c0 4.5-3 7.5-7 9c-4-1.5-7-4.5-7-9V6l7-3zM8.5 12l2.5 2.5L15.5 10",
  business: "M4 20V10M10 20V4M16 20v-7M22 20H2",
  release: "M7 11V8a5 5 0 0 1 10 0v3M5 11h14v10H5zM12 15v2",
  projects: "M3 7h7l2 2h9v10H3zM3 7V5h6l2 2",
  search: "M11 4a7 7 0 1 0 0 14a7 7 0 0 0 0-14zM16.5 16.5L21 21",
  bell: "M6 16V11a6 6 0 0 1 12 0v5l2 2H4zM10 20a2 2 0 0 0 4 0",
  guide: "M5 4h10l4 4v12H5zM15 4v4h4M8 12h8M8 16h5",
  settings: "M12 9a3 3 0 1 0 0 6a3 3 0 0 0 0-6zM19 12l2-1-1-3-2 .5-1.5-1.5.5-2-3-1-1 2h-2l-1-2-3 1 .5 2L6 7.5 4 7 3 10l2 1v2l-2 1 1 3 2-.5L7.5 18 7 20l3 1 1-2h2l1 2 3-1-.5-2 1.5-1.5 2 .5 1-3-2-1z",
  chevron: "M9 6l6 6-6 6",
  close: "M6 6l12 12M18 6L6 18",
  link: "M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7L12 6.3M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1",
  branch: "M6 3v12M6 15a3 3 0 1 0 0 6a3 3 0 0 0 0-6zM18 3a3 3 0 1 0 0 6a3 3 0 0 0 0-6zM18 9c0 6-12 3-12 6",
  doc: "M6 3h9l4 4v14H6zM15 3v4h4M9 12h7M9 16h7",
  lock: "M7 11V8a5 5 0 0 1 10 0v3M5 11h14v10H5z",
  play: "M7 5l12 7-12 7z",
  flask: "M9 3h6M10 3v6l-5 10h14l-5-10V3",
  dna: "M7 3c0 6 10 6 10 12s-10 6-10 6M17 3c0 6-10 6-10 12s10 6 10 6M8 7h8M8 17h8",
};
export function Icon({ name, size = 18, className, title }: { name: string; size?: number; className?: string; title?: string }) {
  return <svg viewBox="0 0 24 24" width={size} height={size} fill="none" stroke="currentColor" strokeWidth={1.6} strokeLinecap="round" strokeLinejoin="round"
    className={className} aria-hidden={title ? undefined : true} role={title ? "img" : undefined}>{title && <title>{title}</title>}<path d={ICONS[name] ?? ICONS.overview} /></svg>;
}

/** Dimensional reconstruction cube (CSS 3D). The `state` must come from real application state:
 *  fragmented = nothing generated, working = a request is in flight, assembled = generation succeeded,
 *  verified / fault = the last live comparison matched / mismatched. */
export type CubeState = "fragmented" | "working" | "assembled" | "verified" | "fault";
export function Cube({ state, size = 120, label }: { state: CubeState; size?: number; label?: string }) {
  return <div className="rp-cube-stage" style={{ width: size * 1.7, height: size * 1.7, ["--cube" as string]: `${size}px` }} data-cube={state}
    role="img" aria-label={label ?? `reconstruction cube: ${state}`}>
    <div className="rp-cube">{["front", "back", "right", "left", "top", "bottom"].map((f) => <div key={f} className={`rp-face rp-face-${f}`}>
      {Array.from({ length: 9 }, (_, i) => <span key={i} className="rp-tile" style={{ ["--i" as string]: i }} />)}</div>)}</div>
    <div className="rp-cube-shadow" /></div>;
}

/** Right-hand contextual inspector. */
export function Inspector({ title, subtitle, onClose, children, className }: { title: ReactNode; subtitle?: ReactNode; onClose?: () => void; children: ReactNode; className?: string }) {
  return <aside className={cx("rp-inspector flex min-h-0 flex-col rounded-lg border border-[var(--rp-border)] bg-[var(--rp-surface)]", className)} aria-label="Inspector">
    <header className="flex items-start justify-between gap-2 border-b border-[var(--rp-border)] px-4 py-3">
      <div className="min-w-0"><div className="text-[10px] font-semibold uppercase tracking-[0.16em] text-[var(--rp-muted)]">Inspector</div>
        <div className="truncate text-[14px] font-semibold text-[var(--rp-fg)]">{title}</div>
        {subtitle && <div className="mt-0.5 text-xs text-[var(--rp-muted)]">{subtitle}</div>}</div>
      {onClose && <button aria-label="Close inspector" className="rounded p-1 text-[var(--rp-muted)] hover:bg-[var(--rp-subtle)] hover:text-[var(--rp-fg)]" onClick={onClose}><Icon name="close" size={14} /></button>}
    </header>
    <div className="rp-scroll min-h-0 flex-1 overflow-y-auto px-4 py-3 text-[13px]">{children}</div></aside>;
}

/** Exact difference of two decimal strings with up to 6 fraction digits (BigInt, no floats). Null when not numeric. */
export function decDelta(a: string | null | undefined, b: string | null | undefined): string | null {
  const re = /^\s*([+-]?)(\d+)(?:\.(\d{1,6}))?\s*$/;
  const ma = (a ?? "").match(re), mb = (b ?? "").match(re);
  if (!ma || !mb) return null;
  const scale = Math.max((ma[3] ?? "").length, (mb[3] ?? "").length);
  const toInt = (m: RegExpMatchArray) => BigInt((m[1] === "-" ? "-" : "") + m[2] + (m[3] ?? "").padEnd(scale, "0"));
  const d = toInt(mb) - toInt(ma);
  const neg = d < 0n, s = (neg ? -d : d).toString().padStart(scale + 1, "0");
  return (neg ? "-" : "+") + (scale ? `${s.slice(0, -scale)}.${s.slice(-scale)}` : s);
}

/** Two-column original vs candidate comparison of differing output keys. */
export function DiffTable({ diffs, testid }: { diffs: { key: string; original: string | null; candidate: string | null }[]; testid?: string }) {
  return <table className="rp-difftable w-full text-[13px]" data-testid={testid}><thead><tr><th className="text-left">Output</th><th className="text-right">Original (GnuCOBOL)</th>
    <th className="text-right">Migrated</th><th className="text-right">Difference</th></tr></thead>
    <tbody>{diffs.map((d) => { const delta = decDelta(d.original, d.candidate); return <tr key={d.key} data-anomaly>
      <td className="whitespace-nowrap font-mono">{d.key}</td><td className="text-right font-mono">{d.original ?? "—"}</td>
      <td className="text-right font-mono text-[var(--rp-red-text)]">{d.candidate ?? "—"}</td>
      <td className="text-right font-mono">{delta ?? "differs"}</td></tr>; })}</tbody></table>;
}
