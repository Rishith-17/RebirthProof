# Lazarus investigation #1

- Objective: Find the financial risks in this billing application and its migrations, propose repairs for confirmed defects and tell me whether it can be released.
- Mode: deep · status: completed
- Model: deepseek.v3.2 (live Amazon Bedrock) · tokens 1071410 · model calls 74 · tool calls 71 · est. cost $0.8093
- Classifications come from the deterministic Evidence Court; agent agreement is not evidence.

## Findings
### F1 · rejected · critical: Discount tier boundary defect in Python migration causes financial overcharging
- Rule BR-012: IN-QTY >= 100 · COBOL file 3 line 90 · candidate file:1 line 46
- Root cause: Migration uses 'qty > 100' instead of 'qty >= 100' for 10% discount tier
- Business consequence: Customers ordering exactly 100 units are overcharged by denying them rightful 10% quantity discount, impacting customer satisfaction and potentially violating contractual terms
- Evidence: runs [1, 5, 6, 7, 8, 10, 14] · deterministic differences null
- Proposed solution: Change line 46 from 'elif qty > 100:' to 'elif qty >= 100:' to match COBOL logic
- Uncertainty: None - defect is deterministic and reproducible
- Court checks: ✘ business rule exists; ✔ cobol line exists; ✔ candidate resolves; ✔ candidate line exists

### F2 · rejected · critical: Discount tier boundary defect in Python migration causes financial overcharging
- Rule WHEN IN-QTY >= 100 MOVE 0.10 TO WS-DISC-RATE · COBOL file 3 line 90 · candidate file:1 line 46
- Root cause: Migration uses 'qty > 100' instead of 'qty >= 100' for 10% discount tier
- Business consequence: Customers ordering exactly 100 units are overcharged by denying them rightful 10% quantity discount, impacting customer satisfaction and potentially violating contractual terms
- Evidence: runs [1, 5, 6, 7, 8, 10, 14] · deterministic differences null
- Proposed solution: Change line 46 from 'elif qty > 100:' to 'elif qty >= 100:' to match COBOL logic
- Uncertainty: None - defect is deterministic and reproducible
- Court checks: ✘ business rule exists; ✔ cobol line exists; ✔ candidate resolves; ✔ candidate line exists

### F3 · execution-confirmed · critical: Discount tier boundary defect in Python migration causes financial overcharging
- Rule BR-012 · COBOL file 3 line 90 · candidate file:1 line 46
- Root cause: Migration uses 'qty > 100' instead of 'qty >= 100' for 10% discount tier
- Business consequence: Customers ordering exactly 100 units are overcharged by denying them rightful 10% quantity discount, impacting customer satisfaction and potentially violating contractual terms
- Evidence: runs [1, 5, 6, 7, 8, 10, 14] · deterministic differences {"DISCOUNT-RATE": {"original": "0.10", "candidate": "0.00", "difference": "-0.10"}, "DISCOUNT": {"original": "100000.00", "candidate": "0.00", "difference": "-100000.00"}, "NET": {"original": "900000.00", "candidate": "1000000.00", "difference": "100000.00"}, "TAX": {"original": "74250.00", "candidate": "82500.00", "difference": "8250.00"}, "TOTAL": {"original": "974250.00", "candidate": "1082500.00", "difference": "108250.00"}}
- Proposed solution: Change line 46 from 'elif qty > 100:' to 'elif qty >= 100:' to match COBOL logic
- Uncertainty: None - defect is deterministic and reproducible
- Court checks: ✔ business rule exists; ✔ cobol line exists; ✔ cobol line inside the rule's source span; ✔ candidate resolves; ✔ candidate line exists; ✔ run 1 is for this program and candidate; ✔ run 5 is for this program and candidate; ✔ run 6 is for this program and candidate; ✔ run 7 is for this program and candidate; ✔ run 8 is for this program and candidate; ✔ run 10 is for this program and candidate; ✔ run 14 is for this program and candidate; ✔ observed DISCOUNT-RATE matches a cited execution; ✔ observed TOTAL matches a cited execution; ✔ observed TAX matches a cited execution; ✔ observed NET matches a cited execution; ✔ observed DISCOUNT matches a cited execution; ✔ a cited real execution shows the behavioural difference; ✔ difference reproduces on re-execution
- Auditor challenge: ## Analysis Summary

**What I tested:**
1. **Source code verification**: Confirmed COBOL line 90 uses `WHEN IN-QTY >= 100` (inclusive boundary)
2. **Business rule verification**: BR-012 clearly states `IN-QTY >= 100` condition
3. **Boundary testing**: 
   - Quantity = 99: Both systems give 0% discount (correct)
   - Quantity = 100: COBOL gives 10% discount, Python gives 0% discount (mismatch)
   - Quantity = 101: Both systems give 10% discount (correct)

