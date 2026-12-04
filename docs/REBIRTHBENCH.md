# RebirthBench (Lazarus Challenge): measured results

- **Model:** `deepseek.v3.2` on Amazon Bedrock (`ap-south-1`, on-demand).
- **Dates:** Phase 7 runs 2026-12-03; Phase 7.1 runs 2026-12-04.
- **Raw data:** `docs/live/rebirthbench-run{1,2,3}.json` (Phase 7) and `docs/live/rebirthbench-p71-*.json` (Phase 7.1). Aggregates come from `python scripts/rebirthbench_report.py <files>`.
- **Sample size is small:** 9 synthetic cases, single trials. Treat these numbers as indicative, not statistically established. They do not show general accuracy.

## Phase 7.1 results (development, held-out and regression kept separate)

Phase 7.1 changed what counts. Test-weakness, recommendation and source-observation claims are now classified `observation` by the Evidence Court and are never counted as defects. Phase 7's two c4 false positives were observations of this kind, so the Phase 7.1 false-positive counts are not directly comparable with Phase 7. Observations are reported separately below. The scoring rules are otherwise unchanged.

### Development set (c1–c5, rerun after Phase 7.1)

Raw data: `rebirthbench-p71-dev-c1.json`, `rebirthbench-p71-dev-c2c5.json`. The first attempt (`rebirthbench-p71-dev-attempt1.json`) completed only c1. In that attempt c2 failed with `Read timed out` and c3–c5 with `EndpointConnectionError` on the AWS sign-in endpoint. Those infrastructure failures are kept for transparency and not scored. The harness now retries infrastructure errors only; model outcomes are never retried.

| Approach | Defects found | Recall | False positives | Precision | F1 |
|---|---|---|---|---|---|
| A deterministic | 3 / 4 | 0.75 | 2 | 0.60 | 0.67 |
| B LLM-only | 1 / 4 | 0.25 | 17 | 0.06 | 0.09 |
| **C Lazarus** | **3 / 4** | **0.75** | **0** | **1.00** | **0.86** |

| Case | C Lazarus | Tokens | Model / tool calls | Seconds | Cost |
|---|---|---|---|---|---|
| c1 threshold | found, 0 FP | 367k | 32 / 31 | 180 | $0.28 |
| c2 Java rounding | found, 0 FP | 367k | 31 / 30 | 286 | $0.28 |
| c3 commission | missing region bonus found; inherited bonus missed; 0 FP | 356k | 31 / 30 | 155 | $0.27 |
| c4 clean | 0 FP; 1 observation (test weakness) | 368k | 35 / 34 | 230 | $0.28 |
| c5 unsupported | `unsupported` reported explicitly by the completion check; 0 FP | 204k | 37 / 35 | 105 | $0.16 |

Total for C: 1.66M tokens, 956 s, $1.27. The 7th known defect (the c3 inherited new-customer bonus) was **still missed**, so the target "7/7 known defects" was not reached. Root cause: the agent called `policy_check`, the engine reported the bonus assertion non-compliant, and the main phase ended on its token budget without the agent reporting it. The completion check had no rule for evidence already obtained but never reported.

### Held-out set (h1–h4, evaluated once, before any fix based on it)

The cases were written for Phase 7.1 with ground truth recorded independently in `bench/heldout_truth.json`, which only the scorer reads. They were not used during development. Raw data: `rebirthbench-p71-heldout.json`. An earlier attempt (`rebirthbench-p71-heldout-attempt1-infra-failed.json`) failed on AWS connectivity and is not scored. The held-out run used the agent code committed at `9dbce1f`; only the harness's infrastructure-retry loop was uncommitted. None of the fixes below were active.

| Case | What it tests | Truth |
|---|---|---|
| h1 loyalty points, Java | clean migration | no defect |
| h2 income tax bands, Python | new migration defect, numerical boundaries | band conditions evaluated in the wrong order |
| h3 retail refund, Python, approved policy | inherited policy violation | legacy 15% restocking fee vs policy 10%; the migration inherits it |
| h4 order discount, Python | interacting conditions | AND/OR grouping changed |

| Approach | Defects found | Recall | False positives | Precision | F1 |
|---|---|---|---|---|---|
| A deterministic | 2 / 3 | 0.67 | 1 | 0.67 | 0.67 |
| B LLM-only | 1 / 3 | 0.33 | 16 | 0.06 | 0.10 |
| **C Lazarus** | **1 / 3** | **0.33** | **0** | **1.00** | **0.50** |

| Case | C Lazarus | Status | Tokens | Model / tool calls | Seconds | Cost |
|---|---|---|---|---|---|---|
| h1 | 0 FP; 1 observation (source observation) | completed | 356k | 34 / 33 | 514 | $0.27 |
| h2 | **missed** | budget-exhausted | 464k | 48 / 45 | 335 | $0.36 |
| h3 | **missed** (finding filed, court left it `suspected`) | completed | 361k | 31 / 30 | 275 | $0.28 |
| h4 | found, execution-confirmed | completed | 370k | 31 / 30 | 260 | $0.28 |

