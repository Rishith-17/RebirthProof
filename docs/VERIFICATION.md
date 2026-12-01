# Advanced verification (Phase 2)

Every capability below records what it measured and its limits. None of them proves whole-program correctness.

## 1. Bug hunting (`app/hunt.py`, `POST /api/projects/{id}/hunt`)
- **Case sources:** the Phase 1 boundary and invalid cases, Hypothesis examples (fixed seed, no example database), precision cases (inputs whose products with program constants land exactly on a half cent, plus decimal edge values) and seeded random cases. There is one batched worker run per side.
- **Outcomes, kept separate:** `match`, `behavioral-mismatch`, `execution-error`, `timeout`, `unsupported-semantics` (runtime data error), `original-error` and `original-timeout`.
- **Each finding stores:** the inputs, expected and actual stdout, the differences, the affected rules (from a trace of the case through the independent COBOL interpreter, with on-boundary rules ranked first) and the candidate source lines. Source lines come from the translator mapping for generated code, and from literal matching (labelled heuristic) for uploaded code.
- **Minimisation:** greedy, up to 4 rounds of batched reruns. A simpler input must still be a behavioural mismatch.

## 2. Mathematical verification (`app/verify/`, `POST /api/projects/{id}/formal`)
There are three independent front-ends, and the engine checks them against each other:

| Front-end | What it reads |
|---|---|
| `cobol_sym.py` | the parser AST directly; it does not use either translator |
| `py_sym.py` | the candidate's actual Python source (`ast`) |
| `java_sym.py` | the candidate's actual Java source (`javalang`) |

A generated candidate's embedded runtime is modelled only if it is byte-identical to the audited runtime. Otherwise its source must be interpretable on its own terms, or the result is UNSUPPORTED.

- **Engine:** exploration with path conditions in Z3. Products are replaced by shared variables with interval bounds, and a pair query runs exact (nonlinear) arithmetic only if the linear abstraction is satisfiable. Formatting of the form `Z*9+.9+` is replaced by a canonical form only after Z3 proves the two equal over the field's full range (bit-vector encoding).
- **Verdicts:**
  - `SAT`: a counterexample exists, and real GnuCOBOL and candidate execution confirmed it. If execution doesn't confirm it, the verdict becomes UNKNOWN.
  - `UNSAT`: no differing output exists within the declared domain.
  - `UNKNOWN`: the solver was inconclusive or a limit was hit.
  - `UNSUPPORTED`: some feasible input exercises semantics the engine can't model faithfully.
- **Modelled:** non-negative fixed-point `+ - *`, truncation, ROUNDED (half up), `quantize`/`setScale`, `.Nf` formatting, edited pictures, 88-levels, IF/EVALUATE/PERFORM (no loops), fixed-width input and exact stdout.
- **UNSUPPORTED:** division, exponentiation, loops, negative stores, high-order truncation, Decimal context overflow, and any statement or call outside the subsets.
- **Recorded for each run:** the domain, assumptions, path formulas, solver version, timeout, path limit, source and candidate hashes, and the outputs checked. Results are cached by those inputs.

## 3. Self-healing (`app/repair.py`)
- **Localisation:** the bug hunt's on-boundary rule is mapped to candidate lines.
- **Repair candidates:** relational-operator and constant mutations on those lines, ranked so the operator that matches the legacy rule comes first.
- **Testing each patch:** at most 2 attempts per defect. Each patch reruns the failing cases, the 1001-case differential regression and the symbolic check.
- **Storage:** each patch is a versioned `repair:<id>` candidate. The original COBOL and uploaded files are never changed.
- **Acceptance:** requires `POST .../repairs/{id}/decision` with a named approver.
- **Bedrock fallback:** optional, with schema validation, a cache and bounded retries. It is disabled without configuration, and its output goes through the same tests.

## 4. Ghost Rule Detector (`app/ghost.py`, `GET /api/projects/{id}/coverage`)
Each rule gets one state:

| State | Meaning |
|---|---|
| `disproven` | a mismatch sits on the rule's boundary |
| `missing` | the rule executes in mismatching cases, feeds a differing output, and none of its literal values appear in the candidate |
| `formally-verified` | the bounded check returned UNSAT for this exact candidate |
| `tested` | matching tests exercised every reachable outcome of the rule |
| `mapped` | the rule is linked to candidate code only. This is **never** counted as behavioural evidence |
| `unsupported` | the symbolic engine couldn't model it and there is no test evidence |
| `discovered` | extracted from the COBOL, with no further evidence |

Flags mark outcomes Z3 shows can never occur within the domain, outcomes no test exercised, and EVALUATE statements without WHEN OTHER. Each rule links COBOL lines, candidate lines, covering and failing cases, and the formal result.

## 5. Legacy Bug Investigator (`app/policy.py`)
- **Policy files:** a policy is a JSON file with `when` / `expect` assertions written from the business policy, not from the code. Assertions are parsed against an AST whitelist (and/or/not, comparisons, `+ - *`, `round2`/`min`/`max`/`abs`) and never passed to `eval`.
- **Classifications:**
  - `inherited-legacy-defect`: the original violates the policy and the candidate reproduces it exactly.
  - `migration-defect`: the original complies and the candidate violates.
  - `approved-intentional-change`: the original violates, the candidate complies, and a business owner approved it.
  - `unresolved`: anything else.
  - `compliant`: neither violates.
- **Approval:** only the `business-owner` role can approve an intentional change, and a note is required.

## 6. Mutation testing (`app/mutate.py`, `app/mutation.py`)
- **Operators:** ROR (relational), AOR (arithmetic), CRP (constants, including `Decimal("…")`, `bd("…")` and `new BigDecimal("…")` literals) and NEG (negate an `if` condition). Generated programs are mutated only in their procedure region.
- **Mutant set:** a reproducible seeded sample, capped. All mutants run in **one** isolated container per target (`sandbox.run_variants`). The oracle is real GnuCOBOL output.
- **Score:** `killed / (killed + survived)`. Invalid (compile or parse failure) and timed-out mutants are reported separately and left out of the denominator. Survivors may be equivalent mutants. Results are cached by candidate hash, mutant hash, suite hash and configuration hash.

## 7. Proof Passport (`app/passport.py`, `scripts/verify_passport.py`)
- **JSON contents:** the sources and hashes, toolchain and worker image IDs, rule states and evidence chains, differential inputs with actual outputs (candidate outputs stored as hashes, full text kept for mismatches), the symbolic result with formulas, domain and assumptions, mutation results, policy results, repairs and approvals, freshness, unresolved risks and reproduction commands. It also includes a content hash over the canonical JSON.
- **Report:** a Markdown version for people to read.
- **`verify_passport.py`:** checks every hash using only the standard library. `--rerun` re-executes the recorded cases in the workers, and `--symbolic` reruns Z3.

## Hardening
- **Java isolation:** each Java case loads the candidate in a fresh class loader, so static state can't leak between cases (`test_java_static_state_does_not_leak_between_cases`). JVM-wide state such as system properties, the default Locale and non-daemon threads is not reset. Per-case CPU and memory are limited only by the wall timeout, the heap cap and the container limit.
- **Image IDs:** `sandbox.image_id` is no longer cached, so a rebuilt worker changes every configuration hash immediately.
- **Process limit:** the driver no longer sets RLIMIT_NPROC. It counts all uid-65534 processes across containers, which made `cobc` fail silently when workers ran in parallel. The per-container `--pids-limit 64` still applies.
