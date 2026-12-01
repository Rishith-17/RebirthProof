"""Intelligent bug hunting: boundary + Hypothesis + precision + invalid cases, outcome classification,
counterexample minimisation, business-rule attribution and source mapping. Batched worker execution."""
from __future__ import annotations

import json
import random
from decimal import Decimal

import hypothesis
from hypothesis import HealthCheck, Phase, given, settings
from hypothesis import strategies as st

from . import service, twin
from .cobol.lexer import UnsupportedSyntax
from .cobol.parser import Program
from .rules import extract_rules
from .verify.cobol_sym import CobolSym
from .verify.sym import Ctx, Stop, Str, Unsupported

HUNT_VERSION = "1"
OUTCOMES = ("match", "behavioral-mismatch", "execution-error", "timeout", "unsupported-semantics",
            "original-error", "original-timeout")


# ---- case generation -----------------------------------------------------------------------
def _fmt(v: Decimal, scale: int) -> str:
    return str(v.quantize(Decimal(1).scaleb(-scale)))


def hypothesis_cases(layout, domains, seed: int, n: int) -> list[dict]:
    fields = [f for rec in layout for f in rec["fields"]]
    strat = {}
    for f in fields:
        d = domains[f["name"]]
        if d["kind"] == "numeric":
            unit = Decimal(1).scaleb(-f["scale"])
            mx = 10 ** f["length"] - 1
            strat[f["name"]] = st.one_of(
                st.sampled_from(d["values"]),
                st.integers(0, mx).map(lambda i, s=f["scale"]: _fmt(Decimal(i) * Decimal(1).scaleb(-s), s)),
                st.sampled_from(d["invalid"]))
            _ = unit
        else:
            strat[f["name"]] = st.sampled_from(d["values"] + d["invalid"])
    out: list[dict] = []

    @hypothesis.seed(seed)
    @settings(max_examples=n, database=None, phases=[Phase.generate], deadline=None,
              suppress_health_check=list(HealthCheck))
    @given(st.fixed_dictionaries(strat))
    def collect(values):
        out.append(dict(values))

    collect()
    return out


def precision_cases(prog: Program, layout, domains, seed: int, limit: int = 20) -> list[dict]:
    """Inputs whose products with program decimal constants land exactly on a half-unit (rounding edge)."""
    nums = [f for rec in layout for f in rec["fields"] if domains[f["name"]]["kind"] == "numeric"]
    consts = set()
    for it in prog.items.values():
        if it.category == "numeric" and it.value and it.value["k"] == "num" and "." in it.value["v"]:
            consts.add(Decimal(it.value["v"]))
    src = json.dumps([p["body"] for p in prog.paragraphs])
    for tok in src.split('"v": "')[1:]:
        v = tok.split('"', 1)[0]
        if "." in v:
            try:
                consts.add(Decimal(v))
            except Exception:
                pass
    baseline = {n: d["baseline"] for n, d in domains.items()}
    rng = random.Random(seed)
    out, seen = [], set()
    if len(nums) < 2 or not consts:
        return out
    a, b = nums[0], nums[1]
    for _ in range(5000):
        if len(out) >= limit:
            break
        va = rng.randrange(1, min(10 ** a["length"], 60000))
        vb = rng.randrange(1, 10 ** min(b["length"], 6))
        A, B = Decimal(va).scaleb(-a["scale"]), Decimal(vb).scaleb(-b["scale"])
        for c in sorted(consts):
            prod = A * B * c
            frac = (prod * 100) % 1
            if frac == Decimal("0.5"):
                key = (va, vb)
                if key not in seen:
                    seen.add(key)
                    out.append({**baseline, a["name"]: _fmt(A, a["scale"]), b["name"]: _fmt(B, b["scale"]),
                                "_why": f"{A}*{B}*{c} = {prod} (exact half-cent)"})
                break
    # high-precision edges on decimal fields
    for f in nums:
        if f["scale"]:
            for tail in ("0.01", "0.05", "0.49", "0.50", "0.51", "0.99"):
                out.append({**baseline, f["name"]: tail, "_why": f"precision edge {tail}"})
    return out


