# =====================================================================
# INCOMPLETE MIGRATION FIXTURE -- DELIBERATELY MISSING A RULE (DEMO ONLY)
# Hand-written "migration" of PAYROLL.cbl that silently drops the
# night-shift premium rule. RebirthProof's Ghost Rule Detector must
# report that legacy rule as missing from this candidate.
# =====================================================================
import sys
from decimal import Decimal, ROUND_HALF_UP

CENT = Decimal("0.01")


def fmt(v):
    return f"{v:.2f}".rjust(11)


def main():
    rec = sys.stdin.readline().rstrip("\r\n").ljust(11)[:11]
    emp, hours_s, rate_s, night = rec[0], rec[1:5], rec[5:10], rec[10]
    reason = ""
    if emp not in ("H", "S"):
        reason = "BAD-EMPLOYEE-TYPE"
    elif not hours_s.isdigit() or not rate_s.isdigit():
        reason = "NOT-NUMERIC"
    elif int(hours_s) > 1680:
        reason = "HOURS-OUT-OF-RANGE"
    elif night not in ("Y", "N"):
        reason = "BAD-NIGHT-FLAG"
    if reason:
        print("STATUS=REJECTED")
        print("REASON=" + reason.ljust(20))
        return
    hours = Decimal(int(hours_s)) / 10
    rate = Decimal(int(rate_s)) / 100
    ot_pay = Decimal("0")
    if emp == "S":
        reg_pay = rate * 40
    else:
        reg_hours = Decimal("40") if hours > 40 else hours
        ot_hours = hours - 40 if hours > 40 else Decimal("0")
        reg_pay = (reg_hours * rate).quantize(CENT, rounding=ROUND_HALF_UP)
        ot_pay = (ot_hours * rate * Decimal("1.2")).quantize(CENT, rounding=ROUND_HALF_UP)
    night_prem = Decimal("0")  # night-shift premium rule not migrated
    gross = reg_pay + ot_pay + night_prem
    print("STATUS=OK")
    print("REGULAR-PAY=" + fmt(reg_pay))
    print("OVERTIME-PAY=" + fmt(ot_pay))
    print("NIGHT-PREMIUM=" + fmt(night_prem))
    print("GROSS-PAY=" + fmt(gross))
    print("AUDIT=N")


if __name__ == "__main__":
    main()
