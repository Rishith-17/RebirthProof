"""Phase 4: data migration, inventory, time machine, impact, policy manager, release gates, history, rollback."""
import csv
import io
import json
import os
import sqlite3
import stat
import time
from decimal import Decimal
from pathlib import Path

import pytest

from app import (config, datamig, db, formal, guardian, history, impact, jobs, passport, policy, policymgr, security,
                 service, timemachine, twin)
from conftest import needs_docker, needs_java

ROOT = Path(__file__).resolve().parents[2]


def _demo(name="wholesale"):
    pid = service.create_demo(name)["project_id"]
    return pid, {f["path"]: f["id"] for f in service.get_project(pid)["files"]}


def _ds(pid):
    return {d["name"]: d["id"] for d in datamig.load_demo(pid)}


# ---- 1. database resurrection -----------------------------------------------------------------------
@pytest.mark.parametrize("src,table", [("customer_accounts_legacy.csv", None), ("customer_accounts_legacy.sqlite", "ACCOUNTS")])
def test_migration_counts_rejections_and_exact_reconciliation(src, table):
    pid, _ = _demo()
    ds = _ds(pid)
    m = datamig.execute(pid, ds[src], datamig.DEMO_MAPPING, table)
    assert (m["status"], m["source_rows"], m["migrated"], m["rejected"]) == ("succeeded", 251, 247, 4)
    reasons = sorted(e for r in m["rejected_records"] for e in r["errors"])
    assert any("missing required" in r for r in reasons) and any("invalid date" in r for r in reasons)
    assert any("not a decimal: '12,34'" in r for r in reasons) and any("duplicate primary key" in r for r in reasons)
    r = datamig.reconcile(pid, m["migration_id"])
    assert r["status"] == "RECONCILED" and r["counts"]["matched"] == 247
    # independent exact total from the source file (accepted rows only)
    rows = list(csv.DictReader(open(ROOT / "samples/datamig/customer_accounts_legacy.csv", encoding="utf-8")))
    seen, total = set(), Decimal(0)
    for x in rows:
        if x["ACCT_NO"] in seen or x["BALANCE"] in ("", "12,34") or x["OPENED"] == "2019-02-30":
            continue
        seen.add(x["ACCT_NO"])
        total += Decimal(x["BALANCE"])
    assert r["money"]["balance"] == {"expected_total": f"{total:.2f}", "actual_total": f"{total:.2f}",
                                     "difference": "0.00", "exact": True}


def test_corrupted_external_migration_and_tampered_target_are_detected():
    pid, _ = _demo()
    ds = _ds(pid)
    m = datamig.execute(pid, ds["customer_accounts_legacy.csv"], datamig.DEMO_MAPPING)
    r = datamig.reconcile(pid, m["migration_id"], ds["customer_accounts_migrated_corrupted.csv"])
    assert r["status"] == "DISCREPANCIES-FOUND" and r["counts"]["field_mismatches"] == 1
    assert r["mismatches"][0]["key"] == ["123"] and r["mismatches"][0]["column"] == "balance"
    assert r["money"]["balance"]["difference"] == "0.01"
    path = datamig.get_migration(pid, m["migration_id"])["target_path"]
    c = sqlite3.connect(path)
    c.execute("DELETE FROM accounts WHERE account_id = 9")
    c.commit()
    c.close()
    t = datamig.reconcile(pid, m["migration_id"])
    assert t["target_modified_since_migration"] and t["missing"] == [["9"]]


def test_migration_is_transactional_and_originals_preserved():
    pid, _ = _demo()
    ds = _ds(pid)
    f = datamig.execute(pid, ds["customer_accounts_legacy.csv"], datamig.DEMO_MAPPING, fail_after=100)
    assert f["status"] == "failed" and f["rolled_back"] and f["target_sha256"] is None
    assert not list((service.project_dir(pid) / "migrations").glob(f"{f['migration_id']}-*"))
    strict = datamig.execute(pid, ds["customer_accounts_legacy.csv"], datamig.DEMO_MAPPING, max_reject_ratio=0.001)
    assert strict["status"] == "failed" and "reject ratio" in strict["error"]
    d = datamig.get(pid, ds["customer_accounts_legacy.csv"])
    assert not os.stat(d["path"]).st_mode & stat.S_IWRITE  # original kept read-only
    os.chmod(d["path"], stat.S_IWRITE | stat.S_IREAD)
    Path(d["path"]).write_bytes(Path(d["path"]).read_bytes() + b"x")
    with pytest.raises(datamig.DataError, match="no longer matches"):
        datamig.load_rows(pid, d["id"])


