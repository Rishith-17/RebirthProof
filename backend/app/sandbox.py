"""Isolated execution of COBOL / Python programs in a locked-down Docker worker.

Container flags: no network, read-only root, all capabilities dropped, no-new-privileges,
non-root user, memory/CPU/PID limits, tmpfs scratch, job dir mounted read-only, no env vars,
no Docker socket. If Docker is unavailable, only bundled trusted samples may run locally.
"""
from __future__ import annotations

import functools
import json
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

from . import config


class IsolationUnavailable(RuntimeError):
    pass


@functools.lru_cache(maxsize=1)
def _docker_ok() -> bool:
    if not shutil.which("docker"):
        return False
    try:
        r = subprocess.run(["docker", "image", "inspect", config.WORKER_IMAGE], capture_output=True, timeout=20)
        return r.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def isolation_status() -> dict:
    ok = _docker_ok()
    return {"isolated": ok, "image": config.WORKER_IMAGE,
            "mode": "docker-worker" if ok else "trusted-samples-only"}


def docker_args(name: str, job_dir: Path) -> list[str]:
    return [
        "docker", "run", "--rm", "--name", name,
        "--network", "none", "--read-only", "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges", "--user", "65534:65534",
        "--memory", config.CONTAINER_MEMORY, "--memory-swap", config.CONTAINER_MEMORY,
        "--cpus", config.CONTAINER_CPUS, "--pids-limit", str(config.CONTAINER_PIDS), "--ipc", "none",
        "--tmpfs", "/work:rw,exec,nosuid,nodev,size=64m,mode=1777", "--tmpfs", "/tmp:rw,nosuid,nodev,size=16m,mode=1777",
        "-v", f"{job_dir}:/job:ro", config.WORKER_IMAGE,
    ]


def run_batch(kind: str, code: str, cases: list[dict], trusted: bool = False) -> dict:
    """Run `code` (kind 'cobol' or 'python') once per case stdin; returns driver result JSON."""
    if kind not in ("cobol", "python"):
        raise ValueError("kind must be cobol or python")
    if len(cases) > config.MAX_CASES:
        raise ValueError(f"too many cases (max {config.MAX_CASES})")
    entry = "prog.cbl" if kind == "cobol" else "prog.py"
    job = {"kind": kind, "entry": entry, "cases": cases, "case_timeout": config.CASE_TIMEOUT_S,
           "max_output": config.MAX_OUTPUT_BYTES, "cpu_seconds": config.CASE_CPU_S,
           "memory_mb": config.CASE_MEMORY_MB}
    jobs_root = config.DATA_DIR / "jobs"
    jobs_root.mkdir(parents=True, exist_ok=True)
    job_dir = Path(tempfile.mkdtemp(dir=jobs_root))
    try:
        (job_dir / entry).write_text(code.replace("\r\n", "\n"), encoding="utf-8", newline="\n")
        (job_dir / "job.json").write_text(json.dumps(job), encoding="utf-8")
        if _docker_ok():
            res = _run_docker(job_dir, len(cases))
            res["isolation"] = "docker-worker"
        elif trusted:
            res = _run_local_trusted(kind, job_dir / entry, cases)
            res["isolation"] = "local-trusted-sample"
        else:
            raise IsolationUnavailable("isolated worker unavailable; only bundled trusted samples may execute")
        return res
    finally:
        shutil.rmtree(job_dir, ignore_errors=True)


def _run_docker(job_dir: Path, n_cases: int) -> dict:
    name = f"rp-{uuid.uuid4().hex[:12]}"
    timeout = 90 + n_cases * (config.CASE_TIMEOUT_S + 0.5)
    try:
        p = subprocess.run(docker_args(name, job_dir), capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True)
        raise RuntimeError("worker exceeded overall time limit")
    if p.returncode != 0:
        raise RuntimeError(f"worker failed (exit {p.returncode}): {p.stderr[:2000].decode('utf-8', 'replace')}")
    return json.loads(p.stdout.decode("utf-8"))


def _run_local_trusted(kind: str, path: Path, cases: list[dict]) -> dict:
    """Fallback for bundled samples only; still applies timeouts and output caps."""
    result = {"kind": kind, "compile": None, "cases": []}
    if kind == "cobol":
        cobc = shutil.which("cobc")
        if not cobc:
            raise IsolationUnavailable("no isolated worker and no local GnuCOBOL; cannot run COBOL")
        exe = path.with_suffix(".exe" if sys.platform == "win32" else "")
        c = subprocess.run([cobc, "-x", "-o", str(exe), str(path)], capture_output=True, timeout=60)
        result["compile"] = {"exit_code": c.returncode, "stdout": c.stdout.decode("latin-1")[:4096],
                             "stderr": c.stderr.decode("latin-1")[:4096]}
        if c.returncode:
            return result
        cmd = [str(exe)]
    else:
        cmd = [sys.executable, "-I", str(path)]
    for case in cases:
        try:
            p = subprocess.run(cmd, input=case["stdin"].encode(), capture_output=True, timeout=config.CASE_TIMEOUT_S)
            out, err, code, to = p.stdout, p.stderr, p.returncode, False
        except subprocess.TimeoutExpired as e:
            out, err, code, to = e.stdout or b"", e.stderr or b"", -9, True
        result["cases"].append({"id": case["id"], "stdout": out[: config.MAX_OUTPUT_BYTES].decode("latin-1"),
                                "stderr": err[:4096].decode("latin-1"), "exit_code": code, "timed_out": to,
                                "truncated": len(out) > config.MAX_OUTPUT_BYTES})
    return result
