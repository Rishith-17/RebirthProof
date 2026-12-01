"""Modernization Planner: evidence-based keep / replace / repair / review / retire recommendations.

Inputs are existing evidence only: Legacy Autopsy support status, latest differential/hunt and symbolic results
per target, Ghost Rule states, policy classifications, security findings, rule criticality, dependency graph and
the deterministic target recommendation. No cost or time savings are estimated."""
from __future__ import annotations

import json

from . import db, depgraph, enterprise, formal, security, service
from .targets.recommend import recommend

PLANNER_VERSION = "1"
ASSUMPTIONS = [
    "Recommendations use only evidence already recorded in this project; missing evidence lowers confidence and "
    "is listed, it is never assumed to be positive.",
    "A target is 'verified' only by a current (non-stale) differential run with zero mismatches; symbolic UNSAT "
    "strengthens it within its declared domain only.",
    "Paragraph migration order follows the PERFORM call graph (callees first); fall-through order is preserved.",
    "No effort, cost or savings estimates are produced.",
]


def _latest_runs(pid, fid):
    best = {}
    for r in service.list_runs(pid):
        if r["cobol_file_id"] != fid or r["kind"] not in ("differential", "hunt") or not r.get("target"):
            continue
        key = (r["target"], r["candidate"])
        best.setdefault(key, r)
    return best


def _candidate_status(pid, fid):
    out = []
    for (target, cand), r in _latest_runs(pid, fid).items():
        s = r["summary"]
        mism = s.get("mismatches", (s.get("outcomes") or {}).get("behavioral-mismatch", 0))
        errs = sum((s.get("outcomes") or {}).get(k, 0) for k in ("execution-error", "timeout", "unsupported-semantics"))
        v = db.q1("SELECT status FROM verifications WHERE project_id = ? AND file_id = ? AND candidate = ? AND "
                  "candidate_sha256 = ? ORDER BY id DESC LIMIT 1", (pid, fid, cand, r["candidate_sha256"]))
        out.append({"target": target, "candidate": cand, "run_id": r["id"], "kind": r["kind"], "cases": s.get("cases"),
                    "mismatches": mism, "errors": errs, "stale": r["stale"], "stale_reasons": r["stale_reasons"],
                    "symbolic": v and v["status"]})
    return out


