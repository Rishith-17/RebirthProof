"""Legacy Autopsy: inventory, language detection, metrics and supported-syntax report."""
from __future__ import annotations

import re
from collections import Counter

from .cobol.lexer import UnsupportedSyntax
from .cobol.parser import UNSUPPORTED_VERBS, parse_program
from .cobol.translator import translate

LEXICAL_UNSUPPORTED = {
    "COPY": "COPY books", "REPLACE": "REPLACE", "REDEFINES": "REDEFINES", "OCCURS": "OCCURS tables",
    "COMP-3": "packed decimal", "COMP": "binary usage", "COMPUTATIONAL": "binary usage",
    "BINARY": "binary usage", "PACKED-DECIMAL": "packed decimal", "FD": "file descriptions",
    "SELECT": "file control", "FILE-CONTROL": "file control", "LINKAGE": "LINKAGE SECTION",
    "FUNCTION": "intrinsic functions", "THRU": "THRU ranges", "THROUGH": "THRU ranges",
    "VARYING": "PERFORM VARYING", "SIZE": "ON SIZE ERROR", "EXEC": "embedded SQL/CICS",
}
_WORD = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*")
_STR = re.compile(r"\"[^\"]*\"|'[^']*'")


def detect_language(path: str, text: str) -> str:
    p = path.lower()
    head = text[:4000].upper()
    if p.endswith(".py"):
        return "python"
    if p.endswith(".java"):
        return "java"
    if p.endswith((".cbl", ".cob")) or re.search(r"\bIDENTIFICATION\s+DIVISION\b|\bPROGRAM-ID\b", head):
        return "cobol"
    if p.endswith(".cpy"):
        return "cobol-copybook"
    if p.endswith(".jcl") or head.startswith("//"):
        return "jcl"
    return "text"


def _cobol_lines(text: str):
    blank = comment = code = 0
    code_rows = []
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            blank += 1
        elif len(line) > 6 and line[6] in "*/":
            comment += 1
        else:
            code += 1
            code_rows.append((n, _STR.sub('""', line[7:72] if len(line) > 7 else "")))
    return blank, comment, code, code_rows


def _walk(stmts, depth=1):
    for s in stmts:
        yield s, depth
        for key in ("then", "else", "body"):
            if s.get(key):
                yield from _walk(s[key], depth + 1)
        for w in s.get("whens", []) or []:
            yield from _walk(w["body"], depth + 1)
        if s.get("other"):
            yield from _walk(s["other"]["body"], depth + 1)


def _cond_ops(c) -> int:
    if not c:
        return 0
    if c["k"] in ("and", "or"):
        return 1 + _cond_ops(c["l"]) + _cond_ops(c["r"])
    if c["k"] == "not":
        return _cond_ops(c["c"])
    return 0


def analyse_cobol(path: str, text: str) -> dict:
    blank, comment, code, rows = _cobol_lines(text)
    findings = []
    in_proc = False
    verbs = Counter()
    for n, row in rows:
        words = [w.upper() for w in _WORD.findall(row)]
        if "PROCEDURE" in words and "DIVISION" in words:
            in_proc = True
            continue
        for w in words:
            if w in LEXICAL_UNSUPPORTED and not (w == "SIZE" and "ON" not in words):
                findings.append({"line": n, "construct": w, "description": LEXICAL_UNSUPPORTED[w]})
        if in_proc and words and words[0] in UNSUPPORTED_VERBS:
            findings.append({"line": n, "construct": words[0], "description": f"{words[0]} statement"})
    report = {"path": path, "language": "cobol", "lines": {"total": blank + comment + code, "blank": blank,
              "comment": comment, "code": code}, "lexical_findings": findings}
    try:
        prog = parse_program(text)
        translate(prog, text)
    except UnsupportedSyntax as e:
        report.update(supported=False, first_blocker=e.as_dict())
        return report
    stmts = [(s, d) for p in prog.paragraphs for s, d in _walk(p["body"])]
    for s, _ in stmts:
        verbs[s["k"]] += 1
    decisions = 0
    for s, _ in stmts:
        if s["k"] == "IF":
            decisions += 1 + _cond_ops(s["cond"])
        elif s["k"] == "EVALUATE":
            decisions += len(s["whens"]) + sum(_cond_ops(w["cond"]) for w in s["whens"])
        elif s["k"] == "PERFORM" and (s["until"] or s["times"] is not None):
            decisions += 1 + _cond_ops(s["until"])
    elementary = [i for i in prog.items.values() if i.category != "group"]
    report.update(
        supported=True, program_id=prog.program_id, warnings=prog.warnings,
        metrics={
            "paragraphs": len(prog.paragraphs), "statements": len(stmts), "verbs": dict(verbs),
            "cyclomatic_complexity": decisions + 1, "max_nesting": max((d for _, d in stmts), default=0),
            "data_items": len(prog.items), "elementary_items": len(elementary),
            "decimal_fields": sum(1 for i in elementary if i.scale), "condition_names": len(prog.condition_names),
        },
    )
    return report


def autopsy(files: list[dict]) -> dict:
    """files: [{id, path, text, sha256, size}] -> project autopsy report."""
    inventory, programs = [], []
    for f in files:
        lang = detect_language(f["path"], f["text"])
        inventory.append({"file_id": f["id"], "path": f["path"], "language": lang, "size": f["size"],
                          "lines": len(f["text"].splitlines()), "sha256": f["sha256"]})
        if lang == "cobol":
            r = analyse_cobol(f["path"], f["text"])
            r["file_id"] = f["id"]
            programs.append(r)
    langs = Counter(i["language"] for i in inventory)
    return {"inventory": inventory, "languages": dict(langs), "programs": programs,
            "summary": {"files": len(inventory), "cobol_programs": len(programs),
                        "supported_programs": sum(1 for p in programs if p["supported"])}}
