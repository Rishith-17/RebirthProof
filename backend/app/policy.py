"""Legacy Bug Investigator: evaluate original and migrated programs against INDEPENDENT executable
business-policy assertions and classify each finding:

  inherited-legacy-defect     original violates policy and the candidate reproduces the original exactly
  migration-defect            original complies, candidate violates
  approved-intentional-change original violates, candidate complies, and a business owner approved the change
  unresolved                  any other disagreement (incl. unapproved behaviour changes)
  compliant                   neither violates

Assertion language (parsed with `ast`, never eval'd): and/or/not, comparisons, + - *, numbers,
strings, names (input fields / output keys with '-' -> '_'), round2(x), min(a, b), max(a, b), abs(x)."""
from __future__ import annotations

import ast
import json
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from . import db, service, twin

FUNCS = {"round2": lambda x: x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
         "min": min, "max": max, "abs": abs}


class PolicyError(ValueError):
    pass


def _value(v: str):
    v = v.strip()
    try:
        return Decimal(v)
    except InvalidOperation:
        return v


def env_for(inputs: dict, stdout: str) -> dict:
    env = {}
    for k, v in inputs.items():
        env[k.replace("-", "_")] = _value(str(v))
    for k, v in twin.parse_kv(stdout).items():
        env[k.replace("-", "_")] = _value(v)
    return env


def evaluate(expr: str, env: dict):
    tree = ast.parse(expr, mode="eval")

    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.BoolOp):
            vals = [ev(v) for v in n.values]
            return all(vals) if isinstance(n.op, ast.And) else any(vals)
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.Not):
            return not ev(n.operand)
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
            return -ev(n.operand)
        if isinstance(n, ast.Compare):
            left = ev(n.left)
            for op, r in zip(n.ops, n.comparators):
                right = ev(r)
                if type(left) is not type(right) and not (isinstance(left, Decimal) and isinstance(right, Decimal)):
                    return False  # e.g. comparing a missing/non-numeric output: assertion not satisfied
                ok = {ast.Eq: left == right, ast.NotEq: left != right, ast.Lt: left < right, ast.LtE: left <= right,
                      ast.Gt: left > right, ast.GtE: left >= right}.get(type(op))
                if ok is None:
                    raise PolicyError("unsupported comparison")
                if not ok:
                    return False
                left = right
            return True
        if isinstance(n, ast.BinOp) and type(n.op) in (ast.Add, ast.Sub, ast.Mult):
            a, b = ev(n.left), ev(n.right)
            if not (isinstance(a, Decimal) and isinstance(b, Decimal)):
                raise PolicyError("arithmetic on non-numbers")
            return a + b if isinstance(n.op, ast.Add) else a - b if isinstance(n.op, ast.Sub) else a * b
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float, str)) and not isinstance(n.value, bool):
            return Decimal(str(n.value)) if not isinstance(n.value, str) else n.value
        if isinstance(n, ast.Name):
            if n.id not in env:
                return None
            return env[n.id]
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in FUNCS and not n.keywords:
            args = [ev(a) for a in n.args]
            if any(not isinstance(a, Decimal) for a in args):
                raise PolicyError(f"{n.func.id} needs numbers")
            return FUNCS[n.func.id](*args)
        raise PolicyError(f"unsupported policy syntax: {type(n).__name__}")
    return ev(tree)


ALLOWED_NODES = (ast.Expression, ast.BoolOp, ast.And, ast.Or, ast.UnaryOp, ast.Not, ast.USub, ast.Compare, ast.Eq,
                 ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.BinOp, ast.Add, ast.Sub, ast.Mult, ast.Constant,
                 ast.Name, ast.Load, ast.Call)


def load_policy(text: str) -> dict:
    p = json.loads(text)
    for a in p["assertions"]:
        for k in ("when", "expect"):
            for node in ast.walk(ast.parse(a[k], mode="eval")):  # static whitelist check; nothing is executed
                if not isinstance(node, ALLOWED_NODES):
                    raise PolicyError(f"{a['id']}.{k}: unsupported syntax {type(node).__name__}")
                if isinstance(node, ast.Call) and not (isinstance(node.func, ast.Name) and node.func.id in FUNCS):
                    raise PolicyError(f"{a['id']}.{k}: only {sorted(FUNCS)} may be called")
    return p


