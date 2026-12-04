"""Lazarus Intelligence contracts that must hold regardless of the model: Evidence Court, permissions, budgets, isolation.
No live model is called here; live behaviour is measured separately (scripts/rebirthbench.py, docs/live/)."""
import json

import pytest
from fastapi.testclient import TestClient

from app import config, db, lazarus, service
from conftest import needs_docker
import sys as _sys  # noqa: E402
from pathlib import Path as _Path  # noqa: E402
_sys.path.insert(0, str(_Path(__file__).resolve().parents[2] / "scripts"))
from rebirthbench_fixtures import load_case  # noqa: E402


def _inv(pid: str, mode: str = "quick", **limits) -> lazarus.Investigation:
    lazarus._ensure()
    b = {**lazarus.BUDGETS[mode], **limits}
    with db.tx() as c:
        iid = c.execute("INSERT INTO lz_investigations (project_id, objective, mode, status, budget, created_at) VALUES (?,?,?,?,?,?)",
                        (pid, "test", mode, "running", json.dumps(b), db.now())).lastrowid
    return lazarus.Investigation(pid, iid, mode, None)


def _tools(inv, actor="chief", allowed=None):
    return {t.tool_name: t for t in inv.tools(actor, allowed)}


def demo():
    pid = service.create_demo()["project_id"]
    files = {f["path"]: f["id"] for f in service.get_project(pid)["files"]}
    return pid, files["WHLBILL.cbl"], files["faulty_migration_whlbill.py"]


def test_agents_have_no_privileged_tools():
    pid, _, _ = demo()
    names = set(_tools(_inv(pid)))
    forbidden = {"shell", "exec", "bash", "write_file", "docker", "approve", "accept", "release", "rollback", "waive", "set_policy"}
    assert not any(f in n for n in names - {"release_readiness"} for f in forbidden)  # readiness is read-only
    assert {"propose_repair", "report_finding", "run_both", "ask_clarification", "consult_specialist"} <= names
    for spec, (_, allowed) in lazarus.SPECIALISTS.items():  # specialists only get their scoped tools
        assert set(_tools(_inv(pid), spec, allowed)) == set(allowed)


def test_court_rejects_invented_evidence_and_bad_citations():
    pid, cob, faulty = demo()
    base = {"claim_type": "behavioral-mismatch", "cobol_file_id": cob, "candidate": f"file:{faulty}", "business_rule": "BR-012"}
    assert lazarus.court(pid, {**base, "evidence_run_ids": [999]})["classification"] == "rejected"
    assert lazarus.court(pid, {**base, "cobol_line": 9999})["classification"] == "rejected"
    assert lazarus.court(pid, {**base, "business_rule": "BR-999"})["classification"] == "rejected"
    assert lazarus.court(pid, {**base, "cobol_line": 20})["classification"] == "rejected"  # outside BR-012's source span
    assert lazarus.court(pid, {**base, "cobol_line": 90})["classification"] == "suspected"  # a migration defect needs an execution
    obs = {**base, "claim_type": "source-observation", "cobol_line": 90}
    assert lazarus.court(pid, obs)["classification"] == "observation"  # recommendations are never defects
    assert lazarus.court(pid, {**base, "category": "observation", "cobol_line": 90})["classification"] == "observation"
    assert lazarus.court(pid, {**base, "cobol_file_id": 424242})["classification"] == "rejected"


def test_unsupported_claims_require_a_real_parser_rejection(tmp_path):
    from scripts_loader import load_case  # noqa: F401 - provided by conftest path tweak below
    pid = load_case("c5")
    cob = next(f["id"] for f in service.get_project(pid)["files"] if f["language"] == "cobol")
    service.analyze(pid)
    v = lazarus.court(pid, {"claim_type": "unsupported", "cobol_file_id": cob})
    assert v["classification"] == "unsupported"
    pid2, cob2, _ = demo()
    service.analyze(pid2)
    assert lazarus.court(pid2, {"claim_type": "unsupported", "cobol_file_id": cob2})["classification"] == "rejected"


