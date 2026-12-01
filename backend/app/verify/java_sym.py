"""Symbolic semantics of an ACTUAL Java candidate, interpreted from its own source (javalang).

Supports the constructs emitted by the RebirthProof Java translator and by the hand-written
BigDecimal fixtures: fields/locals, if/else, method calls, BigDecimal (new/valueOf/add/subtract/
multiply/setScale/movePointLeft/compareTo/signum/toPlainString), Integer.parseInt, String
(substring/charAt/isEmpty/format/chars().allMatch), StringBuilder, System.out.print(ln),
ternaries, and the embedded runtime API (byte-identical runtime only). Anything else -> Unsupported.
"""
from __future__ import annotations

import javalang

from .py_sym import PyDec, PyInt, RAlnum, REdited, RGroup, RNum
from ..targets.java_translator import RUNTIME_SRC as JAVA_RUNTIME_SRC
from .sym import (AND, NOT, OR, SPACE, Ctx, Dec, Stop, Str, Unsupported, VarNum, cmp, ite, rescale, simp)

ROUND = {"HALF_UP": "half_up", "DOWN": "down", "HALF_EVEN": "half_even"}
RUNTIME_METHODS = {"run", "bd", "fit", "rpDiv", "rpPow", "rpAcmp", "rpOneOf", "rpIsNumericText",
                   "rpIsAlphabetic", "rpAccept", "rpDisplay", "stopRun"}
RUNTIME_FIELDS = {"rpIn", "rpOut", "COB_MAX_DIGITS"}


class _Ret(Exception):
    def __init__(self, v):
        self.v = v


class SB:
    """java.lang.StringBuilder over our Str."""
    def __init__(self):
        self.s = Str(())

    def append(self, v: Str):
        self.s = self.s + v
        return self


class Marker:
    def __init__(self, name):
        self.name = name


class JChar:
    """Java char: a code point, distinct from int for string conversion."""
    __slots__ = ("v",)

    def __init__(self, v):
        self.v = v


class CharStream:
    def __init__(self, s: Str):
        self.s = s


