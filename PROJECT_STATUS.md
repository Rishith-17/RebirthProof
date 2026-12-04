# RebirthProof: project status

**Phase 7 (Lazarus Intelligence) is implemented on branch `lazarus-intelligence` and not merged.** `master` and `v1.0.0-kiroween` are unchanged.
- **What it is:** a live Bedrock agent (`deepseek.v3.2`; GLM 5.3 returned AccessDenied for this account) over the deterministic tools.
  - A Chief Investigator with seven on-demand specialists.
  - A hypothesis engine and a deterministic Evidence Court.
  - Budgets, clarification and resume, and a UI workspace.
- **Measured:** RebirthBench, 8 blind case-runs. Lazarus 6/7 defects found with 2 false positives; deterministic 5/7 with 4; LLM-only 3/7 with 19. Estimated cost $2.99. See [docs/REBIRTHBENCH.md](docs/REBIRTHBENCH.md) and [docs/AGENTS.md](docs/AGENTS.md).
- **Cancellation:** re-checked live after the fix on 2026-12-04 and passed. The investigation stopped 3.0 s after the request, as `cancelled`.

**Phase 7.1 (accuracy) and the competitive enhancements are implemented and measured live (2026-12-04). The accuracy targets were not met.** Full numbers are in [docs/REBIRTHBENCH.md](docs/REBIRTHBENCH.md).
- **Development set (c1–c5):** Lazarus 3/4 defects, 0 FP (precision 1.00, F1 0.86), $1.27. Deterministic 3/4 with 2 FP; LLM-only 1/4 with 17 FP. The c3 inherited bonus was still missed: the agent ran `policy_check` and never reported the result. c5 was reported `unsupported` explicitly; c4 gave 1 observation and no defect claim.
- **Held-out set (h1–h4, once, before any fix based on it):** Lazarus 1/3 defects, 0 FP (F1 0.50), $1.19. Deterministic 2/3 with 1 FP; LLM-only 1/3 with 16 FP.
  - h2 was missed because `report_finding` was refused after the budget ran out.
  - h3 was missed because the court matched `REF-USED-1: <statement>` exactly and left the finding `suspected`.
- **Fixes after the held-out run** (regression tests added):
  - policy-assertion citation normalisation;
  - a bounded grace of 3 `report_finding` calls after budget exhaustion;
  - completion-check gaps for unreported policy-engine and mismatch evidence.
- **Post-fix regression:** c3 still missed the inherited bonus, for the reason below; 0 FP. h2 and h3 failed with `ExpiredTokenException` and are not live-verified.
  - The first version of the gap rule read only the latest policy run, which was for another candidate.
  - That rule is fixed and now raises the gap on c3's recorded data. It has not been measured live.
- **Live Evidence Challenge:** upheld the h4 finding with 5 new runs; it stays `execution-confirmed` ($0.04).
- **Spend:** $3.22 of the $5 cap (`docs/live/spend-phase7.1.json` plus `docs/live/challenge-and-cancel-p71.json`).
- **Root causes from the recorded runs:**
  - The missed defect (c3 inherited bonus, run 2) was an Evidence Court validation failure; it was fixed before run 3, which found it.
  - The two false positives (c4, run 3) were a finding-contract weakness: test-suite observations were counted as defects.
- **Added:**
  - Coverage matrix (`lazarus_coverage.py`) and `targeted_experiments` derived from parsed conditions.
  - A completion check with a 25% reserved budget, plus a blind-spot reviewer.
  - Strict finding contracts: an `observation` state; a migration defect needs independent re-execution; a policy defect needs an authoritative policy hash, and the court states the attribution.
  - Automatic, court-checked reporting of unsupported programs.
  - Compact tool results and reuse of recorded runs.
  - Four held-out cases (`bench/heldout`; the scorer alone reads `heldout_truth.json`).
  - A $5 spend ledger.
- **Enhancements:**
  - Interactive Evidence Challenge (a fresh auditor context plus court re-execution; history preserved).
  - Business Contract Generator (`contracts.py`, `scripts/verify_contract.py`, [docs/CONTRACTS.md](docs/CONTRACTS.md)).
  - Root-cause graph (confirmed vs potential edges).
  - Counterfactual investigation and the risk radar: not built.
