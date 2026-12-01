"""Change-aware regression checks for Kiro hooks.

Runs only the test modules affected by files that changed since the last successful check
(content hashes of `git status` paths, stamped in .kiro/.last_check.json, gitignored).
Save and stop hooks share the stamp, so the same change is never tested twice.

  python scripts/targeted_tests.py          # targeted (hooks)
  python scripts/targeted_tests.py --full   # complete suite (manual / phase completion)
"""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STAMP = ROOT / ".kiro" / ".last_check.json"
T = "backend/tests/"
MAP = [  # (path prefix, test modules)
    ("backend/tests/conftest.py", ["ALL"]),
    ("backend/tests/", ["SELF"]),
    ("backend/app/cobol/", ["test_cobol_subset.py", "test_semantics_gnucobol.py", "test_targets.py"]),
    ("backend/app/targets/", ["test_targets.py", "test_semantics_gnucobol.py"]),
    ("backend/app/sandbox.py", ["test_security.py", "test_targets.py"]),
    ("backend/app/uploads.py", ["test_security.py"]),
    ("backend/app/ai.py", ["test_ai.py"]),
    ("backend/app/twin.py", ["test_cobol_subset.py", "test_acceptance.py", "test_targets.py", "test_phase2_flows.py"]),
    ("backend/app/verify/", ["test_formal.py", "test_phase2_flows.py"]),
    ("backend/app/formal.py", ["test_formal.py", "test_phase2_flows.py"]),
    ("backend/app/hunt.py", ["test_phase2_flows.py"]),
    ("backend/app/repair.py", ["test_phase2_flows.py"]),
    ("backend/app/ghost.py", ["test_phase2_flows.py"]),
    ("backend/app/policy.py", ["test_phase2_flows.py"]),
    ("backend/app/mutate.py", ["test_phase2_flows.py"]),
    ("backend/app/mutation.py", ["test_phase2_flows.py"]),
    ("backend/app/passport.py", ["test_phase2_flows.py"]),
    ("scripts/verify_passport.py", ["test_phase2_flows.py"]),
    ("backend/app/", ["test_acceptance.py", "test_targets.py"]),
    ("worker/", ["test_security.py", "test_semantics_gnucobol.py", "test_targets.py"]),
    ("samples/", ["test_acceptance.py", "test_targets.py"]),
]


def changed() -> dict[str, str]:
    out = subprocess.run(["git", "status", "--porcelain", "-uall"], cwd=ROOT, capture_output=True, text=True).stdout
    files = {}
    for line in out.splitlines():
        path = line[3:].split(" -> ")[-1].strip().strip('"')
        p = ROOT / path
        files[path] = hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else "deleted"
    return files


def select(paths) -> set[str]:
    mods = set()
    for path in paths:
        for prefix, tests in MAP:
            if path.startswith(prefix):
                if "ALL" in tests:
                    return {"ALL"}
                mods.update([Path(path).name] if "SELF" in tests else tests)
                break
    return {m for m in mods if m == "ALL" or (ROOT / T / m).exists()}


def main():
    full = "--full" in sys.argv
    if full:
        sys.exit(subprocess.run([sys.executable, "-m", "pytest", T, "-q", "-p", "no:cacheprovider"], cwd=ROOT).returncode)
    now = changed()
    seen = json.loads(STAMP.read_text()) if STAMP.exists() else {}
    fresh = {p: h for p, h in now.items() if seen.get(p) != h}
    mods = select(fresh)
    if not mods:
        print("targeted-tests: no relevant changes since last check")
        return
    args = [T] if "ALL" in mods else [T + m for m in sorted(mods)]
    print("targeted-tests:", " ".join(sorted(mods)))
    rc = subprocess.run([sys.executable, "-m", "pytest", *args, "-q", "-x", "-p", "no:cacheprovider"], cwd=ROOT).returncode
    if rc == 0:
        STAMP.write_text(json.dumps({**seen, **now}))
    sys.exit(rc)


if __name__ == "__main__":
    main()
