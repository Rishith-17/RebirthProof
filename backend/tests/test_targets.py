"""Phase 1.5: target adapters, Java generation/execution, target-independent verification, evidence, benchmark."""
import re

import pytest

from app import service, targets, twin
from app.cobol.lexer import UnsupportedSyntax
from app.cobol.parser import parse_program
from app.cobol.translator import translate
from app.targets.recommend import recommend
from conftest import COBOL_SRC, FAULTY_JAVA_SRC, FAULTY_SRC, make_zip, needs_java

DEMO_INPUT = {"IN-CUST-TYPE": "S", "IN-QTY": "100", "IN-UNIT-PRICE": "100.00", "IN-TAX-FLAG": "N", "IN-FREIGHT-FLAG": "N"}


def _prog(proc: str, data: str = "01 A PIC 9(3).") -> str:
    head = ["       IDENTIFICATION DIVISION.", "       PROGRAM-ID. T.", "       DATA DIVISION.",
            "       WORKING-STORAGE SECTION."] + ["       " + x for x in data.splitlines()]
    return "\n".join(head + ["       PROCEDURE DIVISION.", "       MAIN-PARA."] +
                     ["           " + x for x in proc.splitlines()]) + "\n"


def test_registry_and_planned_targets():
    cat = {c["id"]: c for c in targets.catalogue()}
    assert {"python", "java"} <= set(targets.REGISTRY)
    for planned in ("csharp", "typescript", "go", "rust"):
        assert cat[planned]["status"] == "planned" and cat[planned]["available"] is False
        with pytest.raises(ValueError, match="planned"):
            targets.get(planned)
    assert cat["java"]["numeric_model"].startswith("java.math.BigDecimal")


def test_python_adapter_is_the_phase1_translator():
    p = parse_program(COBOL_SRC)
    assert targets.get("python").generate(p, COBOL_SRC)["code"] == translate(p, COBOL_SRC)["code"]


def test_java_generation_is_readable_fixed_point_and_mapped():
    g = targets.get("java").generate(parse_program(COBOL_SRC), COBOL_SRC)
    code = g["code"]
    assert g["filename"] == "Whlbill.java" and "public class Whlbill {" in code
    assert "void pricePara() {" in code and "wsDiscRate.set(bd(\"0.10\"), false);" in code
    assert not re.search(r"\b(double|float)\b", code)
    assert any(m["kind"] == "EVALUATE" and m["cobol"][0] == 85 for m in g["mapping"])
    lines = code.splitlines()
    ev = next(m for m in g["mapping"] if m["kind"] == "EVALUATE")
    assert "COBOL L85-94: EVALUATE TRUE" in lines[ev["java"][0] - 1]


def test_java_rejects_non_literal_exponent():
    src = _prog("COMPUTE A = A ** A.")
    translate(parse_program(src), src)  # Python supports it
    with pytest.raises(UnsupportedSyntax, match="exponent") as ei:
        targets.get("java").generate(parse_program(src), src)
    assert ei.value.line == 8


def test_recommendation_is_deterministic():
    r1 = recommend(["Java"], "jvm", ["type-safety"], {"cobol": 1})
    r2 = recommend(["Java"], "jvm", ["type-safety"], {"cobol": 1})
    assert r1 == r2
    if targets.get("java").available():
        assert r1["recommended"] == "java"
    py = recommend(["python"], "any", ["data-analytics"], {"python": 2})
    assert py["recommended"] == "python"
    assert "csharp" in py["planned_not_implemented"]
    with pytest.raises(ValueError):
        recommend([], "any", ["fastest"])


def test_targets_api(client):
    r = client.get("/api/targets").json()
    assert [t["id"] for t in r][:2] == ["python", "java"]
    assert client.post("/api/targets/recommend", json={"team_languages": ["python"], "priorities": ["rapid-iteration"]}).status_code == 200


@needs_java
def test_java_name_collisions_compile_and_run():
    src = _prog("PERFORM WAIT.\nSTOP RUN.", "01 INT PIC 9(3).\n01 RP-OUT PIC X(2) VALUE \"OK\".")
    src += "       WAIT.\n           MOVE 7 TO INT\n           DISPLAY \"V=\" INT RP-OUT.\n"
    g = targets.get("java").generate(parse_program(src), src)
    assert "void wait_()" in g["code"] and "final Num int_" in g["code"] and "rpOut_" in g["code"]
    res = targets.get("java").execute(g["code"], [{"id": "1", "stdin": ""}])
    assert res["compile"]["exit_code"] == 0, res["compile"]["stderr"]
    assert res["cases"][0]["stdout"] == "V=007OK\n"


