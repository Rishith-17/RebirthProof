"""Upload hardening and execution-isolation behaviour."""
import io
import zipfile

import pytest

from app import config, sandbox
from app.uploads import UploadError, extract_upload, safe_relpath, write_within
from conftest import make_zip, needs_docker


@pytest.mark.parametrize("name", ["../x.cbl", "a/../../x.cbl", "/etc/passwd", "C:\\win\\x.cbl", "a\\..\\..\\x",
                                  "a/b\x00.cbl", "", "con:.cbl"])
def test_bad_paths_rejected(name):
    with pytest.raises(UploadError):
        safe_relpath(name)


def test_good_path_normalised():
    assert safe_relpath("src\\./billing/WHLBILL.cbl") == "src/billing/WHLBILL.cbl"


def test_zip_traversal_rejected():
    with pytest.raises(UploadError, match="traversal"):
        extract_upload("x.zip", make_zip({"../../evil.cbl": "x"}))


def test_zip_symlink_rejected():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        info = zipfile.ZipInfo("link.cbl")
        info.external_attr = (0o120777 << 16)
        zf.writestr(info, "/etc/passwd")
    with pytest.raises(UploadError, match="symbolic"):
        extract_upload("x.zip", buf.getvalue())


def test_zip_bomb_and_size_limits(monkeypatch):
    with pytest.raises(UploadError, match="compression ratio|exceeds"):
        extract_upload("x.zip", make_zip({"big.cbl": "A" * (config.MAX_FILE_BYTES - 10)}))
    monkeypatch.setattr(config, "MAX_FILE_BYTES", 100)
    with pytest.raises(UploadError, match="exceeds"):
        extract_upload("x.cbl", b"A" * 101)


def test_disallowed_types():
    with pytest.raises(UploadError, match="not allowed"):
        extract_upload("x.exe", b"MZ")
    with pytest.raises(UploadError, match="binary"):
        extract_upload("x.cbl", b"\x00\x01")
    files, skipped = extract_upload("x.zip", make_zip({"a.cbl": "ok", "b.so": "x"}))
    assert [f for f, _ in files] == ["a.cbl"] and skipped == ["b.so"]


def test_write_within_stays_inside(tmp_path):
    p = write_within(tmp_path, "a/b.cbl", "x")
    assert p.is_relative_to(tmp_path.resolve())


def test_api_rejects_oversized_upload(client):
    big = b"A" * (config.MAX_UPLOAD_BYTES + 100 * 1024)
    r = client.post("/api/projects", files={"file": ("x.cbl", big)})
    assert r.status_code == 413


def test_api_rejects_traversal_zip(client):
    r = client.post("/api/projects", files={"file": ("x.zip", make_zip({"../evil.py": "print(1)"}))})
    assert r.status_code == 400 and "traversal" in r.json()["detail"]


def test_docker_flags_enforce_isolation(tmp_path):
    args = sandbox.docker_args("n", tmp_path)
    joined = " ".join(args)
    for flag in ("--network none", "--read-only", "--cap-drop ALL", "no-new-privileges", "--user 65534:65534",
                 "--pids-limit", "--memory", "--cpus", ":/job:ro"):
        assert flag in joined
    assert "docker.sock" not in joined and "-e" not in args and "--privileged" not in args


def test_untrusted_code_refused_without_isolation(monkeypatch):
    monkeypatch.setattr(sandbox, "_docker_ok", lambda: False)
    with pytest.raises(sandbox.IsolationUnavailable):
        sandbox.run_batch("python", "print(1)", [{"id": "1", "stdin": ""}], trusted=False)


HOSTILE = r'''
import os, socket, sys
data = sys.stdin.read()
if data == "net":
    try:
        socket.create_connection(("1.1.1.1", 53), timeout=2); print("NET-OPEN")
    except OSError as e: print("NET-BLOCKED")
elif data == "env":
    print("ENV=" + ",".join(sorted(k for k in os.environ if "AWS" in k or "TOKEN" in k or "KEY" in k)))
elif data == "write":
    try:
        open("/job/x", "w").write("x"); print("WRITE-OK")
    except OSError: print("WRITE-BLOCKED")
elif data == "sock":
    print("SOCK-PRESENT" if os.path.exists("/var/run/docker.sock") else "SOCK-ABSENT")
elif data == "loop":
    while True: pass
elif data == "spam":
    sys.stdout.write("x" * 10_000_000)
elif data == "mem":
    b = bytearray(1024 * 1024 * 1024); print("MEM-OK")
'''


@needs_docker
def test_worker_blocks_network_env_writes_and_enforces_limits(monkeypatch):
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "should-not-leak")
    cases = [{"id": k, "stdin": k} for k in ("net", "env", "write", "sock", "loop", "spam", "mem")]
    res = {c["id"]: c for c in sandbox.run_batch("python", HOSTILE, cases)["cases"]}
    assert res["net"]["stdout"].strip() == "NET-BLOCKED"
    assert res["env"]["stdout"].strip() == "ENV="
    assert res["write"]["stdout"].strip() == "WRITE-BLOCKED"
    assert res["sock"]["stdout"].strip() == "SOCK-ABSENT"
    assert res["loop"]["timed_out"] or res["loop"]["exit_code"] != 0
    assert res["spam"]["truncated"] and len(res["spam"]["stdout"]) == config.MAX_OUTPUT_BYTES
    assert "MEM-OK" not in res["mem"]["stdout"] and res["mem"]["exit_code"] != 0


def test_java_worker_uses_same_isolation_contract(tmp_path):
    args = sandbox.docker_args("n", tmp_path, sandbox.IMAGES["java"])
    assert args[-1] == config.JAVA_WORKER_IMAGE
    assert args[:-1] == sandbox.docker_args("n", tmp_path)[:-1]  # identical flags for every worker


def test_java_refused_without_isolation(monkeypatch):
    monkeypatch.setattr(sandbox, "_docker_ok", lambda: False)
    with pytest.raises(sandbox.IsolationUnavailable):
        sandbox.run_batch("java", "public class A {}", [{"id": "1", "stdin": ""}], trusted=True, main_class="A")


def test_java_main_class_validated():
    with pytest.raises(ValueError):
        sandbox.run_batch("java", "x", [], main_class="../../etc")
