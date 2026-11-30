"""Worker driver: compiles/runs one program against many stdin cases.

Runs inside an isolated container (no network, read-only root, non-root user).
Reads /job/job.json, writes a JSON result document to stdout.
Kinds: cobol (cobc, one process per case), python (one process per case),
java (javac once, then one warm JVM running the trusted Harness over all cases).
"""
import base64
import json
import os
import resource
import shutil
import subprocess
import sys
import threading
import time

JOB_DIR = "/job"
WORK = "/work"
ENV = {"PATH": "/usr/bin:/bin", "TMPDIR": WORK, "LANG": "C", "HOME": WORK}
JVM = ["-Xmx256m", "-Xss8m", "-XX:+UseSerialGC", "-XX:ActiveProcessorCount=1", "-XX:-UsePerfData",
       "-XX:MaxMetaspaceSize=96m", "-XX:ReservedCodeCacheSize=48m", "-XX:CompressedClassSpaceSize=48m"]


def _limits(cpu_s, mem_mb, nproc=32):
    def apply():
        resource.setrlimit(resource.RLIMIT_CPU, (cpu_s, cpu_s))
        if mem_mb:
            resource.setrlimit(resource.RLIMIT_AS, (mem_mb << 20, mem_mb << 20))
        resource.setrlimit(resource.RLIMIT_FSIZE, (8 << 20, 8 << 20))
        resource.setrlimit(resource.RLIMIT_NPROC, (nproc, nproc))
    return apply


def _drain(stream, cap, box):
    data, total = bytearray(), 0
    while True:
        chunk = stream.read(65536)
        if not chunk:
            break
        total += len(chunk)
        if len(data) < cap:
            data.extend(chunk[: cap - len(data)])
    box.extend([bytes(data), total])


def run(cmd, stdin_bytes, timeout, max_out, cpu_s, mem_mb, nproc=32):
    """Run one child; per-child peak RSS via wait4. Returns the Phase 1 result shape plus max_rss_kb."""
    start = time.monotonic()
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         preexec_fn=_limits(cpu_s, mem_mb, nproc), cwd=WORK, env=ENV)
    out_box, err_box = [], []
    readers = [threading.Thread(target=_drain, args=(p.stdout, max_out, out_box)),
               threading.Thread(target=_drain, args=(p.stderr, 4096, err_box))]
    for t in readers:
        t.start()

    def feed():
        try:
            p.stdin.write(stdin_bytes)
            p.stdin.close()
        except OSError:
            pass
    threading.Thread(target=feed, daemon=True).start()
    timed_out = []
    timer = threading.Timer(timeout, lambda: (timed_out.append(1), p.kill()))
    timer.start()
    _, status, ru = os.wait4(p.pid, 0)
    timer.cancel()
    p.returncode = os.waitstatus_to_exitcode(status)
    for t in readers:
        t.join()
    out, total = out_box
    err = err_box[0]
    return {
        "stdout": out.decode("latin-1"),
        "stderr": err.decode("latin-1"),
        "exit_code": -9 if timed_out else p.returncode,
        "timed_out": bool(timed_out),
        "truncated": total > max_out,
        "duration_ms": round((time.monotonic() - start) * 1000, 2),
        "max_rss_kb": ru.ru_maxrss,
    }


def toolchain(kind):
    cmds = {"cobol": ["cobc", "--version"], "python": ["python3", "--version"],
            "java": ["java", "-version"]}
    try:
        p = subprocess.run(cmds[kind], capture_output=True, timeout=30, env=ENV, cwd=WORK)
        text = (p.stdout or p.stderr).decode("latin-1").strip().splitlines()
        return text[0] if text else "unknown"
    except Exception as e:  # noqa: BLE001
        return f"unknown ({e.__class__.__name__})"


