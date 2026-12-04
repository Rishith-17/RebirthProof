# Phase 7 tasks

- [x] P0. AWS discovery and live Strands tool-calling run. GLM 5.3 failed with AccessDenied; DeepSeek V3.2 passed (`docs/live/p0-*.json`). _Req 1_
- [x] P1. Chief Investigator, 7 on-demand specialists with scoped tools, tool envelope over the existing services (`app/lazarus.py`). _Req 2, 3_
- [x] P2. Hypothesis engine and deterministic Evidence Court; deep-mode Independent Auditor challenge with re-execution. _Req 4, 5_
- [x] P2. Budgets (hooks plus tool wrapper), job integration, cancellation, sliding context window. _Req 6_
- [x] P3. Memory and clarification/resume; repair proposals only; secret redaction; disabled in the public demo. _Req 7, 8, 9_
- [x] P3. Third-party candidates: any uploaded Python or Java file is investigated as `file:<id>` (c1–c4 are not RebirthProof output). _Req 2_
- [x] P4. Blind Lazarus Challenge (`bench/challenge`, scorer-only ground truth) and RebirthBench A/B/C (`scripts/rebirthbench.py`, `docs/REBIRTHBENCH.md`). _Req 10_
- [x] P5. Lazarus Intelligence workspace (`frontend/src/Intelligence.tsx`), e2e `09`. _Req 11_
- [x] P6. Contract tests P1–P8 plus regressions found live (`backend/tests/test_lazarus.py`, 11 tests); targeted-test map; steering `agent-contracts.md`.
- [x] Live re-verification of cancellation after the fix: passed on 2026-12-04 (`docs/live/challenge-and-cancel-p71.json`).
- [x] 7.1: coverage matrix, targeted experiments, reserve and completion check, blind-spot reviewer, observation contract, unsupported auto-report, held-out cases, spend ledger.
- [x] 7.1: live development rerun (Lazarus 3/4, 0 FP) and held-out evaluation (1/3, 0 FP). Root causes recorded in `docs/REBIRTHBENCH.md`.
- [x] 7.1: fixes for the held-out root causes (assertion citation, reporting grace, unreported-evidence gaps), with regression tests.
- [x] Enhancements: Evidence Challenge (verified live), Business Contract Generator, root-cause graph.
- [ ] Live rerun of h2, h3 and c3 with the post-held-out fixes. Blocked: the AWS token expired (`ExpiredTokenException`).
- [ ] Merge into `master`: awaiting the owner's decision. The live, evidence and security checks pass; the accuracy targets were not met.
- [ ] Repeated trials over all challenge cases (sample size is still small).
