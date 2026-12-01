# =====================================================================
# FAULTY MIGRATION FIXTURE -- DELIBERATELY WRONG, FOR DEMO PURPOSES ONLY
# Hand-written "migration" of INVCTL.cbl with a seeded defect in the
# reorder rule: it reorders only when stock falls strictly BELOW the
# reorder level (`<`), while the COBOL reorders at or below it (`<=`).
# =====================================================================
import sys
from decimal import Decimal


def main():
    rec = sys.stdin.readline().rstrip("\r\n").ljust(34)[:34]
    item, on_hand_s, level_s, rq_s, cost_s, kind, qty_s = (rec[0:6], rec[6:11], rec[11:16], rec[16:21],
                                                          rec[21:28], rec[28], rec[29:34])
    reason = ""
    if kind not in ("P", "S"):
        reason = "BAD-TXN-TYPE"
    elif not (on_hand_s.isdigit() and qty_s.isdigit() and level_s.isdigit() and rq_s.isdigit() and cost_s.isdigit()):
        reason = "NOT-NUMERIC"
    elif int(qty_s) == 0:
        reason = "INVALID-QUANTITY"
    elif kind == "S" and int(qty_s) > int(on_hand_s):
        reason = "INSUFFICIENT-STOCK"
    elif kind == "P" and int(on_hand_s) + int(qty_s) > 99999:
        reason = "STOCK-OVERFLOW"
    if reason:
        print("STATUS=REJECTED")
        print("ITEM=" + item)
        print("REASON=" + reason.ljust(20))
        return
    on_hand, qty = int(on_hand_s), int(qty_s)
    new = on_hand + qty if kind == "P" else on_hand - qty
    reorder, order_qty = "N", 0
    if new < int(level_s):  # SEEDED DEFECT: original COBOL uses <= (reorder AT the level too)
        reorder, order_qty = "Y", int(rq_s)
    value = Decimal(new) * (Decimal(int(cost_s)) / 100)
    print("STATUS=OK")
    print("ITEM=" + item)
    print("ON-HAND=" + str(new).rjust(6))
    print("REORDER=" + reorder)
    print("ORDER-QTY=" + str(order_qty).rjust(6))
    print("STOCK-VALUE=" + f"{value:.2f}".rjust(14))


if __name__ == "__main__":
    main()
