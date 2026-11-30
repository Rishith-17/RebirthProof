"""Parser for the documented RebirthProof COBOL subset (docs/COBOL_SUBSET.md).

Produces JSON-serialisable dict nodes; every statement carries a `loc` [start_line, end_line].
Anything outside the subset raises UnsupportedSyntax with a source location.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal

from .lexer import Token, UnsupportedSyntax, tokenize

UNSUPPORTED_VERBS = {
    "GO", "ALTER", "CALL", "STRING", "UNSTRING", "INSPECT", "READ", "WRITE", "OPEN", "CLOSE",
    "SEARCH", "SET", "INITIALIZE", "SORT", "MERGE", "EXEC", "COPY", "ENTRY", "CANCEL", "RELEASE",
    "RETURN", "REWRITE", "DELETE", "START", "UNLOCK", "EXHIBIT", "REPLACE", "GENERATE", "INITIATE",
    "TERMINATE", "SUPPRESS", "USE", "INVOKE", "RAISE", "RESUME", "ALLOCATE", "FREE", "TRANSFORM",
}
VERBS = {"MOVE", "COMPUTE", "ADD", "SUBTRACT", "MULTIPLY", "DIVIDE", "IF", "EVALUATE", "PERFORM",
         "DISPLAY", "ACCEPT", "STOP", "GOBACK", "EXIT", "CONTINUE"}
SCOPE_ENDS = {"ELSE", "END-IF", "WHEN", "END-EVALUATE", "END-PERFORM"}
FIGURATIVE = {"SPACE": "SPACES", "SPACES": "SPACES", "ZERO": "ZERO", "ZEROS": "ZERO", "ZEROES": "ZERO"}
RESERVED = VERBS | SCOPE_ENDS | set(FIGURATIVE) | {
    "TO", "FROM", "BY", "INTO", "GIVING", "ROUNDED", "AND", "OR", "NOT", "IS", "THEN", "TRUE",
    "OTHER", "UNTIL", "TIMES", "RUN", "UPON", "WITH", "NO", "ADVANCING", "EQUAL", "GREATER", "LESS",
    "THAN", "NUMERIC", "ALPHABETIC", "POSITIVE", "NEGATIVE", "END-ADD", "END-SUBTRACT",
    "END-MULTIPLY", "END-DIVIDE", "END-COMPUTE", "FUNCTION", "OF", "IN", "THRU", "THROUGH",
} | UNSUPPORTED_VERBS


@dataclass
class DataItem:
    level: int
    name: str
    line: int
    col: int
    pic: str | None = None
    category: str = "group"  # group | alnum | numeric | edited
    length: int = 0
    int_digits: int = 0
    scale: int = 0
    signed: bool = False
    value: dict | None = None
    parent: str | None = None
    offset: int = 0
    children: list = field(default_factory=list)
    conditions: dict = field(default_factory=dict)  # 88-level name -> list[literal]
    edit_mask: str | None = None

    def to_dict(self) -> dict:
        return {
            "level": self.level, "name": self.name, "line": self.line, "pic": self.pic,
            "category": self.category, "length": self.length, "int_digits": self.int_digits,
            "scale": self.scale, "signed": self.signed, "value": self.value, "parent": self.parent,
            "offset": self.offset, "edit_mask": self.edit_mask, "conditions": self.conditions,
            "children": [c.to_dict() for c in self.children],
        }


@dataclass
class Program:
    program_id: str
    records: list[DataItem]
    items: dict[str, DataItem]
    condition_names: dict[str, tuple[str, list]]  # cname -> (field name, values)
    paragraphs: list[dict]
    warnings: list[dict]
    source_lines: int
    cname_lines: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "program_id": self.program_id,
            "records": [r.to_dict() for r in self.records],
            "condition_names": {k: {"field": v[0], "values": v[1]} for k, v in self.condition_names.items()},
            "paragraphs": self.paragraphs,
            "warnings": self.warnings,
        }


def parse_picture(pic: str, line: int, col: int) -> dict:
    expanded = re.sub(r"(.)\((\d+)\)", lambda m: m.group(1) * int(m.group(2)), pic)
    if "(" in expanded or ")" in expanded:
        raise UnsupportedSyntax(f"malformed PICTURE {pic}", line, col)
    if re.fullmatch(r"[XA]+", expanded):
        return {"category": "alnum", "length": len(expanded)}
    m = re.fullmatch(r"(S?)(9+)(?:V(9+))?", expanded) or re.fullmatch(r"(S?)()V(9+)", expanded)
    if m:
        ints, frac = len(m.group(2)), len(m.group(3) or "")
        if ints + frac > 31:
            raise UnsupportedSyntax("numeric PICTURE longer than 31 digits", line, col)
        return {"category": "numeric", "int_digits": ints, "scale": frac, "signed": bool(m.group(1)),
                "length": ints + frac}
    if re.fullmatch(r"[Z9,]*[Z9](\.[Z9]+)?", expanded) and "Z" in expanded or re.fullmatch(r"[Z9,]*9\.9+", expanded):
        int_part, _, frac = expanded.partition(".")
        if frac and "Z" in frac and "9" in frac:
            raise UnsupportedSyntax(f"mixed Z/9 decimal editing not supported: {pic}", line, col)
        if re.search(r"9.*Z", int_part.replace(",", "")):
            raise UnsupportedSyntax(f"Z after 9 not supported: {pic}", line, col)
        return {"category": "edited", "length": len(expanded), "edit_mask": expanded,
                "int_digits": sum(c in "Z9" for c in int_part), "scale": len(frac)}
    raise UnsupportedSyntax(f"unsupported PICTURE {pic} (supported: X, A, S9V9, Z/9/,/. editing)", line, col)


class Parser:
    def __init__(self, tokens: list[Token]):
        self.t, self.i = tokens, 0
        self.cname_lines: dict[str, int] = {}

    # ---- token helpers -------------------------------------------------
    def peek(self, k: int = 0) -> Token | None:
        j = self.i + k
        return self.t[j] if j < len(self.t) else None

    def at(self, *words: str, k: int = 0) -> bool:
        tok = self.peek(k)
        return tok is not None and tok.kind == "WORD" and tok.upper in words

    def next(self) -> Token:
        tok = self.peek()
        if tok is None:
            last = self.t[-1] if self.t else Token("EOF", "", 0, 0)
            raise UnsupportedSyntax("unexpected end of source", last.line, last.col)
        self.i += 1
        return tok

    def expect_word(self, *words: str) -> Token:
        tok = self.next()
        if tok.kind != "WORD" or tok.upper not in words:
            raise UnsupportedSyntax(f"expected {'/'.join(words)}, found {tok.value!r}", tok.line, tok.col)
        return tok

    def expect(self, kind: str) -> Token:
        tok = self.next()
        if tok.kind != kind:
            raise UnsupportedSyntax(f"expected {kind}, found {tok.value!r}", tok.line, tok.col)
        return tok

    def accept_word(self, *words: str) -> bool:
        if self.at(*words):
            self.i += 1
            return True
        return False

    def last_line(self) -> int:
        return self.t[self.i - 1].line if self.i else 0

    # ---- program -------------------------------------------------------
    def parse(self, warnings: list[dict], n_lines: int) -> Program:
        self.expect_word("IDENTIFICATION", "ID")
        self.expect_word("DIVISION")
        self.expect("PERIOD")
        self.expect_word("PROGRAM-ID")
        if self.peek() and self.peek().kind == "PERIOD":
            self.next()
        pid = self.next()
        if pid.kind not in ("WORD", "STR"):
            raise UnsupportedSyntax("invalid PROGRAM-ID", pid.line, pid.col)
        program_id = pid.value.strip("'\"").upper()
        while not self.at("DIVISION", k=1) or not self.at("ENVIRONMENT", "DATA", "PROCEDURE"):
            self.next()  # skip optional identification paragraphs (AUTHOR. etc.)
        if self.at("ENVIRONMENT"):
            self.parse_environment()
        records: list[DataItem] = []
        items: dict[str, DataItem] = {}
        cnames: dict[str, tuple[str, list]] = {}
        if self.at("DATA"):
            self.next(); self.expect_word("DIVISION"); self.expect("PERIOD")
            records = self.parse_data(items, cnames)
        self.expect_word("PROCEDURE")
        self.expect_word("DIVISION")
        tok = self.peek()
        if tok and tok.kind == "WORD" and tok.upper == "USING":
            raise UnsupportedSyntax("PROCEDURE DIVISION USING is not supported", tok.line, tok.col)
        self.expect("PERIOD")
        paragraphs = self.parse_procedure()
        return Program(program_id, records, items, cnames, paragraphs, warnings, n_lines, self.cname_lines)

    def parse_environment(self):
        self.next(); self.expect_word("DIVISION"); self.expect("PERIOD")
        while not (self.at("DATA", "PROCEDURE") and self.at("DIVISION", k=1)):
            tok = self.next()
            if tok.kind == "WORD" and tok.upper in ("INPUT-OUTPUT", "FILE-CONTROL", "SELECT", "SPECIAL-NAMES", "I-O-CONTROL"):
                raise UnsupportedSyntax(f"{tok.upper} is not supported (no file I/O or special names)", tok.line, tok.col)

    def parse_data(self, items, cnames) -> list[DataItem]:
        records: list[DataItem] = []
        stack: list[DataItem] = []
        while not self.at("PROCEDURE"):
            tok = self.peek()
            if tok is None:
                raise UnsupportedSyntax("missing PROCEDURE DIVISION", self.last_line(), 0)
            if tok.kind == "WORD" and self.at("SECTION", k=1):
                if tok.upper != "WORKING-STORAGE":
                    raise UnsupportedSyntax(f"{tok.upper} SECTION is not supported", tok.line, tok.col)
                self.i += 2
                self.expect("PERIOD")
                continue
            lvl_tok = self.expect("NUM")
            level = int(lvl_tok.value)
            name_tok = self.next()
            if name_tok.kind != "WORD":
                raise UnsupportedSyntax("expected data name", name_tok.line, name_tok.col)
            name = name_tok.upper
            if name == "FILLER" or name in RESERVED:
                raise UnsupportedSyntax(f"{name} as data name is not supported", name_tok.line, name_tok.col)
            if level == 88:
                if not stack or stack[-1].category == "group":
                    raise UnsupportedSyntax("88-level must follow an elementary item", lvl_tok.line, lvl_tok.col)
                self.expect_word("VALUE", "VALUES")
                self.accept_word("IS", "ARE")
                vals = []
                while self.peek() and self.peek().kind != "PERIOD":
                    if self.at("THRU", "THROUGH"):
                        t = self.peek()
                        raise UnsupportedSyntax("88-level THRU ranges are not supported", t.line, t.col)
                    vals.append(self.parse_literal())
                self.expect("PERIOD")
                if name in cnames or name in items:
                    raise UnsupportedSyntax(f"duplicate name {name}", name_tok.line, name_tok.col)
                stack[-1].conditions[name] = vals
                cnames[name] = (stack[-1].name, vals)
                self.cname_lines[name] = name_tok.line
                continue
            if level == 66 or not (level == 77 or 1 <= level <= 49):
                raise UnsupportedSyntax(f"level {level} is not supported", lvl_tok.line, lvl_tok.col)
            item = DataItem(level=level, name=name, line=name_tok.line, col=name_tok.col)
            while self.peek() and self.peek().kind != "PERIOD":
                t = self.next()
                kw = t.upper
                if kw in ("PIC", "PICTURE"):
                    self.accept_word("IS")
                    p = self.expect("PIC")
                    item.pic = p.value
                    info = parse_picture(p.value, p.line, p.col)
                    for k, v in info.items():
                        setattr(item, k, v)
                elif kw == "VALUE":
                    self.accept_word("IS")
                    item.value = self.parse_literal()
                elif kw == "USAGE":
                    self.accept_word("IS")
                    u = self.expect_word("DISPLAY", "COMP", "COMP-3", "COMPUTATIONAL", "BINARY", "PACKED-DECIMAL", "COMP-5", "INDEX")
                    if u.upper != "DISPLAY":
                        raise UnsupportedSyntax(f"USAGE {u.upper} is not supported (DISPLAY only)", u.line, u.col)
                elif kw == "DISPLAY":
                    pass
                else:
                    raise UnsupportedSyntax(f"data clause {t.value} is not supported", t.line, t.col)
            self.expect("PERIOD")
            if name in items or name in cnames:
                raise UnsupportedSyntax(f"duplicate data name {name}", name_tok.line, name_tok.col)
            if item.pic is None:
                item.category = "group"
                if item.value is not None:
                    raise UnsupportedSyntax("VALUE on group items is not supported", item.line, item.col)
            if level in (1, 77):
                if level == 77 and item.pic is None:
                    raise UnsupportedSyntax("77-level item needs a PICTURE", item.line, item.col)
                stack = [item]
                records.append(item)
            else:
                while stack and stack[-1].level >= level:
                    stack.pop()
                if not stack or stack[-1].category != "group" or stack[-1].level == 77:
                    raise UnsupportedSyntax("subordinate item without a group parent", item.line, item.col)
                item.parent = stack[-1].name
                stack[-1].children.append(item)
                stack.append(item)
            items[name] = item
        for rec in records:
            self._layout(rec, 0)
        return records

    def _layout(self, item: DataItem, offset: int) -> int:
        item.offset = offset
        if item.category == "group":
            if not item.children:
                raise UnsupportedSyntax(f"group {item.name} has no elementary items", item.line, item.col)
            size = 0
            for c in item.children:
                size += self._layout(c, offset + size)
            item.length = size
        return item.length

    def parse_literal(self) -> dict:
        tok = self.next()
        if tok.kind == "STR":
            return {"k": "str", "v": tok.value[1:-1]}
        neg = False
        if tok.kind == "OP" and tok.value in "+-":
            neg = tok.value == "-"
            tok = self.expect("NUM")
        if tok.kind == "NUM":
            return {"k": "num", "v": str(-Decimal(tok.value) if neg else Decimal(tok.value))}
        if tok.kind == "WORD" and tok.upper in FIGURATIVE:
            return {"k": "fig", "v": FIGURATIVE[tok.upper]}
        raise UnsupportedSyntax(f"unsupported literal {tok.value!r}", tok.line, tok.col)

    # ---- procedure -----------------------------------------------------
    def is_para_header(self) -> bool:
        tok, nxt = self.peek(), self.peek(1)
        return bool(tok and nxt and tok.kind == "WORD" and tok.col < 12 and nxt.kind == "PERIOD"
                    and tok.upper not in RESERVED)

    def parse_procedure(self) -> list[dict]:
        paras: list[dict] = []
        if self.peek() and not self.is_para_header():
            tok = self.peek()
            raise UnsupportedSyntax("statements must be inside a named paragraph", tok.line, tok.col)
        while self.peek():
            tok = self.peek()
            if tok.kind == "WORD" and self.at("SECTION", k=1):
                raise UnsupportedSyntax("procedure SECTIONs are not supported", tok.line, tok.col)
            if not self.is_para_header():
                raise UnsupportedSyntax(f"expected paragraph header, found {tok.value!r}", tok.line, tok.col)
            name = self.next().upper
            self.next()
            body: list[dict] = []
            while self.peek() and not self.is_para_header():
                body.extend(self.parse_stmts())
                self.expect("PERIOD")
            if any(p["name"] == name for p in paras):
                raise UnsupportedSyntax(f"duplicate paragraph {name}", tok.line, tok.col)
            paras.append({"name": name, "loc": [tok.line, self.last_line()], "body": body})
        return paras

    def parse_stmts(self) -> list[dict]:
        out = []
        while True:
            tok = self.peek()
            if tok is None or tok.kind == "PERIOD" or (tok.kind == "WORD" and tok.upper in SCOPE_ENDS):
                return out
            out.append(self.parse_stmt())

    def parse_stmt(self) -> dict:
        tok = self.next()
        verb = tok.upper if tok.kind == "WORD" else tok.value
        if tok.kind != "WORD" or verb not in VERBS:
            if verb in UNSUPPORTED_VERBS:
                raise UnsupportedSyntax(f"{verb} statement is not supported", tok.line, tok.col)
            raise UnsupportedSyntax(f"unsupported statement starting with {tok.value!r}", tok.line, tok.col)
        node = getattr(self, "st_" + verb.replace("-", "_").lower())(tok)
        node["loc"] = [tok.line, self.last_line()]
        node["col"] = tok.col
        return node

    def _reject_size_error(self):
        if self.at("ON", "SIZE", "NOT"):
            t = self.peek()
            raise UnsupportedSyntax("ON SIZE ERROR phrases are not supported", t.line, t.col)

    def _targets(self) -> list[dict]:
        out = []
        while self.peek() and self.peek().kind == "WORD" and self.peek().upper not in RESERVED | {"ON"}:
            ref = self.parse_ref()
            out.append({"ref": ref, "rounded": self.accept_word("ROUNDED")})
        if not out:
            t = self.peek() or self.t[-1]
            raise UnsupportedSyntax("expected receiving data item", t.line, t.col)
        return out

    def st_move(self, tok):
        src = self.parse_operand()
        self.expect_word("TO")
        dst = [t["ref"] for t in self._targets()]
        return {"k": "MOVE", "src": src, "dst": dst}

    def st_compute(self, tok):
        targets = self._targets()
        if not (self.peek() and (self.peek().value == "=" or self.at("EQUAL"))):
            t = self.peek() or tok
            raise UnsupportedSyntax("expected = in COMPUTE", t.line, t.col)
        self.next()
        expr = self.parse_expr()
        self._reject_size_error()
        self.accept_word("END-COMPUTE")
        return {"k": "COMPUTE", "targets": targets, "expr": expr}

    def _operands_until(self, *stops) -> list[dict]:
        ops = []
        while not self.at(*stops):
            ops.append(self.parse_operand())
        return ops

    def _arith(self, verb, stops, end_kw):
        srcs = self._operands_until(*stops, "GIVING")
        kw = self.next().upper
        node = {"k": verb, "srcs": srcs, "kw": kw, "operand2": None, "giving": kw == "GIVING"}
        if kw != "GIVING" and self.at("GIVING", k=1):
            node["operand2"] = self.parse_operand()
            self.expect_word("GIVING")
            node["giving"] = True
        node["targets"] = self._targets()
        if self.at("REMAINDER"):
            t = self.peek()
            raise UnsupportedSyntax("DIVIDE REMAINDER is not supported", t.line, t.col)
        self._reject_size_error()
        self.accept_word(end_kw)
        return node

    def st_add(self, tok):
        return self._arith("ADD", ("TO", "GIVING"), "END-ADD")

    def st_subtract(self, tok):
        return self._arith("SUBTRACT", ("FROM",), "END-SUBTRACT")

    def st_multiply(self, tok):
        return self._arith("MULTIPLY", ("BY",), "END-MULTIPLY")

    def st_divide(self, tok):
        return self._arith("DIVIDE", ("INTO", "BY"), "END-DIVIDE")

    def st_if(self, tok):
        cond = self.parse_cond()
        self.accept_word("THEN")
        then = self.parse_stmts()
        els = []
        if self.accept_word("ELSE"):
            els = self.parse_stmts()
        if not self.accept_word("END-IF"):
            t = self.peek()
            if t is None or t.kind != "PERIOD":
                t = t or tok
                raise UnsupportedSyntax(f"unexpected {t.value!r} in IF", t.line, t.col)
        return {"k": "IF", "cond": cond, "then": then, "else": els}

    def st_evaluate(self, tok):
        if self.accept_word("TRUE"):
            subject = None
        else:
            subject = self.parse_operand()
            if self.at("ALSO"):
                t = self.peek()
                raise UnsupportedSyntax("EVALUATE ALSO is not supported", t.line, t.col)
        whens, other = [], None
        while self.at("WHEN"):
            wtok = self.next()
            if self.accept_word("OTHER"):
                other = {"loc": [wtok.line, wtok.line], "body": self.parse_stmts()}
                other["loc"][1] = self.last_line()
                break
            conds = []
            while True:
                if subject is None:
                    conds.append(self.parse_cond())
                else:
                    lit = self.parse_operand()
                    if self.at("THRU", "THROUGH"):
                        t = self.peek()
                        raise UnsupportedSyntax("WHEN ... THRU is not supported", t.line, t.col)
                    conds.append({"k": "rel", "op": "=", "l": subject, "r": lit})
                if self.at("WHEN") and not self.at("OTHER", k=1):
                    self.next()
                    continue  # stacked WHENs share a body
                break
            cond = conds[0]
            for c in conds[1:]:
                cond = {"k": "or", "l": cond, "r": c}
            body = self.parse_stmts()
            whens.append({"cond": cond, "body": body, "loc": [wtok.line, self.last_line()]})
        self.expect_word("END-EVALUATE")
        return {"k": "EVALUATE", "subject": subject, "whens": whens, "other": other}

    def st_perform(self, tok):
        node: dict = {"k": "PERFORM", "target": None, "times": None, "until": None, "body": None}
        t = self.peek()
        if t and t.kind == "WORD" and t.upper not in RESERVED and t.upper != "VARYING":
            node["target"] = self.next().upper
            if self.at("THRU", "THROUGH"):
                x = self.peek()
                raise UnsupportedSyntax("PERFORM THRU is not supported", x.line, x.col)
        if self.at("VARYING", "WITH", "TEST"):
            x = self.peek()
            raise UnsupportedSyntax(f"PERFORM {x.upper} is not supported", x.line, x.col)
        if self.at("UNTIL"):
            self.next()
            node["until"] = self.parse_cond()
        elif self.peek() and (self.peek().kind == "NUM" or self.peek().kind == "WORD") and self.at("TIMES", k=1):
            node["times"] = self.parse_operand()
            self.next()
        if node["target"] is None:
            node["body"] = self.parse_stmts()
            self.expect_word("END-PERFORM")
        return node

    def st_display(self, tok):
        items = []
        while self.peek() and self.peek().kind != "PERIOD" and not self.at(*VERBS, *SCOPE_ENDS, "UPON", "WITH", "NO"):
            items.append(self.parse_operand())
        if self.accept_word("UPON"):
            self.expect_word("CONSOLE", "SYSOUT")
        adv = True
        if self.at("WITH", "NO"):
            self.accept_word("WITH")
            self.expect_word("NO")
            self.expect_word("ADVANCING")
            adv = False
        return {"k": "DISPLAY", "items": items, "advancing": adv}

    def st_accept(self, tok):
        ref = self.parse_ref()
        if self.at("FROM"):
            t = self.peek()
            raise UnsupportedSyntax("ACCEPT FROM is not supported (stdin only)", t.line, t.col)
        return {"k": "ACCEPT", "ref": ref}

    def st_stop(self, tok):
        self.expect_word("RUN")
        return {"k": "STOP"}

    def st_goback(self, tok):
        return {"k": "STOP"}

    def st_exit(self, tok):
        if self.at("PROGRAM", "PERFORM", "PARAGRAPH", "SECTION"):
            t = self.peek()
            raise UnsupportedSyntax(f"EXIT {t.upper} is not supported", t.line, t.col)
        return {"k": "CONTINUE"}

    def st_continue(self, tok):
        return {"k": "CONTINUE"}

    # ---- operands / expressions / conditions ----------------------------
    def parse_ref(self) -> dict:
        tok = self.next()
        if tok.kind != "WORD" or tok.upper in RESERVED:
            raise UnsupportedSyntax(f"expected data name, found {tok.value!r}", tok.line, tok.col)
        nxt = self.peek()
        if nxt and (nxt.kind == "LPAREN" and nxt.line == tok.line and nxt.col == tok.col + len(tok.value)
                    or nxt.kind == "WORD" and nxt.upper in ("OF", "IN")):
            raise UnsupportedSyntax("subscripts, reference modification and qualification are not supported",
                                    nxt.line, nxt.col)
        return {"k": "ref", "name": tok.upper, "line": tok.line, "col": tok.col}

    def parse_operand(self) -> dict:
        tok = self.peek()
        if tok is None:
            raise UnsupportedSyntax("unexpected end of source", self.last_line(), 0)
        if tok.kind in ("STR", "NUM") or (tok.kind == "OP" and tok.value in "+-") or (tok.kind == "WORD" and tok.upper in FIGURATIVE):
            return self.parse_literal()
        if tok.kind == "WORD" and tok.upper in ("FUNCTION", "ALL", "HIGH-VALUES", "LOW-VALUES", "HIGH-VALUE", "LOW-VALUE", "QUOTE", "QUOTES", "NULL"):
            raise UnsupportedSyntax(f"{tok.upper} is not supported", tok.line, tok.col)
        return self.parse_ref()

    def parse_expr(self) -> dict:
        left = self.parse_term()
        while self.peek() and self.peek().kind == "OP" and self.peek().value in "+-":
            op = self.next().value
            left = {"k": "bin", "op": op, "l": left, "r": self.parse_term()}
        return left

    def parse_term(self) -> dict:
        left = self.parse_power()
        while self.peek() and self.peek().kind == "OP" and self.peek().value in ("*", "/"):
            op = self.next().value
            left = {"k": "bin", "op": op, "l": left, "r": self.parse_power()}
        return left

    def parse_power(self) -> dict:
        base = self.parse_unary()
        if self.peek() and self.peek().kind == "OP" and self.peek().value == "**":
            self.next()
            return {"k": "bin", "op": "**", "l": base, "r": self.parse_power()}
        return base

    def parse_unary(self) -> dict:
        tok = self.peek()
        if tok and tok.kind == "OP" and tok.value in "+-":
            self.next()
            e = self.parse_unary()
            return {"k": "neg", "e": e} if tok.value == "-" else e
        if tok and tok.kind == "LPAREN":
            self.next()
            e = self.parse_expr()
            self.expect("RPAREN")
            return e
        return self.parse_operand()

    def parse_cond(self) -> dict:
        left = self.parse_and()
        while self.accept_word("OR"):
            left = {"k": "or", "l": left, "r": self.parse_and()}
        return left

    def parse_and(self) -> dict:
        left = self.parse_not()
        while self.accept_word("AND"):
            left = {"k": "and", "l": left, "r": self.parse_not()}
        return left

    def parse_not(self) -> dict:
        if self.accept_word("NOT"):
            return {"k": "not", "c": self.parse_not()}
        return self.parse_primary()

    def parse_primary(self) -> dict:
        tok = self.peek()
        if tok and tok.kind == "LPAREN":
            save = self.i
            try:
                self.next()
                c = self.parse_cond()
                self.expect("RPAREN")
                if not self._at_relop():
                    return c
            except UnsupportedSyntax:
                pass
            self.i = save
        nxt = self.peek(1)
        if tok and tok.kind == "WORD" and tok.upper not in RESERVED and not (nxt and nxt.kind in ("OP", "LPAREN")) \
                and not self._at_relop(1) \
                and not self.at("IS", k=1) and not self.at("NUMERIC", "ALPHABETIC", "POSITIVE", "NEGATIVE", "ZERO", k=1):
            name = self.next().upper
            return {"k": "cname", "name": name, "line": tok.line, "col": tok.col}
        left = self.parse_expr()
        self.accept_word("IS")
        neg = self.accept_word("NOT")
        if self.at("NUMERIC", "ALPHABETIC", "POSITIVE", "NEGATIVE") or (self.at("ZERO", "ZEROS", "ZEROES") and not self._at_relop()):
            cls = self.next().upper
            cls = "ZERO" if cls.startswith("ZERO") else cls
            node = {"k": "class", "e": left, "cls": cls}
            return {"k": "not", "c": node} if neg else node
        op = self.parse_relop()
        right = self.parse_expr()
        node = {"k": "rel", "op": op, "l": left, "r": right}
        return {"k": "not", "c": node} if neg else node

    def _at_relop(self, k: int = 0) -> bool:
        tok = self.peek(k)
        if tok is None:
            return False
        if tok.kind == "OP" and tok.value in ("=", ">", "<", ">=", "<="):
            return True
        return tok.kind == "WORD" and tok.upper in ("EQUAL", "GREATER", "LESS", "NOT", "IS")

    def parse_relop(self) -> str:
        tok = self.next()
        if tok.kind == "OP" and tok.value in ("=", ">", "<", ">=", "<="):
            if tok.value in (">", "<") and self.at("OR") and self.at("EQUAL", k=1):
                self.i += 2
                return tok.value + "="
            return tok.value
        w = tok.upper if tok.kind == "WORD" else ""
        if w == "EQUAL":
            self.accept_word("TO")
            return "="
        if w in ("GREATER", "LESS"):
            self.accept_word("THAN")
            op = ">" if w == "GREATER" else "<"
            if self.at("OR") and self.at("EQUAL", k=1):
                self.i += 2
                self.accept_word("TO")
                op += "="
            return op
        raise UnsupportedSyntax(f"expected relational operator, found {tok.value!r} "
                                "(abbreviated combined conditions are not supported)", tok.line, tok.col)


def parse_program(source: str) -> Program:
    tokens, warnings = tokenize(source)
    if not tokens:
        raise UnsupportedSyntax("no COBOL code found", 1, 1)
    return Parser(tokens).parse(warnings, len(source.splitlines()))
