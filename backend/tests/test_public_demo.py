"""Public-demo restrictions (RP_PUBLIC_DEMO=1) are enforced server-side. No Docker needed."""
import pytest
from fastapi.testclient import TestClient

from app import ai, config, db, public
from app.main import app


@pytest.fixture
def pub(monkeypatch):
    monkeypatch.setattr(config, "PUBLIC_DEMO", True)
    monkeypatch.setattr(config, "PUBLIC_SECURE_COOKIE", False)  # TestClient talks plain http
    public._hits.clear()
    yield
    public._hits.clear()


def demo(c: TestClient, path="/api/demo") -> str:
    r = c.post(path)
    assert r.status_code == 200, r.text
    return r.json()["project_id"]


def test_local_mode_is_unrestricted_by_default(client):
    assert client.get("/api/health").json()["public_demo"] is False
    pid = client.post("/api/demo").json()["project_id"]
    assert client.get(f"/api/projects/{pid}").status_code == 200


def test_visitors_are_isolated(pub):
    a, b = TestClient(app), TestClient(app)
    pid = demo(a)
    assert public.COOKIE in a.cookies
    assert [p["id"] for p in a.get("/api/projects").json()] == [pid]
    assert b.get("/api/projects").json() == []
    assert b.get(f"/api/projects/{pid}").status_code == 404
    assert b.post(f"/api/projects/{pid}/convert", json={"file_id": 1, "target": "python"}).status_code == 404
    assert a.get("/api/health").json()["public_demo"] is True


@pytest.mark.parametrize("path", ["repairs", "repairs/1/decision", "policy/correction", "policy/approve", "releases", "releases/approve",
                                  "releases/1/rollback", "gates/waive", "benchmark", "investigate", "ai/explain", "datasets", "policies"])
def test_mutating_and_administrative_endpoints_are_refused(pub, path):
    a = TestClient(app)
    pid = demo(a)
    r = a.post(f"/api/projects/{pid}/{path}", json={})
    assert r.status_code == 403 and "disabled in the public demo" in r.json()["detail"]
    assert a.put(f"/api/projects/{pid}/gates/config", json={}).status_code == 403


def test_uploads_ai_and_unknown_global_writes_are_refused(pub, monkeypatch):
    a = TestClient(app)
    r = a.post("/api/projects", files={"file": ("x.cbl", b"       IDENTIFICATION DIVISION.\n")}, data={"name": "x"})
    assert r.status_code == 403
    assert a.post("/api/ai/smoke").status_code == 403
    assert a.post("/api/demo/security").status_code == 403
    monkeypatch.setattr(config, "BEDROCK_MODEL_ID", "some-model")
    assert ai.enabled() is False  # never a paid model call from the public demo


def test_allowed_trusted_operation_and_hash_allowlist(pub):
    a = TestClient(app)
    pid = demo(a)
    fid = next(f["id"] for f in a.get(f"/api/projects/{pid}").json()["files"] if f["language"] == "cobol")
    assert a.post(f"/api/projects/{pid}/convert", json={"file_id": fid, "target": "python"}).status_code == 200
    with db.tx() as c:  # a project whose bytes no longer match the bundled samples is refused
        c.execute("UPDATE files SET sha256 = ? WHERE project_id = ? AND id = ?", ("0" * 64, pid, fid))
    r = a.post(f"/api/projects/{pid}/convert", json={"file_id": fid, "target": "python"})
    assert r.status_code == 403 and "trusted samples" in r.json()["detail"]


def test_rate_limit_and_project_caps(pub, monkeypatch):
    monkeypatch.setattr(config, "PUBLIC_MAX_PROJECTS_PER_VISITOR", 1)
    a = TestClient(app)
    demo(a)
    assert a.post("/api/demo/payroll").status_code == 429  # per-visitor project cap
    monkeypatch.setattr(config, "PUBLIC_RATE_PER_MIN", 2)
    public._hits.clear()
    b = TestClient(app)
    codes = [b.post("/api/targets/recommend", json={}).status_code for _ in range(3)]
    assert codes[-1] == 429


def test_jobs_are_visitor_scoped(pub):
    a = TestClient(app)
    demo(a)
    assert a.get("/api/jobs/1").status_code == 404
    assert a.post("/api/jobs/1/cancel").status_code == 404


def test_allowlist_matches_crlf_checkouts(pub, monkeypatch, tmp_path):
    """Regression (clean-clone check): Windows checkouts with CRLF samples must still be recognised as trusted."""
    import shutil
    src = tmp_path / "samples"
    for d in ("wholesale", "payroll", "inventory"):
        shutil.copytree(config.SAMPLES_DIR / d, src / d)
        for f in (src / d).iterdir():
            f.write_bytes(f.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    monkeypatch.setattr(config, "SAMPLES_DIR", src)
    monkeypatch.setattr(public, "_allow", None)
    a = TestClient(app)
    pid = demo(a)
    fid = next(f["id"] for f in a.get(f"/api/projects/{pid}").json()["files"] if f["language"] == "cobol")
    assert a.post(f"/api/projects/{pid}/convert", json={"file_id": fid, "target": "python"}).status_code == 200
    monkeypatch.setattr(public, "_allow", None)
