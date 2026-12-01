"""Proof Passport: reproducible JSON evidence package + human-readable report for one candidate.

A hash proves artifact integrity, not software correctness. The passport records what was measured,
under which assumptions, and what remains unverified; it is not a safety certificate."""
from __future__ import annotations

import json
import platform

import z3

from . import config, db, formal, ghost, mutation, sandbox, service, targets, twin

PASSPORT_VERSION = "1"
DISCLAIMER = ("This passport records evidence gathered by RebirthProof. Hashes prove the integrity of the listed "
              "artifacts, not the correctness of the software. Differential tests cover only the recorded inputs; "
              "symbolic results hold only within the declared domain and assumptions. It is not a safety certificate.")


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _latest_run(pid, fid, label, sha, kinds):
    for r in db.q("SELECT * FROM runs WHERE project_id = ? AND cobol_file_id = ? AND candidate = ? ORDER BY id DESC",
                  (pid, fid, label)):
        if r["kind"] in kinds and r["candidate_sha256"] == sha:
            return r
    return None


def build(pid: str, fid: int, candidate: str) -> dict:
    f, prog = service._cobol(pid, fid)
    adapter, code, label = service._candidate(pid, fid, candidate)
    csha = service.sha(code)
    diff = _latest_run(pid, fid, label, csha, ("differential",))
    hunt_run = _latest_run(pid, fid, label, csha, ("hunt",))
    ver = formal.latest(pid, fid, csha)
    mut = mutation.latest(pid, fid, csha)
    cov = ghost.coverage(pid, fid, candidate)
    pol = [json.loads(r["result"]) for r in db.q("SELECT result FROM policy_runs WHERE project_id = ? AND file_id = ?"
                                                 " ORDER BY id DESC", (pid, fid))]
    pol = next((p for p in pol if any(c["candidate_sha256"] == csha for c in p["candidates"])), None)
    repairs = [r for r in db.q("SELECT id, base_candidate, base_sha256, target, attempt, method, patch, code_sha256, status,"
                               " evidence, created_at FROM repairs WHERE project_id = ? AND file_id = ? ORDER BY id",
                               (pid, fid))]
    for r in repairs:
        r["evidence"] = json.loads(r["evidence"])
    approvals = db.q("SELECT id, subject, subject_sha256, decision, approver, role, note, created_at FROM approvals"
                     " WHERE project_id = ? ORDER BY id", (pid,))
    fresh = {}
    if diff:
        rr = {**diff}
        fresh["differential"] = service._staleness(pid, rr)
    differential = None
    if diff:
        res = json.loads(diff["result"])
        bad = {m["id"]: m for m in res.get("mismatches", [])}
        differential = {
            "run_id": diff["id"], "summary": json.loads(diff["summary"]), "config_hash": diff["config_hash"],
            "cases": [{"id": c["id"], "stdin": c["stdin"], "original_stdout": c["original"]["stdout"],
                       "original_exit": c["original"]["exit_code"],
                       "candidate_stdout_sha256": service.sha(c["candidate"]["stdout"]),
                       "candidate_exit": c["candidate"]["exit_code"], "match": c["match"],
                       **({"candidate_stdout": c["candidate"]["stdout"], "diffs": bad[c["id"]]["diffs"]}
                          if c["id"] in bad else {})} for c in res["results"]]}
    symbolic = None
    if ver:
        symbolic = {k: ver.get(k) for k in ("verification_id", "status", "engine_version", "solver", "timeout_ms",
                                             "max_paths", "domain", "assumptions", "outputs_checked", "scope", "paths",
                                             "pairs_checked", "unsupported", "unknown_checks", "counterexample",
                                             "lemmas", "unreachable_outcomes", "duration_ms", "source_sha256",
                                             "candidate_sha256")}
        symbolic["fresh"] = ver.get("source_sha256") == f["sha256"] and ver.get("candidate_sha256") == csha
    unsupported_constructs = adapter.unsupported_constructs()
    risks = []
    if not differential:
        risks.append("no differential run recorded for this exact candidate")
    elif fresh.get("differential"):
        risks.append("differential evidence is stale: " + "; ".join(fresh["differential"]))
    if not symbolic:
        risks.append("no symbolic verification recorded")
    elif symbolic["status"] != "UNSAT":
        risks.append(f"symbolic status {symbolic['status']} (no bounded equivalence result)")
    if mut and mut["summary"]["counts"]["survived"]:
        risks.append(f"{mut['summary']['counts']['survived']} surviving mutant(s): tests may not detect those changes "
                     "(some may be equivalent mutants)")
    for r in cov["rules"]:
        if r["state"] in ("missing", "disproven", "discovered", "unsupported"):
            risks.append(f"rule {r['rule_id']} is {r['state']}: {r['condition']}")
        for fl in r["flags"]:
            if "unreachable" in fl or "not exercised" in fl:
                risks.append(f"rule {r['rule_id']}: {fl}")
    if pol:
        for c in pol["candidates"]:
            if c["candidate_sha256"] == csha:
                for fnd in c["findings"]:
                    if fnd["classification"] not in ("compliant", "approved-intentional-change"):
                        risks.append(f"policy {fnd['assertion']}: {fnd['classification']}")
    from . import security as _sec
    _s = _sec.latest(pid)
    if _s is None:
        risks.append("no security scan recorded")
    elif _s["source_hashes"].get(f["path"]) != f["sha256"]:
        risks.append("security scan is stale for this source")
    elif any(x["status"] == "confirmed" and x["file"] == f["path"] for x in _s["findings"]):
        risks.append("confirmed security findings in the legacy source")
    risks.append("symbolic engine does not model division, exponentiation, loops, negative values or high-order "
                 "truncation; programs using them get UNSUPPORTED")
    body = {
        "passport_version": PASSPORT_VERSION, "disclaimer": DISCLAIMER,
        "subject": {"project_id": pid, "cobol_file": f["path"], "program_id": prog.program_id, "candidate": label,
                    "target": adapter.id},
        "artifacts": {"original": {"path": f["path"], "sha256": f["sha256"], "source": f["text"]},
                      "candidate": {"label": label, "sha256": csha, "source": code}},
        "toolchain": {"rebirthproof_translator": adapter.translator_version, "symbolic_engine": "z3 " + z3.get_version_string(),
                      "differential_run_toolchain": diff and json.loads(diff["toolchain"] or "null"),
                      "cobol_worker_image": sandbox.image_id(config.WORKER_IMAGE),
                      "target_worker_image": sandbox.image_id(sandbox.IMAGES[adapter.worker_kind]),
                      "config_hash": service.config_hash(adapter), "host_python": platform.python_version()},
        "business_rules": cov,
        "differential": differential,
        "bug_hunt": hunt_run and {"run_id": hunt_run["id"], "summary": json.loads(hunt_run["summary"])},
        "symbolic": symbolic,
        "mutation": mut and {"summary": mut["summary"], "mutants": mut["mutants"]},
        "policy": pol and {k: pol[k] for k in ("policy_id", "policy_sha256", "policy_file", "cases", "original")} | {
            "candidate": next((c for c in pol["candidates"] if c["candidate_sha256"] == csha), None)},
        "repairs": repairs, "approvals": approvals,
        **_phase3(pid, fid, f, csha),
        **_phase4(pid, fid, candidate, csha),
        "unsupported_constructs": {"target_specific": unsupported_constructs, "subset": "docs/COBOL_SUBSET.md"},
        "freshness": {"differential_stale_reasons": fresh.get("differential"), "symbolic_fresh": symbolic and symbolic["fresh"]},
        "unresolved_risks": risks,
        "reproduction": {
            "verify_hashes": "python scripts/verify_passport.py passport.json",
            "rerun_checks": "python scripts/verify_passport.py passport.json --rerun "
                            "(needs Docker workers rebirthproof-worker:1 / rebirthproof-java-worker:1)",
            "rerun_symbolic": "python scripts/verify_passport.py passport.json --rerun --symbolic",
            "seed": differential and differential["summary"].get("seed"),
            "case_set_sha256": differential and differential["summary"].get("case_set_sha256")},
    }
    content_sha = service.sha(canonical(body))
    passport = {**body, "integrity": {"content_sha256": content_sha,
                                      "method": "sha256 of canonical JSON (sorted keys, no whitespace) of all other fields"}}
    report = render(passport)
    with db.tx() as c:
        passport["integrity"]["passport_id"] = c.execute(
            "INSERT INTO passports (project_id, file_id, candidate, content_sha256, passport, report, created_at)"
            " VALUES (?,?,?,?,?,?,?)", (pid, fid, label, content_sha, canonical(passport), report, db.now())).lastrowid
    return {"passport": passport, "report": report}