@needs_docker
def test_court_confirms_only_real_observations():
    pid, cob, faulty = demo()
    r = service.run_single(pid, cob, f"file:{faulty}", {"IN-CUST-TYPE": "S", "IN-QTY": "100", "IN-UNIT-PRICE": "100.00", "IN-TAX-FLAG": "N", "IN-FREIGHT-FLAG": "N"}, None)
    ok = {"claim_type": "behavioral-mismatch", "cobol_file_id": cob, "candidate": f"file:{faulty}", "business_rule": "BR-012", "cobol_line": 90,
          "evidence_run_ids": [r["run_id"]], "observed": {"TOTAL": {"original": "9000.00", "candidate": "10000.00"}}}
    v = lazarus.court(pid, ok, reproduce=True)
    assert v["classification"] == "execution-confirmed"
    assert v["differences"]["TOTAL"]["difference"] == "1000.00"  # computed deterministically, not by the model
    fake = {**ok, "observed": {"TOTAL": {"original": "9000.00", "candidate": "12000.00"}}}
    assert lazarus.court(pid, fake)["classification"] == "rejected"
    wrong_candidate = {**ok, "candidate": "generated:python"}
    assert lazarus.court(pid, wrong_candidate)["classification"] == "rejected"  # evidence belongs to another candidate
    clean = service.run_single(pid, cob, "generated:python", {"IN-CUST-TYPE": "S", "IN-QTY": "100", "IN-UNIT-PRICE": "100.00", "IN-TAX-FLAG": "N", "IN-FREIGHT-FLAG": "N"}, None)
    assert lazarus.court(pid, {**wrong_candidate, "observed": {}, "evidence_run_ids": [clean["run_id"]]})["classification"] == "rejected"  # matched run


def test_budgets_refuse_tool_calls_and_expensive_experiments():
    pid, cob, faulty = demo()
    inv = _inv(pid, tool_calls=3, expensive=0)
    t = _tools(inv)
    assert json.loads(t["project_overview"]())["ok"]
    assert "BUDGET" in json.loads(t["differential"](file_id=cob, candidate=f"file:{faulty}"))["error"]  # expensive budget 0
    json.loads(t["business_rules"](file_id=cob))
    out = json.loads(t["input_layout"](file_id=cob))
    assert not out["ok"] and "tool_calls budget exhausted" in out["error"]  # 3 * (1 - RESERVE) = 2.25 in the main phase
    inv.budget.unlock_reserve()
    assert json.loads(t["input_layout"](file_id=cob))["ok"]  # the reserve is available to the completion phase only
    assert "BUDGET" in json.loads(t["input_layout"](file_id=cob))["error"]
    # regression from the Phase 7.1 held-out run: evidence obtained before exhaustion can still reach the court, a bounded number of times
    note = {"title": "n", "category": "observation", "claim_type": "recommendation", "cobol_file_id": cob}
    for _ in range(lazarus.GRACE_FINDINGS):
        assert json.loads(t["report_finding"](finding=note))["data"]["court_classification"] == "observation"
    assert "BUDGET" in json.loads(t["report_finding"](finding=note))["error"]
    assert "BUDGET" in json.loads(t["run_both"](file_id=cob, candidate=f"file:{faulty}", inputs={}))["error"]  # experiments stay refused


def test_tools_are_bound_to_one_project_and_hypotheses_need_evidence():
    pid, cob, _ = demo()
    other, ocob, _ = demo()
    t = _tools(_inv(pid))
    assert not json.loads(t["read_source"](file_id=ocob, start_line=1, end_line=5))["ok"] if ocob != cob else True
    h = json.loads(t["propose_hypothesis"](statement="threshold may be off by one", basis="rule BR-012", experiment="run qty 100"))["data"]["hypothesis_id"]
    assert not json.loads(t["update_hypothesis"](hypothesis_id=h, status="confirmed", evidence_ids=[], note="x"))["ok"]
    assert not json.loads(t["update_hypothesis"](hypothesis_id=h, status="confirmed", evidence_ids=["run:4242"], note="x"))["ok"]
    assert json.loads(t["update_hypothesis"](hypothesis_id=h, status="inconclusive", evidence_ids=[], note="no run yet"))["ok"]


