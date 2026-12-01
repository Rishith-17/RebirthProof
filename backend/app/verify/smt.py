"""Bounded symbolic equivalence check: original COBOL vs actual candidate source (Z3).

Verdicts: SAT (counterexample exists; validated by real execution), UNSAT (no differing output
within the declared domain and assumptions), UNKNOWN (solver inconclusive / limits), UNSUPPORTED
(semantics on some feasible input cannot be modelled faithfully). Never a whole-program proof.
"""
from __future__ import annotations

import hashlib
import time

import z3

from .. import twin
from ..cobol.parser import Program
from .cobol_sym import CobolSym
from .py_sym import PySym
from . import sym
from .sym import Str, explore, ite, lines_of, outputs_differ

ENGINE_VERSION = "1.0.0"
ASSUMPTIONS = [
    "Input = one fixed-width record per ACCEPT, exactly as encoded by the Digital Twin (padded, newline-terminated).",
    "Numeric input fields contain digit characters only; invalid numeric text is covered by concrete tests, not here.",
    "Categorical fields range over their 88-level/literal values plus one invalid marker; free text fields over printable ASCII.",
    "Observable output = exact stdout characters and line count; exit status assumed 0 on all modelled paths.",
    "Non-negative stores, no high-order truncation, no division/exponentiation/loops: checked as side conditions; "
    "any feasible violation yields UNSUPPORTED.",
    "Generated candidates are modelled through the embedded runtime API only if the runtime is byte-identical to the "
    "audited runtime; hand-written candidates are interpreted directly from source.",
]


def sha(t: str) -> str:
    return hashlib.sha256(t.encode("utf-8")).hexdigest()


def build_domain(prog: Program):
    lay = twin.input_layout(prog)
    if not lay:
        raise ValueError("program reads no input")
    doms = twin.field_domains(prog, lay)
    cons, recs, fields, desc, vb = [], [], [], [], {}
    for r_i, rec in enumerate(lay):
        chars = []
        for f in rec["fields"]:
            d, name, n = doms[f["name"]], f["name"], f["length"]
            if d["kind"] == "numeric":
                vs = [z3.Int(f"{name}#{j}") for j in range(n)]
                cons += [z3.And(v >= 48, v <= 57) for v in vs]
                vb.update({str(v): (48, 57) for v in vs})
                chars += vs
                fields.append(("numeric", name, vs, f))
                desc.append({"field": name, "kind": "numeric", "pic": f["pic"],
                             "range": f"0..{(10 ** n - 1) / 10 ** f['scale']:.{f['scale']}f} (digits only)"})
            elif d["kind"] == "categorical":
                values = d["values"] + d["invalid"]
                sel = z3.Int(f"{name}#sel")
                cons.append(z3.And(sel >= 0, sel < len(values)))
                vb[str(sel)] = (0, len(values) - 1)
                for j in range(n):
                    e = ord(values[-1].ljust(n)[j])
                    for k in range(len(values) - 2, -1, -1):
                        e = ite(sel == k, ord(values[k].ljust(n)[j]), e)
                    chars.append(z3.simplify(e) if isinstance(e, z3.ExprRef) else e)
                fields.append(("categorical", name, sel, values))
                desc.append({"field": name, "kind": "categorical", "values": values,
                             "note": f"{d['invalid'][0]!r} = invalid marker"})
            else:
                vs = [z3.Int(f"{name}#{j}") for j in range(n)]
                cons += [z3.And(v >= 32, v <= 126) for v in vs]
                vb.update({str(v): (32, 126) for v in vs})
                chars += vs
                fields.append(("free", name, vs, f))
                desc.append({"field": name, "kind": "free-text", "range": "printable ASCII"})
        recs.append(chars)
    return cons, (lambda: [Str(r) for r in recs]), fields, desc, lay, vb


