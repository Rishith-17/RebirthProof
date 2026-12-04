"""Live model qualification for Lazarus Intelligence (needs AWS credentials and Docker workers). No fake models.

    $env:AWS_PROFILE="default"; python scripts/model_qualify.py global.amazon.ergo-1.0

Checks, each recorded with latency and token usage in docs/live/qualify-<model>.json:
  1 text      a plain Converse call (necessary, not sufficient)
  2 tools     multi-turn Strands tool calling over a real GnuCOBOL/candidate execution, and a second turn on the same
              conversation (reasoning blocks, if any, must round-trip through the history)
  3 struct    Strands structured output: copy exact values from a real tool result into a typed object (compared to the run)
  4 cancel    a real Lazarus investigation with this model, cancelled after it starts working; must end `cancelled`
"""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODEL = sys.argv[1]
os.environ.setdefault("RP_DATA_DIR", tempfile.mkdtemp(prefix="rp-qual-"))
os.environ["RP_LAZARUS_MODEL_ID"] = MODEL
os.environ.setdefault("RP_LAZARUS_REGION", "ap-south-1")
sys.path.insert(0, str(ROOT / "backend"))

from pydantic import BaseModel  # noqa: E402
from strands import Agent, tool  # noqa: E402
from strands.models import BedrockModel  # noqa: E402

from app import config, lazarus, service  # noqa: E402

OUT = {"model_id": MODEL, "region": config.LAZARUS_REGION, "params": config.lazarus_model_kwargs(MODEL), "checks": {}}
PID = service.create_demo()["project_id"]
FILES = {f["path"]: f["id"] for f in service.get_project(PID)["files"]}
COB, FAULTY = FILES["WHLBILL.cbl"], FILES["faulty_migration_whlbill.py"]


def model():
    return BedrockModel(model_id=MODEL, region_name=config.LAZARUS_REGION, **config.lazarus_model_kwargs(MODEL))


def record(name, fn):
    t0 = time.perf_counter()
    try:
        res = fn()
        ok = bool(res.pop("ok"))
        OUT["checks"][name] = {"ok": ok, "seconds": round(time.perf_counter() - t0, 1), **res}
    except Exception as e:  # noqa: BLE001 - recorded honestly
        OUT["checks"][name] = {"ok": False, "seconds": round(time.perf_counter() - t0, 1), "error": f"{type(e).__name__}: {str(e)[:500]}"}
    print(name, json.dumps(OUT["checks"][name], default=str)[:600], flush=True)


def usage(agent):
    u = dict(agent.event_loop_metrics.accumulated_usage)
    return {k: u.get(k, 0) for k in ("inputTokens", "outputTokens", "cacheReadInputTokens", "cacheWriteInputTokens")}


def check_text():
    a = Agent(model=model(), callback_handler=None)
    txt = str(a("Reply with exactly the word READY."))
    return {"ok": "READY" in txt.upper(), "reply": txt.strip()[:80], "usage": usage(a)}


CALLS = []


@tool
def run_both(qty: int) -> str:
    """Run the original COBOL billing program and a candidate migration on one order (standard customer, unit price 100.00,
    no tax, no freight) with the given quantity. Returns both outputs and the differing output keys."""
    r = service.run_single(PID, COB, f"file:{FAULTY}", {"IN-CUST-TYPE": "S", "IN-QTY": str(qty), "IN-UNIT-PRICE": "100.00",
                                                        "IN-TAX-FLAG": "N", "IN-FREIGHT-FLAG": "N"}, None)
    CALLS.append({"qty": qty, "run_id": r["run_id"], "match": r["match"]})
    return json.dumps({"run_id": r["run_id"], "match": r["match"], "diffs": r["diffs"]})