def test_source_reads_are_redacted_and_injection_is_data():
    pid = service.create_demo("security")["project_id"]
    f = next(f for f in service.get_project(pid)["files"] if f["path"] == "ops_helper.py")
    out = json.loads(_tools(_inv(pid))["read_source"](file_id=f["id"], start_line=1, end_line=40))
    assert "AKIAFAKEFAKEFAKE5678" not in out["data"]["text"]
    assert "untrusted data" in lazarus.SUPERVISOR


def test_disabled_without_model_and_in_public_demo(monkeypatch, client):
    monkeypatch.setattr(config, "LAZARUS_MODEL_ID", "")
    pid, _, _ = demo()
    r = client.post(f"/api/projects/{pid}/lazarus", json={"objective": "investigate"})
    assert r.status_code == 400 and "disabled" in r.json()["detail"]
    monkeypatch.setattr(config, "LAZARUS_MODEL_ID", "deepseek.v3.2")
    monkeypatch.setattr(config, "PUBLIC_DEMO", True)
    assert lazarus.enabled() is False
    assert client.get("/api/lazarus/status").json()["enabled"] is False


def test_clarification_pauses_and_resume_carries_memory(monkeypatch):
    pid, _, _ = demo()
    inv = _inv(pid)
    t = _tools(inv)
    t["propose_hypothesis"](statement="bonus amount may contradict policy", basis="no policy file", experiment="ask the business owner")
    assert json.loads(t["ask_clarification"](question="Is the onboarding bonus 25.00 or 30.00?"))["data"]["paused"]
    assert inv.paused
    with db.tx() as c:
        c.execute("UPDATE lz_investigations SET status = 'awaiting-clarification' WHERE id = ?", (inv.iid,))
    monkeypatch.setattr(config, "LAZARUS_MODEL_ID", "deepseek.v3.2")
    monkeypatch.setattr(lazarus.jobs, "submit", lambda pid, kind, params: {"id": None})
    new = lazarus.answer(pid, inv.iid, "30.00 per the 2026 sales policy")
    brief = lazarus._briefing(new)
    assert "Is the onboarding bonus" in brief and "30.00 per the 2026 sales policy" in brief and "bonus amount may contradict policy" in brief


@pytest.fixture(autouse=True)
def _loader(monkeypatch):
    import sys
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(root / "scripts"))
    import importlib
    mod = importlib.import_module("rebirthbench_fixtures")
    sys.modules["scripts_loader"] = mod
    yield


@needs_docker
def test_inherited_defect_observation_is_accepted_when_both_sides_agree():
    """Regression found by RebirthBench run 2: for an inherited legacy defect the legacy and the migration agree, so the
    court must accept observed values from the cited run's actual outputs (not only from diffs), then rely on the policy engine."""
    from app import policy
    pid = service.create_demo("payroll")["project_id"]
    files = {f["path"]: f["id"] for f in service.get_project(pid)["files"]}
    cob, cand = files["PAYROLL.cbl"], f"file:{files['incomplete_migration_paycalc.py']}"
    lay = service.layout(pid, cob)
    fields = {f["name"]: lay["domains"][f["name"]]["baseline"] for f in lay["layout"][0]["fields"]}
    fields.update({"IN-EMP-TYPE": "H", "IN-HOURS": "45", "IN-NIGHT-FLAG": "N"})
    r = service.run_single(pid, cob, cand, fields, None)
    ot = {k: v for k, _, v in (ln.partition("=") for ln in r["original"]["stdout"].splitlines())}.get("OVERTIME-PAY", "").strip()
    policy.run(pid, cob, [cand])
    f = {"claim_type": "policy-violation", "cobol_file_id": cob, "candidate": cand, "policy_assertion": "POL-OT-1", "evidence_run_ids": [r["run_id"]],
         "observed": {"OVERTIME_PAY": {"original": ot, "candidate": ot}}}
    v = lazarus.court(pid, f)
    assert v["classification"] == "execution-confirmed" and v["policy_classification"] != "compliant", v
    bad = {**f, "observed": {"OVERTIME_PAY": {"original": "999.99", "candidate": "999.99"}}}
    assert lazarus.court(pid, bad)["classification"] == "rejected"
    # regression from the Phase 7.1 held-out run: an assertion cited with its statement is still the engine's assertion
    assert lazarus.court(pid, {**f, "policy_assertion": "POL-OT-1: overtime is paid at 1.5x"})["classification"] == "execution-confirmed"
    assert lazarus.court(pid, {**f, "policy_assertion": "POL-OT-9: overtime is paid at 1.5x"})["classification"] == "suspected"  # unknown id


