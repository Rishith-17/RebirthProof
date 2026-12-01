# Phase 3 tasks

- [x] 1. Per-case JVM isolation for uploaded Java (shards, CDS, `-Xint`); test-runner lock _Req 9_
- [x] 2. Dependency graph, impact analysis, migration order (NetworkX) _Req 1_
- [x] 3. Security Autopsy and redaction, plus controlled fixtures (`samples/security`) _Req 5_
- [x] 4. Ask Your Legacy: FTS5 index, citation validation, grounded Bedrock mode _Req 2_
- [x] 5. Knowledge Resurrection docs bound to source and evidence state _Req 3_
- [x] 6. Modernization Planner _Req 4_
- [x] 7. API Resurrection (contract, OpenAPI, invoke, compare) and generated UI _Req 6, 7_
- [x] 8. Adaptive survivor investigation and regression cases _Req 8_
- [x] 9. Jobs (quick/full), cancellation, budgets _Req 9_
- [x] 10. Tool workflow, AI status and smoke endpoint _Req 10_
- [x] 11. Passport Phase 3 sections; Enterprise UI tab with 9 panels (React Flow)

## Correctness properties (tests in `backend/tests/test_phase3.py`)
- **Grounding:** every returned citation re-validates, a changed source invalidates its citations, and AI answers citing unretrieved chunks are rejected.
- **Redaction:** fixture secrets never appear in reports, the index, prompts or tool output.
- **Isolation:** uploaded Java runs one JVM per case (no system-property leak between cases), and shards use identical flags.
- **Cancellation:** the containers registered to a job are gone after cancel.
- **Freshness:** a document becomes stale after a source or evidence change, and the passport records security and adaptive freshness.
- **Honesty:** quick jobs are labelled sampled, the mutation counts of the original run are unchanged after adaptive investigation, and AI status shows deterministic-only when unconfigured.
