"""Mutation testing of a candidate against the real verification oracle (GnuCOBOL outputs).

Mutants are disposable; the accepted candidate is never modified. Outcomes are reported separately:
killed (output/exit differs from the oracle), survived, invalid (does not compile/parse) and timed-out.
Mutation score = killed / (killed + survived). Invalid and timed-out mutants are excluded from the
denominator and never counted as detected business defects. Survivors may include equivalent mutants."""
from __future__ import annotations

import ast
import json
import random

from . import config, db, mutate, sandbox, service, twin

MUTATION_VERSION = "1"


def suite(prog, seed: int, size: int) -> list[dict]:
    """Verification test suite: all invalid-input cases + cases sitting on a decision boundary,
    then a seeded sample of the remaining boundary-product cases, capped at `size`."""
    gen = twin.generate_cases(prog, seed=seed, random_cases=0)
    bvals = {n: set(d.get("boundaries", [])) for n, d in gen["domains"].items()}
    first = [c for c in gen["cases"] if c["origin"].startswith("invalid")]
    on_b = [c for c in gen["cases"] if c not in first and any(
        str(c["inputs"][n]).rstrip("0").rstrip(".") in {b.rstrip("0").rstrip(".") if "." in b else b for b in bs}
        for n, bs in bvals.items() if bs)]
    rest = [c for c in gen["cases"] if c not in first and c not in on_b]
    rng = random.Random(seed)
    picked = first + on_b
    if len(picked) > size:
        picked = first + rng.sample(on_b, max(0, size - len(first)))
    else:
        picked += rng.sample(rest, min(len(rest), size - len(picked)))
    return [{"id": c["id"], "stdin": c["stdin"], "inputs": c["inputs"]} for c in picked]


def run(pid: str, fid: int, candidate: str, limit: int = 30, seed: int = 20261130, suite_size: int = 200) -> dict:
    f, prog = service._cobol(pid, fid)
    adapter, code, label = service._candidate(pid, fid, candidate)
    cases = suite(prog, seed, suite_size)
    from .adaptive import regression_cases  # validated distinguishing inputs found by adaptive investigation
    cases += regression_cases(pid, fid, f["sha256"])
    slim = [{"id": c["id"], "stdin": c["stdin"]} for c in cases]
    suite_sha = service.sha(json.dumps([c["stdin"] for c in slim]))
    oracle = sandbox.run_batch("cobol", f["text"], slim, trusted=bool(service.get_project(pid)["trusted"]))
    expected = {c["id"]: c for c in oracle["cases"]}
    region = mutate.business_region(code, adapter.id)
    all_muts = mutate.enumerate_mutations(code, adapter.id, region)
    chosen = mutate.select(all_muts, limit, seed)
    cfg = service.config_hash(adapter)
    results, todo = {}, []
    for m in chosen:
        mcode = mutate.apply(code, m)
        key = service.sha(f"{service.sha(code)}|{service.sha(mcode)}|{suite_sha}|{cfg}|{MUTATION_VERSION}")
        hit = db.q1("SELECT result FROM mutation_cache WHERE key = ?", (key,))
        if hit:
            results[m.id] = {**json.loads(hit["result"]), "cached": True}
            continue
        if adapter.id == "python":
            try:
                ast.parse(mcode)  # parse only; nothing executes on the host
            except SyntaxError as e:
                results[m.id] = {"status": "invalid", "reason": f"SyntaxError: {e.msg}"}
                _cache(key, results[m.id])
                continue
        todo.append((m, mcode, key))
    t_exec = None
    if todo:
        variants = [{"id": m.id, "code": mc, "main_class": adapter.entry_for(mc)} for m, mc, _ in todo]
        res = sandbox.run_variants(adapter.worker_kind, variants, slim, jvm_mode=service.jvm_mode(pid, fid, candidate))
        t_exec = res.get("host_wall_ms")
        by_id = {v["id"]: v for v in res["variants"]}
        for m, mc, key in todo:
            v = by_id[m.id]
            results[m.id] = _classify(v, expected)
            _cache(key, results[m.id])
    rows = []
    for m in chosen:
        r = results[m.id]
        rows.append({**m.to_dict(), **r})
    counts = {s: sum(1 for r in rows if r["status"] == s) for s in ("killed", "survived", "invalid", "timed-out")}
    denom = counts["killed"] + counts["survived"]
    summary = {"candidate": label, "target": adapter.id, "candidate_sha256": service.sha(code),
               "mutants_enumerated": len(all_muts), "mutants_selected": len(chosen), "limit": limit, "seed": seed,
               "operators": sorted({m.op for m in chosen}), "suite_cases": len(slim), "suite_sha256": suite_sha,
               "counts": counts, "denominator": denom,
               "mutation_score": round(counts["killed"] / denom, 4) if denom else None,
               "score_definition": "killed / (killed + survived); invalid and timed-out mutants excluded; "
                                   "survivors may include equivalent mutants (not detected automatically)",
               "region_lines": list(region), "exec_host_wall_ms": t_exec, "version": MUTATION_VERSION}
    out = {"summary": summary, "mutants": rows}
    with db.tx() as c:
        out["mutation_run_id"] = c.execute(
            "INSERT INTO mutation_runs (project_id, file_id, candidate, candidate_sha256, result, created_at)"
            " VALUES (?,?,?,?,?,?)", (pid, fid, label, summary["candidate_sha256"], db.dumps(out), db.now())).lastrowid
    return out


def _classify(v: dict, expected: dict) -> dict:
    comp = v.get("compile")
    if comp and comp["exit_code"] != 0:
        return {"status": "invalid", "reason": "compile error: " + comp["stderr"][:300]}
    killed_by, timeouts = None, 0
    for c in v["cases"]:
        o = expected[c["id"]]
        if c["timed_out"]:
            timeouts += 1
            continue
        if c["stdout"] != o["stdout"] or c["exit_code"] != o["exit_code"]:
            killed_by = killed_by or {"case": c["id"], "reason": "output differs" if c["exit_code"] == 0 else
                                      f"exit {c['exit_code']} (crash)"}
    if killed_by:
        return {"status": "killed", "killed_by": killed_by, "timeouts": timeouts}
    if timeouts:
        return {"status": "timed-out", "timeouts": timeouts}
    return {"status": "survived"}


def _cache(key, result):
    with db.tx() as c:
        c.execute("INSERT OR REPLACE INTO mutation_cache VALUES (?,?,?)", (key, db.dumps(result), db.now()))


def latest(pid, fid, candidate_sha):
    r = db.q1("SELECT * FROM mutation_runs WHERE project_id = ? AND file_id = ? AND candidate_sha256 = ? ORDER BY id DESC"
              " LIMIT 1", (pid, fid, candidate_sha))
    return r and {**json.loads(r["result"]), "mutation_run_id": r["id"]}


__all__ = ["run", "latest", "config"]
