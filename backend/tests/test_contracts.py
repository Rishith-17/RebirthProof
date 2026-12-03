"""Business Contract Generator, Evidence Challenge preconditions and root-cause graph contracts."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from app import config, contracts, db, lazarus, service
from conftest import needs_docker

ROOT = Path(__file__).resolve().parents[2]


def demo():
    pid = service.create_demo()["project_id"]
    files = {f["path"]: f["id"] for f in service.get_project(pid)["files"]}
    return pid, files["WHLBILL.cbl"], files["faulty_migration_whlbill.py"]


def test_contracts_need_human_approved_rules():
    pid, cob, _ = demo()
    with pytest.raises(ValueError, match="no approved business rules"):
        contracts.build(pid, cob)  # extracted rules are never exported automatically


@needs_docker
def test_contract_export_verify_and_staleness(tmp_path):
    pid, cob, faulty = demo()
    service.review_rule(pid, cob, "BR-012", "approved", "10% tier from 100 units is intended (sales owner)")
    out = contracts.build(pid, cob, f"file:{faulty}")
    c = out["contract"]
    assert [r["rule_id"] for r in c["approved_rules"]] == ["BR-012"]
    assert {"99", "100", "101"} <= {k["inputs"]["IN-QTY"] for k in c["cases"]}
    assert c["candidate_at_export"]["failing"]  # the faulty migration breaks the contract at qty 100
    f = tmp_path / "contract.json"
    f.write_text(json.dumps(c), encoding="utf-8")
    src = tmp_path / "WHLBILL.cbl"
    src.write_text(service.file_row(pid, cob)["text"], encoding="utf-8")
    gen = tmp_path / "whlbill.py"
    gen.write_text(service.convert(pid, cob, "python")["code"], encoding="utf-8")
    bad = tmp_path / "faulty.py"
    bad.write_text(service.file_row(pid, faulty)["text"], encoding="utf-8")
    run = lambda *a: subprocess.run([sys.executable, str(ROOT / "scripts" / "verify_contract.py"), str(f), *a], capture_output=True, text=True, timeout=600)  # noqa: E731
    ok = run("--legacy", str(src), "--candidate", str(gen))
    assert ok.returncode == 0 and "RESULT: PASS" in ok.stdout, ok.stdout
    fail = run("--candidate", str(bad))
    assert fail.returncode == 1 and "IN-QTY" in fail.stdout
    src.write_text(src.read_text(encoding="utf-8").replace("0.10", "0.11"), encoding="utf-8")
    assert "not stale" in run("--cobol", str(src)).stdout and run("--cobol", str(src)).returncode == 1
    c["cases"][0]["expected_stdout"] = "tampered"
    f.write_text(json.dumps(c), encoding="utf-8")
    assert run().returncode == 1  # integrity hash detects edits
    with db.tx() as cx:
        cx.execute("UPDATE files SET sha256 = ? WHERE id = ?", ("0" * 64, cob))
    assert contracts.list_contracts(pid)[0]["stale"] and contracts.get(pid, out["artifact_id"])["_stale"]


def test_contracts_reject_unsupported_programs():
    sys.path.insert(0, str(ROOT / "scripts"))
    from rebirthbench_fixtures import load_case
    from app.cobol.lexer import UnsupportedSyntax
    pid = load_case("c5")
    cob = next(f["id"] for f in service.get_project(pid)["files"] if f["language"] == "cobol")
    with pytest.raises(UnsupportedSyntax):
        contracts.build(pid, cob)


def _inv_with_finding(pid, cls, payload, court=None):
    lazarus._ensure()
    with db.tx() as c:
        iid = c.execute("INSERT INTO lz_investigations (project_id, objective, mode, status, budget, created_at) VALUES (?,?,?,?,?,?)",
                        (pid, "t", "quick", "completed", json.dumps(lazarus.BUDGETS["quick"]), db.now())).lastrowid
        fid = c.execute("INSERT INTO lz_findings (inv_id, payload, classification, court, actor, created_at) VALUES (?,?,?,?,?,?)",
                        (iid, json.dumps(payload), cls, json.dumps(court or {"checks": []}), "chief", db.now())).lastrowid
    return iid, fid


def test_challenge_preconditions(monkeypatch):
    pid, cob, faulty = demo()
    iid, fid = _inv_with_finding(pid, "suspected", {"title": "x"})
    monkeypatch.setattr(config, "LAZARUS_MODEL_ID", "")
    with pytest.raises(ValueError, match="disabled"):
        lazarus.challenge(pid, iid, fid)
    monkeypatch.setattr(config, "LAZARUS_MODEL_ID", "deepseek.v3.2")
    with pytest.raises(ValueError, match="only confirmed"):
        lazarus.challenge(pid, iid, fid)


def test_root_cause_graph_separates_confirmed_from_potential():
    pid, cob, faulty = demo()
    service.analyze(pid)
    p = {"title": "boundary", "business_rule": "BR-012", "cobol_file_id": cob, "cobol_line": 90, "candidate": f"file:{faulty}", "candidate_line": 46}
    court = {"checks": [], "differences": {"TOTAL": {"original": "9000.00", "candidate": "10000.00", "difference": "1000.00"}}}
    iid, fid = _inv_with_finding(pid, "execution-confirmed", p, court)
    _inv_with_finding(pid, "rejected", {**p, "title": "rejected one"})
    g = lazarus.root_cause(pid, iid)
    kinds = {(e["source"], e["target"]): e["kind"] for e in g["edges"]}
    assert kinds[(f"finding:{fid}", "rule:BR-012")] == "confirmed"
    assert kinds[(f"finding:{fid}", "output:TOTAL")] == "confirmed"
    assert any(k == "potential" for (a, _), k in kinds.items() if a == "rule:BR-012")  # static impact only
    assert all(n["label"] != "F" + str(fid + 1) for n in g["nodes"])  # rejected findings never appear
