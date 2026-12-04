"""Deterministic investigation coverage and source-derived experiments for Lazarus Intelligence.

Coverage is computed from parsed rules, recorded executions, policy runs, solver results, mutation runs and the
investigation's own hypotheses/findings. It guides priorities; it is never evidence of correctness by itself."""
from __future__ import annotations

import itertools
import json
import re
from decimal import Decimal, InvalidOperation

from . import db, service, twin

CMP = re.compile(r"\b([A-Z][A-Z0-9-]*)\s*(>=|<=|>|<|=)\s*(\d+(?:\.\d+)?)\b")


def _d(v) -> Decimal | None:
    try:
        return Decimal(str(v).strip())
    except (InvalidOperation, ValueError):
        return None


def _fields(pid: str, fid: int):
    _, prog = service._cobol(pid, fid)
    lay = twin.input_layout(prog)
    doms = twin.field_domains(prog, lay) if lay else {}
    fields = {f["name"]: f for rec in lay for f in rec["fields"]}
    return prog, lay, doms, fields


def boundaries(rule: dict, fields: dict) -> list[tuple[str, Decimal, list[Decimal]]]:
    """Numeric comparisons in a rule condition -> (field, threshold, [threshold - unit, threshold, threshold + unit])."""
    out = []
    for fld, _op, num in CMP.findall(rule.get("condition") or ""):
        f = fields.get(fld)
        if not f or f["category"] != "numeric":
            continue
        unit = Decimal(1).scaleb(-f["scale"])
        top = Decimal(10 ** f["int_digits"]) - unit
        n = Decimal(num)
        out.append((fld, n, [v for v in (n - unit, n, n + unit) if 0 <= v <= top]))
    return out


def _cats(rule: dict, prog, fields: dict) -> dict[str, list[str]]:
    """Categorical input fields a rule depends on (directly or through 88-level names) -> their valid values."""
    out = {}
    for name in rule.get("fields") or []:
        if name in prog.condition_names:
            base, vals = prog.condition_names[name]
            if base in fields and fields[base]["category"] != "numeric":
                out.setdefault(base, set()).update(v["v"] for v in vals)
        elif name in fields and fields[name]["category"] != "numeric":
            out.setdefault(name, set()).update(fields[name].get("values") or [])
    return {k: sorted(v) for k, v in out.items() if v}


def _inputs_seen(pid: str, fid: int, label: str, sha: str) -> list[dict]:
    rows = db.q("SELECT result FROM runs WHERE project_id = ? AND cobol_file_id = ? AND candidate = ? AND candidate_sha256 = ? ORDER BY id DESC LIMIT 25",
                (pid, fid, label, sha))
    seen = []

    def walk(o):
        if isinstance(o, dict):
            if isinstance(o.get("inputs"), dict):
                seen.append(o["inputs"])
            for v in o.values():
                if isinstance(v, (dict, list)):
                    walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    for r in rows:
        walk(json.loads(r["result"]))
    return seen


def experiments(pid: str, fid: int, rule_ids: list[str] | None = None, max_cases: int = 60) -> list[dict]:
    """Source-derived cases: boundary values of every numeric comparison x combinations of the categorical inputs the rule
    depends on, plus each numeric field's minimum and maximum. All other fields stay at their baselines."""
    prog, lay, doms, fields = _fields(pid, fid)
    if not lay:
        return []
    base = {k: d["baseline"] for k, d in doms.items()}
    rules = [r for r in service.list_rules(pid, fid) if r["kind"] == "decision"]
    if rule_ids:
        rules = [r for r in rules if r["rule_id"] in rule_ids]
    else:
        rules = sorted(rules, key=lambda r: r["criticality"] != "high")[:10]
    cases, seen = [], set()

    def add(vals: dict, why: str):
        key = json.dumps(vals, sort_keys=True)
        if key not in seen and len(cases) < max_cases:
            seen.add(key)
            cases.append({"inputs": vals, "why": why})
    for r in rules:
        cats = _cats(r, prog, fields)
        combos = [dict(zip(cats, vs)) for vs in itertools.product(*cats.values())][:8] if cats else [{}]
        bnds = boundaries(r, fields)
        for combo in combos:
            if not bnds:
                add({**base, **combo}, f"{r['rule_id']} condition combination")
            for fld, n, vals in bnds:
                f = fields[fld]
                for v in vals:
                    add({**base, **combo, fld: format(v, "f")}, f"{r['rule_id']} boundary {fld} {n}")
    for name, f in fields.items():  # numeric extremes (precision / capacity)
        if f["category"] == "numeric":
            unit = Decimal(1).scaleb(-f["scale"])
            for v in (unit, Decimal(10 ** f["int_digits"]) - unit):
                add({**base, name: format(v, "f")}, f"{name} extreme")
    return cases


