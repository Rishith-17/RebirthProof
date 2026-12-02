"""Reproducible competition benchmark: drives a running RebirthProof server through its public HTTP API and writes
docs/BENCHMARK.md + docs/benchmark.json with what was actually measured (timestamps, seeds, hashes, durations).

    python -m uvicorn app.main:app --app-dir backend --port 8018   # with RP_DATA_DIR pointing at an empty directory
    python scripts/benchmark_report.py http://127.0.0.1:8018

Nothing here is estimated. Each section states whether its defect is seeded (a deliberately faulty fixture), naturally
discovered, sampled or mathematically checked within a declared domain. Needs the Docker worker images.
"""
import json
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8018").rstrip("/")
R: dict = {"server": BASE, "started": time.strftime("%Y-%m-%d %H:%M:%S"), "sections": {}}


def call(method: str, path: str, body=None, timeout=1800, raw=False):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(BASE + path, data=data, method=method, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        out = r.read()
    return out.decode() if raw else json.loads(out) if out[:1] in (b"{", b"[") else out.decode()


def section(name: str, kind: str):
    def deco(fn):
        if ONLY_PASSPORT and name != "proof_passport":
            return fn
        t0 = time.perf_counter()
        try:
            out = fn()
            R["sections"][name] = {"evidence_kind": kind, "ok": True, **out}
        except Exception as e:  # noqa: BLE001 - record the failure, keep going
            R["sections"][name] = {"evidence_kind": kind, "ok": False, "error": f"{type(e).__name__}: {e}"}
        R["sections"][name]["seconds"] = round(time.perf_counter() - t0, 1)
        print(f"[{'ok' if R['sections'][name]['ok'] else 'FAIL'}] {name} ({R['sections'][name]['seconds']} s)", flush=True)
        return fn
    return deco


def project(kind: str):
    p = call("POST", {"wholesale": "/api/demo", "payroll": "/api/demo/payroll", "inventory": "/api/demo/inventory"}[kind])["project_id"]
    files = {f["path"]: f["id"] for f in call("GET", f"/api/projects/{p}")["files"]}
    return p, files


def job(j: dict) -> dict:
    while j["status"] in ("queued", "running"):
        time.sleep(3)
        j = call("GET", f"/api/jobs/{j['id']}")
    if j["status"] != "succeeded":
        raise RuntimeError(f"job {j['id']} {j['status']}: {j.get('error')}")
    return j["result"]


ONLY_PASSPORT = sys.argv[2] if len(sys.argv) > 2 else None  # optional: existing wholesale project id
if ONLY_PASSPORT:
    R = json.loads((ROOT / "docs" / "benchmark.json").read_text(encoding="utf-8"))
    W = ONLY_PASSPORT
    WF = {f["path"]: f["id"] for f in call("GET", f"/api/projects/{W}")["files"]}
else:
    W, WF = project("wholesale")
COB, FPY, FJAVA = WF["WHLBILL.cbl"], f"file:{WF['faulty_migration_whlbill.py']}", f"file:{WF['FaultyMigrationWhlbill.java']}"


@section("differential_generated_targets", "deterministic differential (boundary + seeded random cases), tested inputs only")
def _():
    out = {}
    for t in ("python", "java"):
        call("POST", f"/api/projects/{W}/convert", {"file_id": COB, "target": t})
        s = call("POST", f"/api/projects/{W}/twin/differential", {"file_id": COB, "candidate": f"generated:{t}", "random_cases": 100})["summary"]
        out[t] = {k: s[k] for k in ("cases", "mismatches", "verdict", "seed", "case_set_sha256")}
    return out


@section("billing_counterexample_and_repair", "SEEDED defect (faulty fixtures); hunt = boundary + Hypothesis + precision + invalid inputs")
def _():
    out = {}
    for t, cand in (("python", FPY), ("java", FJAVA)):
        s = call("POST", f"/api/projects/{W}/twin/differential", {"file_id": COB, "candidate": cand, "random_cases": 100})["summary"]
        out[f"faulty_{t}_differential"] = {k: s[k] for k in ("cases", "mismatches", "verdict")}
    single = call("POST", f"/api/projects/{W}/twin/run", {"file_id": COB, "candidate": FPY, "inputs": {"IN-CUST-TYPE": "S", "IN-QTY": "100", "IN-UNIT-PRICE": "100.00", "IN-TAX-FLAG": "N", "IN-FREIGHT-FLAG": "N"}})
    tot = lambda s: next((l.split("=", 1)[1].strip() for l in s.splitlines() if l.startswith("TOTAL=")), None)  # noqa: E731
    out["qty100_price100"] = {"cobol_TOTAL": tot(single["original"]["stdout"]), "candidate_TOTAL": tot(single["candidate"]["stdout"]), "match": single["match"]}
    h = call("POST", f"/api/projects/{W}/hunt", {"file_id": COB, "candidate": FPY})
    out["hunt"] = {"cases": h["summary"]["cases"], "origins": h["summary"]["origins"], "outcomes": h["summary"]["outcomes"],
                   "minimal_counterexample": h["summary"]["minimal_counterexample"],
                   "affected_rules": [f"{r['rule_id']} {r['condition']}" for r in (h.get("minimal") or {}).get("rules", [])[:3]]}
    rep = call("POST", f"/api/projects/{W}/repairs", {"file_id": COB, "candidate": FPY})
    rows = [r for r in call("GET", f"/api/projects/{W}/repairs") if r["status"] == "proposed"]
    out["repair"] = {"status": rep["status"], "defect": rep.get("defect") and f"{rep['defect']['rule_id']} {rep['defect']['condition']}",
                     "evidence": rows[0]["evidence"] if rows else None, "patch": rows[0]["patch"] if rows else None,
                     "note": "proposed only; acceptance needs a named reviewer (local demo identity)"}
    return out


@section("mathematical_verification", "bounded Z3 check over the declared input domain only")
def _():
    out = {}
    for name, cand in (("generated_python", "generated:python"), ("faulty_python", FPY)):
        f = call("POST", f"/api/projects/{W}/formal", {"file_id": COB, "candidate": cand})
        ce = f.get("counterexample") or {}
        out[name] = {"status": f["status"], "scope": f.get("scope"), "domain": f.get("domain"), "assumptions": f.get("assumptions"),
                     "unsupported": f.get("unsupported"), "duration_ms": f.get("duration_ms"),
                     "counterexample_inputs": ce.get("inputs"), "counterexample_confirmed_by_execution": (ce.get("validation") or {}).get("confirmed")}
    return out


@section("numerical_precision", "NATURALLY DISCOVERED implementation defects (Phase 1.5), now regression-tested against cobc")
def _():
    s = R["sections"].get("billing_counterexample_and_repair", {}).get("hunt", {})
    return {"hunt_precision_cases_on_faulty": (s.get("origins") or {}).get("precision"),
            "findings": ["Division: GnuCOBOL truncates the quotient at max(sa - sb, 0) + 38 decimal places (cob_decimal_div); Phase 1 used a "
                         "40-significant-digit rule that diverged. Python and Java runtimes now emulate GnuCOBOL; 258 cobc cases in test_semantics_gnucobol.py.",
                         "Uninitialised numeric-edited fields: checked against cobc (MOVE ZERO formatting); the runtimes already matched."],
            "source": "backend/tests/test_semantics_gnucobol.py, docs/COBOL_SUBSET.md"}


@section("mutation_and_adaptive", "mutation testing (score excludes invalid/timed-out; survivors may be equivalent mutants)")
def _():
    body = {"file_id": COB, "candidate": "generated:python", "limit": 30}
    before = call("POST", f"/api/projects/{W}/mutation", body)["summary"]
    ad = call("POST", f"/api/projects/{W}/adaptive", {"file_id": COB, "candidate": "generated:python", "limit": 6})
    after = call("POST", f"/api/projects/{W}/mutation", body)["summary"]
    pick = lambda s: {"counts": s["counts"], "mutation_score": s.get("mutation_score"), "suite_cases": s.get("suite_cases")}  # noqa: E731
    return {"before": pick(before), "adaptive": {"survivors_investigated": ad["survivors_investigated"], "counts": ad["counts"],
            "regression_cases_added_total": ad["regression_cases"]}, "after": pick(after)}


P, PF = project("payroll") if not ONLY_PASSPORT else (None, {})


@section("inherited_payroll_defect", "independent business policy vs legacy behaviour (synthetic policy)")
def _():
    call("POST", f"/api/projects/{P}/convert", {"file_id": PF["PAYROLL.cbl"], "target": "python"})
    r = call("POST", f"/api/projects/{P}/policy", {"file_id": PF["PAYROLL.cbl"], "candidates": ["generated:python", f"file:{PF['incomplete_migration_paycalc.py']}"]})
    return {"policy_id": r["policy_id"], "cases": r["cases"], "original_violations": {k: f"{v['violations']}/{v['applicable']}" for k, v in r["original"]["results"].items()},
            "candidates": {c["candidate"]: {"matches_original_cases": c["matches_original_cases"],
                                             "findings": {f["assertion"]: f["classification"] for f in c["findings"]}} for c in r["candidates"]}}


I, IF = project("inventory") if not ONLY_PASSPORT else (None, {})


@section("inventory_replay", "SEEDED reorder defect (faulty fixture); synthetic 2025 history through the external state adapter")
def _():
    ds = {d["name"]: d["id"] for d in call("POST", f"/api/projects/{I}/datasets/demo")}
    out = {}
    for name, cand in (("generated_python", "generated:python"), ("faulty_python", f"file:{IF['faulty_migration_invctl.py']}")):
        rid = job(call("POST", f"/api/projects/{I}/replays", {"file_id": IF["INVCTL.cbl"], "candidate": cand, "dataset_id": ds["inventory_txns_2025.csv"],
                                                             "domain": "inventory", "opening_dataset_id": ds["inventory_opening_2025.csv"]}))["replay_id"]
        s = call("GET", f"/api/projects/{I}/replays/{rid}")["summary"]
        out[name] = {k: s.get(k) for k in ("transactions", "discrepancies", "first_discrepancy", "verdict")}
    return out


@section("database_reconciliation", "exact record-level reconciliation (Decimal), synthetic data")
def _():
    ds = {d["name"]: d["id"] for d in call("GET", f"/api/projects/{I}/datasets")}
    mapping = call("GET", "/api/datamig/demo-mapping")
    m = call("POST", f"/api/projects/{I}/migrations", {"dataset_id": ds["customer_accounts_legacy.csv"], "table": None, "mapping": mapping})
    own = call("POST", f"/api/projects/{I}/migrations/{m['migration_id']}/reconcile", {})
    ext = call("POST", f"/api/projects/{I}/migrations/{m['migration_id']}/reconcile", {"external_dataset_id": ds["customer_accounts_migrated_corrupted.csv"]})
    return {"source_rows": m["source_rows"], "migrated": m["migrated"], "rejected": m["rejected"], "self_reconciliation": own["status"],
            "external_copy": ext["status"], "external_mismatches": [{k: x[k] for k in ("key", "column", "expected", "actual")} for x in ext["mismatches"][:5]],
            "money": ext["money"]}


@section("historical_billing", "SEEDED defect replayed over synthetic 2025 billing history; observed totals only (no projection)")
def _():
    ds = {d["name"]: d["id"] for d in call("POST", f"/api/projects/{W}/datasets/demo")}
    rid = job(call("POST", f"/api/projects/{W}/replays", {"file_id": COB, "candidate": FPY, "dataset_id": ds["billing_2025.csv"], "domain": "billing"}))["replay_id"]
    s = call("GET", f"/api/projects/{W}/replays/{rid}")["summary"]
    return {k: s.get(k) for k in ("transactions", "discrepancies", "net_money_difference", "money_key", "first_discrepancy", "verdict")}


@section("proof_passport", "hash integrity re-checked by an independent script; --rerun repeats recorded cases in Docker")
def _():
    pp = call("POST", f"/api/projects/{W}/passport", {"file_id": COB, "candidate": "generated:python"})["passport"]
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "passport.json"
        f.write_text(call("GET", f"/api/projects/{W}/passport/{pp['integrity']['passport_id']}/download", raw=True), encoding="utf-8")
        res = {}
        for flag in ([], ["--rerun"]):
            p = subprocess.run([sys.executable, str(ROOT / "scripts" / "verify_passport.py"), str(f), *flag], capture_output=True, text=True, timeout=1800)
            res["rerun" if flag else "hashes"] = next((l for l in p.stdout.splitlines() if l.startswith("RESULT")), p.stdout[-300:])
    return {"passport_id": pp["integrity"]["passport_id"], "content_sha256": pp["integrity"]["content_sha256"], "unresolved_risks": len(pp["unresolved_risks"]),
            "release_gates_ready": pp["release_gates"]["ready"], "verify_passport": res}


R["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
(ROOT / "docs" / "benchmark.json").write_text(json.dumps(R, indent=1), encoding="utf-8")
print("wrote docs/benchmark.json")