def test_cancellation_is_reported_as_cancelled_even_when_wrapped(monkeypatch):
    """Regression found in the live session: Strands wraps the job's Cancelled in EventLoopException."""
    pid, _, _ = demo()
    inv = _inv(pid)
    ctx = lazarus.jobs.JobCtx(0, 60)
    ctx.cancel_reason = "cancelled by user"

    def boom(self, briefing):
        raise RuntimeError("EventLoopException: cancelled by user")
    monkeypatch.setattr(lazarus.Investigation, "supervise", boom)
    with pytest.raises(lazarus.jobs.Cancelled):
        lazarus.run_job(ctx, pid, {"investigation_id": inv.iid})
    assert lazarus.get(pid, inv.iid)["status"] == "cancelled"


def test_coverage_matrix_and_experiments_come_from_parsed_conditions(monkeypatch):
    from app import lazarus_coverage as lzc
    pid, cob, faulty = demo()
    cases = lzc.experiments(pid, cob, ["BR-012"])
    qty = {c["inputs"]["IN-QTY"] for c in cases}
    assert {"99", "100", "101"} <= qty  # boundaries of IN-QTY >= 100, derived from the parsed rule
    mx = lzc.matrix(pid, cob, f"file:{faulty}")
    assert not mx["behavioural_runs"] and mx["gaps"][0]["gap"] == "candidate has no behavioural evidence at all"
    assert any(r["rule"] == "BR-012" and r["boundaries"] == ["IN-QTY100:0/3"] for r in mx["rules"])


@needs_docker
def test_targeted_experiments_find_the_boundary_and_count_as_evidence():
    from app import lazarus_coverage as lzc
    pid, cob, faulty = demo()
    r = lzc.run_experiments(pid, cob, f"file:{faulty}", lzc.experiments(pid, cob, ["BR-012"]))
    assert r["summary"]["mismatches"] > 0 and all(m["inputs"]["IN-QTY"] == "100" for m in r["mismatches"])
    mx = lzc.matrix(pid, cob, f"file:{faulty}")
    assert any(x["rule"] == "BR-012" and x["boundaries"] == ["IN-QTY100:3/3"] for x in mx["rules"])
    m = r["mismatches"][0]
    f = {"claim_type": "behavioral-mismatch", "cobol_file_id": cob, "candidate": f"file:{faulty}", "business_rule": "BR-012", "evidence_run_ids": [r["run_id"]],
         "observed": {d["key"]: {"original": d["original"], "candidate": d["candidate"]} for d in m["diffs"][:1]}}
    v = lazarus.court(pid, f)
    assert v["classification"] == "execution-confirmed" and v["reproduction_run"]  # the court reproduced it independently


