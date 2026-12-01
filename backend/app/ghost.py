"""Ghost Rule Detector: per-rule evidence states for one candidate.

States: disproven > missing > formally-verified > tested > mapped > unsupported > discovered.
* mapped            candidate source location linked to the rule (translator mapping or literal match). NOT behavioural evidence.
* tested            every reachable outcome of the rule exercised by real differential cases that matched GnuCOBOL,
                    and no mismatching case implicates the rule.
* formally-verified the bounded Z3 check returned UNSAT for this exact candidate (within its declared domain).
* disproven         a mismatch (concrete, or SAT validated by execution) sits on this rule's decision boundary.
* missing           mismatches occur where the rule executes and changes a differing output, and none of the
                    rule's literal values can be found in the candidate (behaviour likely absent).
* unsupported       the symbolic engine could not model the program and no test evidence exists.
Coverage and implication use the independent COBOL interpreter (app/verify/cobol_sym.py) on each concrete case
plus a static def-use map from DISPLAYed output keys back to the fields that feed them."""
from __future__ import annotations

import json
import re

from . import db, formal, hunt, service, twin

ASSIGN = re.compile(r"(?:\bTO|\bCOMPUTE|\bGIVING)\s+([A-Z0-9][A-Z0-9-]*)")


def _latest_behavioural(pid, fid, label, sha):
    """Latest hunt/differential run for this exact candidate content (any label, e.g. a release of the same code)."""
    best = db.q1("SELECT id, kind, result, candidate_sha256 FROM runs WHERE project_id = ? AND cobol_file_id = ? AND"
                 " kind IN ('hunt', 'differential') AND candidate_sha256 = ? ORDER BY id DESC LIMIT 1", (pid, fid, sha))
    return (best["id"], best["kind"], json.loads(best["result"])) if best else (None, None, None)


def _literals(rule) -> set[str]:
    lits = {str(b["value"]) for b in rule["boundaries"] if b.get("kind") != "literal"}
    text = " ".join(rule["actions"] + rule["else_actions"]) + " " + (rule["formula"] or "")
    lits |= set(re.findall(r"(?<![\w.-])(\d+\.\d+|\d{2,})(?![\w])", text))
    return {x for x in lits if x not in ("0", "1")}


def _mapping(pid, fid, label, code, rule, adapter_id):
    if label.startswith("generated:"):
        rows = [m for m in db.q("SELECT content, meta FROM artifacts WHERE project_id = ? AND kind = 'mapping' AND"
                                " file_id = ? ORDER BY id DESC", (pid, fid))
                if json.loads(m["meta"]).get("target") == adapter_id]
        if rows:
            s = rule["evidence"]["start_line"]
            spans = [m.get("target") or m.get(adapter_id) for m in json.loads(rows[0]["content"])
                     if m["cobol"][0] <= s <= m["cobol"][1] and m["kind"] not in ("PARAGRAPH", "DATA")]
            if spans:
                return {"method": "translator-mapping", "lines": sorted(spans, key=lambda x: x[1] - x[0])[:1]}
    lits = _literals(rule)
    hits = [[i, i] for i, ln in enumerate(code.splitlines(), 1)
            if any(re.search(rf"(?<![\w.]){re.escape(x)}(?![\w])", ln) for x in lits)]
    if hits:
        return {"method": "literal-match (heuristic)", "lines": hits[:5], "literals": sorted(lits)}
    return None


def output_sources(prog) -> dict[str, set]:
    """Static def-use: output KEY -> COBOL fields whose values are displayed under that key."""
    out: dict[str, set] = {}

    def flat(stmts):
        for s in stmts:
            yield s
            for key in ("then", "else", "body"):
                yield from flat(s.get(key) or [])
            for w in s.get("whens") or []:
                yield from flat(w["body"])
            if s.get("other"):
                yield from flat(s["other"]["body"])

    for p in prog.paragraphs:
        last_move: dict[str, str] = {}
        for s in flat(p["body"]):
            if s["k"] == "MOVE" and s["src"]["k"] == "ref":
                for d in s["dst"]:
                    last_move[d["name"]] = s["src"]["name"]
            if s["k"] == "DISPLAY" and len(s["items"]) == 2 and s["items"][0]["k"] == "str" \
                    and s["items"][0]["v"].endswith("=") and s["items"][1]["k"] == "ref":
                f = s["items"][1]["name"]
                out.setdefault(s["items"][0]["v"][:-1], set()).update({f, last_move.get(f, f)})
    return out


