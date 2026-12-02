"""Asynchronous application jobs: persistent progress, cooperative + forced cancellation, bounded concurrency,
per-job time budgets and evidence reuse.

Cancellation: sets a flag checked between steps and before every worker start, and force-removes the job's
running worker containers (`docker rm -f`), which aborts the step immediately. Concurrency is bounded by a
fixed thread pool (MAX_CONCURRENT_JOBS); each worker container keeps its own CPU/memory/PID limits."""
from __future__ import annotations

import contextvars
import json
import random
import subprocess
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor

from . import config, db, service, twin

SCHEMA = """CREATE TABLE IF NOT EXISTS jobs (
  id INTEGER PRIMARY KEY AUTOINCREMENT, project_id TEXT NOT NULL, kind TEXT NOT NULL, params TEXT NOT NULL,
  status TEXT NOT NULL, progress REAL NOT NULL DEFAULT 0, message TEXT NOT NULL DEFAULT '', steps TEXT NOT NULL DEFAULT '[]',
  result TEXT, error TEXT, budget_s INTEGER NOT NULL, created_at REAL NOT NULL, started_at REAL, finished_at REAL);"""
MODES = {
    "quick": {"budget_s": 300, "label": "Quick Investigation",
              "coverage": "seeded SAMPLE of the boundary/invalid case set (default 150 cases), dependency graph, "
                          "security scan, rule coverage. No symbolic check, no mutation testing. NOT complete verification."},
    "replay": {"budget_s": 1800, "label": "Time Machine replay",
               "coverage": "chronological replay of one historical dataset against GnuCOBOL and the candidate"},
    "full": {"budget_s": 3600, "label": "Full Verification",
             "coverage": "full bug hunt (boundary + Hypothesis + precision + invalid + random), bounded Z3 check, 30-mutant "
                         "mutation testing, adaptive survivor investigation, rule coverage, security scan, Proof Passport."},
}

current: contextvars.ContextVar["JobCtx | None"] = contextvars.ContextVar("rp_job", default=None)
_pool = ThreadPoolExecutor(max_workers=config.MAX_CONCURRENT_JOBS, thread_name_prefix="rp-job")
_live: dict[int, "JobCtx"] = {}


class Cancelled(RuntimeError):
    pass


class JobCtx:
    def __init__(self, jid: int, budget_s: int):
        self.id, self.deadline = jid, time.monotonic() + budget_s
        self.cancel_reason: str | None = None
        self.containers: set[str] = set()
        self.lock = threading.Lock()

    def check(self):
        if self.cancel_reason is None and time.monotonic() > self.deadline:
            self.cancel(f"time budget exceeded")
        if self.cancel_reason:
            raise Cancelled(self.cancel_reason)

    def register(self, name: str):
        with self.lock:
            self.check()
            self.containers.add(name)

    def unregister(self, name: str):
        with self.lock:
            self.containers.discard(name)

    def cancel(self, reason: str):
        self.cancel_reason = self.cancel_reason or reason
        with self.lock:
            names = list(self.containers)
        for n in names:
            subprocess.run(["docker", "rm", "-f", n], capture_output=True, timeout=30)

    def progress(self, frac: float, message: str, step: dict | None = None):
        self.check()
        row = db.q1("SELECT steps FROM jobs WHERE id = ?", (self.id,))
        steps = json.loads(row["steps"]) if row else []
        if step:
            steps.append(step)
        with db.tx() as c:
            c.execute("UPDATE jobs SET progress = ?, message = ?, steps = ? WHERE id = ?",
                      (round(frac, 3), message[:300], db.dumps(steps), self.id))


def _ensure():
    with db.tx() as c:
        c.executescript(SCHEMA)


def submit(pid: str, kind: str, params: dict) -> dict:
    if kind not in MODES:
        raise ValueError(f"kind must be one of {list(MODES)}")
    _ensure()
    service.get_project(pid)
    running = db.q1("SELECT COUNT(*) n FROM jobs WHERE status IN ('queued', 'running')", ())["n"]
    if running >= config.MAX_CONCURRENT_JOBS * 4:
        raise ValueError("job queue is full; try again later")
    budget = MODES[kind]["budget_s"]
    with db.tx() as c:
        jid = c.execute("INSERT INTO jobs (project_id, kind, params, status, budget_s, created_at) VALUES (?,?,?,?,?,?)",
                        (pid, kind, db.dumps(params), "queued", budget, db.now())).lastrowid
    ctx = JobCtx(jid, budget)
    _live[jid] = ctx
    _pool.submit(_run, ctx, pid, kind, params)
    return get(jid)