@needs_docker
def test_unreported_policy_and_mismatch_evidence_is_a_coverage_gap():
    """Regression found by Phase 7.1 RebirthBench c3: the agent ran policy_check, the engine said non-compliant, and the
    investigation ended without reporting it. Evidence already obtained but not turned into a validated finding is a high gap."""
    from app import lazarus_coverage as lzc, policy
    pid = service.create_demo("payroll")["project_id"]
    files = {f["path"]: f["id"] for f in service.get_project(pid)["files"]}
    cob, cand = files["PAYROLL.cbl"], f"file:{files['incomplete_migration_paycalc.py']}"
    inv = _inv(pid)
    res = policy.run(pid, cob, [cand])
    bad = [x["assertion"] for c in res["candidates"] for x in c["findings"] if x["classification"] != "compliant"]
    assert bad
    policy.run(pid, cob, ["generated:python"])  # a later policy run for another candidate must not hide this candidate's result
    gaps = lzc.matrix(pid, cob, cand, inv.iid)["gaps"]
    assert {g.get("assertion") for g in gaps if g.get("assertion")} == set(bad)
    cls = {x["assertion"]: x["classification"] for c in res["candidates"] for x in c["findings"]}
    ptext = next(service.file_row(pid, f["id"])["text"] for f in service.get_project(pid)["files"] if f["path"].endswith(".json"))
    outs = {k for a in bad for k in lzc._assertion_outputs(ptext, a)}
    assert outs  # the outputs each assertion constrains are read from its expect expression
    with db.tx() as c:  # a behavioural finding on those outputs covers only migration-introduced violations, never inherited or unresolved ones
        c.execute("INSERT INTO lz_findings (inv_id, payload, classification, court, actor, created_at) VALUES (?,?,?,?,?,?)",
                  (inv.iid, json.dumps({"claim_type": "behavioral-mismatch", "candidate": cand, "policy_assertion": bad[0],
                                        "observed": {k: {"original": "1", "candidate": "2"} for k in outs}}), "execution-confirmed", "{}", "chief", db.now()))
    left = {g.get("assertion") for g in lzc.matrix(pid, cob, cand, inv.iid)["gaps"] if g.get("assertion")}
    assert left == {a for a in bad if cls[a] != "migration-defect"} and left
    with db.tx() as c:
        for a in bad:
            c.execute("INSERT INTO lz_findings (inv_id, payload, classification, court, actor, created_at) VALUES (?,?,?,?,?,?)",
                      (inv.iid, json.dumps({"claim_type": "policy-violation", "candidate": cand, "policy_assertion": f"{a}: statement"}), "execution-confirmed", "{}", "chief", db.now()))
    assert not any(g.get("assertion") for g in lzc.matrix(pid, cob, cand, inv.iid)["gaps"])
    assert not any(g.get("assertion") for g in lzc.matrix(pid, cob, cand)["gaps"])  # only checked inside an investigation

    pid, cob, faulty = demo()
    inv = _inv(pid)
    r = service.run_single(pid, cob, f"file:{faulty}", {"IN-CUST-TYPE": "S", "IN-QTY": "100", "IN-UNIT-PRICE": "100.00", "IN-TAX-FLAG": "N", "IN-FREIGHT-FLAG": "N"}, None)
    assert any(g.get("run_id") == r["run_id"] for g in lzc.matrix(pid, cob, f"file:{faulty}", inv.iid)["gaps"])
    with db.tx() as c:
        c.execute("INSERT INTO lz_findings (inv_id, payload, classification, court, actor, created_at) VALUES (?,?,?,?,?,?)",
                  (inv.iid, json.dumps({"claim_type": "behavioral-mismatch", "candidate": f"file:{faulty}"}), "suspected", "{}", "chief", db.now()))
    assert any(g.get("run_id") for g in lzc.matrix(pid, cob, f"file:{faulty}", inv.iid)["gaps"])  # a suspected finding does not close it
    with db.tx() as c:
        c.execute("UPDATE lz_findings SET classification = 'execution-confirmed' WHERE inv_id = ?", (inv.iid,))
    assert any(g.get("run_id") for g in lzc.matrix(pid, cob, f"file:{faulty}", inv.iid)["gaps"])  # it names no output that differed
    key = r["diffs"][0]["key"]
    with db.tx() as c:
        c.execute("UPDATE lz_findings SET payload = ? WHERE inv_id = ?",
                  (json.dumps({"claim_type": "behavioral-mismatch", "candidate": f"file:{faulty}", "observed": {key.replace("-", "_"): {}}}), inv.iid))
    assert not any(g.get("run_id") for g in lzc.matrix(pid, cob, f"file:{faulty}", inv.iid)["gaps"])
    # malformed inputs are never reported automatically: a value the PICTURE cannot hold
    lay = service.layout(pid, cob)["layout"]
    good = {"IN-CUST-TYPE": "S", "IN-QTY": "100", "IN-UNIT-PRICE": "100.00", "IN-TAX-FLAG": "N", "IN-FREIGHT-FLAG": "N"}
    assert lzc.well_formed(lay, good)
    assert not lzc.well_formed(lay, {**good, "IN-UNIT-PRICE": "100.001"}) and not lzc.well_formed(lay, {**good, "IN-QTY": "-1"})
    assert not lzc.well_formed(lay, {**good, "IN-QTY": "x"}) and not lzc.well_formed(lay, None)


