"""Application services: projects, analysis, conversion and Digital Twin runs."""
from __future__ import annotations

import hashlib
import json
import uuid

from . import config, db, sandbox, twin
from .autopsy import autopsy, detect_language
from .cobol.lexer import UnsupportedSyntax
from .cobol.parser import parse_program
from .cobol.translator import translate
from .rules import extract_rules
from .uploads import extract_upload, write_within


class NotFound(LookupError):
    pass


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def project_dir(pid: str):
    return config.DATA_DIR / "projects" / pid


# ---- projects / files ---------------------------------------------------------
def create_project(name: str, files: list[tuple[str, str]], trusted: bool = False) -> str:
    pid = uuid.uuid4().hex
    base = project_dir(pid) / "src"
    with db.tx() as c:
        c.execute("INSERT INTO projects VALUES (?,?,?,?)", (pid, name[:120] or "project", db.now(), int(trusted)))
        for rel, text in files:
            write_within(base, rel, text)
            c.execute("INSERT INTO files (project_id, path, sha256, size, language) VALUES (?,?,?,?,?)",
                      (pid, rel, sha(text), len(text.encode("utf-8")), detect_language(rel, text)))
    analyze(pid)
    return pid


def create_from_upload(name: str, filename: str, data: bytes) -> dict:
    files, skipped = extract_upload(filename, data)
    pid = create_project(name or filename, files)
    return {"project_id": pid, "files": [f for f, _ in files], "skipped": skipped}


def create_demo() -> dict:
    d = config.SAMPLES_DIR / "wholesale"
    files = [(p.name, p.read_text(encoding="utf-8")) for p in sorted(d.iterdir()) if p.is_file()]
    return {"project_id": create_project("Wholesale billing demo (bundled)", files, trusted=True),
            "files": [f for f, _ in files], "skipped": []}


def get_project(pid: str) -> dict:
    p = db.q1("SELECT * FROM projects WHERE id = ?", (pid,))
    if not p:
        raise NotFound("project not found")
    p["files"] = db.q("SELECT id, path, sha256, size, language FROM files WHERE project_id = ? ORDER BY path", (pid,))
    p["artifacts"] = db.q("SELECT id, file_id, kind, name, sha256, created_at FROM artifacts WHERE project_id = ? "
                          "ORDER BY id DESC", (pid,))
    return p


def list_projects() -> list[dict]:
    return db.q("SELECT * FROM projects ORDER BY created_at DESC")


def file_row(pid: str, fid: int) -> dict:
    f = db.q1("SELECT * FROM files WHERE id = ? AND project_id = ?", (fid, pid))
    if not f:
        raise NotFound("file not found")
    f["text"] = (project_dir(pid) / "src" / f["path"]).read_text(encoding="utf-8")
    return f


def save_artifact(pid: str, fid: int | None, kind: str, name: str, content: str, meta: dict | None = None) -> int:
    with db.tx() as c:
        cur = c.execute("INSERT INTO artifacts (project_id, file_id, kind, name, sha256, content, meta, created_at) "
                        "VALUES (?,?,?,?,?,?,?,?)", (pid, fid, kind, name, sha(content), content,
                                                     db.dumps(meta or {}), db.now()))
        return cur.lastrowid


def latest_artifact(pid: str, kind: str, fid: int | None = None) -> dict | None:
    if fid is None:
        return db.q1("SELECT * FROM artifacts WHERE project_id = ? AND kind = ? ORDER BY id DESC LIMIT 1", (pid, kind))
    return db.q1("SELECT * FROM artifacts WHERE project_id = ? AND kind = ? AND file_id = ? ORDER BY id DESC LIMIT 1",
                 (pid, kind, fid))


def get_artifact(pid: str, aid: int) -> dict:
    a = db.q1("SELECT * FROM artifacts WHERE id = ? AND project_id = ?", (aid, pid))
    if not a:
        raise NotFound("artifact not found")
    return a


# ---- analysis -------------------------------------------------------------------
def analyze(pid: str) -> dict:
    get_project(pid)
    files = [file_row(pid, f["id"]) for f in db.q("SELECT id FROM files WHERE project_id = ?", (pid,))]
    report = autopsy(files)
    for prog in report["programs"]:
        if prog["supported"]:
            f = next(x for x in files if x["id"] == prog["file_id"])
            p = parse_program(f["text"])
            save_artifact(pid, f["id"], "ast", f["path"] + ".ast.json", json.dumps(p.to_dict()))
            _store_rules(pid, f["id"], extract_rules(p, f["text"], f["path"]))
    save_artifact(pid, None, "autopsy", "autopsy.json", json.dumps(report))
    return report


