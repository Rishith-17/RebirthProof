"""Deterministic COBOL-subset -> standalone Java translator.

Reuses the Phase 1 parser AST and the Python translator's type checks (by subclassing);
only emission differs. Fixed-point arithmetic uses java.math.BigDecimal with the same
semantics as app/cobol/runtime.py (both verified against GnuCOBOL by the Digital Twin).
"""
from __future__ import annotations

import hashlib
import re
from decimal import Decimal
from pathlib import Path

from ..cobol.lexer import UnsupportedSyntax
from ..cobol.parser import DataItem, Program
from ..cobol.translator import Translator

JAVA_TRANSLATOR_VERSION = "1.0.0"
RUNTIME_SRC = (Path(__file__).parent / "JavaRuntime.java.txt").read_text(encoding="utf-8")
JAVA_KEYWORDS = set("""abstract assert boolean break byte case catch char class const continue default do double else
enum extends final finally float for goto if implements import instanceof int interface long native new package
private protected public return short static strictfp super switch synchronized this throw throws transient try void
volatile while true false null var record yield sealed permits""".split())
RUNTIME_TYPES = {"Num", "Alnum", "Edited", "Group", "Storage", "StopRun", "SizeError", "CobolDataError"}
RESERVED_MEMBERS = {"rpIn", "rpOut", "bd", "fit", "rpDiv", "rpPow", "rpAcmp", "rpOneOf", "rpIsNumericText",
                    "rpIsAlphabetic", "rpAccept", "rpDisplay", "stopRun", "run", "runParagraphs", "main", "wait",
                    "notify", "notifyAll", "toString", "hashCode", "equals", "getClass", "clone", "finalize",
                    "COB_MAX_DIGITS"}


def camel(name: str, upper_first: bool = False) -> str:
    parts = [p for p in name.lower().split("-") if p]
    s = parts[0] + "".join(p[:1].upper() + p[1:] for p in parts[1:])
    if upper_first:
        s = s[:1].upper() + s[1:]
    return ("n" + s) if s[0].isdigit() else s


def jstr(s: str) -> str:
    out = []
    for ch in s:
        if ch in '\\"':
            out.append("\\" + ch)
        elif 32 <= ord(ch) < 127:
            out.append(ch)
        else:
            out.append(f"\\u{ord(ch):04x}")
    return '"' + "".join(out) + '"'


def class_name(program_id: str) -> str:
    n = re.sub(r"[^A-Za-z0-9]", "", camel(program_id.replace("_", "-"), upper_first=True)) or "Program"
    if n[0].isdigit():
        n = "P" + n
    return n + "Program" if n in RUNTIME_TYPES or n.lower() in JAVA_KEYWORDS or n == "Harness" else n


