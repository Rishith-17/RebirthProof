# Raising COBOL from the dead, with receipts: building RebirthProof in Kiro for Kiroween 2026

Most modernization demos stop when the new code compiles. RebirthProof starts there. Its rule, written into a Kiro steering file on day one, is that a migration counts only when the original COBOL and the new code have been executed independently on identical inputs and their real outputs compared. The product never reports a metric that was not measured.

## Spec first, then code
Each phase began as a Kiro spec. Phase 1 covered the parser, rules, Python translation and the Digital Twin. Later phases added Java, verification, enterprise features, business features and the UI. The requirements use SHALL statements; the specs contain 47 of them. The design documents name correctness properties that tests check. For example, the symbolic model of the original must come from the parser AST and never from translator output, so a translator bug cannot verify itself.

## The bug the spec made us find
The multi-target spec included one requirement that looked like paperwork: repeating-decimal division SHALL be established against real GnuCOBOL, or the construct rejected.

We wrote the investigation as a test that runs `cobc` inside the isolated worker. It showed our Phase 1 rule was wrong. We had used 40 significant digits, but GnuCOBOL truncates the quotient at `max(sa − sb, 0) + 38` decimal places (`cob_decimal_div`). Both the Python Decimal and Java BigDecimal runtimes now emulate this, and 258 cobc cases guard it. Without the requirement, the mismatch would have surfaced as a "migration defect" in somebody's payroll.

## Hooks that keep you honest
Two Kiro hooks run `scripts/targeted_tests.py`, one on file save and one when the agent stops. The script maps changed files to the affected test modules, stamps what it checked, and takes a lock so the hooks never run twice or overlap. The full suite (144 backend tests) runs explicitly at the end of each phase.

## Evidence you can hold in your hand
On the bundled wholesale sample, generated Python and Java each show 0 mismatches against GnuCOBOL across 1001 tested cases. A seeded faulty migration (`qty > 100` instead of `>= 100`) is caught live: COBOL prints `TOTAL=9000.00`, the migration `10000.00`. The bug hunt minimises the failure to one input and links it to rule BR-012. The self-healing step proposes the one-operator fix and has to earn it: 49/49 failing cases fixed, 0/1001 regressions and Z3 UNSAT, all before a named reviewer can accept it.

Everything ends up in a Proof Passport. An independent script re-hashes it and can re-run the recorded cases in Docker.

## A Halloween UI that doesn't lie
"Project Lazarus" is a reconstruction chamber: a fragmented cube that assembles when code is really generated and turns only while a real request is in flight. A containment lock opens only when the release gates report ready. A design-system steering file states the rule: motion and colour must reflect API data, crimson only for real failures, no aggregate correctness percentage.

## What we would tell another builder
Write the uncomfortable requirement down. "Establish it against the real thing" cost an afternoon and found the most important numerical bug in the project.
