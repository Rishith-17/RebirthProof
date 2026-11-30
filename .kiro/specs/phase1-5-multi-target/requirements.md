# Phase 1.5: multi-target modernization

1. A `TargetAdapter` interface SHALL cover generation, mapping, compilation, isolated execution, output normalisation and capabilities. The Phase 1 Python translator SHALL be registered unchanged.
2. Java SHALL be a fully working target for the whole subset. It SHALL use BigDecimal, produce readable standalone source, and compile and run in an isolated Java worker.
3. The UI SHALL offer only available targets, show C#, TypeScript, Go and Rust as planned, and recommend a target deterministically.
4. Differential verification SHALL be target independent. Python and Java SHALL each match GnuCOBOL on the 1001-case dataset, and the faulty Python and Java fixtures SHALL show the quantity-100 mismatch.
5. A benchmark SHALL record only measured compile time, container round trip, case latency and peak RSS, over repeated runs of the same workload.
6. Runs SHALL persist the target, toolchain versions, source and candidate hashes and a configuration hash. A result SHALL be reported as stale when any of these change.
7. Edited-field initialisation and repeating-decimal division SHALL be established against real GnuCOBOL, or the affected constructs rejected.
8. Hooks SHALL run only the tests affected by changes, without running the same check twice. The full suite SHALL be available as a manual command.
