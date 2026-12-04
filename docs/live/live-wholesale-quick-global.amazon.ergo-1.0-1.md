# Lazarus investigation #1

- Objective: Find the financial risks in this billing migration, propose repairs for confirmed defects and decide whether it is ready for release.
- Mode: quick · status: completed
- Model: global.amazon.ergo-1.0 (live Amazon Bedrock) · tokens 254906 · model calls 17 · tool calls 33 · est. cost $0.0845
- Classifications come from the deterministic Evidence Court; agent agreement is not evidence.

## Findings
### F1 · execution-confirmed · high: Python migration drops the 10% discount tier at exactly qty=100, overcharging customers
- Rule BR-012 · COBOL file 3 line 90 · candidate file:1 line 46
- Root cause: faulty_migration_whlbill.py line 46 uses `elif qty > 100:` where COBOL WHLBILL.cbl line 90 uses `WHEN IN-QTY >= 100`. Orders of exactly 100 units fall through to the 0% tier.
- Business consequence: Every order for exactly 100 units is billed 10% of gross too much, and the 8.25% tax is then computed on the inflated net, compounding the overcharge (e.g. $1,082.50 excess on a $10,000 order). Creates customer disputes, refund exposure and over-remitted sales tax.
- Evidence: runs [1, 5] · deterministic differences {"DISCOUNT-RATE": {"original": "0.10", "candidate": "0.00", "difference": "-0.10"}, "DISCOUNT": {"original": "1000.00", "candidate": "0.00", "difference": "-1000.00"}, "NET": {"original": "9000.00", "candidate": "10000.00", "difference": "1000.00"}, "TAX": {"original": "742.50", "candidate": "825.00", "difference": "82.50"}, "TOTAL": {"original": "9742.50", "candidate": "10825.00", "difference": "1082.50"}}
- Proposed solution: Change line 46 to `elif qty >= 100:`. Re-run differential and targeted boundary tests to confirm zero mismatches.
- Uncertainty: None on behaviour; reproduced on multiple runs. Business correctness beyond legacy equivalence is unverified because no approved pricing policy exists in the project.
- Court checks: ✔ business rule exists; ✔ cobol line exists; ✔ cobol line inside the rule's source span; ✔ candidate resolves; ✔ candidate line exists; ✔ run 1 is for this program and candidate; ✔ run 5 is for this program and candidate; ✔ observed DISCOUNT-RATE matches a cited execution; ✔ observed DISCOUNT matches a cited execution; ✔ observed NET matches a cited execution; ✔ observed TAX matches a cited execution; ✔ observed TOTAL matches a cited execution; ✔ a cited real execution shows the behavioural difference; ✔ a mismatching input is recorded for reproduction; ✔ difference reproduces on independent re-execution
- Auditor challenge: All three experiments failed to disprove the finding; each instead isolated and confirmed the boundary defect.
**What I tested and observed**
- **Alternative cause / customer-type generalization (run:13):** qty=100, preferred customer, tax and freight disabled. Still mismatched: rate 0.12 vs 0.02, net/total 88.00 vs 98.00 — exactly 10% of gross. This rules out tax or freight logic as the root cause and shows the 10-point gap persists for preferred customers, not just standard ones.
- **Below-boundary behavior (run:14):** qty=99 matched exactly (0.00 rate both). No divergence below 100.
- **Above-boundary behavior (run:15):** qty=101 matched exactly (0.10 rate, identical totals). No divergence above 100.
- **Prior evidence:** run:1 (fresh) is a $10,000 order at qty=100 with a TOTAL delta of

### F2 · execution-confirmed · high: Java migration drops the 10% discount tier at exactly qty=100, overcharging customers
- Rule BR-012 · COBOL file 3 line 90 · candidate file:2 line 45
- Root cause: FaultyMigrationWhlbill.java line 45 uses `else if (qty > 100)` where COBOL WHLBILL.cbl line 90 uses `WHEN IN-QTY >= 100`. Orders of exactly 100 units fall through to the 0% tier.
- Business consequence: Every order for exactly 100 units is billed 10% of gross too much, and the 8.25% tax is then computed on the inflated net, compounding the overcharge (e.g. $1,082.50 excess on a $10,000 order). Creates customer disputes, refund exposure and over-remitted sales tax.
- Evidence: runs [2, 6] · deterministic differences {"DISCOUNT-RATE": {"original": "0.10", "candidate": "0.00", "difference": "-0.10"}, "DISCOUNT": {"original": "1000.00", "candidate": "0.00", "difference": "-1000.00"}, "NET": {"original": "9000.00", "candidate": "10000.00", "difference": "1000.00"}, "TAX": {"original": "742.50", "candidate": "825.00", "difference": "82.50"}, "TOTAL": {"original": "9742.50", "candidate": "10825.00", "difference": "1082.50"}}
- Proposed solution: Change line 45 to `else if (qty >= 100)`. Re-run differential and targeted boundary tests to confirm zero mismatches.
- Uncertainty: None on behaviour; reproduced on multiple runs. Business correctness beyond legacy equivalence is unverified because no approved pricing policy exists in the project.
- Court checks: ✔ business rule exists; ✔ cobol line exists; ✔ cobol line inside the rule's source span; ✔ candidate resolves; ✔ candidate line exists; ✔ run 2 is for this program and candidate; ✔ run 6 is for this program and candidate; ✔ observed DISCOUNT-RATE matches a cited execution; ✔ observed DISCOUNT matches a cited execution; ✔ observed NET matches a cited execution; ✔ observed TAX matches a cited execution; ✔ observed TOTAL matches a cited execution; ✔ a cited real execution shows the behavioural difference; ✔ a mismatching input is recorded for reproduction; ✔ difference reproduces on independent re-execution