def check(policy: dict, cases: list[dict], outputs: list[str]) -> dict:
    out = {}
    for a in policy["assertions"]:
        applicable, violations = 0, []
        for c, stdout in zip(cases, outputs):
            env = env_for(c["inputs"], stdout)
            try:
                if not evaluate(a["when"], env):
                    continue
                applicable += 1
                if not evaluate(a["expect"], env):
                    violations.append(c["id"])
            except (PolicyError, TypeError, InvalidOperation):
                continue
        out[a["id"]] = {"applicable": applicable, "violations": len(violations), "violating_cases": violations[:20]}
    return out


def _policy_file(pid: str, fid: int | None):
    """Latest APPROVED registered policy version (Policy Manager) if any; otherwise the project's policy file."""
    from .policymgr import active
    v = active(pid)
    if v:
        return {"path": f"policy-registry:{v['policy_id']}@v{v['version']}", "sha256": v["sha256"], "text": v["content"],
                "version": v["version"], "policy_version_id": v["id"]}
    files = [f for f in service.get_project(pid)["files"] if f["path"].endswith(".json")]
    if not files:
        raise ValueError("project has no approved policy (.json) file")
    return service.file_row(pid, files[0]["id"])


def approval_subject(assertion_id: str, candidate_sha: str) -> str:
    return f"policy:{assertion_id}:{candidate_sha}"


def run(pid: str, fid: int, candidates: list[str], seed: int = 20261130) -> dict:
    f, prog = service._cobol(pid, fid)
    pf = _policy_file(pid, fid)
    policy = load_policy(pf["text"])
    gen = twin.generate_cases(prog, seed=seed, random_cases=50)
    cases = gen["cases"]
    slim = [{"id": c["id"], "stdin": c["stdin"]} for c in cases]
    from . import sandbox
    orig = sandbox.run_batch("cobol", f["text"], slim, trusted=bool(service.get_project(pid)["trusted"]))
    o_out = [c["stdout"] for c in orig["cases"]]
    o_res = check(policy, cases, o_out)
    report = {"policy_id": policy["policy_id"], "policy_sha256": pf["sha256"], "policy_file": pf["path"],
              "policy_version": pf.get("version"),
              "cases": len(cases), "case_set_sha256": gen.get("case_set_sha256"),
              "original": {"source_sha256": f["sha256"], "results": o_res}, "candidates": []}
    for cand in candidates:
        adapter, code, label = service._candidate(pid, fid, cand)
        csha = service.sha(code)
        res = adapter.execute(code, slim, jvm_mode=service.jvm_mode(pid, fid, cand))
        c_out = [c["stdout"] for c in res["cases"]]
        c_res = check(policy, cases, c_out)
        findings = []
        for a in policy["assertions"]:
            aid = a["id"]
            app_ids = {c["id"] for c, so in zip(cases, o_out)}
            same = sum(1 for x, y in zip(o_out, c_out) if x == y)
            identical_applicable = all(x == y for c, x, y in zip(cases, o_out, c_out)
                                       if _applies(a, c, x) or _applies(a, c, y))
            ov, cv = o_res[aid]["violations"], c_res[aid]["violations"]
            approval = db.q1("SELECT * FROM approvals WHERE project_id = ? AND subject = ? AND decision = 'approve'"
                             " ORDER BY id DESC LIMIT 1", (pid, approval_subject(aid, csha)))
            if ov == 0 and cv == 0:
                cls = "compliant"
            elif ov > 0 and identical_applicable and cv == ov:
                cls = "inherited-legacy-defect"
            elif ov == 0 and cv > 0:
                cls = "migration-defect"
            elif ov > 0 and cv == 0:
                cls = "approved-intentional-change" if approval else "unresolved"
            else:
                cls = "unresolved"
            findings.append({"assertion": aid, "statement": a["statement"], "classification": cls,
                             "original_violations": ov, "candidate_violations": cv,
                             "applicable": o_res[aid]["applicable"], "outputs_identical_where_applicable": identical_applicable,
                             "example_cases": o_res[aid]["violating_cases"][:3] or c_res[aid]["violating_cases"][:3],
                             "approval": approval and {k: approval[k] for k in ("id", "approver", "role", "note", "created_at")},
                             "needs_business_owner_approval": cls == "unresolved" and ov > 0 and cv == 0})
            _ = (app_ids, same)
        report["candidates"].append({"candidate": label, "target": adapter.id, "candidate_sha256": csha,
                                     "results": c_res, "findings": findings,
                                     "matches_original_cases": sum(1 for x, y in zip(o_out, c_out) if x == y)})
    report["examples"] = {c["id"]: {"inputs": c["inputs"], "original": so} for c, so in zip(cases, o_out)
                          if any(c["id"] in r["violating_cases"] for r in o_res.values())}
    report["examples"] = dict(list(report["examples"].items())[:5])
    with db.tx() as c:
        report["policy_run_id"] = c.execute("INSERT INTO policy_runs (project_id, file_id, policy_sha256, result,"
                                            " created_at) VALUES (?,?,?,?,?)",
                                            (pid, fid, pf["sha256"], db.dumps(report), db.now())).lastrowid
    return report