def test_budgets_are_configurable_but_clamped():
    saved = json.loads(json.dumps(lazarus.BUDGETS))
    try:
        lazarus._configure_budgets('{"quick": {"tokens": 3000000, "seconds": 999999}}')
        assert lazarus.BUDGETS["quick"]["tokens"] == 3_000_000 and lazarus.BUDGETS["quick"]["seconds"] == lazarus.CEILINGS["seconds"]
        for bad in ('{"turbo": {"tokens": 1}}', '{"quick": {"shell": 1}}', '{"quick": {"tokens": -5}}', '{"quick": {"tokens": "lots"}}'):
            with pytest.raises(ValueError):
                lazarus._configure_budgets(bad)
    finally:
        lazarus.BUDGETS.clear()
        lazarus.BUDGETS.update(saved)


def test_reporting_phase_is_bounded_and_closes_experiments():
    pid, cob, faulty = demo()
    inv = _inv(pid, tool_calls=2, model_calls=2, tokens=10)
    t = _tools(inv)
    t["project_overview"]()
    inv.budget.add_usage({"inputTokens": 50})
    assert inv.budget.spend("model_calls") is not None  # every limit is spent
    inv.budget.enter_reporting()
    assert inv.budget.spend("model_calls") is None  # a bounded allowance on top of what was used
    out = json.loads(t["run_both"](file_id=cob, candidate=f"file:{faulty}", inputs={}))
    assert "reporting phase" in out["error"]  # experiments are closed
    note = {"title": "n", "category": "observation", "claim_type": "recommendation", "cobol_file_id": cob}
    assert json.loads(t["report_finding"](finding=note))["ok"]
    for _ in range(lazarus.REPORT_ALLOWANCE["tool_calls"] + 5):
        last = json.loads(t["report_finding"](finding=note))
    assert not last["ok"] and "BUDGET" in last["error"]  # the allowance itself is bounded
    inv.budget.used["model_calls"] = inv.budget.reporting["model_calls"]
    assert inv.budget.spend("model_calls") is not None


@needs_docker
def test_completion_check_files_unreported_verified_results():
    """Verified tool results must not be lost: whatever the agent leaves unreported is filed and court-validated."""
    from app import lazarus_coverage as lzc, policy
    pid, cob, faulty = demo()
    service.analyze(pid)
    inv = _inv(pid)
    r = service.run_single(pid, cob, f"file:{faulty}", {"IN-CUST-TYPE": "S", "IN-QTY": "100", "IN-UNIT-PRICE": "100.00", "IN-TAX-FLAG": "N", "IN-FREIGHT-FLAG": "N"}, None)
    assert [u["run_id"] for u in lzc.unreported(pid, inv.iid)["items"] if u["kind"] == "mismatch"] == [r["run_id"]]
    out = inv.complete("summary")  # no chief agent: deterministic backstop only
    rows = [f for f in lazarus.get(pid, inv.iid)["findings"] if f["actor"] == "completion-check"]
    assert [f["classification"] for f in rows] == ["execution-confirmed"] and rows[0]["court"]["reproduction_run"]
    assert f"F{rows[0]['id']} [execution-confirmed]" in out  # the final report lists every counted finding deterministically
    assert not lzc.unreported(pid, inv.iid)["items"]
    inv.complete("again")
    assert len([f for f in lazarus.get(pid, inv.iid)["findings"] if f["actor"] == "completion-check"]) == 1  # not duplicated

    pid = service.create_demo("payroll")["project_id"]
    service.analyze(pid)
    files = {f["path"]: f["id"] for f in service.get_project(pid)["files"]}
    cob, cand = files["PAYROLL.cbl"], f"file:{files['incomplete_migration_paycalc.py']}"
    inv = _inv(pid)
    res = policy.run(pid, cob, [cand])
    want = {x["assertion"] for x in res["candidates"][0]["findings"] if x["classification"] != "compliant" and x["candidate_violations"]}
    inv.complete("summary")
    got = [f for f in lazarus.get(pid, inv.iid)["findings"] if f["actor"] == "completion-check" and f["payload"]["claim_type"] == "policy-violation"]
    assert {f["payload"]["policy_assertion"] for f in got} == want
    for f in got:
        assert f["classification"] == "execution-confirmed" and f["court"]["attribution"]
        assert f["payload"]["observed"] and f["payload"]["evidence_run_ids"]  # backed by a recorded execution of a violating case
        assert ("Inherited" in f["payload"]["title"]) == f["court"]["attribution"].startswith("inherited")