def build_cases(prog: Program, seed: int, random_cases: int, hyp_examples: int) -> dict:
    gen = twin.generate_cases(prog, seed=seed, random_cases=random_cases)
    layout, doms = gen["layout"], gen["domains"]
    names = [f["name"] for rec in layout for f in rec["fields"]]
    seen = {c["stdin"] for c in gen["cases"]}
    cases = list(gen["cases"])

    def add(values, origin):
        values = {k: v for k, v in values.items() if k in names}
        stdin = twin.encode(layout, values)
        if stdin not in seen:
            seen.add(stdin)
            cases.append({"inputs": values, "origin": origin, "stdin": stdin})

    for v in hypothesis_cases(layout, doms, seed, hyp_examples):
        add(v, "hypothesis")
    for v in precision_cases(prog, layout, doms, seed):
        add(v, "precision")
    for i, c in enumerate(cases):
        c["id"] = f"H{i:04d}"
    return {"cases": cases, "layout": layout, "domains": doms, "seed": seed,
            "hypothesis_version": hypothesis.__version__, "hypothesis_examples": hyp_examples,
            "case_set_sha256": service.sha(json.dumps([c["stdin"] for c in cases]))}


# ---- classification ---------------------------------------------------------------------------
def classify(o: dict, c: dict) -> str:
    if o.get("timed_out"):
        return "original-timeout"
    if o["exit_code"] != 0:
        return "original-error"
    if c.get("timed_out"):
        return "timeout"
    if (c.get("stderr") or "").startswith("RUNTIME-ERROR"):
        return "unsupported-semantics"
    if c["exit_code"] != 0:
        return "execution-error"
    return "match" if o["stdout"] == c["stdout"] else "behavioral-mismatch"


# ---- rule attribution via the independent COBOL interpreter (concrete run) ----------------------
def cobol_trace(prog: Program, stdin: str) -> list | None:
    recs = [Str.lit(line) for line in stdin.split("\n")[:-1]]

    def no_decide(c):
        raise Unsupported("symbolic branch in concrete trace")
    ctx = Ctx(no_decide, recs)
    try:
        try:
            CobolSym(prog).run(ctx)
        except Stop:
            pass
    except (Unsupported, UnsupportedSyntax, Exception):  # trace is best-effort evidence only
        return None
    return [[tag[1], bool(b)] for tag, b in ctx.events]


def affected_rules(rules: list[dict], trace: list | None, inputs: dict) -> list[dict]:
    if trace is None:
        return []
    executed = {line: b for line, b in trace}
    out = []
    for r in rules:
        line = r["evidence"]["start_line"]
        if r["kind"] in ("decision", "default", "loop") and line in executed:
            on_boundary = any(str(inputs.get(b["field"])) in (str(b["value"]), _norm(b["value"]))
                              for b in r["boundaries"] if b.get("kind") != "literal")
            out.append({"rule_id": r["rule_id"], "condition": r["condition"] or r["formula"],
                        "taken": executed[line], "on_boundary": on_boundary,
                        "evidence": {k: r["evidence"][k] for k in ("file", "start_line", "end_line")}})
    out.sort(key=lambda x: (not x["on_boundary"], x["rule_id"]))
    return out


def _norm(v):
    try:
        return str(Decimal(str(v)).normalize())
    except Exception:
        return str(v)


