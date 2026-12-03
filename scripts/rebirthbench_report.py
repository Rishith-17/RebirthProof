"""Aggregate recorded RebirthBench runs (docs/live/rebirthbench-run*.json) into totals. No model calls."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
runs = sys.argv[1:] or ["run2", "run3"]
tot = {k: {"defects": 0, "found": 0, "fp": 0, "claims": 0, "cases": 0} for k in ("A_deterministic", "B_llm_only", "C_lazarus")}
cost = tokens = secs = n = 0
for name in runs:
    for r in json.loads((ROOT / "docs" / "live" / f"rebirthbench-{name}.json").read_text(encoding="utf-8"))["rows"]:
        for k in tot:
            x = r[k]
            tot[k]["cases"] += 1
            tot[k]["defects"] += x.get("defects", 0)
            tot[k]["found"] += x.get("found", 0)
            tot[k]["fp"] += len(x.get("false_positives", []))
            tot[k]["claims"] += x.get("claims", x.get("n_findings", 0))
        c = r["C_lazarus"]
        cost += c["cost_usd"] or 0
        tokens += c["usage"].get("tokens", 0)
        secs += c["seconds"]
        n += 1
for k, v in tot.items():
    tp = v["found"]
    v["recall"] = round(tp / v["defects"], 3) if v["defects"] else None
    v["precision"] = round(tp / (tp + v["fp"]), 3) if tp + v["fp"] else None
print(json.dumps({"runs": runs, "case_runs": n, "totals": tot, "lazarus_cost_usd": round(cost, 4), "lazarus_tokens": tokens,
                  "lazarus_seconds": round(secs, 1)}, indent=1))