def _run(ctx: JobCtx, pid: str, kind: str, params: dict):
    current.set(ctx)
    with db.tx() as c:
        c.execute("UPDATE jobs SET status = 'running', started_at = ? WHERE id = ?", (db.now(), ctx.id))
    try:
        ctx.check()
        result = RUNNERS[kind](ctx, pid, params)
        status, err = "succeeded", None
    except Cancelled as e:
        result, status, err = None, "cancelled", str(e)
    except Exception as e:  # noqa: BLE001 - recorded on the job
        if ctx.cancel_reason:
            result, status, err = None, "cancelled", ctx.cancel_reason
        else:
            result, status, err = None, "failed", f"{type(e).__name__}: {e}\n{traceback.format_exc()[-1500:]}"
    with db.tx() as c:
        c.execute("UPDATE jobs SET status = ?, result = ?, error = ?, finished_at = ?, progress = CASE WHEN ? = "
                  "'succeeded' THEN 1 ELSE progress END WHERE id = ?",
                  (status, result and db.dumps(result), err, db.now(), status, ctx.id))
    _live.pop(ctx.id, None)


def cancel(jid: int) -> dict:
    ctx = _live.get(jid)
    if ctx:
        ctx.cancel("cancelled by user")
    else:
        with db.tx() as c:
            c.execute("UPDATE jobs SET status = 'cancelled', error = 'cancelled by user', finished_at = ? "
                      "WHERE id = ? AND status = 'queued'", (db.now(), jid))
    return get(jid)


def get(jid: int) -> dict:
    _ensure()
    r = db.q1("SELECT * FROM jobs WHERE id = ?", (jid,))
    if not r:
        raise service.NotFound("job not found")
    r["params"], r["steps"] = json.loads(r["params"]), json.loads(r["steps"])
    r["result"] = json.loads(r["result"]) if r["result"] else None
    r["mode"] = MODES[r["kind"]]
    return r


def list_jobs(pid: str) -> list[dict]:
    _ensure()
    rows = db.q("SELECT id, kind, status, progress, message, created_at, started_at, finished_at FROM jobs WHERE "
                "project_id = ? ORDER BY id DESC LIMIT 30", (pid,))
    for r in rows:
        r["label"] = MODES[r["kind"]]["label"]
    return rows


def _step(ctx, i, n, name, fn):
    ctx.progress(i / n, f"{name}…")
    t0 = time.perf_counter()
    out = fn()
    ctx.progress((i + 1) / n, f"{name} done", {"step": name, "ms": round((time.perf_counter() - t0) * 1000)})
    return out


# ---- pipelines -------------------------------------------------------------------------------------
def quick(ctx: JobCtx, pid: str, p: dict) -> dict:
    from . import enterprise, ghost, security
    fid, cand, n = p["file_id"], p.get("candidate", "generated:python"), int(p.get("sample", 150))
    steps = 4
    graph = _step(ctx, 0, steps, "dependency graph", lambda: enterprise.dependency_graph(pid, fid)["stats"])
    sec = _step(ctx, 1, steps, "security scan", lambda: security.scan_project(pid)["counts"])

    def sampled():
        _, prog = service._cobol(pid, fid)
        gen = twin.generate_cases(prog, seed=int(p.get("seed", 20261130)), random_cases=0)
        pool = gen["cases"]
        first = [c for c in pool if c["origin"].startswith("invalid")]
        rest = [c for c in pool if c not in first]
        pick = first + random.Random(int(p.get("seed", 20261130))).sample(rest, max(0, min(len(rest), n - len(first))))
        orig, cand_res, label, ev = service._execute(pid, fid, cand, pick)
        mism = [c["id"] for c, o, k in zip(pick, orig["cases"], cand_res["cases"]) if twin.compare(o, k)["match"] is False]
        summary = {"cases": len(pick), "population": len(pool), "mismatches": len(mism), "candidate": label,
                   "target": ev["target"], "seed": p.get("seed", 20261130),
                   "verdict": "MISMATCH-DETECTED" if mism else "SAMPLED-NO-MISMATCH (not complete verification)",
                   "sampled": True}
        rid = service._save_run(pid, "quick-sample", fid, label, summary["seed"], summary,
                                {"summary": summary, "mismatch_ids": mism}, ev)
        return {**summary, "run_id": rid}
    diff = _step(ctx, 2, steps, f"sampled differential ({n} cases)", sampled)
    cov = _step(ctx, 3, steps, "rule coverage", lambda: ghost.coverage(pid, fid, cand)["counts"])
    return {"mode": "quick", "label": MODES["quick"]["label"], "coverage": MODES["quick"]["coverage"],
            "complete_verification": False, "graph": graph, "security": sec, "differential": diff, "rule_states": cov}


