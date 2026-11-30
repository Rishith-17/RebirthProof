"""RebirthProof Phase 1 API."""
from __future__ import annotations

import json
import re

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import ai, config, sandbox, service, targets
from .cobol.lexer import UnsupportedSyntax
from .targets.recommend import recommend
from .uploads import UploadError

app = FastAPI(title="RebirthProof", version="0.1.0")
PID = re.compile(r"^[0-9a-f]{32}$")


@app.middleware("http")
async def limit_body(request: Request, call_next):
    if request.method == "POST" and request.url.path == "/api/projects":
        cl = request.headers.get("content-length")
        if cl is None:
            return JSONResponse({"detail": "Content-Length required"}, status_code=411)
        if not cl.isdigit() or int(cl) > config.MAX_UPLOAD_BYTES + 64 * 1024:
            return JSONResponse({"detail": "upload too large"}, status_code=413)
    resp = await call_next(request)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    return resp


@app.exception_handler(UnsupportedSyntax)
async def _unsupported(_, e: UnsupportedSyntax):
    return JSONResponse({"detail": "unsupported COBOL syntax", "error": e.as_dict()}, status_code=422)


@app.exception_handler(service.NotFound)
async def _nf(_, e):
    return JSONResponse({"detail": str(e)}, status_code=404)


@app.exception_handler(UploadError)
async def _upload(_, e):
    return JSONResponse({"detail": str(e)}, status_code=400)


@app.exception_handler(sandbox.IsolationUnavailable)
async def _iso(_, e):
    return JSONResponse({"detail": str(e)}, status_code=503)


@app.exception_handler(ValueError)
async def _val(_, e):
    return JSONResponse({"detail": str(e)}, status_code=400)


def _pid(pid: str) -> str:
    if not PID.match(pid):
        raise HTTPException(400, "invalid project id")
    return pid


@app.get("/api/health")
def health():
    return {"status": "ok", "execution": sandbox.isolation_status(), "bedrock_enabled": ai.enabled(),
            "mode": "bedrock-assisted" if ai.enabled() else "deterministic-demo"}


@app.get("/api/projects")
def projects():
    return service.list_projects()


@app.post("/api/projects")
async def upload(file: UploadFile = File(...), name: str = Form("")):
    data = await file.read(config.MAX_UPLOAD_BYTES + 1)
    return service.create_from_upload(name[:120], file.filename or "upload", data)


@app.post("/api/demo")
def demo():
    return service.create_demo()


@app.get("/api/projects/{pid}")
def project(pid: str):
    return service.get_project(_pid(pid))


@app.get("/api/projects/{pid}/files/{fid}")
def file(pid: str, fid: int):
    f = service.file_row(_pid(pid), fid)
    return {k: f[k] for k in ("id", "path", "language", "sha256", "text")}


@app.post("/api/projects/{pid}/analyze")
def analyze(pid: str):
    return service.analyze(_pid(pid))


@app.get("/api/projects/{pid}/autopsy")
def get_autopsy(pid: str):
    a = service.latest_artifact(_pid(pid), "autopsy")
    if not a:
        raise HTTPException(404, "no autopsy yet")
    return json.loads(a["content"])


@app.get("/api/projects/{pid}/rules")
def rules(pid: str, file_id: int | None = None):
    return service.list_rules(_pid(pid), file_id)


class Review(BaseModel):
    file_id: int
    status: str
    note: str = Field("", max_length=2000)


@app.patch("/api/projects/{pid}/rules/{rule_id}")
def review(pid: str, rule_id: str, body: Review):
    return service.review_rule(_pid(pid), body.file_id, rule_id, body.status, body.note)


class FileRef(BaseModel):
    file_id: int


class ConvertReq(FileRef):
    target: str = Field("python", pattern=r"^[a-z]{1,20}$")


@app.post("/api/projects/{pid}/convert")
def convert(pid: str, body: ConvertReq):
    return service.convert(_pid(pid), body.file_id, body.target)


@app.get("/api/targets")
def target_list():
    return targets.catalogue()


class RecommendReq(BaseModel):
    project_id: str | None = None
    team_languages: list[str] = Field(default_factory=list, max_length=20)
    platform: str = "any"
    priorities: list[str] = Field(default_factory=list, max_length=20)


@app.post("/api/targets/recommend")
def target_recommend(body: RecommendReq):
    langs = None
    if body.project_id:
        langs = {}
        for f in service.get_project(_pid(body.project_id))["files"]:
            langs[f["language"]] = langs.get(f["language"], 0) + 1
    return recommend(body.team_languages, body.platform, body.priorities, langs)


@app.get("/api/projects/{pid}/targets")
def target_evidence(pid: str, file_id: int):
    return service.target_evidence(_pid(pid), file_id)


class BenchReq(FileRef):
    targets: list[str] = Field(default_factory=lambda: ["python", "java"], max_length=5)
    repeats: int = Field(3, ge=1, le=5)


@app.post("/api/projects/{pid}/benchmark")
def benchmark(pid: str, body: BenchReq):
    return service.run_benchmark(_pid(pid), body.file_id, body.targets, body.repeats)


@app.get("/api/projects/{pid}/benchmarks")
def benchmarks(pid: str):
    return service.list_benchmarks(_pid(pid))


@app.get("/api/projects/{pid}/artifacts/{aid}/download")
def download(pid: str, aid: int):
    a = service.get_artifact(_pid(pid), aid)
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", a["name"])
    return PlainTextResponse(a["content"], headers={"Content-Disposition": f'attachment; filename="{safe}"'})


@app.get("/api/projects/{pid}/twin/layout")
def twin_layout(pid: str, file_id: int):
    return service.layout(_pid(pid), file_id)


class SingleRun(BaseModel):
    file_id: int
    candidate: str = "generated"
    inputs: dict[str, str] | None = None
    stdin: str | None = Field(None, max_length=10000)


@app.post("/api/projects/{pid}/twin/run")
def twin_run(pid: str, body: SingleRun):
    return service.run_single(_pid(pid), body.file_id, body.candidate, body.inputs, body.stdin)


class DiffRun(BaseModel):
    file_id: int
    candidate: str = "generated"
    seed: int = 20261130
    random_cases: int = Field(100, ge=0, le=500)


@app.post("/api/projects/{pid}/twin/differential")
def twin_diff(pid: str, body: DiffRun):
    return service.run_differential(_pid(pid), body.file_id, body.candidate, body.seed, body.random_cases)


@app.get("/api/projects/{pid}/runs")
def runs(pid: str):
    return service.list_runs(_pid(pid))


@app.get("/api/projects/{pid}/runs/{rid}")
def run(pid: str, rid: int):
    return service.get_run(_pid(pid), rid)


@app.post("/api/projects/{pid}/ai/explain")
def ai_explain(pid: str, body: FileRef):
    f = service.file_row(_pid(pid), body.file_id)
    try:
        return ai.explain_rules(f["sha256"], service.list_rules(pid, body.file_id))
    except ai.AIUnavailable as e:
        raise HTTPException(503, str(e))


if config.FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=config.FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404)
        return FileResponse(config.FRONTEND_DIST / "index.html")
