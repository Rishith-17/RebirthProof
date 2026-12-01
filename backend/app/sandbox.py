"""Isolated execution of COBOL / Python programs in a locked-down Docker worker.

Container flags: no network, read-only root, all capabilities dropped, no-new-privileges,
non-root user, memory/CPU/PID limits, tmpfs scratch, job dir mounted read-only, no env vars,
no Docker socket. If Docker is unavailable, only bundled trusted samples may run locally.
"""
from __future__ import annotations

import functools
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

from . import config


class IsolationUnavailable(RuntimeError):
    pass


IMAGES = {"cobol": config.WORKER_IMAGE, "python": config.WORKER_IMAGE, "java": config.JAVA_WORKER_IMAGE}


def image_id(image: str) -> str | None:
    """Docker image id (content hash) or None when Docker/image is unavailable.

    Deliberately NOT cached: a rebuilt worker must immediately change evidence config hashes,
    otherwise stale verification results could be reported as fresh (Phase 2 hardening)."""
    if not shutil.which("docker"):
        return None
    try:
        r = subprocess.run(["docker", "image", "inspect", "--format", "{{.Id}}", image], capture_output=True, timeout=20)
        return r.stdout.decode().strip() if r.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def _docker_ok() -> bool:
    return image_id(config.WORKER_IMAGE) is not None


def kind_available(kind: str) -> bool:
    return _docker_ok() and image_id(IMAGES[kind]) is not None


def isolation_status() -> dict:
    ok = _docker_ok()
    return {"isolated": ok, "image": config.WORKER_IMAGE,
            "mode": "docker-worker" if ok else "trusted-samples-only",
            "java_worker": kind_available("java")}


def docker_args(name: str, job_dir: Path, image: str | None = None) -> list[str]:
    return [
        "docker", "run", "--rm", "--name", name,
        "--network", "none", "--read-only", "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges", "--user", "65534:65534",
        "--memory", config.CONTAINER_MEMORY, "--memory-swap", config.CONTAINER_MEMORY,
        "--cpus", config.CONTAINER_CPUS, "--pids-limit", str(config.CONTAINER_PIDS), "--ipc", "none",
        "--tmpfs", "/work:rw,exec,nosuid,nodev,size=64m,mode=1777", "--tmpfs", "/tmp:rw,nosuid,nodev,size=16m,mode=1777",
        "-v", f"{job_dir}:/job:ro", image or config.WORKER_IMAGE,
    ]


def run_batch(kind: str, code: str, cases: list[dict], trusted: bool = False, main_class: str | None = None,
              jvm_mode: str = "per-case") -> dict:
    """Run `code` (kind cobol, python or java) once per case stdin; returns driver result JSON."""
    if kind not in IMAGES:
        raise ValueError("kind must be cobol, python or java")
    if len(cases) > config.MAX_CASES:
        raise ValueError(f"too many cases (max {config.MAX_CASES})")
    if kind == "java" and not (main_class and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}", main_class)):
        raise ValueError("java requires a valid main class name")
    entry = {"cobol": "prog.cbl", "python": "prog.py", "java": f"{main_class}.java"}[kind]
    if jvm_mode not in ("per-case", "shared"):
        raise ValueError("jvm_mode must be per-case or shared")
    job = {"kind": kind, "entry": entry, "main_class": main_class, "cases": cases, "jvm_mode": jvm_mode, "case_timeout": config.CASE_TIMEOUT_S,
           "max_output": config.MAX_OUTPUT_BYTES, "cpu_seconds": config.CASE_CPU_S,
           "memory_mb": config.CASE_MEMORY_MB}
    jobs_root = config.DATA_DIR / "jobs"
    jobs_root.mkdir(parents=True, exist_ok=True)
    job_dir = Path(tempfile.mkdtemp(dir=jobs_root))
    try:
        (job_dir / entry).write_text(code.replace("\r\n", "\n"), encoding="utf-8", newline="\n")
        (job_dir / "job.json").write_text(json.dumps(job), encoding="utf-8")
        if _docker_ok():
            if not kind_available(kind):
                raise IsolationUnavailable(f"isolated {kind} worker image {IMAGES[kind]} is not built")
            if kind == "java" and jvm_mode == "per-case" and len(cases) > config.SHARD_MIN_CASES:
                return _run_sharded(job_dir, job, code, entry, cases)
            t0 = time.perf_counter()
            res = _run_docker(job_dir, len(cases), IMAGES[kind])
            res["host_wall_ms"] = round((time.perf_counter() - t0) * 1000, 2)
            res["isolation"] = "docker-worker"
            res["image_id"] = image_id(IMAGES[kind])
        elif kind == "java":
            raise IsolationUnavailable("Java runs only in the isolated Java worker")
        elif trusted:
            res = _run_local_trusted(kind, job_dir / entry, cases)
            res["isolation"] = "local-trusted-sample"
        else:
            raise IsolationUnavailable("isolated worker unavailable; only bundled trusted samples may execute")
        return res
    finally:
        shutil.rmtree(job_dir, ignore_errors=True)