- **Tests:** the full backend suite passed **168/168** in 32 min 43 s (2026-12-04). That includes `test_lazarus.py` 18, `test_contracts.py` 5 and `test_public_demo.py` 20. e2e `09` passed; the frontend has not changed since.
- **Commands:**
  - Benchmark: `python scripts/rebirthbench.py bench --cases h1,h2,h3,h4 --trials 1 --out <file>.json`, with `RP_LAZARUS_MODEL_ID=deepseek.v3.2` and `RP_LAZARUS_REGION=ap-south-1`.
  - Report: `python scripts/rebirthbench_report.py <files>`.
  - Cancellation check: `python scripts/lazarus_cancel_check.py <server url>`.
- **Remaining:**
  - A live rerun of h2, h3 and c3 with the post-held-out fixes, which needs an AWS session.
  - Repeated trials.
  - The merge decision.

**Phase 6 (final competition release) is complete. Release v1.0.0-kiroween; see [FINAL_RELEASE_REPORT.md](FINAL_RELEASE_REPORT.md).**
- **Backend:** 144/144 passed in 26 min 10 s (the 125 baseline tests plus 19 public-demo tests). After the CRLF fix, the public-demo tests were re-run: 20/20.
- **Playwright:** 13/13 passed in 6.7 min against the final build.
- **Clean-clone install and public-mode smoke test:** passed after two fixes, a missing `networkx` requirement and CRLF allowlist hashing.

## Phase 6: release
- **Public-demo mode** (`RP_PUBLIC_DEMO=1`, `backend/app/public.py`, [docs/DEPLOY.md](docs/DEPLOY.md)):
  - per-visitor isolation;
  - bundled samples only, checked against a sha256 allowlist;
  - uploads, repairs, approvals, waivers, releases, rollback, benchmarks and AI refused;
  - rate limits and caps.

  It is not deployed. `site/index.html` is a static page of recorded evidence.
- **Benchmark:** `scripts/benchmark_report.py` writes `docs/benchmark.json`, summarised in [docs/BENCHMARK.md](docs/BENCHMARK.md). It was measured on a fresh data dir in about 14 min.
- **Live AI:** not verified. No `RP_BEDROCK_MODEL_ID` is set and the AWS session is expired. Deterministic mode is kept, and the AI code paths are covered by fake-model tests only.
- **Documentation:** README, [KIRO_USAGE.md](KIRO_USAGE.md), LICENSE (MIT), `.env.example`, and `submissions/` (DEVPOST, DEMO_SCRIPT, STARTUP, BLOG, SUBMISSION_CHECKLIST).

## Phase 5.2: Project Lazarus
Spec: [.kiro/specs/phase5-2-project-lazarus](.kiro/specs/phase5-2-project-lazarus/spec.md). Design rules: [.kiro/steering/design-system.md](.kiro/steering/design-system.md).
- **Shell:** an icon rail with six workspaces plus Projects, and a contextual navigation panel with an "Advanced (n)" disclosure.
  - The project switcher is in the top bar.
  - The top bar adapts to width, and the navigation auto-collapses below 1100 px.
  - Every route and deep link is unchanged.
- **Lazarus tokens:** void, carbon, titanium, ivory, ember (dark text on it), gold, spectral green, anomaly red, and display typography from local fonts only.
- **Entry screen (`Entry.tsx`):** "Dead code. Living business.", a CSS 3D reconstruction cube, Begin Resurrection (loads wholesale), Explore Workspace, and the payroll and inventory cases.
  - Shown only on the first visit, and never for a deep link.
- **Resurrection Studio:** a triptych of legacy window, reconstruction chamber and modern source or application preview.
  - The cube is `fragmented`, `working`, `assembled`, `verified` or `fault`, always from real requests and responses.
  - The result panel shows an exact (BigInt) difference per output and links into the Lab.
- **Verification Lab (investigation room):**
  - A case file: recorded or live finding, original vs migrated with differences, counterexample input, linked rules (from a live hunt), and an evidence trail.
  - An investigation index; the formal domain and assumptions are open by default.
