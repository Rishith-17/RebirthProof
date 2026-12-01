"""Mathematical verification service: runs the bounded Z3 check, validates SAT models by real
execution, caches by (source, candidate, engine, timeout) and persists the full evidence."""
from __future__ import annotations

import json

import z3

from . import db, service
from .verify import smt


def _key(src_sha, cand_sha, target, timeout_ms):
    return service.sha(f"{src_sha}|{cand_sha}|{target}|{smt.ENGINE_VERSION}|{z3.get_version_string()}|{timeout_ms}")


def run_verification(pid: str, fid: int, candidate: str, timeout_ms: int = 20000, use_cache: bool = True) -> dict:
    f, prog = service._cobol(pid, fid)
    adapter, code, label = service._candidate(pid, fid, candidate)
    key = _key(f["sha256"], service.sha(code), adapter.id, timeout_ms)
    if use_cache:
        hit = db.q1("SELECT * FROM verifications WHERE project_id = ? AND cache_key = ? ORDER BY id DESC LIMIT 1",
                    (pid, key))
        if hit:
            r = json.loads(hit["result"])
            r.update(cached=True, verification_id=hit["id"])
            return r
    res = smt.verify(prog, f["text"], adapter.id, code, timeout_ms=timeout_ms)
    a, _ = res.pop("_explorations")
    res["unreachable_outcomes"] = unreachable(prog, a)
    if res["status"] == "SAT":
        smt.validate(res, f["text"], adapter, code, trusted=bool(service.get_project(pid)["trusted"]))
    res.update(candidate=label, cached=False, config_hash=service.config_hash(adapter))
    with db.tx() as c:
        res["verification_id"] = c.execute(
            "INSERT INTO verifications (project_id, file_id, candidate, target, status, source_sha256, candidate_sha256,"
            " config_hash, cache_key, result, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (pid, fid, label, adapter.id, res["status"], f["sha256"], service.sha(code), res["config_hash"], key,
             db.dumps(res), db.now())).lastrowid
    return res


def unreachable(prog, exploration) -> dict:
    """Decision outcomes (IF/WHEN line, True/False) never taken on any explored path.
    Sound only if exploration was complete (no unsupported/truncated paths)."""
    complete = not exploration.unsupported and not exploration.truncated
    seen = {(tag[1], b) for p in exploration.paths for tag, b in p.events}
    lines = set()

    def walk(stmts):
        for s in stmts:
            if s["k"] == "IF":
                lines.add(s["loc"][0])
                walk(s["then"]); walk(s["else"])
            elif s["k"] == "EVALUATE":
                for w in s["whens"]:
                    lines.add(w["loc"][0]); walk(w["body"])
                if s["other"]:
                    walk(s["other"]["body"])
            elif s.get("body"):
                walk(s["body"])
    for p in prog.paragraphs:
        walk(p["body"])
    never = [{"line": ln, "outcome": b} for ln in sorted(lines) for b in (True, False) if (ln, b) not in seen]
    return {"complete": complete, "never_taken": never if complete else [],
            "note": "within the declared input domain" if complete else "exploration incomplete; not reported"}


def latest(pid: str, fid: int, candidate_sha: str | None = None) -> dict | None:
    sql, args = "SELECT * FROM verifications WHERE project_id = ? AND file_id = ?", [pid, fid]
    if candidate_sha:
        sql += " AND candidate_sha256 = ?"
        args.append(candidate_sha)
    row = db.q1(sql + " ORDER BY id DESC LIMIT 1", tuple(args))
    return row and {**json.loads(row["result"]), "verification_id": row["id"]}