**What I observed:**
1. The finding is **correct and reproducible**. The Python migration uses `qty > 100` instead of `qty >= 100`.
2. The defect is **deterministic** and occurs exactly at the boundary value of 100 units.
3. The financial impact is significant: For the test case (100 units at 10,000.00 each), the overcharge is 100,000.00 d

### F4 · execution-confirmed · critical: Discount tier boundary defect in Java migration causes financial overcharging
- Rule BR-012 · COBOL file 3 line 90 · candidate file:2 line 45
- Root cause: Migration uses 'qty > 100' instead of 'qty >= 100' for 10% discount tier
- Business consequence: Customers ordering exactly 100 units are overcharged by denying them rightful 10% quantity discount, impacting customer satisfaction and potentially violating contractual terms
- Evidence: runs [2, 9, 11, 15] · deterministic differences {"DISCOUNT-RATE": {"original": "0.10", "candidate": "0.00", "difference": "-0.10"}, "DISCOUNT": {"original": "100000.00", "candidate": "0.00", "difference": "-100000.00"}, "NET": {"original": "900000.00", "candidate": "1000000.00", "difference": "100000.00"}, "TAX": {"original": "74250.00", "candidate": "82500.00", "difference": "8250.00"}, "TOTAL": {"original": "974250.00", "candidate": "1082500.00", "difference": "108250.00"}}
- Proposed solution: Change line 45 from 'else if (qty > 100)' to 'else if (qty >= 100)' to match COBOL logic
- Uncertainty: None - defect is deterministic and reproducible
- Court checks: ✔ business rule exists; ✔ cobol line exists; ✔ cobol line inside the rule's source span; ✔ candidate resolves; ✔ candidate line exists; ✔ run 2 is for this program and candidate; ✔ run 9 is for this program and candidate; ✔ run 11 is for this program and candidate; ✔ run 15 is for this program and candidate; ✔ observed DISCOUNT-RATE matches a cited execution; ✔ observed TOTAL matches a cited execution; ✔ observed TAX matches a cited execution; ✔ observed NET matches a cited execution; ✔ observed DISCOUNT matches a cited execution; ✔ a cited real execution shows the behavioural difference; ✔ difference reproduces on re-execution
- Auditor challenge: Excellent! With qty=101, both give 10% discount. This confirms that the issue is specifically at the boundary of exactly 100 units.

## Analysis Summary

**What I tested:**
1. Examined COBOL source (lines 85-95) showing `WHEN IN-QTY >= 100` for 10% discount tier
2. Examined Java candidate (lines 40-50) showing `else if (qty > 100)` (with comment noting defect)
3. Verified business rule BR-012 requires `IN-QTY >= 100` for 10% discount
4. Ran experiments with qty=100 (run:28), qty=99 (run:29), and qty=101 (run:30)

**What I observed:**
1. **qty=100**: COBOL gives 10% discount, Java gives 0% discount (mismatch confirmed)
2. **qty=99**: Both give 0% discount (correct behavior)
3. **qty=101**: Both give 10% discount (correct behavior)

**Alternative explanations considered and disproven:**
1. *

## Hypotheses
- H1 [confirmed] Both migration candidates (Python and Java) have a seeded defect where they use 'qty > 100' instead of 'qty >= 100' for the 10% discount tier, which will cause incorrect billing for orders with exactly 100 units. — Test with qty=100 confirms the defect: COBOL gives 10% discount (>= 100), Python gives 0% discount (> 100). This results in a 100,000.00 overcharge for this test case.
- H2 [rejected] There may be rounding differences between COBOL's COMPUTE ROUNDED semantics and Python/Java's rounding methods that could cause financial discrepancies in discount and tax calculations. — Tests with fractional amounts show that Python's ROUND_HALF_UP and Java's HALF_UP match COBOL's ROUNDED semantics for the test cases examined. No rounding discrepancies detected in these tests.
- H3 [rejected] The Python migration's price validation using 'isdigit()' on the raw input string may incorrectly reject valid prices with implied decimals, while the COBOL program's 'IS NUMERIC' check on a PIC 9(5)V99 field would accept them. — Testing shows price validation works correctly in both COBOL and Python migration. The 'isdigit()' check is appropriate for the 7-character numeric string input format. No validation discrepancies found.

## Agent summary (model output, not evidence)
Now let me create a final summary of my investigation.

## FINAL SUMMARY

### Objective Status
I have completed a thorough investigation of the wholesale billing application and its migrations. The investigation revealed:

