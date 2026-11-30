"""Worker driver: compiles/runs one program against many stdin cases.

Runs inside an isolated container (no network, read-only root, non-root user).
Reads /job/job.json, writes a JSON result document to stdout.
"""
import json
import os
import resource
import shutil
import subprocess
import sys
import time

JOB_DIR = "/job"
WORK = "/work"


def _limits(cpu_s: int, mem_mb: int):
    def apply():
        resource.setrlimit(resource.RLIMIT_CPU, (cpu_s, cpu_s))
        resource.setrlimit(resource.RLIMIT_AS, (mem_mb << 20, mem_mb << 20))
        resource.setrlimit(resource.RLIMIT_FSIZE, (8 << 20, 8 << 20))
        resource.setrlimit(resource.RLIMIT_NPROC, (32, 32))
    return apply


def run(cmd, stdin_text, timeout, max_out, cpu_s, mem_mb):
    start = time.monotonic()
    try:
        p = subprocess.run(
            cmd, input=stdin_text.encode(), capture_output=True, timeout=timeout,
            preexec_fn=_limits(cpu_s, mem_mb), cwd=WORK,
            env={"PATH": "/usr/bin:/bin", "TMPDIR": WORK, "LANG": "C"},
        )
        out, err, code, to = p.stdout, p.stderr, p.returncode, False
    except subprocess.TimeoutExpired as e:
        out, err, code, to = e.stdout or b"", e.stderr or b"", -9, True
    return {
        "stdout": out[:max_out].decode("latin-1"),
        "stderr": err[:4096].decode("latin-1"),
        "exit_code": code,
        "timed_out": to,
        "truncated": len(out) > max_out,
        "duration_ms": round((time.monotonic() - start) * 1000, 2),
    }


def main():
    with open(os.path.join(JOB_DIR, "job.json"), encoding="utf-8") as f:
        job = json.load(f)
    kind, entry = job["kind"], job["entry"]
    timeout = float(job.get("case_timeout", 2))
    max_out = int(job.get("max_output", 65536))
    cpu_s, mem_mb = int(job.get("cpu_seconds", 2)), int(job.get("memory_mb", 128))
    src = os.path.join(WORK, os.path.basename(entry))
    shutil.copyfile(os.path.join(JOB_DIR, os.path.basename(entry)), src)
    result = {"kind": kind, "compile": None, "cases": []}
    if kind == "cobol":
        exe = os.path.join(WORK, "prog")
        comp = run(["cobc", "-x", "-o", exe, src], "", 60, max_out, 60, 512)
        result["compile"] = comp
        if comp["exit_code"] != 0:
            json.dump(result, sys.stdout)
            return
        cmd = [exe]
    elif kind == "python":
        cmd = ["python3", "-I", "-S", src]
    else:
        raise SystemExit("unknown kind")
    for case in job["cases"]:
        r = run(cmd, case["stdin"], timeout, max_out, cpu_s, mem_mb)
        r["id"] = case["id"]
        result["cases"].append(r)
    json.dump(result, sys.stdout)


if __name__ == "__main__":
    main()