def concrete_input(model, fields, lay):
    inputs, by_name = {}, {}
    for kind, name, v, extra in fields:
        if kind == "categorical":
            inputs[name] = extra[model.eval(v, model_completion=True).as_long()]
        else:
            txt = "".join(chr(model.eval(c, model_completion=True).as_long()) for c in v)
            by_name[name] = txt
            inputs[name] = txt
    recs = []
    for rec in lay:
        recs.append("".join(inputs[f["name"]].ljust(f["length"])[: f["length"]] for f in rec["fields"]))
    pretty = {}
    for kind, name, v, extra in fields:
        if kind == "numeric":
            s, sc = by_name[name], extra["scale"]
            pretty[name] = str(int(s)) if not sc else f"{int(s[:-sc] or '0')}.{s[-sc:]}"
        else:
            pretty[name] = inputs[name]
    return pretty, "\n".join(recs) + "\n"


def _render(model, out):
    text = []
    for c in out:
        text.append(chr(model.eval(c, model_completion=True).as_long()) if isinstance(c, z3.ExprRef) else chr(c))
    return "".join(text)


def candidate_front_end(target: str, code: str):
    if target == "python":
        return PySym(code)
    if target == "java":
        from .java_sym import JavaSym
        return JavaSym(code)
    raise ValueError(f"no symbolic front-end for {target}")


def verify(prog: Program, source: str, target: str, code: str, timeout_ms: int = 20000,
           max_paths: int = 400) -> dict:
    t0 = time.perf_counter()
    cons, make_records, fields, desc, lay, vb = build_domain(prog)
    pure = sym.reset_purifier(vb)
    base = {"engine_version": ENGINE_VERSION, "solver": f"z3 {z3.get_version_string()}", "timeout_ms": timeout_ms,
            "max_paths": max_paths, "domain": desc, "assumptions": ASSUMPTIONS, "target": target,
            "source_sha256": sha(source), "candidate_sha256": sha(code),
            "outputs_checked": "all stdout lines, exact characters, and number of lines",
            "scope": "bounded symbolic check of the declared domain only; not a whole-program correctness proof"}
    try:
        front = candidate_front_end(target, code)
    except SyntaxError as e:
        return {**base, "status": "UNSUPPORTED", "unsupported": [{"reason": f"candidate does not parse: {e}"}]}
    a = explore(CobolSym(prog).run, cons, max_paths, timeout_ms, make_records)
    b = explore(front.run, cons, max_paths, timeout_ms, make_records)
    lin = z3.Solver()  # products abstracted by interval bounds: UNSAT here is sound
    lin.set("timeout", timeout_ms)
    lin.add(*cons, *pure.bounds)
    solver = z3.Solver()  # exact: product definitions included
    solver.set("timeout", timeout_ms)
    solver.add(*cons, *pure.defs, *pure.bounds)

    def check(*extra):
        lin.push(); lin.add(*extra); r = lin.check(); lin.pop()
        if r == z3.unsat:
            return r, None
        solver.push(); solver.add(*extra); r = solver.check()
        m = solver.model() if r == z3.sat else None
        solver.pop()
        return r, m
    unsupported = [{"side": "original", **{k: u[k] for k in ("reason", "where")}} for u in a.unsupported] + \
                  [{"side": "candidate", **{k: u[k] for k in ("reason", "where")}} for u in b.unsupported]
    unknown = a.unknown_checks + b.unknown_checks
    if a.truncated or b.truncated:
        unsupported.append({"side": "both", "reason": f"path limit {max_paths} reached"})
    # faithfulness side conditions
    for side, ex in (("original", a), ("candidate", b)):
        for p in ex.paths:
            if not p.side:
                continue
            r, m = check(*p.pc, z3.Or(*[z3.Not(c) for c, _ in p.side]))
            if r == z3.sat:
                bad = sorted({why for c, why in p.side if z3.is_false(m.eval(c, model_completion=True))})
                unsupported += [{"side": side, "reason": why, "where": "side condition"} for why in bad]
            elif r == z3.unknown:
                unknown += 1
    # counterexample search over feasible path pairs. Pairs whose output difference is provable in
    # linear arithmetic (e.g. a differing constant discount rate) are tried first and are cheap.
    def nonlinear(path):
        return any("prod#" in x.sexpr() for x in path.pc if isinstance(x, z3.ExprRef))
    nl = {id(p): nonlinear(p) for p in a.paths + b.paths}
    candidates = []
    for pa in a.paths:
        for pb in b.paths:
            diff = outputs_differ(pa.out, pb.out)
            if diff is False:
                continue
            # structurally different outputs (diff is True) only need joint path feasibility: try first
            candidates.append(((diff is not True) * 10 + nl[id(pa)] + nl[id(pb)], pa, pb, diff))
    sat_pair, pairs, budget = None, 0, time.perf_counter() + timeout_ms / 1000 * 6
    for _, pa, pb, diff in sorted(candidates, key=lambda t: t[0]):
        if time.perf_counter() > budget:
            unsupported.append({"side": "both", "reason": "counterexample search time budget exhausted"})
            break
        pairs += 1
        r, m = check(*pa.pc, *pb.pc, *([] if diff is True else [diff]))
        if r == z3.sat:
            sat_pair = (pa, pb, m, diff)
            break
        if r == z3.unknown:
            unknown += 1
    res = {**base, "paths": {"original": len(a.paths), "candidate": len(b.paths)}, "pairs_checked": pairs,
           "unsupported": _dedupe(unsupported), "unknown_checks": unknown,
           "duration_ms": round((time.perf_counter() - t0) * 1000, 1)}
    if sat_pair:
        pa, pb, m, diff = sat_pair
        pretty, stdin = concrete_input(m, fields, lay)
        res.update(status="SAT", counterexample={
            "inputs": pretty, "stdin": stdin,
            "predicted_original": _render(m, pa.out), "predicted_candidate": _render(m, pb.out),
            "formula": {"original_path": _sexpr(pa.pc), "candidate_path": _sexpr(pb.pc),
                        "difference": _sexpr([diff]) if diff is not True else "line structure differs"}})
    elif res["unsupported"]:
        res["status"] = "UNSUPPORTED"
    elif unknown:
        res["status"] = "UNKNOWN"
    else:
        res["status"] = "UNSAT"
    res["path_events"] = {"original": [[list(t), bool(v)] for t, v in pa_events(a)]}
    res["lemmas"] = {"formatting_canonicalisation": sym.lemma_report(),
                     "note": "a picture/format is replaced by the canonical right-aligned form only if Z3 proved "
                             "them equal for every value in the field range (bit-vector encoding)"}
    res["_explorations"] = (a, b)
    return res