- **Software DNA Explorer (Dependency Map, lazy):**
  - Search with focus, kind filters, and rule nodes coloured by Ghost Rule coverage for a chosen candidate.
  - Upstream and downstream highlighting, a decorative rule strand, and an inspector with the source-to-target mapping.
- **Migration History time machine (`History.tsx`):**
  - Lineage lanes; ancestry only from recorded `parent_id`.
  - Release rings by content hash, rollback arcs from `rollback_of`.
  - Version cards, an inspector, and A/B comparison.
  - A Releases view with the existing rollback confirmation, and an Evidence view with the audit chain.
- **Proof Passport:** a dossier cover with identity, hashes, downloads and the disclaimer stamp, plus numbered expandable chapters.
- **Deployment Guardian:** a containment lock with one segment per real gate; it opens only when the backend reports `ready`.
- **Time Machine replay:** observed metrics plus month drill-down. Calculations are unchanged.
- **Motion:** only while a request is in flight, or once on a real state change. Spectral fading and animated edges were removed from idle screens, and reduced motion disables everything.
- **Loading:** the main bundle is 444 kB, and the lazy DNA chunk is 196 kB.
- **Visual review:** I inspected real screenshots at 1440×900, 1920×1080 and 900 px wide, and fixed what they showed:
  - headline size on the entry screen;
  - truncated breadcrumbs and top-bar overflow;
  - wrapping in the mismatch banner and difference table;
  - the zoom used when focusing a DNA node;
  - crimson used for downstream impact (now ember, because crimson is reserved for real failures);
  - the label offset on history lanes;
  - a cramped investigation index and navigation at narrow widths.
- **Playwright (2026-12-02):**
  - Full suite: **13/13 passed in 7.0 min.** This is the 12 existing tests plus the new `00-entry`. The `05` and `07b` specs were extended.
  - After the final responsive tweaks (top bar and narrow chamber), `07b › themes persist; … narrow layouts` was re-run and passed (1/1).
- **Screenshots** in `docs/screenshots/`:

  | Screen | File(s) |
  |---|---|
  | Entry | `00-entry-1440.png`, `00-entry-1920.png` |
  | Studio | `07b-resurrection-studio.png`, `07b-resurrection-studio-1920.png`, `07b-studio-narrow.png` (900 px), `07b-studio-light.png` |
  | Verification Lab | `07b-verification-lab.png`, `07b-verification-lab-1920.png` |
  | Software DNA | `07b-dependency-map.png` |
  | Migration History | `07b-migration-history.png` |
  | Proof Passport | `04-proof-passport.png` |
  | Deployment Guardian | `07b-deployment-guardian.png`, `08-stale-evidence-blocked.png` |
  | Command Center | `07b-command-center-*.png` |
- **Limitations (5.2):**
  - The Lab case file shows linked rules only after a hunt runs in that view, because run summaries do not store them.
  - The Time Machine shows a single node per lineage until an artifact gets a new version (correct: no ancestry is invented).
  - Older panels inside investigations keep their own internal layouts.
  - Light and dark themes get the new shell and layouts but a quieter atmosphere. The backend full suite was not re-run, because no backend file changed. The last backend run was the Phase 4 one: 125/125 on 2026-12-02. That re-run is deferred to Phase 6.

## Phase 5.1: Resurrection theme ("RebirthProof — The Resurrection Lab")
Spec: [.kiro/specs/phase5-1-resurrection-theme](.kiro/specs/phase5-1-resurrection-theme/requirements.md).
- **Theme:** `resurrection` is the default, and dark and light are kept. Choose it in Settings or the palette; the choice is stored in `rp.theme`.
  - Palette: obsidian and midnight surfaces, ember accent (buttons use `#C2540A` for 4.5:1 contrast with white), amber, emerald for verified equality, crimson for real mismatches.
  - Atmosphere is static: two glows, a faint grid, and scanlines on terminals only.
- **Reconstruction chamber (Studio):**
  - Rings move only while a `/convert` or `/twin/run` request is in flight.
  - The core and stages show real response data: lines, rule count, mapped spans, run id, verdict and the mismatching keys.
  - Recorded differential or hunt evidence is labelled "recorded … (not re-run)", with its age and its stale or current state.
