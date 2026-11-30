# ---- RebirthProof COBOL runtime (embedded verbatim into generated programs) ----
import sys
from decimal import Decimal, ROUND_DOWN, ROUND_HALF_UP, getcontext, localcontext

getcontext().prec = 1000  # effectively exact +,-,* like GnuCOBOL's GMP intermediates
COB_MAX_DIGITS = 38  # GnuCOBOL 3.x division shift (verified against cobc 3.1.2)


class CobolDataError(Exception):
    pass


class StopRun(Exception):
    pass


class SizeError(Exception):
    pass


class Alnum:
    """PIC X(n) / group storage as a fixed-length string."""

    def __init__(self, length, value=""):
        self.length = length
        self.text = " " * length
        self.set_text(value)

    def set_text(self, s):
        self.text = s[: self.length].ljust(self.length)

    def display(self):
        return self.text


class Num:
    """Unsigned/signed zoned-decimal PIC [S]9(i)V9(s), value held as Decimal."""

    def __init__(self, int_digits, scale, signed=False, value=0):
        self.int_digits, self.scale, self.signed = int_digits, scale, signed
        self.raw = None  # non-None when storage holds non-numeric characters
        self.value = Decimal(0)
        self.set(Decimal(value))

    @property
    def length(self):
        return self.int_digits + self.scale

    def set(self, v, rounded=False):
        q = Decimal(1).scaleb(-self.scale)
        v = Decimal(v).quantize(q, rounding=ROUND_HALF_UP if rounded else ROUND_DOWN)
        limit = Decimal(10) ** self.int_digits
        if abs(v) >= limit:  # high-order truncation (no ON SIZE ERROR in subset)
            v = (abs(v) % limit).copy_sign(v)
        if not self.signed:
            v = abs(v)
        self.value, self.raw = v + 0, None

    def get(self):
        if self.raw is not None:
            raise CobolDataError("non-numeric data in numeric field: %r" % self.raw)
        return self.value

    def digits(self):
        if self.raw is not None:
            return self.raw
        return str(int(abs(self.value).scaleb(self.scale))).zfill(self.length)[-self.length:]

    def set_text(self, s):
        s = s[: self.length].ljust(self.length)
        if s.isdigit() and s.isascii():
            self.value, self.raw = Decimal(int(s)).scaleb(-self.scale), None
        else:
            self.raw = s

    def is_numeric(self):
        return self.raw is None

    def display(self):
        return self.digits()


class Edited:
    """Numeric-edited PIC using Z, 9, comma and period."""

    def __init__(self, mask):
        self.mask = mask
        self.length = len(mask)
        ip, _, fp = mask.partition(".")
        self.int_digits = sum(c in "Z9" for c in ip)
        self.scale = len(fp)
        self.text = " " * self.length

    def set(self, v, rounded=False):
        n = Num(self.int_digits, self.scale, False)
        n.set(v, rounded)
        digits = iter(n.digits())
        all_z = "9" not in self.mask
        if all_z and n.value == 0:
            self.text = " " * self.length
            return
        out, suppress = [], True
        for c in self.mask:
            if c in "Z9":
                d = next(digits)
                if suppress and c == "Z" and d == "0":
                    out.append(" ")
                else:
                    suppress = False
                    out.append(d)
            elif c == ",":
                out.append(" " if suppress else ",")
            else:  # "."
                suppress = False
                out.append(".")
        self.text = "".join(out)

    def set_text(self, s):
        self.text = s[: self.length].ljust(self.length)

    def display(self):
        return self.text


class Group:
    def __init__(self, children):
        self.children = children
        self.length = sum(c.length for c in children)

    def display(self):
        return "".join(c.display() for c in self.children)

    def set_text(self, s):
        s = s[: self.length].ljust(self.length)
        pos = 0
        for c in self.children:
            c.set_text(s[pos: pos + c.length])
            pos += c.length


def div(a, b):
    """GnuCOBOL cob_decimal_div: quotient truncated at max(sa - sb, 0) + 38 decimal places."""
    if b == 0:
        raise SizeError("division by zero")
    if a == 0:
        return Decimal(0)
    sa, sb = -a.as_tuple().exponent, -b.as_tuple().exponent
    with localcontext() as ctx:
        ctx.prec = 2000
        ia, ib = int(a.scaleb(sa)), int(b.scaleb(sb))
        qs = sa - sb
        shift = COB_MAX_DIGITS + (-qs if qs < 0 else 0)
        q = abs(ia) * 10 ** shift // abs(ib)
        if (ia < 0) != (ib < 0):
            q = -q
        return Decimal(q).scaleb(-(qs + shift))


def acmp(a, b):
    """COBOL alphanumeric comparison: shorter operand padded with spaces."""
    n = max(len(a), len(b))
    a, b = a.ljust(n), b.ljust(n)
    return (a > b) - (a < b)


def accept():
    line = sys.stdin.readline()
    return line.rstrip("\r\n")


def is_numeric_text(s):
    return len(s) > 0 and s.isdigit() and s.isascii()


_OUT = []


def display(*parts, advancing=True):
    _OUT.append("".join(parts) + ("\n" if advancing else ""))


def run(paragraphs):
    try:
        for p in paragraphs:
            p()
    except StopRun:
        pass
    except CobolDataError as e:
        sys.stdout.write("".join(_OUT))
        sys.stderr.write("RUNTIME-ERROR: %s\n" % e)
        sys.exit(1)
    sys.stdout.write("".join(_OUT))
# ---- end runtime ----