Total for C: 1.55M tokens, 1385 s, $1.19. On the held-out set Lazarus made no false claims but found fewer defects than the deterministic baseline. A found h2 and h4 by brute-force differential testing; it reported h3's policy result without the inherited attribution, which the scorer counts as a false positive.

Root causes of the two held-out misses, from the recorded events:
- **h2:** the agent produced 5 mismatching runs and 2 mismatching probe runs, then identified the reversed band order in the source. Its `report_finding` call came after the whole budget was spent, including the reserve used by the completion check and the blind-spot reviewer. The budget wrapper refused it, so the evidence never reached the court.
- **h3:** the agent filed the correct inherited policy violation. It cited the assertion as `REF-USED-1: <statement>`, and the court matched assertion ids exactly, so the claim stayed `suspected`. Phase 7 fixed the same defect class for rule citations.

### Fixes made after the held-out evaluation (not held-out evidence)

Each fix has a regression test in `backend/tests/test_lazarus.py`:
1. **Policy assertion citations:** the court accepts `ID: statement` when `ID` is an assertion the policy engine recorded. Unknown ids are still not confirmed.
2. **Bounded grace for reporting:** after a budget is exhausted, up to 3 `report_finding` calls still reach the court, because reporting obtained evidence is not experimentation. Experiments stay refused.
3. **Unreported-evidence gaps:** the completion check flags two cases as high gaps.
   - A policy-engine non-compliant result for the candidate with no validated policy-violation finding. A confirmed behavioural finding covers only a `migration-defect` result, never an inherited or unresolved one.
   - A recorded mismatching run with no validated behavioural finding.

### Regression rerun after the fixes (c3 only)

Raw data: `rebirthbench-p71-regression-postfix.json`. h2 and h3 were also scheduled, but they failed with `ExpiredTokenException` when the AWS session expired. They are not scored, and these fixes are **not live-verified on h2 or h3**.

| Case | C Lazarus | Status | Tokens | Cost |
|---|---|---|---|---|
| c3 | missing region bonus found; inherited bonus **still missed**; 0 FP | budget-exhausted | 471k | $0.36 |

- **What the run showed:** the region-bonus finding was filed after the main-phase budget ran out and was accepted through the new grace path (event `grace 1/3`). The completion check then ran the blind-spot reviewer.
- **Why the bonus was missed again:** the first version of fix 3 read only the latest policy run. That run was for another candidate, so the inherited-bonus gap was not raised, and the reviewer tested a boundary gap instead.
- **Follow-up fix (verified on recorded data only):** fix 3 now uses the latest policy run for the same candidate. Recomputing the gaps on this run's recorded data now raises "policy engine reports COMM-NEW-1 as unresolved … but no validated policy-violation finding reports it". Whether the agent then reports it has not been measured live.

### Phase 7.1 spend

The ledger is `docs/live/spend-phase7.1.json`; the cap was $5.00. The ledger records $3.11 for A/B/C benchmark runs, including failed attempts. Another $0.11 went on the live cancellation and Evidence Challenge checks (`docs/live/challenge-and-cancel-p71.json`). Total: **$3.22**.

## Phase 7 results (runs 1–3, before Phase 7.1)

### Cases (`bench/challenge/`, synthetic, previously unseen by the agent)

| Case | Program and candidate | Seeded defects |
|---|---|---|
| c1 | shipping charge, Python | migration threshold (`>` vs `>=`) |
| c2 | interest accrual, Java | numerical precision (truncation vs ROUNDED division) |
| c3 | sales commission, Python, with an approved policy | missing business logic; inherited policy violation (legacy bonus contradicts policy) |
| c4 | late fee, Python | none (clean) |
| c5 | ledger report using file I/O | none; the program is unsupported by the parser |

Leakage controls:
- Fixtures contain no comments or names describing defects.
- Prompts and tool descriptions mention no defects.
- `bench/ground_truth.json` is read only by the scorer, after each run, and is never loaded into a project.

The same generic objective is used for every case: *"Investigate this application, discover hidden business risks, modernize it, propose repairs for confirmed defects and determine whether it is ready for release."*

### Approaches

- **A, deterministic:** differential (boundary + 100 seeded random cases), plus policy evaluation when a policy exists. No model.
- **B, LLM-only (baseline):** the same model reading source only, with no execution.
- **C, Lazarus:** the hybrid agent with real tools. Only findings the Evidence Court classifies as source-supported or stronger count.

Scoring: a defect counts as found when a counted finding matches its location (±3 lines) or affected output keys. An inherited defect also needs an "inherited" classification. Any other counted finding is a false positive.

### Results

Runs 2 and 3 used the final court rules and budgets: 8 case-runs (c1–c5 once, then c3, c1 and c4 again).