def run_experiments(pid: str, fid: int, candidate: str, cases: list[dict]) -> dict:
    """Execute source-derived cases on GnuCOBOL and the candidate in one isolated batch; persisted as a 'probe' run."""
    _, prog = service._cobol(pid, fid)
    lay = twin.input_layout(prog)
    batch = [{"id": f"P{i:04d}", "stdin": twin.encode(lay, c["inputs"]), "inputs": c["inputs"], "why": c["why"]} for i, c in enumerate(cases)]
    orig, cand, label, ev = service._execute(pid, fid, candidate, batch)
    by_o, by_c = {r["id"]: r for r in orig["cases"]}, {r["id"]: r for r in cand["cases"]}
    results = []
    for c in batch:
        o, k = by_o[c["id"]], by_c[c["id"]]
        cmp = twin.compare(o, k)
        results.append({"id": c["id"], "origin": "probe", "why": c["why"], "inputs": c["inputs"], "stdin": c["stdin"], "match": cmp["match"], "diffs": cmp["diffs"],
                        "original": {"stdout": o["stdout"], "exit_code": o["exit_code"], "timed_out": o["timed_out"]},
                        "candidate": {"stdout": k["stdout"], "exit_code": k["exit_code"], "timed_out": k["timed_out"]}})
    bad = [r for r in results if not r["match"]]
    summary = {"cases": len(results), "matches": len(results) - len(bad), "mismatches": len(bad), "candidate": label, "target": ev["target"],
               "verdict": "MISMATCH-DETECTED" if bad else "NO-MISMATCH-ON-PROBED-INPUTS"}
    rid = service._save_run(pid, "probe", fid, label, None, summary, {"summary": summary, "results": results}, ev)
    return {"run_id": rid, "summary": summary, "mismatches": bad}


