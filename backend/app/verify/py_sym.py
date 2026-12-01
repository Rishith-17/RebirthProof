"""Symbolic semantics of an ACTUAL Python candidate, interpreted from its own source (ast).

Supports a restricted subset: module/function definitions, assignments, if/elif/else, return,
str slicing/padding/isdigit/rstrip, int(), Decimal construction, + - *, exact division by a power
of ten, quantize(), f-string ".Nf" formatting, print(), sys.stdin.readline().
Generated RebirthProof programs are recognised only if their embedded runtime is byte-identical
to app/cobol/runtime.py; its API (Num/Alnum/Edited/Group, accept, display, acmp, ...) is then
modelled from the runtime's documented semantics. Anything else raises Unsupported.
"""
from __future__ import annotations

import ast
import re

from ..cobol.translator import RUNTIME_SRC
from .sym import (AND, NOT, OR, SPACE, Ctx, Dec, Stop, Str, Unsupported, VarNum, canonical_fixed, cmp, digits_chars,
                  ite, rescale, simp)

PREC = 28  # default decimal context precision for hand-written code


class _Ret(Exception):
    def __init__(self, v):
        self.v = v


class PyInt:
    __slots__ = ("v",)

    def __init__(self, v):
        self.v = v


class PyDec:
    __slots__ = ("d",)

    def __init__(self, d: Dec):
        self.d = d


class Marker:
    def __init__(self, name):
        self.name = name


# ---- generated-runtime model (semantics of app/cobol/runtime.py) ------------------------
class RNum:
    def __init__(self, ctx, i, s, signed, init: Dec):
        self.i, self.s, self.signed = i, s, signed
        self.n, self.numeric, self.raw = 0, True, None
        self.set(ctx, init, False)

    @property
    def length(self):
        return self.i + self.s

    def set(self, ctx, v: Dec, rounded):
        q = rescale(ctx, v, self.s, "half_up" if rounded else "down", "Num.set")
        ctx.require(cmp(q.n, ">=", 0), "runtime: negative stores are not modelled")
        ctx.require(cmp(q.n, "<", 10 ** self.length), "runtime: high-order truncation is not modelled")
        self.n, self.numeric, self.raw = q.n, True, None

    def get(self, ctx):
        ctx.require(self.numeric, "runtime: non-numeric data used arithmetically")
        return PyDec(Dec(self.n, self.s))

    def set_text(self, ctx, s: Str):
        s = s.fit(ctx, self.length)
        self.numeric, self.n, self.raw = s.is_digits(ctx), s.digit_value(ctx), s.items

    def display(self, ctx):
        return Str(self.raw) if self.raw is not None else Str(digits_chars(self.n, self.length))


class RAlnum:
    def __init__(self, ctx, length, value: Str):
        self.length = length
        self.text = value.fit(ctx, length)

    def set_text(self, ctx, s):
        self.text = s.fit(ctx, self.length)

    def display(self, ctx):
        return self.text


class REdited:
    def __init__(self, mask):
        self.mask = mask
        self.length = len(mask)
        ip, _, fp = mask.partition(".")
        self.i, self.s = sum(c in "Z9" for c in ip), len(fp)
        self.text = Str((SPACE,) * self.length)

    def set(self, ctx, v: Dec, rounded):
        n = RNum(ctx, self.i, self.s, False, Dec(0, 0))
        n.set(ctx, v, rounded)
        m = re.fullmatch(r"(Z*)(9+)(?:\.(9+))?", self.mask)
        if m:  # canonical form only when Z3 proves it equal to the runtime algorithm below
            c = canonical_fixed(("runtime-edit", self.mask), self._generic, n.n, self.length, self.s,
                                len(m.group(2)), 10 ** (self.i + self.s))
            if c is not None:
                self.text = Str(c)
                return
        self.text = Str(self._generic(n.n))

    def _generic(self, nn):
        digits = iter(digits_chars(nn, self.i + self.s))
        out, suppress = [], True
        for c in self.mask:
            if c in "Z9":
                d = next(digits)
                if c == "Z":
                    blank = AND(suppress, cmp(d, "==", 48))
                    out.append(simp(ite(blank, SPACE, d)))
                    suppress = blank
                else:
                    suppress = False
                    out.append(d)
            elif c == ",":
                out.append(simp(ite(suppress, SPACE, 44)))
            else:
                suppress = False
                out.append(46)
        if "9" not in self.mask:
            out = [simp(ite(cmp(nn, "==", 0), SPACE, ch)) for ch in out]
        return out

    def set_text(self, ctx, s):
        self.text = s.fit(ctx, self.length)

    def display(self, ctx):
        return self.text