def plan(pid: str, fid: int, team_languages: list[str] | None = None, platform: str = "any",
         priorities: list[str] | None = None) -> dict:
    f, prog, rules, g = enterprise.graph_for(pid, fid)
    autopsy = next((p for p in json.loads(service.latest_artifact(pid, "autopsy")["content"])["programs"]
                    if p["file_id"] == fid), {})
    langs = {}
    for x in service.get_project(pid)["files"]:
        langs[x["language"]] = langs.get(x["language"], 0) + 1
    target_rec = recommend(team_languages or [], platform, priorities or [], langs)
    cands = _candidate_status(pid, fid)
    sec = security.latest(pid)
    sec_here = [x for x in (sec or {}).get("findings", []) if x["file"] == f["path"] and x["status"] == "confirmed"]
    ver = formal.latest(pid, fid)
    pol = db.q1("SELECT result FROM policy_runs WHERE project_id = ? AND file_id = ? ORDER BY id DESC LIMIT 1", (pid, fid))
    policy_issues = []
    if pol:
        for c in json.loads(pol["result"])["candidates"]:
            policy_issues += [{"candidate": c["candidate"], **{k: x[k] for k in ("assertion", "classification")}}
                              for x in c["findings"] if x["classification"] not in ("compliant", "approved-intentional-change")]
    high = [r for r in rules if r["criticality"] == "high"]
    reasons, missing = [], []
    good = [c for c in cands if not c["stale"] and c["mismatches"] == 0 and c["errors"] == 0 and (c["cases"] or 0) > 0]
    bad = [c for c in cands if not c["stale"] and (c["mismatches"] or c["errors"])]
    if not autopsy.get("supported", False):
        action = "review"
        reasons.append(f"unsupported COBOL syntax blocks deterministic translation: {autopsy.get('first_blocker')}")
    elif sec_here:
        action = "review"
        reasons.append(f"{len(sec_here)} confirmed security finding(s) in the legacy source must be resolved first")
    elif any(p["classification"] == "inherited-legacy-defect" for p in policy_issues):
        action = "review"
        reasons.append("legacy behaviour violates approved policy (inherited defect): business decision needed "
                       "before replacing it 1:1")
    elif good:
        action = "replace"
        best = sorted(good, key=lambda c: (c["symbolic"] != "UNSAT", c["target"] != target_rec["recommended"]))[0]
        reasons.append(f"{best['candidate']} matched GnuCOBOL on {best['cases']} cases (run {best['run_id']})"
                       + (" and is UNSAT within the symbolic domain" if best["symbolic"] == "UNSAT" else ""))
    elif bad:
        action = "repair"
        reasons.append("; ".join(f"{c['candidate']}: {c['mismatches']} mismatches, {c['errors']} errors (run {c['run_id']})"
                                 for c in bad))
    else:
        action = "review"
        missing.append("no current differential verification for any target")
        reasons.append("insufficient evidence to recommend replacement")
    if not ver:
        missing.append("no symbolic verification")
    if sec is None:
        missing.append("no security scan")
    if not pol and any(x["path"].endswith(".json") for x in service.get_project(pid)["files"]):
        missing.append("approved policy present but not evaluated")
    # paragraph-level retire candidates: code that can never execute or influence an output
    retire = []
    never = (ver or {}).get("unreachable_outcomes", {}).get("never_taken", [])
    for x in never:
        r = next((r for r in rules if r["evidence"]["start_line"] == x["line"] and r["kind"] == "decision"), None)
        if r and x["outcome"] is True and r["actions"]:
            retire.append({"rule_id": r["rule_id"], "lines": [r["evidence"]["start_line"], r["evidence"]["end_line"]],
                           "why": "TRUE branch unreachable within the declared input domain (Z3); verify the domain "
                                  "matches production data before deleting",
                           "affects_outputs": depgraph.impact(g, f"rule:{r['rule_id']}")["downstream"]["outputs"]})
    unref = depgraph.unreferenced(g)
    confidence = "high" if action == "replace" and not missing else "medium" if not missing else "low"
    order = depgraph.migration_order(g)
    para_plan = []
    for name in order:
        n = f"para:{name}"
        pr = [r for r in rules if r["paragraph"] == name]
        para_plan.append({"paragraph": name, "rules": len(pr), "high_criticality": sum(r["criticality"] == "high" for r in pr),
                          "depends_on": sorted(v.split(":")[1] for _, v, d in g.out_edges(n, data=True) if d["kind"] == "PERFORMS"),
                          "writes": sorted(v.split(":")[1] for _, v, d in g.out_edges(n, data=True) if d["kind"] == "WRITES")})
    return {"planner_version": PLANNER_VERSION, "program": prog.program_id, "file": f["path"], "source_sha256": f["sha256"],
            "recommendation": {"action": action, "confidence": confidence, "reasons": reasons, "missing_evidence": missing},
            "target": {"recommended": target_rec["recommended"], "ranking": target_rec["ranking"]},
            "candidates": cands, "security": {"confirmed_in_file": len(sec_here), "scanned": sec is not None},
            "policy_issues": policy_issues, "high_criticality_rules": len(high),
            "retire_candidates": retire, "unreferenced": unref,
            "migration_order": para_plan, "assumptions": ASSUMPTIONS,
            "actions_legend": {"keep": "leave legacy as-is (not recommended automatically without an explicit decision)",
                               "replace": "switch to a verified candidate", "repair": "fix the candidate, then re-verify",
                               "review": "human or business decision required", "retire": "candidate dead code"}}


def portfolio(pid: str, **kw) -> dict:
    """Project-level ordering across programs: independent programs (no parsed cross-module edges); lower risk first."""
    rows = []
    for f in service.get_project(pid)["files"]:
        if f["language"] != "cobol":
            continue
        try:
            p = plan(pid, f["id"], **kw)
        except Exception as e:  # unsupported programs still appear, with the reason
            rows.append({"file": f["path"], "action": "review", "reason": str(e)[:200]})
            continue
        rows.append({"file": f["path"], "file_id": f["id"], "action": p["recommendation"]["action"],
                     "confidence": p["recommendation"]["confidence"], "high_criticality_rules": p["high_criticality_rules"]})
    rank = {"replace": 0, "repair": 1, "review": 2, "keep": 3}
    rows.sort(key=lambda r: (rank.get(r["action"], 9), r.get("high_criticality_rules", 0)))
    return {"programs": rows, "ordering": "verified replacements first, then repairs, then items needing review; "
                                          "no cross-program dependencies exist in the supported subset"}
