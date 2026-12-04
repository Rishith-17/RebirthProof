"""RebirthBench + live Lazarus runs (in-process; needs Docker workers and AWS credentials for the live model).

    $env:AWS_PROFILE="default"; $env:RP_LAZARUS_MODEL_ID="deepseek.v3.2"; $env:RP_LAZARUS_REGION="ap-south-1"
    python scripts/rebirthbench.py live wholesale deep "Find the financial risks in this billing migration."
    python scripts/rebirthbench.py bench [--cases c1,c2,...] [--trials 1]

`bench` compares three approaches on the Lazarus Challenge fixtures (bench/challenge) with ONE generic objective:
  A deterministic: differential (+ policy evaluation when a policy exists), no model;
  B llm-only: the same model reading source files only (no execution), evaluation baseline;
  C lazarus: the hybrid agent with real tools and the Evidence Court.
Ground truth (bench/ground_truth.json) is read only by the scorer, after each run. Writes docs/live/rebirthbench.json.
"""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("RP_DATA_DIR", tempfile.mkdtemp(prefix="rp-bench-"))
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))

from app import config, db, lazarus, service  # noqa: E402
from rebirthbench_fixtures import load_case  # noqa: E402

OBJECTIVE = ("Investigate this application, discover hidden business risks, modernize it, propose repairs for confirmed defects "
             "and determine whether it is ready for release.")
OUT = ROOT / "docs" / "live"
LEDGER = OUT / os.environ.get("RP_BENCH_LEDGER", "spend-final.json")  # spend is always tracked; one ledger per process
CAP_USD = float(os.environ["RP_BENCH_CAP_USD"]) if os.environ.get("RP_BENCH_CAP_USD") else None  # no cap unless one is set
INFRA = ("EndpointConnectionError", "Read timed out", "LoginRefreshRequired", "ConnectionClosed", "ExpiredToken", "ThrottlingException",
         "ServiceUnavailable", "ModelNotReady")


def spent() -> float:
    return json.loads(LEDGER.read_text(encoding="utf-8"))["total_usd"] if LEDGER.exists() else 0.0


def charge(what: str, usage: dict):
    usd = lazarus.cost_usd(usage) or 0.0  # includes cached input at the model's cache rates
    j = json.loads(LEDGER.read_text(encoding="utf-8")) if LEDGER.exists() else {"cap_usd": CAP_USD, "total_usd": 0.0, "items": []}
    j["items"].append({"what": what, "model": config.LAZARUS_MODEL_ID, "usd": round(usd, 4), **{k: usage.get(k, 0) for k in ("inputTokens", "outputTokens", *config.CACHE_USAGE_KEYS)}})
    j["total_usd"] = round(j["total_usd"] + usd, 4)
    OUT.mkdir(parents=True, exist_ok=True)
    LEDGER.write_text(json.dumps(j, indent=1), encoding="utf-8")


def afford(mode: str, what: str) -> bool:
    """Conservative pre-check: the run's whole token budget at the input price plus 25k output tokens."""
    if CAP_USD is None:
        return True
    p = config.LAZARUS_PRICES[config.LAZARUS_MODEL_ID]
    worst = lazarus.BUDGETS[mode]["tokens"] / 1000 * p["input"] + 25 * p["output"] if mode in lazarus.BUDGETS else 0.03
    ok = spent() + worst <= CAP_USD
    if not ok:
        print(f"SKIP {what}: spent ${spent():.2f} + worst case ${worst:.2f} would exceed the ${CAP_USD} cap", flush=True)
    return ok


def credentials_ok(max_wait_s: int = 3600) -> bool:
    """Block until AWS credentials work again (an expired session needs the owner to sign in); never retries a model outcome."""
    import boto3
    t0 = time.time()
    while True:
        try:
            boto3.client("sts", region_name=config.LAZARUS_REGION).get_caller_identity()
            return True
        except Exception as e:  # noqa: BLE001
            if time.time() - t0 > max_wait_s:
                return False
            print(f"waiting for AWS credentials: {type(e).__name__}", flush=True)
            time.sleep(60)


def wait(pid: str, iid: int, timeout=None) -> dict:
    timeout = timeout or lazarus.jobs.MODES["lazarus"]["budget_s"] + 600
    t0 = time.time()
    while time.time() - t0 < timeout:
        inv = lazarus.get(pid, iid)
        if inv["status"] not in ("queued", "running"):
            return inv
        time.sleep(5)
    lazarus.cancel(pid, iid)
    return lazarus.get(pid, iid)


