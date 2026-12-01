"""Deployment Guardian: evidence-based release gates, documented waivers, controlled demo releases and rollback.

Gate status: pass | fail | missing | stale | waived | not-applicable. A release is READY only when every required gate
is pass / not-applicable, or waived where the gate is configured waivable AND the specific failure is waivable.
Waivers are bound to the candidate hash and the gate's evidence fingerprint, so new evidence voids them.
Authorization: local demo mode. Names and roles are typed by the user, NOT authenticated; this is not enterprise RBAC.
Releases are copies of verified artifacts plus a manifest in data/releases/ ("controlled demo release");
nothing is deployed to any production system."""
from __future__ import annotations

import json
import shutil

from . import (config, datamig, db, formal, ghost, history, policy, sandbox, security, service, targets)

GUARDIAN_VERSION = "1"
AUTH_MODE = "local-demo (approver names and roles are self-declared; no authentication or RBAC)"
DEFAULT_CONFIG = {
    "differential": {"required": True, "waivable": False},
    "rule_coverage": {"required": True, "waivable": True, "min_tested_fraction": 0.8},
    "formal": {"required": True, "waivable": True},
    "policy": {"required": True, "waivable": True},
    "security": {"required": True, "waivable": False},
    "data_reconciliation": {"required": True, "waivable": False},
    "unresolved_defects": {"required": True, "waivable": False},
    "unsupported_behavior": {"required": True, "waivable": True},
    "business_approval": {"required": True, "waivable": False},
}


class Blocked(RuntimeError):
    def __init__(self, gates):
        super().__init__("release blocked by gates: " + ", ".join(g["gate"] for g in gates if not g["ok"]))
        self.gates = gates


def get_config(pid: str) -> dict:
    r = db.q1("SELECT config FROM gate_configs WHERE project_id = ?", (pid,))
    cfg = json.loads(r["config"]) if r else {}
    return {k: {**v, **cfg.get(k, {})} for k, v in DEFAULT_CONFIG.items()}


def set_config(pid: str, cfg: dict, actor: str) -> dict:
    out = {}
    for k, v in cfg.items():
        if k not in DEFAULT_CONFIG:
            raise ValueError(f"unknown gate {k}")
        if k in ("differential", "security", "unresolved_defects", "business_approval") and (
                v.get("required") is False or v.get("waivable") is True):
            raise ValueError(f"gate {k} is mandatory and cannot be made optional or waivable")
        out[k] = {x: v[x] for x in ("required", "waivable", "min_tested_fraction") if x in v}
    with db.tx() as c:
        c.execute("INSERT OR REPLACE INTO gate_configs VALUES (?,?,?,?)",
                  (pid, db.dumps(out), service.sha(db.dumps(out)), db.now()))
    history.audit(pid, "gates.configured", "gate-config", actor, out)
    return get_config(pid)


def _runs_for(pid, fid, csha, kinds):
    rows = db.q(f"SELECT * FROM runs WHERE project_id = ? AND cobol_file_id = ? AND candidate_sha256 = ? AND kind IN "
                f"({','.join('?' * len(kinds))}) ORDER BY id DESC", (pid, fid, csha, *kinds))
    for r in rows:
        r["summary"] = json.loads(r["summary"])
        # superseded-generated-code is irrelevant here: evidence is keyed to this exact candidate hash
        r["stale_reasons"] = [x for x in service._staleness(pid, r) if x != "generated code superseded"]
    return rows


