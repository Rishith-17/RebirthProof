"""Adaptive Test Intelligence: bounded investigation of surviving mutants.

For each survivor (at most `limit`):
 1. boundary probe   - inputs at c-1u, c, c+1u for every numeric constant on the mutated line, crossed with the
                       categorical values, executed against real GnuCOBOL and the mutant (one batched container each);
 2. symbolic search  - bounded Z3 comparison of the ORIGINAL COBOL with the MUTANT source (independent front-ends);
                       a SAT model is re-executed for confirmation.
Classification:
  detected-by-new-test     a validated distinguishing input exists (added to the project's regression cases only if the
                           un-mutated candidate matches GnuCOBOL on it)
  equivalent-within-model  symbolic UNSAT: no differing output exists within the declared domain
  unresolved               neither a distinguishing input nor an UNSAT result (UNSUPPORTED/UNKNOWN/limits)
The mutation score is never forced; killed/survived counts of the original run are left untouched."""
from __future__ import annotations

import itertools
import json
import re
from decimal import Decimal

from . import db, mutate, mutation, sandbox, service, twin
from .verify import smt

ADAPTIVE_VERSION = "1"
SCHEMA = """CREATE TABLE IF NOT EXISTS adaptive_cases (
  id INTEGER PRIMARY KEY AUTOINCREMENT, project_id TEXT NOT NULL, file_id INTEGER NOT NULL, stdin TEXT NOT NULL,
  inputs TEXT NOT NULL, reason TEXT NOT NULL, source_sha256 TEXT NOT NULL, created_at REAL NOT NULL,
  UNIQUE(project_id, file_id, stdin));"""


def _ensure():
    with db.tx() as c:
        c.executescript(SCHEMA)


def regression_cases(pid: str, fid: int, source_sha: str) -> list[dict]:
    _ensure()
    return [{"id": f"A{r['id']:04d}", "stdin": r["stdin"], "inputs": json.loads(r["inputs"]), "origin": "adaptive"}
            for r in db.q("SELECT * FROM adaptive_cases WHERE project_id = ? AND file_id = ? AND source_sha256 = ?",
                          (pid, fid, source_sha))]


def _probe_inputs(prog, line_text: str, limit: int = 120) -> list[dict]:
    lay = twin.input_layout(prog)
    doms = twin.field_domains(prog, lay)
    consts = {Decimal(x) for x in re.findall(r"(?<![\w.])(\d+(?:\.\d+)?)(?![\w])", line_text)}
    consts |= {Decimal(x) for x in re.findall(r"[\"'](\d+(?:\.\d+)?)[\"']", line_text)}
    nums = [n for n, d in doms.items() if d["kind"] == "numeric"]
    cats = [n for n, d in doms.items() if d["kind"] == "categorical"]
    flds = {f["name"]: f for rec in lay for f in rec["fields"]}
    out = []
    base = {n: d["baseline"] for n, d in doms.items()}
    cat_combos = list(itertools.product(*[doms[c]["values"] for c in cats])) or [()]
    for n in nums:
        f = flds[n]
        unit = Decimal(1).scaleb(-f["scale"])
        mx = Decimal(10) ** f["int_digits"] - unit
        for c in sorted(consts):
            for v in (c - unit, c, c + unit):
                if 0 <= v <= mx:
                    for combo in cat_combos:
                        out.append({**base, **dict(zip(cats, combo)), n: twin._fmt(v, f["scale"])})
        # derived probe: if another numeric field multiplies this one, hit the constant as a product
        for m in nums:
            if m == n:
                continue
            g = flds[m]
            for c in sorted(consts):
                for qty in (Decimal(1), Decimal(10), Decimal(100)):
                    v = (c / qty).quantize(Decimal(1).scaleb(-f["scale"]))
                    if 0 < v <= mx and qty <= Decimal(10) ** g["int_digits"] - 1:
                        for combo in cat_combos:
                            out.append({**base, **dict(zip(cats, combo)), n: twin._fmt(v, f["scale"]),
                                        m: twin._fmt(qty, g["scale"])})
    seen, uniq = set(), []
    for x in out:
        k = json.dumps(x, sort_keys=True)
        if k not in seen:
            seen.add(k)
            uniq.append(x)
    return uniq[:limit]


