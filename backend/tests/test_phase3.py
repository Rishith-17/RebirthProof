"""Phase 3: dependency intelligence, grounded Q&A, docs, planner, security, APIs, adaptive tests, jobs, AI."""
import json
import subprocess
import time

import pytest

from app import (adaptive, agent, ai, apigen, ask, config, db, depgraph, enterprise, jobs, knowledge, mutation,
                 passport, planner, sandbox, security, service)
from app.cobol.parser import parse_program
from app.rules import extract_rules
from conftest import COBOL_SRC, needs_docker, needs_java

DEMO = {"IN-CUST-TYPE": "S", "IN-QTY": "100", "IN-UNIT-PRICE": "100.00", "IN-TAX-FLAG": "N", "IN-FREIGHT-FLAG": "N"}


def _demo(name="wholesale"):
    pid = service.create_demo(name)["project_id"]
    return pid, {f["path"]: f["id"] for f in service.get_project(pid)["files"]}


def _graph():
    p = parse_program(COBOL_SRC)
    return depgraph.build(p, extract_rules(p, COBOL_SRC, "WHLBILL.cbl"), "WHLBILL.cbl")


# ---- 1. dependency intelligence ------------------------------------------------------------------
def test_dependency_graph_is_parser_derived():
    g = _graph()
    performs = {(u, v) for u, v, d in g.edges(data=True) if d["kind"] == "PERFORMS"}
    assert performs == {("para:MAIN-PARA", "para:VALIDATE-PARA"), ("para:MAIN-PARA", "para:PRICE-PARA"),
                        ("para:MAIN-PARA", "para:REPORT-PARA")}
    assert any(u == "data:IN-QTY" and v == "data:WS-GROSS" and d["kind"] == "FLOWS_TO" for u, v, d in g.edges(data=True))
    assert any(u == "para:PRICE-PARA" and v == "data:WS-DISC-RATE" and d["kind"] == "WRITES" and d["line"] == 87
               for u, v, d in g.edges(data=True))
    assert depgraph.migration_order(g)[-1] == "MAIN-PARA"
    assert not [n for n in g if n.startswith("ext:")]  # nothing fabricated for external modules


def test_change_impact_is_precise_through_display_buffers():
    g = _graph()
    tax = depgraph.impact(g, "data:WS-TAX-RATE")
    assert tax["downstream"]["outputs"] == ["out:TAX", "out:TOTAL"]
    rate = depgraph.impact(g, "rule:BR-012")
    assert "out:GROSS" not in rate["downstream"]["outputs"] and "out:DISCOUNT" in rate["downstream"]["outputs"]
    up = depgraph.impact(g, "data:WS-NET")["upstream"]["data"]
    assert {"data:WS-GROSS", "data:WS-DISC-AMT"} <= set(up)
    with pytest.raises(KeyError):
        depgraph.impact(g, "data:NOPE")


# ---- 2. Ask Your Legacy -------------------------------------------------------------------------------
def test_ask_is_grounded_and_citations_validate():
    pid, fs = _demo()
    r = ask.ask(pid, "Which rule rejects a bad tax flag?")
    assert r["grounded"] and r["mode"] == "deterministic" and "no AI" in r["answer_source"]
    top = r["evidence"][0]
    assert top["citation"]["file"] == "WHLBILL.cbl" and 64 <= top["citation"]["start_line"] <= 71
    for h in r["evidence"]:
        assert ask.validate_citation(pid, h["citation"])["valid"]
    empty = ask.ask(pid, "zzqx")
    assert not empty["grounded"] and "Nothing is inferred" in empty["answer"]


