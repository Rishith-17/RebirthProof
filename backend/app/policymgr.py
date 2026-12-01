"""Business Policy Manager: register, version, review and approve executable policies (extends app/policy.py).

Version lifecycle: draft -> in-review -> approved (previous approved version becomes superseded) | rejected.
Only the `business-owner` role may approve. Approvals are by typed name in local demo mode, not authenticated.
Every version is stored immutably (app/history.py); earlier policy evidence (policy_runs) is never rewritten."""
from __future__ import annotations

import json

from . import config, db, history, policy, service

STATES = ("draft", "in-review", "approved", "rejected", "superseded")


def register(pid: str, content: str, author: str, note: str = "") -> dict:
    if not author.strip():
        raise ValueError("author is required")
    p = policy.load_policy(content)  # syntax + whitelist validation; nothing is executed
    pol_id = str(p["policy_id"])[:60]
    cur = db.q1("SELECT MAX(version) v FROM policy_versions WHERE project_id = ? AND policy_id = ?", (pid, pol_id))
    version = (cur["v"] or 0) + 1
    sha = service.sha(content)
    same = db.q1("SELECT version FROM policy_versions WHERE project_id = ? AND policy_id = ? AND sha256 = ?", (pid, pol_id, sha))
    if same:
        raise ValueError(f"identical content already registered as version {same['version']}")
    with db.tx() as c:
        c.execute("INSERT INTO policy_versions (project_id, policy_id, version, content, sha256, status, author, note, created_at)"
                  " VALUES (?,?,?,?,?,?,?,?,?)", (pid, pol_id, version, content, sha, "draft", author[:120], note[:2000], db.now()))
    vid = history.record_version(pid, None, "policy", f"{pol_id}@v{version}", content, {"status": "draft", "author": author})
    history.audit(pid, "policy.registered", f"policy:{pol_id}@v{version}", author, {"sha256": sha, "version_id": vid})
    return get(pid, pol_id, version)


def get(pid: str, pol_id: str, version: int) -> dict:
    r = db.q1("SELECT * FROM policy_versions WHERE project_id = ? AND policy_id = ? AND version = ?", (pid, pol_id, version))
    if not r:
        raise service.NotFound("policy version not found")
    r["assertions"] = [a["id"] for a in json.loads(r["content"])["assertions"]]
    return r


def list_versions(pid: str) -> list[dict]:
    rows = db.q("SELECT id, policy_id, version, sha256, status, author, note, content, created_at FROM policy_versions WHERE "
                "project_id = ? ORDER BY policy_id, version", (pid,))
    for r in rows:
        r["approvals"] = db.q("SELECT decision, approver, role, note, created_at FROM approvals WHERE project_id = ? AND "
                              "subject = ?", (pid, f"policy-version:{r['policy_id']}@v{r['version']}"))
    return rows


def transition(pid: str, pol_id: str, version: int, action: str, actor: str, role: str, note: str = "") -> dict:
    v = get(pid, pol_id, version)
    if not actor.strip():
        raise ValueError("actor is required")
    if action == "submit":
        if v["status"] != "draft":
            raise ValueError("only drafts can be submitted for review")
        new = "in-review"
    elif action in ("approve", "reject"):
        if role != "business-owner":
            raise PermissionError("only the business-owner role may approve or reject a policy version "
                                  "(local demo mode: role is self-declared, not authenticated)")
        if v["status"] != "in-review":
            raise ValueError("only versions in review can be approved or rejected")
        new = "approved" if action == "approve" else "rejected"
    else:
        raise ValueError("action must be submit, approve or reject")
    with db.tx() as c:
        if new == "approved":
            c.execute("UPDATE policy_versions SET status = 'superseded' WHERE project_id = ? AND policy_id = ? AND status = "
                      "'approved'", (pid, pol_id))
        c.execute("UPDATE policy_versions SET status = ? WHERE id = ?", (new, v["id"]))
        if action != "submit":
            c.execute("INSERT INTO approvals (project_id, subject, subject_sha256, decision, approver, role, note, created_at)"
                      " VALUES (?,?,?,?,?,?,?,?)", (pid, f"policy-version:{pol_id}@v{version}", v["sha256"], action,
                                                   actor[:120], role[:60], note[:2000], db.now()))
    history.audit(pid, f"policy.{action}", f"policy:{pol_id}@v{version}", actor, {"role": role, "status": new,
                                                                                   "sha256": v["sha256"]})
    return get(pid, pol_id, version)


def active(pid: str) -> dict | None:
    """Latest approved registered policy version (used by policy.run in preference to the uploaded file)."""
    return db.q1("SELECT * FROM policy_versions WHERE project_id = ? AND status = 'approved' ORDER BY created_at DESC, id DESC"
                 " LIMIT 1", (pid,))


def compare(pid: str, pol_id: str, a: int, b: int) -> dict:
    va = db.q1("SELECT id FROM versions WHERE project_id = ? AND kind = 'policy' AND ref = ?", (pid, f"{pol_id}@v{a}"))
    vb = db.q1("SELECT id FROM versions WHERE project_id = ? AND kind = 'policy' AND ref = ?", (pid, f"{pol_id}@v{b}"))
    if not (va and vb):
        raise service.NotFound("policy versions not found")
    return history.compare(pid, va["id"], vb["id"])


def register_demo(pid: str) -> dict:
    """Payroll demo: register the approved policy file as v1 (draft -> review -> approved by the business owner)."""
    p = (config.SAMPLES_DIR / "payroll" / "approved_policy.json").read_text(encoding="utf-8")
    v = register(pid, p, "Payroll analyst (demo)", "initial policy from HR-PAY-2026-03")
    transition(pid, v["policy_id"], v["version"], "submit", "Payroll analyst (demo)", "analyst")
    return transition(pid, v["policy_id"], v["version"], "approve", "Pat Owner (demo)", "business-owner",
                      "matches HR policy document")
