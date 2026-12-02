"""Restricted public-demo mode (RP_PUBLIC_DEMO=1), enforced server-side before any route runs.

Visitors get an anonymous HttpOnly cookie. They can only create projects from the bundled wholesale, payroll and
inventory samples and can only see and act on their own projects. Uploads, repair generation, approvals, waivers,
releases, rollback, gate configuration, benchmarks, AI calls and the tool-using investigator are refused. Every
project-scoped execution re-checks that the project's files are byte-identical (sha256) to bundled samples.
POSTs are rate limited per visitor and per client address; project counts are capped per visitor and globally.
Local full-functionality mode (the default) is unaffected.
"""
import json
import re
import secrets
import threading
import time
from collections import defaultdict, deque

from fastapi import Request
from fastapi.responses import JSONResponse, Response

from . import config, db

COOKIE = "rp_visitor"
TOKEN = re.compile(r"^[A-Za-z0-9_-]{32}$")
DEMO_KINDS = {"/api/demo": "wholesale", "/api/demo/payroll": "payroll", "/api/demo/inventory": "inventory"}
PROJECT = re.compile(r"^/api/projects/([0-9a-f]{32})(?:/(.*))?$")
JOB = re.compile(r"^/api/jobs/(\d+)(?:/cancel)?$")
# Project-scoped write endpoints a visitor may call (relative to /api/projects/{pid}/). Everything else is refused.
ALLOWED_POST = re.compile(r"^(analyze|convert|twin/run|twin/differential|hunt|formal|policy|mutation|adaptive|passport|ask|plan|"
                          r"security|apis/\d+/(invoke|compare)|datasets/demo|migrations/preview|migrations|migrations/\d+/reconcile|"
                          r"replays|replays/\d+/impact|policies/demo|jobs)$")
GLOBAL_ALLOWED_POST = {"/api/targets/recommend", *DEMO_KINDS}
REFUSED = ("This action is disabled in the public demo (uploads, repair generation, approvals, waivers, releases, rollback, "
           "benchmarks and AI requests). Run RebirthProof locally for full functionality.")
_lock = threading.Lock()
_hits: dict[str, deque] = defaultdict(deque)
_allow: set[str] | None = None


def enabled() -> bool:
    return config.PUBLIC_DEMO


def allowlist() -> set[str]:
    """sha256 of every bundled sample file a public project may contain (sources, candidates, policies)."""
    global _allow
    if _allow is None:
        from . import service  # same text hashing as stored project files (newline-normalised, so CRLF checkouts match)
        _allow = {service.sha(p.read_text(encoding="utf-8"))
                  for d in ("wholesale", "payroll", "inventory") for p in (config.SAMPLES_DIR / d).iterdir() if p.is_file()}
    return _allow


def _ensure():
    with db.tx() as c:
        c.execute("CREATE TABLE IF NOT EXISTS public_visitors (visitor TEXT NOT NULL, project_id TEXT NOT NULL PRIMARY KEY,"
                  " created_at REAL NOT NULL)")


def owns(visitor: str, pid: str) -> bool:
    _ensure()
    return db.q1("SELECT 1 FROM public_visitors WHERE visitor = ? AND project_id = ?", (visitor, pid)) is not None


def visitor_projects(visitor: str) -> set[str]:
    _ensure()
    return {r["project_id"] for r in db.q("SELECT project_id FROM public_visitors WHERE visitor = ?", (visitor,))}


def _trusted(pid: str) -> bool:
    rows = db.q("SELECT sha256 FROM files WHERE project_id = ?", (pid,))
    return bool(rows) and all(r["sha256"] in allowlist() for r in rows)


def _rate_ok(key: str) -> bool:
    now = time.monotonic()
    with _lock:
        q = _hits[key]
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= config.PUBLIC_RATE_PER_MIN:
            return False
        q.append(now)
        return True


def _deny(status: int, msg: str) -> JSONResponse:
    return JSONResponse({"detail": msg}, status_code=status)


async def enforce(request: Request, call_next):
    if not enabled():
        return await call_next(request)
    path, method = request.url.path, request.method
    if not path.startswith("/api/"):
        return await call_next(request)
    tok = request.cookies.get(COOKIE, "")
    new = not TOKEN.match(tok)
    visitor = secrets.token_urlsafe(24) if new else tok
    request.state.visitor = visitor
    write = method not in ("GET", "HEAD", "OPTIONS")
    if write:
        client = request.client.host if request.client else "unknown"
        if not (_rate_ok(f"v:{visitor}") and _rate_ok(f"ip:{client}")):
            return _deny(429, "rate limit reached; try again in a minute")

    m = PROJECT.match(path)
    if m:
        pid, rest = m.group(1), m.group(2) or ""
        if not owns(visitor, pid):
            return _deny(404, "project not found")
        if write:
            if method != "POST" or not ALLOWED_POST.match(rest):
                return _deny(403, REFUSED)
            if not _trusted(pid):
                return _deny(403, "project contents do not match the bundled trusted samples")
    elif (jm := JOB.match(path)):
        try:
            row = db.q1("SELECT project_id FROM jobs WHERE id = ?", (int(jm.group(1)),))
        except Exception:  # noqa: BLE001 - jobs table not created yet
            row = None
        if not row or not owns(visitor, row["project_id"]):
            return _deny(404, "job not found")
    elif write:
        if path not in GLOBAL_ALLOWED_POST:
            return _deny(403, REFUSED)
        if path in DEMO_KINDS:
            mine = visitor_projects(visitor)
            _ensure()
            total = db.q1("SELECT COUNT(*) n FROM public_visitors")["n"]
            if len(mine) >= config.PUBLIC_MAX_PROJECTS_PER_VISITOR or total >= config.PUBLIC_MAX_PROJECTS_TOTAL:
                return _deny(429, "public demo project limit reached; reopen an existing demo project")

    resp = await call_next(request)
    if path in DEMO_KINDS and write and resp.status_code == 200:
        body = b"".join([chunk async for chunk in resp.body_iterator])
        pid = json.loads(body).get("project_id", "")
        if re.fullmatch(r"[0-9a-f]{32}", pid or ""):
            _ensure()
            with db.tx() as c:
                c.execute("INSERT OR IGNORE INTO public_visitors (visitor, project_id, created_at) VALUES (?,?,?)", (visitor, pid, db.now()))
        resp = Response(body, status_code=resp.status_code, media_type="application/json")
    if new:
        resp.set_cookie(COOKIE, visitor, httponly=True, samesite="strict", secure=config.PUBLIC_SECURE_COOKIE, max_age=7 * 86400)
    return resp
