import sys
from decimal import Decimal, ROUND_HALF_UP

CENT = Decimal("0.01")
FEE_RATE = Decimal("0.15")
WINDOW_DAYS = 30


def fmt(v: Decimal) -> str:
    return f"{v:.2f}".rjust(8)


def main() -> None:
    rec = sys.stdin.readline().rstrip("\r\n").ljust(11)[:11]
    days_s, price_s, cond = rec[0:3], rec[3:10], rec[10]
    reason = ""
    if not days_s.isdigit():
        reason = "DAYS-NOT-NUMERIC"
    elif not price_s.isdigit():
        reason = "PRICE-NOT-NUMERIC"
    elif cond not in ("N", "U"):
        reason = "BAD-CONDITION"
    if reason:
        print("STATUS=REJECTED")
        print("REASON=" + reason.ljust(20))
        return
    price = Decimal(int(price_s)) / 100
    fee = Decimal("0")
    refund = Decimal("0")
    if int(days_s) <= WINDOW_DAYS:
        if cond == "U":
            fee = (price * FEE_RATE).quantize(CENT, rounding=ROUND_HALF_UP)
        refund = price - fee
    print("STATUS=OK")
    print("RESTOCK-FEE=" + fmt(fee))
    print("REFUND=" + fmt(refund))


if __name__ == "__main__":
    main()
