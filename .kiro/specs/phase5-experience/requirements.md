# Phase 5: product experience (frontend only)

Scope: a new UI shell and flagship screens over the existing Phase 1–4 APIs. No backend changes, no new product capability.

## Requirements
1. **Design system.** Dark (default) and light themes from CSS variables (`--rp-*`, `frontend/src/index.css`); primitives in `frontend/src/ui.tsx`. Existing panels are re-themed by remapping Tailwind palette tokens, not rewritten.
2. **Shell.** Collapsible sidebar with grouped navigation (Overview, Understand, Modernize, Verify, Business, Release), project switcher, breadcrumbs, global search (pages, files, rules; Enter asks the legacy), Ctrl+K command palette, notifications, settings.
3. **No duplicates.** Each capability has one page. Sub-items (formal, hunt, ghost rules, repair, mutation, legacy policy defects, releases) are anchors into an existing page (`frontend/src/routes.ts`).
4. **Command Center.** Engineering and business views built only from recorded data. Release readiness is evaluated on demand.
5. **Resurrection Studio.** Legacy source, Python/Java selection (planned targets listed as not implemented), deterministic conversion with click-to-trace mapping, side-by-side real executions, generated app, measured benchmark with its methodology caveat.
6. **Verification Lab.** Evidence-state legend (verified, tested, mapped, unsupported, stale, disproven, waived, unresolved); no aggregate correctness percentage; quick (sampled) vs full modes linked.
7. **Proof Passport viewer.** Candidate selection (generated, uploaded, repair, release), structured view, disclaimer first, JSON and Markdown download, offline verification command.
8. **Guided demo.** Drawer with the wholesale story (load, rules, target, live defect, repair, passport) and secondary stories (adaptive mutation, inherited payroll defect). Every step calls the real API; recorded evidence shows its time and freshness.
9. **Safety in the UI.** Confirmation for rollback, waivers, release, approvals, repair decisions, job cancel and benchmark. Typed-name approvals are labelled as local demo identity. Polling only while a job is active.
10. **Tests.** Playwright end-to-end tests against a real backend and Docker workers with an isolated data directory; screenshots saved to `docs/screenshots/`.

## Correctness properties (checked by the e2e suite)
- P1: the live demo run reports COBOL `TOTAL=9000.00` vs candidate `TOTAL=10000.00` for quantity 100 at 100.00, for both the Python and Java faulty fixtures.
- P2: generated Python and Java produce outputs identical to GnuCOBOL on the baseline record.
- P3: a repair is accepted only after a typed approver name and an explicit confirmation; the decision appears in the audit trail.
- P4: an exported passport passes `scripts/verify_passport.py` hash checks and its UI shows the same content hash and the "not a safety certificate" disclaimer.
- P5: payroll overtime 1.2 is classified `inherited-legacy-defect` for generated candidates.
- P6: inventory faulty reorder differs exactly at the boundary (`REORDER Y → N`); the corrupted external accounts copy is `DISCREPANCIES-FOUND` with 494.53.
- P7: a cancelled Full Verification job ends `cancelled`.
- P8: after a simulated toolchain change, the differential gate is `stale`, the release is BLOCKED and the release button is disabled.
