import sys
from decimal import Decimal, ROUND_HALF_UP

CENT = Decimal("0.01")
CAP = Decimal("50.00")


def fmt(v: Decimal) -> str:
    return f"{v:.2f}".rjust(10)


def main() -> None:
    rec = sys.stdin.readline().rstrip("\r\n").ljust(10)[:10]
    days_s, amount_s = rec[0:3], rec[3:10]
    reason = ""
    if not days_s.isdigit():
        reason = "DAYS-NOT-NUMERIC"
    elif not amount_s.isdigit():
        reason = "AMOUNT-NOT-NUMERIC"
    elif int(amount_s) == 0:
        reason = "AMOUNT-ZERO"
    if reason:
        print("STATUS=REJECTED")
        print("REASON=" + reason.ljust(20))
        return
    amount = Decimal(int(amount_s)) / 100
    fee = Decimal("0")
    if int(days_s) > 5:
        fee = min((amount * Decimal("0.02")).quantize(CENT, rounding=ROUND_HALF_UP), CAP)
    due = amount + fee
    print("STATUS=OK")
    print("FEE=" + fmt(fee))
    print("DUE=" + fmt(due))


if __name__ == "__main__":
    main()
