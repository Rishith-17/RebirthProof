"""Application services: projects, analysis, conversion and Digital Twin runs."""
from __future__ import annotations

import hashlib
import json
import statistics
import uuid

from . import config, db, sandbox, targets, twin
from .autopsy import autopsy, detect_language
from .cobol.lexer import UnsupportedSyntax
from .cobol.parser import parse_program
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
    from . import history
    for rel, text in files:
        history.record_version(pid, None, "source", rel, text, {"trusted": trusted})
    analyze(pid)
    return pid


def create_from_upload(name: str, filename: str, data: bytes) -> dict:
    files, skipped = extract_upload(filename, data)
    pid = create_project(name or filename, files)
    return {"project_id": pid, "files": [f for f, _ in files], "skipped": skipped}


DEMOS = {"wholesale": "Wholesale billing demo (bundled)", "payroll": "Payroll policy demo (bundled)",
         "security": "Security fixtures (bundled, synthetic credentials)",
         "inventory": "Inventory control demo (bundled)"}


def create_demo(name: str = "wholesale") -> dict:
    d = config.SAMPLES_DIR / name
    files = [(p.name, p.read_text(encoding="utf-8")) for p in sorted(d.iterdir()) if p.is_file()]
    return {"project_id": create_project(DEMOS[name], files, trusted=True),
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


def convert(pid: str, fid: int, target: str = "python") -> dict:
    adapter = targets.get(target)
    f, prog = _cobol(pid, fid)
    res = adapter.generate(prog, f["text"])
    meta = {"target": target, "source_sha256": f["sha256"], "translator_version": res["translator_version"],
            "entry": res["entry"]}
    aid = save_artifact(pid, fid, target, res["filename"], res["code"], meta)
    from . import history
    history.record_version(pid, fid, f"candidate:{target}", f"generated:{res['filename']}", res["code"], meta)
    mid = save_artifact(pid, fid, "mapping", res["filename"] + ".map.json", json.dumps(res["mapping"]), meta)
    return {"artifact_id": aid, "mapping_artifact_id": mid, "name": res["filename"], "code": res["code"],
            "mapping": res["mapping"], "source": f["text"], "translator_version": res["translator_version"],
            "target": target}


def _fresh_generated(pid: str, fid: int, target: str) -> dict:
    """Latest generated artifact for target, regenerated if source or translator version changed."""
    adapter = targets.get(target)
    f = file_row(pid, fid)
    a = latest_artifact(pid, target, fid)
    meta = json.loads(a["meta"]) if a else {}
    if not a or meta.get("source_sha256") != f["sha256"] or meta.get("translator_version") != adapter.translator_version:
        a = get_artifact(pid, convert(pid, fid, target)["artifact_id"])
    return a


# ---- Digital Twin (target independent) ------------------------------------------------
def _candidate(pid: str, fid: int, candidate: str):
    """Resolve 'generated' | 'generated:<target>' | 'file:<id>' -> (adapter, code, label)."""
    if candidate == "generated" or candidate.startswith("generated:"):
        target = candidate.partition(":")[2] or "python"
        a = _fresh_generated(pid, fid, target)
        return targets.get(target), a["content"], f"generated:{a['name']}"
    if candidate.startswith("file:"):
        f = file_row(pid, int(candidate[5:]))
        adapter = targets.by_file_language(f["language"])
        if adapter is None:
            raise ValueError("candidate file must be Python or Java")
        return adapter, f["text"], f"file:{f['path']}"
    if candidate.startswith("repair:"):  # versioned repaired candidate (never overwrites the original)
        r = db.q1("SELECT * FROM repairs WHERE id = ? AND project_id = ?", (int(candidate[7:]), pid))
        if not r:
            raise NotFound("repair not found")
        return targets.get(r["target"]), r["code"], f"repair:{r['id']}"
    if candidate.startswith("release:"):  # immutable released artifact (exact content restored from versions)
        r = db.q1("SELECT * FROM releases WHERE id = ? AND project_id = ?", (int(candidate[8:]), pid))
        if not r:
            raise NotFound("release not found")
        v = db.q1("SELECT content, sha256 FROM versions WHERE id = ?", (r["version_id"],))
        if not v or sha(v["content"]) != r["candidate_sha256"]:
            raise RuntimeError("released artifact failed its integrity check")
        return targets.get(r["target"]), v["content"], f"release:{r['id']}"
    if candidate.startswith("accepted:"):
        target = candidate[9:]
        a = db.q1("SELECT * FROM accepted_candidates WHERE project_id = ? AND file_id = ? AND target = ?",
                  (pid, fid, target))
        if not a:
            raise NotFound("no accepted candidate for this target")
        return _candidate(pid, fid, a["candidate"])
    raise ValueError("candidate must be 'generated[:<target>]', 'file:<id>', 'repair:<id>' or 'accepted:<target>'")


def jvm_mode(pid: str, fid: int, candidate: str) -> str:
    """Shared warm JVM only for trusted code: RebirthProof-generated candidates, approved repairs, and
    deterministic repairs/mutants derived from generated code. Uploaded code (and anything derived from it
    that has not been approved) runs in a new JVM process per case."""
    if candidate == "generated" or candidate.startswith("generated:"):
        return "shared"
    if candidate.startswith("release:"):
        r = db.q1("SELECT manifest FROM releases WHERE id = ? AND project_id = ?", (int(candidate[8:]), pid))
        return "shared" if r and json.loads(r["manifest"]).get("jvm_trusted") else "per-case"
    if candidate.startswith("accepted:"):
        a = db.q1("SELECT candidate FROM accepted_candidates WHERE project_id = ? AND file_id = ? AND target = ?",
                  (pid, fid, candidate[9:]))
        return jvm_mode(pid, fid, a["candidate"]) if a and not a["candidate"].startswith("repair:") else "shared" if a else "per-case"
    if candidate.startswith("repair:"):
        r = db.q1("SELECT status, base_candidate FROM repairs WHERE id = ? AND project_id = ?", (int(candidate[7:]), pid))
        if r and r["status"] == "accepted":
            return "shared"
        return jvm_mode(pid, fid, r["base_candidate"]) if r else "per-case"
    return "per-case"


def config_hash(adapter) -> str:
    """Everything (besides sources) that can change a verification result."""
    cfg = {"generator": twin.GENERATOR_VERSION, "translator": adapter.translator_version, "target": adapter.id,
           "cobol_image": sandbox.image_id(config.WORKER_IMAGE),
           "target_image": sandbox.image_id(sandbox.IMAGES[adapter.worker_kind]),
           "limits": [config.CASE_TIMEOUT_S, config.CASE_CPU_S, config.CASE_MEMORY_MB, config.MAX_OUTPUT_BYTES]}
    return sha(json.dumps(cfg, sort_keys=True))


def _execute(pid: str, fid: int, candidate: str, cases: list[dict]):
    trusted = bool(get_project(pid)["trusted"])
    f, _ = _cobol(pid, fid)
    adapter, code, label = _candidate(pid, fid, candidate)
    slim = [{"id": c["id"], "stdin": c["stdin"]} for c in cases]
    orig = sandbox.run_batch("cobol", f["text"], slim, trusted=trusted)
    if orig["compile"] and orig["compile"]["exit_code"] != 0:
        raise RuntimeError("GnuCOBOL compile failed: " + orig["compile"]["stderr"][:1500])
    for c in orig["cases"]:
        c["stdout"] = adapter.normalize_output(c["stdout"])
    mode = jvm_mode(pid, fid, candidate)
    cand = adapter.execute(code, slim, trusted=trusted, jvm_mode=mode)
    if cand.get("compile") and cand["compile"]["exit_code"] != 0:
        raise RuntimeError(f"{adapter.name} compile failed: " + cand["compile"]["stderr"][:1500])
    evidence = {"target": adapter.id, "source_sha256": f["sha256"], "candidate_sha256": sha(code),
                "config_hash": config_hash(adapter), "candidate_label": label, "jvm_mode": mode if adapter.id == "java" else None,
                "toolchain": {"original": orig.get("toolchain"), "candidate": cand.get("toolchain"),
                              "translator_version": adapter.translator_version,
                              "cobol_image_id": orig.get("image_id"), "candidate_image_id": cand.get("image_id")}}
    return orig, cand, label, evidence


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
    orig, cand, label, ev = _execute(pid, fid, candidate, [case])
    o, c = orig["cases"][0], cand["cases"][0]
    result = {"stdin": stdin, "inputs": inputs, "original": o, "candidate": c, "candidate_label": label,
              "isolation": orig.get("isolation"), "target": ev["target"], "evidence": ev, **twin.compare(o, c)}
    result["run_id"] = _save_run(pid, "single", fid, label, None, {"match": result["match"], "target": ev["target"]},
                                 result, ev)
    return result


def run_differential(pid: str, fid: int, candidate: str, seed: int, random_cases: int) -> dict:
    f, prog = _cobol(pid, fid)
    gen = twin.generate_cases(prog, seed=seed, random_cases=max(0, min(random_cases, 500)))
    if not gen["cases"]:
        raise ValueError("program has no ACCEPT input; nothing to drive")
    orig, cand, label, ev = _execute(pid, fid, candidate, gen["cases"])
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
               "candidate": label, "target": ev["target"],
               "headline": head and {k: head[k] for k in ("id", "inputs", "diffs", "stdin")},
               "verdict": "EQUIVALENT-ON-TESTED-INPUTS" if not mismatches else "MISMATCH-DETECTED"}
    out = {"summary": summary, "domains": gen["domains"], "layout": gen["layout"], "mismatches": mismatches[:500],
           "results": results, "evidence": ev}
    out["run_id"] = _save_run(pid, "differential", fid, label, seed, summary, out, ev)
    return out