def test_untrusted_sqlite_is_read_only_and_restricted(tmp_path):
    pid, _ = _demo()
    p = tmp_path / "evil.sqlite"
    c = sqlite3.connect(p)
    c.executescript("CREATE TABLE t (a TEXT); INSERT INTO t VALUES ('1'); CREATE VIEW v AS SELECT a FROM t;"
                    "CREATE TRIGGER tr AFTER INSERT ON t BEGIN DELETE FROM t; END;")
    c.close()
    d = datamig.register(pid, "evil.sqlite", p.read_bytes())
    insp = datamig.inspect(pid, d["id"])
    assert list(insp["tables"]) == ["t"]
    with pytest.raises(datamig.DataError):
        datamig.load_rows(pid, d["id"], "v")
    conn, _ = datamig._safe_sqlite(d["path"])
    for sql in ("SELECT load_extension('x')", "DELETE FROM t", "SELECT * FROM v", "SELECT upper(a) FROM t"):
        with pytest.raises(sqlite3.DatabaseError):
            conn.execute(sql).fetchall()
    conn.close()
    with pytest.raises(datamig.DataError):
        datamig.register(pid, "x.bin", b"\x00\x01binary")
    with pytest.raises(datamig.DataError):
        datamig.register(pid, "x.csv", b"a,b\n\x00")


def test_decimal_conversion_never_rounds_or_uses_floats():
    assert datamig.convert("10.50", "decimal:2", True) == "10.50"
    with pytest.raises(datamig.DataError, match="no silent rounding"):
        datamig.convert("10.505", "decimal:2", True)
    with pytest.raises(datamig.DataError):
        datamig.validate_mapping({"target_table": "t", "primary_key": ["a"], "columns": [
            {"source": "x", "target": "a", "type": "text:5", "money": True}]}, ["x"])
    assert impact.q2(Decimal("0.1") + Decimal("0.1") + Decimal("0.1")) == "0.30"


# ---- 2. inventory demonstration ---------------------------------------------------------------------
def test_state_adapter_validates_outputs_before_persisting():
    a = timemachine.InventoryStateAdapter([{"IN-ITEM-ID": "SKU001", "IN-ON-HAND": "10", "IN-REORDER-LEVEL": "5",
                                             "IN-REORDER-QTY": "20", "IN-UNIT-COST": "1.00"}])
    t = {"txn_id": "1", "IN-ITEM-ID": "SKU001", "IN-TXN-TYPE": "S", "IN-TXN-QTY": "3"}
    assert a.record(t)["IN-ON-HAND"] == "10"
    assert a.apply(t, {"STATUS": "OK", "ITEM": "SKU001", "ON-HAND": "7"})["applied"]
    bad = a.apply(t, {"STATUS": "OK", "ITEM": "SKU001", "ON-HAND": "-1"})
    assert not bad["applied"] and bad["reason"] == "ADAPTER-REJECTED-OUTPUT" and a.state["SKU001"]["IN-ON-HAND"] == "7"
    assert not a.apply(t, {"STATUS": "REJECTED", "REASON": "INSUFFICIENT-STOCK"})["applied"]
    with pytest.raises(datamig.DataError):
        a.record({**t, "IN-ITEM-ID": "NOPE"})


@needs_java
def test_inventory_program_verified_in_python_and_java_and_fault_detected():
    pid, fs = _demo("inventory")
    fid = fs["INVCTL.cbl"]
    for cand in ("generated:python", "generated:java"):
        s = service.run_differential(pid, fid, cand, 20261130, 0)["summary"]
        assert s["mismatches"] == 0 and s["cases"] > 1000, cand
    bad = service.run_differential(pid, fid, f"file:{fs['faulty_migration_invctl.py']}", 20261130, 0)["summary"]
    assert bad["mismatches"] > 0
    keys = {d["key"] for d in bad["headline"]["diffs"]}
    assert "REORDER" in keys and keys <= {"REORDER", "ORDER-QTY"}  # only the seeded reorder rule differs