def _phase3(pid, fid, f, csha) -> dict:
    """Phase 3 evidence: dependency graph digest, security scan (redacted), adaptive tests, document freshness."""
    from . import adaptive, enterprise, security
    g = enterprise.dependency_graph(pid, fid)
    sec = security.latest(pid)
    ad = adaptive.latest(pid, fid)
    docs = []
    for a in db.q("SELECT id, kind, name, meta FROM artifacts WHERE project_id = ? AND file_id = ? AND (kind LIKE 'doc:%' "
                  "OR kind = 'ui:form') ORDER BY id DESC", (pid, fid)):
        if a["kind"] not in {d["kind"] for d in docs}:
            docs.append({"kind": a["kind"], "artifact_id": a["id"], "name": a["name"],
                         **enterprise.artifact_freshness(pid, a["id"])})
    return {
        "dependency_graph": {"stats": g["stats"], "graph_sha256": service.sha(canonical({"n": g["nodes"], "e": g["edges"]})),
                             "migration_order": g["migration_order"], "source_sha256": g["source_sha256"]},
        "security": sec and {"counts": sec["counts"], "tools": sec["tools"], "coverage_note": sec["coverage_note"],
                             "findings": [x for x in sec["findings"] if x["file"] == f["path"]
                                          or x["file"].startswith("generated:")],
                             "source_sha256_at_scan": sec["source_hashes"].get(f["path"]),
                             "fresh": sec["source_hashes"].get(f["path"]) == f["sha256"]},
        "adaptive_tests": ad and {**{k: ad[k] for k in ("counts", "survivors_investigated", "regression_cases")},
                                  "fresh": ad["candidate_sha256"] == csha,
                                  "mutants": [{k: m.get(k) for k in ("id", "description", "line", "classification")}
                                              for m in ad["mutants"]]},
        "documentation": docs,
    }


