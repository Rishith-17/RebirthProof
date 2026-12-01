"""Business Impact Simulator: observed replay discrepancies -> business consequences (exact Decimal arithmetic).

OBSERVED figures are sums over the replayed historical dataset. PROJECTIONS are hypothetical and are produced only
when the user supplies a future monthly volume AND chooses a discrepancy-rate source: the rate observed in the
replayed history, or an explicit user-supplied rate with a stated assumption. Generated test-case failure rates are
never used as customer failure rates."""
from __future__ import annotations

from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal

from . import db, hunt, service, timemachine
from .rules import extract_rules

CENT = Decimal("0.01")
CRIT_WEIGHT = {"high": Decimal(3), "medium": Decimal(2), "low": Decimal(1)}
IMPACT_VERSION = "1"


def q2(d: Decimal) -> str:
    return format(d.quantize(CENT, rounding=ROUND_HALF_UP), "f")


def observed(rep: dict) -> dict:
    dom = rep["summary"]["domain"]
    tx = rep["transactions"]
    disc = [t for t in tx if not t["match"]]
    deltas = [Decimal(t["money_difference"]) for t in disc]
    over = sum((d for d in deltas if d > 0), Decimal(0))
    under = sum((-d for d in deltas if d < 0), Decimal(0))
    out = {"transactions": len(tx), "discrepant_transactions": len(disc),
           "status_changes": sum(1 for t in disc if t["original_status"] != t["candidate_status"]),
           "net_difference": q2(sum(deltas, Decimal(0))), "money_key": rep["summary"]["money_key"],
           "basis": f"OBSERVED over {len(tx)} replayed transactions ({rep['summary']['period']}); dataset "
                    f"{rep['summary']['dataset']['name']}{' (SYNTHETIC)' if rep['summary']['dataset']['synthetic'] else ''}"}
    if dom == "billing":
        out.update(total_overcharged=q2(over), total_undercharged=q2(under),
                   overcharged_transactions=sum(1 for d in deltas if d > 0),
                   undercharged_transactions=sum(1 for d in deltas if d < 0))
    elif dom == "payroll":
        per = defaultdict(lambda: Decimal(0))
        for t in disc:
            per[t["group"]] += Decimal(t["money_difference"])
        out.update(total_overpaid=q2(over), total_underpaid=q2(under), employees_affected=len(per),
                   per_employee=[{"employee_id": k, "difference": q2(v)} for k, v in sorted(per.items())])
    else:
        missed = [t for t in disc if any(d["key"] == "REORDER" and d["original"] == "Y" and d["candidate"] != "Y"
                                         for d in t["diffs"])]
        spurious = [t for t in disc if any(d["key"] == "REORDER" and d["original"] != "Y" and d["candidate"] == "Y"
                                           for d in t["diffs"])]

        def oq(t, side):
            return sum(int(d[side]) for d in t["diffs"] if d["key"] == "ORDER-QTY" and (d[side] or "").isdigit())
        out.update(missed_reorders=len(missed), spurious_reorders=len(spurious),
                   reorder_quantity_not_ordered=sum(oq(t, "original") - oq(t, "candidate") for t in missed),
                   stock_value_difference=q2(sum(deltas, Decimal(0))),
                   final_quantity_differences=[x for x in (rep.get("final_state") or []) if x["difference"]],
                   items_affected=len({t["group"] for t in disc}))
    return out


def project(obs: dict, rep: dict, monthly_volume: int | None, rate_source: str | None, user_rate: str | None,
            assumption: str | None) -> dict | None:
    if monthly_volume is None:
        return None
    if monthly_volume < 0 or monthly_volume > 10 ** 9:
        raise ValueError("monthly_volume out of range")
    if rate_source not in ("observed-replay", "user"):
        raise ValueError("rate_source must be 'observed-replay' or 'user' (test-case failure rates are not customer rates)")
    disc = [t for t in rep["transactions"] if not t["match"]]
    if rate_source == "user":
        if user_rate is None or not assumption or not assumption.strip():
            raise ValueError("a user-supplied rate needs the rate and a written assumption")
        rate = Decimal(user_rate)
        if not Decimal(0) <= rate <= Decimal(1):
            raise ValueError("rate must be between 0 and 1")
        basis = f"user-supplied rate {rate} ({assumption.strip()[:300]})"
    else:
        n = obs["transactions"]
        rate = Decimal(len(disc)) / Decimal(n) if n else Decimal(0)
        basis = (f"rate observed in the replayed dataset ({len(disc)}/{n}); valid only if future transactions resemble "
                 f"that dataset{' — which is SYNTHETIC' if rep['summary']['dataset']['synthetic'] else ''}")
    if not disc:
        mean_abs = mean_net = Decimal(0)
    else:
        mean_abs = sum((abs(Decimal(t["money_difference"])) for t in disc), Decimal(0)) / Decimal(len(disc))
        mean_net = sum((Decimal(t["money_difference"]) for t in disc), Decimal(0)) / Decimal(len(disc))
    vol = Decimal(monthly_volume)
    exp_tx = vol * rate
    return {"HYPOTHETICAL": True, "monthly_volume": monthly_volume, "rate": format(rate, "f"), "rate_basis": basis,
            "expected_discrepant_transactions_per_month": q2(exp_tx),
            "mean_absolute_difference_per_discrepancy": q2(mean_abs), "mean_net_difference_per_discrepancy": q2(mean_net),
            "monthly_exposure_absolute": q2(exp_tx * mean_abs), "annual_exposure_absolute": q2(exp_tx * mean_abs * 12),
            "monthly_exposure_net": q2(exp_tx * mean_net), "annual_exposure_net": q2(exp_tx * mean_net * 12),
            "assumptions": ["future transactions have the same mix as the chosen rate basis",
                            "the defect is not fixed during the projection period",
                            "per-discrepancy amounts equal the observed mean", basis]}


