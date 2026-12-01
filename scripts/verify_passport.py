"""Standalone Proof Passport verifier.

  python scripts/verify_passport.py passport.json                 # integrity: content + artifact hashes
  python scripts/verify_passport.py passport.json --rerun         # + rerun recorded differential cases in Docker
  python scripts/verify_passport.py passport.json --rerun --symbolic   # + rerun the bounded Z3 check

Hash checks use only the standard library and the passport file. Reruns execute the embedded sources
in the isolated RebirthProof workers (never on the host). Exit 0 = all requested checks passed.
A passing check proves integrity/reproducibility of the recorded evidence, not software correctness."""
import hashlib
import json
import sys
from pathlib import Path


def sha(t: str) -> str:
    return hashlib.sha256(t.encode("utf-8")).hexdigest()


def canonical(o) -> str:
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    p = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
    ok = True

    def check(name, cond, detail=""):
        nonlocal ok
        ok &= bool(cond)
        print(f"[{'PASS' if cond else 'FAIL'}] {name}{(' - ' + detail) if detail else ''}")

    body = {k: v for k, v in p.items() if k != "integrity"}
    check("passport content hash", sha(canonical(body)) == p["integrity"]["content_sha256"])
    a = p["artifacts"]
    check("original source hash", sha(a["original"]["source"]) == a["original"]["sha256"])
    check("candidate source hash", sha(a["candidate"]["source"]) == a["candidate"]["sha256"])
    d = p.get("differential")
    if d:
        check("differential summary consistent", sum(c["match"] for c in d["cases"]) == d["summary"]["matches"])
    if "--rerun" in argv:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
        from app import sandbox, targets  # noqa: E402
        adapter = targets.get(p["subject"]["target"])
        if d:
            cases = [{"id": c["id"], "stdin": c["stdin"]} for c in d["cases"]]
            o = {c["id"]: c for c in sandbox.run_batch("cobol", a["original"]["source"], cases)["cases"]}
            k = {c["id"]: c for c in adapter.execute(a["candidate"]["source"], cases)["cases"]}
            orig_same = sum(o[c["id"]]["stdout"] == c["original_stdout"] for c in d["cases"])
            cand_same = sum(sha(k[c["id"]]["stdout"]) == c["candidate_stdout_sha256"] for c in d["cases"])
            matches = sum(o[c["id"]]["stdout"] == k[c["id"]]["stdout"] and o[c["id"]]["exit_code"] == k[c["id"]]["exit_code"]
                          for c in d["cases"])
            n = len(d["cases"])
            check("rerun: original outputs reproduce", orig_same == n, f"{orig_same}/{n}")
            check("rerun: candidate outputs reproduce", cand_same == n, f"{cand_same}/{n}")
            check("rerun: match count reproduces", matches == d["summary"]["matches"], f"{matches} matches")
        if "--symbolic" in argv and p.get("symbolic"):
            from app.cobol.parser import parse_program  # noqa: E402
            from app.verify import smt  # noqa: E402
            s = p["symbolic"]
            r = smt.verify(parse_program(a["original"]["source"]), a["original"]["source"], adapter.id,
                           a["candidate"]["source"], timeout_ms=s["timeout_ms"], max_paths=s["max_paths"])
            r.pop("_explorations", None)
            check("rerun: symbolic status reproduces", r["status"] == s["status"], f"{r['status']} vs recorded {s['status']}")
    print("RESULT:", "PASS" if ok else "FAIL", "(integrity/reproducibility only; not a correctness certificate)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
