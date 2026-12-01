# Phase 2 design and correctness properties

```
hunt.py ──► service._execute (batched GnuCOBOL + candidate) ──► classify / attribute (cobol_sym trace) ──► minimise
formal.py ─► verify/smt.py ─► cobol_sym (AST)  ┐  explore paths, Z3 pairwise output-difference
                              py_sym / java_sym ┘  ──► SAT → smt.validate (real execution)
repair.py ─► hunt (failing cases + rule mapping) ─► mutate.py candidates (≤2) ─► retest + differential + formal ─► approval
ghost.py ──► latest run + formal result + cobol_sym traces + def-use map ─► rule states
policy.py ─► JSON assertions (AST whitelist) on original and candidate outputs ─► classification
mutation.py ─► mutate.py ─► sandbox.run_variants (one container) ─► oracle comparison, cache
passport.py ─► all of the above ─► canonical JSON + sha256 + report; scripts/verify_passport.py
```

## Correctness properties (each with the test that checks it)
- **P1, independence.** The symbolic original comes from the parser AST, never from translator output. A candidate's semantics come from its own source. A tampered runtime makes the candidate untrusted (`test_generated_runtime_must_be_byte_identical`).
- **P2, soundness of UNSAT.** Branch feasibility and the first pass of each pair check use a sound linear over-approximation of products. Exact checking is used only when that pass is satisfiable. Formatting canonicalisation requires a Z3 proof over the full field range, and any feasible violated side condition gives UNSUPPORTED (`test_unmodellable_semantics_are_unsupported`).
- **P3, SAT validity.** Every SAT is re-executed, and an unconfirmed SAT is reported as UNKNOWN (`test_faulty_fixtures_sat_with_quantity_100_validated_by_execution`).
- **P4, repair safety.** Originals are unchanged, repairs need approval, and accepted means approved (`test_hunt_repair_approve_and_passport`).
- **P5, mapping is not verification.** With no behavioural run, every state is mapped, missing or discovered (`test_ghost_rules_missing_unreachable_and_mapping_not_verification`).
- **P6, mutation honesty.** The denominator excludes invalid and timed-out mutants, the accepted candidate is unchanged, and the cache is consistent (`test_mutation_*`).
- **P7, passport integrity.** Any change to an artifact fails the verifier (`test_hunt_repair_approve_and_passport`).
- **P8, Java case isolation.** Static state is not shared between cases (`test_java_static_state_does_not_leak_between_cases`).
- **P9, fresh evidence.** The image ID is read on every call, so the configuration hash changes when an image is rebuilt (`test_image_id_is_not_cached`).