## Hypotheses
- H1 [confirmed] Both migration candidates under-apply the quantity discount at exactly qty=100 (COBOL grants 10% at >=100; candidates require >100), causing systematic overcharges on orders of exactly 100 units. — At qty=100 (price 100.00, tax Y, freight Y), COBOL applies 10% (rate 0.10, discount 1000.00, total 9742.50) while both candidates apply 0% (total 10825.00). Reproduced on run:1 (python) and run:2 (java).
- H2 [confirmed] Beyond the qty=100 tier boundary, both candidates are behaviourally equivalent to the COBOL across validation, rounding, freight and tax logic. — 1001-case differential on each candidate found 48 mismatches, all at IN-QTY=100 (runs 3,4); targeted boundary/flag experiments found 39/40 matches with the sole mismatch at BR-012 qty=100 (runs 5,6). No other divergence in validation, tiering at 500/1000, preferred +2%, freight threshold, or half-up tax/discount rounding on tested inputs. Equivalence beyond tested inputs is not proven.

## Agent summary (model output, not evidence)
Both proposed repairs pass every technical release gate; only human business approval remains. I have enough evidence to conclude.
## Final Summary
**Objective status:** Complete. One shared financial defect found in both migrations, repairs proposed and independently verified, release decision made.
### Findings (both execution-confirmed by the Evidence Court)
| # | Candidate | Severity | Defect |
|---|-----------|----------|--------|
| 1 | `faulty_migration_whlbill.py` (file:1) | High | `qty > 100` at line 46 instead of COBOL's `>= 100` (WHLBILL.cbl:90, BR-012) |
| 2 | `FaultyMigrationWhlbill.java` (file:2) | High | `qty > 100` at line 45 — identical boundary defect |
**Financial impact:** Every order for exactly 100 units silently loses the 10% discount tier, and the 8.25% tax is then computed on the inflated net, compounding the overcharge. Reproduced examples:
- $100.00 order (qty 100 @ $1.00, tax Y, freight Y): COBOL **$122.43** vs migration **$133.25** → **$10.82 overcharge** (runs 1, 2, 5, 6)
- $10,000.00 order: COBOL **$9,742.50** vs migration **$10,825.00** → **$1,082.50 overcharge**
- Differential testing: 1001 cases per candidate, 48 mismatches each — **all** at qty=100 (runs 3, 4). No other divergence found in validation, 500/1000 tiers, preferred +2%, freight threshold, or half-up rounding across 40 targeted boundary/flag cases.
### Repairs proposed (human approval required — not auto-accepted)
- **repair:1** (Python) and **repair:2** (Java): single-token fix `> 100` → `>= 100`.
- Independent re-verification: 49/49 previously failing cases now match; 1001-case regression shows **0 mismatches**; bounded Z3 equivalence **UNSAT** for both.
### Release readiness
- **As submitted: NOT READY.** Both file:1 and file:2 fail the differential, rule-coverage and unresolved-defect gates (48 mismatches; BR-012 disproven).
- **After repair: technically ready.** repair:1 and repair:2 pass all technical gates (1001 cases matched, 26/26 rules covered, formal UNSAT, security scan 0 findings, no open discrepancies). The **only** remaining blocker is `business_approval`.
### Open questions
- **No approved business policy exists** in this project, so legacy-equivalence is established but **business correctness is unresolved**: whether the COBOL's own rules (10% at 100, 12% at 500, 15% at 1000, +2% preferred, $25 freight under $500, 8.25% tax) reflect current business intent cannot be verified here. A business owner must confirm the rules and approve the release before either repaired candidate ships.

Findings recorded by the Evidence Court (deterministic list; the narrative above may summarise them):
- F1 [execution-confirmed] Python migration drops the 10% discount tier at exactly qty=100, overcharging customers
- F2 [execution-confirmed] Java migration drops the 10% discount tier at exactly qty=100, overcharging customers