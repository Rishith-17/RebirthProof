"""Time Machine: chronological replay of historical transaction datasets against the original COBOL and a candidate.

* Stateless domains (billing, payroll): every transaction is one input record; one batched worker run per side.
* Stateful domain (inventory): the COBOL subset has no file I/O, so an EXTERNAL STATE ADAPTER (below) supplies the
  current item state in each input record and applies validated outputs to a separate in-memory state store.
  Original and candidate evolve independent state stores. Transactions of the same item are executed in
  chronological order ("rounds" of one transaction per item, one batch per side per round).
Workers have no network and no shared storage, so replay has no external side effects; results are only stored here.
Datasets are synthetic demo data unless the user uploads their own. Results are cached only while source, candidate,
dataset, ordering and configuration hashes are unchanged."""
from __future__ import annotations

import json
from decimal import Decimal, InvalidOperation

from . import datamig, db, history, sandbox, service, twin

REPLAY_VERSION = "1"
DOMAINS = {
    "billing": {"money": "TOTAL", "group": "IN-CUST-TYPE", "sign": "positive = candidate charges MORE (overcharge)"},
    "payroll": {"money": "GROSS-PAY", "group": "employee_id", "sign": "positive = candidate pays MORE (overpayment)"},
    "inventory": {"money": "STOCK-VALUE", "group": "IN-ITEM-ID", "qty": "ON-HAND",
                  "sign": "positive = candidate reports MORE stock value"},
}
STATE_FIELDS = ("IN-ON-HAND", "IN-REORDER-LEVEL", "IN-REORDER-QTY", "IN-UNIT-COST")


def _dec(v):
    try:
        return Decimal(str(v).strip().replace(",", ""))
    except (InvalidOperation, AttributeError):
        return None


class InventoryStateAdapter:
    """External transaction/state adapter (documented in docs/BUSINESS.md). Not native COBOL file migration."""

    def __init__(self, opening_rows: list[dict]):
        self.state = {}
        for r in opening_rows:
            self.state[r["IN-ITEM-ID"]] = {k: r[k] for k in STATE_FIELDS}
        self.events = []

    def record(self, txn: dict) -> dict:
        item = txn["IN-ITEM-ID"]
        if item not in self.state:
            raise datamig.DataError(f"transaction {txn.get('txn_id')} references unknown item {item}")
        return {"IN-ITEM-ID": item, **self.state[item], "IN-TXN-TYPE": txn["IN-TXN-TYPE"], "IN-TXN-QTY": txn["IN-TXN-QTY"]}

    def apply(self, txn: dict, outputs: dict) -> dict:
        """Validate program output before persisting it to the state store; reject anything malformed."""
        item = txn["IN-ITEM-ID"]
        before = self.state[item]["IN-ON-HAND"]
        if outputs.get("STATUS") != "OK":
            ev = {"txn_id": txn["txn_id"], "item": item, "applied": False, "reason": outputs.get("REASON", "no status"),
                  "on_hand_before": before, "on_hand_after": before}
        else:
            v = outputs.get("ON-HAND", "")
            if not v.isdigit() or int(v) > 99999 or outputs.get("ITEM") != item:
                ev = {"txn_id": txn["txn_id"], "item": item, "applied": False, "reason": "ADAPTER-REJECTED-OUTPUT",
                      "on_hand_before": before, "on_hand_after": before}
            else:
                self.state[item]["IN-ON-HAND"] = str(int(v))
                ev = {"txn_id": txn["txn_id"], "item": item, "applied": True, "on_hand_before": before,
                      "on_hand_after": str(int(v)), "reorder": outputs.get("REORDER")}
        self.events.append(ev)
        return ev


def _ordered(rows: list[dict]) -> list[dict]:
    for r in rows:
        if not r.get("txn_id") or not r.get("txn_date"):
            raise datamig.DataError("historical datasets need txn_id and txn_date columns")
    return sorted(rows, key=lambda r: (r["txn_date"], r["txn_id"]))


def _run_side(pid, fid, side, cases, trusted):
    """side: ('cobol', source) or (adapter, code, mode)."""
    if not cases:
        return []
    if side[0] == "cobol":
        return sandbox.run_batch("cobol", side[1], cases, trusted=trusted)["cases"]
    adapter, code, mode = side
    res = adapter.execute(code, cases, trusted=trusted, jvm_mode=mode)
    if res.get("compile") and res["compile"]["exit_code"] != 0:
        raise RuntimeError("candidate compile failed")
    return res["cases"]


