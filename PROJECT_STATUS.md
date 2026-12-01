# RebirthProof: project status

**Phase 2 (advanced verification) is complete. The full suite passed on 2026-12-01: 87/87 tests, made up of the 64 earlier tests (unchanged) and 23 new ones.** Phase 3 has not started.

## Architecture
- **Phase 1/1.5:** uploads, autopsy, parser, Business DNA rules, Python and Java adapters, Digital Twin, benchmark, isolated Docker workers. See [docs/TARGETS.md](docs/TARGETS.md) and [docs/COBOL_SUBSET.md](docs/COBOL_SUBSET.md).
- **Phase 2:** [docs/VERIFICATION.md](docs/VERIFICATION.md)
  - `app/verify/`: Z3 engine (`smt.py`, `sym.py`) with independent front-ends. `cobol_sym.py` reads the parser AST, `py_sym.py` reads the Python candidate source, and `java_sym.py` reads the Java candidate source. Results are cached and persisted by `app/formal.py`.
  - `app/hunt.py`: bug hunt (boundary, Hypothesis, precision, invalid and random cases), outcome classes, rule attribution, minimisation
  - `app/mutate.py` and `app/repair.py`: deterministic repair (at most 2 attempts), versioned `repair:<id>` candidates, approvals, `accepted:<target>`
  - `app/ghost.py`: rule states with an evidence chain from rule to source to test
  - `app/policy.py` + `samples/payroll/`: independent policy assertions and defect classification
  - `app/mutation.py`: batched mutant execution (`sandbox.run_variants`), cache
  - `app/passport.py` + `scripts/verify_passport.py`: Proof Passport and standalone verifier
- **Frontend:** a new **Verification** tab with 7 panels and a **Payroll demo** button
- **Hardening:**
  - The Java harness loads each case in a fresh class loader.
  - `image_id` is no longer cached.
  - The driver no longer sets RLIMIT_NPROC (the per-container `--pids-limit` still applies). RLIMIT_NPROC counts processes across all containers, and it made `cobc` fail silently when workers ran in parallel.

## Commands
- Launch: `powershell -ExecutionPolicy Bypass -File run.ps1`, then open http://127.0.0.1:8000
- Full suite: `python scripts/targeted_tests.py --full` (about 11 minutes on this machine). Targeted tests: `python scripts/targeted_tests.py`
- Verify a passport: `python scripts/verify_passport.py passport.json [--rerun [--symbolic]]`
- Dependencies: `python -m pip install -r backend/requirements.txt` (adds `z3-solver`, `javalang`)

## Measured results (this machine, 2026-12-01; demo seed 20261130)
**Bug hunt** (faulty Python fixture): 1212 cases (896 boundary, 186 Hypothesis, 25 precision, 5 invalid, 100 random). There were 49 behavioural mismatches and 0 errors or timeouts. The minimal counterexample is S/100/100.00/N/N, giving TOTAL 9000.00 vs 10000.00 and pointing at rule BR-012 `IN-QTY >= 100`. The run took about 122 s.

**Symbolic checks** (z3 5.4.1; 37×37 paths; timeout 20 s per query):

| Candidate | Result | Time |
|---|---|---|
| Faulty Python | SAT, IN-QTY=100, confirmed by execution | 15–25 s |
| Faulty Java | SAT, IN-QTY=100, confirmed by execution | about 16 s |
| Corrected Python fixture | UNSAT | about 45 s |
| Corrected Java fixture | UNSAT | about 14 s |
| Generated Python | UNSAT | 20–44 s |
| Generated Java | UNSAT | 14–78 s |

Solver domain: customer type, tax flag and freight flag each range over {S/P or Y/N, plus one invalid marker}. IN-QTY is any 5 digits (0..99999), and IN-UNIT-PRICE is any 7 digits (0..99999.99). Numeric input is digits only.

**Repair:** for both Python and Java, one minimal patch was found on the first attempt, changing `> 100` to `>= 100`. All 49 failing cases now match, the 1001-case regression has 0 mismatches, and the symbolic check returns UNSAT. Python took about 176 s and Java about 119 s.

**Ghost rules** (payroll):
- Incomplete Python migration: 16 tested, 2 missing (night-premium rules BR-012 and BR-013), 1 discovered.
- Z3 shows two outcomes can never occur within the domain: the TRUE outcome of the digits-only NUMERIC check, and the TRUE outcome of the dead `IN-HOURS > 200` check.
- Generated Java: all 19 rules formally verified.

**Policy** (payroll, 414 cases): the original violates POL-OT-1 on 41 of its 51 applicable cases. Generated Python and Java match the original on 414/414 cases, so POL-OT-1 is classified as an **inherited legacy defect**. The proposed 1.2 → 1.5 correction stays `unresolved` until a business owner approves it, and then becomes `approved-intentional-change`.

**Mutation** (30 mutants sampled from 43, 200-case suite):

| Target | Killed | Survived | Invalid / timed out | Score | Run time |
|---|---|---|---|---|---|
| Generated Python | 29 | 1 (constant 500 → 501) | 0 / 0 | 0.9667 | 163 s, one container (cached rerun 4.9 s) |
| Generated Java | 29 | 1 (`<` → `<=`) | 0 / 0 | 0.9667 | 191 s (cached rerun 6.3 s) |

Both survivors point to an untested boundary near 500.

**Proof Passport** (approved Java repair): the verifier passed every check. Hashes match, the 1001/1001 recorded outputs reproduce, and the symbolic UNSAT reproduces.

## Limitations and blockers
- **Symbolic engine scope:** it covers only the subset in docs/VERIFICATION.md. Division, exponentiation, loops, negative values and high-order truncation return UNSUPPORTED. Hand-written candidates must stay within the interpretable Python/Java subset, otherwise they are UNSUPPORTED. UNSAT holds only for the declared domain.
- **Heuristic source mapping:** for uploaded candidates it is literal matching and is labelled as heuristic. The `missing` state is an inference from mismatches plus absent literals.
- **Equivalent mutants:** survivors are not checked for equivalence automatically.
- **Java shared JVM:** JVM-wide state (system properties, Locale, threads) is not reset between cases.
- **Bedrock / Strands:** **live integration is unverified**, because no model ID or AWS credentials are configured. The repair fallback and the explanations are tested only with test doubles.
- **Benchmark:** the Phase 1.5 methodology is unchanged. Warm-JVM and cold-process per-case latencies are labelled as not comparable.

## Remaining tasks (later phases, not started)
- More targets (C#, TypeScript, Go, Rust), framework packaging, broader COBOL (COPY, OCCURS, files, COMP-3), symbolic division and loops, premium UI, auth, CI