def _phase4(pid, fid, candidate, csha) -> dict:
    """Phase 4 evidence: data reconciliation, historical replay, business impact, policy versions, release gates."""
    from . import datamig, guardian, history, impact, policymgr, timemachine
    rec = datamig.latest_reconciliation(pid)
    reps = [r for r in timemachine.list_replays(pid) if r["candidate_sha256"] == csha and r["file_id"] == fid]
    replay, imp = None, None
    if reps:
        full = timemachine.get(pid, reps[0]["id"])
        replay = {"replay_id": reps[0]["id"], "summary": full["summary"], "monthly": full["monthly"],
                  "evidence": full["evidence"], "stale": full["stale"], "stale_reasons": full["stale_reasons"],
                  "discrepancies": [t for t in full["transactions"] if not t["match"]][:200]}
        im = impact.simulate(pid, reps[0]["id"])
        imp = {"observed": im["observed"], "priorities": im["priorities"], "projection": None,
               "note": "only observed totals are recorded in the passport; projections are hypothetical and excluded"}
    gates = guardian.evaluate(pid, fid, candidate)
    releases = [guardian.get_release(pid, r["id"]) for r in guardian.list_releases(pid)
                if r["candidate_sha256"] == csha and r["file_id"] == fid]
    return {
        "data_reconciliation": rec and {k: rec[k] for k in ("migration_id", "status", "counts", "money", "target_sha256",
                                                            "target_modified_since_migration")},
        "historical_replay": replay,
        "business_impact": imp,
        "policy_versions": [{k: v[k] for k in ("policy_id", "version", "sha256", "status", "author", "approvals")}
                            for v in policymgr.list_versions(pid)],
        "release_gates": {"ready": gates["ready"], "auth_mode": gates["auth_mode"], "blocking": gates["blocking"],
                          "gates": [{k: g[k] for k in ("gate", "status", "required", "verified", "detail", "waiver")}
                                    for g in gates["gates"]],
                          "note": gates["note"]},
        "releases": [{"id": r["id"], "kind": r["kind"], "rollback_of": r["rollback_of"], "active": r["active"],
                      "manifest_sha256": r["manifest_sha256"], "integrity": r["integrity"],
                      "created_at": r["created_at"]} for r in releases],
        "audit_chain": history.verify_chain(pid),
    }


