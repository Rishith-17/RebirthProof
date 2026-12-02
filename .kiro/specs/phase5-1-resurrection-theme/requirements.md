# Phase 5.1: Resurrection theme ("RebirthProof — The Resurrection Lab")

Frontend only. No backend change, no new dependency, no generated images.

## Requirements
1. **Theme.** A `resurrection` theme (default; dark and light kept) built from the existing `--rp-*` tokens:
   - obsidian `#09090D` and midnight `#15151D` surfaces;
   - ember `#FF7A18` (buttons use `#C2540A` so white text stays at least 4.5:1);
   - amber `#FFB454`, spectral emerald `#36D399`, crimson `#E5484D`.

   Atmosphere is static: two radial glows, a faint 32 px grid on `main`, and scanlines on terminals only. The selection persists in `localStorage` (`rp.theme`).
2. **Reconstruction chamber** in Resurrection Studio, between the COBOL pane and the modern pane:
   - Rings rotate only while a `/convert` or `/twin/run` request is in flight.
   - The core colour comes from the real verdict of the last live run.
   - Stage labels come from API responses (lines, rule count, mapped spans, run id, mismatching keys).
   - Recorded differential or hunt evidence is labelled "recorded … (not re-run)" with its age and freshness.
3. **Feature visuals** reuse existing markup through `data-feature`, `data-ev` and `data-mut` hooks:
   - forensic corner marks (Autopsy, Security, Passport);
   - recovered-rule dots (Business DNA);
   - glowing nodes and lit impact edges (Dependency Map);
   - fading spectral badges only on rules whose state is `missing`/`discovered` (Ghost Rules);
   - crimson anomaly marker on the minimal counterexample (Bug Hunting);
   - ordered before/after diff reveal (Self-Healing);
   - contained/escaped specimen tags from the real mutant status (Mutation Testing);
   - investigation timeline over discrepant transactions (Time Machine);
   - evidence-dossier header (Passport);
   - containment band and per-gate bar from real gate statuses (Deployment Guardian).

   Feature names are unchanged.
4. **State distinctness.** Stale and missing use dashed borders. Unsupported is dotted. Waived is dashed and italic. Failed, disproven and unresolved are bold with a solid border. These apply in every theme.
5. **Intro.** Tagline "Resurrect the code. Preserve the intelligence. Prove the correctness."
   - Shown only when the demo guide is opened, at most once per browser session (`sessionStorage`).
   - Skippable by button, click, Esc or Enter; it never gates loading. It can be replayed from the palette.
   - Opening the demo guide switches to the Resurrection theme. Verification results are unchanged.
6. **Dialogs.** The payroll correction `alert` and the business-owner approval `prompt` are replaced by `infoDialog` and `promptAction` in `ui.tsx`. Both are accessible, and every field is required.
7. **Loading.** The Dependency Map, which carries `@xyflow/react`, is a lazy chunk.
8. **Motion.** `prefers-reduced-motion` disables rings, pulses, reveals, the sweep, spectral fading and animated edges.

## Properties checked by the e2e suite
- Ordinary startup shows no intro. Opening the demo guide shows the tagline once, it is skippable, the theme becomes `resurrection`, and reopening does not show it again.
- Chamber states:
  - After a live run on generated code: `data-verdict=ok`, idle, with rings not animating.
  - On the faulty inventory and billing candidates: `data-verdict=bad`, and the mismatching keys are listed.
  - With recorded evidence and no live run: `cached`.
- Settings switches dark and resurrection, and the choice persists; light still renders the Studio. With no stored theme the default is resurrection.
- At 900 px the Studio has no horizontal overflow. Under reduced motion the intro rings report `animation-name: none`.
- The payroll correction and business-owner approval complete through in-app dialogs with zero browser dialogs, and the result is `approved-intentional-change`.
- The Phase 5 properties P1–P8 still hold.
