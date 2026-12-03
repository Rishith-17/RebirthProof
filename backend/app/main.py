"""RebirthProof Phase 1 API."""
from __future__ import annotations

import json
import re

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import (adaptive, agent, ai, apigen, ask, config, contracts, datamig, enterprise, formal, ghost, guardian, history, hunt,
               impact, jobs, knowledge, lazarus, mutation, passport, planner, policy, policymgr, public, repair, sandbox, security, service,
               targets, timemachine)
from .cobol.lexer import UnsupportedSyntax
from .targets.recommend import recommend
from .uploads import UploadError

app = FastAPI(title="RebirthProof", version="1.0.0")
PID = re.compile(r"^[0-9a-f]{32}$")


app.middleware("http")(public.enforce)  # no-op unless RP_PUBLIC_DEMO=1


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
            "mode": "bedrock-assisted" if ai.enabled() else "deterministic-demo", "public_demo": public.enabled()}


@app.get("/api/projects")
def projects(request: Request):
    rows = service.list_projects()
    if public.enabled():  # visitors see only their own demo projects
        mine = public.visitor_projects(request.state.visitor)
        rows = [r for r in rows if r["id"] in mine]
    return rows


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


# ---- Phase 2: advanced verification -------------------------------------------------------
class CandReq(FileRef):
    candidate: str = Field("generated:python", max_length=40)


class HuntReq(CandReq):
    seed: int = 20261130
    random_cases: int = Field(100, ge=0, le=500)
    hypothesis_examples: int = Field(200, ge=0, le=500)


@app.post("/api/projects/{pid}/hunt")
def hunt_run(pid: str, body: HuntReq):
    return hunt.run_hunt(_pid(pid), body.file_id, body.candidate, body.seed, body.random_cases, body.hypothesis_examples)


class VerifyReq(CandReq):
    timeout_ms: int = Field(20000, ge=1000, le=60000)


@app.post("/api/projects/{pid}/formal")
def formal_run(pid: str, body: VerifyReq):
    return formal.run_verification(_pid(pid), body.file_id, body.candidate, body.timeout_ms)


@app.post("/api/projects/{pid}/repairs")
def repair_propose(pid: str, body: CandReq):
    return repair.propose(_pid(pid), body.file_id, body.candidate)


@app.get("/api/projects/{pid}/repairs")
def repair_list(pid: str):
    return repair.list_repairs(_pid(pid))


@app.get("/api/projects/{pid}/repairs/{rid}")
def repair_get(pid: str, rid: int):
    return repair.get(_pid(pid), rid)


class Decision(BaseModel):
    decision: str = Field(pattern=r"^(approve|reject)$")
    approver: str = Field(min_length=1, max_length=120)
    role: str = Field("reviewer", max_length=60)
    note: str = Field("", max_length=2000)


@app.post("/api/projects/{pid}/repairs/{rid}/decision")
def repair_decide(pid: str, rid: int, body: Decision):
    return repair.decide(_pid(pid), rid, body.decision, body.approver, body.role, body.note)


@app.get("/api/projects/{pid}/coverage")
def rule_coverage(pid: str, file_id: int, candidate: str = "generated:python"):
    return ghost.coverage(_pid(pid), file_id, candidate)


class PolicyReq(FileRef):
    candidates: list[str] = Field(default_factory=lambda: ["generated:python", "generated:java"], max_length=6)


@app.post("/api/projects/{pid}/policy")
def policy_run(pid: str, body: PolicyReq):
    return policy.run(_pid(pid), body.file_id, body.candidates)


class CorrectionReq(CandReq):
    assertion: str = Field(max_length=40)


@app.post("/api/projects/{pid}/policy/correction")
def policy_correction(pid: str, body: CorrectionReq):
    return policy.propose_correction(_pid(pid), body.file_id, body.candidate, body.assertion)


class PolicyApproval(BaseModel):
    assertion: str = Field(max_length=40)
    candidate_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    approver: str = Field(min_length=1, max_length=120)
    role: str = Field(max_length=60)
    note: str = Field(min_length=1, max_length=2000)


@app.post("/api/projects/{pid}/policy/approve")
def policy_approve(pid: str, body: PolicyApproval):
    return policy.approve_change(_pid(pid), body.assertion, body.candidate_sha256, body.approver, body.role, body.note)


