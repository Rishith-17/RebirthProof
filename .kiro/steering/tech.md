# Tech and conventions

- Backend: FastAPI + stdlib sqlite3 (parameterised SQL only) in `backend/app`. Frontend: React + TS + Vite + Tailwind v4 in `frontend/`.
- Execution: `worker/` images `rebirthproof-worker:1` (GnuCOBOL 3 + Python 3) and `rebirthproof-java-worker:1`
  (`Dockerfile.java`, OpenJDK 17 + trusted harness). All program execution goes through
  `app/sandbox.py::run_batch` (targets via `app/targets` adapters). Never execute uploaded or generated code on the host.
- Verification (Phase 2): see docs/VERIFICATION.md. Symbolic front-ends must stay independent (COBOL from the AST,
  candidates from their own source); anything not modelled faithfully returns UNSUPPORTED, never UNSAT.
- Enterprise features (Phase 3): see docs/ENTERPRISE.md. Uploaded Java runs one JVM per case; only generated or
  approved candidates may share a JVM. Redact secrets (`security.redact`) before logging, indexing or model calls.
- Business features (Phase 4): see docs/BUSINESS.md. Money is Decimal only. Uploaded datasets are untrusted. Releases
  are controlled demo releases, and approvals are local-demo (not authenticated).
- Targets: see docs/TARGETS.md. New targets implement `TargetAdapter`; runtimes must match GnuCOBOL semantics
  (verify with `test_semantics_gnucobol.py`).
- Worker flags are a security contract: `--network none --read-only --cap-drop ALL --security-opt no-new-privileges
  --user 65534:65534`, memory/CPU/PID limits, tmpfs scratch, job dir read-only, no env vars, no Docker socket.
  Per-case rlimits (CPU, address space, file size, nproc), wall timeout and output cap live in `worker/driver.py`.
- Without Docker only bundled trusted samples (`projects.trusted = 1`) may run, and only with a local toolchain.
- Uploads: `app/uploads.py` (size limits, traversal/symlink/encryption/ratio checks, extension allow-list).
- Tests: hooks run `python scripts/targeted_tests.py` (change-aware). Full suite: `python scripts/targeted_tests.py --full`
  at phase completion (Docker-dependent tests auto-skip when a worker is unavailable).
  Use Hypothesis for runtime/parser properties. Don't add dependencies without need.
- Reuse existing modules; avoid unrelated refactors.