def replay(pid: str, fid: int, candidate: str, dataset_id: int, domain: str, opening_dataset_id: int | None = None,
           progress=None, use_cache: bool = True) -> dict:
    if domain not in DOMAINS:
        raise ValueError(f"domain must be one of {list(DOMAINS)}")
    f, prog = service._cobol(pid, fid)
    adapter, code, label = service._candidate(pid, fid, candidate)
    ds = datamig.get(pid, dataset_id)
    _, rows, warns = datamig.load_rows(pid, dataset_id)
    rows = _ordered(rows)
    lay = twin.input_layout(prog)
    names = [x["name"] for rec in lay for x in rec["fields"]]
    opening = None
    if domain == "inventory":
        if opening_dataset_id is None:
            raise ValueError("inventory replay needs an opening-state dataset")
        opening = datamig.get(pid, opening_dataset_id)
    order_sha = service.sha("|".join(r["txn_id"] for r in rows))
    cfg = service.config_hash(adapter)
    csha = service.sha(code)
    dsha = ds["sha256"] + (f"+{opening['sha256']}" if opening else "")
    if use_cache:
        hit = db.q1("SELECT * FROM replays WHERE project_id = ? AND file_id = ? AND candidate_sha256 = ? AND dataset_sha256 = ?"
                    " AND config_hash = ? AND order_sha256 = ? AND source_sha256 = ? AND domain = ? ORDER BY id DESC LIMIT 1",
                    (pid, fid, csha, dsha, cfg, order_sha, f["sha256"], domain))
        if hit:
            out = json.loads(hit["result"])
            return {**out, "replay_id": hit["id"], "cached": True}
    trusted = bool(service.get_project(pid)["trusted"])
    mode = service.jvm_mode(pid, fid, candidate)
    sides = {"original": ("cobol", f["text"]), "candidate": (adapter, code, mode)}
    results = []
    if domain != "inventory":
        missing = [n for n in names if n not in rows[0]] if rows else names
        if missing:
            raise datamig.DataError(f"dataset lacks input fields {missing}")
        cases = [{"id": r["txn_id"], "stdin": twin.encode(lay, {n: r[n] or "" for n in names})} for r in rows]
        if progress:
            progress(0.2, f"replaying {len(cases)} transactions (original)")
        o = {c["id"]: c for c in _run_side(pid, fid, sides["original"], cases, trusted)}
        if progress:
            progress(0.6, f"replaying {len(cases)} transactions (candidate)")
        k = {c["id"]: c for c in _run_side(pid, fid, sides["candidate"], cases, trusted)}
        for r, c in zip(rows, cases):
            results.append((r, o[c["id"]], k[c["id"]], None, None))
    else:
        _, orows, _ = datamig.load_rows(pid, opening_dataset_id)
        st = {"original": InventoryStateAdapter(orows), "candidate": InventoryStateAdapter(orows)}
        queues: dict[str, list] = {}
        for r in rows:
            queues.setdefault(r["IN-ITEM-ID"], []).append(r)
        n_rounds = max((len(q) for q in queues.values()), default=0)
        by_txn = {}
        for rd in range(n_rounds):
            batch = [q[rd] for q in queues.values() if rd < len(q)]
            if progress:
                progress(0.1 + 0.85 * rd / max(1, n_rounds), f"round {rd + 1}/{n_rounds}: {len(batch)} transactions")
            outs = {}
            for side in ("original", "candidate"):
                cases = [{"id": t["txn_id"], "stdin": twin.encode(lay, st[side].record(t))} for t in batch]
                res = {c["id"]: c for c in _run_side(pid, fid, sides[side], cases, trusted)}
                outs[side] = res
                for t in batch:
                    ev = st[side].apply(t, twin.parse_kv(res[t["txn_id"]]["stdout"]))
                    by_txn.setdefault(t["txn_id"], {})[side] = ev
            for t in batch:
                by_txn[t["txn_id"]]["o"] = outs["original"][t["txn_id"]]
                by_txn[t["txn_id"]]["k"] = outs["candidate"][t["txn_id"]]
        for r in rows:
            b = by_txn[r["txn_id"]]
            results.append((r, b["o"], b["k"], b["original"], b["candidate"]))
    money = DOMAINS[domain]["money"]
    txns, cum, monthly = [], Decimal(0), {}
    for r, o, k, so, sk in results:
        cmp = twin.compare(o, k)
        okv, kkv = twin.parse_kv(o["stdout"]), twin.parse_kv(k["stdout"])
        om, km = _dec(okv.get(money)), _dec(kkv.get(money))
        delta = (km if km is not None else Decimal(0)) - (om if om is not None else Decimal(0)) if not cmp["match"] else Decimal(0)
        cum += delta
        mon = r["txn_date"][:7]
        m = monthly.setdefault(mon, {"month": mon, "transactions": 0, "discrepancies": 0, "net_difference": Decimal(0),
                                     "abs_difference": Decimal(0)})
        m["transactions"] += 1
        if not cmp["match"]:
            m["discrepancies"] += 1
            m["net_difference"] += delta
            m["abs_difference"] += abs(delta)
        row = {"txn_id": r["txn_id"], "txn_date": r["txn_date"], "group": r.get(DOMAINS[domain]["group"]),
               "match": cmp["match"], "diffs": cmp["diffs"], "original_status": okv.get("STATUS"),
               "candidate_status": kkv.get("STATUS"), f"original_{money}": okv.get(money),
               f"candidate_{money}": kkv.get(money), "money_difference": format(delta, "f"),
               "cumulative_difference": format(cum, "f")}
        if not cmp["match"]:
            row["inputs"] = {n: r.get(n) for n in names if n in r} if domain != "inventory" else None
            row["stdin"] = None
        if so is not None:
            row["state"] = {"original": so, "candidate": sk}
        txns.append(row)
    for m in monthly.values():
        m["net_difference"], m["abs_difference"] = format(m["net_difference"], "f"), format(m["abs_difference"], "f")
    final_state = None
    if domain == "inventory":
        fo, fk = st["original"].state, st["candidate"].state
        final_state = [{"item": i, "original_on_hand": fo[i]["IN-ON-HAND"], "candidate_on_hand": fk[i]["IN-ON-HAND"],
                        "difference": int(fk[i]["IN-ON-HAND"]) - int(fo[i]["IN-ON-HAND"])} for i in sorted(fo)]
    disc = [t for t in txns if not t["match"]]
    summary = {"domain": domain, "candidate": label, "target": adapter.id, "transactions": len(txns),
               "discrepancies": len(disc), "first_discrepancy": disc[0]["txn_id"] if disc else None,
               "net_money_difference": format(cum, "f"), "money_key": money, "sign": DOMAINS[domain]["sign"],
               "period": [txns[0]["txn_date"], txns[-1]["txn_date"]] if txns else None,
               "dataset": {"id": ds["id"], "name": ds["name"], "sha256": ds["sha256"], "synthetic": bool(ds["synthetic"])},
               "verdict": "NO-DISCREPANCY-ON-REPLAYED-HISTORY" if not disc else "DISCREPANCIES-FOUND",
               "side_effects": "none: isolated workers (no network, read-only), results stored only in RebirthProof"}
    out = {"version": REPLAY_VERSION, "summary": summary, "monthly": sorted(monthly.values(), key=lambda x: x["month"]),
           "transactions": txns, "final_state": final_state, "warnings": warns,
           "evidence": {"source_sha256": f["sha256"], "candidate_sha256": csha, "dataset_sha256": dsha,
                        "config_hash": cfg, "order_sha256": order_sha, "chronological_order": "txn_date, then txn_id"}}
    with db.tx() as c:
        rid = c.execute("INSERT INTO replays (project_id, file_id, candidate, dataset_id, domain, source_sha256, candidate_sha256,"
                        " dataset_sha256, config_hash, order_sha256, summary, result, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (pid, fid, label, dataset_id, domain, f["sha256"], csha, dsha, cfg, order_sha, db.dumps(summary),
                         db.dumps(out), db.now())).lastrowid
    history.audit(pid, "replay", f"replay:{rid}", "system", {**summary["dataset"], "candidate_sha256": csha,
                                                             "discrepancies": len(disc), "net": summary["net_money_difference"]})
    return {**out, "replay_id": rid, "cached": False}


def get(pid: str, rid: int) -> dict:
    r = db.q1("SELECT * FROM replays WHERE id = ? AND project_id = ?", (rid, pid))
    if not r:
        raise service.NotFound("replay not found")
    out = json.loads(r["result"])
    f = service.file_row(pid, r["file_id"])
    adapter = service.targets.REGISTRY.get(json.loads(r["summary"])["target"])
    stale = []
    if f["sha256"] != r["source_sha256"]:
        stale.append("COBOL source changed")
    if adapter and service.config_hash(adapter) != r["config_hash"]:
        stale.append("translator, worker image or limits changed")
    return {**out, "replay_id": rid, "stale_reasons": stale, "stale": bool(stale), "file_id": r["file_id"]}


def list_replays(pid: str) -> list[dict]:
    rows = db.q("SELECT id, file_id, candidate, domain, candidate_sha256, summary, created_at FROM replays WHERE "
                "project_id = ? ORDER BY id DESC", (pid,))
    for r in rows:
        r["summary"] = json.loads(r["summary"])
    return rows
