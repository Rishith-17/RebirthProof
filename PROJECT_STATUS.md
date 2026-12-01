# RebirthProof: project status

**Phase 3 (enterprise intelligence) is complete. The full suite passed on 2026-12-02: 109/109 tests in 23.5 minutes.** That is the 87 baseline tests (no expectations changed) plus 22 new ones in `test_phase3.py`. Phase 4 has not started.

## Architecture
- **Phase 1–2:** upload, autopsy, parser, Business DNA rules, Python and Java adapters, Digital Twin, Z3 verification, repair, ghost rules, policy, mutation testing, Proof Passport. See [TARGETS](docs/TARGETS.md), [SUBSET](docs/COBOL_SUBSET.md) and [VERIFICATION](docs/VERIFICATION.md).
- **Phase 3:** [docs/ENTERPRISE.md](docs/ENTERPRISE.md)
  - `depgraph.py` / `enterprise.py`: NetworkX dependency graph, impact analysis, migration order, artifact freshness
  - `ask.py`: SQLite FTS5 search with validated citations, plus an optional grounded Bedrock answer mode
  - `knowledge.py`: 5 document types, bound to the source hash and the evidence state
  - `planner.py`: replace/repair/review/retire recommendations with stated assumptions
  - `security.py` + `samples/security/`: confirmed vs suggested findings, and redaction
  - `apigen.py`: contract, OpenAPI 3.1, validated invoke/compare through the workers, generated HTML form
  - `adaptive.py`: surviving-mutant investigation and regression cases
  - `jobs.py`: quick/full jobs with progress, cancellation, budgets and bounded concurrency
  - `agent.py`: bounded tool workflow
- **Isolation changes:**
  - Uploaded Java now runs a **new JVM per case**, split across up to 4 containers that each use the standard isolation flags. Only generated or approved Java shares a JVM.
  - The test-runner hook now takes a lock, so overlapping hook runs no longer pile up worker containers.
- **UI:** a new **Enterprise** tab with 9 panels (React Flow dependency map, Ask, Docs, Planner, Security, API Playground, Generated App, Adaptive Tests, Jobs & AI) and a **Security demo** button. New frontend dependency: `@xyflow/react`.

## Commands
- **Launch:** `powershell -ExecutionPolicy Bypass -File run.ps1`, then open http://127.0.0.1:8000. If `worker/` changed, rebuild the Java image first: `docker build -t rebirthproof-java-worker:1 -f worker/Dockerfile.java worker`
- **Full suite:** `python scripts/targeted_tests.py --full`. Targeted tests: `python scripts/targeted_tests.py`
- **Passport verifier:** `python scripts/verify_passport.py passport.json --rerun`
- **Optional Bedrock:** set `RP_BEDROCK_MODEL_ID` and `AWS_REGION`, provide valid AWS credentials to the server, then call `POST /api/ai/smoke`.

## Measured results (this machine)
- **Dependency graph:** WHLBILL has 61 nodes and 259 edges; PAYROLL has 48 nodes. Changing `WS-TAX-RATE` affects only `TAX` and `TOTAL`. Changing rule BR-012 (the 10% tier) affects DISCOUNT-RATE, DISCOUNT, NET, FREIGHT, TAX and TOTAL, but not GROSS. Migration order is REPORT → PRICE → VALIDATE → MAIN.
- **Ask Your Legacy:** "Which rule rejects a bad tax flag?" returns `WHLBILL.cbl:67` (BR-007) first. Every citation re-validates, and an edited source line invalidates the citations that cover it.
- **Security fixtures:** confirmed findings include the COBOL literal password and AWS-format key, Python eval / shell=True / pickle / MD5, and Java Runtime.exec / ObjectInputStream / MD5. There are 0 confirmed findings on the billing sample. No raw fixture secret appears in reports, the index or prompts. Bandit and Semgrep are not installed, and the scan reports that.
- **API and generated app:** a compare call through COBOL, Python and Java takes about 7 s and gives identical outputs (TOTAL 9000.00). An invalid request returns HTTP 422.
- **Adaptive tests:** the surviving mutants were `constant 500 → 501` (Python) and `< → <=` (Java), both on the freight rule `WS-NET < 500`.
  - A boundary probe found an input that tells them apart in 9–12 s: S, quantity 50, price 10.00, Y, Y. Net is exactly 500.00, so COBOL charges FREIGHT 0.00 (TOTAL 541.25) while the mutant charges 25.00 (TOTAL 566.25).
  - The input was added to the regression cases. Rerunning mutation testing kills 30/30 on that sample, so the score rose from 0.9667 to 1.0 because a real test was added, not because any count was rewritten.
  - A pytest regression test (`test_freight_boundary_regression_net_exactly_500`) was added for this input.
- **Jobs:**
  - A quick investigation of 100–150 sampled cases takes about 8–10 s and is labelled `SAMPLED-NO-MISMATCH (not complete verification)`.
  - Cancelling a full job took 0.4–2.5 s, and the job's registered containers were removed.
- **Per-case JVM cost:**
  - In the container a per-case JVM takes about 384 ms with `-Xint` plus class-data sharing, against 636 ms with default flags.
  - Running the faulty Java fixture's 1001 cases this way took 246 s before the `-Xint` change, with 4 shards. That run was not re-measured after the change.
  - The equivalent 1001-case Java differential test took 152 s.
  - A shared JVM runs 100 cases in about 7 s.

## AI integration status (actual)
- **Credentials:** AWS credentials resolve through `aws login`, but the session has **expired** (`LoginRefreshRequired`).
- **Model:** `RP_BEDROCK_MODEL_ID` is not set.
- **Live call:** none was attempted. `POST /api/ai/smoke` returned `"skipped: RP_BEDROCK_MODEL_ID not set"`. **Live Bedrock and Strands integration is unverified.**
- **What was tested:** deterministic mode works everywhere. The AI paths (grounded answer and tool workflow) are tested only with test doubles, including the rejection of invented citations and the tool-call budget.

## Limitations and blockers
- **Impact analysis:** static and syntactic, so it can over-approximate.
- **Planner:** it chooses `keep` only by explicit decision, and it has no cross-program ordering because the subset has no CALL.
- **Adaptive tests:** the symbolic search only covers the Phase 2 engine's subset. Equivalent-mutant classification holds within the symbolic domain only.
- **Uploaded Java:** per-case JVMs are slow (about 0.4 s per case per container). A 1001-case run takes minutes.
- **Security:** pattern-based only. There is no CVE or dependency scanning, and no data-flow analysis.
- **Benchmark methodology:** unchanged (warm and cold timings are not comparable). The benchmark itself still uses the shared JVM for generated Java.

## Remaining tasks (later phases, not started)
- Premium UI redesign, more targets and framework packaging, broader COBOL coverage, symbolic division and loops, auth and multi-tenancy, CI
