"""Business DNA: deterministic business-rule extraction from the parsed COBOL AST."""
from __future__ import annotations

import hashlib
import re

from .cobol.parser import Program

MONEY_WORDS = re.compile(r"AMT|AMOUNT|PRICE|TOTAL|TAX|GROSS|NET|DISC|RATE|FREIGHT|COST|FEE|CHARGE|BAL")
OPS_EN = {"=": "equals", ">": "is greater than", "<": "is less than", ">=": "is at least", "<=": "is at most"}


def expr_text(e: dict) -> str:
    k = e["k"]
    if k == "ref":
        return e["name"]
    if k == "num":
        return e["v"]
    if k == "str":
        return f'"{e["v"]}"'
    if k == "fig":
        return e["v"]
    if k == "neg":
        return f"-{expr_text(e['e'])}"
    return f"{expr_text(e['l'])} {e['op']} {expr_text(e['r'])}"


def cond_text(c: dict) -> str:
    k = c["k"]
    if k in ("and", "or"):
        return f"{cond_text(c['l'])} {k.upper()} {cond_text(c['r'])}"
    if k == "not":
        inner = c["c"]
        if inner["k"] == "rel":
            return f"{expr_text(inner['l'])} NOT {inner['op']} {expr_text(inner['r'])}"
        if inner["k"] == "class":
            return f"{expr_text(inner['e'])} IS NOT {inner['cls']}"
        return f"NOT {cond_text(inner)}" if inner["k"] == "cname" else f"NOT ({cond_text(inner)})"
    if k == "cname":
        return c["name"]
    if k == "class":
        return f"{expr_text(c['e'])} IS {c['cls']}"
    return f"{expr_text(c['l'])} {c['op']} {expr_text(c['r'])}"


def cond_english(c: dict, prog: Program) -> str:
    k = c["k"]
    if k in ("and", "or"):
        return f"{cond_english(c['l'], prog)} {k} {cond_english(c['r'], prog)}"
    if k == "not":
        return f"not ({cond_english(c['c'], prog)})"
    if k == "cname":
        f, vals = prog.condition_names.get(c["name"], ("?", []))
        return f"{f} is {' or '.join(expr_text(v) for v in vals)} ({c['name']})"
    if k == "class":
        return f"{expr_text(c['e'])} is {c['cls'].lower()}"
    return f"{expr_text(c['l'])} {OPS_EN[c['op']]} {expr_text(c['r'])}"


def stmt_text(s: dict) -> str:
    k = s["k"]
    if k == "MOVE":
        return f"MOVE {expr_text(s['src'])} TO {', '.join(d['name'] for d in s['dst'])}"
    if k == "COMPUTE":
        t = ", ".join(x["ref"]["name"] + (" ROUNDED" if x["rounded"] else "") for x in s["targets"])
        return f"COMPUTE {t} = {expr_text(s['expr'])}"
    if k in ("ADD", "SUBTRACT", "MULTIPLY", "DIVIDE"):
        srcs = " ".join(expr_text(x) for x in s["srcs"])
        op2 = f" {expr_text(s['operand2'])}" if s.get("operand2") else ""
        tg = ", ".join(x["ref"]["name"] for x in s["targets"])
        return f"{k} {srcs} {s['kw']}{op2}{' GIVING' if s['giving'] and s['kw'] != 'GIVING' else ''} {tg}"
    if k == "PERFORM":
        return f"PERFORM {s['target'] or '(inline)'}"
    if k == "DISPLAY":
        return "DISPLAY " + " ".join(expr_text(x) for x in s["items"])
    if k == "ACCEPT":
        return f"ACCEPT {s['ref']['name']}"
    if k == "STOP":
        return "STOP RUN"
    if k == "IF":
        return f"IF {cond_text(s['cond'])} ..."
    if k == "EVALUATE":
        return "EVALUATE ..."
    return k


def _refs(node, acc: set):
    if isinstance(node, dict):
        if node.get("k") in ("ref", "cname"):
            acc.add(node["name"])
        for v in node.values():
            _refs(v, acc)
    elif isinstance(node, list):
        for v in node:
            _refs(v, acc)
    return acc


def _boundaries(c: dict, prog: Program, out: list):
    k = c["k"]
    if k in ("and", "or"):
        _boundaries(c["l"], prog, out)
        _boundaries(c["r"], prog, out)
    elif k == "not":
        _boundaries(c["c"], prog, out)
    elif k == "rel":
        for a, b, flip in ((c["l"], c["r"], False), (c["r"], c["l"], True)):
            if a["k"] == "ref" and b["k"] in ("num", "fig") and a["name"] in prog.items:
                v = b["v"] if b["k"] == "num" else ("0" if b["v"] == "ZERO" else None)
                if v is not None:
                    out.append({"field": a["name"], "op": c["op"], "value": v, "flipped": flip})
            elif a["k"] == "ref" and b["k"] == "str":
                out.append({"field": a["name"], "op": c["op"], "value": b["v"], "kind": "literal"})
    elif k == "cname" and c["name"] in prog.condition_names:
        f, vals = prog.condition_names[c["name"]]
        for v in vals:
            out.append({"field": f, "op": "=", "value": v["v"], "kind": "literal" if v["k"] == "str" else "num"})