@needs_docker
def test_inventory_replay_with_state_adapter_detects_reorder_defect():
    pid, fs = _demo("inventory")
    ds = _ds(pid)
    r = timemachine.replay(pid, fs["INVCTL.cbl"], f"file:{fs['faulty_migration_invctl.py']}", ds["inventory_txns_2025.csv"],
                           "inventory", ds["inventory_opening_2025.csv"])
    s = r["summary"]
    assert s["discrepancies"] > 0 and s["transactions"] == len(list(csv.reader(open(
        ROOT / "samples/history/inventory_txns_2025.csv")))) - 1
    for t in (x for x in r["transactions"] if not x["match"]):
        assert {d["key"] for d in t["diffs"]} <= {"REORDER", "ORDER-QTY"}
        assert t["state"]["original"]["on_hand_after"] == t["state"]["candidate"]["on_hand_after"]
    im = impact.simulate(pid, r["replay_id"])
    assert im["observed"]["missed_reorders"] == s["discrepancies"] and im["observed"]["spurious_reorders"] == 0


# ---- 3 + 4. time machine and business impact --------------------------------------------------------------
@needs_docker
def test_billing_replay_exact_discrepancies_cache_and_impact(monkeypatch):
    pid, fs = _demo()
    ds = _ds(pid)
    fid, cand = fs["WHLBILL.cbl"], f"file:{fs['faulty_migration_whlbill.py']}"
    r = timemachine.replay(pid, fid, cand, ds["billing_2025.csv"], "billing")
    rows = list(csv.DictReader(open(ROOT / "samples/history/billing_2025.csv", encoding="utf-8")))
    qty100 = {x["txn_id"] for x in rows if x["IN-QTY"] == "100"}
    disc = [t for t in r["transactions"] if not t["match"]]
    assert {t["txn_id"] for t in disc} == qty100 and r["summary"]["discrepancies"] == len(qty100) == 29
    total = sum((Decimal(t["candidate_TOTAL"]) - Decimal(t["original_TOTAL"]) for t in disc), Decimal(0))
    assert r["summary"]["net_money_difference"] == format(total, "f") == disc[-1]["cumulative_difference"]
    assert [t["txn_date"] for t in r["transactions"]] == sorted(t["txn_date"] for t in r["transactions"])
    assert r["summary"]["dataset"]["synthetic"] is True and "none" in r["summary"]["side_effects"]
    assert timemachine.replay(pid, fid, cand, ds["billing_2025.csv"], "billing")["cached"] is True
    im = impact.simulate(pid, r["replay_id"], 1000, "observed-replay")
    assert im["observed"]["total_overcharged"] == f"{total:.2f}" and im["observed"]["total_undercharged"] == "0.00"
    pr = im["projection"]
    assert pr["HYPOTHETICAL"] and pr["rate"] == format(Decimal(29) / Decimal(250), "f")
    # 1000/month x 29/250 = 116 discrepant txns x (total/29) mean = 4 x total per month, exactly
    assert pr["monthly_exposure_absolute"] == impact.q2(total * 4) and pr["annual_exposure_absolute"] == impact.q2(total * 48)
    assert im["priorities"][0]["defect"] == "BR-012" and im["priorities"][0]["occurrences"] == 29
    assert impact.simulate(pid, r["replay_id"])["projection"] is None
    with pytest.raises(ValueError, match="test-case"):
        impact.simulate(pid, r["replay_id"], 1000, "test-cases")
    with pytest.raises(ValueError, match="assumption"):
        impact.simulate(pid, r["replay_id"], 1000, "user", "0.5", "")
    monkeypatch.setattr(twin, "GENERATOR_VERSION", "changed")
    assert timemachine.get(pid, r["replay_id"])["stale"] is True