def _save_run(pid, kind, fid, label, seed, summary, result, ev) -> int:
    from . import history
    with db.tx() as c:
        rid = c.execute(
            "INSERT INTO runs (project_id, kind, cobol_file_id, candidate, seed, summary, result, created_at, target,"
            " toolchain, source_sha256, candidate_sha256, config_hash) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (pid, kind, fid, label, seed, db.dumps(summary), db.dumps(result), db.now(), ev["target"],
             db.dumps(ev["toolchain"]), ev["source_sha256"], ev["candidate_sha256"], ev["config_hash"])).lastrowid
    history.audit(pid, f"run.{kind}", f"run:{rid}", "system", {"candidate": label, "candidate_sha256": ev["candidate_sha256"],
                                                                "config_hash": ev["config_hash"],
                                                                "verdict": summary.get("verdict", summary.get("match"))})
    return rid


def _staleness(pid: str, r: dict) -> list[str]:
    """Reasons a recorded result no longer reflects current source/configuration ([] = current)."""
    if not r.get("target"):
        return ["recorded before target-aware evidence (Phase 1)"]
    reasons = []
    f = db.q1("SELECT sha256 FROM files WHERE id = ? AND project_id = ?", (r["cobol_file_id"], pid))
    if not f or f["sha256"] != r["source_sha256"]:
        reasons.append("COBOL source changed")
    adapter = targets.REGISTRY.get(r["target"])
    if adapter is None:
        return reasons + ["target no longer registered"]
    if r["config_hash"] != config_hash(adapter):
        reasons.append("translator, generator, worker image or limits changed")
    if r["candidate"].startswith("generated:"):
        a = latest_artifact(pid, r["target"], r["cobol_file_id"])
        if not a or a["sha256"] != r["candidate_sha256"]:
            reasons.append("generated code superseded")
    return reasons


