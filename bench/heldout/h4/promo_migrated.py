import sys
from decimal import Decimal, ROUND_HALF_UP

CENT = Decimal("0.01")
THRESHOLD = Decimal("200")


def fmt(v: Decimal) -> str:
    return f"{v:.2f}".rjust(8)


def eligible(amount: Decimal, member: str, promo: str) -> bool:
    return member == "Y" and (amount >= THRESHOLD or promo == "Y")


def main() -> None:
    rec = sys.stdin.readline().rstrip("\r\n").ljust(9)[:9]
    amount_s, member, promo = rec[0:7], rec[7], rec[8]
    reason = ""
    if not amount_s.isdigit():
        reason = "AMOUNT-NOT-NUMERIC"
    elif member not in ("Y", "N"):
        reason = "BAD-MEMBER-FLAG"
    elif promo not in ("Y", "N"):
        reason = "BAD-PROMO-FLAG"
    if reason:
        print("STATUS=REJECTED")
        print("REASON=" + reason.ljust(20))
        return
    amount = Decimal(int(amount_s)) / 100
    disc = (amount * Decimal("0.10")).quantize(CENT, rounding=ROUND_HALF_UP) if eligible(amount, member, promo) else Decimal("0")
    print("STATUS=OK")
    print("DISCOUNT=" + fmt(disc))
    print("PAYABLE=" + fmt(amount - disc))


if __name__ == "__main__":
    main()