@needs_docker
def test_differences_only_on_non_ascii_input_are_robustness_observations():
    """Regression from the Ergo evaluation: '1234567\u00b2' shifts GnuCOBOL's byte-oriented record by one column but not the
    candidate's character-oriented one, so the programs did not read the same record. That is not a migration defect."""
    pid = load_case("c3")
    files = {f["path"]: f["id"] for f in service.get_project(pid)["files"]}
    cob, cand = files["COMMSN.cbl"], f"file:{files['commission_migrated.py']}"
    r = service.run_single(pid, cob, cand, {"IN-AMOUNT": "1234567\u00b2", "IN-REGION": "N", "IN-NEW-CUST": "N"}, None)
    assert r["match"] is False
    f = {"claim_type": "behavioral-mismatch", "cobol_file_id": cob, "candidate": cand, "evidence_run_ids": [r["run_id"]]}
    v = lazarus.court(pid, f, reproduce=True)
    assert v["classification"] == "observation" and v["contract"] == "robustness-non-ascii-input" and v["verified"]
    ok = service.run_single(pid, cob, cand, {"IN-AMOUNT": "20000.00", "IN-REGION": "S", "IN-NEW-CUST": "N"}, None)
    assert ok["match"] is False  # the missing region bonus, on an ASCII record
    assert lazarus.court(pid, {**f, "evidence_run_ids": [r["run_id"], ok["run_id"]]}, reproduce=True)["classification"] == "execution-confirmed"
    from app import lazarus_coverage as lzc
    lay = service.layout(pid, cob)["layout"]
    assert not lzc.well_formed(lay, {"IN-AMOUNT": "100.00", "IN-REGION": "\u00e9", "IN-NEW-CUST": "N"})


def test_test_weakness_requires_a_surviving_mutant():
    pid, cob, _ = demo()
    v = lazarus.court(pid, {"claim_type": "test-weakness", "cobol_file_id": cob, "candidate": "generated:python", "business_rule": "BR-012"})
    assert v["classification"] == "observation" and v["verified"] is False


def test_policy_claims_need_an_authoritative_policy():
    pid, cob, faulty = demo()  # wholesale has no approved policy
    v = lazarus.court(pid, {"claim_type": "policy-violation", "cobol_file_id": cob, "candidate": f"file:{faulty}", "policy_assertion": "X"})
    assert v["classification"] == "rejected" and v["reason"] == "no authoritative policy"


def test_unsupported_programs_are_reported_by_the_completion_check(monkeypatch):
    pid = load_case("c5")
    service.analyze(pid)
    inv = _inv(pid)
    monkeypatch.setattr(lazarus.Investigation, "run_agent", lambda self, s, t: "not called")
    inv.complete("summary")  # no chief agent: deterministic part only
    rows = lazarus.get(pid, inv.iid)["findings"]
    assert [f["classification"] for f in rows] == ["unsupported"] and rows[0]["actor"] == "completion-check"
    inv.complete("again")
    assert len(lazarus.get(pid, inv.iid)["findings"]) == 1  # not duplicated


def test_prompts_and_tools_carry_no_benchmark_knowledge():
    import inspect
    text = lazarus.SUPERVISOR + json.dumps({k: v[0] for k, v in lazarus.SPECIALISTS.items()}) + inspect.getsource(lazarus)
    for leak in ("ground_truth", "heldout_truth", "heldout2", "SHIPCHG", "ACCRUAL", "COMMSN", "LATEFEE", "LEDGRPT", "LOYALTY", "TAXBAND", "REFUND",
                 "PROMODSC", "PAYTERM", "SVCFEE", "SHIPINS", "OVERDRFT", "LOANELG", "BINSUM"):
        assert leak not in text
