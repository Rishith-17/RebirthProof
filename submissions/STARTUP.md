# RebirthProof as a product

## Problem
Organisations that still run COBOL for billing, payroll or inventory need to modernise, but they cannot cheaply show that a migrated system behaves like the old one. Line-by-line review does not scale. Translation tools, including AI ones, produce code, not evidence. Defects then surface in production as money differences.

## Who it is for (hypotheses to validate)
- Modernization teams and system integrators who must sign off a migration wave.
- Internal audit and risk teams who need reproducible evidence instead of assurances.
- Owners of mid-size COBOL estates (finance, insurance, public sector, logistics) migrating program by program.

We have no customers or pilots yet. These segments are assumptions for discovery interviews.

## Differentiation
These are claims about this product, not market rankings.
- **Executed equivalence evidence:** real GnuCOBOL versus the candidate on identical inputs, plus minimal counterexamples and bounded Z3 checks.
- **Separates inherited legacy defects from migration defects** against an independent business policy.
- **Repairs come with proof obligations,** and acceptance is recorded with a named reviewer.
- **Portable, independently verifiable Proof Passport,** and release gates that cannot be silently bypassed.
- **Deterministic first.** AI is optional, advisory and never merged into generated code.

## Proposed business model (to test)
- **Open-source core** (MIT) for local use.
- **Team edition:**
  - authenticated approvals and RBAC;
  - hosted isolated execution;
  - CI integration;
  - broader COBOL coverage (file I/O, copybooks, CALL);
  - additional targets.
- **Services:** verification of a customer's migration wave, priced per program or per wave.

## Honest limits today
- A COBOL subset only; programs outside it are rejected explicitly.
- Evidence covers tested inputs or a declared symbolic domain, never whole-program correctness.
- No authentication. The public demo mode is implemented and tested but not yet hosted.

## Next steps
1. Run five discovery interviews with modernization leads.
2. Pilot on one real (anonymised) program.
3. Add file I/O and copybooks, which cover the most common rejections.
4. Make a CI action that produces a Proof Passport per pull request.