class JavaSym:
    def __init__(self, code: str):
        self.code = code
        self.tree = javalang.parse.parse(code)
        self.cls = self.tree.types[0]
        self.generated = JAVA_RUNTIME_SRC.rstrip("\n") in code
        # The embedded runtime is modelled natively (below); only translator/author methods are interpreted.
        self.methods = {m.name: m for m in self.cls.methods if m.name not in RUNTIME_METHODS}
        self.field_decls = [(d, decl) for d in self.cls.fields for decl in d.declarators
                            if decl.name not in RUNTIME_FIELDS]

    def where(self, node):
        pos = getattr(node, "position", None)
        return f"Java L{pos.line}" if pos else "Java"

    # ---- entry ----------------------------------------------------------------------
    def run(self, ctx: Ctx):
        self.ctx = ctx
        self.fields = {}
        for d, decl in self.field_decls:
            self.fields[decl.name] = self.eval(decl.initializer, {})
        self.out_buf = []
        try:
            if self.generated:
                self.call_method("runParagraphs", [], {})  # runtime run() just drives the paragraphs
            else:
                self.exec_method(self.methods["main"], [None])
        except Stop:
            pass
        for s in self.out_buf:
            ctx.emit(s)

    def call_method(self, name, args, kw):
        m = self.methods[name]
        try:
            return self.exec_method(m, args)
        except _Ret as r:
            return r.v

    def exec_method(self, m, args):
        env = {}
        for p, v in zip(m.parameters, args):
            env[p.name] = v
        try:
            self.block(m.body, env)
        except _Ret as r:
            return r.v
        return None

    # ---- statements -------------------------------------------------------------------
    def block(self, body, env):
        for n in body or []:
            self.stmt(n, env)

    def stmt(self, n, env):
        ctx = self.ctx
        t = type(n).__name__
        if t == "LocalVariableDeclaration":
            for decl in n.declarators:
                env[decl.name] = self.eval(decl.initializer, env) if decl.initializer else None
        elif t == "StatementExpression":
            self.eval(n.expression, env)
        elif t == "IfStatement":
            if ctx.branch(self.truth(self.eval(n.condition, env)), tag=("candidate", n.position.line if n.position else 0)):
                self.stmt(n.then_statement, env)
            elif n.else_statement is not None:
                self.stmt(n.else_statement, env)
        elif t == "BlockStatement":
            self.block(n.statements, env)
        elif t == "ReturnStatement":
            raise _Ret(self.eval(n.expression, env) if n.expression else None)
        else:
            raise Unsupported(f"Java statement {t}", self.where(n))

    # ---- expressions -------------------------------------------------------------------
    def truth(self, v):
        if isinstance(v, bool) or (hasattr(v, "sort") and str(v.sort()) == "Bool"):
            return v
        raise Unsupported("non-boolean used as condition")

    def num(self, v) -> Dec:
        if isinstance(v, PyDec):
            return v.d
        if isinstance(v, PyInt):
            return Dec(v.v, 0)
        raise Unsupported(f"numeric operand {type(v).__name__}")

    def eval(self, n, env):
        if getattr(n, "postfix_operators", None):
            raise Unsupported("postfix ++/-- not modelled", self.where(n))
        v = self._raw(n, env)
        for op in reversed(getattr(n, "prefix_operators", None) or []):
            if op == "!":
                v = NOT(self.truth(v))
            elif op == "-":
                v = PyInt(simp(-v.v)) if isinstance(v, PyInt) else PyDec(self.num(v).neg())
            elif op == "+":
                pass
            else:
                raise Unsupported(f"prefix operator {op}", self.where(n))
        return v

    def _raw(self, n, env):
        ctx = self.ctx
        t = type(n).__name__
        if t == "Literal":
            return self.literal(n)
        if t == "MemberReference":
            return self.member(n, env)
        if t == "This":
            return Marker("this")
        if t == "BinaryOperation":
            return self.binop(n, env)
        if t == "Assignment":
            v = self.eval(n.value, env)
            self.assign(n.expressionl, v, env)
            return v
        if t == "TernaryExpression":
            if ctx.branch(self.truth(self.eval(n.condition, env)), tag=("candidate", n.position.line if n.position else 0)):
                return self.eval(n.if_true, env)
            return self.eval(n.if_false, env)
        if t == "Cast":
            return self.eval(n.expression, env)
        if t == "ClassCreator":
            return self.apply_selectors(self.new(n, env), n.selectors, env)
        if t == "MethodInvocation":
            return self.invoke(n, env)
        raise Unsupported(f"Java expression {t}", self.where(n))

    def literal(self, n):
        v = n.value
        if v.startswith('"'):
            return Str.lit(bytes(v[1:-1], "utf-8").decode("unicode_escape"))
        if v.startswith("'"):
            c = bytes(v[1:-1], "utf-8").decode("unicode_escape")
            return JChar(ord(c))
        if v in ("true", "false"):
            return v == "true"
        if v == "null":
            return None
        return PyInt(int(v.rstrip("Ll")))

    def member(self, n, env):
        name = n.member
        qual = getattr(n, "qualifier", None)
        if qual:  # qualified constant, e.g. BigDecimal.ZERO, RoundingMode.DOWN, Integer.MAX_VALUE
            v = self.qualified_const(qual, name, n)
        elif name in env:
            v = env[name]
        elif name in self.fields:
            v = self.fields[name]
        else:
            return Marker(name)  # bare class name (Integer, BigDecimal, System, ...)
        for sel in n.selectors or []:
            v = self.apply_selector(v, sel, env)
        return v

    def qualified_const(self, qual, name, node):
        if qual == "BigDecimal":
            if name in ("ZERO", "ONE", "TEN"):
                return PyDec(Dec({"ZERO": 0, "ONE": 1, "TEN": 10}[name], 0))
            raise Unsupported(f"BigDecimal.{name}", self.where(node))
        if qual == "RoundingMode":
            return Marker(name)
        if qual == "System" and name == "in":
            return Marker("stdin")
        raise Unsupported(f"{qual}.{name}", self.where(node))

    def assign(self, target, v, env):
        if type(target).__name__ == "MemberReference" and not target.selectors:
            (env if target.member in env else self.fields)[target.member] = v
        else:
            raise Unsupported("assignment target", self.where(target))

    def binop(self, n, env):
        op = n.operator
        if op in ("&&", "||"):
            l = self.truth(self.eval(n.operandl, env))
            ctx = self.ctx
            ctx.guards.append(l if op == "&&" else NOT(l))
            try:
                r = self.truth(self.eval(n.operandr, env))
            finally:
                ctx.guards.pop()
            return AND(l, r) if op == "&&" else OR(l, r)
        a, b = self.eval(n.operandl, env), self.eval(n.operandr, env)
        if op == "+" and (isinstance(a, (Str, SB)) or isinstance(b, (Str, SB))):
            return self.to_str(a) + self.to_str(b)
        a, b = (PyInt(a.v) if isinstance(a, JChar) else a), (PyInt(b.v) if isinstance(b, JChar) else b)
        if op in ("==", "!=", "<", "<=", ">", ">="):
            if isinstance(a, PyInt) and isinstance(b, PyInt):
                return cmp(a.v, op, b.v)
            if isinstance(a, Str) and isinstance(b, Str):
                return a.eq(self.ctx, b) if op == "==" else NOT(a.eq(self.ctx, b)) if op == "!=" else a.lex(self.ctx, b, op)
            if a is None or b is None:
                return (a is b) if op == "==" else (a is not b)
            try:
                return self.num(a).compare(op, self.num(b))
            except Unsupported:
                raise Unsupported(f"comparison of {type(a).__name__} and {type(b).__name__}", self.where(n))
        if isinstance(a, PyInt) and isinstance(b, PyInt):
            r = {"+": a.v + b.v, "-": a.v - b.v, "*": a.v * b.v}.get(op)
            if r is None:
                raise Unsupported(f"int operator {op}", self.where(n))
            return PyInt(simp(r))
        raise Unsupported(f"operator {op}", self.where(n))

    def to_str(self, v) -> Str:
        if isinstance(v, Str):
            return v
        if isinstance(v, SB):
            return v.s
        if isinstance(v, JChar):
            return Str((v.v,))
        if isinstance(v, PyInt):
            return Str((VarNum(Dec(v.v, 0), 0),))
        raise Unsupported(f"string conversion of {type(v).__name__}")

    def new(self, n, env):
        cls = n.type.name
        args = [self.eval(a, env) for a in n.arguments]
        if cls == "BigDecimal":
            a = args[0]
            if isinstance(a, PyInt):
                return PyDec(Dec(a.v, 0))
            if isinstance(a, Str):
                return PyDec(Dec.lit("".join(chr(c) for c in a.items)))
            if isinstance(a, PyDec):
                return a
            raise Unsupported("BigDecimal argument", self.where(n))
        if cls == "StringBuilder":
            return SB()
        if cls in ("BufferedReader", "InputStreamReader"):
            return Marker("reader")
        if self.generated and cls in ("Num", "Alnum", "Edited", "Group"):
            return self.runtime_new(cls, args)
        raise Unsupported(f"new {cls}", self.where(n))

    def runtime_new(self, cls, args):
        ctx = self.ctx
        if cls == "Num":
            i, s, signed, init = args
            d = Dec.lit("".join(chr(c) for c in init.items)) if isinstance(init, Str) else self.num(init)
            return RNum(ctx, i.v, s.v, bool(signed), d)
        if cls == "Alnum":
            return RAlnum(ctx, args[0].v, args[1] if len(args) > 1 else Str(()))
        if cls == "Edited":
            return REdited("".join(chr(c) for c in args[0].items))
        if cls == "Group":
            return RGroup(list(args))

    # ---- method invocation --------------------------------------------------------------
    def invoke(self, n, env):
        ctx = self.ctx
        qual = n.qualifier
        args = [self.eval(a, env) for a in n.arguments]
        base = None
        if qual:
            if qual in env:
                base = env[qual]
            elif qual in self.fields:
                base = self.fields[qual]
            else:
                base = Marker(qual)
        elif n.member in self.methods:
            v = self.call_method(n.member, args, {})
            return self.apply_selectors(v, n.selectors, env)
        else:
            base = Marker("this")
        v = self.dispatch(base, n.member, args, n)
        return self.apply_selectors(v, n.selectors, env)

    def apply_selectors(self, v, selectors, env):
        for sel in selectors or []:
            v = self.apply_selector(v, sel, env)
        return v

    def apply_selector(self, v, sel, env):
        t = type(sel).__name__
        if t == "MethodInvocation":
            if isinstance(v, CharStream) and sel.member == "allMatch":
                lam = sel.arguments[0]
                if type(lam).__name__ != "LambdaExpression" or len(lam.parameters) != 1:
                    raise Unsupported("allMatch argument must be a 1-arg lambda", self.where(sel))
                p0 = lam.parameters[0]
                pname = getattr(p0, "name", None) or getattr(p0, "member", None)
                body = lam.body
                return AND(*[self.truth(self.eval(body, {**env, pname: JChar(c)}))
                             for c in v.s.fixed(self.ctx).items])
            args = [self.eval(a, env) for a in sel.arguments]
            return self.dispatch(v, sel.member, args, sel)
        raise Unsupported(f"selector {t}")

    def dispatch(self, base, member, args, node):
        ctx = self.ctx
        if isinstance(base, Marker) and base.name == "reader" and member == "readLine":
            rec = ctx.next_record()  # BufferedReader.readLine strips the line terminator
            if rec is None:
                raise Unsupported("read beyond declared input records", self.where(node))
            return rec.rstrip_nl(ctx)
        if isinstance(base, Marker):
            return self.static_call(base.name, member, args, node)
        if isinstance(base, SB):
            if member == "append":
                return base.append(self.to_str(args[0]))
            if member == "toString":
                return base.s
            raise Unsupported(f"StringBuilder.{member}", self.where(node))
        if isinstance(base, Str):
            return self.string_method(base, member, args, node)
        if isinstance(base, PyDec):
            return self.bigdecimal(base.d, member, args, node)
        if isinstance(base, PyInt):
            raise Unsupported(f"int method {member}", self.where(node))
        if self.generated and isinstance(base, (RNum, RAlnum, REdited, RGroup)):
            return self.runtime_method(base, member, args, node)
        raise Unsupported(f"method {member} on {type(base).__name__}", self.where(node))

    def static_call(self, cls, member, args, node):
        ctx = self.ctx
        if cls == "Integer" and member == "parseInt":
            s = args[0].fixed(ctx)
            ctx.require(s.is_digits(ctx), "Integer.parseInt of possibly non-digit text")
            return PyInt(s.digit_value(ctx))
        if cls == "BigDecimal":
            if member == "valueOf":
                return PyDec(Dec(args[0].v, 0)) if isinstance(args[0], PyInt) else args[0]
            raise Unsupported(f"BigDecimal.{member}", self.where(node))
        if cls == "String" and member == "format":
            return self.jformat(args, node)
        if cls in ("System.out", "System.err", "out", "err"):
            if member in ("print", "println"):
                self.out_buf.append(self.to_str(args[0]) + (Str.lit("\n") if member == "println" else Str(())))
            elif member == "flush":
                pass
            else:
                raise Unsupported(f"System.out.{member}", self.where(node))
            return None
        if cls == "this":
            return self.runtime_builtin(member, args, node)
        raise Unsupported(f"static {cls}.{member}", self.where(node))

    def runtime_builtin(self, member, args, node):
        ctx = self.ctx
        if member == "bd":
            return PyDec(Dec.lit("".join(chr(c) for c in args[0].items)))
        if member == "rpDisplay":
            out = Str(())
            for a in args[1:]:
                out = out + (a if isinstance(a, Str) else self.to_str(a))
            self.out_buf.append(out + (Str.lit("\n") if args[0] is True else Str(())))
            return None
        if member == "rpAccept":
            rec = ctx.next_record()
            if rec is None:
                raise Unsupported("ACCEPT beyond declared input records", self.where(node))
            return rec.rstrip_nl(ctx)
        if member == "stopRun":
            raise Stop()
        if member == "rpOneOf":
            v = args[0]
            if isinstance(v, PyDec):
                return OR(*[v.d.compare("==", self.num(o)) for o in args[1:]])
            return OR(*[v.eq(ctx, o) for o in args[1:]])
        if member == "rpAcmp":
            a, b = args
            k = max(len(a.fixed(ctx)), len(b.fixed(ctx)))
            a, b = a.pad(ctx, k, True), b.pad(ctx, k, True)
            return PyInt(simp(ite(a.lex(ctx, b, "<"), -1, ite(a.eq(ctx, b), 0, 1))))
        if member == "rpIsNumericText":
            return args[0].is_digits(ctx)
        if member == "rpIsAlphabetic":
            s = args[0].fixed(ctx).items
            return AND(*[OR(cmp(c, "==", 32), AND(cmp(c, ">=", 65), cmp(c, "<=", 90)),
                           AND(cmp(c, ">=", 97), cmp(c, "<=", 122))) for c in s])
        if member in ("rpDiv", "rpPow"):
            raise Unsupported("division/exponentiation is not modelled", self.where(node))
        raise Unsupported(f"runtime builtin {member}", self.where(node))

    def jformat(self, args, node):
        spec = "".join(chr(c) for c in args[0].items)
        val = args[1]
        import re
        m = re.fullmatch(r"%(-?)(\d+)s", spec)
        if m and isinstance(val, Str):
            width = int(m.group(2))
            return val.pad(self.ctx, width, right=bool(m.group(1)))
        if m and isinstance(val, (PyInt, PyDec)):
            width = int(m.group(2))
            return Str((VarNum(self.num(val) if isinstance(val, PyDec) else Dec(val.v, 0),
                               self.num(val).s if isinstance(val, PyDec) else 0),)).pad(self.ctx, width, right=bool(m.group(1)))
        raise Unsupported(f"String.format spec {spec!r}", self.where(node))

    def string_method(self, s: Str, member, args, node):
        ctx = self.ctx
        if member == "charAt":
            i = self._int(args[0], node)
            items = s.fixed(ctx).items
            if not 0 <= i < len(items):
                raise Unsupported("charAt out of range", self.where(node))
            return JChar(items[i])
        if member == "substring":
            items = s.fixed(ctx).items
            a = self._int(args[0], node)
            b = self._int(args[1], node) if len(args) > 1 else len(items)
            return Str(items[a:b])
        if member == "isEmpty":
            return cmp(len(s.fixed(ctx).items), "==", 0)
        if member == "equals":
            return s.eq(ctx, args[0])
        if member == "length":
            return PyInt(len(s.fixed(ctx).items))
        if member == "chars":
            return CharStream(s)
        raise Unsupported(f"String.{member}", self.where(node))

    def bigdecimal(self, d: Dec, member, args, node):
        ctx = self.ctx
        if member == "add":
            return PyDec(d + self.num(args[0]))
        if member == "subtract":
            return PyDec(d - self.num(args[0]))
        if member == "multiply":
            return PyDec(d * self.num(args[0]))
        if member == "negate":
            return PyDec(d.neg())
        if member == "movePointLeft":
            return PyDec(Dec(d.n, d.s + self._int(args[0], node)))
        if member == "movePointRight":
            k = self._int(args[0], node)
            return PyDec(Dec(d.n, d.s - k)) if d.s >= k else PyDec(Dec(d.n * 10 ** (k - d.s), 0))
        if member == "setScale":
            mode = ROUND.get(self._enum(args[1]))
            if mode is None or len(args) != 2:
                raise Unsupported("setScale rounding mode", self.where(node))
            return PyDec(rescale(ctx, d, self._int(args[0], node), mode, "setScale"))
        if member == "compareTo":
            o = self.num(args[0])
            s = max(d.s, o.s)
            x, y = d.up(s).n, o.up(s).n
            return PyInt(simp(ite(cmp(x, "<", y), -1, ite(cmp(x, ">", y), 1, 0))))
        if member == "signum":
            return PyInt(simp(ite(cmp(d.n, ">", 0), 1, ite(cmp(d.n, "<", 0), -1, 0))))
        if member == "toPlainString":
            ctx.require(cmp(d.n, ">=", 0), "toPlainString of negative value is not modelled")
            return Str((VarNum(d, d.s),))
        raise Unsupported(f"BigDecimal.{member}", self.where(node))

    def runtime_method(self, obj, member, args, node):
        ctx = self.ctx
        if member == "set" and isinstance(obj, (RNum, REdited)):
            rounded = args[1] is True if len(args) > 1 else False
            obj.set(ctx, self.num(args[0]), rounded)
            return None
        if member == "get" and isinstance(obj, RNum):
            return obj.get(ctx)
        if member == "setText":
            obj.set_text(ctx, args[0])
            return None
        if member == "display":
            return obj.display(ctx)
        if member == "isNumeric" and isinstance(obj, RNum):
            return obj.numeric
        raise Unsupported(f"runtime method {member}", self.where(node))

    def _int(self, v, node):
        if isinstance(v, PyInt) and isinstance(v.v, int):
            return v.v
        raise Unsupported("non-constant integer argument", self.where(node))

    def _enum(self, v):
        return v.name if isinstance(v, Marker) else None
