# Phase 2: advanced verification intelligence

1. Bug hunting SHALL add Hypothesis, precision and invalid cases to the boundary set, use reproducible seeds, minimise counterexamples, and persist inputs, expected and actual outputs, differences, affected rules and source mappings. Execution errors, timeouts and unsupported semantics SHALL be reported separately from behavioural mismatches.
2. Symbolic verification SHALL independently model the COBOL source and the actual Python or Java source, and return SAT, UNSAT, UNKNOWN or UNSUPPORTED. SAT SHALL be confirmed by real execution. Every result SHALL record the domain, assumptions, formulas, solver version, hashes, outputs checked and timeout.
3. Repair SHALL make minimal versioned patches (at most 2 attempts per defect), retest each with the failing cases, the regression set and the symbolic check, never modify originals, and require explicit approval.
4. The Ghost Rule Detector SHALL assign each rule one of the states discovered, mapped, tested, formally-verified, missing, disproven or unsupported, and flag unreachable outcomes and missing branches. A mapping alone SHALL NOT count as verification.
5. The policy investigator SHALL classify each finding as an inherited defect, migration defect, approved change, unresolved or compliant. An approved change SHALL require a business-owner approval.
6. Mutation testing SHALL use disposable mutants, a bounded reproducible set and batched execution. Killed, survived, invalid and timed-out mutants SHALL be reported separately, and the score's denominator SHALL be stated.
7. The Proof Passport SHALL be reproducible and integrity-hashed, include a standalone verifier, and never claim unconditional safety.
8. Hardening: Java static state SHALL NOT leak between cases, and rebuilt worker images SHALL invalidate evidence.