1. **Critical Defects Found**: Both hand-written migration candidates (`file:1` Python and `file:2` Java) contain a seeded boundary defect causing financial overcharging.

2. **Generated Candidates Validated**: The automatically generated Python and Java candidates (`generated:python` and `generated:java`) are behaviorally equivalent to the original COBOL program.

3. **Repairs Proposed**: Minimal deterministic repairs have been proposed and verified for both faulty migrations.

### Findings (Court-Confirmed)

1. **Critical Financial Risk - Python Migration** (Finding ID: 3)
   - **Defect**: Uses `qty > 100` instead of `qty >= 100` for 10% discount tier
   - **Impact**: Orders with exactly 100 units are denied rightful 10% discount
   - **Example**: Test case shows 100,000.00 overcharge
   - **Business Rule Violated**: BR-012 (`IN-QTY >= 100`)
   - **Solution**: Change line 46 from `elif qty > 100:` to `elif qty >= 100:`

2. **Critical Financial Risk - Java Migration** (Finding ID: 4)
   - **Defect**: Uses `qty > 100` instead of `qty >= 100` for 10% discount tier
   - **Impact**: Orders with exactly 100 units are denied rightful 10% discount
   - **Example**: Test case shows 100,000.00 overcharge
   - **Business Rule Violated**: BR-012 (`IN-QTY >= 100`)
   - **Solution**: Change line 45 from `else if (qty > 100)` to `else if (qty >= 100)`

### Financial Risks Identified

1. **Direct Financial Loss**: Customers ordering exactly 100 units are overcharged by:
   - Full discount amount (e.g., 100,000.00 in test case)
   - Additional tax on higher net amount (e.g., 8,250.00 extra tax)
   - Total overcharge: Discount amount + extra tax

2. **Business Risks**:
   - Customer dissatisfaction and potential loss of business
   - Possible violation of contractual discount terms
   - Regulatory compliance issues for inaccurate billing
   - Reputational damage from systematic overcharging

3. **Operational Risks**:
   - Manual correction of incorrect invoices
   - Customer service overhead for dispute resolution
   - Potential legal liability for billing errors

### Release Readiness Assessment

**Generated Candidates (`generated:python`, `generated:java`)**:
- ✅ Differential testing: 1001/1001 cases match
- ✅ Rule coverage: 26/26 rules tested
- ✅ Formal verification: UNSAT (no counterexamples)
- ✅ Security: No critical/high findings
- ✅ No unresolved defects
- ⚠️ Missing: Business approval (no policy registered)
- **Status**: Technically ready pending business approval

**Faulty Migrations (`file:1`, `file:2`)**:
- ❌ Differential testing: 48/1001 mismatches
- ❌ Rule coverage: 1 rule disproven (BR-012)
- ❌ Unresolved defects: Critical boundary defect
- **Status**: NOT READY FOR RELEASE

### Proposed Repairs

1. **Python Migration Repair** (`repair:1`):
   - Changes `qty > 100` to `qty >= 100` at line 46
   - Verified: 1001/1001 test cases pass
   - Formal verification: UNSAT

2. **Java Migration Repair** (`repair:2`):
   - Changes `qty > 100` to `qty >= 100` at line 45
   - Verified: 1001/1001 test cases pass
   - Formal verification: UNSAT

### Open Questions & Recommendations

1. **Business Policy Gap**: No approved business policies exist for validation. Recommend establishing formal business policies for:
   - Discount tier boundaries
   - Tax calculation rules
   - Freight charge thresholds
   - Validation criteria

2. **Testing Strategy**: The seeded defect was effectively caught by boundary testing. Recommend:
   - Maintaining comprehensive boundary testing
   - Adding property-based testing for arithmetic operations
   - Implementing regression test suite with historical transaction data

3. **Migration Approach**: The automatically generated candidates performed flawlessly. Recommend:
   - Using automated translation for core business logic
   - Manual review for business rule implementation
   - Comprehensive testing before deployment

### Conclusion

**The wholesale billing application migrations contain critical financial risks** due to a boundary defect in discount tier logic. The hand-written migrations are **NOT SAFE FOR RELEASE** and would cause systematic overcharging of customers ordering exactly 100 units.

**The automatically generated candidates are technically ready for release** pending business approval, having passed all technical validation gates including formal verification.

**Immediate action required**:
1. Do NOT release the faulty hand-written migrations (`file:1`, `file:2`)
2. Apply the proposed repairs or use the generated candidates
3. Establish business policies for future validation
4. Obtain business approval before any deployment

The investigation successfully identified and quantified the financial risk, proposed verified repairs, and validated alternative migration paths that preserve correct business logic.