class MutationReq(CandReq):
    limit: int = Field(30, ge=1, le=100)
    seed: int = 20261130
    suite_size: int = Field(200, ge=10, le=1000)


@app.post("/api/projects/{pid}/mutation")
def mutation_run(pid: str, body: MutationReq):
    return mutation.run(_pid(pid), body.file_id, body.candidate, body.limit, body.seed, body.suite_size)


@app.post("/api/projects/{pid}/passport")
def passport_build(pid: str, body: CandReq):
    return passport.build(_pid(pid), body.file_id, body.candidate)


@app.get("/api/projects/{pid}/passport/{ppid}/download")
def passport_download(pid: str, ppid: int, fmt: str = "json"):
    p = passport.get(_pid(pid), ppid)
    if fmt == "md":
        return PlainTextResponse(p["report"], headers={"Content-Disposition": f'attachment; filename="passport-{ppid}.md"'})
    return PlainTextResponse(passport.canonical(p["passport"]), media_type="application/json",
                             headers={"Content-Disposition": f'attachment; filename="passport-{ppid}.json"'})


@app.post("/api/demo/payroll")
def demo_payroll():
    return service.create_demo("payroll")


@app.post("/api/demo/security")
def demo_security():
    return service.create_demo("security")


# ---- Phase 3: enterprise intelligence ---------------------------------------------------------
@app.get("/api/projects/{pid}/graph")
def dep_graph(pid: str, file_id: int):
    return enterprise.dependency_graph(_pid(pid), file_id)


@app.get("/api/projects/{pid}/graph/impact")
def dep_impact(pid: str, file_id: int, node: str = Query(max_length=80)):
    try:
        return enterprise.change_impact(_pid(pid), file_id, node)
    except KeyError:
        raise HTTPException(404, "unknown graph node")