def _paths_to(prog):
    """COBOL line of each COMPUTE -> enclosing decision outcomes [(line, outcome)]."""
    res = {}

    def walk(stmts, path):
        for s in stmts:
            if s["k"] == "COMPUTE":
                res[s["loc"][0]] = list(path)
            for key, o in (("then", True), ("else", False)):
                if s.get(key):
                    walk(s[key], path + [(s["loc"][0], o)])
            for w in s.get("whens") or []:
                walk(w["body"], path + [(w["loc"][0], True)])
            if s.get("other"):
                walk(s["other"]["body"], path + [(s["other"]["loc"][0], True)])
            if s["k"] == "PERFORM" and s.get("body"):
                walk(s["body"], path)

    for p in prog.paragraphs:
        walk(p["body"], [])
    return res


def coverage(pid: str, fid: int, candidate: str) -> dict:
    f, prog = service._cobol(pid, fid)
    adapter, code, label = service._candidate(pid, fid, candidate)
    sha = service.sha(code)
    rules = service.list_rules(pid, fid)
    run_id, kind, beh = _latest_behavioural(pid, fid, label, sha)
    ver = formal.latest(pid, fid, sha)
    sources = output_sources(prog)
    calc_paths = _paths_to(prog)
    covered: dict[int, dict] = {}
    implicated: dict[str, list] = {}
    failing: dict[str, list] = {}

    def executed(rule, events: dict) -> bool:
        line = rule["evidence"]["start_line"]
        if rule["kind"] == "calculation":
            path = calc_paths.get(line)
            return path is not None and all(events.get(ln) == o for ln, o in path)
        return events.get(line) is True

    def implicate(case_id, stdin, diff_keys, on_boundary_rules):
        tr = hunt.cobol_trace(prog, stdin)
        if tr is None:
            return
        ev = {ln: b for ln, b in tr}
        fields = set().union(*[sources.get(k, set()) for k in diff_keys]) if diff_keys else set()
        for r in rules:
            assigns = set(ASSIGN.findall(" ".join(r["actions"])))
            if executed(r, ev) and assigns & fields:
                implicated.setdefault(r["rule_id"], []).append(case_id)
        for rid in on_boundary_rules:
            failing.setdefault(rid, []).append(case_id)

    if beh:
        bad = {x["id"]: x for x in beh.get("findings", beh.get("mismatches", []))}
        for r in beh["results"]:
            ok = (r.get("outcome") == "match") if "outcome" in r else r.get("match")
            stdin = r.get("stdin") or bad.get(r["id"], {}).get("stdin")
            if not ok or stdin is None:
                continue
            tr = hunt.cobol_trace(prog, stdin)
            for line, b in tr or []:
                covered.setdefault(line, {True: [], False: []})[b].append(r["id"])
        for x in list(bad.values())[:200]:
            if x.get("outcome", "behavioral-mismatch") != "behavioral-mismatch":
                continue
            rs = x.get("rules") or hunt.affected_rules(rules, hunt.cobol_trace(prog, x["stdin"]), x["inputs"])
            implicate(x["id"], x["stdin"], [d["key"] for d in x["diffs"]], [y["rule_id"] for y in rs if y["on_boundary"]])
    if ver and ver.get("status") == "SAT" and ver.get("counterexample", {}).get("validation", {}).get("confirmed"):
        ce = ver["counterexample"]
        rs = hunt.affected_rules(rules, hunt.cobol_trace(prog, ce["stdin"]), ce["inputs"])
        implicate("SMT", ce["stdin"], [d["key"] for d in ce["validation"]["diffs"]],
                  [y["rule_id"] for y in rs if y["on_boundary"]])
    never = {(x["line"], x["outcome"]) for x in (ver or {}).get("unreachable_outcomes", {}).get("never_taken", [])}
    verified = bool(ver and ver.get("status") == "UNSAT")
    out = []
    for r in rules:
        line = r["evidence"]["start_line"]
        cov = covered.get(line, {True: [], False: []})
        m = _mapping(pid, fid, label, code, r, adapter.id)
        lits = _literals(r)
        flags = []
        if r["kind"] in ("decision", "loop"):
            for o in (True, False):
                if (line, o) in never:
                    flags.append(f"unreachable {'TRUE' if o else 'FALSE'} outcome (Z3, declared domain)")
                elif not cov[o]:
                    flags.append(f"{'TRUE' if o else 'FALSE'} outcome not exercised by matching tests")
            tested = bool(beh) and all(cov[o] or (line, o) in never for o in (True, False)) and (cov[True] or cov[False])
        elif r["kind"] == "default":
            tested = bool(cov[True])
        elif r["kind"] == "calculation":
            path = calc_paths.get(line, [])
            tested = bool(beh) and bool(covered) and all(covered.get(ln, {True: [], False: []})[o] for ln, o in path)
        else:  # 88-level domain rules: tested through the decisions that use the condition-name
            cname = (r["condition_english"] or "").split(":")[0]
            users = [x for x in rules if x["kind"] == "decision" and cname in x["fields"]]
            tested = bool(users) and all(covered.get(u["evidence"]["start_line"]) for u in users)
        if r["kind"] == "decision" and _evaluate_without_other(prog, line):
            flags.append("EVALUATE without WHEN OTHER (no default branch)")
        if r["rule_id"] in implicated and r["rule_id"] not in failing:
            flags.append(f"executes in {len(implicated[r['rule_id']])} mismatching case(s) and feeds a differing output")
        if m is None:
            flags.append("no candidate mapping" + ("" if lits else " (rule has no literal to search for)"))
        if r["rule_id"] in failing:
            state = "disproven"
        elif r["rule_id"] in implicated and m is None and lits:
            state = "missing"
        elif verified:
            state = "formally-verified"
        elif tested and r["rule_id"] not in implicated:
            state = "tested"
        elif m:
            state = "mapped"
        elif ver and ver.get("status") == "UNSUPPORTED" and not (cov[True] or cov[False]):
            state = "unsupported"
        elif lits and not (cov[True] or cov[False]):
            state = "missing"
        else:
            state = "discovered"
        chain = {"cobol": r["evidence"], "candidate": m, "behavioural_run": run_id and {"run_id": run_id, "kind": kind},
                 "covering_cases": {"true": cov[True][:5], "false": cov[False][:5],
                                    "true_total": len(cov[True]), "false_total": len(cov[False])},
                 "failing_cases": failing.get(r["rule_id"], [])[:5],
                 "implicating_cases": implicated.get(r["rule_id"], [])[:5],
                 "formal": ver and {"verification_id": ver["verification_id"], "status": ver["status"]}}
        out.append({"rule_id": r["rule_id"], "kind": r["kind"], "category": r["category"],
                    "condition": r["condition"] or r["formula"], "criticality": r["criticality"], "state": state,
                    "flags": flags, "evidence_chain": chain, "review_status": r["review_status"]})
    counts: dict[str, int] = {}
    for x in out:
        counts[x["state"]] = counts.get(x["state"], 0) + 1
    return {"candidate": label, "target": adapter.id, "candidate_sha256": sha, "rules": out, "counts": counts,
            "inputs": {"behavioural_run": run_id, "verification": ver and ver["verification_id"]},
            "note": "A source mapping alone is never counted as behavioural verification."}


def _evaluate_without_other(prog, line) -> bool:
    def walk(stmts):
        for s in stmts:
            if s["k"] == "EVALUATE" and any(w["loc"][0] == line for w in s["whens"]):
                return s["other"] is None
            for key in ("then", "else", "body"):
                if s.get(key) and walk(s[key]):
                    return True
            for w in s.get("whens") or []:
                if walk(w["body"]):
                    return True
        return False
    return any(walk(p["body"]) for p in prog.paragraphs)


__all__ = ["coverage", "twin"]
