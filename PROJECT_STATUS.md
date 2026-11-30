# RebirthProof: project status

**Phase 1: complete and verified on 2026-11-30.** 47/47 tests pass, including Docker worker tests.

## Architecture
- `backend/app` (FastAPI, stdlib sqlite3 in `data/rebirthproof.db`, sources in `data/projects/<id>/src`)
  - `uploads.py`: limits (2 MB request, 1 MB/file, 20 MB ZIP total, 500 entries, ratio ≤100), traversal, symlink and encryption checks, extension allow-list
  - `cobol/lexer.py`, `cobol/parser.py`: fixed-format subset to a dict AST with locations; unsupported syntax is rejected with line and column ([docs/COBOL_SUBSET.md](docs/COBOL_SUBSET.md))
  - `autopsy.py`: inventory, language detection, line classes, metrics, supported-syntax report
  - `rules.py`: Business DNA (ID, fingerprint, condition, English meaning, precedence, actions, evidence, criticality, review)
  - `cobol/translator.py` + `cobol/runtime.py`: deterministic Python output with an embedded Decimal runtime, plus a line mapping
  - `twin.py`: ACCEPT layouts, seeded boundary/invalid/random cases (hashed), output comparison, counterexample ranking
  - `sandbox.py` → `worker/` (`rebirthproof-worker:1`, GnuCOBOL 3.1 + Python 3.11): `--network none --read-only --cap-drop ALL no-new-privileges`, uid 65534, 512 MB memory, 1 CPU, 64 PIDs, tmpfs, read-only job mount, no env vars, no Docker socket. Per case: 2 s wall, 2 s CPU, 128 MB address space, 64 KB output cap. Without Docker, only trusted bundled samples run.
  - `ai.py`: optional Bedrock (Strands if installed, else boto3 Converse tool-use JSON schema), pydantic validation, 3 bounded retries, cache keyed by source sha + model + prompt version
- `frontend/` (React 19, TS, Vite 7, Tailwind 4): upload/demo, Autopsy, Business DNA review, Conversion side-by-side with mapping, Digital Twin single and differential runs, Runs
- `samples/wholesale/`: `WHLBILL.cbl` (synthetic billing) and `faulty_migration_whlbill.py` (labelled defect: `> 100`)
- `.kiro/`: steering (`product.md`, `tech.md`), spec `specs/phase1-core`, hooks (tests on save, tests on stop)

## Commands
- Launch: `powershell -ExecutionPolicy Bypass -File run.ps1`, then open http://127.0.0.1:8000. The script builds the worker image and UI if missing.
- Tests: `python -m pytest backend/tests -q`
- UI dev: `cd frontend; npm run dev` (proxies `/api` to :8000)
- Bedrock (optional): set `RP_BEDROCK_MODEL_ID` and AWS credentials in the server environment. They are never passed to workers.

## Measured results (default seed 20261130, 100 random cases)
- Generated Python vs GnuCOBOL: 1001 cases, 1001 matches, 0 mismatches. This means equivalent on the tested inputs only.
- Faulty migration vs GnuCOBOL: 1001 cases, 48 mismatches, all at `IN-QTY=100`. Headline: S, qty 100, price 100.00, tax N, freight N gives COBOL `TOTAL=9000.00` and migration `TOTAL=10000.00`.
- Each differential run took about 21–23 s on this machine (two container runs).

## Tests (backend/tests)
- `test_acceptance.py`: ZIP upload via API → autopsy → rules and review persistence → conversion and download → twin equivalence → faulty-migration detection
- `test_cobol_subset.py`: locations, 13 rejection cases, Hypothesis checks for parser robustness, truncation and editing, ROUNDED, reproducible case generation
- `test_security.py`: path, ZIP and size attacks; Docker flag contract; refusal without isolation; live worker checks (network, env, /job write, socket, loop, output and memory limits)
- `test_ai.py`: disabled by default, retries then cache, bounded failure, unknown rule IDs rejected

## Known limits
- The Bedrock and Strands code paths are tested only with a test double. No live Bedrock call was made, because no model or credentials were configured.
- Uninitialised numeric-edited fields are assumed to start as MOVE ZERO. Division precision for repeating decimals has not been compared against GnuCOBOL.
- The subset covers one ACCEPT per stdin line, with no files or tables (see docs/COBOL_SUBSET.md).

## Remaining tasks (later phases, not started)
- Broader COBOL coverage: COPY, OCCURS, REDEFINES, files, COMP-3, SIZE ERROR
- AI-assisted translation suggestions for unsupported constructs
- Auth and multi-user, CI pipeline, containerised backend deployment