@needs_docker
def test_replay_job_progress():
    pid, fs = _demo()
    ds = _ds(pid)
    j = jobs.submit(pid, "replay", {"file_id": fs["WHLBILL.cbl"], "candidate": "generated:python",
                                    "dataset_id": ds["billing_2025.csv"], "domain": "billing"})
    for _ in range(300):
        cur = jobs.get(j["id"])
        if cur["status"] not in ("queued", "running"):
            break
        time.sleep(0.5)
    assert cur["status"] == "succeeded", cur["error"]
    assert cur["result"]["summary"]["discrepancies"] == 0 and cur["result"]["summary"]["transactions"] == 250


# ---- 5. policy manager ---------------------------------------------------------------------------------
def test_policy_versions_lifecycle_and_immutability():
    pid, fs = _demo("payroll")
    with pytest.raises(policy.PolicyError):
        policymgr.register(pid, json.dumps({"policy_id": "X", "assertions": [{"id": "A", "statement": "s",
                                                                             "when": "__import__('os')", "expect": "1"}]}), "me")
    v1 = policymgr.register_demo(pid)
    assert v1["status"] == "approved" and v1["version"] == 1
    c = json.loads(v1["content"])
    c["assertions"][0]["statement"] += " (clarified)"
    v2 = policymgr.register(pid, json.dumps(c), "analyst", "clarify")
    policymgr.transition(pid, v2["policy_id"], 2, "submit", "analyst", "analyst")
    with pytest.raises(PermissionError):
        policymgr.transition(pid, v2["policy_id"], 2, "approve", "analyst", "analyst")
    policymgr.transition(pid, v2["policy_id"], 2, "approve", "Pat", "business-owner")
    assert [(v["version"], v["status"]) for v in policymgr.list_versions(pid)] == [(1, "superseded"), (2, "approved")]
    assert policymgr.compare(pid, v2["policy_id"], 1, 2)["changed_lines"] > 0
    assert policy._policy_file(pid, None)["version"] == 2
    with pytest.raises(sqlite3.DatabaseError, match="immutable"):
        with db.tx() as cx:
            cx.execute("UPDATE versions SET content = 'x' WHERE project_id = ?", (pid,))


@needs_docker
def test_payroll_intentional_correction_with_approval_and_preserved_evidence():
    pid, fs = _demo("payroll")
    fid = fs["PAYROLL.cbl"]
    policymgr.register_demo(pid)
    before = policy.run(pid, fid, ["generated:python"])
    assert {x["assertion"]: x["classification"] for x in before["candidates"][0]["findings"]}["POL-OT-1"] == "inherited-legacy-defect"
    corr = policy.propose_correction(pid, fid, "generated:python", "POL-OT-1")
    mid = policy.run(pid, fid, [corr["candidate"]])
    ot = next(x for x in mid["candidates"][0]["findings"] if x["assertion"] == "POL-OT-1")
    assert ot["classification"] == "unresolved" and ot["needs_business_owner_approval"]
    policy.approve_change(pid, "POL-OT-1", corr["candidate_sha256"], "Pat", "business-owner", "HR requires 1.5")
    after = policy.run(pid, fid, [corr["candidate"]])
    ot = next(x for x in after["candidates"][0]["findings"] if x["assertion"] == "POL-OT-1")
    assert ot["classification"] == "approved-intentional-change" and ot["classification"] != "migration-defect"
    assert after["policy_version"] == 1
    runs = db.q("SELECT result FROM policy_runs WHERE project_id = ? ORDER BY id", (pid,))
    assert [json.loads(r["result"])["candidates"][0]["findings"][0]["classification"] for r in runs] == \
        ["inherited-legacy-defect", "unresolved", "approved-intentional-change"]  # earlier evidence kept as recorded


# ---- 6 + 7. deployment guardian, releases, history, rollback ---------------------------------------------
def test_gates_block_without_evidence_and_mandatory_gates_cannot_be_disabled():
    pid, fs = _demo()
    ev = guardian.evaluate(pid, fs["WHLBILL.cbl"], "generated:python")
    st = {g["gate"]: g["status"] for g in ev["gates"]}
    assert not ev["ready"] and st["differential"] == "missing" and st["business_approval"] == "missing"
    assert st["data_reconciliation"] == "not-applicable" and "self-declared" in ev["auth_mode"]
    with pytest.raises(ValueError, match="mandatory"):
        guardian.set_config(pid, {"security": {"required": False}}, "me")
    with pytest.raises(PermissionError, match="not waivable"):
        guardian.waive(pid, fs["WHLBILL.cbl"], "generated:python", "differential", "we accept the risk", "Pat", "business-owner")
    with pytest.raises(guardian.Blocked):
        guardian.release(pid, fs["WHLBILL.cbl"], "generated:python", "me")