def check_tools():
    a = Agent(model=model(), tools=[run_both], callback_handler=None,
              system_prompt="Use the tool for every claim. Answer briefly, citing run ids.")
    first = str(a("Find the smallest quantity between 95 and 105 at which the original and the candidate disagree. Test each "
                  "quantity you need; stop when you have found it."))
    reasoning = sum(1 for m in a.messages for c in m.get("content", []) if "reasoningContent" in c)
    second = str(a("Run quantity 120 once more and say whether it matches. Cite the run id."))
    mism = sorted(c["qty"] for c in CALLS if not c["match"])
    smallest = mism[0] if mism else None
    ok = smallest is not None and str(smallest) in first and any(c["qty"] == 120 for c in CALLS) and str(CALLS[-1]["run_id"]) in second
    return {"ok": ok, "tool_calls": len(CALLS), "quantities": [c["qty"] for c in CALLS], "smallest_mismatch_observed": smallest,
            "reasoning_blocks_in_history": reasoning, "first_answer": first.strip()[:400], "second_answer": second.strip()[:300], "usage": usage(a)}


class Observation(BaseModel):
    run_id: int
    output_key: str
    original: str
    candidate: str
    difference_is_candidate_minus_original: str


def check_struct():
    r = service.run_single(PID, COB, f"file:{FAULTY}", {"IN-CUST-TYPE": "S", "IN-QTY": "100", "IN-UNIT-PRICE": "100.00", "IN-TAX-FLAG": "N",
                                                        "IN-FREIGHT-FLAG": "N"}, None)
    d = next(x for x in r["diffs"] if x["key"] == "TOTAL")
    a = Agent(model=model(), callback_handler=None)
    o = a.structured_output(Observation, "From this tool result, report the TOTAL output. Copy values exactly.\n"
                            + json.dumps({"run_id": r["run_id"], "match": r["match"], "diffs": r["diffs"]}))
    from decimal import Decimal
    exact = o.run_id == r["run_id"] and o.output_key == "TOTAL" and Decimal(o.original) == Decimal(d["original"]) and Decimal(o.candidate) == Decimal(d["candidate"])
    arith = Decimal(o.difference_is_candidate_minus_original) == Decimal(d["candidate"]) - Decimal(d["original"])
    return {"ok": exact, "values_copied_exactly": exact, "model_arithmetic_correct": arith, "object": o.model_dump(), "usage": usage(a),
            "note": "money differences are always computed by the Evidence Court, never taken from the model"}


def check_cancel():
    service.analyze(PID)
    inv = lazarus.start(PID, "Investigate this application for hidden business risks.", "quick")
    t_start = time.time()
    while time.time() - t_start < 300:  # wait until the agent has actually called a tool, then cancel
        if lazarus.get(PID, inv["id"])["usage"].get("tool_calls", 0) >= 2:
            break
        time.sleep(2)
    t0 = time.time()
    lazarus.cancel(PID, inv["id"])
    while time.time() - t0 < 300:
        cur = lazarus.get(PID, inv["id"])
        if cur["status"] not in ("queued", "running"):
            break
        time.sleep(1)
    u = cur["usage"]
    return {"ok": cur["status"] == "cancelled" and (cur.get("job") or {}).get("status") == "cancelled", "status": cur["status"],
            "job_status": (cur.get("job") or {}).get("status"), "tool_calls_before_cancel": u.get("tool_calls"),
            "seconds_to_stop": round(time.time() - t0, 1), "usage": {k: u.get(k) for k in ("inputTokens", "outputTokens", "model_calls")}}


for name, fn in (("text", check_text), ("tools", check_tools), ("struct", check_struct), ("cancel", check_cancel)):
    record(name, fn)
OUT["all_passed"] = all(c["ok"] for c in OUT["checks"].values())
p = ROOT / "docs" / "live" / f"qualify-{MODEL}.json"
p.write_text(json.dumps(OUT, indent=1, default=str), encoding="utf-8")
print("ALL PASSED" if OUT["all_passed"] else "NOT ALL PASSED", p.name)