def matrix(pid: str, fid: int, candidate: str, inv_id: int | None = None) -> dict:
    """Coverage matrix for one program and candidate, plus the significant gaps that should be investigated."""
    from . import formal, ghost, mutation, policy
    prog, lay, doms, fields = _fields(pid, fid)
    adapter, code, label = service._candidate(pid, fid, candidate)
    sha = service.sha(code)
    try:
        cov = {r["rule_id"]: r for r in ghost.coverage(pid, fid, candidate)["rules"]}
    except Exception:  # noqa: BLE001 - no behavioural run yet
        cov = {}
    seen = _inputs_seen(pid, fid, label, sha)
    has_runs = bool(db.q1("SELECT 1 FROM runs WHERE project_id = ? AND cobol_file_id = ? AND candidate = ? AND candidate_sha256 = ?", (pid, fid, label, sha)))
    v = formal.latest(pid, fid, sha)
    m = mutation.latest(pid, fid, sha)
    surv = [x for x in (m or {}).get("mutants", []) if x.get("status") == "survived"]
    pol_files = {f["sha256"] for f in service.get_project(pid)["files"] if f["path"].endswith(".json")}
    pol_checked = any(json.loads(r["result"]).get("policy_sha256") in pol_files and any(c["candidate_sha256"] == sha for c in json.loads(r["result"])["candidates"])
                      for r in db.q("SELECT result FROM policy_runs WHERE project_id = ? AND file_id = ?", (pid, fid))) if pol_files else None
    text = ""
    if inv_id:
        text = " ".join(h["statement"] + " " + h["note"] for h in db.q("SELECT statement, note FROM lz_hypotheses WHERE inv_id = ?", (inv_id,)))
        text += " ".join(f["payload"] for f in db.q("SELECT payload FROM lz_findings WHERE inv_id = ?", (inv_id,)))
    reported = {x for x in re.findall(r"BR-\d+", text)}
    rows, gaps = [], []
    for r in service.list_rules(pid, fid):
        if r["kind"] == "domain":
            continue
        g = cov.get(r["rule_id"], {})
        bnds = boundaries(r, fields)
        tested = []
        for fld, n, vals in bnds:
            got = {(_d(i.get(fld))) for i in seen if fld in i}
            tested.append(f"{fld}{n}:{sum(1 for x in vals if x in got)}/{len(vals)}")
        e = r["evidence"]
        rs = [x for x in surv if e["start_line"] <= (x.get("line") or -1) <= e["end_line"]]
        row = {"rule": r["rule_id"], "crit": r["criticality"], "cond": (r["condition"] or r["formula"] or "")[:70], "lines": f"{e['start_line']}-{e['end_line']}",
               "state": g.get("state", "no-evidence"), "boundaries": tested or None, "survivors": len(rs) or None,
               "discussed": r["rule_id"] in reported or None}
        rows.append(row)
        if r["criticality"] == "high":
            if any(t.split(":")[1].split("/")[0] != t.split("/")[1] for t in tested):
                gaps.append({"risk": "high", "gap": f"{r['rule_id']} boundary values not all executed", "rule": r["rule_id"], "detail": tested})
            if row["state"] == "disproven" and r["rule_id"] not in reported:
                gaps.append({"risk": "high", "gap": f"{r['rule_id']} is disproven by recorded runs but not investigated or reported", "rule": r["rule_id"]})
            if rs:
                gaps.append({"risk": "medium", "gap": f"{len(rs)} surviving mutant(s) inside {r['rule_id']}", "rule": r["rule_id"]})
    if not has_runs:
        gaps.insert(0, {"risk": "high", "gap": "candidate has no behavioural evidence at all"})
    if pol_files and not pol_checked:
        gaps.append({"risk": "high", "gap": "approved policy present but this candidate was not checked against it"})
    # evidence already obtained but never reported: deterministic results the investigation has not turned into findings
    if inv_id:
        found = [json.loads(r["payload"]) | {"_cls": r["classification"]} for r in db.q("SELECT payload, classification FROM lz_findings WHERE inv_id = ?", (inv_id,))]
        valid = [x for x in found if x["_cls"] in ("execution-confirmed", "formally-established")]
        if pol_files:
            for r in db.q("SELECT result FROM policy_runs WHERE project_id = ? AND file_id = ? ORDER BY id DESC", (pid, fid)):
                res = json.loads(r["result"])
                mine = next((c for c in res["candidates"] if c["candidate_sha256"] == sha), None) if res.get("policy_sha256") in pol_files else None
                if mine is None:
                    continue  # the latest policy run may be for another candidate; use the latest one for this candidate
                behavioural = any(v.get("claim_type", "behavioral-mismatch") == "behavioral-mismatch" and v.get("candidate") == candidate for v in valid)
                for x in mine["findings"]:
                    cited = any(str(v.get("policy_assertion") or "").split(":")[0].strip() == x["assertion"] and v.get("claim_type") == "policy-violation"
                                for v in valid)
                    # a migration-introduced violation is the same defect as a confirmed behavioural difference; inherited or
                    # unresolved results are only covered by a policy-violation finding (legacy and migration agree there)
                    if x["classification"] != "compliant" and not cited and not (x["classification"] == "migration-defect" and behavioural):
                        gaps.append({"risk": "high", "gap": f"policy engine reports {x['assertion']} as {x['classification']} for this candidate "
                                                            f"(original violations {x.get('original_violations')}, candidate {x.get('candidate_violations')}) "
                                                            "but no validated policy-violation finding reports it", "assertion": x["assertion"]})
                break
        mism = db.q1("SELECT id FROM runs WHERE project_id = ? AND cobol_file_id = ? AND candidate = ? AND candidate_sha256 = ? AND "
                     "(summary LIKE '%MISMATCH-DETECTED%' OR summary LIKE '%\"match\": false%' OR summary LIKE '%\"match\":false%') ORDER BY id DESC LIMIT 1",
                     (pid, fid, label, sha))
        if mism and not any(v.get("claim_type", "behavioral-mismatch") == "behavioral-mismatch" and v.get("candidate") == candidate for v in valid):
            gaps.append({"risk": "high", "gap": f"recorded run {mism['id']} shows a behavioural difference but no validated finding reports it", "run_id": mism["id"]})
    if inv_id:
        for h in db.q("SELECT id, statement FROM lz_hypotheses WHERE inv_id = ? AND status = 'open'", (inv_id,)):
            gaps.append({"risk": "medium", "gap": f"hypothesis H{h['id']} still open: {h['statement'][:100]}"})
    return {"candidate": candidate, "candidate_label": label, "behavioural_runs": has_runs,
            "formal": v and {"status": v["status"], "fresh": v.get("candidate_sha256") == sha},
            "mutation": m and {"counts": m["summary"]["counts"]}, "policy_checked": pol_checked, "rules": rows,
            "gaps": gaps, "note": "coverage guides investigation; it is not proof of correctness"}


def project_gaps(pid: str, inv_id: int | None = None) -> dict:
    """Project-wide gaps: unsupported programs and every (program, candidate) pair."""
    p = service.get_project(pid)
    rep = service.latest_artifact(pid, "autopsy")
    progs = json.loads(rep["content"])["programs"] if rep else []
    out = {"unsupported": [{"file_id": x["file_id"], "blocker": x.get("first_blocker")} for x in progs if not x.get("supported")], "pairs": []}
    supported = [x["file_id"] for x in progs if x.get("supported")]
    cands = [f"file:{f['id']}" for f in p["files"] if f["language"] in ("python", "java")]
    for fid in supported:
        for c in cands or ["generated:python"]:
            try:
                mx = matrix(pid, fid, c, inv_id)
                out["pairs"].append({"file_id": fid, "candidate": c, "gaps": mx["gaps"]})
            except Exception as e:  # noqa: BLE001
                out["pairs"].append({"file_id": fid, "candidate": c, "gaps": [{"risk": "high", "gap": f"coverage unavailable: {str(e)[:120]}"}]})
    out["significant"] = [dict(g, file_id=x["file_id"], candidate=x["candidate"]) for x in out["pairs"] for g in x["gaps"] if g["risk"] == "high"]
    return out
