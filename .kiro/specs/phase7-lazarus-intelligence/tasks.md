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
- [ ] Live re-verification of cancellation after the fix. Blocked: the AWS session expired (`LoginRefreshRequired`).
- [ ] Merge into `master`. Held until the item above passes live (see FINAL_RELEASE_REPORT.md, Phase 7).
- [ ] Repeated trials over all challenge cases (sample size is still small).