- **Feature visuals:** forensic marks on Autopsy, Security and Passport; recovered-rule dots in Business DNA; glowing nodes and lit impact edges in the Dependency Map.
  - Ghost Rules: spectral fading, only for `missing`/`discovered` rule states.
  - Bug Hunting: crimson anomaly marker on the minimal counterexample.
  - Self-Healing: an ordered diff reveal.
  - Mutation Testing: contained and escaped tags, taken from the real mutant status.
  - Time Machine: a discrepancy timeline.
  - Proof Passport: a dossier header.
  - Deployment Guardian: a containment band plus a per-gate bar.
- **State distinctness (all themes):** stale and missing are dashed, unsupported is dotted, waived is dashed and italic, and failed, disproven and unresolved are bold.
- **Intro:** shows the tagline, appears only when the demo guide is opened, once per browser session, and can be skipped. It never delays startup. Opening the demo guide switches to the Resurrection theme.
- **Dialogs:** the payroll correction notice and the business-owner approval now use in-app accessible modals (`infoDialog`, `promptAction`). The last `prompt`/`alert` calls are gone.
- **Loading:** the Dependency Map (with `@xyflow/react`) is a lazy chunk of 189 kB. The main bundle dropped from 581 kB to 404 kB.
- **Reduced motion:** disables every animation, including the rings, pulses, reveals, sweep, spectral fade and animated edges.
- **Screenshots** in `docs/screenshots/`:

  | Screen | File(s) |
  |---|---|
  | Command Center | `07b-command-center-engineering.png`, `07b-command-center-business.png` |
  | Resurrection Studio | `07b-resurrection-studio.png`, `07b-studio-narrow.png`, `07b-studio-light.png` |
  | Verification Lab | `07b-verification-lab.png` |
  | Dependency Map | `07b-dependency-map.png` |
  | Proof Passport | `04-proof-passport.png` |
  | Deployment Guardian | `07b-deployment-guardian.png`, `08-stale-evidence-blocked.png` |
  | Intro | `01-intro.png` |
- **Playwright results (2026-12-02):**
  - Full suite, once after completion: **10/12 passed in 11.8 min.** Two specs failed.
    - `03` still asserted the old `<pre>` patch block, which is now the animated `DiffView`. The assertion was updated to check the diff's added and removed lines.
    - `07b` themes caught a real bug: the Enter key that opened the intro from the palette also closed it. The intro now ignores keystrokes for 300 ms after opening.
  - After the fixes, the two failing specs were re-run and passed (2/2, 3.4 min). `01` was re-run for the intro screenshot and passed (1/1).
  - Every spec passed on its final run. The suite was not re-run end to end after these fixes.
- **Limitations (5.1):**
  - The intro rings are the only decorative motion not tied to a request.
  - Theme styling of older panels goes through CSS hooks, so some legacy tables keep their plain layout.
  - The light theme gets the chamber and state styling but not the atmosphere.

## Phase 5: product experience
Spec: [.kiro/specs/phase5-experience](.kiro/specs/phase5-experience/requirements.md). Screenshots: [docs/screenshots](docs/screenshots).
- **Design system:** `index.css` holds the theme tokens. Dark is the default and light is available; reduced motion is respected. The Tailwind palette is remapped to the tokens, so the Phase 1–4 panels are re-themed without being rewritten. Primitives live in `ui.tsx`.
- **Shell (`App.tsx`, `routes.ts`):**
  - Collapsible sidebar with six groups, project switcher, breadcrumbs and global search over pages, files and rules. Pressing Enter in search sends the query to Ask Your Legacy.
  - Ctrl+K command palette, notifications and settings.
  - Each capability has one page. Sub-items such as formal, hunt, ghost rules, repair, mutation, policy defects and releases are anchors into an existing page.
- **Command Center:** engineering and business views built only from recorded data. Release gates are evaluated on demand.
- **Resurrection Studio:**
  - Python or Java target; planned targets are listed as not implemented.
  - Deterministic conversion with click-to-trace mapping.
  - Real side-by-side GnuCOBOL and candidate execution, the generated app, and the measured benchmark with its methodology caveat.
