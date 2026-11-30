# Phase 1 requirements: RebirthProof core

1. **Secure upload**: WHEN a user uploads a source file or ZIP THEN the system SHALL enforce request, per-file, total
   and entry-count limits, reject traversal, absolute paths, symlinks, encrypted entries, binary content and
   suspicious compression ratios, and skip non-allow-listed extensions with a report.
2. **Legacy Autopsy**: The system SHALL produce a file inventory (path, language, lines, size, sha256), COBOL line
   classes, complexity metrics (paragraphs, statements, cyclomatic complexity, nesting, data items) and a
   supported-syntax report (first blocker with location plus lexical findings).
3. **Parser**: The system SHALL parse the documented subset with source locations and SHALL reject anything else
   with a line and column.
4. **Business DNA**: The system SHALL extract rules with ID, condition, plain-English meaning, precedence, actions,
   source evidence (file, lines, snippet), criticality and review status; review status SHALL persist across re-analysis.
5. **Conversion**: The system SHALL deterministically translate supported COBOL to self-contained Python using
   Decimal fixed-point semantics, with a source-to-target line mapping; code and mapping SHALL be downloadable.
6. **Digital Twin**: WHEN asked THEN the system SHALL execute the original COBOL (GnuCOBOL) and a candidate Python
   program independently on identical stdin in isolated workers and compare actual outputs.
7. **Differential testing**: The system SHALL generate reproducible (seeded, hashed) boundary-value, invalid-input
   and random cases, report all mismatches and a simplest counterexample.
8. **Isolation**: Untrusted code SHALL run only in workers with no network, credentials, host access or Docker
   socket, under CPU, memory, time and output limits; otherwise only bundled trusted samples may run.
9. **AI (optional)**: Bedrock assistance SHALL be off by default, use structured outputs, bounded retries, and cache by
   source hash, model and prompt version.
10. **Persistence**: Projects, files, artifacts, rules, reviews and runs SHALL persist in SQLite.
11. **Acceptance**: For the bundled wholesale billing sample the system SHALL automatically find that quantity 100 at
    unit price 100.00 (tax and freight off) yields TOTAL 9000.00 in COBOL and 10000.00 in the faulty migration.
