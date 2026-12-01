"""Token-level mutation engine for Python and Java candidates (shared by repair and mutation testing).

Operators: ROR (relational), AOR (arithmetic), CRP (numeric constants, including decimal strings
passed to Decimal(...)/bd(...)/new BigDecimal(...)), NEG (negate an if/elif condition).
Mutants are disposable strings; the accepted candidate is never modified.
"""
from __future__ import annotations

import hashlib
import io
import random
import re
import tokenize
from dataclasses import dataclass
from decimal import Decimal

import javalang

ROR = {"<": "<=", "<=": "<", ">": ">=", ">=": ">", "==": "!=", "!=": "=="}
AOR = {"+": "-", "-": "+", "*": "+"}
NUM_CALLS = {"Decimal", "bd", "BigDecimal"}


@dataclass(frozen=True)
class Tok:
    kind: str  # op | num | str | kw | name
    text: str
    line: int  # 1-based
    col: int  # 0-based
    end_line: int
    end_col: int


@dataclass
class Mutation:
    op: str
    line: int
    col: int
    original: str
    replacement: str
    description: str
    edits: tuple  # ((line, col, end_line, end_col, text), ...) applied right-to-left

    @property
    def id(self) -> str:
        return hashlib.sha1(f"{self.op}|{self.line}|{self.col}|{self.replacement}".encode()).hexdigest()[:10]

    def to_dict(self):
        return {"id": self.id, "op": self.op, "line": self.line, "col": self.col, "original": self.original,
                "replacement": self.replacement, "description": self.description}


def py_tokens(code: str) -> list[Tok]:
    out = []
    for t in tokenize.generate_tokens(io.StringIO(code).readline):
        kind = {tokenize.OP: "op", tokenize.NUMBER: "num", tokenize.STRING: "str", tokenize.NAME: "name"}.get(t.type)
        if kind == "name" and t.string in ("if", "elif", "while", "not", "and", "or"):
            kind = "kw"
        if kind:
            out.append(Tok(kind, t.string, t.start[0], t.start[1], t.end[0], t.end[1]))
    return out


def java_tokens(code: str) -> list[Tok]:
    out = []
    lines = code.splitlines()
    for t in javalang.tokenizer.tokenize(code):
        name = type(t).__name__
        kind = {"Operator": "op", "Separator": "op", "DecimalInteger": "num", "DecimalFloatingPoint": "num",
                "String": "str", "Keyword": "kw", "Identifier": "name", "Character": "str"}.get(name)
        if not kind:
            continue
        ln, c = t.position.line, t.position.column - 1
        # javalang columns are 1-based; verify against the source text
        if lines[ln - 1][c:c + len(t.value)] != t.value:
            raise ValueError(f"token position mismatch at {ln}:{c}")
        out.append(Tok(kind, t.value, ln, c, ln, c + len(t.value)))
    return out


def _bump(num: str) -> str | None:
    try:
        d = Decimal(num)
    except Exception:
        return None
    exp = d.as_tuple().exponent
    unit = Decimal(1).scaleb(exp) if isinstance(exp, int) and exp < 0 else Decimal(1)
    return str(d + unit)


