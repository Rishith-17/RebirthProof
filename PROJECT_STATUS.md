# RebirthProof: project status

**Phase 1.5 (multi-target) is complete and was verified on 2026-11-30.** All 64 tests pass: the 47 from Phase 1 plus 17 new ones. Phase 2 has not started.

## Architecture
- `backend/app` (FastAPI, stdlib sqlite3 in `data/rebirthproof.db`, sources in `data/projects/<id>/src`)
  - `uploads.py`: limits (2 MB request, 1 MB/file, 20 MB ZIP total, 500 entries, ratio ≤100), traversal, symlink and encryption checks, extension allow-list (now includes `.java`)
  - `cobol/lexer.py`, `cobol/parser.py`: fixed-format subset to a dict AST with locations; unsupported syntax is rejected with line and column ([docs/COBOL_SUBSET.md](docs/COBOL_SUBSET.md))
  - `autopsy.py`, `rules.py`: inventory, metrics and supported-syntax report; Business DNA rules
  - `cobol/translator.py` + `cobol/runtime.py`: Python target (v1.1.0; division now follows GnuCOBOL)
  - `targets/`: `TargetAdapter` interface and registry (python, java; csharp, typescript, go and rust are listed as planned), `java_translator.py` + `JavaRuntime.java.txt` (BigDecimal), `recommend.py` ([docs/TARGETS.md](docs/TARGETS.md))
  - `twin.py` + `service.py`: target-independent Digital Twin (`candidate` = `generated:<target>` or `file:<id>`), seeded cases with a recorded hash, counterexample ranking, per-run evidence and staleness checks, benchmark
  - `sandbox.py` → `worker/`. The images are `rebirthproof-worker:1` (GnuCOBOL 3.1.2, Python 3.11) and `rebirthproof-java-worker:1` (OpenJDK 17.0.21, trusted `Harness`). Both run with the same flags: `--network none --read-only --cap-drop ALL no-new-privileges`, uid 65534, 512 MB memory, 1 CPU, 64 PIDs, tmpfs, read-only job mount, no env vars, no Docker socket. Per case, every worker enforces a 2 s wall limit and a 64 KB output cap. Python and COBOL also get a 2 s CPU limit and a 128 MB address-space limit; the JVM is bounded by `-Xmx256m` plus the container limit instead.
  - `ai.py`: optional Bedrock; unchanged from Phase 1
- `frontend/` (React 19, TS, Vite 7, Tailwind 4): adds a target selector (planned targets are disabled), a recommendation panel, Java candidates in the Digital Twin, a benchmark table and run evidence/staleness
- `samples/wholesale/`: `WHLBILL.cbl`, `faulty_migration_whlbill.py`, `FaultyMigrationWhlbill.java` (both fixtures are labelled and use `> 100`)
- `.kiro/`: steering, specs `phase1-core` and `phase1-5-multi-target`, and change-aware hooks

## Commands
- Launch: `powershell -ExecutionPolicy Bypass -File run.ps1`, then open http://127.0.0.1:8000. The script builds both worker images and the UI if they are missing.
- Full test suite (manual, run at phase completion): `python scripts/targeted_tests.py --full`
- Targeted tests (what the hooks run): `python scripts/targeted_tests.py`
- Rebuild workers: `docker build -t rebirthproof-worker:1 worker` and `docker build -t rebirthproof-java-worker:1 -f worker/Dockerfile.java worker`

## Measured verification (seed 20261130, 1001 cases, `test_full_dataset_...`)
| Candidate vs GnuCOBOL | Cases | Mismatches |
|---|---|---|
| Generated Python | 1001 | 0 |
| Generated Java | 1001 | 0 |
| Faulty Python fixture | 1001 | 48, all at `IN-QTY=100` |
| Faulty Java fixture | 1001 | 48, all at `IN-QTY=100` |

For both faulty fixtures, the simplest counterexample is: S, qty 100, price 100.00, tax N, freight N. COBOL gives `TOTAL=9000.00` and the fixture gives `10000.00`. Zero mismatches means the target matched on the tested inputs only.

## Semantic investigation (item 10, against real cobc 3.1.2)
- **Uninitialised edited fields:** they display as MOVE ZERO. Five pictures were checked, and GnuCOBOL, Python and Java produce identical output.
- **Division:** Phase 1's 40-significant-digit rule mismatched GnuCOBOL on 170 of 206 experiment cases. Both runtimes now truncate the quotient at `max(sa - sb, 0) + 38` decimals, and `+`, `-` and `*` are exact. The check covers 258 cases, including divide-by-zero (fields left unchanged), ROUNDED, and chained `/` and `*`, with 0 mismatches for Python and Java. The sample program has no division, so its results did not change.

## Benchmark (demo program, 1001 cases × 3 repeats, measured 2026-11-30 on this machine)
Each value is the median of the 3 runs, with min–max in brackets. The definitions are stored with each result.

| Metric | COBOL | Python | Java |
|---|---|---|---|
| host wall per `docker run` (ms) | 9269 (8823–9319) | 20538 (18725–22320) | 3063 (3022–3171) |
| container round trip, no-op (ms) | 673 (665–680) | 565 (547–1309) | 557 (554–568) |
| compile (ms) | 195 (182–261) | none | 1259 (1244–1327) |
| first case (ms) | 7.35 | 22.5 | 4.70 |
| median case latency (ms) | 6.59 | 19.3 | 0.424 |
| peak RSS, compile (KB) | 30464 | none | 80012 |
| peak RSS, execution (KB) | 10144 | 10460 | 51752 |

The case latencies are not like-for-like. COBOL and Python start a fresh process per case. Java runs every case inside one warm JVM and excludes the first 50 cases. Peak RSS comes from wait4.

## Unsupported constructs
- Everything listed in docs/COBOL_SUBSET.md is still rejected with a line and column.
- Java additionally rejects `**` whose exponent is not a non-negative integer literal. Python supports it.

## Known limits and blockers
- Java has no per-case CPU or address-space rlimit. It is bounded by the 2 s wall time, `-Xmx256m` and the container memory limit.
- Non-ASCII stdin is handled consistently but has not been compared against GnuCOBOL.
- The Bedrock and Strands paths are still tested only with a test double, because no credentials are configured.
- `image_id` is cached for the lifetime of the server process. After rebuilding a worker, restart the server so the staleness checks see the new image.

## Remaining tasks (later phases, not started)
- C#, TypeScript, Go and Rust targets; Spring Boot or other framework packaging (the extension point is `run(...)`)
- Broader COBOL coverage: COPY, OCCURS, REDEFINES, files, COMP-3, SIZE ERROR
- AI-assisted suggestions for unsupported constructs; auth; CI; containerised backend
