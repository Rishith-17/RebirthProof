from decimal import Decimal


def main() -> None:
    total = Decimal("0")
    with open("LEDGER.DAT", encoding="utf-8") as f:
        for line in f:
            total += Decimal(int(line[6:15])) / 100
    print("TOTAL=" + f"{total:.2f}".rjust(12))


if __name__ == "__main__":
    main()