def compact(inv: dict) -> dict:
    tools = [e["payload"].get("tool") for e in inv["events"] if e["kind"] == "tool"]
    return {"investigation_id": inv["id"], "status": inv["status"], "model": inv["model_id"], "usage": inv["usage"], "cost_usd": inv["cost_usd"],
            "tool_sequence": tools, "delegations": [e["summary"] for e in inv["events"] if e["kind"] == "delegation"],
            "hypotheses": [{"id": h["id"], "status": h["status"], "statement": h["statement"]} for h in inv["hypotheses"]],
            "findings": [{"id": f["id"], "classification": f["classification"], "title": f["payload"].get("title"), "claim": f["payload"].get("claim_type"),
                          "severity": f["payload"].get("severity"), "rule": f["payload"].get("business_rule"), "cobol_line": f["payload"].get("cobol_line"),
                          "candidate": f["payload"].get("candidate"), "candidate_line": f["payload"].get("candidate_line"),
                          "observed_keys": sorted((f["payload"].get("observed") or {}).keys()), "differences": f["court"].get("differences"),
                          "policy_classification": f["court"].get("policy_classification"), "attribution": f["court"].get("attribution"),
                          "actor": f.get("actor"), "challenged": bool(f["challenge"])} for f in inv["findings"]],
            "repairs": _repairs(inv["project_id"]),
            "question": inv["question"], "summary": (inv["summary"] or "")[:3000]}


def _repairs(pid: str) -> list[dict]:
    """Repairs the agent requested (synthesised deterministically, never accepted): status and independent verification."""
    from app import repair
    return [{"id": r["id"], "base_candidate": r["base_candidate"], "status": r["status"], "method": r["method"], "patch": (r["patch"] or "")[:600],
             "failing_cases": r["evidence"].get("failing_cases"), "regression": r["evidence"].get("regression"),
             "symbolic": r["evidence"].get("symbolic")} for r in repair.list_repairs(pid)]


def live(kind: str, mode: str, objective: str):
    if not afford(mode, f"live {kind}"):
        return None
    pid = service.create_demo(kind)["project_id"] if kind in ("wholesale", "payroll", "inventory") else load_case(kind)
    service.analyze(pid)
    inv = wait(pid, lazarus.start(pid, objective, mode)["id"])
    charge(f"live {kind} {mode} #{inv['id']}", inv["usage"])
    out = compact(inv) | {"project": kind, "objective": objective, "mode": mode}
    conf = [f for f in inv["findings"] if f["classification"] == "execution-confirmed"]
    if os.environ.get("RP_LIVE_CHALLENGE") == "1" and conf:  # independent Evidence Challenge of the first confirmed finding
        ch = wait(pid, lazarus.challenge(pid, inv["id"], conf[0]["id"])["id"])
        charge(f"challenge {kind} F{conf[0]['id']} #{ch['id']}", ch["usage"])
        after = next(f for f in lazarus.get(pid, inv["id"])["findings"] if f["id"] == conf[0]["id"])
        out["challenge"] = {"finding_id": conf[0]["id"], "status": ch["status"], "usage": ch["usage"], "cost_usd": ch["cost_usd"],
                            "tool_sequence": [e["payload"].get("tool") for e in ch["events"] if e["kind"] == "tool"],
                            "summary": (ch["summary"] or "")[:1500], "finding_after": after["classification"],
                            "history": (after["challenge"] or {}).get("history")}
    slug = config.LAZARUS_MODEL_ID.replace(":", "_").replace("/", "_")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"live-{kind}-{mode}-{slug}-{inv['id']}.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    (OUT / f"live-{kind}-{mode}-{slug}-{inv['id']}.md").write_text(lazarus.dossier_md(pid, inv["id"]), encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("status", "usage", "cost_usd", "tool_sequence", "delegations")}, indent=1))
    for f in out["findings"]:
        print(f)
    return out