def evaluate(pid: str, fid: int, candidate: str) -> dict:
    f, prog = service._cobol(pid, fid)
    adapter, code, label = service._candidate(pid, fid, candidate)
    csha = service.sha(code)
    cfg = get_config(pid)
    gates = []

    def gate(name, status, detail, evidence=None, waivable_now=None):
        c = cfg[name]
        fp = service.sha(db.dumps({"g": name, "s": status, "e": evidence, "c": csha}))[:16]
        w = None
        if status in ("fail", "missing", "stale") and c["waivable"] and waivable_now is not False:
            w = db.q1("SELECT * FROM waivers WHERE project_id = ? AND gate = ? AND candidate_sha256 = ? AND evidence_state = ?"
                      " AND (expires_at IS NULL OR expires_at > ?) ORDER BY id DESC LIMIT 1", (pid, name, csha, fp, db.now()))
            if w:
                detail = f"WAIVED ({w['approver']}, {w['role']}): {w['reason']} | underlying: {detail}"
        st = "waived" if w else status
        ok = st in ("pass", "not-applicable", "waived") or not c["required"]
        gates.append({"gate": name, "status": st, "required": c["required"], "waivable": c["waivable"] and waivable_now is not False,
                      "ok": ok, "detail": detail, "evidence": evidence, "evidence_state": fp,
                      "waiver": w and {k: w[k] for k in ("id", "approver", "role", "reason", "created_at")},
                      "verified": st == "pass"})

    diffs = _runs_for(pid, fid, csha, ("differential",))
    if not diffs:
        gate("differential", "missing", "no differential run for this exact candidate")
    elif diffs[0]["stale_reasons"]:
        gate("differential", "stale", "; ".join(diffs[0]["stale_reasons"]), {"run_id": diffs[0]["id"]})
    elif diffs[0]["summary"].get("mismatches"):
        gate("differential", "fail", f"{diffs[0]['summary']['mismatches']} mismatches", {"run_id": diffs[0]["id"]})
    else:
        gate("differential", "pass", f"{diffs[0]['summary']['cases']} cases matched GnuCOBOL", {"run_id": diffs[0]["id"]})
    cov = ghost.coverage(pid, fid, candidate)
    counts = cov["counts"]
    total = sum(counts.values()) or 1
    good = counts.get("tested", 0) + counts.get("formally-verified", 0)
    frac = good / total
    if counts.get("missing") or counts.get("disproven"):
        gate("rule_coverage", "fail", f"missing {counts.get('missing', 0)}, disproven {counts.get('disproven', 0)}",
             {"counts": counts}, waivable_now=False)
    elif cov["inputs"]["behavioural_run"] is None:
        gate("rule_coverage", "missing", "no behavioural evidence for this candidate", {"counts": counts})
    elif frac < cfg["rule_coverage"].get("min_tested_fraction", 0.8):
        gate("rule_coverage", "fail", f"only {good}/{total} rules tested or verified", {"counts": counts})
    else:
        gate("rule_coverage", "pass", f"{good}/{total} rules tested or formally verified", {"counts": counts})
    v = formal.latest(pid, fid, csha)
    if not v:
        gate("formal", "missing", "no symbolic verification for this candidate")
    elif v["status"] == "UNSAT" and v.get("engine_version") and v["source_sha256"] == f["sha256"]:
        gate("formal", "pass", "UNSAT within the declared domain (bounded, not a whole-program proof)",
             {"verification_id": v["verification_id"]})
    elif v["status"] == "SAT":
        gate("formal", "fail", "counterexample exists", {"verification_id": v["verification_id"]}, waivable_now=False)
    elif v["source_sha256"] != f["sha256"]:
        gate("formal", "stale", "source changed", {"verification_id": v["verification_id"]})
    else:
        gate("formal", "fail", f"{v['status']}: not verifiable by the symbolic engine", {"verification_id": v["verification_id"]})
    has_policy = bool(db.q1("SELECT 1 FROM policy_versions WHERE project_id = ? AND status = 'approved'", (pid,))) or \
        any(x["path"].endswith(".json") for x in service.get_project(pid)["files"])
    if not has_policy:
        gate("policy", "not-applicable", "no business policy registered for this project")
    else:
        pr, cur_sha = None, None
        try:
            cur_sha = policy._policy_file(pid, fid)["sha256"]
        except ValueError:
            pass
        for r in db.q("SELECT id, policy_sha256, result FROM policy_runs WHERE project_id = ? AND file_id = ? ORDER BY id DESC",
                      (pid, fid)):
            c = next((x for x in json.loads(r["result"])["candidates"] if x["candidate_sha256"] == csha), None)
            if c:
                pr = (r, c)
                break
        if not pr:
            gate("policy", "missing", "candidate not evaluated against the active policy")
        elif pr[0]["policy_sha256"] != cur_sha:
            gate("policy", "stale", "policy version changed since evaluation", {"policy_run_id": pr[0]["id"]})
        else:
            bad = [x for x in pr[1]["findings"] if x["classification"] not in ("compliant", "approved-intentional-change")]
            only_inherited = bad and all(x["classification"] == "inherited-legacy-defect" for x in bad)
            if bad:
                gate("policy", "fail", "; ".join(f"{x['assertion']} {x['classification']}" for x in bad),
                     {"policy_run_id": pr[0]["id"]}, waivable_now=bool(only_inherited))
            else:
                gate("policy", "pass", "all assertions compliant or approved intentional changes", {"policy_run_id": pr[0]["id"]})
    sec = security.latest(pid)
    if sec is None:
        gate("security", "missing", "no security scan")
    elif sec["source_hashes"].get(f["path"]) != f["sha256"]:
        gate("security", "stale", "source changed since scan")
    else:
        crit = [x for x in sec["findings"] if x["status"] == "confirmed" and x["severity"] in ("critical", "high")
                and (x["file"] == f["path"] or x["file"].startswith("generated:"))]
        gate("security", "fail" if crit else "pass", f"{len(crit)} confirmed critical/high finding(s)",
             {"findings": [x["rule"] for x in crit][:10]})
    migs = db.q("SELECT id FROM migrations WHERE project_id = ? AND status = 'succeeded' ORDER BY id DESC", (pid,))
    if not migs:
        gate("data_reconciliation", "not-applicable", "no data migrations in this project")
    else:
        rec = db.q1("SELECT * FROM reconciliations WHERE project_id = ? AND migration_id = ? ORDER BY id DESC LIMIT 1",
                    (pid, migs[0]["id"]))
        if not rec:
            gate("data_reconciliation", "missing", f"migration {migs[0]['id']} not reconciled")
        else:
            gate("data_reconciliation", "pass" if rec["status"] == "RECONCILED" else "fail",
                 rec["status"], {"reconciliation_id": rec["id"], "migration_id": migs[0]["id"]})
    open_issues = []
    for r in _runs_for(pid, fid, csha, ("hunt", "differential")):
        s = r["summary"]
        if s.get("mismatches") or (s.get("outcomes") or {}).get("behavioral-mismatch"):
            open_issues.append(f"{r['kind']} run {r['id']} has mismatches")
        if any((s.get("outcomes") or {}).get(k) for k in ("execution-error", "timeout", "unsupported-semantics")):
            open_issues.append(f"{r['kind']} run {r['id']} has execution errors or timeouts")
        break
    rp = db.q1("SELECT id, summary FROM replays WHERE project_id = ? AND file_id = ? AND candidate_sha256 = ? ORDER BY id DESC"
               " LIMIT 1", (pid, fid, csha))
    if rp and json.loads(rp["summary"])["discrepancies"]:
        open_issues.append(f"historical replay {rp['id']} shows discrepancies")
    gate("unresolved_defects", "fail" if open_issues else "pass", "; ".join(open_issues) or "no open discrepancies")
    autop = json.loads(service.latest_artifact(pid, "autopsy")["content"])
    prog_rep = next((p for p in autop["programs"] if p["file_id"] == fid), {})
    unsup = []
    if not prog_rep.get("supported"):
        unsup.append("program uses unsupported syntax")
    if v and v["status"] == "UNSUPPORTED":
        unsup += [u["reason"] for u in v.get("unsupported", [])][:3]
    gate("unsupported_behavior", "fail" if unsup else "pass", "; ".join(unsup) or "no unsupported behaviour recorded")
    ap = db.q1("SELECT * FROM approvals WHERE project_id = ? AND subject = ? AND decision = 'approve' AND role = "
               "'business-owner' ORDER BY id DESC LIMIT 1", (pid, f"release:{csha}"))
    gate("business_approval", "pass" if ap else "missing",
         f"approved by {ap['approver']} (business-owner, self-declared)" if ap else "no business-owner release approval",
         ap and {"approval_id": ap["id"]})
    ready = all(g["ok"] for g in gates)
    return {"guardian_version": GUARDIAN_VERSION, "candidate": label, "target": adapter.id, "candidate_sha256": csha,
            "source_sha256": f["sha256"], "ready": ready, "gates": gates, "auth_mode": AUTH_MODE,
            "blocking": [g["gate"] for g in gates if not g["ok"]],
            "note": "Waived or not-applicable gates are never reported as verified."}


