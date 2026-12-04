import sys
from decimal import Decimal
PRIME_RATE = Decimal("8.50")
STANDARD_RATE = Decimal("11.00")
def main() -> None:
    rec = sys.stdin.readline().rstrip("\r\n").ljust(10)[:10]
    score_s, income_s, coll = rec[0:3], rec[3:9], rec[9]
    reason = ""
    if not score_s.isdigit():
        reason = "SCORE-NOT-NUMERIC"
    elif not income_s.isdigit():
        reason = "INCOME-NOT-NUMERIC"
    elif coll not in ("Y", "N"):
        reason = "BAD-COLLATERAL-FLAG"
    if reason:
        print("STATUS=REJECTED")
        print("REASON=" + reason.ljust(20))
        return
    score, income = int(score_s), int(income_s)
    eligible = (score >= 700 and income >= 30000) or (score > 650 and coll == "Y")
    rate = Decimal("0")
    if eligible:
        decision = "APPROVED"
        rate = PRIME_RATE if score >= 750 else STANDARD_RATE
    elif score >= 600:
        decision = "REFERRED"
    else:
        decision = "DECLINED"
    print("STATUS=OK")
    print("DECISION=" + decision.ljust(8))
    print("RATE=" + f"{rate:.2f}".rjust(5))
if __name__ == "__main__":
    main()
