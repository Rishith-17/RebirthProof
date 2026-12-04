# RebirthProof · Project Lazarus

**Verified COBOL modernization.** RebirthProof reconstructs COBOL programs as readable Python or Java. It then runs the original under real GnuCOBOL and the reconstruction side by side in isolated workers, on identical inputs, and compares their actual outputs. It reports exactly what was measured. It never reports a correctness percentage, and it never treats a hash as proof of correctness.

![Resurrection Studio](docs/screenshots/07b-resurrection-studio-1920.png)

## AI agents: Lazarus Intelligence

![Lazarus Intelligence](docs/screenshots/10-lazarus-intelligence-1920.png)

Give it one objective, for example *"Is the migrated payroll correct for the business?"*. A live Amazon Bedrock model (`deepseek.v3.2`) then runs a multi-agent investigation (`backend/app/lazarus.py`, built on Strands Agents):

- **Chief Investigator** plans the work, writes hypotheses *before* experimenting, and delegates to on-demand **specialist agents**.
- The agents call **real tools**: GnuCOBOL and candidate executions, differential runs, counterexample hunts, Z3, mutation testing and the policy engine.
- Findings go to a **deterministic Evidence Court**. It checks every cited rule, source line and observed value against stored executions and re-runs the mismatch independently. Model agreement never counts as evidence.
- An **Independent Auditor** agent can challenge any finding, and the court re-executes it.
- Hard budgets (model calls, tool calls, tokens, time) are enforced in code. Agents get no shell, filesystem, credential or approval access.

Recorded live run (4 Dec 2026, synthetic payroll sample): 75 tool calls in 1,064 s, two of the model's own hypotheses rejected by experiment, an inherited legacy defect (overtime 1.2× vs policy 1.5×) and a migration defect (night premium 33.75 → 0.00) confirmed, app-estimated cost $0.87.

RebirthBench Phase 7.1 (9 synthetic cases, single trials): false defect claims **Lazarus 0**, deterministic baseline 3, same model reading source only 33. Defects found (of 7 seeded): Lazarus 4, deterministic 5, source-only 2. Details and misses: [docs/REBIRTHBENCH.md](docs/REBIRTHBENCH.md), [docs/AGENTS.md](docs/AGENTS.md).

Enable it (needs your own AWS account with Bedrock access to `deepseek.v3.2`; credentials come from the normal AWS credential chain):
```powershell
$env:RP_LAZARUS_MODEL_ID="deepseek.v3.2"; $env:RP_LAZARUS_REGION="ap-south-1"
```
Without it, every deterministic feature below still works.

## Problem and solution

Legacy COBOL still runs billing, payroll and inventory. Migrations fail quietly: a `>` that should be `>=`, a rounding rule, a policy defect the old system always had. Code review and AI translation cannot show that the new system behaves like the old one.

RebirthProof treats a migration as credible only when it has evidence. It provides:
- deterministic translation with a line-level source map;
- differential execution against GnuCOBOL;
- minimal counterexamples;
- bounded Z3 equivalence checks;
- mutation and adaptive tests;
- historical replay and exact data reconciliation;
- release gates;
- a hash-sealed **Proof Passport** that anyone can re-check.

## Key innovations

- **Executed evidence, not claims.** Every verdict comes from real GnuCOBOL and candidate runs in Docker workers with no network, a read-only root and dropped capabilities.
- **Inherited vs migration defects.** An independent business policy separates bugs the legacy system always had from bugs the migration introduced.
- **Self-healing with proof obligations.** Repairs are minimal deterministic patches. Each must pass the failing cases, the 1001-case regression set and Z3 before a named reviewer can accept it.
- **Adaptive tests.** Surviving mutants are investigated with boundary probes and symbolic search. Inputs that kill them join the regression suite.
- **Truthful UI ("Project Lazarus").** The reconstruction cube, rings and containment lock animate only on real request state. Recorded evidence always shows its age and freshness.

## Measured results

The full table is in [docs/BENCHMARK.md](docs/BENCHMARK.md), and the raw data in `docs/benchmark.json`. All data is synthetic, and seeded defects are labelled as seeded.