def _criticality(names: set, prog: Program, category: str) -> str:
    for n in names:
        it = prog.items.get(n)
        if (it and it.category == "numeric" and it.scale) or MONEY_WORDS.search(n):
            return "high"
    return "medium" if category == "validation" else "low"


def _category(actions: list[dict], prog: Program) -> str:
    for a in actions:
        if a["k"] == "MOVE" and a["src"]["k"] == "str":
            return "validation"
        if a["k"] in ("STOP", "DISPLAY"):
            return "validation"
    for a in actions:
        if a["k"] in ("COMPUTE", "ADD", "SUBTRACT", "MULTIPLY", "DIVIDE", "MOVE"):
            return "calculation"
    return "control-flow"


def _evidence(source_lines: list[str], path: str, loc) -> dict:
    a, b = loc
    return {"file": path, "start_line": a, "end_line": b,
            "snippet": "\n".join(source_lines[a - 1:b])}


def extract_rules(prog: Program, source: str, path: str) -> list[dict]:
    lines = source.splitlines()
    rules: list[dict] = []

    def add(kind, para, cond, actions, else_actions, loc, precedence=None, formula=None):
        names = _refs([cond, actions, else_actions], set()) if cond else _refs(actions, set())
        category = "calculation" if kind == "calculation" else _category(actions + (else_actions or []), prog)
        bounds = []
        if cond:
            _boundaries(cond, prog, bounds)
        text = cond_text(cond) if cond else formula
        rid = f"BR-{len(rules) + 1:03d}"
        rules.append({
            "rule_id": rid,
            "fingerprint": hashlib.sha1(f"{para}|{kind}|{text}".encode()).hexdigest()[:12],
            "kind": kind, "category": category, "paragraph": para,
            "condition": cond_text(cond) if cond else None,
            "condition_english": cond_english(cond, prog) if cond else None,
            "precedence": precedence or [],
            "formula": formula,
            "actions": [stmt_text(a) for a in actions],
            "else_actions": [stmt_text(a) for a in (else_actions or [])],
            "fields": sorted(names),
            "boundaries": bounds,
            "criticality": _criticality(names, prog, category),
            "evidence": _evidence(lines, path, loc),
        })

    def walk(stmts, para):
        for s in stmts:
            k = s["k"]
            if k == "IF":
                add("decision", para, s["cond"], s["then"], s["else"], s["loc"])
                walk(s["then"], para)
                walk(s["else"], para)
            elif k == "EVALUATE":
                prior = []
                for w in s["whens"]:
                    add("decision", para, w["cond"], w["body"], None, w["loc"], precedence=list(prior))
                    prior.append("NOT (" + cond_text(w["cond"]) + ")")
                    walk(w["body"], para)
                if s["other"]:
                    add("default", para, None, s["other"]["body"], None, s["other"]["loc"], precedence=list(prior),
                        formula="WHEN OTHER")
                    walk(s["other"]["body"], para)
            elif k == "PERFORM" and s["until"]:
                add("loop", para, s["until"], s["body"] or [s], None, s["loc"])
                walk(s["body"] or [], para)
            elif k == "COMPUTE":
                add("calculation", para, None, [s], None, s["loc"], formula=stmt_text(s)[8:])
            elif k == "PERFORM" and s["body"]:
                walk(s["body"], para)

    for p in prog.paragraphs:
        walk(p["body"], p["name"])
    for cname, (fname, vals) in prog.condition_names.items():
        it = prog.items[fname]
        rid = f"BR-{len(rules) + 1:03d}"
        rules.append({
            "rule_id": rid, "fingerprint": hashlib.sha1(f"88|{cname}".encode()).hexdigest()[:12],
            "kind": "domain", "category": "domain", "paragraph": None,
            "condition": f"{fname} = {' OR '.join(expr_text(v) for v in vals)}",
            "condition_english": f"{cname}: {fname} is {' or '.join(expr_text(v) for v in vals)}",
            "precedence": [], "formula": None, "actions": [], "else_actions": [], "fields": [fname],
            "boundaries": [{"field": fname, "op": "=", "value": v["v"], "kind": "literal"} for v in vals],
            "criticality": "medium",
            "evidence": _evidence(lines, path, (it.line, prog.cname_lines.get(cname, it.line))),
        })
    return rules