| Approach | Defects found | Recall | False positives | Precision |
|---|---|---|---|---|
| A deterministic | 5 / 7 | 0.71 | 4 | 0.56 |
| B LLM-only | 3 / 7 | 0.43 | 19 | 0.14 |
| **C Lazarus** | **6 / 7** | **0.86** | **2** | **0.75** |

Notes on these results:
- **The inherited c3 policy violation.** Lazarus found it in run 3, after the court fix described below. Neither A nor B found it in any run. A reported the policy result but not as "inherited", because A has no notion of legacy-vs-policy attribution.
- **The c4 false positives.** Lazarus's two false positives (run 3) were `source-supported` test-weakness observations on the clean program, not behavioural claims. It made no false behavioural claims on c4 in either run.
- **c5 (unsupported program).** Lazarus raised no counted false positives, but it also did not file an explicit `unsupported` finding. It reported parsing concerns, which the court rejected.
- **c2 rounding defect.** B missed it in run 2.
- **Cost and time:** Lazarus used 3.92M tokens over the 8 case-runs, an estimated **$2.99** in total (about $0.37 per case), and 1967 s of wall time. B used about 5k tokens per case.
- **Dynamic tool selection.** Tool sequences differed by case and finding (see the JSON).
  - c2 added `mutation_test`.
  - c3 called `policy_check` after a targeted run.
  - c5 called `consult_specialist` twice, after generating code for an unsupported program failed.
  - The clean c4 used many extra targeted `run_both` probes before concluding.
- **Run 1, before the fixes, for transparency:** Lazarus 2/4 defects found with 0 FP; B 3/4 with 20 FP; A 3/4 with 2 FP.
  - Lazarus missed c3 in run 1 because the court rejected rule citations written as `BR-006: <condition>`.
  - Quick-mode budgets were also too tight; four of the five runs ended with `budget-exhausted`.

Defects found by running RebirthBench and fixed, each with a regression test in `backend/tests/test_lazarus.py`:
1. The court rejected rule citations that included the condition text. It now normalises to the rule id, which is still validated.
2. The court required observations to come from diffs. For inherited defects the legacy program and the migration agree, so it now also accepts observed values from the cited run's actual outputs.
3. `unsupported` claims checked a parser field that doesn't exist (`first_blocker` is the correct one).

## Live acceptance runs (separate from the benchmark)

| Run | Mode | Outcome | Tokens | Cost |
|---|---|---|---|---|
| Billing financial risk (`live-wholesale-deep-1`) | deep | Both faulty migrations execution-confirmed after the Independent Auditor's challenge and court re-execution. The auditor probed qty 99, 100 and 101. Earlier findings citing invalid rule ids were rejected. | 1.07M, 74 model calls, 71 tool calls | $0.81 |
| Payroll (`live-payroll-quick-1`) | quick | Night premium missing: migration defect, execution-confirmed. Overtime 1.2 vs policy 1.5: policy violation execution-confirmed, policy engine `unresolved` for the incomplete migration. Hypotheses included dead audit-flag code. | 528k | $0.40 |
| Test strength (`live-wholesale-quick-1`) | quick | Ran mutation testing, hunt and Z3 on its own initiative; execution-confirmed the boundary defect. | 393k | $0.30 |
| Clarification and resume (`session.json`, c1) | quick | Paused with a precise business question about the 250 kg threshold. After the answer, the resumed run execution-confirmed the threshold defect. | 137k + 361k | $0.27 (resumed run) |

The **cancellation** run (`session.json`) found a defect: Strands wrapped the job's cancellation, so a cancelled job was recorded as `failed`. It is fixed and covered by a regression test. **Live re-check after the fix (2026-12-04): passed.** A quick investigation on the wholesale demo was cancelled 30 s after it started. It stopped 3.0 s after the request, with investigation and job both `cancelled` (13 tool calls had run; 96.7k tokens, $0.07). See `docs/live/challenge-and-cancel-p71.json`.

The **live Evidence Challenge** targeted the execution-confirmed h4 finding (F3, AND/OR grouping), using a copy of the held-out run data. The objection was "Is this difference real for ordinary orders, or only for an unusual input?". A fresh auditor context ran 5 targeted `run_both` executions; 2 mismatched, including an ordinary order of 100.00 with a promotion, and the other 3 matched. It also ran `policy_check` and found no policy. Its verdict was `upheld`. Court re-validation kept F3 `execution-confirmed`, and the outcome was appended to the finding's challenge history. The challenge used 47.5k tokens, 13 model calls and 57 s, costing $0.04.

## Not claimed

- No claim of superiority beyond these measured runs.
- No statistical significance; this is a small synthetic sample with single trials.
- No claim of whole-program correctness.
- Not tested: GLM 5.3 (AccessDenied for this account) and repeated trials over the full case set.
- No claim that Phase 7.1 reached 7/7, or that it improved held-out recall. On the held-out set Lazarus found 1 of 3 defects, and the post-fix behaviour on h2 and h3 has not been measured live.