| Check | Result |
|---|---|
| Generated Python and Java vs GnuCOBOL | 0 / 1001 mismatches each (tested inputs) |
| Seeded billing defect, qty 100 × 100.00 | COBOL `TOTAL=9000.00` vs faulty `TOTAL=10000.00`; 48/1001 differential mismatches |
| Repair `qty > 100` → `qty >= 100` | 49/49 failing cases fixed; regression 0/1001; Z3 UNSAT |
| Z3 on the generated code | UNSAT within the declared domain; faulty code SAT with an execution-confirmed counterexample |
| Mutation, before → after adaptive tests | 1 survivor → 0 (score 0.9667 → 1.0) |
| Payroll overtime policy | inherited legacy defect (legacy violates on 41/51 cases) |
| Billing history replay, faulty | 29 of 250 transactions differ; observed net difference 14454.89 |
| Data reconciliation | 247 rows migrated exactly; corrupted copy caught (494.52 → 494.53) |
| Proof Passport | `verify_passport.py` PASS, including `--rerun` |

## Screens

| | |
|---|---|
| ![Verification Lab](docs/screenshots/07b-verification-lab-1920.png) Verification Lab case file | ![Software DNA](docs/screenshots/07b-dependency-map.png) Software DNA explorer |
| ![Proof Passport](docs/screenshots/04-proof-passport.png) Proof Passport dossier | ![Containment gate](docs/screenshots/07b-deployment-guardian.png) Deployment containment gate |
| ![Entry](docs/screenshots/00-entry-1440.png) Project Lazarus entry | ![History](docs/screenshots/07b-migration-history.png) Migration History |

## Architecture

```mermaid
flowchart LR
  UI["React + TS + Vite UI<br/>(Project Lazarus / dark / light)"] -->|HTTP JSON| API["FastAPI backend<br/>app/main.py"]
  API --> P["COBOL parser + rule extractor<br/>(supported subset, explicit rejection)"]
  API --> T["Target adapters<br/>Python Decimal · Java BigDecimal"]
  API --> V["Verification<br/>differential · hunt · Z3 · repair · mutation · adaptive · policy"]
  API --> B["Business<br/>replay · reconciliation · impact · gates · history"]
  API --> DB[("SQLite<br/>evidence, versions, hash-chained audit")]
  V --> S["sandbox.run_batch"]
  S -->|docker run --network none --read-only --cap-drop ALL| W1["GnuCOBOL + Python worker"]
  S --> W2["OpenJDK 17 worker"]
  API -. optional .-> AI["Amazon Bedrock (advisory, schema-validated, cached)"]
```

## Scope and limitations

- **COBOL subset:** see [docs/COBOL_SUBSET.md](docs/COBOL_SUBSET.md). Supported:
  - fixed-format single programs;
  - WORKING-STORAGE, numeric and edited pictures, and 88-levels;
  - MOVE, COMPUTE, arithmetic verbs, IF/EVALUATE/PERFORM, ACCEPT and DISPLAY.
  - Anything else is rejected with a line and column. Native file I/O, CALL and copybook expansion are not supported. Inventory state uses an external adapter.
- **Targets:** Python 3 and Java 17 are implemented. C#, TypeScript, Go and Rust are listed as planned, not implemented.
- **Z3:** bounded and domain-limited. Division, exponentiation, loops, negative values and high-order truncation return `UNSUPPORTED`.
- **Evidence scope:** differential and replay evidence covers only the tested inputs. Mutation survivors may be equivalent mutants.
- **Approvals:** typed names (local demo identity). There is no authentication or RBAC, and releases are local demo copies; nothing is deployed.

## Install and run

Requirements: Python 3.12+, Node 20+ and a running Docker.

```powershell
python -m pip install -r backend/requirements.txt
powershell -ExecutionPolicy Bypass -File run.ps1      # builds worker images and UI if missing; serves http://127.0.0.1:8000
```

Configuration is optional; see [.env.example](.env.example). Set `RP_DATA_DIR` to an empty directory for a clean start.

