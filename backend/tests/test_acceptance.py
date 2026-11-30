"""Phase 1 acceptance: real upload -> rules -> conversion -> independent execution -> mismatch detection."""
from conftest import needs_docker


def _upload(client, demo_zip):
    r = client.post("/api/projects", files={"file": ("legacy.zip", demo_zip, "application/zip")},
                    data={"name": "acceptance"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["skipped"] == ["billing/README.bin"]
    proj = client.get(f"/api/projects/{body['project_id']}").json()
    files = {f["path"]: f for f in proj["files"]}
    return body["project_id"], files["billing/WHLBILL.cbl"]["id"], files["billing/faulty_migration_whlbill.py"]["id"]


def test_upload_autopsy_and_rules(client, demo_zip):
    pid, cob, _ = _upload(client, demo_zip)
    a = client.get(f"/api/projects/{pid}/autopsy").json()
    assert a["languages"] == {"cobol": 1, "python": 1}
    prog = a["programs"][0]
    assert prog["supported"] and prog["program_id"] == "WHLBILL"
    assert prog["metrics"]["paragraphs"] == 4
    rules = client.get(f"/api/projects/{pid}/rules", params={"file_id": cob}).json()
    tier = [r for r in rules if r["condition"] == "IN-QTY >= 100"]
    assert len(tier) == 1
    t = tier[0]
    assert t["actions"] == ["MOVE 0.10 TO WS-DISC-RATE"]
    assert t["criticality"] == "high" and t["review_status"] == "unreviewed"
    assert "WHEN IN-QTY >= 100" in t["evidence"]["snippet"]
    assert t["precedence"] == ["NOT (IN-QTY >= 1000)", "NOT (IN-QTY >= 500)"]
    r = client.patch(f"/api/projects/{pid}/rules/{t['rule_id']}",
                     json={"file_id": cob, "status": "approved", "note": "matches pricing policy"})
    assert r.json()["review_status"] == "approved"
    client.post(f"/api/projects/{pid}/analyze")  # review survives re-analysis (fingerprint)
    again = [x for x in client.get(f"/api/projects/{pid}/rules", params={"file_id": cob}).json()
             if x["rule_id"] == t["rule_id"]][0]
    assert again["review_status"] == "approved"


def test_conversion_and_download(client, demo_zip):
    pid, cob, _ = _upload(client, demo_zip)
    conv = client.post(f"/api/projects/{pid}/convert", json={"file_id": cob}).json()
    assert "def p_price_para():" in conv["code"]
    assert any(m["kind"] == "EVALUATE" for m in conv["mapping"])
    d = client.get(f"/api/projects/{pid}/artifacts/{conv['artifact_id']}/download")
    assert d.status_code == 200 and d.text == conv["code"]
    assert "attachment" in d.headers["content-disposition"]


@needs_docker
def test_digital_twin_generated_code_is_equivalent(client, demo_zip):
    pid, cob, _ = _upload(client, demo_zip)
    single = client.post(f"/api/projects/{pid}/twin/run", json={
        "file_id": cob, "candidate": "generated",
        "inputs": {"IN-CUST-TYPE": "S", "IN-QTY": "100", "IN-UNIT-PRICE": "100.00",
                   "IN-TAX-FLAG": "N", "IN-FREIGHT-FLAG": "N"}}).json()
    assert single["isolation"] == "docker-worker"
    assert "TOTAL=       9000.00" in single["original"]["stdout"]
    assert single["match"] is True
    diff = client.post(f"/api/projects/{pid}/twin/differential",
                       json={"file_id": cob, "candidate": "generated", "seed": 7, "random_cases": 50}).json()
    s = diff["summary"]
    assert s["cases"] > 500 and s["mismatches"] == 0, diff["mismatches"][:3]
    assert s["verdict"] == "EQUIVALENT-ON-TESTED-INPUTS"


@needs_docker
def test_digital_twin_detects_faulty_migration(client, demo_zip):
    pid, cob, faulty = _upload(client, demo_zip)
    diff = client.post(f"/api/projects/{pid}/twin/differential",
                       json={"file_id": cob, "candidate": f"file:{faulty}", "seed": 7, "random_cases": 50}).json()
    s = diff["summary"]
    assert s["verdict"] == "MISMATCH-DETECTED" and s["mismatches"] > 0
    h = s["headline"]
    assert h["inputs"] == {"IN-CUST-TYPE": "S", "IN-QTY": "100", "IN-UNIT-PRICE": "100.00",
                           "IN-TAX-FLAG": "N", "IN-FREIGHT-FLAG": "N"}
    total = [d for d in h["diffs"] if d["key"] == "TOTAL"][0]
    assert total == {"key": "TOTAL", "original": "9000.00", "candidate": "10000.00"}
    # every mismatch sits exactly on the >=100 boundary
    assert {m["inputs"]["IN-QTY"] for m in diff["mismatches"]} == {"100"}
    runs = client.get(f"/api/projects/{pid}/runs").json()
    assert runs[0]["summary"]["mismatches"] == s["mismatches"]