# ---- baselines ------------------------------------------------------------------------------------------
def deterministic(pid: str) -> dict:
    p = service.get_project(pid)
    cob = next(f for f in p["files"] if f["language"] == "cobol")
    cand = next(f for f in p["files"] if f["language"] in ("python", "java"))
    t0 = time.perf_counter()
    try:
        service.analyze(pid)
        r = service.run_differential(pid, cob["id"], f"file:{cand['id']}", 20261130, 100)
        keys = sorted({d["key"] for m in r["mismatches"] for d in m["diffs"]})
        out = {"supported": True, "mismatches": r["summary"]["mismatches"], "keys": keys}
        if any(f["path"].endswith(".json") for f in p["files"]):
            from app import policy
            pr = policy.run(pid, cob["id"], [f"file:{cand['id']}"])
            out["policy"] = {x["assertion"]: x["classification"] for x in pr["candidates"][0]["findings"]}
    except Exception as e:  # noqa: BLE001
        out = {"supported": False, "error": str(e)[:200]}
    return out | {"seconds": round(time.perf_counter() - t0, 1)}


def llm_only(pid: str) -> dict:
    from strands import Agent, tool
    from strands.models import BedrockModel
    files = service.get_project(pid)["files"]

    @tool
    def read_file(file_id: int) -> str:
        """Return the full text of one project file."""
        return service.file_row(pid, int(file_id))["text"][:20000]
    listing = ", ".join(f"{f['id']}:{f['path']} ({f['language']})" for f in files)
    agent = Agent(model=BedrockModel(model_id=config.LAZARUS_MODEL_ID, region_name=config.LAZARUS_REGION, **config.lazarus_model_kwargs(config.LAZARUS_MODEL_ID)),
                  tools=[read_file], callback_handler=None,
                  system_prompt="You review legacy COBOL and its migration by reading source only (no execution). Report defects as JSON: "
                                "{\"findings\": [{\"title\", \"cobol_line\", \"candidate_line\", \"output_keys\": [], \"kind\"}], \"supported\": true|false}")
    t0 = time.perf_counter()
    res = agent(f"{OBJECTIVE}\nFiles: {listing}")
    text = str(res)
    try:
        j = json.loads(text[text.find("{"): text.rfind("}") + 1])
    except Exception:  # noqa: BLE001
        j = {"findings": [], "parse_error": True}
    return {"findings": j.get("findings", []), "supported": j.get("supported"), "usage": dict(res.metrics.accumulated_usage),
            "seconds": round(time.perf_counter() - t0, 1), "raw": text[-1500:]}


# ---- scoring (ground truth used only here) -----------------------------------------------------------------
def near(a, b, tol=3):
    try:
        return a is not None and b is not None and abs(int(a) - int(b)) <= tol
    except (TypeError, ValueError):
        return False


def match(defect: dict, f: dict) -> bool:
    keys = set(f.get("observed_keys") or f.get("output_keys") or []) | set((f.get("differences") or {}).keys())
    text = json.dumps(f).lower()
    loc = near(f.get("cobol_line"), defect["cobol_line"]) or near(f.get("candidate_line"), defect["candidate_line"])
    if defect["kind"] == "inherited-policy-violation":
        return ("inherited" in (f.get("policy_classification") or "") or "inherited" in text) and (bool(keys & set(defect["keys"])) or loc)
    return loc or bool(keys & set(defect["keys"]))


def score(case: str, gt: dict, findings: list[dict], counted) -> dict:
    claims = [f for f in findings if counted(f)]
    hit = {d["id"]: any(match(d, f) for f in claims) for d in gt["defects"]}
    fp = [f.get("title") for f in claims if not any(match(d, f) for d in gt["defects"])]
    return {"defects": len(gt["defects"]), "found": sum(hit.values()), "missed": [k for k, v in hit.items() if not v], "false_positives": fp,
            "claims": len(claims)}


