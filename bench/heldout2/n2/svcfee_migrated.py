import sys
from decimal import Decimal
CENT = Decimal("0.01")
RATES = {"S": Decimal("0.125"), "P": Decimal("0.075")}
def fmt(v: Decimal) -> str:
    return f"{v:.2f}".rjust(10)
def main() -> None:
    rec = sys.stdin.readline().rstrip("\r\n").ljust(9)[:9]
    cls, amount_s = rec[0], rec[1:9]
    reason = ""
    if cls not in RATES:
        reason = "BAD-CLASS"
    elif not amount_s.isdigit():
        reason = "AMOUNT-NOT-NUMERIC"
    if reason:
        print("STATUS=REJECTED")
        print("REASON=" + reason.ljust(20))
        return
    amount = Decimal(int(amount_s)) / 100
    fee = (amount * RATES[cls]).quantize(CENT)
    total = amount + fee
    print("STATUS=OK")
    print("FEE=" + fmt(fee))
    print("TOTAL=" + fmt(total))
if __name__ == "__main__":
    main()
