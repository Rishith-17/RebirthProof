# Phase 3: enterprise intelligence

1. The dependency graph SHALL be derived from the parser AST only, provide change-impact analysis and source navigation, and infer no edges for unparsed external modules.
2. Ask Your Legacy SHALL ground every answer in validated citations (file and line range, or an evidence record), treat uploaded text as untrusted data, and work without AI credentials.
3. Generated documentation SHALL come from analysis artifacts, list unresolved and unsupported behaviour, and become stale when the source or evidence changes.
4. The planner SHALL recommend replace, repair, review or retire from recorded evidence, give a dependency-aware order, and state its assumptions. It SHALL produce no savings estimates.
5. The security scan SHALL separate confirmed findings from suggestions, redact secrets everywhere, and claim no CVE coverage.
6. API wrappers SHALL validate requests against generated contracts and execute only through the isolated adapters. An OpenAPI document SHALL be provided.
7. Generated forms SHALL come from the schemas, call real isolated execution for both targets, and contain no hard-coded outputs.
8. Surviving mutants SHALL be investigated within bounds and classified as detected, equivalent-within-model or unresolved. Inputs that tell a mutant apart SHALL be validated by execution before they are added to the regression cases.
9. Jobs SHALL report progress, support cancellation that stops their workers, enforce bounded concurrency and time budgets, and reuse cached evidence. Quick mode SHALL be labelled as sampled. Uploaded Java SHALL never share a JVM with other cases.
10. The AI workflow SHALL use deterministic tools within a budget and require citations from tool results. AI status SHALL be reported truthfully.
