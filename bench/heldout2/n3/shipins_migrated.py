import sys
from decimal import Decimal, ROUND_HALF_UP
CENT = Decimal("0.01")
INS_RATE = Decimal("0.01")
HANDLING_FEE = Decimal("5.00")
def fmt(v: Decimal) -> str:
    return f"{v:.2f}".rjust(10)
def main() -> None:
    rec = sys.stdin.readline().rstrip("\r\n").ljust(9)[:9]
    value_s, fragile = rec[0:8], rec[8]
    reason = ""
    if not value_s.isdigit():
        reason = "VALUE-NOT-NUMERIC"
    elif fragile not in ("Y", "N"):
        reason = "BAD-FRAGILE-FLAG"
    if reason:
        print("STATUS=REJECTED")
        print("REASON=" + reason.ljust(20))
        return
    value = Decimal(int(value_s)) / 100
    insurance = (value * INS_RATE).quantize(CENT, rounding=ROUND_HALF_UP)
    handling = HANDLING_FEE if fragile == "Y" else Decimal("0.00")
    total = insurance + handling
    print("STATUS=OK")
    print("INSURANCE=" + fmt(insurance))
    print("HANDLING=" + fmt(handling))
    print("TOTAL=" + fmt(total))
if __name__ == "__main__":
    main()
