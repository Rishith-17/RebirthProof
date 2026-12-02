# Demo script (target 2:50)

Setup:
- Run `run.ps1` on a machine with the Docker images built.
- Run the expensive steps once beforehand: bug hunt, repair, mutation and adaptive tests. The video then shows them as **recorded evidence**, labelled with their age.
- Live steps: loading the demo, conversion, and single side-by-side runs. Each takes 1–8 s, measured in the e2e suite.

| Time | Screen / action | Narration |
|---|---|---|
| 0:00 | Entry screen, then **Begin Resurrection** | "Dead code, living business. RebirthProof reconstructs COBOL in Python or Java, and proves only what it actually ran." |
| 0:12 | Studio: COBOL on the left; click **Resurrect to Python**; the cube assembles | "Deterministic translation, no AI, with a line-level source map. Click a COBOL line to trace it." |
| 0:30 | **Business DNA**: rule BR-012 `IN-QTY >= 100` | "Business rules are recovered from the source with evidence and criticality." |
| 0:40 | Studio: switch the target to **Java**, then back to Python | "Same program, BigDecimal Java. Both match GnuCOBOL on 1001 recorded cases." |
| 0:50 | Candidate `faulty_migration_whlbill.py`, qty 100, price 100.00, **Run both** | "Live: real GnuCOBOL says 9000.00; the hand migration says 10000.00. A discount was lost at exactly 100." |
| 1:10 | **Investigate in Verification Lab**: the case file | "Recorded hunt, labelled with its age: 1212 cases, a minimal counterexample, and rule BR-012 on the boundary." |
| 1:25 | Repair review: before/after diff, approve as a named reviewer | "A one-operator patch: 49 of 49 failing cases fixed, 0 of 1001 regressions, Z3 UNSAT. A typed name is a demo identity, not authentication." |
| 1:45 | Palette → **Load payroll** → Legacy policy defects → **Evaluate** (about 35 s live; start it early or cut the wait) | "Payroll pays overtime at 1.2, but the policy says 1.5. The migration copies the legacy exactly, so this is an inherited defect, not a migration bug." |
| 2:05 | Mutation experiment and Adaptive tests (recorded) | "One mutant survived the tests. Adaptive testing found an input that kills it; the score went from 0.9667 to 1.0." |
| 2:20 | **Proof Passport**: cover and download | "A hash-sealed dossier of the evidence and the unresolved risks. It is explicitly not a safety certificate." |
| 2:30 | Terminal: `python scripts/verify_passport.py passport.json --rerun` → PASS | "Anyone can re-check the hashes and re-run the recorded cases." |
| 2:40 | `.kiro/` folder: specs, steering, hooks | "Built in Kiro: spec requirements found a real GnuCOBOL division-precision mismatch, and hooks re-ran the affected tests on every save." |
| 2:50 | End | |

Rehearsal: the same path is automated by `frontend/e2e/01-wholesale-demo.spec.ts`, which runs the live parts in about 25 s, and by specs 03–05 for the repair, passport and payroll steps.