@needs_java
def test_full_dataset_python_and_java_equivalent_and_faults_detected(client):
    files = {"WHLBILL.cbl": COBOL_SRC, "faulty_migration_whlbill.py": FAULTY_SRC,
             "FaultyMigrationWhlbill.java": FAULTY_JAVA_SRC}
    up = client.post("/api/projects", files={"file": ("demo.zip", make_zip(files))}).json()
    pid = up["project_id"]
    fs = {f["path"]: f["id"] for f in client.get(f"/api/projects/{pid}").json()["files"]}
    cob = fs["WHLBILL.cbl"]
    conv = client.post(f"/api/projects/{pid}/convert", json={"file_id": cob, "target": "java"}).json()
    assert conv["target"] == "java" and conv["name"] == "Whlbill.java"
    assert client.get(f"/api/projects/{pid}/artifacts/{conv['artifact_id']}/download").text == conv["code"]
    body = {"file_id": cob, "seed": 20261130, "random_cases": 100}
    for cand in ("generated:python", "generated:java"):
        s = client.post(f"/api/projects/{pid}/twin/differential", json={**body, "candidate": cand}).json()["summary"]
        assert (s["cases"], s["mismatches"], s["verdict"]) == (1001, 0, "EQUIVALENT-ON-TESTED-INPUTS"), cand
    for cand in (f"file:{fs['faulty_migration_whlbill.py']}", f"file:{fs['FaultyMigrationWhlbill.java']}"):
        d = client.post(f"/api/projects/{pid}/twin/differential", json={**body, "candidate": cand}).json()
        s = d["summary"]
        assert s["cases"] == 1001 and s["mismatches"] == 48, cand
        assert s["headline"]["inputs"] == DEMO_INPUT
        assert {"key": "TOTAL", "original": "9000.00", "candidate": "10000.00"} in s["headline"]["diffs"]
        assert {m["inputs"]["IN-QTY"] for m in d["mismatches"]} == {"100"}
    single = client.post(f"/api/projects/{pid}/twin/run",
                         json={"file_id": cob, "candidate": "generated:java", "inputs": DEMO_INPUT}).json()
    assert single["match"] and single["target"] == "java" and "TOTAL=       9000.00" in single["candidate"]["stdout"]


@needs_java
def test_evidence_persisted_and_invalidated(client, monkeypatch):
    pid = service.create_project("ev", [("WHLBILL.cbl", COBOL_SRC)])
    fid = service.get_project(pid)["files"][0]["id"]
    service.run_differential(pid, fid, "generated:java", 3, 0)
    run = service.list_runs(pid)[0]
    assert run["target"] == "java" and not run["stale"]
    assert run["toolchain"]["candidate"].startswith("openjdk") and "cobc" in run["toolchain"]["original"]
    assert run["source_sha256"] == service.sha(COBOL_SRC) and len(run["config_hash"]) == 64
    ev = {t["id"]: t for t in service.target_evidence(pid, fid)}
    assert ev["java"]["latest_verification"]["summary"]["mismatches"] == 0
    assert ev["csharp"]["status"] == "planned"
    monkeypatch.setattr(twin, "GENERATOR_VERSION", "test-changed")
    assert "translator, generator, worker image or limits changed" in service.list_runs(pid)[0]["stale_reasons"]
    monkeypatch.undo()
    from app import db
    with db.tx() as c:
        c.execute("UPDATE files SET sha256 = 'changed' WHERE id = ?", (fid,))
    assert "COBOL source changed" in service.list_runs(pid)[0]["stale_reasons"]


@needs_java
def test_benchmark_records_measured_values():
    pid = service.create_project("bench", [("WHLBILL.cbl", COBOL_SRC)])
    fid = service.get_project(pid)["files"][0]["id"]
    rep = service.run_benchmark(pid, fid, ["python", "java"], repeats=1)
    assert rep["cases_per_run"] == 1001 and set(rep["subjects"]) == {"cobol", "python", "java"}
    for name, sub in rep["subjects"].items():
        r = sub["runs"][0]
        assert r["failed_cases"] == 0 and r["host_wall_ms"] > 0 and r["driver_elapsed_ms"] > 0
        assert 0 < r["container_roundtrip_ms"] < r["host_wall_ms"]
        assert r["case_latency_ms"]["n"] == (1001 - service.JAVA_WARMUP_CASES if name == "java" else 1001)
        assert r["exec_peak_rss_kb"] > 0
    assert rep["subjects"]["python"]["runs"][0]["compile_ms"] is None
    assert rep["subjects"]["java"]["runs"][0]["compile_ms"] > 0 and rep["subjects"]["cobol"]["runs"][0]["compile_ms"] > 0
    assert service.list_benchmarks(pid)[0]["id"] == rep["benchmark_id"]