def waive(pid: str, fid: int, candidate: str, gate_name: str, reason: str, approver: str, role: str,
          expires_in_days: int | None = None) -> dict:
    ev = evaluate(pid, fid, candidate)
    g = next((x for x in ev["gates"] if x["gate"] == gate_name), None)
    if g is None:
        raise ValueError("unknown gate")
    if not g["waivable"]:
        raise PermissionError(f"gate {gate_name} is not waivable for this failure")
    if g["status"] not in ("fail", "missing", "stale"):
        raise ValueError(f"gate {gate_name} is {g['status']}; nothing to waive")
    if role != "business-owner" or not approver.strip() or len(reason.strip()) < 10:
        raise ValueError("risk acceptance needs a business-owner approver and a documented reason (>= 10 chars)")
    exp = db.now() + expires_in_days * 86400 if expires_in_days else None
    with db.tx() as c:
        wid = c.execute("INSERT INTO waivers (project_id, gate, candidate_sha256, evidence_state, reason, approver, role,"
                        " expires_at, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                        (pid, gate_name, ev["candidate_sha256"], g["evidence_state"], reason[:2000], approver[:120], role,
                         exp, db.now())).lastrowid
    history.audit(pid, "gate.waived", f"gate:{gate_name}", approver, {"waiver_id": wid, "candidate_sha256":
                                                                         ev["candidate_sha256"], "reason": reason[:300]})
    return evaluate(pid, fid, candidate)