- **Verification Lab:** evidence-state legend, no aggregate correctness percentage, and a link to the quick (sampled) and full modes.
- **Proof Passport viewer (`Passport.tsx`):**
  - Candidate selection covers generated, uploaded, repair and release candidates.
  - The disclaimer is shown first, followed by the structured evidence and the unresolved risks.
  - JSON and Markdown downloads, plus the offline verification commands.
- **Guided demo (`Demo.tsx`):** a drawer with the wholesale story and secondary stories (adaptive mutation, inherited payroll defect).
  - Every step calls the real API, and recorded evidence shows its age and freshness.
  - Slow steps (repair, full hunt) reuse persisted evidence or start the real job with a time estimate.
- **Safety:**
  - Rollback, waivers, release, approvals, repair decisions, job cancel and benchmark all require confirmation.
  - Typed-name approvals are labelled "local demo identity, not authenticated".
  - Notifications poll only while a job is queued or running.

## Architecture
- **Phases 1–3:** [TARGETS](docs/TARGETS.md), [SUBSET](docs/COBOL_SUBSET.md), [VERIFICATION](docs/VERIFICATION.md), [ENTERPRISE](docs/ENTERPRISE.md)
- **Phase 4:** [docs/BUSINESS.md](docs/BUSINESS.md)
  - `datamig.py`: CSV and SQLite inspection, mapping, transactional migration, exact reconciliation, export; untrusted SQLite guard
  - `timemachine.py`: chronological replay, plus the external **InventoryStateAdapter**
  - `impact.py`: observed totals and hypothetical projections
  - `policymgr.py`: versioned policies with business-owner approval
  - `guardian.py`: 9 release gates, waivers, approvals, controlled demo releases, rollback
  - `history.py`: immutable versions and a hash-chained audit log
- **Samples (all synthetic):** `samples/inventory/` (INVCTL.cbl and a faulty reorder migration), plus `samples/history/` and `samples/datamig/`. The datasets are generated by `scripts/gen_synthetic.py`.
- **UI:** the Phase 4 panels (Database Migration, Inventory Demo, Time Machine, Financial Impact, Policy Manager, History & Rollback, Deployment Guardian) are now individual routes in the Phase 5 shell, under Business, Modernize and Release.

## Commands
- **Launch:** `powershell -ExecutionPolicy Bypass -File run.ps1`, then open http://127.0.0.1:8000
- **Full suite:** `python scripts/targeted_tests.py --full`. It takes the test-runner lock and skips if a hook run is active.
- **UI build:** `cd frontend; npm run build`
- **UI end-to-end:** `cd frontend; npx playwright install chromium; npm run test:e2e`. This builds the frontend and starts uvicorn on port 8017 (override with `RP_E2E_PORT`) with a fresh temporary `RP_DATA_DIR`. It needs the Docker worker images.
- **Regenerate synthetic data:** `python scripts/gen_synthetic.py`

## UI end-to-end results (Phase 5, this machine)
| Spec | What it checks against the live backend |
|---|---|
| 01 wholesale demo | The guide loads the project and shows the rules. Live runs give COBOL `TOTAL=9000.00` vs faulty `TOTAL=10000.00` for both the Python and Java fixtures. The passport and secondary stories open. |
| 02 targets | Python (`Decimal`) and Java (`BigDecimal`) conversion, click-to-trace mapping, and outputs identical to GnuCOBOL. |
| 03 repair approval | The repair is proposed (about 3 to 5 minutes, including the hunt). Approve stays disabled until a name is typed, a confirmation is required, the status becomes `accepted`, and `repair.approve` appears in the audit trail. |
| 04 passport export | Build, then download JSON and Markdown. The UI shows the same content hash, and `verify_passport.py` returns PASS (hash checks only). |
| 05 payroll | Overtime 1.2 is classified `inherited-legacy-defect` for generated Python and Java. |
| 06 inventory + data | Faulty reorder at the boundary gives `REORDER Y → N`. The migration is RECONCILED, and the corrupted copy gives `DISCREPANCIES-FOUND` with 494.53. |
| 07 job cancel | A running Full Verification ends `cancelled` after confirmation. |
| 07b overview | Screenshots of the Command Center (both views), palette, Lab and light theme. |
| 08 stale + blocked | The test changes the stored config hash of recorded runs to simulate a toolchain change. The differential gate then shows `stale`, the gates show BLOCKED, the release button is disabled, and the Evidence Log shows the reason. |

