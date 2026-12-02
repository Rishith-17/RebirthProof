import sys
from decimal import Decimal, ROUND_HALF_UP

CENT = Decimal("0.01")


def fmt(v: Decimal) -> str:
    return f"{v:.2f}".rjust(10)


def main() -> None:
    rec = sys.stdin.readline().rstrip("\r\n").ljust(10)[:10]
    amount_s, region, new_cust = rec[0:8], rec[8], rec[9]
    reason = ""
    if not amount_s.isdigit():
        reason = "AMOUNT-NOT-NUMERIC"
    elif region not in ("N", "S"):
        reason = "BAD-REGION"
    elif new_cust not in ("Y", "N"):
        reason = "BAD-NEW-CUST-FLAG"
    if reason:
        print("STATUS=REJECTED")
        print("REASON=" + reason.ljust(20))
        return
    amount = Decimal(int(amount_s)) / 100
    base = (amount * Decimal("0.05")).quantize(CENT, rounding=ROUND_HALF_UP)
    region_bonus = Decimal("0")
    new_bonus = Decimal("25.00") if new_cust == "Y" else Decimal("0")
    total = base + region_bonus + new_bonus
    print("STATUS=OK")
    print("BASE-COMMISSION=" + fmt(base))
    print("REGION-BONUS=" + fmt(region_bonus))
    print("NEW-CUSTOMER-BONUS=" + fmt(new_bonus))
    print("COMMISSION=" + fmt(total))


if __name__ == "__main__":
    main()