def _applies(a, case, stdout) -> bool:
    try:
        return bool(evaluate(a["when"], env_for(case["inputs"], stdout)))
    except (PolicyError, TypeError, InvalidOperation):
        return False


def approve_change(pid: str, assertion_id: str, candidate_sha: str, approver: str, role: str, note: str) -> dict:
    """Business-owner approval of an intentional policy correction (explicit; never automatic)."""
    if role != "business-owner":
        raise ValueError("only a business-owner may approve an intentional policy change")
    if not approver.strip() or not note.strip():
        raise ValueError("approver and justification note are required")
    with db.tx() as c:
        aid = c.execute("INSERT INTO approvals (project_id, subject, subject_sha256, decision, approver, role, note,"
                        " created_at) VALUES (?,?,?,?,?,?,?,?)",
                        (pid, approval_subject(assertion_id, candidate_sha), candidate_sha, "approve", approver[:120],
                         role, note[:2000], db.now())).lastrowid
    from . import history
    history.audit(pid, "policy.intentional-change-approved", approval_subject(assertion_id, candidate_sha), approver,
                  {"role": role, "note": note[:300]})
    return {"approval_id": aid}


def propose_correction(pid: str, fid: int, base: str, assertion_id: str) -> dict:
    """Create a versioned candidate applying the policy's suggested literal correction (still needs approval)."""
    policy = load_policy(_policy_file(pid, fid)["text"])
    a = next(x for x in policy["assertions"] if x["id"] == assertion_id)
    sc = a.get("suggested_correction")
    if not sc:
        raise ValueError("assertion has no suggested correction")
    adapter, code, label = service._candidate(pid, fid, base)
    import re
    pat = re.compile(rf"(['\"]){re.escape(sc['literal_from'])}\1")
    if len(pat.findall(code)) != 1:
        raise ValueError("correction literal not found exactly once in candidate")
    new = pat.sub(lambda m: f"{m.group(1)}{sc['literal_to']}{m.group(1)}", code)
    import difflib
    patch = "".join(difflib.unified_diff(code.splitlines(True), new.splitlines(True), f"a/{label}", "b/policy-correction"))
    with db.tx() as c:
        rid = c.execute("INSERT INTO repairs (project_id, file_id, base_candidate, base_sha256, target, attempt, method,"
                        " patch, code, code_sha256, status, evidence, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (pid, fid, base, service.sha(code), adapter.id, 1, "policy-correction", patch, new,
                         service.sha(new), "awaiting-business-approval",
                         db.dumps({"assertion": assertion_id, "intent": "intentional deviation from legacy behaviour"}),
                         db.now())).lastrowid
    return {"repair_id": rid, "candidate": f"repair:{rid}", "candidate_sha256": service.sha(new), "patch": patch}
