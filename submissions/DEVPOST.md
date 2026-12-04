# RebirthProof · Project Lazarus

**Tagline:** Dead code. Living business. Verified COBOL modernization that proves what it measured, and nothing more.

## Inspiration
Billing, payroll and inventory still run on COBOL. Modernization projects rarely fail at translation. They fail when the new system behaves slightly differently and nobody can show where. We wanted a tool that treats a migration as credible only when the original and the new code have actually been run against each other.

## What it does
- **Examine:** a deterministic parser recovers business rules with source evidence. Unsupported COBOL is rejected with a line and column.
- **Reconstruct:** deterministic Python (Decimal) or Java (BigDecimal), with a line-level source map. No AI is involved in generated code.
- **Prove what was tested:**
  - GnuCOBOL and the candidate run side by side in isolated Docker workers.
  - Bug hunting minimises counterexamples, and bounded Z3 checks cover a declared domain.
  - Self-healing repairs come with proof obligations.
  - Mutation testing is followed by adaptive tests.
  - An independent policy separates inherited legacy defects from migration defects.
- **Business evidence:** historical replay, exact data reconciliation, release gates that cannot be bypassed, and a hash-sealed Proof Passport that an independent script re-verifies.

## Measured on the bundled synthetic samples
Seeded defects are deliberately faulty fixtures.
- Generated Python and Java: **0 / 1001** mismatches against GnuCOBOL on tested inputs.
- Seeded billing defect: qty 100 × 100.00 gives **9000.00 (COBOL) vs 10000.00 (faulty)**. The minimal counterexample is linked to rule BR-012 `IN-QTY >= 100`.
- Repair `qty > 100` → `qty >= 100`: 49/49 failing cases fixed, regression 0/1001, Z3 UNSAT.
- Mutation: 1 survivor before adaptive testing, 0 after (score 0.9667 → 1.0).
- Payroll overtime: the legacy violates the policy on 41/51 cases. The faithful migration inherits this, and it is reported as an inherited legacy defect.
- Replaying 250 synthetic 2025 billing transactions: 29 differ, with an observed net difference of 14454.89.
- Proof Passport: hash verification PASS, and `--rerun` PASS.

## Lazarus Intelligence (live agent, branch `lazarus-intelligence`)
- **What it is:** a Bedrock agent (`deepseek.v3.2`) that plans its own investigation over the deterministic tools.
- **How findings are decided:** a deterministic Evidence Court decides what counts. A migration defect needs a cited, fresh run plus an independent re-execution. A policy defect needs the approved policy and the policy engine's result. Recommendations are observations, never defects.
- **Evidence Challenge:** a user can object to a finding. A fresh auditor then re-tests it, and the court re-validates the finding.
- **RebirthBench, Phase 7.1, measured live, single trials:**
  - Development (c1–c5): Lazarus 3/4 defects, 0 false positives. Deterministic 3/4 with 2. LLM-only 1/4 with 17.
  - Held-out (h1–h4): Lazarus 1/3, 0 false positives. Deterministic 2/3 with 1. LLM-only 1/3 with 16.
  - The misses' root causes and the fixes are documented in `docs/REBIRTHBENCH.md`. The fixes are not yet live-verified on the held-out cases.
- **Cost:** about $0.28 per investigation.

## How we built it
- FastAPI with stdlib sqlite3, a COBOL subset parser, and Python and Java target adapters.
- Docker workers with GnuCOBOL 3 and OpenJDK 17.
- Z3, Hypothesis, and React + TypeScript + Vite.
- 144 backend tests and 13 Playwright end-to-end tests.
- Built phase by phase in Kiro, with specs (SHALL requirements, correctness properties), steering and targeted-test hooks (see `KIRO_USAGE.md`).

## Challenges
- Matching GnuCOBOL numerics exactly. The spec-driven investigation found that our Phase 1 division rule (40 significant digits) diverged from GnuCOBOL's `max(sa−sb,0)+38` decimal-place truncation; it is now emulated and guarded by 258 cobc cases.
- Keeping the immersive UI truthful: every animation is tied to a real request or result.

## What we learned
Evidence beats confidence. Every surface in the product states its scope: tested inputs, a declared symbolic domain, or a seeded fixture.

## What's next
Broader COBOL (file I/O, copybooks, CALL), authenticated approvals, more targets, and a hosted public demo. Hosting needs a dedicated Docker VM; the restricted public mode is implemented and tested, but not deployed.

## Built with
python, fastapi, sqlite, gnucobol, docker, java, z3, hypothesis, react, typescript, vite, tailwind, playwright, kiro