def list_runs(pid: str) -> list[dict]:
    rows = db.q("SELECT id, kind, cobol_file_id, candidate, seed, summary, created_at, target, toolchain, source_sha256,"
                " candidate_sha256, config_hash FROM runs WHERE project_id = ? ORDER BY id DESC", (pid,))
    for r in rows:
        r["summary"] = json.loads(r["summary"])
        r["toolchain"] = json.loads(r["toolchain"]) if r["toolchain"] else None
        r["stale_reasons"] = _staleness(pid, r)
        r["stale"] = bool(r["stale_reasons"])
    return rows


def get_run(pid: str, rid: int) -> dict:
    r = db.q1("SELECT * FROM runs WHERE id = ? AND project_id = ?", (rid, pid))
    if not r:
        raise NotFound("run not found")
    r["summary"], r["result"] = json.loads(r["summary"]), json.loads(r["result"])
    r["toolchain"] = json.loads(r["toolchain"]) if r["toolchain"] else None
    r["stale_reasons"] = _staleness(pid, r)
    r["stale"] = bool(r["stale_reasons"])
    return r


def target_evidence(pid: str, fid: int) -> list[dict]:
    """Per target: capabilities, latest generated artifact and latest current (non-stale) differential verdict."""
    out = []
    runs = [r for r in list_runs(pid) if r["kind"] == "differential" and r["cobol_file_id"] == fid]
    for cap in targets.catalogue():
        row = dict(cap)
        if cap["id"] in targets.REGISTRY:
            a = latest_artifact(pid, cap["id"], fid)
            row["artifact"] = a and {"id": a["id"], "name": a["name"], "sha256": a["sha256"], **json.loads(a["meta"])}
            gen = [r for r in runs if r["target"] == cap["id"] and r["candidate"].startswith("generated:")]
            row["latest_verification"] = gen[0] and {k: gen[0][k] for k in ("id", "summary", "stale", "stale_reasons",
                                                                            "toolchain", "created_at")} if gen else None
        out.append(row)
    return out


# ---- benchmark --------------------------------------------------------------------------
def _stats(xs: list[float]) -> dict | None:
    if not xs:
        return None
    s = sorted(xs)
    return {"n": len(s), "min": round(s[0], 3), "median": round(statistics.median(s), 3),
            "p95": round(s[min(len(s) - 1, int(0.95 * len(s)))], 3), "max": round(s[-1], 3)}


