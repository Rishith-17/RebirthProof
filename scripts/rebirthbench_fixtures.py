"""Lazarus Challenge fixture loader (shared by the benchmark and the UI demo). Loads ONLY the program files of a case into a
project; ground-truth files (bench/ground_truth.json, bench/heldout_truth.json) are never read here, so nothing about the
seeded defects reaches a project or an agent. Case ids: c1..c5 (development set, bench/challenge), h1..h4 (held-out, bench/heldout)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
CASES = ROOT / "bench" / "challenge"
HELDOUT = ROOT / "bench" / "heldout"
HELDOUT2 = ROOT / "bench" / "heldout2"  # second held-out set (n1..n6): written after the Phase 7.1 fixes, never used for development


def case_dir(case: str) -> Path:
    return (HELDOUT if case.startswith("h") else HELDOUT2 if case.startswith("n") else CASES) / case


def load_case(case: str) -> str:
    from app import service
    d = case_dir(case)
    files = [(p.name, p.read_text(encoding="utf-8")) for p in sorted(d.iterdir()) if p.is_file()]
    return service.create_project(f"Case {case.upper()} (synthetic)", files, trusted=True)


if __name__ == "__main__":
    import json
    import os
    import tempfile
    os.environ.setdefault("RP_DATA_DIR", tempfile.mkdtemp(prefix="rp-fix-"))
    from app import service
    out = {}
    cases = sys.argv[1:] or sorted(p.name for p in CASES.iterdir())
    for case in cases:
        pid = load_case(case)
        p = service.get_project(pid)
        cob = next(f for f in p["files"] if f["language"] == "cobol")
        cand = next((f for f in p["files"] if f["language"] in ("python", "java")), None)
        try:
            s = service.run_differential(pid, cob["id"], f"file:{cand['id']}", 20261130, 100)["summary"]
            out[case] = {k: s[k] for k in ("cases", "mismatches", "verdict")} | {"headline": s["headline"]}
            if any(f["path"].endswith(".json") for f in p["files"]):
                from app import policy
                pr = policy.run(pid, cob["id"], [f"file:{cand['id']}"])
                out[case]["policy"] = {x["assertion"]: [x["classification"], x.get("original_violations"), x.get("candidate_violations")] for x in pr["candidates"][0]["findings"]}
        except Exception as e:  # noqa: BLE001
            out[case] = {"error": f"{type(e).__name__}: {str(e)[:300]}"}
    print(json.dumps(out, indent=1))
