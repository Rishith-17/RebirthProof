"""Verify a RebirthProof business regression contract, independently of the RebirthProof server.

    python scripts/verify_contract.py contract.json                              # integrity only
    python scripts/verify_contract.py contract.json --cobol WHLBILL.cbl          # + reject if the legacy source changed (stale)
    python scripts/verify_contract.py contract.json --legacy WHLBILL.cbl         # + re-run GnuCOBOL: expectations reproduce
    python scripts/verify_contract.py contract.json --candidate billing.py       # run a Python/Java candidate against the contract

Candidates run only in the isolated Docker workers (rebirthproof-worker:1 / rebirthproof-java-worker:1). Exit code 0 = all
requested checks passed. Passing is evidence on the listed inputs only, not a correctness proof.
"""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def sha(t: str) -> str:
    return hashlib.sha256(t.encode("utf-8")).hexdigest()


def canonical(o) -> str:
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def main(argv) -> int:
    if not argv:
        print(__doc__)
        return 2
    c = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
    opts = dict(zip(argv[1::2], argv[2::2]))
    ok = True

    def check(name, cond, detail=""):
        nonlocal ok
        ok &= bool(cond)
        print(f"[{'PASS' if cond else 'FAIL'}] {name}{(' - ' + str(detail)) if detail else ''}")
    body = {k: v for k, v in c.items() if k != "integrity"}
    check("integrity: content hash", sha(canonical(body)) == c["integrity"]["content_sha256"])
    check("contract has approved rules and cases", c.get("approved_rules") and c.get("cases"), f"{len(c.get('approved_rules', []))} rules, {len(c.get('cases', []))} cases")
    cases = [{"id": k["id"], "stdin": k["stdin"]} for k in c["cases"]]
    sys.path.insert(0, str(ROOT / "backend"))
    for flag in ("--cobol", "--legacy"):
        if flag in opts:
            src = Path(opts[flag]).read_text(encoding="utf-8")
            check("not stale: legacy source hash matches the contract", sha(src) == c["program"]["cobol_sha256"], opts[flag])
    if "--legacy" in opts:
        from app import sandbox  # noqa: E402
        out = {x["id"]: x for x in sandbox.run_batch("cobol", Path(opts["--legacy"]).read_text(encoding="utf-8"), cases)["cases"]}
        same = sum(out[k["id"]]["stdout"] == k["expected_stdout"] for k in c["cases"])
        check("legacy: GnuCOBOL reproduces every expected output", same == len(cases), f"{same}/{len(cases)}")
    if "--candidate" in opts:
        from app import targets  # noqa: E402
        p = Path(opts["--candidate"])
        lang = {".py": "python", ".java": "java"}.get(p.suffix)
        adapter = targets.by_file_language(lang) if lang else None
        if adapter is None:
            check("candidate language supported (Python or Java)", False, p.suffix)
            return 1
        res = adapter.execute(p.read_text(encoding="utf-8"), cases)
        if res.get("compile") and res["compile"]["exit_code"] != 0:
            check("candidate compiles", False, res["compile"]["stderr"][:300])
            return 1
        got = {x["id"]: x for x in res["cases"]}
        failing = []
        for k in c["cases"]:
            g = got[k["id"]]
            if adapter.normalize_output(g["stdout"]) != k["expected_stdout"] or g["exit_code"] != k["expected_exit_code"]:
                failing.append(k)
        check("candidate satisfies every contract case", not failing, f"{len(cases) - len(failing)}/{len(cases)} passed")
        for k in failing[:10]:
            exp = k["expected"]
            act = {a: b.strip() for a, _, b in (ln.partition("=") for ln in adapter.normalize_output(got[k["id"]]["stdout"]).splitlines()) if _}
            diff = {key: (exp.get(key), act.get(key)) for key in set(exp) | set(act) if exp.get(key) != act.get(key)}
            print(f"    {k['id']} ({k['why']}) inputs={k['inputs']} expected vs actual: {diff}")
    print("RESULT:", "PASS" if ok else "FAIL", "(listed inputs only; not a correctness proof)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
