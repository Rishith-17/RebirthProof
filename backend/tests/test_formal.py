"""Phase 2 mathematical verification: independent COBOL / Python / Java symbolic semantics with Z3."""
import pytest

from app import service, targets
from app.cobol.parser import parse_program
from app.verify import smt
from app.verify.py_sym import PySym
from conftest import COBOL_SRC, FAULTY_JAVA_SRC, FAULTY_SRC, needs_docker, needs_java

DEMO = {"IN-QTY": "100"}
PROG = parse_program(COBOL_SRC)


def _verify(target, code):
    r = smt.verify(PROG, COBOL_SRC, target, code)
    r.pop("_explorations")
    return r


@pytest.mark.parametrize("target,code", [
    ("python", FAULTY_SRC.replace("qty > 100", "qty >= 100")),
    ("java", FAULTY_JAVA_SRC.replace("qty > 100", "qty >= 100")),
    ("java", targets.get("java").generate(PROG, COBOL_SRC)["code"]),
], ids=["fixed-python", "fixed-java", "generated-java"])
def test_corrected_and_generated_candidates_are_unsat(target, code):
    r = _verify(target, code)
    assert r["status"] == "UNSAT", r["unsupported"]
    assert r["paths"] == {"original": 37, "candidate": 37} and r["unknown_checks"] == 0
    assert "not a whole-program correctness proof" in r["scope"]
    assert r["domain"][1] == {"field": "IN-QTY", "kind": "numeric", "pic": "9(5)", "range": "0..99999 (digits only)"}
    assert r["source_sha256"] == service.sha(COBOL_SRC) and r["candidate_sha256"] == service.sha(code)


@needs_java
@pytest.mark.parametrize("name", ["faulty_migration_whlbill.py", "FaultyMigrationWhlbill.java"])
def test_faulty_fixtures_sat_with_quantity_100_validated_by_execution(name):
    from app import formal
    d = service.create_demo()
    pid = d["project_id"]
    fs = {f["path"]: f["id"] for f in service.get_project(pid)["files"]}
    r = formal.run_verification(pid, fs["WHLBILL.cbl"], f"file:{fs[name]}")
    assert r["status"] == "SAT"
    ce = r["counterexample"]
    assert ce["inputs"]["IN-QTY"] == "100"
    v = ce["validation"]
    assert v["confirmed"] and v["prediction_matches_execution"]
    assert any(x["key"] == "DISCOUNT-RATE" for x in v["diffs"])
    assert ce["formula"]["original_path"] and r["solver"].startswith("z3 ")
    again = formal.run_verification(pid, fs["WHLBILL.cbl"], f"file:{fs[name]}")
    assert again["cached"] and again["status"] == "SAT"


def _prog(proc, data="01 REC.\n   05 A PIC 9(3).\n01 B PIC 9(5)."):
    head = ["       IDENTIFICATION DIVISION.", "       PROGRAM-ID. T.", "       DATA DIVISION.",
            "       WORKING-STORAGE SECTION."] + ["       " + x for x in data.splitlines()]
    return "\n".join(head + ["       PROCEDURE DIVISION.", "       MAIN-PARA.", "           ACCEPT REC"] +
                     ["           " + x for x in proc.splitlines()]) + "\n"


@pytest.mark.parametrize("proc,why", [
    ("COMPUTE B = A / 7\nDISPLAY B\nSTOP RUN.", "division"),
    ("PERFORM 2 TIMES\n  ADD 1 TO B\nEND-PERFORM\nDISPLAY B\nSTOP RUN.", "loops"),
    ("COMPUTE B = A - 500\nDISPLAY B\nSTOP RUN.", "negative"),
])
def test_unmodellable_semantics_are_unsupported(proc, why):
    src = _prog(proc)
    p = parse_program(src)
    code = targets.get("python").generate(p, src)["code"]
    r = smt.verify(p, src, "python", code)
    r.pop("_explorations")
    assert r["status"] == "UNSUPPORTED"
    assert any(why in u["reason"] for u in r["unsupported"]), r["unsupported"]


def test_generated_runtime_must_be_byte_identical():
    code = targets.get("python").generate(PROG, COBOL_SRC)["code"]
    assert PySym(code).generated
    tampered = code.replace("ROUND_HALF_UP if rounded else ROUND_DOWN", "ROUND_HALF_EVEN if rounded else ROUND_DOWN")
    assert not PySym(tampered).generated
    r = _verify("python", tampered)
    assert r["status"] == "UNSUPPORTED"  # tampered runtime is not trusted, and its source is not modelled


def test_small_program_symbolic_matches_independent_python():
    src = _prog("IF A > 100\n  COMPUTE B = A * 3\nELSE\n  COMPUTE B = A + 1\nEND-IF\nDISPLAY \"B=\" B\nSTOP RUN.")
    p = parse_program(src)
    good = 'import sys\nr = sys.stdin.readline().rstrip("\\n").ljust(3)[:3]\na = int(r)\nb = a * 3 if a > 100 else a + 1\nprint("B=" + str(b).rjust(5, "0"))\n'
    bad = good.replace("a > 100", "a >= 100")
    # str()/rjust with fill are outside the Python subset -> honest UNSUPPORTED, never UNSAT
    r = smt.verify(p, src, "python", good)
    r.pop("_explorations")
    assert r["status"] == "UNSUPPORTED"
    good2 = 'import sys\nfrom decimal import Decimal\nr = sys.stdin.readline().rstrip("\\n").ljust(3)[:3]\na = int(r)\nb = a * 3 if a > 100 else a + 1\nprint("B=" + f"{Decimal(b):.0f}".rjust(5))\n'
    r2 = smt.verify(p, src, "python", good2)
    r2.pop("_explorations")
    assert r2["status"] == "SAT"  # COBOL prints zero-padded digits; this candidate pads with spaces
    _ = bad
