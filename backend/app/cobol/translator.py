"""Deterministic COBOL-subset -> Python translator with source-to-target mapping."""
from __future__ import annotations

import hashlib
from decimal import Decimal
from pathlib import Path

from .lexer import UnsupportedSyntax
from .parser import DataItem, Program

TRANSLATOR_VERSION = "1.1.0"  # 1.1.0: GnuCOBOL-verified division, exact +,-,* (Phase 1.5)
RUNTIME_SRC = (Path(__file__).parent / "runtime.py").read_text(encoding="utf-8")


def pyname(name: str) -> str:
    n = name.replace("-", "_")
    return ("D_" + n) if n[0].isdigit() else n


def paraname(name: str) -> str:
    return "p_" + name.replace("-", "_").lower()


class Translator:
    def __init__(self, prog: Program, source: str):
        self.p, self.src_lines = prog, source.splitlines()
        self.lines: list[str] = []
        self.mapping: list[dict] = []
        self.para_names = {p["name"] for p in prog.paragraphs}

    # ---- helpers --------------------------------------------------------
    def emit(self, text: str, indent: int):
        self.lines.append("    " * indent + text)

    def item(self, ref: dict) -> DataItem:
        it = self.p.items.get(ref["name"])
        if it is None:
            if ref["name"] in self.p.condition_names:
                raise UnsupportedSyntax(f"condition-name {ref['name']} used as data item", ref["line"], ref["col"])
            raise UnsupportedSyntax(f"undefined data item {ref['name']}", ref["line"], ref["col"])
        return it

    @staticmethod
    def loc(node: dict) -> tuple[int, int]:
        return node.get("line", 0), node.get("col", 0)

    def kind(self, e: dict) -> str:
        """Return 'num' or 'alnum' class for an operand/expression."""
        k = e["k"]
        if k in ("num", "bin", "neg"):
            return "num"
        if k == "str":
            return "alnum"
        if k == "fig":
            return "fig"
        it = self.item(e)
        if it.category == "numeric":
            return "num"
        return "alnum"  # alnum, group, edited compare as alphanumeric

    def num(self, e: dict) -> str:
        k = e["k"]
        if k == "num":
            return f"Decimal({e['v']!r})"
        if k == "fig":
            if e["v"] == "ZERO":
                return "Decimal(0)"
            raise UnsupportedSyntax("SPACES used in numeric context", 0, 0)
        if k == "str":
            raise UnsupportedSyntax(f"alphanumeric literal {e['v']!r} used in arithmetic", 0, 0)
        if k == "neg":
            return f"(-{self.num(e['e'])})"
        if k == "bin":
            a, b = self.num(e["l"]), self.num(e["r"])
            if e["op"] == "/":
                return f"div({a}, {b})"
            return f"({a} {e['op']} {b})"
        it = self.item(e)
        if it.category != "numeric":
            raise UnsupportedSyntax(f"{it.name} is not numeric (PIC {it.pic})", *self.loc(e))
        return f"{pyname(it.name)}.get()"

    def text(self, e: dict, length: int | None = None) -> str:
        k = e["k"]
        if k == "str":
            return repr(e["v"])
        if k == "fig":
            return repr(" " if e["v"] == "SPACES" else "0" * (length or 1))
        if k == "num":
            v = Decimal(e["v"])
            if v != v.to_integral_value() or v < 0:
                raise UnsupportedSyntax("non-integer numeric literal in alphanumeric context", 0, 0)
            return repr(e["v"])
        it = self.item(e)
        if it.category == "numeric" and it.signed:
            raise UnsupportedSyntax(f"signed field {it.name} used as alphanumeric (sign encoding unsupported)", *self.loc(e))
        if it.category == "numeric" and it.scale:
            raise UnsupportedSyntax(f"non-integer field {it.name} used as alphanumeric", *self.loc(e))
        if it.category == "group" and self._group_has_signed(it):
            raise UnsupportedSyntax(f"group {it.name} contains signed fields", *self.loc(e))
        return f"{pyname(it.name)}.display()"

    def _group_has_signed(self, it: DataItem) -> bool:
        return any(c.signed or (c.category == "group" and self._group_has_signed(c)) for c in it.children)

    def receiving(self, ref: dict, numeric: bool) -> DataItem:
        it = self.item(ref)
        if numeric and it.category not in ("numeric", "edited"):
            raise UnsupportedSyntax(f"{it.name} cannot receive a numeric result (PIC {it.pic})", *self.loc(ref))
        return it

    # ---- conditions -------------------------------------------------------
    def cond(self, c: dict) -> str:
        k = c["k"]
        if k == "and":
            return f"({self.cond(c['l'])} and {self.cond(c['r'])})"
        if k == "or":
            return f"({self.cond(c['l'])} or {self.cond(c['r'])})"
        if k == "not":
            return f"(not {self.cond(c['c'])})"
        if k == "cname":
            if c["name"] not in self.p.condition_names:
                raise UnsupportedSyntax(f"{c['name']} is not a condition-name", c["line"], c["col"])
            fname, vals = self.p.condition_names[c["name"]]
            it = self.p.items[fname]
            if it.category == "numeric":
                opts = ", ".join(self.num(v) for v in vals)
                return f"({pyname(fname)}.get() in ({opts},))"
            opts = ", ".join(repr(self._pad_lit(v, it.length)) for v in vals)
            return f"({pyname(fname)}.display() in ({opts},))"
        if k == "class":
            e, cls = c["e"], c["cls"]
            if e["k"] != "ref":
                raise UnsupportedSyntax(f"class test {cls} requires a data item", 0, 0)
            it = self.item(e)
            n = pyname(it.name)
            if cls == "NUMERIC":
                if it.category == "numeric":
                    if it.signed:
                        raise UnsupportedSyntax("NUMERIC test on signed field unsupported", *self.loc(e))
                    return f"{n}.is_numeric()"
                if it.category == "edited":
                    raise UnsupportedSyntax("NUMERIC test on edited field", *self.loc(e))
                return f"is_numeric_text({n}.display())"
            if cls == "ALPHABETIC":
                if it.category == "numeric":
                    raise UnsupportedSyntax("ALPHABETIC test on numeric field", *self.loc(e))
                return f"all(ch.isalpha() and ch.isascii() or ch == ' ' for ch in {n}.display())"
            sym = {"POSITIVE": ">", "NEGATIVE": "<", "ZERO": "=="}[cls]
            return f"({self.num(e)} {sym} 0)"
        if k == "rel":
            op = "==" if c["op"] == "=" else c["op"]
            lk, rk = self.kind(c["l"]), self.kind(c["r"])
            if lk == "fig" and rk == "fig":
                raise UnsupportedSyntax("comparison of two figurative constants", 0, 0)
            if "num" in (lk, rk) and "alnum" not in (lk, rk):
                return f"({self.num(c['l'])} {op} {self.num(c['r'])})"
            if "num" in (lk, rk):
                ref = c["l"] if c["l"]["k"] == "ref" else c["r"]
                raise UnsupportedSyntax("numeric/alphanumeric mixed comparison is not supported", *self.loc(ref))
            ln = self._len_of(c["l"]) or self._len_of(c["r"])
            return f"(acmp({self.text(c['l'], ln)}, {self.text(c['r'], ln)}) {op} 0)"
        raise UnsupportedSyntax(f"unsupported condition {k}", 0, 0)

    def _len_of(self, e: dict) -> int | None:
        return self.item(e).length if e["k"] == "ref" else None

    @staticmethod
    def _pad_lit(v: dict, length: int) -> str:
        if v["k"] == "str":
            return v["v"].ljust(length)
        if v["k"] == "fig":
            return (" " if v["v"] == "SPACES" else "0") * length
        return str(v["v"]).ljust(length)

    # ---- statements -------------------------------------------------------
    def block(self, stmts: list[dict], ind: int):
        if not stmts:
            self.emit("pass", ind)
        for s in stmts:
            self.stmt(s, ind)

    def stmt(self, s: dict, ind: int):
        start = len(self.lines) + 1
        l1, l2 = s["loc"]
        src = self.src_lines[l1 - 1][7:72].strip() if 0 < l1 <= len(self.src_lines) else ""
        self.emit(f"# COBOL L{l1}" + (f"-{l2}" if l2 != l1 else "") + f": {src}", ind)
        try:
            getattr(self, "s_" + s["k"].lower())(s, ind)
        except UnsupportedSyntax as e:
            if not e.line:
                raise UnsupportedSyntax(e.message, l1, s.get("col", 0)) from None
            raise
        self.mapping.append({"cobol": [l1, l2], "python": [start, len(self.lines)], "kind": s["k"]})

    def _set(self, it: DataItem, value: str, rounded: bool, ind: int):
        self.emit(f"{pyname(it.name)}.set({value}{', rounded=True' if rounded else ''})", ind)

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
                self.emit(f"{pyname(it.name)}.set_text({self.text(src, it.length)})", ind)

    def s_compute(self, s, ind):
        targets = [(self.receiving(t["ref"], True), t["rounded"]) for t in s["targets"]]
        expr = self.num(s["expr"])
        guarded = "div(" in expr
        if guarded:
            self.emit("try:", ind)
            ind += 1
        self.emit(f"_v = {expr}", ind)
        for it, r in targets:
            self._set(it, "_v", r, ind)
        if guarded:
            self.emit("except SizeError:", ind - 1)
            self.emit("pass  # size error: receiving fields unchanged", ind)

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
        guarded = verb == "DIVIDE"
        if guarded:
            self.emit("try:", ind)
            ind += 1
        for t in s["targets"]:
            it = self.receiving(t["ref"], True)
            if not s["giving"] and it.category != "numeric":
                raise UnsupportedSyntax(f"{it.name} is edited and cannot be an arithmetic operand", *self.loc(t["ref"]))
            cur = op2 if s["giving"] else f"{pyname(it.name)}.get()"
            self._set(it, fn(srcs, cur, s["kw"]), t["rounded"], ind)
        if guarded:
            self.emit("except SizeError:", ind - 1)
            self.emit("pass  # size error: receiving fields unchanged", ind)

    def s_add(self, s, ind):
        def f(srcs, cur, kw):
            total = " + ".join(srcs)
            return f"({total})" if cur is None else f"({cur} + {total})"
        self._arith_stmt(s, ind, f)

    def s_subtract(self, s, ind):
        self._arith_stmt(s, ind, lambda srcs, cur, kw: f"({cur} - ({' + '.join(srcs)}))")

    def s_multiply(self, s, ind):
        self._arith_stmt(s, ind, lambda srcs, cur, kw: f"({srcs[0]} * {cur})")

    def s_divide(self, s, ind):
        self._arith_stmt(s, ind, lambda srcs, cur, kw: f"div({cur}, {srcs[0]})" if kw == "INTO" else f"div({srcs[0]}, {cur})")

    def s_if(self, s, ind):
        self.emit(f"if {self.cond(s['cond'])}:", ind)
        self.block(s["then"], ind + 1)
        if s["else"]:
            self.emit("else:", ind)
            self.block(s["else"], ind + 1)

    def s_evaluate(self, s, ind):
        if not s["whens"]:
            raise UnsupportedSyntax("EVALUATE without WHEN", 0, 0)
        for i, w in enumerate(s["whens"]):
            self.emit(f"{'if' if i == 0 else 'elif'} {self.cond(w['cond'])}:  # WHEN L{w['loc'][0]}", ind)
            self.block(w["body"], ind + 1)
        if s["other"]:
            self.emit(f"else:  # WHEN OTHER L{s['other']['loc'][0]}", ind)
            self.block(s["other"]["body"], ind + 1)

    def s_perform(self, s, ind):
        if s["target"] and s["target"] not in self.para_names:
            raise UnsupportedSyntax(f"PERFORM of unknown paragraph {s['target']}", 0, 0)
        body_ind = ind
        if s["times"] is not None:
            self.emit(f"for _ in range(int({self.num(s['times'])})):", ind)
            body_ind += 1
        elif s["until"] is not None:
            self.emit(f"while not {self.cond(s['until'])}:", ind)
            body_ind += 1
        if s["target"]:
            self.emit(f"{paraname(s['target'])}()", body_ind)
        else:
            self.block(s["body"], body_ind)

    def s_display(self, s, ind):
        parts = [self.text(x) if x["k"] != "num" else repr(x["v"]) for x in s["items"]]
        self.emit(f"display({', '.join(parts)}{'' if s['advancing'] else ', advancing=False'})", ind)

    def s_accept(self, s, ind):
        it = self.item(s["ref"])
        if it.category not in ("alnum", "group"):
            raise UnsupportedSyntax("ACCEPT into numeric/edited items is not supported; ACCEPT a PIC X or group", *self.loc(s["ref"]))
        self.emit(f"{pyname(it.name)}.set_text(accept())", ind)

    def s_stop(self, s, ind):
        self.emit("raise StopRun()", ind)

    def s_continue(self, s, ind):
        self.emit("pass", ind)

    # ---- data -------------------------------------------------------------
    def data_item(self, it: DataItem):
        if it.category == "group":
            for c in it.children:
                self.data_item(c)
            self.emit(f"{pyname(it.name)} = Group([{', '.join(pyname(c.name) for c in it.children)}])  # L{it.line}", 0)
            return
        v = it.value
        if it.category == "numeric":
            init = "0"
            if v is not None:
                if v["k"] == "num":
                    init = repr(v["v"])
                elif not (v["k"] == "fig" and v["v"] == "ZERO"):
                    raise UnsupportedSyntax(f"invalid VALUE for numeric item {it.name}", it.line, it.col)
            self.emit(f"{pyname(it.name)} = Num({it.int_digits}, {it.scale}, {it.signed}, Decimal({init}))  # L{it.line} PIC {it.pic}", 0)
        elif it.category == "edited":
            self.emit(f"{pyname(it.name)} = Edited({it.edit_mask!r})  # L{it.line} PIC {it.pic}", 0)
            if v is not None and not (v["k"] == "fig" and v["v"] == "SPACES"):
                raise UnsupportedSyntax(f"VALUE on edited item {it.name} not supported", it.line, it.col)
            self.emit(f"{pyname(it.name)}.set_text('')" if v is not None else f"{pyname(it.name)}.set(Decimal(0))", 0)
        else:
            init = "''"
            if v is not None:
                init = repr(self._pad_lit(v, it.length)[: it.length]) if v["k"] != "num" else repr(str(v["v"]))
            self.emit(f"{pyname(it.name)} = Alnum({it.length}, {init})  # L{it.line} PIC {it.pic}", 0)

    def translate(self, source_sha: str) -> dict:
        self.emit("#!/usr/bin/env python3", 0)
        self.emit(f"# Generated by RebirthProof deterministic translator v{TRANSLATOR_VERSION}", 0)
        self.emit(f"# Source program {self.p.program_id}, sha256 {source_sha}", 0)
        self.emit("# Fixed-point semantics via decimal.Decimal; see docs/COBOL_SUBSET.md", 0)
        self.lines.extend(RUNTIME_SRC.rstrip("\n").splitlines())
        self.emit("", 0)
        self.emit("# ---- DATA DIVISION / WORKING-STORAGE ----", 0)
        for rec in self.p.records:
            start = len(self.lines) + 1
            self.data_item(rec)
            self.mapping.append({"cobol": [rec.line, rec.line], "python": [start, len(self.lines)], "kind": "DATA"})
        self.emit("", 0)
        self.emit("# ---- PROCEDURE DIVISION ----", 0)
        for para in self.p.paragraphs:
            self.emit("", 0)
            start = len(self.lines) + 1
            self.emit(f"def {paraname(para['name'])}():  # COBOL paragraph {para['name']} L{para['loc'][0]}", 0)
            self.block(para["body"], 1)
            self.mapping.append({"cobol": para["loc"], "python": [start, len(self.lines)], "kind": "PARAGRAPH"})
        self.emit("", 0)
        self.emit("", 0)
        self.emit("if __name__ == '__main__':", 0)
        self.emit(f"run([{', '.join(paraname(p['name']) for p in self.p.paragraphs)}])", 1)
        code = "\n".join(self.lines) + "\n"
        compile(code, "<generated>", "exec")  # must be valid Python
        return {"code": code, "mapping": sorted(self.mapping, key=lambda m: (m["cobol"][0], m["python"][0])),
                "translator_version": TRANSLATOR_VERSION}


def translate(prog: Program, source: str) -> dict:
    sha = hashlib.sha256(source.encode("utf-8")).hexdigest()
    return Translator(prog, source).translate(sha)