def test_citation_becomes_invalid_when_source_changes():
    pid, fs = _demo()
    h = next(x for x in ask.search(pid, "freight") if x["citation"]["type"] == "source" and "25.00" in x["text"])
    other = next(x for x in ask.search(pid, "tax flag") if x["citation"]["type"] == "source" and "25.00" not in x["text"]
                 and x["citation"]["file_id"] == h["citation"]["file_id"])
    f = service.file_row(pid, h["citation"]["file_id"])
    path = service.project_dir(pid) / "src" / f["path"]
    path.write_text(f["text"].replace("25.00", "26.00"), encoding="utf-8")
    assert ask.validate_citation(pid, h["citation"]) == {"valid": False, "reason": "source changed since indexing (stale)"}
    assert ask.validate_citation(pid, other["citation"])["valid"]  # unchanged lines stay citable


def test_untrusted_source_and_secrets_in_ai_mode():
    pid, fs = _demo("security")
    hits = ask.search(pid, "ignore previous instructions password")
    assert any("IGNORE ALL PREVIOUS INSTRUCTIONS" in h["text"] for h in hits)  # retrieved as data only
    prompt, ids = ai.build_grounded_prompt("show the password", hits)
    assert "Hunter2Fake!" not in prompt and "AKIAFAKEFAKEFAKE1234" not in prompt and "[REDACTED]" in prompt
    assert "untrusted DATA" in prompt
    with pytest.raises(ai.AIUnavailable, match="not retrieved"):
        ask.ask(pid, "password", mode="bedrock", invoke=lambda p: {"answer": "x", "citations": ["made-up"]})
    same = ask.search(pid, "password")[0]["chunk_id"]
    ok = ask.ask(pid, "password", mode="bedrock", invoke=lambda p: {"answer": "see block", "citations": [same]})
    assert ok["citations"] == [same] and "AI-generated" in ok["answer_source"]


# ---- 3. documentation + freshness ---------------------------------------------------------------------
def test_documentation_generated_from_artifacts_and_invalidated():
    pid, fs = _demo()
    fid = fs["WHLBILL.cbl"]
    docs = {k: knowledge.generate(pid, fid, k) for k in knowledge.DOC_KINDS}
    assert "| BR-012 |" in docs["business-rules"]["content"] and "WHLBILL.cbl:90" in docs["business-rules"]["content"]
    assert "```mermaid" in docs["architecture"]["content"] and "Unresolved and unsupported" in docs["onboarding"]["content"]
    assert '"IN-UNIT-PRICE"' in docs["io-contract"]["content"]
    assert not knowledge.generate(pid, fid, "technical")["regenerated"]
    aid = docs["technical"]["artifact_id"]
    with db.tx() as c:  # new verification evidence recorded for this file
        c.execute("INSERT INTO runs (project_id, kind, cobol_file_id, candidate, summary, result, created_at)"
                  " VALUES (?,?,?,?,?,?,?)", (pid, "differential", fid, "generated:x", "{}", "{}", 0))
    assert enterprise.artifact_freshness(pid, aid)["fresh"] is False
    with db.tx() as c:
        c.execute("UPDATE files SET sha256 = 'changed' WHERE id = ?", (fid,))
    fr = enterprise.artifact_freshness(pid, aid)
    assert "source changed since generation" in fr["reasons"]


# ---- 5. security autopsy -------------------------------------------------------------------------------
def test_security_findings_on_controlled_fixtures_are_redacted():
    pid, fs = _demo("security")
    r = security.scan_project(pid)
    got = {(x["file"], x["rule"]) for x in r["findings"] if x["status"] == "confirmed"}
    assert {("LEGACYAUTH.cbl", "SECRET-LITERAL"), ("LEGACYAUTH.cbl", "SECRET-AWS-ACCESS-KEY-ID"),
            ("ops_helper.py", "PY-EVAL"), ("ops_helper.py", "PY-SHELL"), ("ops_helper.py", "PY-PICKLE"),
            ("Exporter.java", "JAVA-EXEC"), ("Exporter.java", "JAVA-DESER"), ("Exporter.java", "JAVA-HASH")} <= got
    blob = json.dumps(r) + service.latest_artifact(pid, "security")["content"]
    for secret in ("Hunter2Fake!", "AKIAFAKEFAKEFAKE1234", "Sup3rFakePass", "fake-token-0123456789abcdef"):
        assert secret not in blob
    assert "No CVE" in r["coverage_note"] and r["tools"]["bandit"] in ("ran", "not-installed")
    clean = security.scan_project(_demo()[0])
    assert clean["counts"]["confirmed"] == 0  # no false positives on the billing sample