def full(ctx: JobCtx, pid: str, p: dict) -> dict:
    from . import adaptive, formal, ghost, hunt, mutation, passport, security
    fid, cand = p["file_id"], p.get("candidate", "generated:python")
    adapter, code, label = service._candidate(pid, fid, cand)
    csha = service.sha(code)
    cfg = service.config_hash(adapter)
    steps = 7

    def do_hunt():
        prev = db.q1("SELECT id, summary FROM runs WHERE project_id = ? AND cobol_file_id = ? AND kind = 'hunt' AND "
                     "candidate = ? AND candidate_sha256 = ? AND config_hash = ? ORDER BY id DESC LIMIT 1",
                     (pid, fid, label, csha, cfg))
        if prev:  # evidence cache: identical source, candidate and configuration
            return {"run_id": prev["id"], "reused": True, **{k: v for k, v in json.loads(prev["summary"]).items()
                                                            if k in ("cases", "outcomes", "verdict")}}
        h = hunt.run_hunt(pid, fid, cand)
        return {"run_id": h["run_id"], "reused": False, **{k: h["summary"][k] for k in ("cases", "outcomes", "verdict")}}
    h = _step(ctx, 0, steps, "bug hunt", do_hunt)
    v = _step(ctx, 1, steps, "symbolic check", lambda: {k: formal.run_verification(pid, fid, cand).get(k)
                                                       for k in ("status", "verification_id", "cached")})
    m = _step(ctx, 2, steps, "mutation testing", lambda: mutation.run(pid, fid, cand, limit=30)["summary"])
    a = _step(ctx, 3, steps, "adaptive survivor investigation",
              lambda: adaptive.investigate(pid, fid, cand)["counts"] if m["counts"]["survived"] else {"skipped": "no survivors"})
    s = _step(ctx, 4, steps, "security scan", lambda: security.scan_project(pid)["counts"])
    g = _step(ctx, 5, steps, "rule coverage", lambda: ghost.coverage(pid, fid, cand)["counts"])
    pp = _step(ctx, 6, steps, "proof passport", lambda: passport.build(pid, fid, cand)["passport"]["integrity"])
    return {"mode": "full", "label": MODES["full"]["label"], "coverage": MODES["full"]["coverage"],
            "complete_verification": "within the stated coverage only; see the passport's unresolved risks",
            "hunt": h, "symbolic": v, "mutation": {k: m[k] for k in ("counts", "mutation_score", "suite_cases")},
            "adaptive": a, "security": s, "rule_states": g, "passport": pp}



def replay_job(ctx: JobCtx, pid: str, p: dict) -> dict:
    from . import timemachine
    r = timemachine.replay(pid, p["file_id"], p.get("candidate", "generated:python"), p["dataset_id"], p["domain"],
                           p.get("opening_dataset_id"), progress=lambda fr, msg: ctx.progress(fr, msg))
    ctx.progress(1.0, "replay done", {"step": "replay", "ms": 0})
    return {"mode": "replay", "replay_id": r["replay_id"], "cached": r["cached"], "summary": r["summary"]}


RUNNERS = {"quick": quick, "full": full, "replay": replay_job}  # other modules register extra job kinds (e.g. lazarus)
