"""Self-healing migration: localise a defect from counterexamples + source mappings, try at most two
minimal deterministic patches per defect (operator / constant), verify each with the failing cases,
the full differential regression suite and the symbolic check, and require explicit approval.
Original COBOL and uploaded candidates are never modified; repairs are new versioned candidates."""
from __future__ import annotations

import difflib
import json
import re

from . import ai, db, formal, hunt, mutate, service, twin

MAX_ATTEMPTS = 2


def _latest_hunt(pid, fid, label, code_sha):
    for r in db.q("SELECT id, result, candidate_sha256 FROM runs WHERE project_id = ? AND cobol_file_id = ? AND kind = 'hunt'"
                  " AND candidate = ? ORDER BY id DESC", (pid, fid, label)):
        if r["candidate_sha256"] == code_sha:
            return json.loads(r["result"]), r["id"]
    return None, None


def _rank(m: mutate.Mutation, rule: dict, code_lines: list[str]) -> tuple:
    """Prefer making the candidate's operator equal to the legacy rule's operator next to its literal."""
    cond = rule.get("condition") or ""
    ops = re.findall(r"(>=|<=|=|>|<)", cond)
    legacy_ops = {("==" if o == "=" else o) for o in ops}
    lits = {str(b["value"]) for b in rule.get("boundaries", []) if b.get("kind") != "literal"}
    line = code_lines[m.line - 1]
    near_literal = any(re.search(rf"{re.escape(m.original)}\s*{re.escape(l)}(?![\d.])", line) for l in lits)
    if m.op == "ROR":
        return (0 if (m.replacement in legacy_ops and near_literal) else 1 if near_literal else 3, m.line, m.col)
    if m.op == "CRP":
        return (2 if m.replacement in lits else 4, m.line, m.col)
    return (5, m.line, m.col)


def propose(pid: str, fid: int, candidate: str, seed: int = 20261130, regression_random: int = 100) -> dict:
    f, prog = service._cobol(pid, fid)
    adapter, code, label = service._candidate(pid, fid, candidate)
    code_sha = service.sha(code)
    h, hunt_id = _latest_hunt(pid, fid, label, code_sha)
    if h is None:
        h = hunt.run_hunt(pid, fid, candidate, seed=seed)
        hunt_id = h["run_id"]
    failing = [x for x in h["findings"] if x["outcome"] == "behavioral-mismatch"]
    if not failing:
        return {"status": "nothing-to-repair", "hunt_run_id": hunt_id, "attempts": []}
    minimal = h.get("minimal") or {}
    rules = minimal.get("rules") or failing[0].get("rules") or []
    defect = next((r for r in rules if r["on_boundary"]), rules[0] if rules else None)
    if defect is None:
        return {"status": "not-localised", "hunt_run_id": hunt_id, "attempts": []}
    full_rules = {r["rule_id"]: r for r in service.list_rules(pid, fid)}
    rule = full_rules[defect["rule_id"]]
    spans = next((m["candidate_lines"] for m in minimal.get("source_mapping", []) if m["rule_id"] == defect["rule_id"]), [])
    lines = sorted({ln for a, b in spans for ln in range(a, b + 1)})
    muts = [m for ln in lines for m in mutate.enumerate_mutations(code, adapter.id, (ln, ln)) if m.op in ("ROR", "CRP")]
    ranked = sorted({m.id: m for m in muts}.values(), key=lambda m: _rank(m, rule, code.splitlines()))
    sample = failing[:50]
    cases = [{"id": x["id"], "stdin": x["stdin"]} for x in sample]
    attempts = []
    for n, m in enumerate(ranked[:MAX_ATTEMPTS], 1):
        attempts.append(_attempt(pid, fid, adapter, (candidate, label), code, code_sha, m, n, "deterministic", cases, sample,
                                 seed, regression_random, defect))
        if attempts[-1]["status"] == "proposed":
            break
    if not any(a["status"] == "proposed" for a in attempts) and ai.enabled():
        try:
            s = ai.suggest_repair(code_sha, code, rule, minimal)
            m = mutate.Mutation("AI", s["line"], 0, code.splitlines()[s["line"] - 1], s["replacement"],
                                "Bedrock-suggested line replacement (unverified until tested)",
                                ((s["line"], 0, s["line"], len(code.splitlines()[s["line"] - 1]), s["replacement"]),))
            attempts.append(_attempt(pid, fid, adapter, (candidate, label), code, code_sha, m, len(attempts) + 1, "bedrock", cases,
                                     sample, seed, regression_random, defect))
        except ai.AIUnavailable as e:
            attempts.append({"status": "ai-failed", "reason": str(e)})
    return {"status": "proposed" if any(a.get("status") == "proposed" for a in attempts) else "no-repair-found",
            "defect": defect, "localised_lines": lines, "hunt_run_id": hunt_id, "attempts": attempts,
            "ai_fallback": "enabled" if ai.enabled() else "disabled (deterministic only)"}