def source_mapping(pid: str, fid: int, candidate: str, code: str, rules_hit: list[dict], rules: list[dict]) -> list:
    out = []
    by_id = {r["rule_id"]: r for r in rules}
    mapping = None
    if candidate.startswith("generated:") or candidate == "generated":
        target = candidate.partition(":")[2] or "python"
        a = service.latest_artifact(pid, "mapping", fid)
        rows = [m for m in service.db.q("SELECT content, meta FROM artifacts WHERE project_id = ? AND kind = 'mapping'"
                                        " AND file_id = ? ORDER BY id DESC", (pid, fid))
                if json.loads(m["meta"]).get("target") == target]
        mapping = json.loads(rows[0]["content"]) if rows else None
        _ = a
    lines = code.splitlines()
    for h in rules_hit[:5]:
        r = by_id[h["rule_id"]]
        s, e = r["evidence"]["start_line"], r["evidence"]["end_line"]
        if mapping:
            spans = [m.get("target") or m.get("python") for m in mapping if m["cobol"][0] <= s <= m["cobol"][1]
                     and m["kind"] not in ("PARAGRAPH", "DATA")]
            spans = sorted(spans, key=lambda x: x[1] - x[0])[:1]
            out.append({"rule_id": h["rule_id"], "method": "translator-mapping", "candidate_lines": spans})
        else:
            lits = {str(b["value"]) for b in r["boundaries"] if b.get("kind") != "literal"}
            hits = [i + 1 for i, ln in enumerate(lines) if any(_has_number(ln, x) for x in lits)]
            out.append({"rule_id": h["rule_id"], "method": "literal-match (heuristic, uploaded candidate)",
                        "candidate_lines": [[i, i] for i in hits[:5]]})
    return out


def _has_number(line: str, lit: str) -> bool:
    import re
    return bool(re.search(rf"(?<![\w.]){re.escape(lit)}(?![\w.])", line))


# ---- minimisation ----------------------------------------------------------------------------
def _complexity(inputs: dict, domains: dict, switches: dict | None = None) -> tuple:
    """(significant numeric digits, optional calculation switches enabled) -- smaller is simpler."""
    cat = sum(1 for f, vals in (switches or {}).values() if inputs.get(f) in vals)
    sig = sum(len(str(inputs.get(n, "")).replace(".", "").strip("0")) for n, d in domains.items() if d["kind"] == "numeric")
    return (sig, cat)


def _simplifications(inputs: dict, domains: dict) -> list[dict]:
    out = []
    for n, d in domains.items():
        v = inputs.get(n)
        if d["kind"] == "categorical":
            for alt in d["values"]:
                if alt != v:
                    out.append({**inputs, n: alt})
        elif d["kind"] == "numeric":
            try:
                x = Decimal(v)
            except Exception:
                continue
            scale = len(v.partition(".")[2])
            for alt in {x.quantize(Decimal(1)), Decimal(10) ** max(0, len(str(int(x))) - 1), Decimal(1),
                        *[Decimal(b) for b in d["boundaries"]]}:
                if 0 <= alt and alt != x:
                    out.append({**inputs, n: _fmt(alt, scale)})
    return out


def minimise(pid, fid, candidate, layout, domains, start: dict, switches=None, max_rounds: int = 4) -> dict:
    cur = {"inputs": start["inputs"], "diffs": start["diffs"], "original": start["expected"],
           "candidate": start["actual"], "start_case": start["id"]}
    history = [{"inputs": cur["inputs"], "complexity": list(_complexity(cur["inputs"], domains, switches))}]
    for _ in range(max_rounds):
        cands = [c for c in _simplifications(cur["inputs"], domains)
                 if _complexity(c, domains, switches) < _complexity(cur["inputs"], domains, switches)]
        if not cands:
            break
        cases = [{"id": f"M{i:03d}", "stdin": twin.encode(layout, c)} for i, c in enumerate(cands)]
        orig, cand, _, _ = service._execute(pid, fid, candidate, cases)
        best = None
        for c, o, k in zip(cands, orig["cases"], cand["cases"]):
            if classify(o, k) == "behavioral-mismatch":
                if best is None or _complexity(c, domains, switches) < _complexity(best[0], domains, switches):
                    best = (c, o, k)
        if best is None:
            break
        cur = {"inputs": best[0], "original": best[1]["stdout"], "candidate": best[2]["stdout"],
               "diffs": twin.compare(best[1], best[2])["diffs"]}
        history.append({"inputs": best[0], "complexity": list(_complexity(best[0], domains, switches))})
    cur["rounds"] = len(history) - 1
    cur["history"] = history
    cur["stdin"] = twin.encode(layout, cur["inputs"])
    return cur