def prioritize(pid: str, fid: int, rep: dict) -> list[dict]:
    """Group observed discrepancies by implicated legacy rule; score = |amount| x frequency x criticality weight."""
    f, prog = service._cobol(pid, fid)
    rules = {r["rule_id"]: r for r in extract_rules(prog, f["text"], f["path"])}
    groups: dict[str, dict] = {}
    for t in rep["transactions"]:
        if t["match"]:
            continue
        rid, cond = "unattributed", None
        if t.get("inputs"):
            from . import twin
            stdin = twin.encode(twin.input_layout(prog), {k: v or "" for k, v in t["inputs"].items()})
            hit = hunt.affected_rules(list(rules.values()), hunt.cobol_trace(prog, stdin), t["inputs"])
            top = next((h for h in hit if h["on_boundary"]), None)
            if top:
                rid, cond = top["rule_id"], top["condition"]
        elif t.get("diffs"):
            keys = {d["key"] for d in t["diffs"]}
            rid = "outputs:" + ",".join(sorted(keys))
        g = groups.setdefault(rid, {"defect": rid, "condition": cond, "occurrences": 0, "abs_amount": Decimal(0),
                                    "net_amount": Decimal(0), "first": t["txn_id"], "outputs": set()})
        g["occurrences"] += 1
        g["abs_amount"] += abs(Decimal(t["money_difference"]))
        g["net_amount"] += Decimal(t["money_difference"])
        g["outputs"] |= {d["key"] for d in t["diffs"]}
    out = []
    for g in groups.values():
        crit = rules[g["defect"]]["criticality"] if g["defect"] in rules else "medium"
        amount = g["abs_amount"] if g["abs_amount"] else Decimal(1)  # non-monetary defects still rank by frequency
        score = amount * Decimal(g["occurrences"]) * CRIT_WEIGHT[crit]
        out.append({**g, "criticality": crit, "abs_amount": q2(g["abs_amount"]), "net_amount": q2(g["net_amount"]),
                    "outputs": sorted(g["outputs"]), "priority_score": q2(score),
                    "score_formula": "max(|amount|,1) x occurrences x criticality weight (high 3, medium 2, low 1)"})
    return sorted(out, key=lambda x: -Decimal(x["priority_score"]))


def simulate(pid: str, replay_id: int, monthly_volume: int | None = None, rate_source: str | None = None,
             user_rate: str | None = None, assumption: str | None = None) -> dict:
    rep = timemachine.get(pid, replay_id)
    obs = observed(rep)
    pol = db.q1("SELECT result FROM policy_runs WHERE project_id = ? AND file_id = ? ORDER BY id DESC LIMIT 1",
                (pid, rep["file_id"]))
    context = []
    if pol:
        import json
        for c in json.loads(pol["result"])["candidates"]:
            if c["candidate_sha256"] == rep["evidence"]["candidate_sha256"]:
                context = [{"assertion": x["assertion"], "classification": x["classification"]} for x in c["findings"]]
    return {"version": IMPACT_VERSION, "replay_id": replay_id, "stale": rep["stale"], "stale_reasons": rep["stale_reasons"],
            "summary": rep["summary"], "observed": obs,
            "projection": project(obs, rep, monthly_volume, rate_source, user_rate, assumption),
            "priorities": prioritize(pid, rep["file_id"], rep), "policy_context": context,
            "note": "Observed totals are exact sums over replayed transactions. Projections are hypothetical."}