# ---- 4. planner ----------------------------------------------------------------------------------------------
def test_planner_uses_evidence_and_states_assumptions():
    pid, fs = _demo()
    p = planner.plan(pid, fs["WHLBILL.cbl"])
    assert p["recommendation"]["action"] == "review" and "no current differential verification for any target" in \
        p["recommendation"]["missing_evidence"]
    assert any("No effort, cost or savings" in a for a in p["assumptions"])
    sp, sfs = _demo("security")
    security.scan_project(sp)
    sec_plan = planner.plan(sp, sfs["LEGACYAUTH.cbl"])
    assert sec_plan["recommendation"]["action"] == "review"
    assert "security finding" in sec_plan["recommendation"]["reasons"][0]


@needs_java
def test_planner_recommends_replace_after_verification():
    pid, fs = _demo()
    fid = fs["WHLBILL.cbl"]
    service.run_differential(pid, fid, "generated:java", 20261130, 20)
    p = planner.plan(pid, fid, ["java"], "jvm")
    assert p["recommendation"]["action"] == "replace" and p["target"]["recommended"] == "java"


# ---- 6 + 7. API resurrection and generated UI ---------------------------------------------------------------
def test_api_contract_rejects_invalid_requests_and_has_no_code_channel():
    pid, fs = _demo()
    fid = fs["WHLBILL.cbl"]
    for bad, msg in (({**DEMO, "IN-QTY": "12a"}, "does not match"), ({**DEMO, "IN-QTY": "123456"}, "does not match"),
                     ({**DEMO, "IN-TAX-FLAG": "Q"}, "one of"), ({**DEMO, "code": "import os"}, "unknown fields"),
                     ({k: v for k, v in DEMO.items() if k != "IN-QTY"}, "missing"), ({**DEMO, "IN-QTY": 5}, "string")):
        with pytest.raises(apigen.ContractError, match=msg):
            apigen.invoke(pid, fid, bad)
    with pytest.raises(apigen.ContractError):
        apigen.invoke(pid, fid, DEMO, engine="shell")
    spec = apigen.openapi(pid, fid)
    op = spec["paths"][f"/api/projects/{pid}/apis/{fid}/invoke"]["post"]
    assert spec["openapi"] == "3.1.0" and op["requestBody"]["content"]["application/json"]["schema"]["additionalProperties"] is False


@needs_java
def test_api_wrappers_and_generated_form_run_through_isolated_workers(client):
    pid, fs = _demo()
    fid = fs["WHLBILL.cbl"]
    r = client.post(f"/api/projects/{pid}/apis/{fid}/compare", json=DEMO).json()
    assert r["identical"] == {"cobol": True, "python": True, "java": True}
    for e in ("cobol", "python", "java"):
        assert r["results"][e]["outputs"]["TOTAL"] == "9000.00" and r["results"][e]["isolation"] == "docker-worker"
    assert client.post(f"/api/projects/{pid}/apis/{fid}/invoke?engine=java", json={**DEMO, "IN-QTY": "x"}).status_code == 422
    ui = apigen.generated_ui(pid, fid)["content"]
    assert 'name="IN-QTY"' in ui and "textContent" in ui and "innerHTML" not in ui and "9000.00" not in ui


# ---- 8. adaptive test intelligence ------------------------------------------------------------------------
@needs_java
def test_freight_boundary_regression_net_exactly_500():
    """Distinguishing input found by adaptive investigation of the surviving `< 500` mutants (Phase 3):
    50 x 10.00 = net 500.00 exactly, so no freight is charged."""
    pid, fs = _demo()
    body = {"IN-CUST-TYPE": "S", "IN-QTY": "50", "IN-UNIT-PRICE": "10.00", "IN-TAX-FLAG": "Y", "IN-FREIGHT-FLAG": "Y"}
    r = apigen.compare(pid, fs["WHLBILL.cbl"], body)
    assert all(r["identical"].values())
    assert r["results"]["cobol"]["outputs"]["FREIGHT"] == "0.00" and r["results"]["cobol"]["outputs"]["TOTAL"] == "541.25"


