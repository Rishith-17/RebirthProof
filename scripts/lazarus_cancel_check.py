"""Live cancellation check against a running server with a model configured. Appends the result to docs/live/session.json."""
import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
B = sys.argv[1].rstrip("/")


def call(m, p, body=None):
    r = urllib.request.Request(B + p, data=None if body is None else json.dumps(body).encode(), method=m, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=300) as x:
        return json.loads(x.read())


pid = call("POST", "/api/demo")["project_id"]
c = call("POST", f"/api/projects/{pid}/lazarus", {"objective": "Investigate this application for hidden business risks.", "mode": "quick"})
time.sleep(30)
t0 = time.time()
call("POST", f"/api/projects/{pid}/lazarus/{c['id']}/cancel")
while True:
    inv = call("GET", f"/api/projects/{pid}/lazarus/{c['id']}")
    if inv["status"] not in ("queued", "running") or time.time() - t0 > 300:
        break
    time.sleep(3)
res = {"id": inv["id"], "status": inv["status"], "job_status": (inv.get("job") or {}).get("status"),
       "tool_calls_before_cancel": inv["usage"].get("tool_calls"), "seconds_to_stop": round(time.time() - t0, 1)}
s = ROOT / "docs" / "live" / "session.json"
j = json.loads(s.read_text(encoding="utf-8"))
j["cancellation_before_fix"] = j.pop("cancellation", None)
j["cancellation_after_fix"] = res
s.write_text(json.dumps(j, indent=1), encoding="utf-8")
print(res)
