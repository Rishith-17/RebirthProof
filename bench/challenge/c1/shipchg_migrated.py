import sys
from decimal import Decimal, ROUND_HALF_UP

CENT = Decimal("0.01")
RATES = {"A": Decimal("1.50"), "B": Decimal("2.25"), "C": Decimal("3.10")}


def fmt(v: Decimal) -> str:
    return f"{v:.2f}".rjust(10)


def main() -> None:
    rec = sys.stdin.readline().rstrip("\r\n").ljust(6)[:6]
    zone, weight_s, express = rec[0], rec[1:5], rec[5]
    reason = ""
    if zone not in RATES:
        reason = "BAD-ZONE"
    elif not weight_s.isdigit():
        reason = "WEIGHT-NOT-NUMERIC"
    elif int(weight_s) == 0 or int(weight_s) > 2000:
        reason = "WEIGHT-OUT-OF-RANGE"
    elif express not in ("Y", "N"):
        reason = "BAD-EXPRESS-FLAG"
    if reason:
        print("STATUS=REJECTED")
        print("REASON=" + reason.ljust(20))
        return
    weight = int(weight_s)
    rate = RATES[zone]
    base = Decimal(weight) * rate
    disc = (base * Decimal("0.05")).quantize(CENT, rounding=ROUND_HALF_UP) if weight > 250 else Decimal("0")
    fee = Decimal("12.00") if express == "Y" else Decimal("0")
    charge = base - disc + fee
    print("STATUS=OK")
    print("RATE=" + fmt(rate))
    print("BASE=" + fmt(base))
    print("DISCOUNT=" + fmt(disc))
    print("EXPRESS=" + fmt(fee))
    print("CHARGE=" + fmt(charge))


if __name__ == "__main__":
    main()
