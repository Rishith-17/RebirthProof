"""Digital Twin: input layout, reproducible boundary/differential case generation, output comparison."""
from __future__ import annotations

import hashlib
import itertools
import json
import math
import random
from decimal import Decimal

from . import config
from .cobol.parser import DataItem, Program
from .rules import _boundaries

GENERATOR_VERSION = "1"


def _accept_targets(prog: Program) -> list[str]:
    out = []

    def walk(stmts):
        for s in stmts:
            if s["k"] == "ACCEPT":
                out.append(s["ref"]["name"])
            for key in ("then", "else", "body"):
                walk(s.get(key) or [])
            for w in s.get("whens") or []:
                walk(w["body"])
            if s.get("other"):
                walk(s["other"]["body"])

    for p in prog.paragraphs:
        walk(p["body"])
    return out


def _elementary(it: DataItem) -> list[DataItem]:
    return [it] if it.category != "group" else [e for c in it.children for e in _elementary(c)]


def input_layout(prog: Program) -> list[dict]:
    """One entry per ACCEPT (stdin line) with its elementary fields and offsets."""
    lines = []
    for name in _accept_targets(prog):
        it = prog.items[name]
        fields = []
        for e in _elementary(it):
            fields.append({"name": e.name, "category": e.category, "length": e.length, "offset": e.offset - it.offset,
                           "int_digits": e.int_digits, "scale": e.scale, "pic": e.pic,
                           "values": [v["v"] for vs in e.conditions.values() for v in vs]})
        lines.append({"record": name, "length": it.length, "fields": fields})
    return lines


def encode(layout: list[dict], values: dict) -> str:
    """values: field -> str. Numeric fields given as decimal strings; raw text if not numeric."""
    out = []
    for rec in layout:
        parts = []
        for f in rec["fields"]:
            v = str(values.get(f["name"], ""))
            if f["category"] == "numeric" and _is_dec(v):
                d = Decimal(v)
                parts.append(str(int(abs(d).scaleb(f["scale"]))).zfill(f["length"])[-f["length"]:])
            else:
                parts.append(v[: f["length"]].ljust(f["length"]))
        out.append("".join(parts))
    return "\n".join(out) + "\n"


def _is_dec(v: str) -> bool:
    try:
        Decimal(v)
        return v.strip() != "" and Decimal(v) >= 0
    except Exception:
        return False


def _fmt(d: Decimal, scale: int) -> str:
    return str(d.quantize(Decimal(1).scaleb(-scale)))


def field_domains(prog: Program, layout: list[dict]) -> dict:
    bounds: list[dict] = []

    def walk(stmts):
        for s in stmts:
            if s["k"] == "IF":
                _boundaries(s["cond"], prog, bounds)
            if s["k"] == "EVALUATE":
                for w in s["whens"]:
                    _boundaries(w["cond"], prog, bounds)
            if s["k"] == "PERFORM" and s["until"]:
                _boundaries(s["until"], prog, bounds)
            for key in ("then", "else", "body"):
                walk(s.get(key) or [])
            for w in s.get("whens") or []:
                walk(w["body"])
            if s.get("other"):
                walk(s["other"]["body"])

    for p in prog.paragraphs:
        walk(p["body"])
    doms = {}
    for rec in layout:
        for f in rec["fields"]:
            fb = [b for b in bounds if b["field"] == f["name"]]
            if f["category"] == "numeric":
                unit = Decimal(1).scaleb(-f["scale"])
                mx = Decimal(10) ** f["int_digits"] - unit
                lits = sorted({Decimal(b["value"]) for b in fb if b.get("kind") != "literal"})
                cand = {Decimal(0), unit, mx}
                for L in lits:
                    cand |= {L - unit, L, L + unit}
                cand |= {Decimal(r) for r in (1, 10, 100, 1000)}
                valid = sorted(c for c in cand if 0 <= c <= mx)
                doms[f["name"]] = {"kind": "numeric", "values": [_fmt(c, f["scale"]) for c in valid],
                                   "boundaries": [str(L) for L in lits], "invalid": ["A" * f["length"]],
                                   "baseline": _fmt(min((c for c in valid if c >= 1), default=valid[0]), f["scale"])}
            else:
                lits = list(dict.fromkeys([v for v in f["values"]] + [b["value"] for b in fb if b.get("kind") == "literal"]))
                if lits:
                    bad = next(c for c in "X#?Q" if c not in lits)
                    doms[f["name"]] = {"kind": "categorical", "values": lits, "invalid": [bad], "baseline": lits[0]}
                else:
                    doms[f["name"]] = {"kind": "free", "values": ["A" * f["length"]], "invalid": [" " * f["length"]],
                                       "baseline": "A" * f["length"]}
    return doms