def _store_rules(pid: str, fid: int, rules: list[dict]):
    old = {r["fingerprint"]: r for r in db.q("SELECT fingerprint, review_status, review_note FROM rules "
                                             "WHERE project_id = ? AND file_id = ?", (pid, fid))}
    with db.tx() as c:
        c.execute("DELETE FROM rules WHERE project_id = ? AND file_id = ?", (pid, fid))
        for r in rules:
            prev = old.get(r["fingerprint"], {})
            c.execute("INSERT INTO rules VALUES (?,?,?,?,?,?,?,?)",
                      (pid, fid, r["rule_id"], r["fingerprint"], db.dumps(r),
                       prev.get("review_status", "unreviewed"), prev.get("review_note", ""), db.now()))


def list_rules(pid: str, fid: int | None = None) -> list[dict]:
    sql, args = "SELECT * FROM rules WHERE project_id = ?", [pid]
    if fid is not None:
        sql += " AND file_id = ?"
        args.append(fid)
    out = []
    for row in db.q(sql + " ORDER BY file_id, rule_id", tuple(args)):
        r = json.loads(row["data"])
        r.update(file_id=row["file_id"], review_status=row["review_status"], review_note=row["review_note"])
        out.append(r)
    return out


REVIEW_STATES = {"unreviewed", "approved", "rejected", "needs-clarification"}


def review_rule(pid: str, fid: int, rule_id: str, status: str, note: str) -> dict:
    if status not in REVIEW_STATES:
        raise ValueError(f"status must be one of {sorted(REVIEW_STATES)}")
    with db.tx() as c:
        n = c.execute("UPDATE rules SET review_status = ?, review_note = ?, updated_at = ? "
                      "WHERE project_id = ? AND file_id = ? AND rule_id = ?",
                      (status, note[:2000], db.now(), pid, fid, rule_id)).rowcount
    if not n:
        raise NotFound("rule not found")
    return next(r for r in list_rules(pid, fid) if r["rule_id"] == rule_id)


# ---- conversion -------------------------------------------------------------------
def _cobol(pid: str, fid: int):
    f = file_row(pid, fid)
    if f["language"] != "cobol":
        raise ValueError("file is not a COBOL program")
    return f, parse_program(f["text"])


def convert(pid: str, fid: int) -> dict:
    f, prog = _cobol(pid, fid)
    res = translate(prog, f["text"])
    name = prog.program_id.lower().replace("-", "_") + ".py"
    aid = save_artifact(pid, fid, "python", name, res["code"],
                        {"source_sha256": f["sha256"], "translator_version": res["translator_version"]})
    mid = save_artifact(pid, fid, "mapping", name + ".map.json", json.dumps(res["mapping"]))
    return {"artifact_id": aid, "mapping_artifact_id": mid, "name": name, "code": res["code"],
            "mapping": res["mapping"], "source": f["text"], "translator_version": res["translator_version"]}


# ---- Digital Twin -------------------------------------------------------------------
def _candidate(pid: str, fid: int, candidate: str) -> tuple[str, str]:
    if candidate == "generated":
        a = latest_artifact(pid, "python", fid)
        if not a:
            a = get_artifact(pid, convert(pid, fid)["artifact_id"])
        return a["content"], f"generated:{a['name']}"
    if candidate.startswith("file:"):
        f = file_row(pid, int(candidate[5:]))
        if f["language"] != "python":
            raise ValueError("candidate file must be Python")
        return f["text"], f"file:{f['path']}"
    raise ValueError("candidate must be 'generated' or 'file:<id>'")


def _execute(pid: str, fid: int, candidate: str, cases: list[dict]) -> tuple[dict, dict, str]:
    trusted = bool(get_project(pid)["trusted"])
    f, _ = _cobol(pid, fid)
    code, label = _candidate(pid, fid, candidate)
    slim = [{"id": c["id"], "stdin": c["stdin"]} for c in cases]
    orig = sandbox.run_batch("cobol", f["text"], slim, trusted=trusted)
    if orig["compile"] and orig["compile"]["exit_code"] != 0:
        raise RuntimeError("GnuCOBOL compile failed: " + orig["compile"]["stderr"][:1500])
    cand = sandbox.run_batch("python", code, slim, trusted=trusted)
    return orig, cand, label


