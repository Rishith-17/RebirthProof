"""Symbolic semantics of the ORIGINAL COBOL program, interpreted directly from the parser AST.

Independent of the Python/Java translators and runtimes. Models PIC storage, MOVE/COMPUTE/ADD/
SUBTRACT/MULTIPLY, truncation and ROUNDED (half away from zero) for non-negative values, edited
pictures, 88-levels, IF/EVALUATE/PERFORM, DISPLAY and ACCEPT. Division, exponentiation, loops,
negative stores and high-order truncation are UNSUPPORTED (side conditions).
"""
from __future__ import annotations

import re
from decimal import Decimal

from ..cobol.parser import DataItem, Program
from .sym import (AND, NOT, OR, SPACE, Ctx, Dec, Stop, Str, Unsupported, canonical_fixed, cmp, digits_chars, idiv,
                  imod, ite, rescale, simp)


class _Num:
    def __init__(self, it: DataItem):
        self.it, self.n, self.numeric = it, 0, True
        self.chars = None

    def display(self):
        return Str(self.chars if self.chars is not None else digits_chars(self.n, self.it.length))


class _Alnum:
    def __init__(self, it: DataItem, chars):
        self.it, self.chars = it, tuple(chars)

    def display(self):
        return Str(self.chars)


class CobolSym:
    def __init__(self, prog: Program):
        self.p = prog
        self.paras = {p["name"]: p for p in prog.paragraphs}

    # ---- storage ---------------------------------------------------------------------
    def _init(self, ctx: Ctx):
        self.st = {}
        for it in self.p.items.values():
            if it.category == "numeric":
                s = _Num(it)
                v = it.value
                if v is not None and v["k"] == "num":
                    self._store_num(ctx, s, Dec.lit(v["v"]), False)
                self.st[it.name] = s
            elif it.category in ("alnum", "edited"):
                v = it.value
                if it.category == "edited":
                    chars = (SPACE,) * it.length if v is not None else self._edit(ctx, it, Dec(0, it.scale))
                elif v is None or v["k"] == "fig" and v["v"] == "SPACES":
                    chars = (SPACE,) * it.length
                elif v["k"] == "fig":
                    chars = (48,) * it.length
                else:
                    chars = Str.lit(str(v["v"])).fit(ctx, it.length).items
                self.st[it.name] = _Alnum(it, chars)

    def _elem(self, it: DataItem):
        return [it] if it.category != "group" else [e for c in it.children for e in self._elem(c)]

    def display(self, ctx, name) -> Str:
        it = self.p.items[name]
        if it.category == "group":
            out = Str(())
            for e in self._elem(it):
                out = out + self.st[e.name].display()
            return out
        return self.st[name].display()

    def set_text(self, ctx, name, s: Str):
        it = self.p.items[name]
        s = s.fit(ctx, it.length)
        if it.category == "group":
            pos = 0
            for e in self._elem(it):
                self.set_text(ctx, e.name, Str(s.items[pos:pos + e.length]))
                pos += e.length
            return
        st = self.st[name]
        if it.category == "numeric":
            if it.signed:
                raise Unsupported("signed zoned-decimal text is not modelled")
            st.numeric = s.is_digits(ctx)
            st.n = s.digit_value(ctx)
            st.chars = s.items
        else:
            st.chars = s.items

    def _store_num(self, ctx, st: _Num, v: Dec, rounded: bool):
        it = st.it
        q = rescale(ctx, v, it.scale, "half_up" if rounded else "down", it.name)
        ctx.require(cmp(q.n, ">=", 0), f"negative value stored in {it.name} is not modelled")
        ctx.require(cmp(q.n, "<", 10 ** it.length), f"high-order truncation of {it.name} is not modelled")
        st.n, st.numeric, st.chars = q.n, True, None

    def _edit(self, ctx, it: DataItem, v: Dec):
        m = re.fullmatch(r"(Z*)(9+)(?:\.(9+))?", it.edit_mask)
        if m:  # canonical form, used only after Z3 proves it equal to this picture's own semantics
            c = canonical_fixed(("cobol-edit", it.edit_mask), lambda x: self._edit_generic(it, x), v.n,
                                len(it.edit_mask), it.scale, len(m.group(2)), 10 ** (it.int_digits + it.scale))
            if c is not None:
                return tuple(c)
        return self._edit_generic(it, v.n)

    def _edit_generic(self, it: DataItem, n):
        """COBOL numeric-edited picture (Z, 9, comma, period) applied to a non-negative value."""
        digits = digits_chars(n, it.int_digits + it.scale)
        out, suppress, di = [], True, 0
        for c in it.edit_mask:
            if c in "Z9":
                d = digits[di]
                di += 1
                if c == "9":
                    suppress = False
                    out.append(d)
                else:
                    blank = AND(suppress, cmp(d, "==", 48))
                    out.append(simp(ite(blank, SPACE, d)))
                    suppress = blank
            elif c == ",":
                out.append(simp(ite(suppress, SPACE, 44)))
            else:
                suppress = False
                out.append(46)
        if "9" not in it.edit_mask:
            out = [simp(ite(cmp(n, "==", 0), SPACE, ch)) for ch in out]
        return tuple(out)

    def store(self, ctx, name, v: Dec, rounded=False):
        it = self.p.items[name]
        if it.category == "numeric":
            self._store_num(ctx, self.st[name], v, rounded)
        elif it.category == "edited":
            q = rescale(ctx, v, it.scale, "half_up" if rounded else "down", it.name)
            ctx.require(cmp(q.n, ">=", 0), f"negative value in edited {it.name} is not modelled")
            ctx.require(cmp(q.n, "<", 10 ** (it.int_digits + it.scale)), f"high-order truncation of {it.name}")
            self.st[name].chars = self._edit(ctx, it, q)
        else:
            raise Unsupported(f"numeric store into {it.name}")

    # ---- expressions --------------------------------------------------------------------
    def num(self, ctx, e) -> Dec:
        k = e["k"]
        if k == "num":
            return Dec.lit(e["v"])
        if k == "fig" and e["v"] == "ZERO":
            return Dec(0, 0)
        if k == "neg":
            return self.num(ctx, e["e"]).neg()
        if k == "bin":
            if e["op"] in ("/", "**"):
                raise Unsupported("division/exponentiation is not modelled", f"COBOL {e['op']}")
            a, b = self.num(ctx, e["l"]), self.num(ctx, e["r"])
            return a + b if e["op"] == "+" else a - b if e["op"] == "-" else a * b
        if k == "ref":
            it = self.p.items[e["name"]]
            if it.category != "numeric":
                raise Unsupported(f"{it.name} is not numeric")
            st = self.st[it.name]
            ctx.require(st.numeric, f"non-numeric data in {it.name} used arithmetically")
            return Dec(st.n, it.scale)
        raise Unsupported(f"numeric operand {k}")

    def text(self, ctx, e, length=None) -> Str:
        k = e["k"]
        if k == "str":
            return Str.lit(e["v"])
        if k == "fig":
            return Str.lit(" " if e["v"] == "SPACES" else "0" * (length or 1))
        if k == "num":
            return Str.lit(e["v"])
        return self.display(ctx, e["name"])

    def is_num(self, e) -> bool:
        if e["k"] in ("num", "bin", "neg"):
            return True
        if e["k"] == "ref":
            return self.p.items[e["name"]].category == "numeric"
        return False

    def cond(self, ctx, c):
        k = c["k"]
        if k == "and":
            return AND(self.cond(ctx, c["l"]), self.cond(ctx, c["r"]))
        if k == "or":
            return OR(self.cond(ctx, c["l"]), self.cond(ctx, c["r"]))
        if k == "not":
            return NOT(self.cond(ctx, c["c"]))
        if k == "cname":
            fname, vals = self.p.condition_names[c["name"]]
            it = self.p.items[fname]
            if it.category == "numeric":
                v = self.num(ctx, {"k": "ref", "name": fname})
                return OR(*[v.compare("==", Dec.lit(x["v"]) if x["k"] == "num" else Dec(0, 0)) for x in vals])
            cur = self.display(ctx, fname)
            return OR(*[cur.lex(ctx, self.text(ctx, x, it.length), "==", pad_to=True) for x in vals])
        if k == "class":
            it = self.p.items[c["e"]["name"]]
            if c["cls"] == "NUMERIC":
                return self.st[it.name].numeric if it.category == "numeric" else self.display(ctx, it.name).is_digits(ctx)
            if c["cls"] in ("POSITIVE", "NEGATIVE", "ZERO"):
                v = self.num(ctx, c["e"])
                return v.compare({"POSITIVE": ">", "NEGATIVE": "<", "ZERO": "=="}[c["cls"]], Dec(0, 0))
            s = self.display(ctx, it.name).fixed(ctx).items
            return AND(*[OR(cmp(ch, "==", 32), AND(cmp(ch, ">=", 65), cmp(ch, "<=", 90)),
                            AND(cmp(ch, ">=", 97), cmp(ch, "<=", 122))) for ch in s])
        if k == "rel":
            op = "==" if c["op"] == "=" else c["op"]
            l, r = c["l"], c["r"]
            if self.is_num(l) or self.is_num(r) or (l["k"] == "fig" and l["v"] == "ZERO" and self.is_num(r)):
                return self.num(ctx, l).compare(op, self.num(ctx, r))
            ln = (self.p.items[l["name"]].length if l["k"] == "ref" else None) or \
                 (self.p.items[r["name"]].length if r["k"] == "ref" else None)
            return self.text(ctx, l, ln).lex(ctx, self.text(ctx, r, ln), op, pad_to=True)
        raise Unsupported(f"condition {k}")

    # ---- statements ---------------------------------------------------------------------
    def block(self, ctx, stmts, depth):
        for s in stmts:
            getattr(self, "s_" + s["k"].lower())(ctx, s, depth)

    def s_move(self, ctx, s, depth):
        src = s["src"]
        for ref in s["dst"]:
            it = self.p.items[ref["name"]]
            if it.category in ("numeric", "edited") and (self.is_num(src) or (src["k"] == "fig" and src["v"] == "ZERO")):
                self.store(ctx, it.name, self.num(ctx, src))
            else:
                self.set_text(ctx, it.name, self.text(ctx, src, it.length))

    def s_compute(self, ctx, s, depth):
        v = self.num(ctx, s["expr"])
        for t in s["targets"]:
            self.store(ctx, t["ref"]["name"], v, t["rounded"])

    def _arith(self, ctx, s, fn):
        if s["k"] == "DIVIDE":
            raise Unsupported("division is not modelled", "COBOL DIVIDE")
        srcs = [self.num(ctx, x) for x in s["srcs"]]
        op2 = self.num(ctx, s["operand2"]) if s["operand2"] else None
        for t in s["targets"]:
            name = t["ref"]["name"]
            cur = op2 if s["giving"] else self.num(ctx, {"k": "ref", "name": name})
            self.store(ctx, name, fn(srcs, cur), t["rounded"])

    def s_add(self, ctx, s, depth):
        def f(srcs, cur):
            tot = srcs[0]
            for x in srcs[1:]:
                tot = tot + x
            return tot if cur is None else cur + tot
        self._arith(ctx, s, f)

    def s_subtract(self, ctx, s, depth):
        def f(srcs, cur):
            tot = srcs[0]
            for x in srcs[1:]:
                tot = tot + x
            return cur - tot
        self._arith(ctx, s, f)

    def s_multiply(self, ctx, s, depth):
        self._arith(ctx, s, lambda srcs, cur: srcs[0] * cur)

    def s_divide(self, ctx, s, depth):
        self._arith(ctx, s, None)

    def s_if(self, ctx, s, depth):
        if ctx.branch(self.cond(ctx, s["cond"]), tag=("cobol", s["loc"][0])):
            self.block(ctx, s["then"], depth)
        else:
            self.block(ctx, s["else"], depth)

    def s_evaluate(self, ctx, s, depth):
        for w in s["whens"]:
            if ctx.branch(self.cond(ctx, w["cond"]), tag=("cobol", w["loc"][0])):
                self.block(ctx, w["body"], depth)
                return
        if s["other"]:
            ctx.events.append((("cobol", s["other"]["loc"][0]), True))
            self.block(ctx, s["other"]["body"], depth)

    def s_perform(self, ctx, s, depth):
        if s["times"] is not None or s["until"] is not None:
            raise Unsupported("loops (PERFORM TIMES/UNTIL) are not modelled", f"COBOL L{s['loc'][0]}")
        if depth > 32:
            raise Unsupported("PERFORM nesting too deep")
        if s["target"]:
            self.block(ctx, self.paras[s["target"]]["body"], depth + 1)
        else:
            self.block(ctx, s["body"], depth)

    def s_display(self, ctx, s, depth):
        out = Str(())
        for x in s["items"]:
            out = out + self.text(ctx, x)
        ctx.emit(out + (Str.lit("\n") if s["advancing"] else Str(())))

    def s_accept(self, ctx, s, depth):
        rec = ctx.next_record()
        if rec is None:
            raise Unsupported("ACCEPT beyond the declared input records")
        self.set_text(ctx, s["ref"]["name"], rec)

    def s_stop(self, ctx, s, depth):
        raise Stop()

    def s_continue(self, ctx, s, depth):
        pass

    def run(self, ctx: Ctx):
        self._init(ctx)
        for p in self.p.paragraphs:
            self.block(ctx, p["body"], 0)


__all__ = ["CobolSym", "Decimal", "idiv", "imod"]