def generate_cases(prog: Program, seed: int = 20261130, random_cases: int = 100) -> dict:
    """Deterministic for a given (program, seed, random_cases, GENERATOR_VERSION)."""
    layout = input_layout(prog)
    if not layout:
        return {"layout": layout, "domains": {}, "cases": [], "seed": seed}
    doms = field_domains(prog, layout)
    names = [f["name"] for rec in layout for f in rec["fields"]]
    baseline = {n: doms[n]["baseline"] for n in names}
    seen, cases = set(), []

    def add(values: dict, origin: str):
        key = json.dumps([values[n] for n in names])
        if key not in seen:
            seen.add(key)
            cases.append({"inputs": dict(values), "origin": origin})

    # 1. one-factor-at-a-time invalid values (validation rules)
    for n in names:
        for bad in doms[n]["invalid"]:
            add({**baseline, n: bad}, f"invalid:{n}")
    # 2. full cross product of boundary/representative values for valid domains
    product = list(itertools.product(*[doms[n]["values"] for n in names]))
    rng = random.Random(seed)
    budget = config.MAX_CASES - len(cases) - random_cases
    if len(product) > budget:
        product = rng.sample(product, budget)
    for combo in product:
        add(dict(zip(names, combo)), "boundary-product")
    # 3. seeded random valid inputs
    flds = {f["name"]: f for rec in layout for f in rec["fields"]}
    for _ in range(random_cases):
        vals = {}
        for n in names:
            d, f = doms[n], flds[n]
            if d["kind"] == "numeric":
                vals[n] = _fmt(Decimal(rng.randrange(0, 10 ** f["length"])).scaleb(-f["scale"]), f["scale"])
            else:
                vals[n] = rng.choice(d["values"] + d["invalid"]) if rng.random() < 0.1 else rng.choice(d["values"])
        add(vals, "seeded-random")
    for i, c in enumerate(cases):
        c["id"] = f"C{i:04d}"
        c["stdin"] = encode(layout, c["inputs"])
    digest = hashlib.sha256(json.dumps([c["stdin"] for c in cases]).encode()).hexdigest()
    return {"layout": layout, "domains": doms, "cases": cases, "seed": seed, "random_cases": random_cases,
            "generator_version": GENERATOR_VERSION, "case_set_sha256": digest}


def parse_kv(stdout: str) -> dict:
    out = {}
    for line in stdout.splitlines():
        if "=" in line:
            k, _, v = line.partition("=")
            out.setdefault(k.strip(), v.strip())
    return out


def compare(orig: dict, cand: dict) -> dict:
    same = orig["stdout"] == cand["stdout"] and orig["exit_code"] == cand["exit_code"]
    diffs = []
    if not same:
        a, b = parse_kv(orig["stdout"]), parse_kv(cand["stdout"])
        for k in list(dict.fromkeys(list(a) + list(b))):
            if a.get(k) != b.get(k):
                diffs.append({"key": k, "original": a.get(k), "candidate": b.get(k)})
        if not diffs:
            diffs.append({"key": "<raw stdout/exit>", "original": f"exit {orig['exit_code']}",
                          "candidate": f"exit {cand['exit_code']}"})
    return {"match": same, "diffs": diffs}


def _nonzero_outputs(stdout: str) -> int:
    n = 0
    for v in parse_kv(stdout).values():
        try:
            n += Decimal(v.replace(",", "")) != 0
        except Exception:
            pass
    return n


def calc_switches(prog: Program, rules: list[dict]) -> dict:
    """Condition-names on input fields that enable calculation rules (e.g. TAX-YES)."""
    out = {}
    for r in rules:
        if r["kind"] == "decision" and r["category"] == "calculation":
            for n in r["fields"]:
                if n in prog.condition_names:
                    f, vals = prog.condition_names[n]
                    out[n] = (f, [v["v"] for v in vals])
    return out


def headline(mismatches: list[dict], domains: dict, switches: dict | None = None) -> dict | None:
    """Pick the simplest counterexample: fewest active (non-zero) outputs, fewest optional
    calculation switches enabled, then inputs closest in magnitude to the boundary value the
    case sits on, then first-declared categorical values."""
    if not mismatches:
        return None
    switches = switches or {}

    def score(m):
        enabled = sum(1 for f, vals in switches.values() if m["inputs"].get(f) in vals)
        anchors = [Decimal(m["inputs"][n]) for n, d in domains.items()
                   if d["kind"] == "numeric" and m["inputs"][n] in [_fmt(Decimal(b), _scale(m["inputs"][n])) for b in d["boundaries"]]]
        anchor = anchors[0] if anchors else Decimal(1)
        dist = 0.0
        for n, d in domains.items():
            if d["kind"] == "numeric" and _is_dec(m["inputs"][n]) and Decimal(m["inputs"][n]) > 0 and anchor > 0:
                dist += abs(math.log10(Decimal(m["inputs"][n])) - math.log10(anchor))
        cat = sum(d["values"].index(m["inputs"][n]) if m["inputs"][n] in d["values"] else 99
                  for n, d in domains.items() if d["kind"] == "categorical")
        return (_nonzero_outputs(m["original"]["stdout"]), enabled, 0 if anchors else 1, round(dist, 6), cat, m["id"])

    return min(mismatches, key=score)


def _scale(v: str) -> int:
    return len(v.partition(".")[2])
