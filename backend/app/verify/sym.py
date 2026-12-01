"""Restricted symbolic-execution core shared by the COBOL, Python and Java front-ends.

Values: Python ints/bools or Z3 Int/Bool terms; Dec = exact fixed point (n * 10^-s);
Str = tuple of character codes (int or Z3 Int) plus deferred VarNum numeric texts.
Paths are explored depth-first by deterministic re-execution with forced decision prefixes.
Faithfulness side conditions (`require`) are checked afterwards; if any can be violated on a
feasible path the verdict is UNSUPPORTED rather than an unsound UNSAT.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import z3

z3.set_param("smt.random_seed", 0)


class Unsupported(Exception):
    def __init__(self, reason: str, where: str = ""):
        super().__init__(f"{reason}{' at ' + where if where else ''}")
        self.reason, self.where = reason, where


class Stop(Exception):
    pass


# ---- term helpers -----------------------------------------------------------------
def is_z(x) -> bool:
    return isinstance(x, z3.ExprRef)


def simp(x):
    return z3.simplify(x) if is_z(x) else x


def ite(c, a, b):
    c = simp(c)
    if c is True or (is_z(c) and z3.is_true(c)):
        return a
    if c is False or (is_z(c) and z3.is_false(c)):
        return b
    return z3.If(c, a, b)


def AND(*xs):
    out = []
    for x in xs:
        x = simp(x)
        if x is False or (is_z(x) and z3.is_false(x)):
            return False
        if x is True or (is_z(x) and z3.is_true(x)):
            continue
        out.append(x)
    return True if not out else out[0] if len(out) == 1 else z3.And(*out)


def OR(*xs):
    out = []
    for x in xs:
        x = simp(x)
        if x is True or (is_z(x) and z3.is_true(x)):
            return True
        if x is False or (is_z(x) and z3.is_false(x)):
            continue
        out.append(x)
    return False if not out else out[0] if len(out) == 1 else z3.Or(*out)


def NOT(x):
    x = simp(x)
    if isinstance(x, bool):
        return not x
    return z3.Not(x)


def idiv(a, d: int):
    """Floor division by a positive constant (callers guarantee a >= 0 where it matters)."""
    return a // d if isinstance(a, int) else a / d


def imod(a, d: int):
    return a % d if isinstance(a, int) else a % d


def cmp(a, op: str, b):
    if isinstance(a, int) and isinstance(b, int):
        return {"==": a == b, "!=": a != b, "<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b}[op]
    return {"==": lambda: a == b, "!=": lambda: a != b, "<": lambda: a < b, "<=": lambda: a <= b,
            ">": lambda: a > b, ">=": lambda: a >= b}[op]()


# ---- nonlinear purification ----------------------------------------------------------------
class Purifier:
    """Replaces each product of two non-constant terms by a shared fresh variable.

    `defs` (p == a*b) give exact semantics; `bounds` (interval of p) give a sound
    over-approximation that keeps most queries in linear arithmetic.
    """

    def __init__(self):
        self.memo, self.defs, self.bounds = {}, [], []
        self.var_bounds: dict[str, tuple[int, int]] = {}

    def interval(self, t):
        if isinstance(t, int):
            return t, t
        if z3.is_int_value(t):
            v = t.as_long()
            return v, v
        if z3.is_const(t):
            return self.var_bounds.get(str(t), (None, None))
        k, ch = t.decl().kind(), t.children()
        iv = [self.interval(c) for c in ch]
        if any(lo is None for lo, _ in iv):
            return None, None
        if k == z3.Z3_OP_ADD:
            return sum(lo for lo, _ in iv), sum(hi for _, hi in iv)
        if k == z3.Z3_OP_SUB and len(iv) == 2:
            return iv[0][0] - iv[1][1], iv[0][1] - iv[1][0]
        if k == z3.Z3_OP_UMINUS:
            return -iv[0][1], -iv[0][0]
        if k == z3.Z3_OP_MUL:
            lo, hi = iv[0]
            for a, b in iv[1:]:
                c = [lo * a, lo * b, hi * a, hi * b]
                lo, hi = min(c), max(c)
            return lo, hi
        if k in (z3.Z3_OP_IDIV, z3.Z3_OP_DIV) and z3.is_int_value(ch[1]) and iv[0][0] >= 0:
            d = ch[1].as_long()
            return iv[0][0] // d, iv[0][1] // d
        if k == z3.Z3_OP_MOD and z3.is_int_value(ch[1]):
            return 0, ch[1].as_long() - 1
        if k == z3.Z3_OP_ITE:
            return min(iv[1][0], iv[2][0]), max(iv[1][1], iv[2][1])
        return None, None

    def mul(self, a, b):
        if isinstance(a, int) or isinstance(b, int) or z3.is_int_value(simp(a)) or z3.is_int_value(simp(b)):
            return simp(a * b)
        a, b = simp(a), simp(b)
        # key on canonical form so identical products in the two independent executions share one
        # variable (otherwise Z3 must prove prod_a == prod_b nonlinearly, which is slow/unknown).
        key = tuple(sorted((a.sexpr(), b.sexpr())))
        if key not in self.memo:
            p = z3.Int(f"prod#{len(self.memo)}")
            self.memo[key] = p
            self.defs.append(p == a * b)
            (alo, ahi), (blo, bhi) = self.interval(a), self.interval(b)
            if alo is not None and blo is not None:
                c = [alo * blo, alo * bhi, ahi * blo, ahi * bhi]
                self.bounds.append(z3.And(p >= min(c), p <= max(c)))
                self.var_bounds[str(p)] = (min(c), max(c))
            else:
                self.bounds.append(z3.BoolVal(True))
        return self.memo[key]


PURE = Purifier()


def reset_purifier(var_bounds: dict):
    global PURE
    PURE = Purifier()
    PURE.var_bounds.update(var_bounds)
    return PURE


def mul(a, b):
    return PURE.mul(a, b)


# ---- fixed point ----------------------------------------------------------------------
@dataclass(frozen=True)
class Dec:
    n: object  # scaled integer (int or Z3 Int)
    s: int  # scale

    @staticmethod
    def lit(text: str) -> "Dec":
        text = text.strip()
        neg = text.startswith("-")
        text = text.lstrip("+-")
        ip, _, fp = text.partition(".")
        n = int((ip or "0") + fp)
        return Dec(-n if neg else n, len(fp))

    def up(self, s: int) -> "Dec":
        if s < self.s:
            raise ValueError("up() cannot reduce scale")
        return Dec(self.n * 10 ** (s - self.s), s) if s != self.s else self

    def __add__(self, o):
        s = max(self.s, o.s)
        return Dec(self.up(s).n + o.up(s).n, s)

    def __sub__(self, o):
        s = max(self.s, o.s)
        return Dec(self.up(s).n - o.up(s).n, s)

    def __mul__(self, o):
        return Dec(mul(self.n, o.n), self.s + o.s)

    def neg(self):
        return Dec(-self.n, self.s)

    def compare(self, op, o):
        s = max(self.s, o.s)
        return cmp(self.up(s).n, op, o.up(s).n)


def rescale(ctx, v: Dec, s: int, mode: str, what: str) -> Dec:
    """Reduce/raise scale. mode: 'down' (toward zero) | 'half_up' (half away from zero) | 'half_even'."""
    if s >= v.s:
        return v.up(s)
    d = 10 ** (v.s - s)
    ctx.require(cmp(v.n, ">=", 0), f"rounding/truncation of negative values is not modelled ({what})")
    if mode == "down":
        return Dec(idiv(v.n, d), s)
    if mode == "half_up":
        return Dec(idiv(v.n + d // 2, d), s)
    if mode == "half_even":
        q, r = idiv(v.n, d), imod(v.n, d)
        up = OR(cmp(r, ">", d // 2), AND(cmp(r, "==", d // 2), cmp(imod(q, 2), "==", 1)))
        return Dec(ite(up, q + 1, q), s)
    raise Unsupported(f"rounding mode {mode}")


# ---- strings -------------------------------------------------------------------------
@dataclass(frozen=True)
class VarNum:
    """Minimal-width decimal text of a non-negative Dec with exactly `k` decimals (Python .kf / toPlainString)."""
    v: Dec  # already at scale k
    k: int
    max_int_digits: int = 40


SPACE, ZERO_CH, DOT, COMMA, NL, CR = 32, 48, 46, 44, 10, 13


class Str:
    __slots__ = ("items",)

    def __init__(self, items):
        self.items = tuple(items)

    @staticmethod
    def lit(s: str) -> "Str":
        return Str(ord(c) for c in s)

    def has_var(self) -> bool:
        return any(isinstance(i, VarNum) for i in self.items)

    def __add__(self, o: "Str") -> "Str":
        return Str(self.items + o.items)

    def fixed(self, ctx, where="") -> "Str":
        if not self.has_var():
            return self
        out = []
        for it in self.items:
            out.extend(materialize(ctx, it).items if isinstance(it, VarNum) else [it])
        return Str(out)

    def __len__(self):
        if self.has_var():
            raise Unsupported("length of unmaterialised numeric text")
        return len(self.items)

    def slice(self, ctx, a, b) -> "Str":
        return Str(self.fixed(ctx).items[a:b])

    def pad(self, ctx, n: int, right: bool, fill: int = SPACE) -> "Str":
        if len(self.items) == 1 and isinstance(self.items[0], VarNum) and not right:
            return Str(padded_varnum(ctx, self.items[0], n))
        s = self.fixed(ctx).items
        if len(s) >= n:
            return Str(s)
        pad = (fill,) * (n - len(s))
        return Str(s + pad if right else pad + s)

    def fit(self, ctx, n: int) -> "Str":
        """Truncate/pad on the right to exactly n (COBOL alphanumeric MOVE)."""
        s = self.fixed(ctx).items[:n]
        return Str(s + (SPACE,) * (n - len(s)))

    def eq(self, ctx, o: "Str"):
        a, b = self.fixed(ctx).items, o.fixed(ctx).items
        if len(a) != len(b):
            return False
        return AND(*[cmp(x, "==", y) for x, y in zip(a, b)])

    def lex(self, ctx, o: "Str", op: str, pad_to: int | None = None):
        a, b = list(self.fixed(ctx).items), list(o.fixed(ctx).items)
        if pad_to is not None:
            n = max(len(a), len(b))
            a += [SPACE] * (n - len(a))
            b += [SPACE] * (n - len(b))
        if op in ("==", "!="):
            e = AND(*[cmp(x, "==", y) for x, y in zip(a, b)]) if len(a) == len(b) else False
            return e if op == "==" else NOT(e)
        # lexicographic: build lt from the right
        if len(a) != len(b):
            raise Unsupported("ordered comparison of unequal-length strings")
        lt, eq = False, True
        for x, y in reversed(list(zip(a, b))):
            lt = OR(cmp(x, "<", y), AND(cmp(x, "==", y), lt))
        gt = AND(NOT(lt), NOT(AND(*[cmp(x, "==", y) for x, y in zip(a, b)])))
        eq = AND(*[cmp(x, "==", y) for x, y in zip(a, b)])
        return {"<": lt, ">": gt, "<=": OR(lt, eq), ">=": OR(gt, eq)}[op]

    def is_digits(self, ctx):
        s = self.fixed(ctx).items
        if not s:
            return False
        return AND(*[AND(cmp(c, ">=", 48), cmp(c, "<=", 57)) for c in s])

    def digit_value(self, ctx):
        v = 0
        for c in self.fixed(ctx).items:
            v = v * 10 + (c - 48)
        return simp(v) if is_z(v) else v

    def rstrip_nl(self, ctx) -> "Str":
        s = list(self.fixed(ctx).items)
        while s and isinstance(s[-1], int) and s[-1] in (NL, CR):
            s.pop()
        if s and not isinstance(s[-1], int):
            ctx.require(AND(cmp(s[-1], "!=", NL), cmp(s[-1], "!=", CR)), "symbolic trailing newline")
        return Str(s)

    def truthy(self, ctx):
        return len(self.fixed(ctx).items) > 0


def digits_chars(n, length: int) -> list:
    """Zero-padded low-order `length` digits of non-negative n."""
    return [simp(48 + imod(idiv(n, 10 ** (length - 1 - i)), 10)) for i in range(length)]


def rjust_text(n, width: int, k: int, min_int: int = 1) -> list:
    """Canonical right-aligned decimal text of non-negative n (scale k): leading zeros blank
    except the last `min_int` integer digits."""
    ip_width = width - (k + 1 if k else 0)
    ip = idiv(n, 10 ** k)
    chars = []
    for j in range(ip_width - 1, -1, -1):  # integer positions, most significant first
        d = 48 + imod(idiv(ip, 10 ** j), 10)
        chars.append(simp(d) if j < min_int else simp(ite(cmp(ip, ">=", 10 ** j), d, SPACE)))
    if k:
        chars.append(DOT)
        chars.extend(digits_chars(imod(n, 10 ** k), k))
    return chars


def padded_varnum(ctx, vn: VarNum, width: int) -> list:
    """Right-aligned minimal decimal text in a field of `width` (exact if it fits)."""
    k = vn.k
    ip_width = width - (k + 1 if k else 0)
    ctx.require(cmp(vn.v.n, ">=", 0), "negative numeric text is not modelled")
    ctx.require(cmp(vn.v.n, "<", 10 ** (ip_width + k)), "numeric text wider than its padding")
    return rjust_text(vn.v.n, width, k, 1)


_LEMMAS: dict = {}


def canonical_fixed(key, builder, n, width: int, k: int, min_int: int, bound: int):
    """Return rjust_text(n) iff Z3 proves builder(x) == rjust_text(x) for all 0 <= x < bound.

    Proved once per key and cached. Lets two independently built but equivalent formatting
    formulas become syntactically identical, avoiding per-query re-proofs. None if not proven."""
    if key not in _LEMMAS:
        x = z3.Int("lemma#x")
        a, b = builder(x), rjust_text(x, width, k, min_int)
        ok = len(a) == len(b)
        for p, q in zip(a, b) if ok else []:  # one small proof per character position
            e = cmp(p, "==", q)
            if not is_z(e):
                ok = bool(e)
            else:
                # exact bit-vector encoding of the bounded integer range (bit-blasting decides div/mod
                # by constants quickly); falls back to linear integer arithmetic
                bits = max(8, bound.bit_length() + 2)
                xb = z3.BitVec("lemma#xb", bits)
                s = z3.Solver()
                s.set("timeout", 30000)
                s.add(z3.ULT(xb, bound), z3.Not(z3.substitute(e, (x, z3.BV2Int(xb)))))
                ok = s.check() == z3.unsat
                if not ok:
                    s = z3.SolverFor("QF_LIA")
                    s.set("timeout", 30000)
                    s.add(x >= 0, x < bound, z3.Not(e))
                    ok = s.check() == z3.unsat
            if not ok:
                break
        _LEMMAS[key] = ok
    return rjust_text(n, width, k, min_int) if _LEMMAS[key] else None


def lemma_report() -> dict:
    return {str(k): v for k, v in _LEMMAS.items()}


def materialize(ctx, vn: VarNum) -> Str:
    ctx.require(cmp(vn.v.n, ">=", 0), "negative numeric text is not modelled")
    ip = idiv(vn.v.n, 10 ** vn.k)
    for d in range(1, vn.max_int_digits + 1):
        if ctx.branch(cmp(ip, "<", 10 ** d)):
            chars = digits_chars(ip, d)
            if vn.k:
                chars += [DOT] + digits_chars(imod(vn.v.n, 10 ** vn.k), vn.k)
            return Str(chars)
    raise Unsupported("numeric text too wide")


# ---- path exploration -------------------------------------------------------------------
class Ctx:
    def __init__(self, decide, records: list[Str]):
        self.decide = decide
        self.records = records
        self.rec_i = 0
        self.side: list[tuple[object, str]] = []
        self.events: list[tuple] = []
        self.out: list = []
        self.guards: list = []  # short-circuit guards: side conditions only apply where evaluated

    def branch(self, cond, tag=None) -> bool:
        c = simp(cond)
        if is_z(c) and z3.is_true(c):
            c = True
        elif is_z(c) and z3.is_false(c):
            c = False
        b = c if isinstance(c, bool) else self.decide(c)
        if tag is not None:
            self.events.append((tag, b))
        return b

    def require(self, cond, reason: str):
        c = simp(OR(NOT(AND(*self.guards)), cond)) if self.guards else simp(cond)
        if c is True or (is_z(c) and z3.is_true(c)):
            return
        if c is False or (is_z(c) and z3.is_false(c)):
            raise Unsupported(reason)
        self.side.append((c, reason))

    def next_record(self) -> Str | None:
        if self.rec_i >= len(self.records):
            return None
        r = self.records[self.rec_i]
        self.rec_i += 1
        return r

    def emit(self, s: Str):
        self.out.extend(s.items)


@dataclass
class Path:
    pc: list
    out: list  # characters (after materialisation)
    side: list
    events: list
    end: str


@dataclass
class Exploration:
    paths: list = field(default_factory=list)
    unsupported: list = field(default_factory=list)
    unknown_checks: int = 0
    truncated: bool = False


def explore(run, domain: list, max_paths: int, timeout_ms: int, make_records) -> Exploration:
    res = Exploration()
    stack: list[list[bool]] = [[]]
    solver = z3.Solver()
    solver.set("timeout", timeout_ms)
    solver.add(*domain)
    added = [0]
    while stack:
        if len(res.paths) + len(res.unsupported) >= max_paths:
            res.truncated = True
            break
        prefix = stack.pop()
        pc, decisions = [], []

        def decide(c, prefix=prefix, pc=pc, decisions=decisions):
            i = len(decisions)
            if i < len(prefix):
                b = prefix[i]
            else:
                while added[0] < len(PURE.bounds):  # linear over-approximation only: sound and fast
                    solver.add(PURE.bounds[added[0]])
                    added[0] += 1
                solver.push(); solver.add(*pc, c); t = solver.check(); solver.pop()
                solver.push(); solver.add(*pc, z3.Not(c)); f = solver.check(); solver.pop()
                res.unknown_checks += (t == z3.unknown) + (f == z3.unknown)
                t, f = t != z3.unsat, f != z3.unsat
                if t and f:
                    stack.append(decisions[:] + [False])
                b = t
            decisions.append(b)
            pc.append(c if b else z3.Not(c))
            return b

        ctx = Ctx(decide, make_records())
        try:
            end = "end"
            try:
                run(ctx)
            except Stop:
                end = "stop"
            out = Str(ctx.out).fixed(ctx).items
            res.paths.append(Path(list(pc), list(out), ctx.side, ctx.events, end))
        except Unsupported as e:
            res.unsupported.append({"reason": e.reason, "where": e.where, "pc": list(pc)})
    return res


def lines_of(out: list) -> list[list]:
    lines, cur = [], []
    for c in out:
        if isinstance(c, int) and c == NL:
            lines.append(cur)
            cur = []
        else:
            cur.append(c)
    if cur:
        lines.append(cur)
    return lines


def outputs_differ(a: list, b: list):
    la, lb = lines_of(a), lines_of(b)
    if len(la) != len(lb):
        return True
    diffs = []
    for x, y in zip(la, lb):
        if len(x) != len(y):
            return True
        diffs.append(OR(*[NOT(cmp(p, "==", q)) for p, q in zip(x, y)]))
    return OR(*diffs)