class JavaTranslator(Translator):
    def __init__(self, prog: Program, source: str):
        super().__init__(prog, source)
        self.cls = class_name(prog.program_id)
        self._names: dict[str, str] = {}
        self._used: set[str] = set(RESERVED_MEMBERS)
        self._loop = 0

    # ---- naming --------------------------------------------------------------
    def _unique(self, key: str, base: str) -> str:
        if key not in self._names:
            n = base
            while n in self._used or n in JAVA_KEYWORDS:
                n += "_"
            self._used.add(n)
            self._names[key] = n
        return self._names[key]

    def f(self, name: str) -> str:
        return self._unique("D:" + name, camel(name))

    def m(self, para: str) -> str:
        return self._unique("P:" + para, camel(para))

    # ---- expressions -----------------------------------------------------------
    def num(self, e: dict) -> str:
        k = e["k"]
        if k == "num":
            return f"bd({jstr(e['v'])})"
        if k == "fig":
            if e["v"] == "ZERO":
                return "BigDecimal.ZERO"
            raise UnsupportedSyntax("SPACES used in numeric context", 0, 0)
        if k == "str":
            raise UnsupportedSyntax(f"alphanumeric literal {e['v']!r} used in arithmetic", 0, 0)
        if k == "neg":
            return f"{self.num(e['e'])}.negate()"
        if k == "bin":
            a = self.num(e["l"])
            op = e["op"]
            if op == "**":
                r = e["r"]
                if r["k"] != "num" or not re.fullmatch(r"\d{1,4}", r["v"]):
                    raise UnsupportedSyntax("Java target: ** exponent must be a non-negative integer literal", 0, 0)
                return f"rpPow({a}, {int(r['v'])})"
            b = self.num(e["r"])
            if op == "/":
                return f"rpDiv({a}, {b})"
            method = {"+": "add", "-": "subtract", "*": "multiply"}[op]
            return f"{a}.{method}({b})"
        it = self.item(e)
        if it.category != "numeric":
            raise UnsupportedSyntax(f"{it.name} is not numeric (PIC {it.pic})", *self.loc(e))
        return f"{self.f(it.name)}.get()"

    def text(self, e: dict, length: int | None = None) -> str:
        k = e["k"]
        if k == "str":
            return jstr(e["v"])
        if k == "fig":
            return jstr(" " if e["v"] == "SPACES" else "0" * (length or 1))
        if k == "num":
            v = Decimal(e["v"])
            if v != v.to_integral_value() or v < 0:
                raise UnsupportedSyntax("non-integer numeric literal in alphanumeric context", 0, 0)
            return jstr(e["v"])
        super().text(e, length)  # reuse Phase 1 type checks (raises on unsupported)
        return f"{self.f(self.item(e).name)}.display()"

    def cond(self, c: dict) -> str:
        k = c["k"]
        if k == "and":
            return f"({self.cond(c['l'])} && {self.cond(c['r'])})"
        if k == "or":
            return f"({self.cond(c['l'])} || {self.cond(c['r'])})"
        if k == "not":
            return f"!{self.cond(c['c'])}" if c["c"]["k"] in ("and", "or", "rel") else f"!({self.cond(c['c'])})"
        if k == "cname":
            super().cond(c)  # validation only
            fname, vals = self.p.condition_names[c["name"]]
            it = self.p.items[fname]
            if it.category == "numeric":
                return f"rpOneOf({self.f(fname)}.get(), {', '.join(self.num(v) for v in vals)})"
            return f"rpOneOf({self.f(fname)}.display(), {', '.join(jstr(self._pad_lit(v, it.length)) for v in vals)})"
        if k == "class":
            super().cond(c)  # validation only
            it = self.item(c["e"])
            n, cls = self.f(it.name), c["cls"]
            if cls == "NUMERIC":
                return f"{n}.isNumeric()" if it.category == "numeric" else f"rpIsNumericText({n}.display())"
            if cls == "ALPHABETIC":
                return f"rpIsAlphabetic({n}.display())"
            sym = {"POSITIVE": ">", "NEGATIVE": "<", "ZERO": "=="}[cls]
            return f"({self.num(c['e'])}.signum() {sym} 0)"
        if k == "rel":
            super().cond(c)  # validation only
            op = "==" if c["op"] == "=" else c["op"]
            lk, rk = self.kind(c["l"]), self.kind(c["r"])
            if "num" in (lk, rk):
                return f"({self.num(c['l'])}.compareTo({self.num(c['r'])}) {op} 0)"
            ln = self._len_of(c["l"]) or self._len_of(c["r"])
            return f"(rpAcmp({self.text(c['l'], ln)}, {self.text(c['r'], ln)}) {op} 0)"
        raise UnsupportedSyntax(f"unsupported condition {k}", 0, 0)

    # ---- statements -------------------------------------------------------------
    def block(self, stmts: list[dict], ind: int):
        for s in stmts:
            self.stmt(s, ind)

    def stmt(self, s: dict, ind: int):
        start = len(self.lines) + 1
        l1, l2 = s["loc"]
        src = self.src_lines[l1 - 1][7:72].strip() if 0 < l1 <= len(self.src_lines) else ""
        self.emit(f"// COBOL L{l1}" + (f"-{l2}" if l2 != l1 else "") + f": {src}", ind)
        try:
            getattr(self, "s_" + s["k"].lower())(s, ind)
        except UnsupportedSyntax as e:
            if not e.line:
                raise UnsupportedSyntax(e.message, l1, s.get("col", 0)) from None
            raise
        self.mapping.append({"cobol": [l1, l2], "java": [start, len(self.lines)], "kind": s["k"]})

    def _set(self, it: DataItem, value: str, rounded: bool, ind: int):
        self.emit(f"{self.f(it.name)}.set({value}, {'true' if rounded else 'false'});", ind)

    def s_move(self, s, ind):
        src = s["src"]
        sk = self.kind(src)
        for ref in s["dst"]:
            it = self.item(ref)
            if it.category == "numeric" or (it.category == "edited" and sk in ("num", "fig") and not (sk == "fig" and src["v"] == "SPACES")):
                if sk == "alnum":
                    raise UnsupportedSyntax("alphanumeric-to-numeric MOVE is not supported", *self.loc(ref))
                self._set(it, self.num(src), False, ind)
            else:
                self.emit(f"{self.f(it.name)}.setText({self.text(src, it.length)});", ind)

    def _guarded(self, ind, guarded, body):
        if guarded:
            self.emit("try {", ind)
            body(ind + 1)
            self.emit("} catch (SizeError e) {", ind)
            self.emit("// size error: remaining receiving fields unchanged", ind + 1)
            self.emit("}", ind)
        else:
            body(ind)

    def s_compute(self, s, ind):
        targets = [(self.receiving(t["ref"], True), t["rounded"]) for t in s["targets"]]
        expr = self.num(s["expr"])

        def body(i):
            if len(targets) == 1:
                self._set(targets[0][0], expr, targets[0][1], i)
            else:
                self.emit(f"BigDecimal rpV = {expr};", i)
                for it, r in targets:
                    self._set(it, "rpV", r, i)
        self._guarded(ind, "rpDiv(" in expr, body)

    def _arith_stmt(self, s, ind, fn):
        verb = s["k"]
        srcs = [self.num(x) for x in s["srcs"]]
        if not srcs:
            raise UnsupportedSyntax(f"{verb} needs at least one operand", 0, 0)
        if s["kw"] == "GIVING" and verb != "ADD":
            raise UnsupportedSyntax(f"{verb} ... GIVING without {verb} operand", 0, 0)
        if verb in ("MULTIPLY", "DIVIDE") and len(srcs) != 1:
            raise UnsupportedSyntax(f"{verb} takes exactly one leading operand", 0, 0)
        if verb == "DIVIDE" and s["kw"] == "BY" and not s["giving"]:
            raise UnsupportedSyntax("DIVIDE ... BY requires GIVING", 0, 0)
        op2 = self.num(s["operand2"]) if s["operand2"] else None
        plan = []
        for t in s["targets"]:
            it = self.receiving(t["ref"], True)
            if not s["giving"] and it.category != "numeric":
                raise UnsupportedSyntax(f"{it.name} is edited and cannot be an arithmetic operand", *self.loc(t["ref"]))
            cur = op2 if s["giving"] else f"{self.f(it.name)}.get()"
            plan.append((it, fn(srcs, cur, s["kw"]), t["rounded"]))

        def body(i):
            for it, value, r in plan:
                self._set(it, value, r, i)
        self._guarded(ind, verb == "DIVIDE", body)

    @staticmethod
    def _sum(terms):
        out = terms[0]
        for t in terms[1:]:
            out = f"{out}.add({t})"
        return out

    def s_add(self, s, ind):
        self._arith_stmt(s, ind, lambda srcs, cur, kw: self._sum(srcs if cur is None else [cur, *srcs]))

    def s_subtract(self, s, ind):
        self._arith_stmt(s, ind, lambda srcs, cur, kw: f"{cur}.subtract({self._sum(srcs)})")

    def s_multiply(self, s, ind):
        self._arith_stmt(s, ind, lambda srcs, cur, kw: f"{srcs[0]}.multiply({cur})")

    def s_divide(self, s, ind):
        self._arith_stmt(s, ind, lambda srcs, cur, kw: f"rpDiv({cur}, {srcs[0]})" if kw == "INTO" else f"rpDiv({srcs[0]}, {cur})")

    def s_if(self, s, ind):
        self.emit(f"if ({self.cond(s['cond'])}) {{", ind)
        self.block(s["then"], ind + 1)
        if s["else"]:
            self.emit("} else {", ind)
            self.block(s["else"], ind + 1)
        self.emit("}", ind)

    def s_evaluate(self, s, ind):
        if not s["whens"]:
            raise UnsupportedSyntax("EVALUATE without WHEN", 0, 0)
        for i, w in enumerate(s["whens"]):
            self.emit(f"{'if' if i == 0 else '} else if'} ({self.cond(w['cond'])}) {{  // WHEN L{w['loc'][0]}", ind)
            self.block(w["body"], ind + 1)
        if s["other"]:
            self.emit(f"}} else {{  // WHEN OTHER L{s['other']['loc'][0]}", ind)
            self.block(s["other"]["body"], ind + 1)
        self.emit("}", ind)

    def s_perform(self, s, ind):
        if s["target"] and s["target"] not in self.para_names:
            raise UnsupportedSyntax(f"PERFORM of unknown paragraph {s['target']}", 0, 0)
        closing = False
        body_ind = ind
        if s["times"] is not None:
            self._loop += 1
            i, n = f"rpI{self._loop}", f"rpN{self._loop}"
            self.emit(f"for (int {i} = 0, {n} = {self.num(s['times'])}.intValue(); {i} < {n}; {i}++) {{", ind)
            closing, body_ind = True, ind + 1
        elif s["until"] is not None:
            self.emit(f"while (!{self.cond(s['until'])}) {{" if s["until"]["k"] in ("rel", "and", "or")
                      else f"while (!({self.cond(s['until'])})) {{", ind)
            closing, body_ind = True, ind + 1
        if s["target"]:
            self.emit(f"{self.m(s['target'])}();", body_ind)
        else:
            self.block(s["body"], body_ind)
        if closing:
            self.emit("}", ind)

    def s_display(self, s, ind):
        parts = [self.text(x) if x["k"] != "num" else jstr(x["v"]) for x in s["items"]]
        self.emit(f"rpDisplay({'true' if s['advancing'] else 'false'}{''.join(', ' + p for p in parts)});", ind)

    def s_accept(self, s, ind):
        it = self.item(s["ref"])
        if it.category not in ("alnum", "group"):
            raise UnsupportedSyntax("ACCEPT into numeric/edited items is not supported; ACCEPT a PIC X or group", *self.loc(s["ref"]))
        self.emit(f"{self.f(it.name)}.setText(rpAccept());", ind)

    def s_stop(self, s, ind):
        self.emit("stopRun();", ind)

    def s_continue(self, s, ind):
        self.emit("// CONTINUE", ind)

    # ---- data -------------------------------------------------------------------
    def data_item(self, it: DataItem):
        n = self.f(it.name)
        if it.category == "group":
            for c in it.children:
                self.data_item(c)
            self.emit(f"final Group {n} = new Group({', '.join(self.f(c.name) for c in it.children)});  // L{it.line} {it.name}", 1)
            return
        v = it.value
        if it.category == "numeric":
            init = "0"
            if v is not None:
                if v["k"] == "num":
                    init = v["v"]
                elif not (v["k"] == "fig" and v["v"] == "ZERO"):
                    raise UnsupportedSyntax(f"invalid VALUE for numeric item {it.name}", it.line, it.col)
            self.emit(f"final Num {n} = new Num({it.int_digits}, {it.scale}, {'true' if it.signed else 'false'}, "
                      f"{jstr(init)});  // L{it.line} {it.name} PIC {it.pic}", 1)
        elif it.category == "edited":
            if v is not None and not (v["k"] == "fig" and v["v"] == "SPACES"):
                raise UnsupportedSyntax(f"VALUE on edited item {it.name} not supported", it.line, it.col)
            self.emit(f"final Edited {n} = new Edited({jstr(it.edit_mask)});  // L{it.line} {it.name} PIC {it.pic}", 1)
            self.emit(f"{{ {n}.setText(\"\"); }}" if v is not None else f"{{ {n}.set(BigDecimal.ZERO, false); }}", 1)
        else:
            init = ""
            if v is not None:
                init = self._pad_lit(v, it.length)[: it.length] if v["k"] != "num" else str(v["v"])
            self.emit(f"final Alnum {n} = new Alnum({it.length}, {jstr(init)});  // L{it.line} {it.name} PIC {it.pic}", 1)

    def translate(self, source_sha: str) -> dict:
        for p in self.p.paragraphs:  # reserve method names in source order for stable naming
            self.m(p["name"])
        self.emit(f"// Generated by RebirthProof deterministic Java translator v{JAVA_TRANSLATOR_VERSION}", 0)
        self.emit(f"// Source program {self.p.program_id}, sha256 {source_sha}", 0)
        self.emit("// Standalone business logic. Fixed-point semantics via java.math.BigDecimal; see docs/COBOL_SUBSET.md", 0)
        self.emit("import java.io.*;", 0)
        self.emit("import java.math.BigDecimal;", 0)
        self.emit("import java.math.BigInteger;", 0)
        self.emit("import java.math.MathContext;", 0)
        self.emit("import java.math.RoundingMode;", 0)
        self.emit("import java.nio.charset.StandardCharsets;", 0)
        self.emit("", 0)
        self.emit(f"public class {self.cls} {{", 0)
        self.emit("// ---- DATA DIVISION / WORKING-STORAGE ----", 1)
        for rec in self.p.records:
            start = len(self.lines) + 1
            self.data_item(rec)
            self.mapping.append({"cobol": [rec.line, rec.line], "java": [start, len(self.lines)], "kind": "DATA"})
        self.emit("", 0)
        self.emit("// ---- PROCEDURE DIVISION ----", 1)
        for para in self.p.paragraphs:
            self.emit("", 0)
            start = len(self.lines) + 1
            self.emit(f"void {self.m(para['name'])}() {{  // COBOL paragraph {para['name']} L{para['loc'][0]}", 1)
            self.block(para["body"], 2)
            self.emit("}", 1)
            self.mapping.append({"cobol": para["loc"], "java": [start, len(self.lines)], "kind": "PARAGRAPH"})
        self.emit("", 0)
        self.emit("/** Paragraphs execute in source order (COBOL fall-through). */", 1)
        self.emit("void runParagraphs() {", 1)
        for para in self.p.paragraphs:
            self.emit(f"{self.m(para['name'])}();", 2)
        self.emit("}", 1)
        self.emit("", 0)
        self.emit("public static void main(String[] args) {", 1)
        self.emit("BufferedReader in = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.ISO_8859_1));", 2)
        self.emit("PrintStream out = new PrintStream(new FileOutputStream(FileDescriptor.out), true, StandardCharsets.ISO_8859_1);", 2)
        self.emit(f"int code = new {self.cls}().run(in, out, System.err);", 2)
        self.emit("if (code != 0) System.exit(code);", 2)
        self.emit("}", 1)
        self.emit("", 0)
        self.lines.extend(RUNTIME_SRC.rstrip("\n").splitlines())
        self.emit("}", 0)
        code = "\n".join(self.lines) + "\n"
        return {"code": code, "mapping": sorted(self.mapping, key=lambda m: (m["cobol"][0], m["java"][0])),
                "translator_version": JAVA_TRANSLATOR_VERSION, "class_name": self.cls, "filename": f"{self.cls}.java"}


def translate_java(prog: Program, source: str) -> dict:
    sha = hashlib.sha256(source.encode("utf-8")).hexdigest()
    return JavaTranslator(prog, source).translate(sha)
