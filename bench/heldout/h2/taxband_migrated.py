import sys
from decimal import Decimal, ROUND_HALF_UP

CENT = Decimal("0.01")


def fmt(v: Decimal) -> str:
    return f"{v:.2f}".rjust(10)


def band_rate(income: Decimal) -> Decimal:
    if income > 80000:
        return Decimal("0.30")
    if income > 10000:
        return Decimal("0.10")
    if income > 40000:
        return Decimal("0.20")
    return Decimal("0")


def main() -> None:
    rec = sys.stdin.readline().rstrip("\r\n").ljust(9)[:9]
    income_s, resident = rec[0:8], rec[8]
    reason = ""
    if not income_s.isdigit():
        reason = "INCOME-NOT-NUMERIC"
    elif resident not in ("Y", "N"):
        reason = "BAD-RESIDENT-FLAG"
    if reason:
        print("STATUS=REJECTED")
        print("REASON=" + reason.ljust(20))
        return
    income = Decimal(int(income_s)) / 100
    rate = band_rate(income)
    tax = (income * rate).quantize(CENT, rounding=ROUND_HALF_UP)
    levy = Decimal("150.00") if resident == "N" else Decimal("0")
    print("STATUS=OK")
    print("RATE=" + f"{rate:.2f}")
    print("TAX=" + fmt(tax))
    print("LEVY=" + fmt(levy))
    print("DUE=" + fmt(tax + levy))


if __name__ == "__main__":
    main()
