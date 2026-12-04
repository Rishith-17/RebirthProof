# RebirthProof v1.0.0-kiroween: final release report

## Phase 7 addendum: Lazarus Intelligence (branch `lazarus-intelligence`, not merged)

| Item | Result |
|---|---|
| Model | `global.zai.glm-5.3` gave AccessDenied ("not available for this account"). Fell back to `deepseek.v3.2`, ap-south-1, on-demand at $0.00074 per 1K input and $0.00222 per 1K output tokens. |
| P0 live tool calling | Passed: 13 cycles, 10 real tool calls, 79.7k tokens, 162 s. Found the seeded boundary defect in both migrations (`docs/live/p0-deepseek.v3.2.json`). |
| RebirthBench (8 blind case-runs) | Lazarus 6/7 defects found, 2 FP (precision 0.75). Deterministic 5/7, 4 FP. LLM-only 3/7, 19 FP. Lazarus estimated $2.99 (`docs/REBIRTHBENCH.md`). |
| Live acceptance | Billing deep run: both defects execution-confirmed after the auditor's challenge, $0.81. Payroll: migration defect and inherited policy violation separated. Test strength: mutation, hunt and Z3 chosen by the agent. Clarification and resume worked. |
| Backend suite | **156/156 passed** in 30 min 9 s: 144 from Phase 6, plus 1 CRLF regression and 11 Lazarus contract tests. |
| Playwright | First full run 13/14: e2e `09` failed because the test server inherited a live-model environment variable. The config was fixed and `09` re-run: passed. The other 13 specs passed in that full run. |
| Cancellation, live re-check (2026-12-04) | Passed: `cancelled` 3.0 s after the request (`docs/live/challenge-and-cancel-p71.json`). |
| Phase 7.1 RebirthBench, development (c1–c5) | Lazarus 3/4 defects, 0 FP, F1 0.86, $1.27. Deterministic 3/4, 2 FP. LLM-only 1/4, 17 FP. The c3 inherited bonus was still missed. Test-weakness and recommendation claims are now `observation`s and not counted (disclosed in `docs/REBIRTHBENCH.md`). |
| Phase 7.1 RebirthBench, held-out (h1–h4) | Lazarus 1/3 defects, 0 FP, F1 0.50, $1.19. Deterministic 2/3, 1 FP. LLM-only 1/3, 16 FP. The 7/7 target was not met. |
| Fixes after the held-out run | Policy-assertion citation normalisation, a bounded reporting grace after budget exhaustion, and unreported-evidence coverage gaps, each with a regression test. Live rerun: c3 still missed the inherited bonus (the gap rule's first version is described in REBIRTHBENCH.md). h2 and h3 failed on an expired AWS token, so they are **not live-verified**. |
| Live Evidence Challenge | The h4 finding was upheld by a fresh auditor with 5 new runs and stayed `execution-confirmed` ($0.04). |
| Phase 7.1 spend | $3.22 of the $5 cap. |
| Backend suite after Phase 7.1 | **168/168 passed** in 32 min 43 s. The frontend is unchanged since e2e `09` passed. |
| Security | No shell, filesystem, Docker or approval tools for agents. Secrets redacted. Disabled in the public demo and when no model is configured. Budgets enforced in code. Repairs are proposed only. |

Date: 2026-12-02. Release commit: see tag `v1.0.0-kiroween`. Phase 6 froze features. Its only code changes are the public-demo restrictions and two defects found by the clean-clone check.

## Test results (actual)

| Suite | Result |
|---|---|
| Backend full suite (`python scripts/targeted_tests.py --full`, locked runner) | **144 passed in 26 min 10 s**: the 125 baseline tests plus 19 new public-demo tests |
| After the CRLF allowlist fix | `test_public_demo.py` **20 passed** (one CRLF regression test added); change-aware hook run: no further relevant changes |
| Frontend production build | passed: main bundle 445 kB, lazy Software DNA chunk 196 kB |
| Playwright, complete suite against the final build | **13 passed in 6.7 min** |
| Clean clone (no `data/`, no `frontend/dist`), new venv, `npm ci`, build, start in public mode | health ok, isolation on, Java worker ready. Demo created; second visitor isolated (sees 0 projects, gets 404); Java conversion ok; live twin run gives `TOTAL 9000.00 vs 10000.00`; repair and release refused (403); SPA and deep link served |

The Playwright suite covers:
- Project Lazarus entry; wholesale demo; Python and Java targets; repair approval; passport export.
- Payroll policy, including the in-app approval dialogs; inventory reorder boundary; database reconciliation.
- Job cancellation; overview screens; themes, reduced motion and narrow layout; stale evidence blocking release.

Defects fixed in Phase 6, both found by the clean-clone check:
1. `networkx` was imported but missing from `backend/requirements.txt`, so a fresh install failed at startup.
2. The public-demo hash allowlist hashed raw bytes, which rejected trusted samples on CRLF (Windows) checkouts. It now uses the same newline-normalised hash as stored files, and a regression test was added.

## Feature acceptance

| Area | Status | Evidence |
|---|---|---|
| Upload, autopsy, parser with explicit rejection | ✅ | backend acceptance and subset tests |
| Business DNA, Ask Your Legacy (deterministic, cited) | ✅ | `test_phase3` grounding tests |
| Python and Java targets, mapping, Studio | ✅ | e2e `02`; benchmark 0/1001 each |
| Digital Twin, differential, bug hunt, minimal counterexample | ✅ | benchmark §1–2; e2e `01` |
| Bounded Z3 verification | ✅ | UNSAT (generated), SAT with a confirmed counterexample (faulty) |
| Self-healing repair and named approval | ✅ | e2e `03`; benchmark repair evidence |
| Ghost rules, mutation, adaptive tests | ✅ | mutation 1 → 0 survivors |
| Payroll inherited-defect investigation | ✅ | e2e `05`; benchmark §6 |
| Dependency map, docs, planner, security, API playground, generated app, jobs | ✅ | `test_phase3`; e2e `07`, `07b` |
| Data migration and exact reconciliation, inventory, Time Machine, impact | ✅ | e2e `06`; benchmark §7–9 |
| Policy manager, Deployment Guardian, history and rollback | ✅ | `test_phase4`; e2e `08` |
| Proof Passport plus independent verification | ✅ | e2e `04`; `verify_passport.py` PASS including `--rerun` |
| Project Lazarus UI, dark and light themes, accessibility basics | ✅ | e2e `00`, `07b` (reduced motion, 900 px) |
| Live AI (Bedrock or Strands) | ⚠️ not verified live | see below |
| Hosted public demo | ⚠️ prepared, not deployed | see below |

## Benchmark

See `docs/BENCHMARK.md` for the full table and `docs/benchmark.json` for raw data. It was measured on a fresh data directory. Highlights:
- 0/1001 mismatches for generated Python and Java.
- Seeded billing defect: 48/1001 mismatches; COBOL `TOTAL=9000.00` vs faulty `10000.00`.
- Repair: 49/49 failing cases fixed, 0/1001 regressions, Z3 UNSAT.
- Mutation: 1 → 0 survivors.
- Payroll: legacy violates POL-OT-1 on 41/51 cases, reported as an inherited defect.
- Inventory: 0 vs 12 discrepancies in 134 transactions.
- Reconciliation: 494.52 → 494.53 caught.
- Billing history: 29/250 transactions differ, observed net 14454.89.
- Passport: PASS, including `--rerun`.

## Live AI status

**Not verified live.** Checked once, without retries:
- `RP_BEDROCK_MODEL_ID` is not set.
- `aws sts get-caller-identity` reports "Your session has expired. Please reauthenticate using 'aws login'."
- `boto3` and `strands` are installed.

No model ID was guessed and no billing permissions were requested. The app runs in deterministic mode: `/api/health` reports `mode: deterministic-demo`.

The AI code paths (rule explanations, grounded answers, repair suggestions, tool-using investigator) are exercised only with **fake-model unit tests**. These cover bounded retries, caching, hallucinated-ID rejection, citation validation and secret redaction.

"Ask Your Legacy" answers in this release are **deterministic evidence retrieval** (FTS5 with validated citations), not live AI.

To verify live AI, the owner should:
1. Set `RP_BEDROCK_MODEL_ID`.
2. Run `aws login`.
3. Run `POST /api/ai/smoke` once.
4. Ask one question in Bedrock mode.

## Public demo status

- **Implemented and tested; not deployed.** No hosted URL exists. The developer's local server was not exposed.
- Restrictions (`RP_PUBLIC_DEMO=1`, `backend/app/public.py`, `docs/DEPLOY.md`):
  - Anonymous per-visitor cookie, with project and job isolation (other ids return 404).
  - Bundled samples only, re-checked against a sha256 allowlist on every project-scoped write.
  - Refused (403): uploads, repair generation and corrections, approvals, waivers, gate configuration, releases, rollback, benchmarks, dataset uploads, policy registration, the investigator, AI explain and the AI smoke test.
  - AI is forced off.
  - Rate limits per visitor and per IP; project caps per visitor (3) and in total (300); the existing job and worker resource limits.
  - No AWS credentials are needed. Workers have no network, no env vars and no Docker socket.
- Fallback: `site/index.html` is a static page clearly labelled as recorded evidence from local runs.

## Security and release hygiene

- **Secret scan of tracked files:** only deliberately fake fixtures in `samples/security/` and tests (`AKIAFAKE…`). No real credentials, AWS sessions, personal paths, databases, venvs or `node_modules` are tracked. The only binary dataset is the synthetic `customer_accounts_legacy.sqlite`.
- **Added files:** `LICENSE` (MIT; holder "RebirthProof contributors", which the owner should confirm), `.env.example`, `docs/DEPLOY.md`.
- `.gitignore` already excludes `data/`, `.env`, `node_modules`, `dist` and test outputs.
- `.kiro/` is fully committed: 8 specs, 3 steering files, 2 hooks.
- **Claims:** documentation states evidence scope everywhere. There is no correctness percentage and no whole-program claim, and seeded defects are labelled as seeded.

## Scope

- **COBOL:** the subset in `docs/COBOL_SUBSET.md`. Constructs outside it are rejected with a line and column. No native file I/O, CALL or copybooks.
- **Targets:** Python 3 (Decimal) and Java 17 (BigDecimal). C#, TypeScript, Go and Rust are planned only.

## Known limitations

- Z3 is bounded and domain-limited. Division, exponentiation, loops, negatives and high-order truncation return UNSUPPORTED.
- Approvals use a typed local identity; there is no authentication or RBAC. Releases are local demo copies.
- Audit log: tamper-evident, not tamper-proof.
- Inventory state uses an external adapter.
- Lab case-file rule links appear only after a live hunt in that view.
- The public-mode rate limiter is per process; run uvicorn with `--workers 1`.

## Commands

```powershell
python -m pip install -r backend/requirements.txt
powershell -ExecutionPolicy Bypass -File run.ps1                  # http://127.0.0.1:8000
python scripts/targeted_tests.py --full                            # backend suite
cd frontend; npx playwright install chromium; npm run test:e2e     # e2e suite
python scripts/benchmark_report.py http://127.0.0.1:8018           # benchmark (server on an empty RP_DATA_DIR)
python scripts/verify_passport.py passport.json --rerun            # passport verification
$env:RP_PUBLIC_DEMO="1"; python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --workers 1
```

## Remaining manual actions (owner)

These are listed in `submissions/SUBMISSION_CHECKLIST.md`:
- Confirm the license holder.
- Push the repository and tag.
- Record the video (under 3 minutes, `submissions/DEMO_SCRIPT.md`).
- Optionally host the public demo on a dedicated Docker VM and verify its URL.
- Optionally verify live AI.
- Submit on Devpost.

Nothing was submitted, published or purchased, and no external accounts were changed.