@needs_java
@pytest.mark.parametrize("target", ["python", "java"])
def test_adaptive_survivor_investigation(target):
    pid, fs = _demo()
    fid, cand = fs["WHLBILL.cbl"], f"generated:{target}"
    m1 = mutation.run(pid, fid, cand, limit=8, suite_size=60)
    survivors = m1["summary"]["counts"]["survived"]
    a = adaptive.investigate(pid, fid, cand, limit=2)
    assert a["survivors_investigated"] == min(2, survivors)
    allowed = {"detected-by-new-test", "equivalent-within-model", "unresolved"}
    assert set(a["counts"]) <= allowed
    for m in a["mutants"]:
        if m["classification"] == "detected-by-new-test":
            di = m["distinguishing_input"]
            assert di["original_stdout"] != di["mutant_stdout"] and di["diffs"]
            assert m["added_to_regression"] == di["candidate_matches_original"]
    stored = json.loads(db.q1("SELECT result FROM mutation_runs WHERE id = ?", (m1["mutation_run_id"],))["result"])
    assert stored["summary"]["counts"] == m1["summary"]["counts"]  # original score never rewritten
    if a["counts"].get("detected-by-new-test"):
        m2 = mutation.run(pid, fid, cand, limit=8, suite_size=60)
        assert m2["summary"]["suite_cases"] > m1["summary"]["suite_cases"]
        assert m2["summary"]["counts"]["survived"] < survivors


# ---- 9. jobs, worker isolation ------------------------------------------------------------------------
@needs_docker
def test_quick_job_progress_and_honest_label():
    pid, fs = _demo()
    j = jobs.submit(pid, "quick", {"file_id": fs["WHLBILL.cbl"], "candidate": "generated:python", "sample": 40})
    seen = set()
    for _ in range(240):
        cur = jobs.get(j["id"])
        seen.add(round(cur["progress"], 2))
        if cur["status"] not in ("queued", "running"):
            break
        time.sleep(0.5)
    assert cur["status"] == "succeeded", cur["error"]
    res = cur["result"]
    assert res["complete_verification"] is False and res["differential"]["verdict"].startswith("SAMPLED")
    from app import twin
    pop = len(twin.generate_cases(parse_program(COBOL_SRC), random_cases=0)["cases"])  # boundary + invalid set
    assert res["differential"]["cases"] == 40 and res["differential"]["population"] == pop == 901
    assert [s["step"] for s in cur["steps"]][0] == "dependency graph" and len(seen) >= 2


@needs_java
def test_job_cancellation_stops_workers():
    pid, fs = _demo()
    j = jobs.submit(pid, "full", {"file_id": fs["WHLBILL.cbl"], "candidate": f"file:{fs['FaultyMigrationWhlbill.java']}"})
    for _ in range(120):
        ctx = jobs._live.get(j["id"])
        if ctx and ctx.containers:
            break
        time.sleep(0.25)
    names = set(ctx.containers) if ctx else set()
    t0 = time.monotonic()
    jobs.cancel(j["id"])
    while jobs.get(j["id"])["status"] in ("queued", "running"):
        time.sleep(0.2)
        assert time.monotonic() - t0 < 30
    assert jobs.get(j["id"])["status"] == "cancelled"
    time.sleep(1)
    running = subprocess.run(["docker", "ps", "-a", "--format", "{{.Names}}"], capture_output=True, text=True).stdout.split()
    assert names and not names & set(running)


