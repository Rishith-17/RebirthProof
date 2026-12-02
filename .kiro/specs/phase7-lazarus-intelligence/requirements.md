# Phase 7: Lazarus Intelligence

Live, model-driven investigation over RebirthProof's deterministic services. Branch `lazarus-intelligence`; the stable `v1.0.0-kiroween` on `master` is untouched until acceptance.

## Requirements (EARS)

1. **Live model.**
   - WHEN live AI is configured, the system SHALL verify the requested model through AWS discovery and one real tool-calling run before use.
   - IF the requested model is not invocable, THEN the system SHALL record the exact error and use the configured fallback.
   - Outcome: GLM 5.3 returned AccessDenied for this account; DeepSeek V3.2 (`deepseek.v3.2`, ap-south-1) is in use.
2. **Supervisor and specialists.**
   - The Chief Investigator SHALL choose its own tools and order from the objective and intermediate results.
   - It MAY delegate to on-demand specialists. Each specialist SHALL receive only its scoped tools.
   - No fixed tool sequence SHALL be encoded.
3. **Tools.**
   - Every tool SHALL return `{ok, data, evidence_ids, scope, freshness, reused_fresh_evidence, error | unsupported}`.
   - Tools SHALL be bound to one project and SHALL validate ids.
   - Agents SHALL NOT receive shell, filesystem, credential or Docker access, or any approve, accept, release, rollback, waive or policy-write capability.
4. **Hypotheses.** The agent SHALL be able to record hypotheses with a basis and a planned experiment, and resolve them. A hypothesis SHALL NOT become `confirmed` without existing evidence ids. History SHALL persist.
5. **Evidence Court.**
   - Every reported finding SHALL be classified deterministically as one of: suspected, source-supported, execution-confirmed, formally-established, rejected, inconclusive, unsupported or stale.
   - Only stored runs, policy-engine results, solver results and parser results SHALL raise a finding above `source-supported`.
   - Stated observations SHALL appear in a cited execution. Monetary differences SHALL be computed by the court.
   - In deep mode, an Independent Auditor SHALL challenge consequential findings, and the court SHALL re-validate and re-execute them.
6. **Budgets.**
   - Model calls, tool calls, tokens, expensive experiments, repairs, specialists and wall time SHALL be enforced in code.
   - Job cancellation SHALL stop the investigation and its containers.
7. **Memory and clarification.**
   - `ask_clarification` SHALL pause the investigation.
   - The answer SHALL start a resumed investigation whose briefing carries only persisted memory: hypotheses with their state, court-classified findings, and the question and answer.
8. **Repairs.** Agents MAY propose repairs through the existing repair service. Acceptance, policy changes, releases and rollback SHALL remain human-approved in the existing workspaces.
9. **Security.**
   - Source code, comments, policies and tool outputs SHALL be treated as untrusted data.
   - Secrets SHALL be redacted before reaching the model.
   - Lazarus SHALL be disabled in the public demo and when no model is configured.
10. **Blind challenge and RebirthBench.**
    - Challenge fixtures SHALL carry no defect hints: no revealing comments or names, and nothing about defects in prompts or tool descriptions.
    - Ground truth SHALL be read only by the scorer.
    - The benchmark SHALL compare A (deterministic), B (LLM-only, source reading) and C (Lazarus) on the same cases and the same objective, and SHALL report actual counts and costs.
11. **UI.** The Lazarus Intelligence workspace SHALL show the objective, mode, budgets, real events, hypotheses, court-classified findings, challenges, the clarification flow, cancellation and the dossier. Model text SHALL be labelled as model output.

## Correctness properties (tested in `backend/tests/test_lazarus.py`)

- **P1 (no fabricated evidence):** a finding citing a nonexistent run, a run of another candidate, a run without a difference, or observed values absent from the cited run is `rejected`.
- **P2 (citations):** a nonexistent rule, an out-of-range line or a line outside the rule's span gives `rejected`. A valid citation without execution gives `source-supported`.
- **P3 (unsupported):** `unsupported` is accepted only when the parser actually rejected the program.
- **P4 (permissions):** no agent tool can approve, accept, release, roll back, waive, execute shell commands or touch files. Each specialist's tool set equals its scope.
- **P5 (budgets):** tool calls and expensive experiments beyond their limits are refused with a BUDGET error.
- **P6 (isolation):** tools cannot read another project's files. Secrets are redacted.
- **P7 (clarification):** a paused investigation resumes with the question, the answer and the persisted memory.
- **P8 (deterministic money):** court differences are exact Decimal subtractions of observed outputs.