class AskReq(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    mode: str = Field("deterministic", pattern=r"^(deterministic|bedrock)$")


@app.post("/api/projects/{pid}/ask")
def ask_legacy(pid: str, body: AskReq):
    try:
        return ask.ask(_pid(pid), body.question, body.mode)
    except ai.AIUnavailable as e:
        raise HTTPException(503, f"{e} (deterministic mode is always available)")


class InvestigateReq(FileRef):
    question: str = Field(min_length=1, max_length=1000)


@app.post("/api/projects/{pid}/investigate")
def investigate(pid: str, body: InvestigateReq):
    try:
        return agent.investigate(_pid(pid), body.file_id, body.question)
    except ai.AIUnavailable as e:
        raise HTTPException(503, str(e))


@app.get("/api/projects/{pid}/docs")
def doc_get(pid: str, file_id: int, kind: str = Query(pattern=r"^[a-z-]{3,20}$")):
    return knowledge.generate(_pid(pid), file_id, kind)


@app.get("/api/projects/{pid}/artifacts/{aid}/freshness")
def artifact_fresh(pid: str, aid: int):
    return enterprise.artifact_freshness(_pid(pid), aid)


class PlanReq(FileRef):
    team_languages: list[str] = Field(default_factory=list, max_length=10)
    platform: str = Field("any", pattern=r"^(any|jvm|python)$")
    priorities: list[str] = Field(default_factory=list, max_length=10)


@app.post("/api/projects/{pid}/plan")
def plan(pid: str, body: PlanReq):
    return planner.plan(_pid(pid), body.file_id, body.team_languages, body.platform, body.priorities)


@app.get("/api/projects/{pid}/portfolio")
def portfolio(pid: str):
    return planner.portfolio(_pid(pid))


@app.post("/api/projects/{pid}/security")
def security_scan(pid: str):
    return security.scan_project(_pid(pid))


@app.get("/api/projects/{pid}/apis/{fid}/contract")
def api_contract(pid: str, fid: int):
    return apigen.contract(_pid(pid), fid)


@app.get("/api/projects/{pid}/apis/{fid}/openapi.json")
def api_openapi(pid: str, fid: int):
    return apigen.openapi(_pid(pid), fid)


@app.post("/api/projects/{pid}/apis/{fid}/invoke")
def api_invoke(pid: str, fid: int, body: dict, engine: str = Query("cobol", pattern=r"^(cobol|python|java)$")):
    try:
        return apigen.invoke(_pid(pid), fid, body, engine)
    except apigen.ContractError as e:
        raise HTTPException(422, str(e))


@app.post("/api/projects/{pid}/apis/{fid}/compare")
def api_compare(pid: str, fid: int, body: dict):
    try:
        return apigen.compare(_pid(pid), fid, body)
    except apigen.ContractError as e:
        raise HTTPException(422, str(e))


@app.get("/api/projects/{pid}/apis/{fid}/ui")
def api_ui(pid: str, fid: int):
    return apigen.generated_ui(_pid(pid), fid)


class AdaptiveReq(CandReq):
    limit: int = Field(6, ge=1, le=20)


@app.post("/api/projects/{pid}/adaptive")
def adaptive_run(pid: str, body: AdaptiveReq):
    return adaptive.investigate(_pid(pid), body.file_id, body.candidate, limit=body.limit)


class JobReq(CandReq):
    kind: str = Field(pattern=r"^(quick|full)$")
    sample: int = Field(150, ge=20, le=1000)


@app.post("/api/projects/{pid}/jobs")
def job_submit(pid: str, body: JobReq):
    return jobs.submit(_pid(pid), body.kind, {"file_id": body.file_id, "candidate": body.candidate, "sample": body.sample})


@app.get("/api/projects/{pid}/jobs")
def job_list(pid: str):
    return jobs.list_jobs(_pid(pid))


@app.get("/api/jobs/{jid}")
def job_get(jid: int):
    return jobs.get(jid)


@app.post("/api/jobs/{jid}/cancel")
def job_cancel(jid: int):
    return jobs.cancel(jid)

@app.get("/api/ai/status")
def ai_status():
    return ai.live_status()


# ---- Phase 4: business intelligence and migration management --------------------------------------
@app.exception_handler(guardian.Blocked)
async def _blocked(_, e: guardian.Blocked):
    return JSONResponse({"detail": str(e), "gates": e.gates}, status_code=409)


@app.exception_handler(PermissionError)
async def _perm(_, e):
    return JSONResponse({"detail": str(e)}, status_code=403)


@app.exception_handler(datamig.DataError)
async def _data(_, e):
    return JSONResponse({"detail": str(e)}, status_code=422)


@app.post("/api/demo/inventory")
def demo_inventory():
    return service.create_demo("inventory")


@app.post("/api/projects/{pid}/datasets")
async def dataset_upload(pid: str, file: UploadFile = File(...)):
    data = await file.read(datamig.MAX_DATASET_BYTES + 1)
    return datamig.register(_pid(pid), file.filename or "dataset", data)


@app.post("/api/projects/{pid}/datasets/demo")
def dataset_demo(pid: str):
    return datamig.load_demo(_pid(pid))


@app.get("/api/projects/{pid}/datasets")
def dataset_list(pid: str):
    return datamig.list_datasets(_pid(pid))


@app.get("/api/projects/{pid}/datasets/{did}/inspect")
def dataset_inspect(pid: str, did: int):
    return datamig.inspect(_pid(pid), did)


class MigrationReq(BaseModel):
    dataset_id: int
    table: str | None = Field(None, max_length=64)
    mapping: dict
    max_reject_ratio: float = Field(0.1, ge=0, le=1)


@app.get("/api/datamig/demo-mapping")
def demo_mapping():
    return datamig.DEMO_MAPPING


@app.post("/api/projects/{pid}/migrations/preview")
def migration_preview(pid: str, body: MigrationReq):
    return datamig.preview(_pid(pid), body.dataset_id, body.mapping, body.table)


@app.post("/api/projects/{pid}/migrations")
def migration_run(pid: str, body: MigrationReq):
    return datamig.execute(_pid(pid), body.dataset_id, body.mapping, body.table, body.max_reject_ratio)


class ReconcileReq(BaseModel):
    external_dataset_id: int | None = None
    external_mapping: dict | None = None


@app.post("/api/projects/{pid}/migrations/{mid}/reconcile")
def migration_reconcile(pid: str, mid: int, body: ReconcileReq):
    return datamig.reconcile(_pid(pid), mid, body.external_dataset_id, body.external_mapping)


@app.get("/api/projects/{pid}/migrations/{mid}/download")
def migration_download(pid: str, mid: int, what: str = Query("migrated", pattern=r"^(migrated|rejected)$")):
    name, text = datamig.export_csv(_pid(pid), mid, what)
    return PlainTextResponse(text, media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{name}"'})


class ReplayReq(CandReq):
    dataset_id: int
    domain: str = Field(pattern=r"^(billing|payroll|inventory)$")
    opening_dataset_id: int | None = None


@app.post("/api/projects/{pid}/replays")
def replay_submit(pid: str, body: ReplayReq):
    return jobs.submit(_pid(pid), "replay", body.model_dump())


@app.get("/api/projects/{pid}/replays")
def replay_list(pid: str):
    return timemachine.list_replays(_pid(pid))


@app.get("/api/projects/{pid}/replays/{rid}")
def replay_get(pid: str, rid: int):
    return timemachine.get(_pid(pid), rid)


class ImpactReq(BaseModel):
    monthly_volume: int | None = Field(None, ge=0, le=10 ** 9)
    rate_source: str | None = Field(None, pattern=r"^(observed-replay|user)$")
    user_rate: str | None = Field(None, max_length=20)
    assumption: str | None = Field(None, max_length=500)


@app.post("/api/projects/{pid}/replays/{rid}/impact")
def replay_impact(pid: str, rid: int, body: ImpactReq):
    return impact.simulate(_pid(pid), rid, body.monthly_volume, body.rate_source, body.user_rate, body.assumption)


class PolicyRegister(BaseModel):
    content: str = Field(min_length=2, max_length=100_000)
    author: str = Field(min_length=1, max_length=120)
    note: str = Field("", max_length=2000)


@app.post("/api/projects/{pid}/policies")
def policy_register(pid: str, body: PolicyRegister):
    return policymgr.register(_pid(pid), body.content, body.author, body.note)


@app.get("/api/projects/{pid}/policies")
def policy_versions(pid: str):
    return policymgr.list_versions(_pid(pid))


class PolicyTransition(BaseModel):
    action: str = Field(pattern=r"^(submit|approve|reject)$")
    actor: str = Field(min_length=1, max_length=120)
    role: str = Field(max_length=60)
    note: str = Field("", max_length=2000)


@app.post("/api/projects/{pid}/policies/{pol}/{version}")
def policy_transition(pid: str, pol: str, version: int, body: PolicyTransition):
    return policymgr.transition(_pid(pid), pol, version, body.action, body.actor, body.role, body.note)


@app.get("/api/projects/{pid}/policies/{pol}/compare")
def policy_compare(pid: str, pol: str, a: int, b: int):
    return policymgr.compare(_pid(pid), pol, a, b)


@app.post("/api/projects/{pid}/policies/demo")
def policy_demo(pid: str):
    return policymgr.register_demo(_pid(pid))


@app.get("/api/projects/{pid}/gates")
def gates_eval(pid: str, file_id: int, candidate: str = Query(max_length=60)):
    return guardian.evaluate(_pid(pid), file_id, candidate)


@app.get("/api/projects/{pid}/gates/config")
def gates_config(pid: str):
    return guardian.get_config(_pid(pid))


class GateConfig(BaseModel):
    config: dict
    actor: str = Field(min_length=1, max_length=120)


@app.put("/api/projects/{pid}/gates/config")
def gates_config_set(pid: str, body: GateConfig):
    return guardian.set_config(_pid(pid), body.config, body.actor)


class WaiverReq(CandReq):
    gate: str = Field(max_length=40)
    reason: str = Field(min_length=10, max_length=2000)
    approver: str = Field(min_length=1, max_length=120)
    role: str = Field(max_length=60)
    expires_in_days: int | None = Field(None, ge=1, le=365)


@app.post("/api/projects/{pid}/gates/waive")
def gates_waive(pid: str, body: WaiverReq):
    return guardian.waive(_pid(pid), body.file_id, body.candidate, body.gate, body.reason, body.approver, body.role,
                          body.expires_in_days)


class ReleaseApproval(CandReq):
    approver: str = Field(min_length=1, max_length=120)
    role: str = Field(max_length=60)
    note: str = Field("", max_length=2000)


@app.post("/api/projects/{pid}/releases/approve")
def release_approve(pid: str, body: ReleaseApproval):
    return guardian.approve_release(_pid(pid), body.file_id, body.candidate, body.approver, body.role, body.note)


class ReleaseReq(CandReq):
    actor: str = Field(min_length=1, max_length=120)


@app.post("/api/projects/{pid}/releases")
def release_create(pid: str, body: ReleaseReq):
    return guardian.release(_pid(pid), body.file_id, body.candidate, body.actor)


@app.get("/api/projects/{pid}/releases")
def release_list(pid: str):
    return guardian.list_releases(_pid(pid))


@app.get("/api/projects/{pid}/releases/{rid}")
def release_get(pid: str, rid: int):
    return guardian.get_release(_pid(pid), rid)


class RollbackReq(BaseModel):
    actor: str = Field(min_length=1, max_length=120)


@app.post("/api/projects/{pid}/releases/{rid}/rollback")
def release_rollback(pid: str, rid: int, body: RollbackReq):
    return guardian.rollback(_pid(pid), rid, body.actor)


@app.get("/api/projects/{pid}/history/versions")
def history_versions(pid: str, kind: str | None = Query(None, max_length=40)):
    return history.list_versions(_pid(pid), kind)


@app.get("/api/projects/{pid}/history/compare")
def history_compare(pid: str, a: int, b: int):
    return history.compare(_pid(pid), a, b)


@app.get("/api/projects/{pid}/history/audit")
def history_audit(pid: str):
    return {"events": history.events(_pid(pid)), "chain": history.verify_chain(pid)}
    return ai.live_status()


@app.post("/api/ai/smoke")
def ai_smoke():
    return ai.smoke_test()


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


# ---- Phase 7: Lazarus Intelligence (live Bedrock agents over the deterministic tools) -----------------------
class LazarusReq(BaseModel):
    objective: str = Field(min_length=3, max_length=2000)
    mode: str = Field("quick", pattern=r"^(quick|deep)$")


class LazarusAnswer(BaseModel):
    answer: str = Field(min_length=1, max_length=2000)


@app.get("/api/lazarus/status")
def lazarus_status():
    return lazarus.status()


@app.post("/api/projects/{pid}/lazarus")
def lazarus_start(pid: str, body: LazarusReq):
    return lazarus.start(_pid(pid), body.objective, body.mode)


@app.get("/api/projects/{pid}/lazarus")
def lazarus_list(pid: str):
    return lazarus.list_investigations(_pid(pid))


@app.get("/api/projects/{pid}/lazarus/{iid}")
def lazarus_get(pid: str, iid: int):
    return lazarus.get(_pid(pid), iid)


@app.post("/api/projects/{pid}/lazarus/{iid}/answer")
def lazarus_answer(pid: str, iid: int, body: LazarusAnswer):
    return lazarus.answer(_pid(pid), iid, body.answer)


@app.post("/api/projects/{pid}/lazarus/{iid}/cancel")
def lazarus_cancel(pid: str, iid: int):
    return lazarus.cancel(_pid(pid), iid)


@app.post("/api/projects/{pid}/lazarus/{iid}/findings/{fid}/challenge")
def lazarus_challenge(pid: str, iid: int, fid: int):
    return lazarus.challenge(_pid(pid), iid, fid)


@app.get("/api/projects/{pid}/lazarus/{iid}/rootcause")
def lazarus_root_cause(pid: str, iid: int):
    return lazarus.root_cause(_pid(pid), iid)


class ContractReq(BaseModel):
    file_id: int
    candidate: str | None = Field(None, max_length=60)


@app.post("/api/projects/{pid}/contracts")
def contract_build(pid: str, body: ContractReq):
    return contracts.build(_pid(pid), body.file_id, body.candidate)


@app.get("/api/projects/{pid}/contracts")
def contract_list(pid: str):
    return contracts.list_contracts(_pid(pid))


@app.get("/api/projects/{pid}/contracts/{aid}/download")
def contract_download(pid: str, aid: int):
    c = contracts.get(_pid(pid), aid)
    if c.pop("_stale"):
        raise HTTPException(409, "contract is stale: the legacy source changed after export; export a new contract")
    return PlainTextResponse(json.dumps(c, indent=1), media_type="application/json",
                             headers={"Content-Disposition": f'attachment; filename="contract-{aid}.json"'})


@app.get("/api/projects/{pid}/lazarus/{iid}/dossier")
def lazarus_dossier(pid: str, iid: int):
    return PlainTextResponse(lazarus.dossier_md(_pid(pid), iid), media_type="text/markdown",
                             headers={"Content-Disposition": f'attachment; filename="lazarus-{iid}.md"'})


if config.FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=config.FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404)
        return FileResponse(config.FRONTEND_DIST / "index.html")