## Measured results (this machine)
- **Data migration:** 251 legacy account rows, from CSV and from SQLite. 247 rows migrated and 4 were rejected with reasons: missing balance, invalid date, `12,34` amount, duplicate key.
  - Self-reconciliation: RECONCILED, with the balance total exact to the cent (Decimal) and matching an independent sum.
  - External migrated copy: **account 123 balance 494.52 → 494.53 detected**, money difference 0.01.
  - Editing the target after migration was detected through its hash plus the missing key.
  - A simulated mid-migration crash rolled back and left no output file. A modified original dataset is refused.
- **Inventory:** generated Python and Java match GnuCOBOL on every generated case (0 mismatches). The faulty `<` reorder rule was detected: 41 mismatches over 2000 cases, affecting only REORDER and ORDER-QTY.
  - Stateful replay of 134 synthetic transactions for 8 items: Python and Java show 0 discrepancies. The faulty fixture shows 12 discrepancies (missed reorders), with identical stock trajectories.
  - Replay time: about 71 s for Python and 130 s for Java (rounds of batches).
- **Billing Time Machine:** 250 synthetic 2025 transactions run against the faulty migration produce exactly the 29 quantity-100 transactions as discrepancies. The net overcharge is **14454.89**, equal to the sum of per-transaction deltas, with 0.00 undercharged. A cached replay is reused only while its hashes are fresh.
- **Impact (hypothetical projection):** at 1000 transactions a month with the observed synthetic rate 29/250, exposure is 57819.56 a month and 693834.72 a year. That equals 4× and 48× the observed total. Defect priority: BR-012 `IN-QTY >= 100`, 29 occurrences, score 1257575.43.
- **Payroll policy:**
  - v1 registered, reviewed and approved by the business owner. The 1.2 legacy behaviour is an inherited defect.
  - The 1.2 → 1.5 correction is `unresolved` until a business owner approves it, then `approved-intentional-change`.
  - v2 supersedes v1, with an 11-line diff. The three earlier policy runs are kept exactly as recorded.
- **Deployment Guardian:**
  - A fresh project is blocked by missing differential, coverage, formal, security and approval evidence.
  - Changing the configuration marks the differential gate stale and blocks a release.
  - A waivable coverage gate passes only with a documented business-owner waiver, and is shown as `waived`, not verified.
  - Rollback was blocked while a gate failed. Once the gates passed, rollback revalidated stale evidence and restored the exact artifact as a new `rollback` release.
- **Audit chain:** intact after normal use. Updates are blocked by triggers. After a trigger is deliberately dropped, an edit is detected by the hash chain.

## Limitations and blockers
- **Data scope:** CSV and SQLite only, so no arbitrary legacy databases. SQLite REAL (floating-point) columns are flagged as not exactly reconcilable.
- **Inventory state:** handled by an external adapter. Native COBOL file I/O and file migration are not implemented.
- **Projections:** hypothetical, valid only under the stated assumptions. Demo rates come from synthetic data.
- **Authorization:** approvals and waivers are local demo mode, with self-declared names and roles. There is no authentication or RBAC.
- **Releases:** controlled demo copies only, with no real deployment.
- **Audit log:** tamper-evident but not tamper-proof, because nothing anchors it externally.
- **Speed:** stateful replay runs about 2 containers per round, so long per-item histories take minutes. Uploaded Java replays are slower because each case starts its own JVM.
- **AI:** status is unchanged from Phase 3. No Bedrock model is configured and the AWS session is expired, so live AI is unverified and deterministic mode is used.

- **UI (Phase 5):**
  - Older panels keep some inline browser `prompt`/`alert` dialogs: policy business-owner approval and the correction notice.
  - The JS bundle is about 580 kB, and code-splitting is not done.
  - The e2e suite runs serially, with one backend and one Docker host.
  - The stale-evidence test simulates a toolchain upgrade by editing a database field.

## Remaining tasks (later phases, not started)
- Phase 6: full backend regression run (deferred from Phase 5), authentication and RBAC, native file I/O, broader COBOL, more targets and framework packaging, CI