def run_java(job, cases, timeout, max_out):
    cls = job["main_class"]
    case_file = os.path.join(WORK, "cases.bin")
    with open(case_file, "wb") as f:
        for c in cases:
            data = c["stdin"].encode("latin-1", "replace")
            f.write(f"{c['id']}\n{len(data)}\n".encode() + data)
    results, jvms, start = [], [], 0
    while start < len(cases):
        remaining = len(cases) - start
        cmd = ["java", *JVM, "-cp", f"/opt/rp/harness:{WORK}/classes", "Harness", cls, case_file, str(start),
               str(int(timeout * 1000)), str(max_out)]
        r = run(cmd, b"", 20 + remaining * (timeout + 0.5), 64 << 20, 60 + int(remaining * timeout), 0, 256)
        got = 0
        for line in r["stdout"].splitlines():
            parts = line.split("\t")
            if len(parts) != 8 or parts[0] != "RP":
                continue
            results.append({"id": parts[1], "exit_code": int(parts[2]), "timed_out": parts[3] == "true",
                            "truncated": parts[4] == "true", "duration_ms": float(parts[5]),
                            "stdout": base64.b64decode(parts[6]).decode("latin-1"),
                            "stderr": base64.b64decode(parts[7]).decode("latin-1")})
            got += 1
        if got == 0:  # JVM died on this case (System.exit, crash, limit): record it and move on
            results.append({"id": cases[start]["id"], "exit_code": r["exit_code"], "timed_out": r["timed_out"],
                            "truncated": False, "duration_ms": r["duration_ms"], "stdout": "",
                            "stderr": r["stderr"][:4096]})
            got = 1
        jvms.append({"cases": got, "wall_ms": r["duration_ms"], "max_rss_kb": r["max_rss_kb"]})
        start += got
    return results, jvms


def main():
    t0 = time.monotonic()
    with open(os.path.join(JOB_DIR, "job.json"), encoding="utf-8") as f:
        job = json.load(f)
    if job.get("noop"):  # container start/teardown measurement only
        json.dump({"kind": job["kind"], "noop": True, "compile": None, "cases": []}, sys.stdout)
        return
    kind, entry = job["kind"], job["entry"]
    timeout = float(job.get("case_timeout", 2))
    max_out = int(job.get("max_output", 65536))
    cpu_s, mem_mb = int(job.get("cpu_seconds", 2)), int(job.get("memory_mb", 128))
    src = os.path.join(WORK, os.path.basename(entry))
    shutil.copyfile(os.path.join(JOB_DIR, os.path.basename(entry)), src)
    result = {"kind": kind, "compile": None, "cases": [], "toolchain": toolchain(kind)}
    if kind == "cobol":
        exe = os.path.join(WORK, "prog")
        comp = run(["cobc", "-x", "-o", exe, src], b"", 60, max_out, 60, 512)
        result["compile"] = comp
        if comp["exit_code"] != 0:
            result["driver_elapsed_ms"] = round((time.monotonic() - t0) * 1000, 2)
            json.dump(result, sys.stdout)
            return
        cmd = [exe]
    elif kind == "python":
        cmd = ["python3", "-I", "-S", src]
    elif kind == "java":
        os.makedirs(os.path.join(WORK, "classes"), exist_ok=True)
        comp = run(["javac", "-J-Xmx256m", "-J-XX:+UseSerialGC", "-J-XX:ActiveProcessorCount=1", "-encoding", "UTF-8",
                    "-nowarn", "-d", os.path.join(WORK, "classes"), src], b"", 120, max_out, 120, 0, 256)
        result["compile"] = comp
        if comp["exit_code"] == 0 and job["cases"]:
            result["cases"], result["jvm"] = run_java(job, job["cases"], timeout, max_out)
        result["driver_elapsed_ms"] = round((time.monotonic() - t0) * 1000, 2)
        json.dump(result, sys.stdout)
        return
    else:
        raise SystemExit("unknown kind")
    for case in job["cases"]:
        r = run(cmd, case["stdin"].encode(), timeout, max_out, cpu_s, mem_mb)
        r["id"] = case["id"]
        result["cases"].append(r)
    result["driver_elapsed_ms"] = round((time.monotonic() - t0) * 1000, 2)
    json.dump(result, sys.stdout)


if __name__ == "__main__":
    main()