def run_variants(kind: str, variants: list[dict], cases: list[dict], jvm_mode: str = "per-case") -> dict:
    """Run several disposable programs (id, code, main_class) against the same cases in ONE
    isolated container. Never falls back to the host: variants are always untrusted."""
    if kind not in ("python", "java", "cobol"):
        raise ValueError("bad kind")
    if not kind_available(kind):
        raise IsolationUnavailable(f"isolated {kind} worker unavailable")
    if len(cases) * max(1, len(variants)) > config.MAX_CASES * 20:
        raise ValueError("variant batch too large")
    jobs_root = config.DATA_DIR / "jobs"
    jobs_root.mkdir(parents=True, exist_ok=True)
    job_dir = Path(tempfile.mkdtemp(dir=jobs_root))
    try:
        vs = []
        for i, v in enumerate(variants):
            mc = v.get("main_class")
            if kind == "java" and not (mc and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}", mc)):
                raise ValueError("java variant requires a valid main class")
            name = {"python": "prog.py", "java": f"{mc}.java", "cobol": "prog.cbl"}[kind]
            (job_dir / f"v{i}").mkdir()
            (job_dir / f"v{i}" / name).write_text(v["code"].replace("\r\n", "\n"), encoding="utf-8", newline="\n")
            vs.append({"id": v["id"], "entry": f"v{i}/{name}", "main_class": mc})
        job = {"kind": kind, "variants": vs, "cases": cases, "jvm_mode": jvm_mode, "case_timeout": config.CASE_TIMEOUT_S,
               "max_output": config.MAX_OUTPUT_BYTES, "cpu_seconds": config.CASE_CPU_S,
               "memory_mb": config.CASE_MEMORY_MB}
        (job_dir / "job.json").write_text(json.dumps(job), encoding="utf-8")
        t0 = time.perf_counter()
        res = _run_docker(job_dir, len(cases) * len(variants) + 30 * len(variants), IMAGES[kind])
        res["host_wall_ms"] = round((time.perf_counter() - t0) * 1000, 2)
        res["image_id"] = image_id(IMAGES[kind])
        res["isolation"] = "docker-worker"
        return res
    finally:
        shutil.rmtree(job_dir, ignore_errors=True)


def _run_sharded(job_dir: Path, job: dict, code: str, entry: str, cases: list[dict]) -> dict:
    """Per-case-JVM Java runs split across at most SHARD_CONTAINERS concurrent containers. Every shard
    is a separate container with exactly the same isolation flags; nothing is shared between shards."""
    from concurrent.futures import ThreadPoolExecutor
    n = min(config.SHARD_CONTAINERS, max(1, len(cases) // config.SHARD_MIN_CASES))
    chunks = [cases[i::n] for i in range(n)]
    dirs = []
    for i, chunk in enumerate(chunks):
        d = job_dir / f"shard{i}"
        d.mkdir()
        (d / entry).write_text(code.replace("\r\n", "\n"), encoding="utf-8", newline="\n")
        (d / "job.json").write_text(json.dumps({**job, "cases": chunk}), encoding="utf-8")
        dirs.append(d)
    from .jobs import current
    job = current.get()

    def shard(ic):
        current.set(job)  # propagate job cancellation/registration into the shard thread
        return _run_docker(dirs[ic[0]], len(ic[1]), IMAGES["java"])
    t0 = time.perf_counter()
    with ThreadPoolExecutor(n) as ex:
        parts = list(ex.map(shard, enumerate(chunks)))
    by_id = {c["id"]: c for p in parts for c in p["cases"]}
    res = {**parts[0], "cases": [by_id[c["id"]] for c in cases if c["id"] in by_id],
           "jvm": [j for p in parts for j in p.get("jvm", [])][:64], "shards": n,
           "driver_elapsed_ms": max(p.get("driver_elapsed_ms", 0) for p in parts)}
    if any(p["compile"] and p["compile"]["exit_code"] != 0 for p in parts):
        res["compile"] = next(p["compile"] for p in parts if p["compile"]["exit_code"] != 0)
    res["host_wall_ms"] = round((time.perf_counter() - t0) * 1000, 2)
    res["isolation"] = "docker-worker"
    res["image_id"] = image_id(IMAGES["java"])
    return res


def container_roundtrip_ms(kind: str) -> float:
    """Host wall time of one locked-down `docker run` whose driver exits immediately (no code executed)."""
    if not kind_available(kind):
        raise IsolationUnavailable(f"isolated {kind} worker unavailable")
    jobs_root = config.DATA_DIR / "jobs"
    jobs_root.mkdir(parents=True, exist_ok=True)
    job_dir = Path(tempfile.mkdtemp(dir=jobs_root))
    try:
        (job_dir / "job.json").write_text(json.dumps({"kind": kind, "noop": True}), encoding="utf-8")
        t0 = time.perf_counter()
        _run_docker(job_dir, 0, IMAGES[kind])
        return round((time.perf_counter() - t0) * 1000, 2)
    finally:
        shutil.rmtree(job_dir, ignore_errors=True)


def _run_docker(job_dir: Path, n_cases: int, image: str) -> dict:
    from .jobs import current  # application job context (progress/cancellation), if any
    job = current.get()
    name = f"rp-{uuid.uuid4().hex[:12]}"
    timeout = 90 + n_cases * (config.CASE_TIMEOUT_S + 0.5)
    if job:
        job.register(name)  # raises Cancelled if the job was cancelled; cancel() force-removes registered containers
    try:
        if job is None:
            p = subprocess.run(docker_args(name, job_dir, image), capture_output=True, timeout=timeout)
        else:  # poll so a cancellation that races container creation still removes it
            proc = subprocess.Popen(docker_args(name, job_dir, image), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            deadline = time.monotonic() + timeout
            while True:
                try:
                    out, err = proc.communicate(timeout=0.5)
                    break
                except subprocess.TimeoutExpired:
                    if job.cancel_reason or time.monotonic() > deadline:
                        subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=30)
                        proc.kill()
                        proc.communicate()
                        if job.cancel_reason:
                            job.check()
                        raise subprocess.TimeoutExpired(proc.args, timeout)
            p = subprocess.CompletedProcess(proc.args, proc.returncode, out, err)
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True)
        raise RuntimeError("worker exceeded overall time limit")
    finally:
        if job:
            job.unregister(name)
    if job:
        job.check()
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