def layout(pid: str, fid: int) -> dict:
    _, prog = _cobol(pid, fid)
    lay = twin.input_layout(prog)
    return {"layout": lay, "domains": twin.field_domains(prog, lay) if lay else {}}


def run_single(pid: str, fid: int, candidate: str, inputs: dict | None, stdin: str | None) -> dict:
    _, prog = _cobol(pid, fid)
    if stdin is None:
        stdin = twin.encode(twin.input_layout(prog), inputs or {})
    if len(stdin) > 10000:
        raise ValueError("stdin too large")
    case = {"id": "C0000", "stdin": stdin}
    orig, cand, label = _execute(pid, fid, candidate, [case])
    o, c = orig["cases"][0], cand["cases"][0]
    result = {"stdin": stdin, "inputs": inputs, "original": o, "candidate": c, "candidate_label": label,
              "isolation": orig.get("isolation"), **twin.compare(o, c)}
    result["run_id"] = _save_run(pid, "single", fid, label, None, {"match": result["match"]}, result)
    return result


def run_differential(pid: str, fid: int, candidate: str, seed: int, random_cases: int) -> dict:
    f, prog = _cobol(pid, fid)
    gen = twin.generate_cases(prog, seed=seed, random_cases=max(0, min(random_cases, 500)))
    if not gen["cases"]:
        raise ValueError("program has no ACCEPT input; nothing to drive")
    orig, cand, label = _execute(pid, fid, candidate, gen["cases"])
    by_o = {r["id"]: r for r in orig["cases"]}
    by_c = {r["id"]: r for r in cand["cases"]}
    results, mismatches = [], []
    for case in gen["cases"]:
        o, c = by_o[case["id"]], by_c[case["id"]]
        cmp = twin.compare(o, c)
        row = {"id": case["id"], "origin": case["origin"], "inputs": case["inputs"], "stdin": case["stdin"],
               "match": cmp["match"], "diffs": cmp["diffs"],
               "original": {"stdout": o["stdout"], "exit_code": o["exit_code"], "timed_out": o["timed_out"]},
               "candidate": {"stdout": c["stdout"], "exit_code": c["exit_code"], "timed_out": c["timed_out"],
                             "stderr": c["stderr"][:500]}}
        results.append(row)
        if not cmp["match"]:
            mismatches.append(row)
    rules = extract_rules(prog, f["text"], f["path"])
    head = twin.headline(mismatches, gen["domains"], twin.calc_switches(prog, rules))
    summary = {"cases": len(results), "matches": len(results) - len(mismatches), "mismatches": len(mismatches),
               "seed": seed, "random_cases": gen["random_cases"], "case_set_sha256": gen["case_set_sha256"],
               "generator_version": gen["generator_version"], "isolation": orig.get("isolation"),
               "candidate": label, "headline": head and {k: head[k] for k in ("id", "inputs", "diffs", "stdin")},
               "verdict": "EQUIVALENT-ON-TESTED-INPUTS" if not mismatches else "MISMATCH-DETECTED"}
    out = {"summary": summary, "domains": gen["domains"], "layout": gen["layout"], "mismatches": mismatches[:500],
           "results": results}
    out["run_id"] = _save_run(pid, "differential", fid, label, seed, summary, out)
    return out


def _save_run(pid, kind, fid, label, seed, summary, result) -> int:
    with db.tx() as c:
        return c.execute("INSERT INTO runs (project_id, kind, cobol_file_id, candidate, seed, summary, result, created_at)"
                         " VALUES (?,?,?,?,?,?,?,?)", (pid, kind, fid, label, seed, db.dumps(summary),
                                                       db.dumps(result), db.now())).lastrowid


def list_runs(pid: str) -> list[dict]:
    rows = db.q("SELECT id, kind, cobol_file_id, candidate, seed, summary, created_at FROM runs "
                "WHERE project_id = ? ORDER BY id DESC", (pid,))
    for r in rows:
        r["summary"] = json.loads(r["summary"])
    return rows


def get_run(pid: str, rid: int) -> dict:
    r = db.q1("SELECT * FROM runs WHERE id = ? AND project_id = ?", (rid, pid))
    if not r:
        raise NotFound("run not found")
    r["summary"], r["result"] = json.loads(r["summary"]), json.loads(r["result"])
    return r


__all__ = ["UnsupportedSyntax"]