class RGroup:
    def __init__(self, children):
        self.children = children
        self.length = sum(c.length for c in children)

    def display(self, ctx):
        out = Str(())
        for c in self.children:
            out = out + c.display(ctx)
        return out

    def set_text(self, ctx, s):
        s = s.fit(ctx, self.length)
        pos = 0
        for c in self.children:
            c.set_text(ctx, Str(s.items[pos:pos + c.length]))
            pos += c.length


class PySym:
    def __init__(self, code: str):
        self.code = code
        self.tree = ast.parse(code)
        self.generated = RUNTIME_SRC.rstrip("\n") in code
        self.skip = set()
        if self.generated:
            start = code[: code.index(RUNTIME_SRC.rstrip("\n"))].count("\n") + 1
            end = start + RUNTIME_SRC.rstrip("\n").count("\n")
            self.skip = {id(n) for n in self.tree.body if start <= n.lineno <= end}

    # ---- entry ----------------------------------------------------------------------
    def run(self, ctx: Ctx):
        self.ctx = ctx
        self.g = {"__name__": Str.lit("__main__")}
        self.out_buf = []
        try:
            for node in self.tree.body:
                if id(node) not in self.skip:
                    self.stmt(node, None)
        except Stop:
            pass
        if self.generated:  # runtime buffers DISPLAY output and writes it at exit
            for s in self.out_buf:
                ctx.emit(s)

    def where(self, node):
        return f"Python L{getattr(node, 'lineno', '?')}"

    # ---- statements -------------------------------------------------------------------
    def block(self, body, env):
        for n in body:
            self.stmt(n, env)

    def stmt(self, n, env):
        ctx = self.ctx
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            mods = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module]
            if not set(mods) <= {"sys", "decimal"}:
                raise Unsupported(f"import of {mods}", self.where(n))
            if isinstance(n, ast.ImportFrom):
                for a in n.names:
                    self.g[a.asname or a.name] = Marker(a.name)
            else:
                for a in n.names:
                    self.g[a.asname or a.name] = Marker(a.name)
        elif isinstance(n, ast.FunctionDef):
            self.g[n.name] = n
        elif isinstance(n, ast.Assign):
            v = self.eval(n.value, env)
            for t in n.targets:
                self.assign(t, v, env)
        elif isinstance(n, ast.AugAssign):
            cur = self.eval(n.target, env)
            self.assign(n.target, self.binop(n.op, cur, self.eval(n.value, env), n), env)
        elif isinstance(n, ast.If):
            if ctx.branch(self.truth(self.eval(n.test, env)), tag=("candidate", n.lineno)):
                self.block(n.body, env)
            else:
                self.block(n.orelse, env)
        elif isinstance(n, ast.Return):
            raise _Ret(self.eval(n.value, env) if n.value else None)
        elif isinstance(n, ast.Expr):
            if isinstance(n.value, ast.Constant) and isinstance(n.value.value, str):
                return  # docstring
            self.eval(n.value, env)
        elif isinstance(n, ast.Pass):
            pass
        elif isinstance(n, ast.Raise) and self.generated and isinstance(n.exc, ast.Call) \
                and getattr(n.exc.func, "id", "") == "StopRun":
            raise Stop()
        else:
            raise Unsupported(f"Python statement {type(n).__name__}", self.where(n))

    def assign(self, t, v, env):
        if isinstance(t, ast.Name):
            (env if env is not None else self.g)[t.id] = v
        elif isinstance(t, ast.Tuple) and isinstance(v, tuple) and len(t.elts) == len(v):
            for a, b in zip(t.elts, v):
                self.assign(a, b, env)
        else:
            raise Unsupported("assignment target", self.where(t))

    # ---- expressions -------------------------------------------------------------------
    def lookup(self, name, env, node):
        if env is not None and name in env:
            return env[name]
        if name in self.g:
            return self.g[name]
        if name in ("print", "int", "len", "Decimal", "sys", "True", "False", "None"):
            return Marker(name)
        if self.generated and name in ("Num", "Alnum", "Edited", "Group", "accept", "display", "acmp",
                                       "is_numeric_text", "run", "div"):
            return Marker("rt:" + name)
        raise Unsupported(f"name {name}", self.where(node))

    def truth(self, v):
        if isinstance(v, bool) or (hasattr(v, "sort") and str(v.sort()) == "Bool"):
            return v
        if isinstance(v, Str):
            return v.truthy(self.ctx)
        if isinstance(v, PyInt):
            return NOT(cmp(v.v, "==", 0))
        if isinstance(v, PyDec):
            return NOT(cmp(v.d.n, "==", 0))
        raise Unsupported(f"truth value of {type(v).__name__}")

    def num(self, v) -> Dec:
        if isinstance(v, PyDec):
            return v.d
        if isinstance(v, PyInt):
            return Dec(v.v, 0)
        raise Unsupported(f"numeric operand {type(v).__name__}")

    def prec(self, d: Dec, node):
        if not self.generated:
            ctx = self.ctx
            ctx.require(AND(cmp(d.n, "<", 10 ** PREC), cmp(d.n, ">", -(10 ** PREC))),
                        "Decimal context precision (28 digits) may be exceeded")
        return PyDec(d)

    def binop(self, op, a, b, node):
        if isinstance(op, ast.Add) and isinstance(a, Str) and isinstance(b, Str):
            return a + b
        if isinstance(a, PyInt) and isinstance(b, PyInt):
            if isinstance(op, ast.Add):
                return PyInt(simp(a.v + b.v))
            if isinstance(op, ast.Sub):
                return PyInt(simp(a.v - b.v))
            if isinstance(op, ast.Mult):
                return PyInt(simp(a.v * b.v))
            raise Unsupported(f"int operator {type(op).__name__}", self.where(node))
        if isinstance(a, (PyInt, PyDec)) and isinstance(b, (PyInt, PyDec)):
            x, y = self.num(a), self.num(b)
            if isinstance(op, ast.Add):
                return self.prec(x + y, node)
            if isinstance(op, ast.Sub):
                return self.prec(x - y, node)
            if isinstance(op, ast.Mult):
                return self.prec(x * y, node)
            if isinstance(op, ast.Div) and isinstance(y.n, int) and y.n > 0 and str(y.n).strip("0") == "1":
                k = len(str(y.n)) - 1 - y.s
                if k >= 0:  # exact: division by a positive power of ten
                    return self.prec(Dec(x.n, x.s + k), node)
            raise Unsupported(f"Decimal operator {type(op).__name__} (only exact power-of-ten division)", self.where(node))
        raise Unsupported(f"operator {type(op).__name__} on {type(a).__name__}/{type(b).__name__}", self.where(node))

    def compare(self, a, op, b, node):
        ops = {ast.Eq: "==", ast.NotEq: "!=", ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">="}
        if type(op) in (ast.In, ast.NotIn):
            if not isinstance(b, tuple):
                raise Unsupported("'in' needs a tuple", self.where(node))
            r = OR(*[self.compare(a, ast.Eq(), x, node) for x in b])
            return r if isinstance(op, ast.In) else NOT(r)
        o = ops.get(type(op))
        if o is None:
            raise Unsupported(f"comparison {type(op).__name__}", self.where(node))
        if isinstance(a, Str) and isinstance(b, Str):
            if o in ("==", "!="):
                e = a.eq(self.ctx, b)
                return e if o == "==" else NOT(e)
            return a.lex(self.ctx, b, o)
        if isinstance(a, (PyInt, PyDec)) and isinstance(b, (PyInt, PyDec)):
            return self.num(a).compare(o, self.num(b))
        if a is None or b is None:
            return (a is b) if o == "==" else (a is not b)
        raise Unsupported(f"comparison of {type(a).__name__} and {type(b).__name__}", self.where(node))

    def eval(self, n, env):
        ctx = self.ctx
        if isinstance(n, ast.Constant):
            if isinstance(n.value, bool):
                return n.value
            if isinstance(n.value, int):
                return PyInt(n.value)
            if isinstance(n.value, str):
                return Str.lit(n.value)
            if n.value is None:
                return None
            raise Unsupported(f"constant {n.value!r}", self.where(n))
        if isinstance(n, ast.Name):
            v = self.lookup(n.id, env, n)
            if isinstance(v, Marker) and v.name in ("True", "False"):
                return v.name == "True"
            if isinstance(v, Marker) and v.name == "None":
                return None
            return v
        if isinstance(n, ast.Tuple):
            return tuple(self.eval(e, env) for e in n.elts)
        if isinstance(n, ast.List):
            return [self.eval(e, env) for e in n.elts]
        if isinstance(n, ast.BinOp):
            return self.binop(n.op, self.eval(n.left, env), self.eval(n.right, env), n)
        if isinstance(n, ast.UnaryOp):
            v = self.eval(n.operand, env)
            if isinstance(n.op, ast.Not):
                return NOT(self.truth(v))
            if isinstance(n.op, ast.USub):
                return PyInt(simp(-v.v)) if isinstance(v, PyInt) else self.prec(self.num(v).neg(), n)
            raise Unsupported("unary operator", self.where(n))
        if isinstance(n, ast.BoolOp):
            vals, acc = n.values, None
            first = self.truth(self.eval(vals[0], env))
            acc = first
            for e in vals[1:]:
                guard = acc if isinstance(n.op, ast.And) else NOT(acc)
                ctx.guards.append(guard)
                try:
                    nxt = self.truth(self.eval(e, env))
                finally:
                    ctx.guards.pop()
                acc = AND(acc, nxt) if isinstance(n.op, ast.And) else OR(acc, nxt)
            return acc
        if isinstance(n, ast.Compare):
            left, acc = self.eval(n.left, env), True
            for op, rnode in zip(n.ops, n.comparators):
                right = self.eval(rnode, env)
                acc = AND(acc, self.compare(left, op, right, n))
                left = right
            return acc
        if isinstance(n, ast.IfExp):
            if ctx.branch(self.truth(self.eval(n.test, env)), tag=("candidate", n.lineno)):
                return self.eval(n.body, env)
            return self.eval(n.orelse, env)
        if isinstance(n, ast.Subscript):
            v = self.eval(n.value, env)
            if not isinstance(v, Str):
                raise Unsupported("subscript of non-string", self.where(n))
            s = v.fixed(ctx).items
            if isinstance(n.slice, ast.Slice):
                a = self._const_int(n.slice.lower, env, 0)
                b = self._const_int(n.slice.upper, env, len(s))
                if n.slice.step is not None:
                    raise Unsupported("slice step", self.where(n))
                return Str(s[a:b])
            i = self._const_int(n.slice, env, None)
            if not -len(s) <= i < len(s):
                raise Unsupported("string index out of range", self.where(n))
            return Str((s[i],))
        if isinstance(n, ast.JoinedStr):
            out = Str(())
            for part in n.values:
                if isinstance(part, ast.Constant):
                    out = out + Str.lit(part.value)
                else:
                    out = out + self.fmt(self.eval(part.value, env), part, env)
            return out
        if isinstance(n, ast.Attribute):
            base = self.eval(n.value, env)
            if isinstance(base, Marker) and base.name == "sys" and n.attr == "stdin":
                return Marker("stdin")
            raise Unsupported(f"attribute {n.attr}", self.where(n))
        if isinstance(n, ast.Call):
            return self.call(n, env)
        raise Unsupported(f"Python expression {type(n).__name__}", self.where(n))

    def _const_int(self, node, env, default):
        if node is None:
            return default
        v = self.eval(node, env)
        if not (isinstance(v, PyInt) and isinstance(v.v, int)):
            raise Unsupported("non-constant index", self.where(node))
        return v.v

    def fmt(self, v, part, env):
        spec = ""
        if part.format_spec is not None:
            if not (len(part.format_spec.values) == 1 and isinstance(part.format_spec.values[0], ast.Constant)):
                raise Unsupported("dynamic format spec", self.where(part))
            spec = part.format_spec.values[0].value
        if isinstance(v, Str) and spec == "":
            return v
        if isinstance(v, PyDec) and len(spec) >= 3 and spec[0] == "." and spec[-1] == "f" and spec[1:-1].isdigit():
            k = int(spec[1:-1])
            return Str((VarNum(rescale(self.ctx, v.d, k, "half_even", "format"), k),))
        if isinstance(v, PyInt) and spec == "":
            return Str((VarNum(Dec(v.v, 0), 0),))
        raise Unsupported(f"format spec {spec!r} for {type(v).__name__}", self.where(part))

    # ---- calls ----------------------------------------------------------------------
    def call(self, n, env):
        ctx = self.ctx
        kw = {k.arg: self.eval(k.value, env) for k in n.keywords}
        if isinstance(n.func, ast.Attribute):
            obj = self.eval(n.func.value, env)
            args = [self.eval(a, env) for a in n.args]
            return self.method(obj, n.func.attr, args, kw, n)
        f = self.eval(n.func, env)
        args = [self.eval(a, env) for a in n.args]
        if isinstance(f, ast.FunctionDef):
            if len(f.args.args) != len(args) or f.args.vararg or f.args.kwonlyargs or f.args.defaults or kw:
                raise Unsupported("call signature (only positional, no defaults)", self.where(n))
            local = {a.arg: v for a, v in zip(f.args.args, args)}
            try:
                self.block(f.body, local)
            except _Ret as r:
                return r.v
            return None
        if not isinstance(f, Marker):
            raise Unsupported("call of non-function", self.where(n))
        name = f.name
        if name == "print":
            sep = Str.lit(" ")
            out = Str(())
            for i, a in enumerate(args):
                if isinstance(a, PyInt):
                    a = Str((VarNum(Dec(a.v, 0), 0),))
                elif not isinstance(a, Str):
                    raise Unsupported(f"print of {type(a).__name__}", self.where(n))
                out = out + (sep if i else Str(())) + a
            ctx.emit(out + Str.lit("\n"))
            return None
        if name == "int":
            a = args[0]
            if isinstance(a, PyInt):
                return a
            if isinstance(a, Str) and len(args) == 1:
                s = a.fixed(ctx)
                ctx.require(s.is_digits(ctx), "int() of text that may not be plain digits")
                return PyInt(s.digit_value(ctx))
            raise Unsupported("int() argument", self.where(n))
        if name == "len":
            return PyInt(len(args[0].fixed(ctx)))
        if name == "Decimal":
            a = args[0] if args else PyInt(0)
            if isinstance(a, PyInt):
                return PyDec(Dec(a.v, 0))
            if isinstance(a, PyDec):
                return a
            if isinstance(a, Str) and all(isinstance(c, int) for c in a.items):
                return PyDec(Dec.lit("".join(map(chr, a.items))))
            raise Unsupported("Decimal() argument", self.where(n))
        if name.startswith("rt:"):
            return self.runtime(name[3:], args, kw, n)
        raise Unsupported(f"call of {name}", self.where(n))

    def method(self, obj, m, args, kw, n):
        ctx = self.ctx
        if isinstance(obj, Marker) and obj.name == "stdin" and m == "readline" and not args:
            rec = ctx.next_record()
            if rec is None:
                raise Unsupported("read beyond the declared input records", self.where(n))
            return rec + Str.lit("\n")
        if isinstance(obj, Str):
            if m == "rstrip" and len(args) == 1 and all(isinstance(c, int) for c in args[0].items) \
                    and set(args[0].items) <= {10, 13}:
                return obj.rstrip_nl(ctx)
            if m in ("ljust", "rjust") and len(args) == 1 and isinstance(args[0], PyInt):
                return obj.pad(ctx, args[0].v, right=(m == "ljust"))
            if m == "isdigit" and not args:
                return obj.is_digits(ctx)
            raise Unsupported(f"str.{m}", self.where(n))
        if isinstance(obj, PyDec) and m == "quantize":
            exp = self.num(args[0])
            mode = kw.get("rounding")
            mode = {"ROUND_HALF_UP": "half_up", "ROUND_DOWN": "down", "ROUND_HALF_EVEN": "half_even"}.get(
                mode.name if isinstance(mode, Marker) else "ROUND_HALF_EVEN" if mode is None else "")
            if mode is None or len(args) != 1:
                raise Unsupported("quantize rounding mode", self.where(n))
            return self.prec(rescale(ctx, obj.d, exp.s, mode, "quantize"), n)
        if self.generated and isinstance(obj, (RNum, RAlnum, REdited, RGroup)):
            if m == "set" and isinstance(obj, (RNum, REdited)):
                obj.set(ctx, self.num(args[0]), self.truth(kw.get("rounded", False)) is True)
                return None
            if m == "get" and isinstance(obj, RNum):
                return obj.get(ctx)
            if m == "set_text":
                obj.set_text(ctx, args[0])
                return None
            if m == "display":
                return obj.display(ctx)
            if m == "is_numeric" and isinstance(obj, RNum):
                return obj.numeric
        raise Unsupported(f"method {m} on {type(obj).__name__}", self.where(n))

    def runtime(self, name, args, kw, n):
        ctx = self.ctx
        if name == "Num":
            i, s, signed, init = args
            return RNum(ctx, i.v, s.v, bool(signed), self.num(init))
        if name == "Alnum":
            return RAlnum(ctx, args[0].v, args[1] if len(args) > 1 else Str(()))
        if name == "Edited":
            return REdited("".join(map(chr, args[0].items)))
        if name == "Group":
            return RGroup(args[0])
        if name == "accept":
            rec = ctx.next_record()
            if rec is None:
                raise Unsupported("ACCEPT beyond the declared input records", self.where(n))
            return rec.rstrip_nl(ctx)
        if name == "display":
            out = Str(())
            for a in args:
                out = out + a
            adv = kw.get("advancing", True)
            self.out_buf.append(out + (Str.lit("\n") if adv is True else Str(())))
            return None
        if name == "acmp":
            a, b = args
            k = max(len(a.fixed(ctx)), len(b.fixed(ctx)))
            a, b = a.pad(ctx, k, True), b.pad(ctx, k, True)
            lt, eq = a.lex(ctx, b, "<"), a.eq(ctx, b)
            return PyInt(simp(ite(lt, -1, ite(eq, 0, 1))))
        if name == "is_numeric_text":
            return args[0].is_digits(ctx)
        if name == "run":
            try:
                for f in args[0]:
                    self.block(f.body, {})
            except Stop:
                pass
            return None
        if name == "div":
            raise Unsupported("division is not modelled", self.where(n))
        raise Unsupported(f"runtime {name}", self.where(n))