def enumerate_mutations(code: str, lang: str, lines: tuple[int, int] | None = None) -> list[Mutation]:
    toks = py_tokens(code) if lang == "python" else java_tokens(code)
    lo, hi = lines or (1, 10 ** 9)
    muts: list[Mutation] = []

    def edit(t: Tok, text: str):
        return ((t.line, t.col, t.end_line, t.end_col, text),)

    for i, t in enumerate(toks):
        if not lo <= t.line <= hi:
            continue
        prev = toks[i - 1] if i else None
        nxt = toks[i + 1] if i + 1 < len(toks) else None
        if t.kind == "op" and t.text in ROR:
            muts.append(Mutation("ROR", t.line, t.col, t.text, ROR[t.text], f"{t.text} -> {ROR[t.text]}", edit(t, ROR[t.text])))
        elif t.kind == "op" and t.text in AOR:
            strings = (prev and prev.kind == "str") or (nxt and nxt.kind == "str") or (prev and prev.kind == "op"
                                                                                     and prev.text in "(,=")
            if not strings:
                muts.append(Mutation("AOR", t.line, t.col, t.text, AOR[t.text], f"{t.text} -> {AOR[t.text]}",
                                     edit(t, AOR[t.text])))
        elif t.kind == "num":
            b = _bump(t.text.rstrip("lL"))
            if b is not None and not (prev and prev.text in ("[", ":")):
                muts.append(Mutation("CRP", t.line, t.col, t.text, b, f"constant {t.text} -> {b}", edit(t, b)))
        elif t.kind == "str" and prev and prev.text == "(" and i >= 2 and toks[i - 2].text in NUM_CALLS:
            q = t.text[0]
            body = t.text[1:-1]
            b = _bump(body)
            if b is not None:
                muts.append(Mutation("CRP", t.line, t.col, t.text, f"{q}{b}{q}", f"constant {body} -> {b}",
                                     edit(t, f"{q}{b}{q}")))
        elif t.kind == "kw" and t.text in ("if", "elif") and lang == "python":
            j, depth = i + 1, 0
            while j < len(toks) and not (toks[j].text == ":" and depth == 0):
                depth += toks[j].text in "([{"
                depth -= toks[j].text in ")]}"
                j += 1
            if j < len(toks) and j > i + 1:
                a, z = toks[i + 1], toks[j - 1]
                muts.append(Mutation("NEG", t.line, t.col, "condition", "not (condition)", "negate if condition",
                                     ((z.end_line, z.end_col, z.end_line, z.end_col, ")"),
                                      (a.line, a.col, a.line, a.col, "not ("))))
        elif t.kind == "kw" and t.text == "if" and lang == "java" and nxt and nxt.text == "(":
            j, depth = i + 1, 0
            while j < len(toks):
                depth += toks[j].text == "("
                depth -= toks[j].text == ")"
                if depth == 0:
                    break
                j += 1
            if j < len(toks):
                o, c = toks[i + 1], toks[j]
                muts.append(Mutation("NEG", t.line, t.col, "condition", "!(condition)", "negate if condition",
                                     ((c.line, c.col, c.line, c.col, ")"), (o.end_line, o.end_col, o.end_line, o.end_col, "!("))))
    return muts


def apply(code: str, m: Mutation) -> str:
    lines = code.split("\n")
    for (l1, c1, l2, c2, text) in sorted(m.edits, key=lambda e: (e[0], e[1]), reverse=True):
        if l1 != l2:
            raise ValueError("multi-line edit")
        s = lines[l1 - 1]
        lines[l1 - 1] = s[:c1] + text + s[c2:]
    return "\n".join(lines)


def business_region(code: str, lang: str) -> tuple[int, int]:
    """Lines eligible for mutation: generated programs exclude the embedded runtime and data division."""
    ls = code.splitlines()
    marker = "# ---- PROCEDURE DIVISION ----" if lang == "python" else "// ---- PROCEDURE DIVISION ----"
    start = next((i + 1 for i, l in enumerate(ls) if marker in l), None)
    if start is None:
        return 1, len(ls)
    if lang == "java":
        end = next((i for i, l in enumerate(ls) if "/** Paragraphs execute in source order" in l), len(ls))
    else:
        end = next((i for i, l in enumerate(ls) if l.startswith("if __name__")), len(ls))
    return start, end


def select(muts: list[Mutation], limit: int, seed: int) -> list[Mutation]:
    uniq = {m.id: m for m in muts}
    ms = sorted(uniq.values(), key=lambda m: (m.line, m.col, m.op, m.replacement))
    if len(ms) > limit:
        ms = sorted(random.Random(seed).sample(ms, limit), key=lambda m: (m.line, m.col, m.op))
    return ms


__all__ = ["enumerate_mutations", "apply", "select", "business_region", "Mutation", "re"]