Demonstration: open http://127.0.0.1:8000 and click **Begin Resurrection**, or **Demo guide** in the top bar. The guide's narration is in [submissions/DEMO_SCRIPT.md](submissions/DEMO_SCRIPT.md).

Tests:

```powershell
python scripts/targeted_tests.py --full                 # backend: 144 tests (Docker tests skip without workers)
cd frontend; npx playwright install chromium; npm run test:e2e   # 13 end-to-end tests on port 8017, temporary data dir
python scripts/benchmark_report.py http://127.0.0.1:8018 # benchmark against a server on an empty RP_DATA_DIR
```

## Proof Passport reproduction

Export a passport from the UI (**Proof Passport**, then **Download JSON**) or with `POST /api/projects/{id}/passport`. Then:

```powershell
python scripts/verify_passport.py passport.json            # recompute every hash
python scripts/verify_passport.py passport.json --rerun    # re-execute the recorded cases in the Docker workers
python scripts/verify_passport.py passport.json --rerun --symbolic
```

PASS means integrity and reproducibility only. It is not a correctness certificate.

## Security model

- Uploaded or generated code never runs on the host; every execution goes through `sandbox.run_batch`.
- Worker containers run with:
  - `--network none --read-only --cap-drop ALL --security-opt no-new-privileges --user 65534:65534`;
  - memory, CPU and PID limits;
  - tmpfs scratch space;
  - no environment variables and no Docker socket.
- Per-case CPU, memory, file-size and wall-time limits plus an output cap are enforced inside the worker.
- Uploads are checked for size limits, path traversal, symlinks, encryption and compression ratio, against an extension allow-list.
- SQL is parameterised. Secrets in legacy code are redacted before any AI prompt.
- **Public-demo mode** (`RP_PUBLIC_DEMO=1`, [docs/DEPLOY.md](docs/DEPLOY.md)) restricts the server to:
  - bundled samples only, checked by hash allow-list;
  - per-visitor isolation;
  - no uploads, repair generation, approvals, releases or AI;
  - rate limits and project caps.

  A public instance is **not deployed**. `site/index.html` is a static page of recorded evidence only.

## Lazarus Intelligence (branch `lazarus-intelligence`)

![Lazarus Intelligence](docs/screenshots/10-lazarus-intelligence-1440.png)

Give one objective, and a live Bedrock model plans and runs the investigation:
- A Chief Investigator delegates to on-demand specialists. They record hypotheses and run real experiments: GnuCOBOL vs candidate executions, differential, hunt, Z3, mutation and the policy engine.
- Findings are proposed to a **deterministic Evidence Court**. Only real artifacts can make a finding `execution-confirmed` or `formally-established`; agreement between models never counts as evidence.
- Current results (RebirthBench Phase 7.1) are summarised under [AI agents](#ai-agents-lazarus-intelligence) above.

See [docs/AGENTS.md](docs/AGENTS.md) and [docs/REBIRTHBENCH.md](docs/REBIRTHBENCH.md). To enable it:

```powershell
$env:AWS_PROFILE="default"; $env:RP_LAZARUS_MODEL_ID="deepseek.v3.2"; $env:RP_LAZARUS_REGION="ap-south-1"
```

## Optional AI

Bedrock assistance (rule explanations, grounded answers, repair suggestions and a tool-using investigator) is optional and advisory. Its output is schema-validated, cached and never merged into generated code. With no `RP_BEDROCK_MODEL_ID`, the app runs fully deterministically. This assistant (`backend/app/ai.py`) was not live-verified in v1.0.0 (see [FINAL_RELEASE_REPORT.md](FINAL_RELEASE_REPORT.md)); Lazarus Intelligence was run live, as recorded above.

## Built with Kiro

Specs with SHALL requirements and correctness properties, steering files, and targeted-test hooks are in `.kiro/`. See [KIRO_USAGE.md](KIRO_USAGE.md), including how the spec-driven GnuCOBOL investigation found and fixed a division-precision defect.

## License

[MIT](LICENSE).