def _attempt(pid, fid, adapter, base, code, code_sha, m, n, method, cases, sample, seed, regression_random, defect):
    base_spec, label = base
    new = mutate.apply(code, m)
    patch = "".join(difflib.unified_diff(code.splitlines(True), new.splitlines(True), f"a/{label}", f"b/repair-{n}"))
    with db.tx() as c:
        rid = c.execute("INSERT INTO repairs (project_id, file_id, base_candidate, base_sha256, target, attempt, method,"
                        " patch, code, code_sha256, status, evidence, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (pid, fid, base_spec, code_sha, adapter.id, n, method, patch, new, service.sha(new), "testing",
                         "{}", db.now())).lastrowid
    cand = f"repair:{rid}"
    ev = {"mutation": m.to_dict(), "defect_rule": defect["rule_id"]}
    try:
        res = adapter.execute(new, cases, jvm_mode=service.jvm_mode(pid, fid, base_spec))
        comp = res.get("compile")
        if comp and comp["exit_code"] != 0:
            ev["failing_cases"] = {"status": "compile-error", "stderr": comp["stderr"][:1000]}
            status = "failed"
        else:
            fixed = sum(1 for x, r in zip(sample, res["cases"]) if r["stdout"] == x["expected"] and r["exit_code"] == 0)
            ev["failing_cases"] = {"rerun": len(sample), "now_matching": fixed}
            status = "testing" if fixed == len(sample) else "failed"
        if status == "testing":
            d = service.run_differential(pid, fid, cand, seed, regression_random)
            ev["regression"] = {"run_id": d["run_id"], **{k: d["summary"][k] for k in ("cases", "mismatches", "verdict")}}
            status = "testing" if d["summary"]["mismatches"] == 0 else "failed"
        if status == "testing":
            v = formal.run_verification(pid, fid, cand)
            ev["symbolic"] = {"verification_id": v["verification_id"], "status": v["status"]}
            status = "proposed" if v["status"] in ("UNSAT", "UNSUPPORTED", "UNKNOWN") else "failed"
            if v["status"] != "UNSAT":
                ev["symbolic"]["note"] = "symbolic check did not prove equivalence; review required"
    except Exception as e:  # recorded, never silently accepted
        ev["error"] = f"{type(e).__name__}: {e}"
        status = "failed"
    with db.tx() as c:
        c.execute("UPDATE repairs SET status = ?, evidence = ? WHERE id = ?", (status, db.dumps(ev), rid))
    from . import history
    history.record_version(pid, fid, "patch", f"repair:{rid}", patch, {"status": status, "method": method})
    return {"repair_id": rid, "attempt": n, "method": method, "status": status, "patch": patch, "evidence": ev}


def get(pid: str, rid: int) -> dict:
    r = db.q1("SELECT * FROM repairs WHERE id = ? AND project_id = ?", (rid, pid))
    if not r:
        raise service.NotFound("repair not found")
    r["evidence"] = json.loads(r["evidence"])
    r["before"] = service._candidate(pid, r["file_id"], r["base_candidate"])[1]
    r["after"] = r["code"]
    r["approvals"] = db.q("SELECT * FROM approvals WHERE project_id = ? AND subject = ? ORDER BY id", (pid, f"repair:{rid}"))
    return r


def list_repairs(pid: str) -> list[dict]:
    rows = db.q("SELECT id, file_id, base_candidate, target, attempt, method, patch, status, evidence, code_sha256,"
                " created_at FROM repairs WHERE project_id = ? ORDER BY id DESC", (pid,))
    for r in rows:
        r["evidence"] = json.loads(r["evidence"])
    return rows


def decide(pid: str, rid: int, decision: str, approver: str, role: str, note: str) -> dict:
    if decision not in ("approve", "reject"):
        raise ValueError("decision must be approve or reject")
    if not approver.strip():
        raise ValueError("approver is required")
    r = get(pid, rid)
    if decision == "approve" and r["status"] != "proposed":
        raise ValueError(f"only proposed repairs can be approved (status {r['status']})")
    with db.tx() as c:
        aid = c.execute("INSERT INTO approvals (project_id, subject, subject_sha256, decision, approver, role, note,"
                        " created_at) VALUES (?,?,?,?,?,?,?,?)",
                        (pid, f"repair:{rid}", r["code_sha256"], decision, approver[:120], role[:60], note[:2000],
                         db.now())).lastrowid
        c.execute("UPDATE repairs SET status = ? WHERE id = ?", ("accepted" if decision == "approve" else "rejected", rid))
        if decision == "approve":
            c.execute("INSERT OR REPLACE INTO accepted_candidates VALUES (?,?,?,?,?,?,?)",
                      (pid, r["file_id"], r["target"], f"repair:{rid}", r["code_sha256"], aid, db.now()))
    from . import history
    history.audit(pid, f"repair.{decision}", f"repair:{rid}", approver, {"role": role, "sha256": r["code_sha256"]})
    return get(pid, rid)


__all__ = ["propose", "decide", "get", "list_repairs", "twin"]
