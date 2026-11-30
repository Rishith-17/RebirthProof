# RebirthProof product rules

- Verification first: a migration is only credible when original COBOL and generated Python run independently on
  identical inputs and their actual outputs are compared. Never report a metric that was not measured.
- Deterministic tools before LLM calls. Bedrock is optional and advisory; AI output is schema-validated, cached by
  (source sha256, model, prompt version) and never executed or merged into generated code.
- Unsupported COBOL is rejected explicitly with a line/column; nothing is silently skipped. Subset: docs/COBOL_SUBSET.md.
- Money uses Decimal/fixed-point only. No floats in translated arithmetic.
- Phase 1 scope only (see .kiro/specs/phase1-core). Do not build later-phase features.
- Keep PROJECT_STATUS.md current: architecture, completed features, commands, tests, remaining tasks.
