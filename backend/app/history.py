"""Migration history: immutable versioned artifacts + hash-chained audit events.

Immutability is enforced by SQLite triggers (UPDATE/DELETE abort). The audit log is hash-chained so edits made by
someone with direct database access are DETECTABLE by `verify_chain`; it is not tamper-proof (no external anchoring)."""
from __future__ import annotations

import difflib
import json

from . import db, service


def record_version(pid: str, fid: int | None, kind: str, ref: str, content: str, meta: dict | None = None) -> int:
    """Insert-only; identical content for the same (kind, ref) returns the existing version."""
    sha = service.sha(content)
    hit = db.q1("SELECT id FROM versions WHERE project_id = ? AND kind = ? AND ref = ? AND sha256 = ?", (pid, kind, ref, sha))
    if hit:
        return hit["id"]
    parent = db.q1("SELECT id FROM versions WHERE project_id = ? AND kind = ? AND ref = ? ORDER BY id DESC LIMIT 1",
                   (pid, kind, ref))
    with db.tx() as c:
        vid = c.execute("INSERT INTO versions (project_id, file_id, kind, ref, sha256, content, meta, parent_id, created_at)"
                        " VALUES (?,?,?,?,?,?,?,?,?)", (pid, fid, kind, ref, sha, content, db.dumps(meta or {}),
                                                         parent and parent["id"], db.now())).lastrowid
    audit(pid, "version.recorded", f"version:{vid}", "system", {"kind": kind, "ref": ref, "sha256": sha})
    return vid


def get_version(pid: str, vid: int) -> dict:
    v = db.q1("SELECT * FROM versions WHERE id = ? AND project_id = ?", (vid, pid))
    if not v:
        raise service.NotFound("version not found")
    v["meta"] = json.loads(v["meta"])
    if service.sha(v["content"]) != v["sha256"]:
        raise RuntimeError(f"version {vid} content does not match its recorded hash")
    return v


def list_versions(pid: str, kind: str | None = None) -> list[dict]:
    sql, args = "SELECT id, file_id, kind, ref, sha256, meta, parent_id, created_at FROM versions WHERE project_id = ?", [pid]
    if kind:
        sql += " AND kind = ?"
        args.append(kind)
    rows = db.q(sql + " ORDER BY id DESC", tuple(args))
    for r in rows:
        r["meta"] = json.loads(r["meta"])
    return rows


def compare(pid: str, a: int, b: int) -> dict:
    va, vb = get_version(pid, a), get_version(pid, b)
    diff = "".join(difflib.unified_diff(va["content"].splitlines(True), vb["content"].splitlines(True),
                                        f"v{a} {va['ref']}", f"v{b} {vb['ref']}"))
    return {"a": {k: va[k] for k in ("id", "kind", "ref", "sha256")}, "b": {k: vb[k] for k in ("id", "kind", "ref", "sha256")},
            "identical": va["sha256"] == vb["sha256"], "diff": diff,
            "changed_lines": sum(1 for ln in diff.splitlines() if ln[:1] in "+-" and not ln.startswith(("+++", "---")))}


def audit(pid: str, event: str, subject: str, actor: str, evidence: dict) -> int:
    with db.tx() as c:
        prev = c.execute("SELECT hash FROM audit_events WHERE project_id = ? ORDER BY id DESC LIMIT 1", (pid,)).fetchone()
        prev_hash = prev[0] if prev else "0" * 64
        now = db.now()
        body = db.dumps({"p": pid, "e": event, "s": subject, "a": actor, "v": evidence, "t": now, "prev": prev_hash})
        h = service.sha(body)
        return c.execute("INSERT INTO audit_events (project_id, event, subject, actor, evidence, prev_hash, hash, created_at)"
                         " VALUES (?,?,?,?,?,?,?,?)", (pid, event, subject, actor[:120], db.dumps(evidence), prev_hash, h,
                                                        now)).lastrowid


def events(pid: str, limit: int = 200) -> list[dict]:
    rows = db.q("SELECT * FROM audit_events WHERE project_id = ? ORDER BY id DESC LIMIT ?", (pid, limit))
    for r in rows:
        r["evidence"] = json.loads(r["evidence"])
    return rows


def verify_chain(pid: str) -> dict:
    prev, n = "0" * 64, 0
    for r in db.q("SELECT * FROM audit_events WHERE project_id = ? ORDER BY id", (pid,)):
        body = db.dumps({"p": pid, "e": r["event"], "s": r["subject"], "a": r["actor"], "v": json.loads(r["evidence"]),
                         "t": r["created_at"], "prev": r["prev_hash"]})
        if r["prev_hash"] != prev or service.sha(body) != r["hash"]:
            return {"intact": False, "broken_at": r["id"], "checked": n}
        prev, n = r["hash"], n + 1
    return {"intact": True, "checked": n, "note": "hash chain detects edits; it is not tamper-proof (no external anchor)"}