@needs_java
def test_release_stale_block_waiver_and_rollback():
    pid, fs = _demo()
    fid = fs["WHLBILL.cbl"]
    for cand in ("generated:python", "generated:java"):
        service.run_differential(pid, fid, cand, 20261130, 50)
        formal.run_verification(pid, fid, cand)
        guardian.approve_release(pid, fid, cand, "Pat", "business-owner", "ok")
    security.scan_project(pid)
    r1 = guardian.release(pid, fid, "generated:python", "Rita")
    assert r1["active"] and all(r1["integrity"].values())
    assert (guardian.release_artifact_dir(pid, r1["id"]) / "manifest.json").exists()
    r2 = guardian.release(pid, fid, "generated:java", "Rita")
    assert r2["active"] and not guardian.get_release(pid, r1["id"])["active"]
    # waivable gate: documented risk acceptance, voided when evidence changes
    guardian.set_config(pid, {"rule_coverage": {"min_tested_fraction": 1.01}}, "Rita")
    ev = guardian.evaluate(pid, fid, "generated:java")
    assert not ev["ready"] and ev["blocking"] == ["rule_coverage"]
    with pytest.raises(guardian.Blocked):
        guardian.rollback(pid, r1["id"], "Rita")  # rollback re-checks gates and refuses unsafe releases
    with pytest.raises(ValueError):
        guardian.waive(pid, fid, "generated:java", "rule_coverage", "short", "Pat", "business-owner")
    ok = guardian.waive(pid, fid, "generated:java", "rule_coverage", "coverage threshold intentionally strict for demo",
                        "Pat", "business-owner")
    g = next(x for x in ok["gates"] if x["gate"] == "rule_coverage")
    assert ok["ready"] and g["status"] == "waived" and g["verified"] is False
    guardian.set_config(pid, {"rule_coverage": {"min_tested_fraction": 0.8}}, "Rita")
    # stale evidence blocks; rollback revalidates on the restored artifact and restores it exactly
    from app import twin as tw
    tw.GENERATOR_VERSION = "changed"
    try:
        assert "differential" in guardian.evaluate(pid, fid, "generated:python")["blocking"]
        rb = guardian.rollback(pid, r1["id"], "Rita")
        assert rb["kind"] == "rollback" and rb["rollback_of"] == r1["id"] and rb["active"]
        assert rb["candidate_sha256"] == r1["candidate_sha256"]
        assert any("revalidated" in n for n in rb["rollback_notes"])
        assert service._candidate(pid, fid, f"release:{r1['id']}")[1] == service._candidate(pid, fid, "generated:python")[1]
    finally:
        tw.GENERATOR_VERSION = "1"
    pp = passport.build(pid, fid, f"release:{r1['id']}")["passport"]
    assert pp["releases"] and pp["release_gates"]["auth_mode"].startswith("local-demo")
    assert all(g["verified"] == (g["status"] == "pass") for g in pp["release_gates"]["gates"])
    assert pp["audit_chain"]["intact"]


def test_audit_chain_detects_edits_but_is_not_tamper_proof():
    pid, _ = _demo()
    history.audit(pid, "x", "y", "me", {"a": 1})
    assert history.verify_chain(pid)["intact"]
    with pytest.raises(sqlite3.DatabaseError):
        with db.tx() as c:
            c.execute("UPDATE audit_events SET actor = 'mallory' WHERE project_id = ?", (pid,))
    with db.tx() as c:  # someone with raw DB access can drop the trigger: the chain still exposes the edit
        c.execute("DROP TRIGGER audit_no_update")
        c.execute("UPDATE audit_events SET actor = 'mallory' WHERE id = (SELECT MAX(id) FROM audit_events WHERE project_id = ?)",
                  (pid,))
    v = history.verify_chain(pid)
    assert v["intact"] is False and v["broken_at"]
    assert "not tamper-proof" in history.verify_chain(_demo()[0])["note"]
    db.reset()
