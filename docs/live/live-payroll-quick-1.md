# Lazarus investigation #1

- Objective: Is the migrated payroll correct for the business? Identify any defect, whether it was introduced by the migration or inherited from the legacy system, and its consequences.
- Mode: quick · status: completed
- Model: deepseek.v3.2 (live Amazon Bedrock) · tokens 528139 · model calls 39 · tool calls 38 · est. cost $0.3993
- Classifications come from the deterministic Evidence Court; agent agreement is not evidence.

## Findings
### F1 · execution-confirmed · high: Migration defect: Night-shift premium calculation missing
- Rule BR-012, BR-013 · COBOL file 3 line 79 · candidate file:2 line 43
- Root cause: Python migration does not implement night-shift premium calculation (hardcoded to 0)
- Business consequence: Night-shift workers are underpaid by $0.75 per hour worked
- Evidence: runs [1, 4, 8] · deterministic differences {"NIGHT-PREMIUM": {"original": "30.00", "candidate": "0.00", "difference": "-30.00"}, "GROSS-PAY": {"original": "430.00", "candidate": "400.00", "difference": "-30.00"}}
- Proposed solution: Implement night-shift premium calculation in Python migration: when IN_NIGHT_FLAG == 'Y', calculate NIGHT_PREMIUM = round2(IN_HOURS * 0.75)
- Uncertainty: None
- Court checks: ✔ business rule exists; ✔ cobol line exists; ✔ cobol line inside the rule's source span; ✔ candidate resolves; ✔ candidate line exists; ✔ run 1 is for this program and candidate; ✔ run 4 is for this program and candidate; ✔ run 8 is for this program and candidate; ✔ observed NIGHT-PREMIUM matches a cited execution; ✔ observed GROSS-PAY matches a cited execution; ✔ a cited real execution shows the behavioural difference

### F2 · execution-confirmed · high: Inherited legacy defect: Overtime factor uses 1.2 instead of policy-required 1.5
- Rule BR-011 · COBOL file 3 line 74 · candidate file:2 line 42
- Root cause: Legacy COBOL system uses overtime factor 1.2 (WS-OT-FACTOR), Python migration replicates this incorrect factor
- Business consequence: Hourly employees are underpaid for overtime work (1.2x instead of 1.5x rate)
- Evidence: runs [2] · deterministic differences null
- Proposed solution: Change overtime factor from 1.2 to 1.5 in both legacy and migrated systems to comply with business policy
- Uncertainty: None
- Court checks: ✔ business rule exists; ✔ cobol line exists; ✔ cobol line inside the rule's source span; ✔ candidate resolves; ✔ candidate line exists; ✔ run 2 is for this program and candidate; ✔ observed OVERTIME-PAY matches a cited execution; ✔ policy engine recorded this assertion for the candidate; ✔ policy engine classification is not compliant

## Hypotheses
- H1 [confirmed] The Python migration candidate (incomplete_migration_paycalc.py) does not implement the night-shift premium calculation rule, which is present in the COBOL original (BR-012/BR-013). — The test confirms the Python migration does not calculate night-shift premium. For input with night-shift flag Y and 40 hours, COBOL calculates $30.00 premium (40 * 0.75) while Python returns $0.00.
- H2 [confirmed] The COBOL legacy system uses an overtime factor of 1.2 instead of the business policy requirement of 1.5, which is an inherited legacy defect. — Both COBOL and Python calculate overtime pay of $120.00 for 10 overtime hours at $10/hour (10 * 10 * 1.2). The business policy POL-OT-1 expects $150.00 (10 * 10 * 1.5). This confirms the legacy system violates the approved business policy.
- H3 [refined] The Python migration may have different rounding behavior than COBOL's ROUNDED keyword for regular pay, overtime pay, and night premium calculations. — For the tested cases, rounding behavior appears to match between COBOL's ROUNDED and Python's ROUND_HALF_UP. The main difference is the missing night-shift premium calculation in Python.
- H4 [confirmed] The Python migration correctly implements the hours validation boundary check (rejecting hours > 168). — Both systems correctly reject hours > 168.0 and accept hours = 168.0. The validation logic is correctly implemented in the migration.
- H5 [confirmed] The audit flag logic (hours > 200) is dead code in both systems since hours > 168 are rejected earlier in validation. — Both systems output AUDIT=N for valid inputs. The COBOL audit check for hours > 200 is dead code since such hours are rejected earlier. Python doesn't implement this check.

## Agent summary (model output, not evidence)
I've exhausted the expensive budget. Let me now provide my final summary.
**FINAL SUMMARY**
**Objective Status:** Completed. The migrated payroll is NOT correct for the business due to both migration defects and inherited legacy defects.
**Findings (Court-Validated):**
1. **Migration Defect (High Severity) - Missing Night-Shift Premium Calculation**
   - **Court Classification:** execution-confirmed
   - **Evidence:** Runs 1, 4, 8, 9, 10
   - **Description:** Python migration does not calculate night-shift premium ($0.75 per hour) when night-shift flag is "Y"
   - **Business Impact:** Night-shift workers are underpaid by $0.75 per hour worked
   - **COBOL Rules:** BR-012, BR-013 (lines 79-81)
   - **Python Line:** 43 (hardcoded `night_prem = Decimal("0")`)
   - **Policy Violation:** POL-NIGHT-1 (113/125 violations in candidate vs 0 in original)
2. **Inherited Legacy Defect (High Severity) - Incorrect Overtime Factor**
   - **Court Classification:** execution-confirmed
   - **Evidence:** Runs 2, policy check
   - **Description:** Both legacy COBOL and Python migration use overtime factor 1.2 instead of policy-required 1.5
   - **Business Impact:** Hourly employees underpaid for overtime work (20% less than policy)
   - **COBOL Rules:** BR-011 (lines 75-76)
   - **Python Line:** 42 (`Decimal("1.2")`)
   - **Policy Violation:** POL-OT-1 (41/51 violations in both original and candidate)
**Other Observations:**
- Validation logic (hours > 168 rejection) correctly implemented
- Regular pay calculation (max 40 hours) correctly implemented
- Rounding behavior matches between COBOL ROUNDED and Python ROUND_HALF_UP
- Audit flag logic is dead code in COBOL (hours > 200 check never executes) and missing in Python
- No security vulnerabilities detected
**Release Readiness:** FAIL
- Differential testing: 118 mismatches (all night-shift premium related)
- Rule coverage: Missing 2 rules (night-shift premium calculation)
- Policy compliance: POL-OT-1 unresolved, POL-NIGHT-1 migration-defect
- Formal verification: SAT (differences found)
**Business Consequences:**
1. **Migration introduces new defect:** Night-shift workers receive no premium pay
2. **Legacy defect preserved:** Overtime pay underpaid by using 1.2x instead of 1.5x
3. **Total impact:** Employees systematically underpaid in two categories
**Recommendations:**
1. **Fix migration defect:** Implement night-shift premium calculation in Python
2. **Fix inherited defect:** Change overtime factor from 1.2 to 1.5 in both systems
3. **Business approval needed:** Policy violations require business owner review before release
The migration is not ready for production deployment due to significant payroll calculation errors affecting employee compensation.