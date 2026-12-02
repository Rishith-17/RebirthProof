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

## Not used

- No autonomous agent framework was used to write the product.
- Bedrock and Strands support is optional application code (`backend/app/ai.py`, `agent.py`). It was exercised with fake-model unit tests only, because no model ID was configured and the AWS session was expired. See `FINAL_RELEASE_REPORT.md`.
