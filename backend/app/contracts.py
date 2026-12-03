"""Business Contract Generator: export human-approved business rules as versioned, executable regression contracts.

Only rules whose review status is `approved` (a named human decision in Business DNA) are exported; extracted rules are
never treated as approved policies automatically. Expected outputs are the actual GnuCOBOL outputs recorded at export time
for source-derived inputs exercising those rules (boundaries, flag combinations, numeric extremes). A contract records the
exact COBOL source hash, so it is rejected as stale when the source changes. Unsupported programs are rejected.
Verify independently with `python scripts/verify_contract.py contract.json --candidate <file>`.
"""
from __future__ import annotations

import json

from . import db, lazarus_coverage as lzc, sandbox, service, twin

CONTRACT_VERSION = 1


def _canonical(o) -> str:
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def build(pid: str, fid: int, candidate: str | None = None) -> dict:
    f, prog = service._cobol(pid, fid)  # raises UnsupportedSyntax for programs outside the subset
    rules = [r for r in service.list_rules(pid, fid) if r["review_status"] == "approved"]
    if not rules:
        raise ValueError("no approved business rules: approve rules in Business DNA first (extracted rules are not exported automatically)")
    decisions = [r["rule_id"] for r in rules if r["kind"] == "decision"]
    cases = lzc.experiments(pid, fid, decisions, max_cases=120) if decisions else []
    lay = twin.input_layout(prog)
    if not lay:
        raise ValueError("program reads no input; nothing executable to contract")
    if not cases:  # only calculation/domain rules approved: baseline plus numeric extremes
        cases = [c for c in lzc.experiments(pid, fid, ["__none__"], max_cases=40)]
        base = {k: d["baseline"] for k, d in twin.field_domains(prog, lay).items()}
        cases.insert(0, {"inputs": base, "why": "baseline"})
    batch = [{"id": f"K{i:04d}", "stdin": twin.encode(lay, c["inputs"])} for i, c in enumerate(cases)]
    res = sandbox.run_batch("cobol", f["text"], batch, trusted=bool(service.get_project(pid)["trusted"]))
    if res.get("compile") and res["compile"]["exit_code"] != 0:
        raise RuntimeError("GnuCOBOL compile failed")
    out = {c["id"]: c for c in res["cases"]}
    by_rule = {r["rule_id"]: r for r in rules}
    body = {
        "contract_version": CONTRACT_VERSION,
        "kind": "rebirthproof-business-regression-contract",
        "program": {"program_id": prog.program_id, "cobol_file": f["path"], "cobol_sha256": f["sha256"]},
        "approved_rules": [{"rule_id": r["rule_id"], "kind": r["kind"], "condition": r["condition"], "formula": r["formula"],
                            "source_lines": [r["evidence"]["start_line"], r["evidence"]["end_line"]], "review_note": r["review_note"]} for r in rules],
        "assumptions": [
            "Expected outputs are the actual GnuCOBOL outputs of the legacy program at export time, for the listed inputs only.",
            "Only rules a human approved in Business DNA are covered; approval means the legacy behaviour of that rule is intended.",
            "Approved rules are not business policies: where an independent approved policy exists, check it separately (policy engine).",
            "Inputs are source-derived (boundaries of numeric comparisons, combinations of the flags a rule depends on, numeric extremes); "
            "they are not exhaustive and passing them is not proof of correctness.",
            "Outputs are compared as exact stdout after the target adapter's normalisation, plus exit code.",
        ],
        "toolchain": {"cobol_worker_image": sandbox.image_id("rebirthproof-worker:1"), "case_generator": "lazarus_coverage.experiments"},
        "cases": [{"id": b["id"], "covers": [r for r in decisions if r in c["why"]] or ([c["why"]] if c["why"] in by_rule else []),
                   "why": c["why"], "inputs": c["inputs"], "stdin": b["stdin"], "expected_stdout": out[b["id"]]["stdout"],
                   "expected_exit_code": out[b["id"]]["exit_code"], "expected": twin.parse_kv(out[b["id"]]["stdout"])}
                  for b, c in zip(batch, cases) if not out[b["id"]]["timed_out"]],
    }
    if candidate:  # informational: the candidate's result at export time
        orig, cand, label, ev = service._execute(pid, fid, candidate, batch)
        kc = {c["id"]: c for c in cand["cases"]}
        fails = [c["id"] for c in body["cases"] if kc[c["id"]]["stdout"] != c["expected_stdout"] or kc[c["id"]]["exit_code"] != c["expected_exit_code"]]
        body["candidate_at_export"] = {"candidate": label, "candidate_sha256": ev["candidate_sha256"], "cases": len(body["cases"]), "failing": fails[:50],
                                       "passed": len(body["cases"]) - len(fails)}
    sha = service.sha(_canonical(body))
    contract = {**body, "integrity": {"content_sha256": sha, "method": "sha256 of canonical JSON of all other fields"}}
    aid = service.save_artifact(pid, fid, "contract", f"{prog.program_id.lower()}-contract-v{CONTRACT_VERSION}.json", _canonical(contract),
                                {"source_sha256": f["sha256"], "rules": [r["rule_id"] for r in rules], "cases": len(body["cases"])})
    from . import history
    history.audit(pid, "contract.exported", f"artifact:{aid}", "system", {"sha256": sha, "rules": [r["rule_id"] for r in rules]})
    return {"artifact_id": aid, "contract": contract}


def get(pid: str, aid: int) -> dict:
    a = db.q1("SELECT * FROM artifacts WHERE id = ? AND project_id = ? AND kind = 'contract'", (aid, pid))
    if not a:
        raise service.NotFound("contract not found")
    c = json.loads(a["content"])
    f = db.q1("SELECT sha256 FROM files WHERE id = ? AND project_id = ?", (a["file_id"], pid))
    c["_stale"] = not f or f["sha256"] != c["program"]["cobol_sha256"]
    return c


def list_contracts(pid: str) -> list[dict]:
    rows = db.q("SELECT id, file_id, name, sha256, meta, created_at FROM artifacts WHERE project_id = ? AND kind = 'contract' ORDER BY id DESC", (pid,))
    for r in rows:
        r["meta"] = json.loads(r["meta"] or "{}")
        f = db.q1("SELECT sha256 FROM files WHERE id = ?", (r["file_id"],))
        r["stale"] = not f or f["sha256"] != r["meta"].get("source_sha256")
    return rows
