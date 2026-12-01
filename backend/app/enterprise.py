"""Phase 3 service glue: dependency graphs, freshness-tracked generated artifacts."""
from __future__ import annotations

import json

from . import db, depgraph, service
from .rules import extract_rules


def graph_for(pid: str, fid: int):
    f, prog = service._cobol(pid, fid)
    rules = extract_rules(prog, f["text"], f["path"])
    return f, prog, rules, depgraph.build(prog, rules, f["path"])


def dependency_graph(pid: str, fid: int) -> dict:
    f, prog, rules, g = graph_for(pid, fid)
    out = depgraph.to_json(g)
    out.update(source_sha256=f["sha256"], file=f["path"], migration_order=depgraph.migration_order(g),
               unreferenced=depgraph.unreferenced(g),
               external_modules={"status": "none detected", "note": "CALL/COPY are rejected by the subset parser, so "
                                 "no cross-module edges are inferred"})
    return out


def change_impact(pid: str, fid: int, node: str) -> dict:
    f, _, _, g = graph_for(pid, fid)
    res = depgraph.impact(g, node)
    res["source_sha256"] = f["sha256"]
    res["source"] = {"file": f["path"], "line": g.nodes[node].get("line"), "end_line": g.nodes[node].get("end_line")}
    return res


def evidence_state(pid: str, fid: int) -> str:
    """Hash of the latest evidence records for a file (runs, symbolic checks, policy, mutation, repairs)."""
    parts = []
    for table, col in (("runs", "cobol_file_id"), ("verifications", "file_id"), ("policy_runs", "file_id"),
                       ("mutation_runs", "file_id"), ("repairs", "file_id")):
        r = db.q1(f"SELECT COUNT(*) n, MAX(id) m FROM {table} WHERE project_id = ? AND {col} = ?", (pid, fid))
        parts.append(f"{table}:{r['n']}:{r['m']}")
    parts.append(f"rules:{db.q1('SELECT MAX(updated_at) m FROM rules WHERE project_id = ? AND file_id = ?', (pid, fid))['m']}")
    return service.sha("|".join(parts))[:16]


def fresh_artifact(pid: str, fid: int, kind: str, version: str, build, with_evidence: bool = True) -> dict:
    """Reuse a generated artifact only if source sha, generator version and (optionally) the evidence state are
    unchanged; otherwise regenerate."""
    f = service.file_row(pid, fid)
    state = evidence_state(pid, fid) if with_evidence else None
    a = service.latest_artifact(pid, kind, fid)
    if a:
        meta = json.loads(a["meta"])
        if meta.get("source_sha256") == f["sha256"] and meta.get("version") == version and meta.get("evidence_state") == state:
            return {"artifact_id": a["id"], "name": a["name"], "content": a["content"], "meta": meta, "regenerated": False}
    name, content, extra = build(f)
    meta = {"source_sha256": f["sha256"], "version": version, "evidence_state": state, **extra}
    aid = service.save_artifact(pid, fid, kind, name, content, meta)
    return {"artifact_id": aid, "name": name, "content": content, "meta": meta, "regenerated": True}


def artifact_freshness(pid: str, aid: int) -> dict:
    a = service.get_artifact(pid, aid)
    meta = json.loads(a["meta"])
    if a["file_id"] is None or "source_sha256" not in meta:
        return {"fresh": None, "reason": "artifact has no source binding"}
    f = service.file_row(pid, a["file_id"])
    reasons = []
    if f["sha256"] != meta["source_sha256"]:
        reasons.append("source changed since generation")
    if meta.get("evidence_state") and meta["evidence_state"] != evidence_state(pid, a["file_id"]):
        reasons.append("verification evidence changed since generation")
    return {"fresh": not reasons, "reasons": reasons}
