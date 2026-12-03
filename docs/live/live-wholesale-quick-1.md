# Lazarus investigation #1

- Objective: Are our existing tests strong enough to catch defects in the generated Python migration? Find weaknesses and strengthen them.
- Mode: quick · status: completed
- Model: deepseek.v3.2 (live Amazon Bedrock) · tokens 392507 · model calls 31 · tool calls 30 · est. cost $0.2971
- Classifications come from the deterministic Evidence Court; agent agreement is not evidence.

## Findings
### F1 · execution-confirmed · high: Boundary condition defect in discount calculation for quantity=100
- Rule BR-012 · COBOL file 3 line 90 · candidate file:1 line 46
- Root cause: Python migration uses 'qty > 100' instead of 'qty >= 100' for 10% discount tier boundary
- Business consequence: Customers ordering exactly 100 units receive no quantity discount, paying higher prices than intended
- Evidence: runs [1, 4, 5, 9] · deterministic differences {"DISCOUNT-RATE": {"original": "0.10", "candidate": "0.00", "difference": "-0.10"}, "DISCOUNT": {"original": "100000.00", "candidate": "0.00", "difference": "-100000.00"}, "NET": {"original": "900000.00", "candidate": "1000000.00", "difference": "100000.00"}, "TOTAL": {"original": "900000.00", "candidate": "1000000.00", "difference": "100000.00"}, "TAX": {"original": "0.07", "candidate": "0.08", "difference": "0.01"}}
- Proposed solution: Change line 46 in faulty_migration_whlbill.py from 'elif qty > 100:' to 'elif qty >= 100:'
- Uncertainty: None - defect is confirmed by multiple test runs
- Court checks: ✔ business rule exists; ✔ cobol line exists; ✔ cobol line inside the rule's source span; ✔ candidate resolves; ✔ candidate line exists; ✔ run 1 is for this program and candidate; ✔ run 4 is for this program and candidate; ✔ run 5 is for this program and candidate; ✔ run 9 is for this program and candidate; ✔ observed DISCOUNT-RATE matches a cited execution; ✔ observed DISCOUNT matches a cited execution; ✔ observed NET matches a cited execution; ✔ observed TOTAL matches a cited execution; ✔ a cited real execution shows the behavioural difference

## Hypotheses
- H1 [confirmed] The existing tests may not be strong enough to detect the boundary condition defect at quantity=100 where the Python migration uses 'qty > 100' instead of 'qty >= 100' — The defect is confirmed: at quantity=100, Python gives discount rate 0.00 instead of 0.10. The defect only affects the exact boundary value (100), not values above (101) or below (99). This shows boundary testing is crucial.
- H2 [confirmed] The existing differential testing is strong enough to detect boundary condition defects like the qty>=100 vs qty>100 issue, but may have weaknesses in other areas like rounding behavior or edge cases — The tests are strong enough to detect the boundary condition defect through differential testing, bug hunting, and symbolic checking. The defect was caught by all systematic testing approaches. However, we haven't fully assessed test strength for rounding/precision issues or other subtle defects.
- H3 [confirmed] The main weakness in the test suite is lack of systematic boundary testing for all discount tiers (100, 500, 1000) and rounding edge cases — The 500 boundary works correctly. The main test weakness identified is the lack of systematic testing for all boundary conditions (we only found the 100 boundary defect by chance). A comprehensive test suite should include explicit boundary tests for all discount tiers and rounding edge cases.

## Agent summary (model output, not evidence)
Now let me create a final summary of my findings:
## Final Summary
**Objective Status**: Completed - I have assessed the strength of existing tests for the generated Python migration and identified weaknesses.
**Key Findings**:
1. **Confirmed Defect** (Court-classified as execution-confirmed):
   - **Title**: Boundary condition defect in discount calculation for quantity=100
   - **Severity**: High
   - **Description**: Python migration uses `qty > 100` instead of `qty >= 100` for the 10% discount tier boundary (BR-012)
   - **Impact**: Customers ordering exactly 100 units receive no quantity discount, paying higher prices
   - **Evidence**: Runs 1, 4, 5, 9 show mismatches at quantity=100
   - **Root Cause**: Line 46 in faulty_migration_whlbill.py has incorrect boundary condition
2. **Test Strength Assessment**:
   - **Differential Testing**: Strong - detected 48 mismatches all related to the boundary defect
   - **Bug Hunting**: Effective - found minimal counterexample at quantity=100
   - **Symbolic Checking**: Effective - found SAT counterexample confirming defect
   - **Mutation Testing**: Potentially misleading - showed 100% mutation score but may not test all relevant mutation types
3. **Test Weaknesses Identified**:
   - Lack of systematic boundary testing for all discount tiers (100, 500, 1000)
   - Incomplete assessment of rounding/precision edge cases
   - Mutation testing may not be comprehensive enough to assess true test strength
**Release Readiness**: The candidate fails multiple release gates:
- Differential: 48 mismatches
- Rule coverage: 1 disproven rule (BR-012)
- Formal: Counterexample exists
- Unresolved defects: Hunt run 5 has mismatches
**Recommendations**:
1. Strengthen test suite with explicit boundary tests for all discount tiers
2. Add rounding/precision edge case tests
3. Repair the boundary defect by changing line 46 from `qty > 100` to `qty >= 100`
4. Consider more comprehensive mutation testing strategies
**Open Questions**:
1. Are there approved business policies that should be used for validation?
2. What is the business impact tolerance for pricing calculation errors?
3. Should additional test cases be added to the regression suite based on these findings?
The existing tests are strong enough to detect the seeded boundary defect but could be strengthened with more systematic boundary testing and edge case coverage.