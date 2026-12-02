"""Lazarus Challenge fixture loader (shared by the benchmark and the UI demo). Loads ONLY the program files of a case into a
project; bench/ground_truth.json is never read here, so nothing about the seeded defects reaches a project or an agent."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
CASES = ROOT / "bench" / "challenge"


def load_case(case: str) -> str:
    from app import service
    d = CASES / case
    files = [(p.name, p.read_text(encoding="utf-8")) for p in sorted(d.iterdir()) if p.is_file()]
    return service.create_project(f"Challenge {case.upper()} (synthetic)", files, trusted=True)


if __name__ == "__main__":
    import json
    import os
    import tempfile
    os.environ.setdefault("RP_DATA_DIR", tempfile.mkdtemp(prefix="rp-fix-"))
    from app import service
    out = {}
    for case in sorted(p.name for p in CASES.iterdir()):
        pid = load_case(case)
        p = service.get_project(pid)
        cob = next(f for f in p["files"] if f["language"] == "cobol")
        cand = next((f for f in p["files"] if f["language"] in ("python", "java")), None)
        try:
            s = service.run_differential(pid, cob["id"], f"file:{cand['id']}", 20261130, 100)["summary"]
            out[case] = {k: s[k] for k in ("cases", "mismatches", "verdict")} | {"headline": s["headline"]}
        except Exception as e:  # noqa: BLE001
            out[case] = {"error": f"{type(e).__name__}: {str(e)[:300]}"}
    print(json.dumps(out, indent=1))