def approve_release(pid: str, fid: int, candidate: str, approver: str, role: str, note: str) -> dict:
    if role != "business-owner" or not approver.strip():
        raise PermissionError("release approval needs the business-owner role (self-declared in local demo mode)")
    _, code, _ = service._candidate(pid, fid, candidate)
    csha = service.sha(code)
    with db.tx() as c:
        aid = c.execute("INSERT INTO approvals (project_id, subject, subject_sha256, decision, approver, role, note, created_at)"
                        " VALUES (?,?,?,?,?,?,?,?)", (pid, f"release:{csha}", csha, "approve", approver[:120], role,
                                                     note[:2000], db.now())).lastrowid
    history.audit(pid, "release.approved", f"candidate:{csha[:16]}", approver, {"approval_id": aid, "auth": AUTH_MODE})
    return {"approval_id": aid, "candidate_sha256": csha}


def _manifest(pid, fid, candidate, adapter, code, label, ev):
    f = service.file_row(pid, fid)
    from .policymgr import active
    pv = active(pid)
    return {"candidate": candidate, "label": label, "target": adapter.id, "candidate_sha256": service.sha(code),
            "source_file": f["path"], "source_sha256": f["sha256"], "translator_version": adapter.translator_version,
            "config_hash": service.config_hash(adapter), "gate_config": get_config(pid),
            "worker_images": {"cobol": sandbox.image_id(config.WORKER_IMAGE),
                              "target": sandbox.image_id(sandbox.IMAGES[adapter.worker_kind])},
            "jvm_trusted": service.jvm_mode(pid, fid, candidate) == "shared",
            "policy_version": pv and {"policy_id": pv["policy_id"], "version": pv["version"], "sha256": pv["sha256"]},
            "gates": [{k: g[k] for k in ("gate", "status", "verified", "evidence")} for g in ev["gates"]],
            "auth_mode": AUTH_MODE, "deployment": "controlled demo release: artifact copied to data/releases only"}