def investigate(pid: str, fid: int, candidate: str, mutation_run_id: int | None = None, limit: int = 6,
                symbolic_timeout_ms: int = 20000) -> dict:
    _ensure()
    f, prog = service._cobol(pid, fid)
    adapter, code, label = service._candidate(pid, fid, candidate)
    csha = service.sha(code)
    run = (db.q1("SELECT * FROM mutation_runs WHERE id = ? AND project_id = ?", (mutation_run_id, pid)) if mutation_run_id
           else db.q1("SELECT * FROM mutation_runs WHERE project_id = ? AND file_id = ? AND candidate_sha256 = ? "
                      "ORDER BY id DESC LIMIT 1", (pid, fid, csha)))
    if not run:
        raise ValueError("run mutation testing for this candidate first")
    res = json.loads(run["result"])
    survivors = [m for m in res["mutants"] if m["status"] == "survived"][:limit]
    all_muts = {m.id: m for m in mutate.enumerate_mutations(code, adapter.id, mutate.business_region(code, adapter.id))}
    lay = twin.input_layout(prog)
    trusted = bool(service.get_project(pid)["trusted"])
    mode = service.jvm_mode(pid, fid, candidate)
    report = []
    for s in survivors:
        m = all_muts.get(s["id"])
        if m is None:
            report.append({**s, "classification": "unresolved", "reason": "mutant no longer reproducible from candidate"})
            continue
        mcode = mutate.apply(code, m)
        line_text = code.splitlines()[m.line - 1]
        entry = {"id": m.id, "op": m.op, "line": m.line, "description": m.description, "mutated_line": line_text.strip()}
        probes = _probe_inputs(prog, line_text)
        cases = [{"id": f"P{i:03d}", "stdin": twin.encode(lay, p)} for i, p in enumerate(probes)]
        found = None
        if cases:
            o = sandbox.run_batch("cobol", f["text"], cases, trusted=trusted)["cases"]
            v = sandbox.run_variants(adapter.worker_kind, [{"id": "mut", "code": mcode, "main_class": adapter.entry_for(mcode)},
                                                           {"id": "cand", "code": code, "main_class": adapter.entry_for(code)}],
                                     cases, jvm_mode=mode)
            by = {x["id"]: {c["id"]: c for c in x["cases"]} for x in v["variants"]}
            for case, p, oc in zip(cases, probes, o):
                mc, cc = by["mut"][case["id"]], by["cand"][case["id"]]
                if (mc["stdout"], mc["exit_code"]) != (oc["stdout"], oc["exit_code"]):
                    found = {"method": "boundary-probe", "inputs": p, "stdin": case["stdin"],
                             "original_stdout": oc["stdout"], "mutant_stdout": mc["stdout"],
                             "candidate_matches_original": (cc["stdout"], cc["exit_code"]) == (oc["stdout"], oc["exit_code"]),
                             "diffs": twin.compare(oc, mc)["diffs"]}
                    break
        entry["boundary_probe"] = {"inputs_tried": len(cases), "found": bool(found)}
        sym = None
        if not found:
            r = smt.verify(prog, f["text"], adapter.id, mcode, timeout_ms=symbolic_timeout_ms)
            r.pop("_explorations", None)
            sym = {"status": r["status"], "paths": r.get("paths"), "unsupported": r.get("unsupported", [])[:3],
                   "duration_ms": r.get("duration_ms")}
            if r["status"] == "SAT":
                ce = r["counterexample"]
                one = [{"id": "S", "stdin": ce["stdin"]}]
                oc = sandbox.run_batch("cobol", f["text"], one, trusted=trusted)["cases"][0]
                v = sandbox.run_variants(adapter.worker_kind, [{"id": "mut", "code": mcode, "main_class": adapter.entry_for(mcode)},
                                                               {"id": "cand", "code": code, "main_class": adapter.entry_for(code)}],
                                         one, jvm_mode=mode)
                by = {x["id"]: x["cases"][0] for x in v["variants"]}
                if (by["mut"]["stdout"], by["mut"]["exit_code"]) != (oc["stdout"], oc["exit_code"]):
                    found = {"method": "symbolic (Z3 SAT, confirmed by execution)", "inputs": ce["inputs"],
                             "stdin": ce["stdin"], "original_stdout": oc["stdout"], "mutant_stdout": by["mut"]["stdout"],
                             "candidate_matches_original": (by["cand"]["stdout"], by["cand"]["exit_code"]) ==
                                                           (oc["stdout"], oc["exit_code"]),
                             "diffs": twin.compare(oc, by["mut"])["diffs"]}
                else:
                    sym["note"] = "SAT model not confirmed by execution"
        entry["symbolic"] = sym
        if found:
            entry["classification"] = "detected-by-new-test"
            entry["distinguishing_input"] = found
            if found["candidate_matches_original"]:
                with db.tx() as c:
                    c.execute("INSERT OR IGNORE INTO adaptive_cases (project_id, file_id, stdin, inputs, reason,"
                              " source_sha256, created_at) VALUES (?,?,?,?,?,?,?)",
                              (pid, fid, found["stdin"], json.dumps(found["inputs"]),
                               f"kills surviving mutant {m.id} ({m.description} at {label}:{m.line})", f["sha256"], db.now()))
                entry["added_to_regression"] = True
            else:
                entry["added_to_regression"] = False
                entry["note"] = "candidate itself differs from GnuCOBOL on this input: report as a defect, not a test"
        elif sym and sym["status"] == "UNSAT":
            entry["classification"] = "equivalent-within-model"
            entry["note"] = "no differing output exists within the declared symbolic domain"
        else:
            entry["classification"] = "unresolved"
        report.append(entry)
    counts = {}
    for e in report:
        counts[e["classification"]] = counts.get(e["classification"], 0) + 1
    out = {"version": ADAPTIVE_VERSION, "candidate": label, "candidate_sha256": csha, "mutation_run_id": run["id"],
           "survivors_investigated": len(report), "counts": counts, "mutants": report,
           "regression_cases": len(regression_cases(pid, fid, f["sha256"])),
           "note": "Original mutation counts are not rewritten; rerun mutation testing to use the new regression cases."}
    service.save_artifact(pid, fid, "adaptive", "adaptive.json", json.dumps(out),
                          {"source_sha256": f["sha256"], "candidate_sha256": csha})
    return out


def latest(pid: str, fid: int) -> dict | None:
    a = service.latest_artifact(pid, "adaptive", fid)
    return json.loads(a["content"]) if a else None


__all__ = ["investigate", "regression_cases", "mutation"]