# ---- orchestration -------------------------------------------------------------------------------
def run_hunt(pid: str, fid: int, candidate: str, seed: int = 20261130, random_cases: int = 100,
             hypothesis_examples: int = 200, minimize: bool = True) -> dict:
    f, prog = service._cobol(pid, fid)
    gen = build_cases(prog, seed, random_cases, hypothesis_examples)
    orig, cand, label, ev = service._execute(pid, fid, candidate, gen["cases"])
    _, code, _ = service._candidate(pid, fid, candidate)
    by_o = {r["id"]: r for r in orig["cases"]}
    by_c = {r["id"]: r for r in cand["cases"]}
    rules = extract_rules(prog, f["text"], f["path"])
    counts = {k: 0 for k in OUTCOMES}
    findings, results = [], []
    for case in gen["cases"]:
        o, c = by_o[case["id"]], by_c[case["id"]]
        outcome = classify(o, c)
        counts[outcome] += 1
        row = {"id": case["id"], "origin": case["origin"], "inputs": case["inputs"], "stdin": case["stdin"],
               "outcome": outcome}
        if outcome != "match":
            trace = cobol_trace(prog, case["stdin"])
            row.update(expected=o["stdout"], actual=c["stdout"], candidate_stderr=(c.get("stderr") or "")[:500],
                       original_exit=o["exit_code"], candidate_exit=c["exit_code"],
                       diffs=twin.compare(o, c)["diffs"], rules=affected_rules(rules, trace, case["inputs"]))
            findings.append(row)
        results.append({"id": row["id"], "origin": row["origin"], "outcome": outcome, "stdin": case["stdin"]})
    mism = [x for x in findings if x["outcome"] == "behavioral-mismatch"]
    head = twin.headline([{**m, "original": {"stdout": m["expected"]}} for m in mism], gen["domains"],
                         twin.calc_switches(prog, rules)) if mism else None
    minimal = None
    if head and minimize:
        minimal = minimise(pid, fid, candidate, gen["layout"], gen["domains"], head, twin.calc_switches(prog, rules))
        trace = cobol_trace(prog, minimal["stdin"])
        minimal["rules"] = affected_rules(rules, trace, minimal["inputs"])
        minimal["source_mapping"] = source_mapping(pid, fid, candidate, code, minimal["rules"], rules)
    summary = {"cases": len(results), "outcomes": counts, "seed": seed, "candidate": label, "target": ev["target"],
               "origins": {o: sum(1 for c in gen["cases"] if c["origin"].split(":")[0] == o)
                           for o in sorted({c["origin"].split(":")[0] for c in gen["cases"]})},
               "hypothesis_version": gen["hypothesis_version"], "case_set_sha256": gen["case_set_sha256"],
               "hunt_version": HUNT_VERSION,
               "verdict": "MISMATCH-DETECTED" if counts["behavioral-mismatch"] else
                          ("ERRORS-DETECTED" if any(counts[k] for k in OUTCOMES[2:]) else "NO-MISMATCH-ON-TESTED-INPUTS"),
               "minimal_counterexample": minimal and {k: minimal[k] for k in ("inputs", "diffs", "stdin", "rounds")
                                                      if k in minimal}}
    out = {"summary": summary, "findings": findings[:500], "results": results, "minimal": minimal,
           "evidence": ev, "layout": gen["layout"], "domains": gen["domains"]}
    out["run_id"] = service._save_run(pid, "hunt", fid, label, seed, summary, out, ev)
    return out