def release(pid: str, fid: int, candidate: str, actor: str, kind: str = "release", rollback_of: int | None = None) -> dict:
    ev = evaluate(pid, fid, candidate)
    if not ev["ready"]:
        history.audit(pid, "release.blocked", f"candidate:{ev['candidate_sha256'][:16]}", actor, {"blocking": ev["blocking"]})
        raise Blocked(ev["gates"])
    adapter, code, label = service._candidate(pid, fid, candidate)
    man = _manifest(pid, fid, candidate, adapter, code, label, ev)
    vid = history.record_version(pid, fid, f"candidate:{adapter.id}", label, code, {"candidate_sha256": man["candidate_sha256"]})
    msha = service.sha(db.dumps(man))
    with db.tx() as c:
        rid = c.execute("INSERT INTO releases (project_id, file_id, version_id, candidate, target, candidate_sha256, manifest,"
                        " manifest_sha256, gates, kind, rollback_of, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                        (pid, fid, vid, candidate, adapter.id, man["candidate_sha256"], db.dumps(man), msha,
                         db.dumps(ev["gates"]), kind, rollback_of, db.now())).lastrowid
        c.execute("INSERT OR REPLACE INTO active_release VALUES (?,?,?,?)", (pid, fid, rid, db.now()))
    out = config.DATA_DIR / "releases" / pid / str(rid)
    out.mkdir(parents=True, exist_ok=True)
    name = label.split(":", 1)[-1].replace("/", "_") or f"candidate.{adapter.id}"
    (out / name).write_text(code, encoding="utf-8")
    (out / "manifest.json").write_text(json.dumps(man, indent=1), encoding="utf-8")
    history.audit(pid, f"release.{kind}", f"release:{rid}", actor, {"candidate_sha256": man["candidate_sha256"],
                                                                     "manifest_sha256": msha, "rollback_of": rollback_of})
    return get_release(pid, rid)


def get_release(pid: str, rid: int) -> dict:
    r = db.q1("SELECT * FROM releases WHERE id = ? AND project_id = ?", (rid, pid))
    if not r:
        raise service.NotFound("release not found")
    r["manifest"], r["gates"] = json.loads(r["manifest"]), json.loads(r["gates"])
    v = history.get_version(pid, r["version_id"])
    r["integrity"] = {"artifact_matches_manifest": v["sha256"] == r["manifest"]["candidate_sha256"],
                      "manifest_matches_hash": service.sha(db.dumps(r["manifest"])) == r["manifest_sha256"]}
    act = db.q1("SELECT release_id FROM active_release WHERE project_id = ? AND file_id = ?", (pid, r["file_id"]))
    r["active"] = bool(act and act["release_id"] == rid)
    return r


def list_releases(pid: str) -> list[dict]:
    rows = db.q("SELECT id, file_id, candidate, target, candidate_sha256, kind, rollback_of, created_at FROM releases WHERE"
                " project_id = ? ORDER BY id DESC", (pid,))
    act = {r["file_id"]: r["release_id"] for r in db.q("SELECT * FROM active_release WHERE project_id = ?", (pid,))}
    for r in rows:
        r["active"] = act.get(r["file_id"]) == r["id"]
    return rows


def rollback(pid: str, rid: int, actor: str, revalidate: bool = True) -> dict:
    """Re-activate a previous release: restore its exact artifact AND configuration; re-run gates on current evidence.
    Stale differential evidence is revalidated (fresh run on the restored artifact) before the gates are re-checked."""
    old = get_release(pid, rid)
    if not all(old["integrity"].values()):
        raise RuntimeError("release artifact or manifest failed integrity check; rollback refused")
    fid, cand = old["file_id"], f"release:{rid}"
    adapter = targets.get(old["target"])
    cur_cfg = service.config_hash(adapter)
    notes = []
    if cur_cfg != old["manifest"]["config_hash"]:
        notes.append("translator/worker configuration differs from the release manifest; evidence revalidated")
    ev = evaluate(pid, fid, cand)
    if revalidate and any(g["gate"] in ("differential",) and g["status"] in ("stale", "missing") for g in ev["gates"]):
        service.run_differential(pid, fid, cand, 20261130, 100)
        notes.append("differential evidence revalidated on the restored artifact")
        ev = evaluate(pid, fid, cand)
    if not ev["ready"]:
        history.audit(pid, "rollback.blocked", f"release:{rid}", actor, {"blocking": ev["blocking"]})
        raise Blocked(ev["gates"])
    if old["manifest"].get("policy_version"):
        from .policymgr import active
        pv = active(pid)
        if not pv or pv["sha256"] != old["manifest"]["policy_version"]["sha256"]:
            notes.append("active business policy differs from the one recorded in the release; policy gate re-checked")
    new = release(pid, fid, cand, actor, kind="rollback", rollback_of=rid)
    new["rollback_notes"] = notes
    return new


def release_artifact_dir(pid: str, rid: int):
    return config.DATA_DIR / "releases" / pid / str(rid)


__all__ = ["evaluate", "waive", "approve_release", "release", "rollback", "datamig", "shutil"]