JAVA_WARMUP_CASES = 50


def run_benchmark(pid: str, fid: int, target_ids: list[str], repeats: int, seed: int = 20261130) -> dict:
    """Same case set for every subject; repeated container runs. Every number below is measured, none estimated."""
    if not 1 <= repeats <= 5:
        raise ValueError("repeats must be 1..5")
    f, prog = _cobol(pid, fid)
    trusted = bool(get_project(pid)["trusted"])
    cases = [{"id": c["id"], "stdin": c["stdin"]} for c in twin.generate_cases(prog, seed=seed)["cases"]]
    subjects = [("cobol", None, f["text"])]
    for t in target_ids:
        adapter = targets.get(t)
        subjects.append((t, adapter, _fresh_generated(pid, fid, t)["content"]))
    report = {"cases_per_run": len(cases), "repeats": repeats, "seed": seed, "subjects": {},
              "definitions": {
                  "host_wall_ms": "host wall time of one `docker run` (create, start, compile, all cases, teardown)",
                  "container_roundtrip_ms": "host wall time of a locked-down `docker run` of the same image whose "
                                            "driver exits immediately (create + start + teardown, no code run)",
                  "clocks": "host_wall_ms and container_roundtrip_ms use the host clock; compile/case/driver times "
                            "use the container clock (Docker VM), which can drift from the host clock, so the two "
                            "are not subtracted",
                  "compile_ms": "cobc or javac wall time inside the container; null for Python (no separate step)",
                  "case_latency_ms": "cobol/python: per-case fresh process (spawn + run); java: per-case invocation "
                                     f"inside one warm JVM, excluding the first {JAVA_WARMUP_CASES} cases of each JVM",
                  "first_case_ms": "first case of the run (cold JVM / cold process)",
                  "peak_rss_kb": "max resident set size from wait4 of compile process and of execution process(es)"}}
    for name, adapter, code in subjects:
        runs = []
        for _ in range(repeats):
            roundtrip = sandbox.container_roundtrip_ms("cobol" if adapter is None else adapter.worker_kind)
            res = (sandbox.run_batch("cobol", code, cases, trusted=trusted) if adapter is None
                   else adapter.execute(code, cases, trusted=trusted, jvm_mode="shared"))
            lat = [c["duration_ms"] for c in res["cases"]]
            warm = lat[JAVA_WARMUP_CASES:] if name == "java" else lat
            comp = res.get("compile")
            exec_rss = ([j["max_rss_kb"] for j in res.get("jvm", [])] if name == "java"
                        else [c.get("max_rss_kb", 0) for c in res["cases"]])
            runs.append({"host_wall_ms": res.get("host_wall_ms"), "driver_elapsed_ms": res.get("driver_elapsed_ms"),
                         "container_roundtrip_ms": roundtrip,
                         "compile_ms": comp and comp.get("duration_ms"),
                         "compile_peak_rss_kb": comp and comp.get("max_rss_kb"),
                         "exec_peak_rss_kb": max(exec_rss) if exec_rss else None,
                         "first_case_ms": lat[0] if lat else None, "case_latency_ms": _stats(warm),
                         "failed_cases": sum(1 for c in res["cases"] if c["exit_code"] not in (0,) or c["timed_out"]),
                         "toolchain": res.get("toolchain"), "isolation": res.get("isolation")})
        agg = {k: _stats([r[k] for r in runs if r[k] is not None])
               for k in ("host_wall_ms", "container_roundtrip_ms", "driver_elapsed_ms", "compile_ms", "first_case_ms", "exec_peak_rss_kb",
                         "compile_peak_rss_kb")}
        agg["case_latency_median_ms"] = _stats([r["case_latency_ms"]["median"] for r in runs if r["case_latency_ms"]])
        report["subjects"][name] = {"runs": runs, "aggregate": agg}
    ch = sha(json.dumps({t: config_hash(targets.get(t)) for t in target_ids}, sort_keys=True))
    with db.tx() as c:
        report["benchmark_id"] = c.execute("INSERT INTO benchmarks (project_id, file_id, config_hash, result, created_at)"
                                           " VALUES (?,?,?,?,?)", (pid, fid, ch, db.dumps(report), db.now())).lastrowid
    return report


def list_benchmarks(pid: str) -> list[dict]:
    rows = db.q("SELECT * FROM benchmarks WHERE project_id = ? ORDER BY id DESC", (pid,))
    for r in rows:
        r["result"] = json.loads(r["result"])
    return rows


__all__ = ["UnsupportedSyntax"]
