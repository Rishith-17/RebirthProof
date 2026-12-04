"""Aggregate recorded RebirthBench runs (docs/live/rebirthbench-run*.json) into totals. No model calls."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
runs = sys.argv[1:] or ["run2", "run3"]
extra = {"unsupported_reported": 0, "unsupported_cases": 0, "observations": 0, "rejected": 0, "tool_calls": 0, "model_calls": 0,
         "input_tokens": 0, "output_tokens": 0, "cache_read_tokens": 0, "cache_write_tokens": 0, "filed_by_completion_check": 0,
         "counted_claims": 0, "repairs_proposed": 0, "repairs_verified": 0, "statuses": []}
tot = {k: {"defects": 0, "found": 0, "fp": 0, "claims": 0, "cases": 0} for k in ("A_deterministic", "B_llm_only", "C_lazarus")}
cost = tokens = secs = n = 0
for name in runs:
    for r in json.loads((ROOT / "docs" / "live" / (name if name.endswith(".json") else f"rebirthbench-{name}.json")).read_text(encoding="utf-8"))["rows"]:
        for k in tot:
            x = r[k]
            tot[k]["cases"] += 1
            tot[k]["defects"] += x.get("defects", 0)
            tot[k]["found"] += x.get("found", 0)
            tot[k]["fp"] += len(x.get("false_positives", []))
            tot[k]["claims"] += x.get("claims", x.get("n_findings", 0))
        c = r["C_lazarus"]
        extra["unsupported_cases"] += not r["supported_truth"]
        extra["unsupported_reported"] += bool(c.get("unsupported_reported")) and not r["supported_truth"]
        extra["observations"] += c.get("observations", 0)
        extra["rejected"] += c.get("rejected", 0)
        extra["tool_calls"] += len(c["tool_sequence"])
        extra["model_calls"] += c["usage"].get("model_calls", 0)
        extra["input_tokens"] += c["usage"].get("inputTokens", 0)
        extra["output_tokens"] += c["usage"].get("outputTokens", 0)
        extra["cache_read_tokens"] += c["usage"].get("cacheReadInputTokens", 0)
        extra["cache_write_tokens"] += c["usage"].get("cacheWriteInputTokens", 0)
        extra["filed_by_completion_check"] += c.get("filed_by_completion_check", 0)
        extra["counted_claims"] += c.get("claims", 0)
        extra["repairs_proposed"] += len(c.get("repairs") or [])
        extra["repairs_verified"] += sum(1 for x in c.get("repairs") or [] if x["status"] == "proposed" and (x.get("regression") or {}).get("mismatches") == 0)
        extra["statuses"].append(f"{r['case']}:{c['status']}")
        cost += c["cost_usd"] or 0
        tokens += c["usage"].get("tokens", 0)
        secs += c["seconds"]
        n += 1
for k, v in tot.items():
    tp = v["found"]
    v["recall"] = round(tp / v["defects"], 3) if v["defects"] else None
    v["precision"] = round(tp / (tp + v["fp"]), 3) if tp + v["fp"] else (1.0 if v["defects"] == 0 else None)
    v["f1"] = round(2 * v["precision"] * v["recall"] / (v["precision"] + v["recall"]), 3) if v["precision"] and v["recall"] else None
print(json.dumps({"runs": runs, "case_runs": n, "totals": tot, "lazarus_cost_usd": round(cost, 4), "lazarus_tokens": tokens,
                  "lazarus_seconds": round(secs, 1), "lazarus_detail": extra}, indent=1))
