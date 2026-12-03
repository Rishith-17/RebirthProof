"""Live acceptance session against a running server (with RP_LAZARUS_MODEL_ID): clarification + resume and cancellation.

    python scripts/lazarus_session.py http://127.0.0.1:8020
Writes docs/live/session.json. Uses challenge case c1 uploaded as a zip (program + candidate only; no ground truth).
"""
import io
import json
import sys
import time
import urllib.request
import uuid
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
B = sys.argv[1].rstrip("/")


def call(m, p, body=None, raw=None, ctype="application/json"):
    data = raw if raw is not None else (None if body is None else json.dumps(body).encode())
    r = urllib.request.Request(B + p, data=data, method=m, headers={"Content-Type": ctype})
    with urllib.request.urlopen(r, timeout=600) as x:
        return json.loads(x.read())


def upload(case: str) -> str:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for f in sorted((ROOT / "bench" / "challenge" / case).iterdir()):
            z.write(f, f.name)
    b = uuid.uuid4().hex
    body = (f"--{b}\r\nContent-Disposition: form-data; name=\"name\"\r\n\r\nShipping charges (synthetic challenge)\r\n"
            f"--{b}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{case}.zip\"\r\nContent-Type: application/zip\r\n\r\n").encode() + buf.getvalue() + f"\r\n--{b}--\r\n".encode()
    return call("POST", "/api/projects", raw=body, ctype=f"multipart/form-data; boundary={b}")["project_id"]


def wait(pid, iid, until=("completed", "failed", "cancelled", "awaiting-clarification", "budget-exhausted"), timeout=1800):
    t0 = time.time()
    while time.time() - t0 < timeout:
        inv = call("GET", f"/api/projects/{pid}/lazarus/{iid}")
        if inv["status"] in until:
            return inv
        time.sleep(5)
    return inv


out = {}
pid = upload("c1")
call("POST", f"/api/projects/{pid}/analyze")
q = ("The business owner has not confirmed whether the bulk discount should apply to shipments of exactly the threshold weight. "
     "Determine the correct business behaviour before you recommend any repair, then investigate the migration.")
inv = call("POST", f"/api/projects/{pid}/lazarus", {"objective": q, "mode": "quick"})
inv = wait(pid, inv["id"])
out["clarification"] = {"id": inv["id"], "status": inv["status"], "question": inv["question"], "usage": inv["usage"]}
if inv["status"] == "awaiting-clarification":
    res = call("POST", f"/api/projects/{pid}/lazarus/{inv['id']}/answer", {"answer": "Confirmed by the sales owner: the discount applies at exactly the threshold weight, as the COBOL program does."})
    r2 = wait(pid, res["id"])
    out["resumed"] = {"id": r2["id"], "parent": r2["parent_id"], "status": r2["status"], "usage": r2["usage"], "cost_usd": r2["cost_usd"],
                      "findings": [(f["classification"], f["payload"].get("title")) for f in r2["findings"]]}
c = call("POST", f"/api/projects/{pid}/lazarus", {"objective": "Investigate this application for hidden business risks.", "mode": "quick"})
time.sleep(25)
call("POST", f"/api/projects/{pid}/lazarus/{c['id']}/cancel")
c2 = wait(pid, c["id"], timeout=300)
out["cancellation"] = {"id": c2["id"], "status": c2["status"], "job_status": (c2.get("job") or {}).get("status"), "tool_calls_before_cancel": c2["usage"].get("tool_calls")}
out["project_id"] = pid
(ROOT / "docs" / "live" / "session.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
print(json.dumps(out, indent=1))