def render(p: dict) -> str:
    s, a = p["subject"], p["artifacts"]
    L = [f"# Proof Passport: {s['program_id']} -> {s['candidate']} ({s['target']})", "", f"> {p['disclaimer']}", "",
         "## Artifacts", f"- Original `{a['original']['path']}` sha256 `{a['original']['sha256']}`",
         f"- Candidate `{a['candidate']['label']}` sha256 `{a['candidate']['sha256']}`",
         f"- Passport content sha256 `{p['integrity']['content_sha256']}`", "", "## Toolchain"]
    L += [f"- {k}: {v}" for k, v in p["toolchain"].items() if not isinstance(v, dict)]
    d = p["differential"]
    L += ["", "## Differential testing"]
    if d:
        sm = d["summary"]
        L.append(f"- {sm['cases']} cases, {sm['matches']} matched, {sm['mismatches']} mismatched (seed {sm['seed']}, "
                 f"case set `{sm['case_set_sha256'][:16]}`), verdict {sm['verdict']}")
        if sm.get("headline"):
            L.append(f"- Counterexample: {sm['headline']['inputs']} -> " +
                     ", ".join(f"{x['key']} {x['original']} vs {x['candidate']}" for x in sm["headline"]["diffs"]))
    else:
        L.append("- none recorded")
    v = p["symbolic"]
    L += ["", "## Symbolic verification (bounded)"]
    if v:
        L.append(f"- Status **{v['status']}** ({v['solver']}, timeout {v['timeout_ms']} ms, paths {v['paths']}, "
                 f"pairs {v['pairs_checked']})")
        L += [f"- Domain: {x['field']} {x.get('range') or x.get('values')}" for x in v["domain"]]
        L += [f"- Assumption: {x}" for x in v["assumptions"]]
        if v.get("counterexample"):
            ce = v["counterexample"]
            L.append(f"- Counterexample {ce['inputs']}, confirmed by execution: {ce.get('validation', {}).get('confirmed')}")
    else:
        L.append("- none recorded")
    m = p["mutation"]
    L += ["", "## Mutation testing"]
    if m:
        sm = m["summary"]
        L.append(f"- {sm['counts']} of {sm['mutants_selected']} mutants (from {sm['mutants_enumerated']}); "
                 f"score {sm['mutation_score']} = {sm['score_definition']}")
    else:
        L.append("- none recorded")
    L += ["", "## Business rules"]
    L += [f"- {r['rule_id']} [{r['state']}] {r['condition']}" + (f" ({'; '.join(r['flags'])})" if r["flags"] else "")
          for r in p["business_rules"]["rules"]]
    pol = p["policy"]
    L += ["", "## Independent policy"]
    if pol and pol.get("candidate"):
        L += [f"- {x['assertion']}: {x['classification']} (original violations {x['original_violations']}, candidate "
              f"{x['candidate_violations']})" for x in pol["candidate"]["findings"]]
    else:
        L.append("- none recorded")
    L += ["", "## Repairs and approvals"]
    L += [f"- repair {r['id']} ({r['method']}, attempt {r['attempt']}): {r['status']}" for r in p["repairs"]] or ["- none"]
    L += [f"- approval {x['id']}: {x['decision']} {x['subject']} by {x['approver']} ({x['role']})" for x in p["approvals"]]
    g = p.get("dependency_graph")
    if g:
        L += ["", "## Dependency graph", f"- {g['stats']['nodes']} nodes, {g['stats']['edges']} edges, sha256 "
              f"`{g['graph_sha256'][:16]}`; migration order {', '.join(g['migration_order'])}"]
    sec = p.get("security")
    L += ["", "## Security autopsy"]
    L += [f"- {sec['counts']} (fresh: {sec['fresh']}); tools {sec['tools']}; {sec['coverage_note']}"] if sec else ["- not run"]
    ad = p.get("adaptive_tests")
    if ad:
        L += ["", "## Adaptive test investigation", f"- {ad['counts']} (fresh: {ad['fresh']}), "
              f"{ad['regression_cases']} regression case(s) added"]
    if p.get("documentation"):
        L += ["", "## Generated documentation"] + [f"- {d['kind']}: fresh {d['fresh']}" for d in p["documentation"]]
    rec = p.get("data_reconciliation")
    L += ["", "## Data reconciliation"]
    L += [f"- migration {rec['migration_id']}: {rec['status']} {rec['counts']}; money {rec['money']}"] if rec else ["- none"]
    rp = p.get("historical_replay")
    L += ["", "## Historical replay"]
    L += [f"- replay {rp['replay_id']}: {rp['summary']['transactions']} transactions, {rp['summary']['discrepancies']} "
          f"discrepancies, net {rp['summary']['money_key']} difference {rp['summary']['net_money_difference']} "
          f"(dataset {rp['summary']['dataset']['name']}{', SYNTHETIC' if rp['summary']['dataset']['synthetic'] else ''}; "
          f"stale {rp['stale']})"] if rp else ["- none"]
    rg = p.get("release_gates")
    if rg:
        L += ["", f"## Release gates (ready: {rg['ready']}; {rg['auth_mode']})"]
        L += [f"- {g['gate']}: {g['status']}{' (verified)' if g['verified'] else ''} - {g['detail']}" for g in rg["gates"]]
    if p.get("releases"):
        L += ["", "## Releases"] + [f"- release {r['id']} ({r['kind']}{', rollback of ' + str(r['rollback_of']) if r['rollback_of'] else ''})"
                                     f" active {r['active']} integrity {r['integrity']}" for r in p["releases"]]
    L += ["", "## Unresolved risks"] + [f"- {r}" for r in p["unresolved_risks"]]
    L += ["", "## Reproduce"] + [f"- `{v}`" for k, v in p["reproduction"].items() if isinstance(v, str) and k.startswith(("verify", "rerun"))]
    return "\n".join(L) + "\n"


def get(pid: str, passport_id: int) -> dict:
    r = db.q1("SELECT * FROM passports WHERE id = ? AND project_id = ?", (passport_id, pid))
    if not r:
        raise service.NotFound("passport not found")
    return {"passport": json.loads(r["passport"]), "report": r["report"]}


__all__ = ["build", "get", "render", "canonical", "targets", "twin"]