def pa_events(ex):
    seen = []
    for p in ex.paths:
        for tag, b in p.events:
            if (tag, b) not in seen:
                seen.append((tag, b))
    return seen


def _sexpr(exprs, limit=1200):
    s = " AND ".join(e.sexpr() if isinstance(e, z3.ExprRef) else str(e) for e in exprs)
    return s if len(s) <= limit else s[:limit] + f" ...[{len(s) - limit} more chars]"


def _dedupe(items):
    seen, out = set(), []
    for i in items:
        k = (i.get("side"), i.get("reason"), i.get("where"))
        if k not in seen:
            seen.add(k)
            out.append(i)
    return out


def validate(res: dict, cobol_source: str, adapter, code: str, trusted=False) -> dict:
    """Re-execute a SAT counterexample with real GnuCOBOL and the real candidate."""
    from .. import sandbox
    ce = res["counterexample"]
    case = [{"id": "SMT", "stdin": ce["stdin"]}]
    o = sandbox.run_batch("cobol", cobol_source, case, trusted=trusted)["cases"][0]
    c = adapter.execute(code, case, trusted=trusted)["cases"][0]
    ce["validation"] = {
        "original_stdout": o["stdout"], "candidate_stdout": c["stdout"],
        "original_exit": o["exit_code"], "candidate_exit": c["exit_code"],
        "confirmed": o["stdout"] != c["stdout"] or o["exit_code"] != c["exit_code"],
        "prediction_matches_execution": o["stdout"] == ce["predicted_original"] and c["stdout"] == ce["predicted_candidate"],
        "diffs": twin.compare(o, c)["diffs"]}
    if not ce["validation"]["confirmed"]:
        res["status"] = "UNKNOWN"
        res.setdefault("unsupported", []).append({"side": "both", "reason": "SAT model not confirmed by execution"})
    return res


__all__ = ["verify", "validate", "lines_of"]
