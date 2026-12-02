# RebirthProof benchmark (measured)

- **Run date:** 2026-12-02, on a fresh, empty `RP_DATA_DIR`, against the HTTP API with Docker workers (GnuCOBOL 3, Python 3, OpenJDK 17).
- **Raw results:** [`benchmark.json`](benchmark.json), which records seeds, case-set hashes, durations and the patch.
- **Reproduce:** start a server on an empty data dir, then run `python scripts/benchmark_report.py http://127.0.0.1:8018`. Total wall time was about 14 minutes.

Evidence kinds:
- **Seeded:** a deliberately faulty fixture shipped with the samples. Finding it shows detection; it is not a discovery.
- **Naturally discovered:** a real defect in RebirthProof itself, found during development.
- **Tested inputs:** differential or replay evidence covering only the executed cases.
- **Bounded symbolic:** a Z3 result that holds only inside the declared domain and assumptions.
- All data is synthetic. None of these results claims whole-program correctness.

| # | Check | Kind | Result |
|---|---|---|---|
| 1 | Generated Python vs GnuCOBOL (WHLBILL) | tested inputs | **0 / 1001** mismatches (seed 20261130, case set `8724747e…`) |
| 1 | Generated Java vs GnuCOBOL | tested inputs | **0 / 1001** mismatches (same case set) |
| 2 | Faulty Python and Java migrations | seeded | **48 / 1001** mismatches each |
| 2 | Single input: qty 100 × 100.00 | seeded | COBOL `TOTAL=9000.00`, faulty `TOTAL=10000.00` |
| 2 | Bug hunt, faulty Python | seeded | 1212 cases (896 boundary, 186 Hypothesis, 25 precision, 5 invalid, 100 random): **49** behavioural mismatches |
| 2 | Minimal counterexample | seeded | `S, 100, 100.00, N, N`: DISCOUNT-RATE 0.10→0.00, DISCOUNT 1000.00→0.00, NET and TOTAL 9000.00→10000.00. Rule **BR-012 `IN-QTY >= 100`** |
| 2 | Deterministic repair | seeded | `elif qty > 100` → `elif qty >= 100` (one ROR operator patch). Failing cases 49/49 now match; regression **0 / 1001**; symbolic **UNSAT**. Status `proposed` (needs a named reviewer) |
| 3 | Z3, generated Python | bounded symbolic | **UNSAT** over IN-QTY 0..99999, IN-UNIT-PRICE 0..99999.99, categorical flags and invalid markers (33.4 s); no unsupported constructs |
| 3 | Z3, faulty Python | bounded symbolic | **SAT**. Counterexample `P, 100, 0.01, Y, Y`, confirmed by real GnuCOBOL and candidate execution |
| 4 | Numerical precision | naturally discovered | Phase 1 division used 40 significant digits; GnuCOBOL truncates at `max(sa−sb,0)+38` decimal places. Both runtimes were fixed and are guarded by 258 cobc cases. The hunt above includes 25 precision cases |
| 5 | Mutation testing, generated Python, 30 mutants | tested inputs | Before: killed 29, survived **1** (score 0.9667, 200-case suite). Adaptive investigation: 1 survivor, `detected-by-new-test`, 1 regression case added. After: killed 30, survived **0** (score 1.0, 201 cases) |
| 6 | Payroll policy HR-PAY-2026-03, 414 cases | synthetic policy | Legacy violates POL-OT-1 on 41/51 applicable cases. Generated Python matches the legacy on 414/414 cases, so it is an **inherited-legacy-defect**, not a migration bug. The incomplete hand migration matches on 301/414 cases: POL-NIGHT-1 is a **migration-defect** and POL-OT-1 is `unresolved` |
| 7 | Inventory replay, 134 synthetic transactions | seeded | Generated Python: **0** discrepancies. Faulty reorder fixture (`<` vs `<=`): **12** discrepancies, first at I00002 |
| 8 | Database migration, 251 rows | synthetic data | 247 migrated, 4 rejected with reasons; self-reconciliation **RECONCILED** |
| 8 | Corrupted external copy | seeded | **DISCREPANCIES-FOUND**: account 123 balance 494.52 → 494.53. Money total 3101691.63 vs 3101691.64 (exact Decimal) |
| 9 | Billing history replay, 250 synthetic 2025 transactions, faulty Python | seeded | **29** discrepancies; observed net TOTAL difference **14454.89** (observed only, no projection) |
| 10 | Proof Passport, generated Python | integrity | `verify_passport.py` hash check **PASS**; `--rerun` (recorded cases re-executed in Docker) **PASS**. 4 unresolved risks listed; release gates not ready (no approval or security scan recorded) |

Durations, in seconds:

| Section | Time |
|---|---|
| Differential, both targets | 62.8 |
| Counterexample hunt and repair | 228.9 |
| Z3 | 48.7 |
| Mutation and adaptive | 293.7 |
| Payroll | 25.8 |
| Inventory replay | 151.5 |
| Data reconciliation | 0.1 |
| Billing replay | 12.6 |
| Passport and rerun | 43.2 |

Not measured here: execution-speed comparisons. The Studio benchmark measures those separately, and its cold-process vs warm-JVM caveat applies.
