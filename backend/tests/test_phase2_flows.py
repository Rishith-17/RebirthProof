"""Phase 2 workflows: bug hunting, self-healing, ghost rules, legacy policy, mutation, passport, hardening."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from app import (ai, config, ghost, hunt, mutate, mutation, passport, policy, repair, sandbox, service,
                 targets)
from conftest import COBOL_SRC, needs_java

ROOT = Path(__file__).resolve().parents[2]
DEMO = {"IN-CUST-TYPE": "S", "IN-QTY": "100", "IN-UNIT-PRICE": "100.00", "IN-TAX-FLAG": "N", "IN-FREIGHT-FLAG": "N"}


def _demo(name="wholesale"):
    d = service.create_demo(name)
    pid = d["project_id"]
    return pid, {f["path"]: f["id"] for f in service.get_project(pid)["files"]}


# ---- hardening ---------------------------------------------------------------------------
def test_image_id_is_not_cached(monkeypatch):
    assert not hasattr(sandbox.image_id, "cache_info")
    a = targets.get("python")
    monkeypatch.setattr(sandbox, "image_id", lambda img: "sha256:one")
    h1 = service.config_hash(a)
    monkeypatch.setattr(sandbox, "image_id", lambda img: "sha256:two")
    assert service.config_hash(a) != h1  # rebuilt worker => evidence marked stale immediately


@needs_java
def test_java_static_state_does_not_leak_between_cases():
    code = ("import java.io.*;\npublic class Leak {\n  static int counter = 0;\n"
            "  public static void main(String[] a) { counter++; System.out.print(\"N=\" + counter); }\n}\n")
    res = sandbox.run_batch("java", code, [{"id": str(i), "stdin": ""} for i in range(5)], main_class="Leak")
    assert [c["stdout"] for c in res["cases"]] == ["N=1"] * 5


def test_outcome_classification_is_distinct():
    ok = {"stdout": "A", "exit_code": 0, "timed_out": False}
    assert hunt.classify(ok, {"stdout": "A", "exit_code": 0}) == "match"
    assert hunt.classify(ok, {"stdout": "B", "exit_code": 0}) == "behavioral-mismatch"
    assert hunt.classify(ok, {"stdout": "", "exit_code": 1, "stderr": "Traceback"}) == "execution-error"
    assert hunt.classify(ok, {"stdout": "", "exit_code": -9, "timed_out": True}) == "timeout"
    assert hunt.classify(ok, {"stdout": "", "exit_code": 1, "stderr": "RUNTIME-ERROR: x"}) == "unsupported-semantics"
    assert hunt.classify({**ok, "exit_code": 2}, {"stdout": "A", "exit_code": 0}) == "original-error"


def test_hypothesis_generation_is_reproducible():
    from app.cobol.parser import parse_program
    p = parse_program(COBOL_SRC)
    a, b = hunt.build_cases(p, 5, 10, 40), hunt.build_cases(p, 5, 10, 40)
    assert a["case_set_sha256"] == b["case_set_sha256"]
    assert {"hypothesis", "precision", "boundary-product", "invalid:IN-QTY"} <= {c["origin"] for c in a["cases"]}


# ---- 1 + 3: bug hunt and self-healing for both targets ---------------------------------------
@needs_java
@pytest.mark.parametrize("fixture,op_line", [("faulty_migration_whlbill.py", "elif qty >= 100:"),
                                             ("FaultyMigrationWhlbill.java", "else if (qty >= 100)")])
def test_hunt_repair_approve_and_passport(fixture, op_line, tmp_path):
    pid, fs = _demo()
    fid, cand = fs["WHLBILL.cbl"], f"file:{fs[fixture]}"
    original_code = service._candidate(pid, fid, cand)[1]
    h = hunt.run_hunt(pid, fid, cand, hypothesis_examples=100)
    s = h["summary"]
    assert s["verdict"] == "MISMATCH-DETECTED" and s["outcomes"]["behavioral-mismatch"] >= 48
    assert s["outcomes"]["execution-error"] == s["outcomes"]["timeout"] == 0
    assert h["minimal"]["inputs"] == DEMO
    assert {"key": "TOTAL", "original": "9000.00", "candidate": "10000.00"} in h["minimal"]["diffs"]
    top = h["minimal"]["rules"][0]
    assert top["condition"] == "IN-QTY >= 100" and top["on_boundary"]
    f = h["findings"][0]
    assert {"inputs", "expected", "actual", "diffs", "rules"} <= set(f)

    r = repair.propose(pid, fid, cand)
    assert r["status"] == "proposed" and len(r["attempts"]) <= repair.MAX_ATTEMPTS
    a = next(x for x in r["attempts"] if x["status"] == "proposed")
    ev = a["evidence"]
    assert ev["failing_cases"]["now_matching"] == ev["failing_cases"]["rerun"]
    assert ev["regression"]["cases"] == 1001 and ev["regression"]["mismatches"] == 0
    assert ev["symbolic"]["status"] == "UNSAT"
    changed = [ln for ln in a["patch"].splitlines() if ln[:1] in "+-" and not ln.startswith(("+++", "---"))]
    assert len(changed) == 2 and op_line in changed[1]  # minimal one-line patch
    # uploaded candidate untouched; repair is a separate versioned candidate requiring approval
    assert service._candidate(pid, fid, cand)[1] == original_code
    with pytest.raises(service.NotFound):
        service._candidate(pid, fid, f"accepted:{targets.by_file_language(fixture.endswith('.py') and 'python' or 'java').id}")
    with pytest.raises(ValueError):
        repair.decide(pid, a["repair_id"], "approve", "  ", "reviewer", "")
    repair.decide(pid, a["repair_id"], "approve", "Rita", "reviewer", "verified")
    target = "python" if fixture.endswith(".py") else "java"
    assert service._candidate(pid, fid, f"accepted:{target}")[2] == f"repair:{a['repair_id']}"

    pp = passport.build(pid, fid, f"repair:{a['repair_id']}")["passport"]
    assert pp["symbolic"]["status"] == "UNSAT" and pp["differential"]["summary"]["mismatches"] == 0
    assert pp["approvals"][0]["decision"] == "approve" and pp["repairs"]
    assert "not a safety certificate" in pp["disclaimer"]
    path = tmp_path / "p.json"
    path.write_text(passport.canonical(pp), encoding="utf-8")
    ok = subprocess.run([sys.executable, str(ROOT / "scripts" / "verify_passport.py"), str(path)], capture_output=True, text=True)
    assert ok.returncode == 0 and "RESULT: PASS" in ok.stdout
    tampered = json.loads(path.read_text())
    tampered["artifacts"]["candidate"]["source"] += "\n// tampered"
    path.write_text(json.dumps(tampered), encoding="utf-8")
    bad = subprocess.run([sys.executable, str(ROOT / "scripts" / "verify_passport.py"), str(path)], capture_output=True, text=True)
    assert bad.returncode == 1 and "[FAIL] candidate source hash" in bad.stdout


# ---- 4 + 5: payroll ghost rules and inherited legacy defect -----------------------------------
@needs_java
def test_payroll_inherited_defect_and_business_approval():
    pid, fs = _demo("payroll")
    fid = fs["PAYROLL.cbl"]
    r = policy.run(pid, fid, ["generated:python", "generated:java"])
    assert r["original"]["results"]["POL-OT-1"]["violations"] > 0
    for c in r["candidates"]:
        assert c["matches_original_cases"] == r["cases"]  # migration reproduces legacy exactly
        cls = {f["assertion"]: f["classification"] for f in c["findings"]}
        assert cls == {"POL-OT-1": "inherited-legacy-defect", "POL-REG-1": "compliant", "POL-NIGHT-1": "compliant",
                       "POL-VAL-1": "compliant"}
    corr = policy.propose_correction(pid, fid, "generated:java", "POL-OT-1")
    assert '"1.2"' in corr["patch"] and '"1.5"' in corr["patch"]
    before = {f["assertion"]: f for f in policy.run(pid, fid, [corr["candidate"]])["candidates"][0]["findings"]}
    assert before["POL-OT-1"]["classification"] == "unresolved" and before["POL-OT-1"]["needs_business_owner_approval"]
    with pytest.raises(ValueError):
        policy.approve_change(pid, "POL-OT-1", corr["candidate_sha256"], "Dev", "reviewer", "I think so")
    policy.approve_change(pid, "POL-OT-1", corr["candidate_sha256"], "Pat", "business-owner", "HR-PAY-2026-03")
    after = {f["assertion"]: f for f in policy.run(pid, fid, [corr["candidate"]])["candidates"][0]["findings"]}
    assert after["POL-OT-1"]["classification"] == "approved-intentional-change"
    assert after["POL-OT-1"]["candidate_violations"] == 0


def test_policy_language_is_not_eval():
    with pytest.raises(policy.PolicyError):
        policy.load_policy(json.dumps({"policy_id": "x", "assertions": [
            {"id": "A", "statement": "s", "when": "__import__('os').system('x')", "expect": "1 == 1"}]}))
    assert policy.evaluate("round2(A * 1.5) == 2.25 and min(B, 40) == 40", {"A": policy.Decimal("1.5"), "B": policy.Decimal(41)})


@needs_java
def test_ghost_rules_missing_unreachable_and_mapping_not_verification():
    pid, fs = _demo("payroll")
    fid = fs["PAYROLL.cbl"]
    from app import formal
    inc = f"file:{fs['incomplete_migration_paycalc.py']}"
    service.run_differential(pid, fid, inc, 20261130, 50)
    formal.run_verification(pid, fid, inc)
    g = {r["rule_id"]: r for r in ghost.coverage(pid, fid, inc)["rules"]}
    night = [r for r in g.values() if r["condition"] in ("NIGHT-YES", "WS-NIGHT-PREM ROUNDED = IN-HOURS * 0.75")]
    assert len(night) == 2 and all(r["state"] == "missing" for r in night)
    dead = next(r for r in g.values() if r["condition"] == "IN-HOURS > 200")
    assert any("unreachable TRUE" in f for f in dead["flags"])
    # mapping without behavioural evidence is only "mapped"
    service.convert(pid, fid, "python")
    g2 = ghost.coverage(pid, fid, "generated:python")
    assert g2["inputs"]["behavioural_run"] is None
    assert {r["state"] for r in g2["rules"]} <= {"mapped", "missing", "discovered"}
    assert "mapped" in g2["counts"]


# ---- 6: mutation testing -------------------------------------------------------------------------
def test_mutation_operators_and_invalid_mutants_not_counted():
    code = 'if a > 100:\n    x = Decimal("0.10") * b + 2\n'
    ms = mutate.enumerate_mutations(code, "python")
    assert {m.op for m in ms} == {"ROR", "AOR", "CRP", "NEG"}
    assert mutate.apply(code, next(m for m in ms if m.op == "ROR")).startswith("if a >= 100:")
    assert 'Decimal("0.11")' in mutate.apply(code, next(m for m in ms if m.op == "CRP" and "0.10" in m.original))
    inv = mutation._classify({"compile": {"exit_code": 1, "stderr": "error"}, "cases": []}, {})
    assert inv["status"] == "invalid"
    to = mutation._classify({"compile": None, "cases": [{"id": "1", "timed_out": True, "stdout": "", "exit_code": -9}]},
                            {"1": {"stdout": "x", "exit_code": 0}})
    assert to["status"] == "timed-out"


@needs_java
@pytest.mark.parametrize("target", ["python", "java"])
def test_mutation_run_reports_genuine_results(target):
    pid, fs = _demo()
    fid = fs["WHLBILL.cbl"]
    cand = f"generated:{target}"
    before = service._candidate(pid, fid, cand)[1]
    r = mutation.run(pid, fid, cand, limit=8, suite_size=80)
    s = r["summary"]
    assert s["mutants_selected"] == 8 == sum(s["counts"].values())
    assert s["denominator"] == s["counts"]["killed"] + s["counts"]["survived"]
    assert s["mutation_score"] == round(s["counts"]["killed"] / s["denominator"], 4)
    assert s["counts"]["killed"] >= 1  # genuine result; the score itself is reported, not asserted
    for m in r["mutants"]:
        assert m["status"] in ("killed", "survived", "invalid", "timed-out")
        if m["status"] == "killed":
            assert m["killed_by"]["case"]
    assert service._candidate(pid, fid, cand)[1] == before  # accepted candidate never modified
    again = mutation.run(pid, fid, cand, limit=8, suite_size=80)
    assert all(m.get("cached") for m in again["mutants"]) and again["summary"]["counts"] == s["counts"]


# ---- optional AI repair fallback ----------------------------------------------------------------------
def test_ai_repair_suggestion_validated_cached_and_bounded():
    calls = []
    good = {"line": 3, "replacement": "    elif qty >= 100:", "rationale": "match rule"}

    def flaky(p):
        calls.append(p)
        return {"line": 999, "replacement": "x", "rationale": "r"} if len(calls) == 1 else good

    code = "a\nb\n    elif qty > 100:\n"
    s = ai.suggest_repair("sha", code, {"rule_id": "BR-1", "condition": "IN-QTY >= 100", "actions": []}, {}, invoke=flaky)
    assert s == good and len(calls) == 2
    assert ai.suggest_repair("sha", code, {"rule_id": "BR-1", "condition": "IN-QTY >= 100", "actions": []}, {},
                             invoke=flaky) == good and len(calls) == 2
    with pytest.raises(ai.AIUnavailable):
        ai.suggest_repair("sha2", code, {"rule_id": "BR-1"}, {}, invoke=lambda p: {"bad": 1})
    assert config.AI_MAX_RETRIES == 3
