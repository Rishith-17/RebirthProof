# How RebirthProof was built with Kiro

The project was developed phase by phase in Kiro (Phases 1 to 5.2, then the Phase 6 release). This file lists only Kiro features that were actually used. Everything named here is committed under `.kiro/`.

## Specs (`.kiro/specs/`, 8 phases)

| Spec | Contents |
|---|---|
| `phase1-core` | requirements, design, tasks: parser, Business DNA, deterministic Python translation, Digital Twin, isolation |
| `phase1-5-multi-target` | requirements, tasks: `TargetAdapter`, Java/BigDecimal, GnuCOBOL semantics investigation, benchmark |
| `phase2-verification` | requirements, design, tasks: bug hunting, Z3, self-healing repair, ghost rules, payroll policy, mutation, Proof Passport |
| `phase3-enterprise` | requirements, tasks: dependency graph, Ask Your Legacy, docs, planner, security, APIs, adaptive tests, jobs, optional AI |
| `phase4-business` | requirements, tasks: data migration and reconciliation, inventory, Time Machine, impact, policy manager, Deployment Guardian, history |
| `phase5-experience`, `phase5-1-resurrection-theme`, `phase5-2-project-lazarus` | UI requirements, tasks and the properties the Playwright suite checks |

- **Requirements in EARS-style "SHALL" form:** the specs contain 47 `SHALL` statements. For example, `phase1-5-multi-target` requirement 7: "Edited-field initialisation and repeating-decimal division SHALL be established against real GnuCOBOL, or the affected constructs rejected."
- **Correctness properties:** design documents name properties that tests check. For example, Phase 2 P1 (independence) says the symbolic original comes from the parser AST, never from translator output (`test_generated_runtime_must_be_byte_identical`). The UI specs list properties P1–P8 that the end-to-end suite asserts, such as COBOL `TOTAL=9000.00` vs faulty `TOTAL=10000.00`.
- **Tasks:** each `tasks.md` is checked off against implemented code. Deferred items are left unchecked, for example the full backend regression deferred from Phase 5 to Phase 6.

## Steering (`.kiro/steering/`)

- `product.md` (always included):
  - Verification first: never report an unmeasured metric.
  - Deterministic tools before LLM calls.
  - Reject unsupported COBOL with a line and column.
  - Decimal-only money.
  - Keep `PROJECT_STATUS.md` current.
- `tech.md` (always included):
  - Stack and parameterised SQL.
  - The worker security flags, treated as a contract.
  - Every execution goes through `sandbox.run_batch`; never execute uploaded code on the host.
  - Hypothesis for runtime and parser properties.
- `design-system.md` (file match `frontend/src/**`, added in Phase 5.2): Project Lazarus tokens, colour meaning, motion only on real state, and truthfulness rules for visuals.

These rules shaped concrete decisions. Examples:
- No aggregate correctness percentage appears anywhere.
- Waivers never count as verified.
- AI output is schema-validated, cached and never merged into generated code.
- The public demo refuses uploads instead of trying to sandbox arbitrary visitors' code.

## Hooks (`.kiro/hooks/`)

- **Targeted regression tests on save** (`PostFileSave`, matcher `backend/**.py | samples/** | worker/**`) runs `python scripts/targeted_tests.py`. The runner maps changed files to the affected test modules and stamps what it already checked.
- **Targeted regression tests on stop** (`Stop`) runs the same command at the end of an agent turn. Nothing runs twice, because both hooks share the stamp and a lock file (`.kiro/.tests.lock`).
- The full suite is run explicitly at phase completion with `python scripts/targeted_tests.py --full`.

## Where the workflow found real defects

- **Numeric semantics (Phase 1.5).** The multi-target spec required division and edited-field behaviour to be established against real GnuCOBOL rather than assumed.
  - The investigation (`backend/tests/test_semantics_gnucobol.py`) runs `cobc` in the isolated worker. It showed that Phase 1's 40-significant-digit division rule diverged from GnuCOBOL.
  - GnuCOBOL truncates the quotient at `max(sa - sb, 0) + 38` decimal places (`cob_decimal_div`). Both the Python and Java runtimes now emulate this, and 258 cobc cases guard it.
  - Edited-field initialisation was checked the same way and already matched.
- **Formal engine scope (Phase 2).** The independence property and the "never claim more than measured" rule led to an explicit `UNSUPPORTED` result for division, exponentiation, loops, negative values and high-order truncation, instead of a misleading proof.
- **UI regression (Phase 5.1).** The Playwright property "intro is skippable" exposed a real bug: the Enter key that opened the intro from the palette also closed it.
- **Release review (Phase 6).** Phase 6 required a restricted public-demo mode, and building it surfaced gaps: visitor isolation, a hash allowlist, refused administrative actions and rate limits did not exist yet. They are now enforced server-side and covered by `test_public_demo.py`.

## Phase 7 (branch `lazarus-intelligence`)

- **Spec:** `.kiro/specs/phase7-lazarus-intelligence/` contains EARS requirements and correctness properties P1–P8 for evidence validation, citations, unsupported states, permissions, budgets, isolation, clarification and deterministic money.
- **Steering:** `agent-contracts.md` (file match on `backend/app/lazarus.py`). It states that the court decides and the model proposes, lists the forbidden tool kinds, requires defect-free prompts, and routes every tool through the budgeted wrapper.
- **Hooks:** the targeted-test map now routes `lazarus.py`, `jobs.py`, `public.py`, `bench/` and the fixture loader to `test_lazarus.py`, so agent-tool and evidence-contract regressions run on save.
- **Defects found and fixed in this phase**, each with a regression test:
  - Running live RebirthBench and acceptance sessions exposed four agent-layer defects: rule citations with condition text were rejected; inherited defects could not be confirmed because the court only looked at diffs; the court checked a nonexistent parser field for unsupported programs; and cancellation was reported as `failed`.
  - The Phase 7 Playwright run caught a fifth defect: the e2e server inherited a live-model environment variable.
- **Phase 7.1:**
  - Root causes came from the recorded event logs of the live RebirthBench runs.
  - The held-out run (h1–h4) exposed two agent-layer defects. Policy-assertion citations written as `ID: statement` were not matched, and `report_finding` was refused after budget exhaustion. Both are fixed with regression tests.
  - The live c3 regression exposed a third: the unreported-evidence gap rule read the wrong policy run.
  - The change-aware hook ran `test_lazarus.py` on each of these edits.

## Not used

- No autonomous agent framework was used to write the product.
- In Phase 6, Bedrock support (`backend/app/ai.py`, `agent.py`) was exercised with fake-model unit tests only. In Phase 7, Lazarus Intelligence was run live on Bedrock (`deepseek.v3.2`); live results are in `docs/live/` and are never asserted from fake models.
