# Phase 5.2: Project Lazarus (frontend only)

Goal: turn the Resurrection theme into an immersive investigation experience and keep the dark and light enterprise themes. Same APIs, state and business logic; no new backend features. Design rules are in `.kiro/steering/design-system.md`.

## Delivered
- **A. Design system and shell.**
  - Lazarus tokens, display typography, layered surfaces.
  - Icon rail plus contextual navigation, with advanced items behind progressive disclosure.
  - Project switcher in the top bar. The topbar is responsive and the navigation auto-collapses below 1100 px.
- **B. Entry and Studio.**
  - `Entry.tsx`: first visit only. Deep links and returning users skip it.
  - Entry content: "Dead code. Living business.", a CSS 3D cube, Begin Resurrection (loads wholesale), Explore Workspace, and the payroll and inventory cases.
  - Studio triptych: legacy window, reconstruction chamber with the state-driven cube, rings and conduits, and modern source or application preview (enabled only after generation).
  - Below the triptych: twin execution plus a result panel with an exact difference table and a link into the Lab.
- **C. Verification and Software DNA.**
  - Investigation room with a case file: recorded or live finding, original vs migrated table, counterexample input, linked rules, and an evidence trail.
  - Investigation index driven by the `#/lab/<anchor>` routes. The formal domain and assumptions are open by default.
  - `DepMap.tsx` (lazy): search with focus, kind filters, and rule nodes coloured by Ghost Rule coverage for a chosen candidate.
  - DNA explorer extras: a decorative rule strand, upstream and downstream highlighting, and an inspector with the source-to-target mapping.
- **D. Time Machine.**
  - `History.tsx`: lanes per artifact lineage; ancestry only from `parent_id`.
  - Release rings by content hash, rollback arcs from `rollback_of`.
  - Version cards, an inspector, and A/B comparison with a diff.
  - Releases view with the existing rollback confirmation and a meaningful empty state; Evidence view with the audit chain and raw table.
- **E. Passport, Guardian, business.**
  - Passport: dossier cover (identity, hashes, downloads, disclaimer stamp) plus numbered expandable chapters.
  - Guardian: containment lock with one segment per real gate; the shackle opens only when `ready`.
  - Replay: metrics and month drill-down, with all calculations unchanged.

## Acceptance (Playwright)
- `00-entry`: the entry shows on first visit and the cube is still `fragmented` when Studio opens, before any generation. Returning visits and deep links skip the entry, and the rail's progressive disclosure works.
- `07b`:
  - The DNA inspector, Time Machine inspector and compare, and containment lock render.
  - The cube is `assembled` after real generation.
  - The case file is flagged `data-anomaly-case=yes` from the recorded hunt of the faulty candidate.
  - Screenshots at 1440×900, 1920×1080 and 900 px wide.
- Every Phase 5 and 5.1 property still holds; run the full suite.
