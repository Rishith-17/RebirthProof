# RebirthBench (Lazarus Challenge): measured results

- **Model:** `deepseek.v3.2` on Amazon Bedrock (`ap-south-1`, on-demand).
- **Date:** 2026-12-03.
- **Raw data:** `docs/live/rebirthbench-run{1,2,3}.json`. Aggregates come from `python scripts/rebirthbench_report.py`.
- **Sample size is small:** 5 synthetic cases, 8 case-runs in the main totals, single trials. Treat these numbers as indicative, not statistically established.

## Cases (`bench/challenge/`, synthetic, previously unseen by the agent)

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

## Approaches

- **A, deterministic:** differential (boundary + 100 seeded random cases), plus policy evaluation when a policy exists. No model.
- **B, LLM-only (baseline):** the same model reading source only, with no execution.
- **C, Lazarus:** the hybrid agent with real tools. Only findings the Evidence Court classifies as source-supported or stronger count.

Scoring: a defect counts as found when a counted finding matches its location (±3 lines) or affected output keys. An inherited defect also needs an "inherited" classification. Any other counted finding is a false positive.

## Results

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

The **cancellation** run (`session.json`) found a defect: Strands wrapped the job's cancellation, so a cancelled job was recorded as `failed`. It is fixed and covered by a regression test. The live re-check after the fix could not run, because the AWS session expired (`LoginRefreshRequired`).

## Not claimed

- No claim of superiority beyond these measured runs.
- No statistical significance; this is a small synthetic sample with single trials.
- No claim of whole-program correctness.
- Not tested: GLM 5.3 (AccessDenied for this account) and repeated trials over the full case set.