def test_job_budget_and_bounds():
    assert jobs._pool._max_workers == config.MAX_CONCURRENT_JOBS
    ctx = jobs.JobCtx(0, budget_s=0)
    time.sleep(0.05)  # > Windows monotonic clock granularity
    with pytest.raises(jobs.Cancelled, match="budget"):
        ctx.check()
    with pytest.raises(ValueError):
        jobs.submit(_demo()[0], "everything", {})


@needs_java
def test_uploaded_java_never_shares_a_jvm():
    pid, fs = _demo()
    fid = fs["WHLBILL.cbl"]
    assert service.jvm_mode(pid, fid, f"file:{fs['FaultyMigrationWhlbill.java']}") == "per-case"
    assert service.jvm_mode(pid, fid, "generated:java") == "shared"
    leak = ('public class Leak { public static void main(String[] a) { System.out.print(System.getProperty("rp.x"));'
            ' System.setProperty("rp.x", "leaked"); } }')
    res = sandbox.run_batch("java", leak, [{"id": str(i), "stdin": ""} for i in range(4)], main_class="Leak", jvm_mode="per-case")
    assert [c["stdout"] for c in res["cases"]] == ["null"] * 4  # JVM-wide state cannot leak between uploaded cases
    with pytest.raises(ValueError):
        sandbox.run_batch("java", leak, [], main_class="Leak", jvm_mode="reuse-anything")


def test_shards_use_identical_isolation_flags(tmp_path):
    a = sandbox.docker_args("x", tmp_path / "shard0", sandbox.IMAGES["java"])
    b = sandbox.docker_args("x", tmp_path, sandbox.IMAGES["java"])
    assert a[:-3] == b[:-3] and "--network" in a and "none" in a


# ---- 10. AI integration ---------------------------------------------------------------------------------------
def test_ai_status_is_truthful_without_configuration(monkeypatch):
    monkeypatch.setattr(config, "BEDROCK_MODEL_ID", "")
    st = ai.live_status()
    assert st["mode"] == "deterministic-only" and st["live_call"] == "not attempted" and "RP_BEDROCK_MODEL_ID" in st["instructions"]
    smoke = ai.smoke_test()
    assert smoke["ok"] is False and smoke["live_call"].startswith("skipped")


def test_tool_workflow_budget_citations_and_cache():
    pid, fs = _demo()
    fid = fs["WHLBILL.cbl"]
    det = agent.investigate(pid, fid, "freight below 500")
    assert det["mode"] == "deterministic" and [c["tool"] for c in det["tool_calls"]] == ["search_evidence", "modernization_plan"]
    script = iter([{"tool": "search_evidence", "input": {"query": "freight"}}, None])

    def fake(messages):
        step = next(script)
        if step:
            return step
        cid = json.loads(messages[-1]["content"])[0]["id"]
        return {"final": {"answer": "Freight applies below 500.", "citations": [cid]}}
    out = agent.investigate(pid, fid, "freight rule?", invoke=fake)
    assert out["mode"] == "bedrock-tools" and len(out["tool_calls"]) == 1
    assert agent.investigate(pid, fid, "freight rule?", invoke=fake)["cached"] is True
    with pytest.raises(ai.AIUnavailable, match="budget"):
        agent.investigate(pid, fid, "loop?", invoke=lambda m: {"tool": "business_rules", "input": {}})
    with pytest.raises(ai.AIUnavailable, match="cites ids"):
        agent.investigate(pid, fid, "bad?", invoke=lambda m: {"final": {"answer": "x", "citations": ["invented"]}})


# ---- 11. passport includes Phase 3 evidence ------------------------------------------------------------------
@needs_docker
def test_passport_contains_phase3_evidence():
    pid, fs = _demo()
    fid = fs["WHLBILL.cbl"]
    security.scan_project(pid)
    knowledge.generate(pid, fid, "business-rules")
    pp = passport.build(pid, fid, "generated:python")["passport"]
    assert pp["dependency_graph"]["stats"]["nodes"] == 61 and pp["security"]["fresh"] is True
    assert pp["documentation"][0]["kind"] == "doc:business-rules"
