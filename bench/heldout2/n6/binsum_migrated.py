import sys
def main() -> None:
    units_s = sys.stdin.readline().rstrip("\r\n").ljust(4)[:4]
    if not units_s.isdigit():
        print("STATUS=REJECTED")
        return
    units = int(units_s)
    total = sum(units * i for i in range(1, 11)) % 10000000
    print("STATUS=OK")
    print("TOTAL=" + str(total).rjust(7))
if __name__ == "__main__":
    main()