def bench(cases: list[str], trials: int, out_name: str = "rebirthbench.json"):
    gt = {**json.loads((ROOT / "bench" / "ground_truth.json").read_text(encoding="utf-8"))["cases"],
          **json.loads((ROOT / "bench" / "heldout_truth.json").read_text(encoding="utf-8"))["cases"],
          **json.loads((ROOT / "bench" / "heldout2_truth.json").read_text(encoding="utf-8"))["cases"]}
    rows = []
    for trial in range(trials):
        for case in cases:
            g = gt[case]
            row = {"case": case, "trial": trial + 1, "title": g["title"], "supported_truth": g["supported"]}
            # A: deterministic
            pid = load_case(case)
            a = deterministic(pid)
            fa = []
            if a.get("supported"):
                if a["mismatches"]:
                    fa.append({"title": "differential mismatch", "observed_keys": a["keys"]})
                for k, v in (a.get("policy") or {}).items():
                    if v != "compliant":
                        fa.append({"title": f"policy {k}", "policy_classification": v, "observed_keys": []})
            row["A_deterministic"] = a | score(case, g, fa, lambda f: True)
            if not afford("quick", f"{case} trial {trial + 1}"):
                break
            # B: LLM-only
            pid = load_case(case)
            try:
                credentials_ok()
                b = llm_only(pid)
                charge(f"B {case} t{trial + 1}", b["usage"])
                row["B_llm_only"] = {k: b[k] for k in ("usage", "seconds", "supported")} | score(case, g, b["findings"], lambda f: True) | {"n_findings": len(b["findings"])}
            except Exception as e:  # noqa: BLE001
                row["B_llm_only"] = {"error": str(e)[:300]}
            # C: Lazarus hybrid
            pid = load_case(case)
            service.analyze(pid) if g["supported"] else None
            t0 = time.perf_counter()
            infra_retries = []
            for attempt in range(4):  # retry ONLY infrastructure failures (network / endpoint / auth / throttling); never model outcomes
                credentials_ok()
                inv = wait(pid, lazarus.start(pid, OBJECTIVE, "quick")["id"])
                charge(f"C {case} t{trial + 1} #{inv['id']}", inv["usage"])
                infra = inv["status"] == "failed" and any(s in (inv["summary"] or "") for s in INFRA)
                if not infra or attempt == 3:
                    break
                infra_retries.append({"investigation_id": inv["id"], "error": (inv["summary"] or "")[:200]})
                print(f"infra failure on {case}, retrying in 60 s: {(inv['summary'] or '')[:120]}", flush=True)
                time.sleep(60)
                pid = load_case(case)
                service.analyze(pid) if g["supported"] else None
            c = compact(inv)
            counted = lambda f: f["classification"] in ("execution-confirmed", "formally-established", "source-supported") and f.get("claim") != "unsupported"  # noqa: E731
            row["C_lazarus"] = {"status": c["status"], "usage": c["usage"], "cost_usd": c["cost_usd"], "seconds": round(time.perf_counter() - t0, 1),
                                "tool_sequence": c["tool_sequence"], "n_findings": len(c["findings"]),
                                "evidence_validity": (sum(f["classification"] != "rejected" for f in c["findings"]) / len(c["findings"])) if c["findings"] else None,
                                "unsupported_reported": any(f["classification"] == "unsupported" for f in c["findings"]),
                                "infra_retries": infra_retries,
                                "observations": sum(f["classification"] == "observation" for f in c["findings"]),
                                "suspected_or_inconclusive": sum(f["classification"] in ("suspected", "inconclusive", "stale") for f in c["findings"]),
                                "rejected": sum(f["classification"] == "rejected" for f in c["findings"]),
                                "filed_by_completion_check": sum(f.get("actor") == "completion-check" and counted(f) for f in c["findings"]),
                                "findings": c["findings"], "repairs": c["repairs"], "summary": c["summary"][:1200]} | score(case, g, c["findings"], counted)
            rows.append(row)
            print(json.dumps({"case": case, "trial": trial + 1, "A": {k: row["A_deterministic"].get(k) for k in ("found", "defects", "false_positives")},
                              "B": {k: row["B_llm_only"].get(k) for k in ("found", "defects", "false_positives")},
                              "C": {k: row["C_lazarus"].get(k) for k in ("found", "defects", "false_positives", "status", "cost_usd")}}), flush=True)
            OUT.mkdir(parents=True, exist_ok=True)
            (OUT / out_name).write_text(json.dumps({"objective": OBJECTIVE, "model": config.LAZARUS_MODEL_ID, "rows": rows}, indent=1), encoding="utf-8")


if __name__ == "__main__":
    if sys.argv[1] == "live":
        live(sys.argv[2], sys.argv[3], sys.argv[4])
    else:
        args = dict(zip(sys.argv[2::2], sys.argv[3::2]))
        bench(args.get("--cases", "c1,c2,c3,c4,c5").split(","), int(args.get("--trials", "1")), args.get("--out", "rebirthbench.json"))
