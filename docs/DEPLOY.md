# Deploying the restricted public demo

Status: **prepared, not deployed.** No hosted URL exists yet. Do not describe one as live until `GET https://<host>/api/health` returns `"public_demo": true` from the real host.

## Modes

| Mode | How | What it allows |
|---|---|---|
| Local, full functionality | default (`RP_PUBLIC_DEMO` unset) | Everything, including uploads, repairs, approvals, releases and optional Bedrock |
| Restricted public demo | `RP_PUBLIC_DEMO=1` | Only what is listed below |

What the public demo allows:
- Bundled wholesale, payroll and inventory samples, created per visitor.
- Analysis, conversion, twin runs, differential, hunt, formal, mutation and adaptive runs.
- Policy evaluation, replay, data migration, passports and jobs.

## Server-side restrictions (`backend/app/public.py`)

These are tested by `backend/tests/test_public_demo.py`.
- **Visitor isolation:** each visitor gets an anonymous HttpOnly, SameSite=Strict, Secure cookie.
  - `GET /api/projects` lists only that visitor's projects.
  - Any other project or job id returns 404.
- **No arbitrary code:** uploads (`POST /api/projects`) are refused. Projects come only from `/api/demo`, `/api/demo/payroll` and `/api/demo/inventory`.
  - Every project-scoped write re-checks that all project files match the sha256 of a bundled sample file.
  - Generated code is produced by the deterministic translator.
- **Refused actions:**
  - Repair generation and policy corrections.
  - Approvals, waivers, gate configuration, releases and rollback (no deployment and no external side effects).
  - Benchmarks, dataset uploads, policy registration, the tool-using investigator, AI explain and the AI smoke test.
  - The security-fixture demo.
- **No AI:** `ai.enabled()` is false in public mode even if `RP_BEDROCK_MODEL_ID` is set. No paid model is ever called.
- **Bounds:**
  - Write requests per minute per visitor and per client address (`RP_PUBLIC_RATE_PER_MIN`, default 30).
  - Projects per visitor (3) and in total (300).
  - The existing job queue limit (`RP_MAX_CONCURRENT_JOBS` × 4).
  - Per-case CPU, memory, file-size and wall-time limits, plus per-container memory, CPU and PID limits (`worker/driver.py`, `app/sandbox.py`).
- **Worker containers** always run with no network, a read-only root, all capabilities dropped, a non-root user, no environment variables and no Docker socket.

## Host requirements

- A **dedicated** Linux VM with Docker. The API process starts worker containers through the Docker CLI, so its user can control Docker, which is root-equivalent on that host.
  - Never co-host other services or secrets on this VM.
  - Never mount the Docker socket into any container.
  - Never expose the Docker API.
- No AWS credentials on the host. Public mode does not need them.
- Python 3.12+ and Node 20+ to build. Build the worker images with `docker build -t rebirthproof-worker:1 worker` and `docker build -t rebirthproof-java-worker:1 -f worker/Dockerfile.java worker`.
- Bind uvicorn to `127.0.0.1` only, behind an HTTPS reverse proxy.

```bash
cd frontend && npm ci && npm run build && cd ..
python -m venv .venv && . .venv/bin/activate && pip install -r backend/requirements.txt
export RP_PUBLIC_DEMO=1 RP_DATA_DIR=/var/lib/rebirthproof
python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --workers 1
```

Use `--workers 1`: the rate limiter and job pool are per process.

Example Caddy front end, which handles automatic HTTPS and a request-size cap:

```
demo.example.org {
  request_body { max_size 256KB }
  reverse_proxy 127.0.0.1:8000
  header Strict-Transport-Security "max-age=31536000"
}
```

## Health checks

- `GET /api/health` must return `status: ok`, `public_demo: true`, `execution.isolated: true` and `mode: deterministic-demo`.
- Smoke test from outside the VM: `POST /api/demo` returns a `project_id`. A second browser must then get `[]` from `GET /api/projects`.
- Storage: prune `RP_DATA_DIR` periodically, for example by recreating it nightly. Visitor projects are disposable.

## If safe hosted execution is not available

Publish only the static page in `site/`. It is explicitly labelled as recorded evidence from local runs. Point visitors to the local installation instructions in the README. Never present recorded screenshots or `docs/benchmark.json` as live execution.
