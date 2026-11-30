# =====================================================================
# FAULTY MIGRATION FIXTURE -- DELIBERATELY WRONG, FOR DEMO PURPOSES ONLY
# Hand-written "migration" of WHLBILL.cbl containing a seeded defect:
# the 10% quantity tier uses `qty > 100` instead of `qty >= 100`.
# RebirthProof's Digital Twin must detect this automatically.
# =====================================================================
import sys
from decimal import Decimal, ROUND_HALF_UP

CENT = Decimal("0.01")


def fmt(v: Decimal) -> str:
    return f"{v:.2f}".rjust(14)


def main() -> None:
    rec = sys.stdin.readline().rstrip("\r\n").ljust(15)[:15]
    cust, qty_s, price_s, tax, freight = rec[0], rec[1:6], rec[6:13], rec[13], rec[14]
    reason = ""
    if cust not in ("S", "P"):
        reason = "BAD-CUSTOMER-TYPE"
    elif not qty_s.isdigit():
        reason = "QTY-NOT-NUMERIC"
    elif int(qty_s) == 0 or int(qty_s) > 50000:
        reason = "QTY-OUT-OF-RANGE"
    elif not price_s.isdigit():
        reason = "PRICE-NOT-NUMERIC"
    elif int(price_s) == 0:
        reason = "PRICE-ZERO"
    elif tax not in ("Y", "N"):
        reason = "BAD-TAX-FLAG"
    elif freight not in ("Y", "N"):
        reason = "BAD-FREIGHT-FLAG"
    if reason:
        print("STATUS=REJECTED")
        print("REASON=" + reason.ljust(20))
        return
    qty = Decimal(int(qty_s))
    price = Decimal(int(price_s)) / 100
    gross = qty * price
    if qty >= 1000:
        rate = Decimal("0.15")
    elif qty >= 500:
        rate = Decimal("0.12")
    elif qty > 100:  # SEEDED DEFECT: original COBOL uses >= 100
        rate = Decimal("0.10")
    else:
        rate = Decimal("0")
    if cust == "P":
        rate += Decimal("0.02")
    disc = (gross * rate).quantize(CENT, rounding=ROUND_HALF_UP)
    net = gross - disc
    fr = Decimal("25.00") if freight == "Y" and net < 500 else Decimal("0")
    tx = (net * Decimal("0.0825")).quantize(CENT, rounding=ROUND_HALF_UP) if tax == "Y" else Decimal("0")
    total = net + fr + tx
    print("STATUS=OK")
    print("GROSS=" + fmt(gross))
    print("DISCOUNT-RATE=" + f"{rate:.2f}")
    print("DISCOUNT=" + fmt(disc))
    print("NET=" + fmt(net))
    print("FREIGHT=" + fmt(fr))
    print("TAX=" + fmt(tx))
    print("TOTAL=" + fmt(total))


if __name__ == "__main__":
    main()
