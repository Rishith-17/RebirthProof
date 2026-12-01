"""API Resurrection + Modern UI Generator.

Contracts come from the parsed input layout and DISPLAY outputs (knowledge.io_contract). Invocation validates the
request against the contract, encodes the fixed-width record with the Digital Twin encoder and executes the
original (GnuCOBOL) or a target candidate ONLY through the isolated worker adapters. There is no endpoint that
accepts code or commands from the caller."""
from __future__ import annotations

import html
import json
import re
from decimal import Decimal, InvalidOperation

from . import enterprise, knowledge, sandbox, service, twin

API_VERSION = "1"
ENGINES = ("cobol", "python", "java")


class ContractError(ValueError):
    pass


def _prop(x: dict) -> dict:
    if x["kind"] == "numeric":
        frac = rf"(\.\d{{1,{x['scale']}}})?" if x["scale"] else ""
        return {"type": "string", "pattern": rf"^\d{{1,{x['int_digits']}}}{frac}$",
                "description": f"PIC {x['pic']}: 0..{x['max']}", "x-pic": x["pic"], "example": "1" if not x["scale"] else "1.00"}
    if x["kind"] == "categorical":
        return {"type": "string", "enum": x["values"], "description": f"PIC {x['pic']}", "x-pic": x["pic"]}
    return {"type": "string", "maxLength": x["length"], "pattern": r"^[\x20-\x7e]*$", "description": f"PIC {x['pic']}",
            "x-pic": x["pic"]}


def contract(pid: str, fid: int) -> dict:
    f, prog = service._cobol(pid, fid)
    c = knowledge.io_contract(prog)
    req = {"type": "object", "additionalProperties": False, "required": [x["name"] for x in c["inputs"]],
           "properties": {x["name"]: _prop(x) for x in c["inputs"]}}
    resp = {"type": "object", "properties": {
        "engine": {"type": "string", "enum": list(ENGINES)}, "outputs": {
            "type": "object", "properties": {o["key"]: {"type": "string", "x-pic": o["pic"]} for o in c["outputs"]}},
        "stdout": {"type": "string"}, "exit_code": {"type": "integer"}, "timed_out": {"type": "boolean"},
        "isolation": {"type": "string"}, "candidate_sha256": {"type": "string"}}}
    return {"program_id": prog.program_id, "file_id": fid, "source_sha256": f["sha256"], "request_schema": req,
            "response_schema": resp, "io": c}


def openapi(pid: str, fid: int) -> dict:
    c = contract(pid, fid)
    name = c["program_id"].lower()
    path = f"/api/projects/{pid}/apis/{fid}/invoke"
    return {"openapi": "3.1.0",
            "info": {"title": f"{c['program_id']} business function (RebirthProof)", "version": API_VERSION,
                     "description": "Generated from the parsed COBOL program. Every call executes in an isolated "
                                    f"worker. Source sha256 {c['source_sha256']}."},
            "paths": {path: {"post": {
                "operationId": f"invoke_{name}", "summary": f"Run {c['program_id']} on one input record",
                "parameters": [{"name": "engine", "in": "query", "schema": {"type": "string", "enum": list(ENGINES),
                                                                           "default": "cobol"}}],
                "requestBody": {"required": True, "content": {"application/json": {"schema": c["request_schema"]}}},
                "responses": {"200": {"description": "Program outputs", "content": {"application/json": {
                    "schema": c["response_schema"]}}}, "422": {"description": "Request violates the contract"},
                    "503": {"description": "Isolated worker unavailable"}}}}}}


def validate(req_schema: dict, body: dict) -> dict:
    if not isinstance(body, dict):
        raise ContractError("request body must be an object")
    extra = set(body) - set(req_schema["properties"])
    if extra:
        raise ContractError(f"unknown fields: {sorted(extra)}")
    missing = [k for k in req_schema["required"] if k not in body]
    if missing:
        raise ContractError(f"missing fields: {missing}")
    out = {}
    for k, spec in req_schema["properties"].items():
        v = body[k]
        if not isinstance(v, str):
            raise ContractError(f"{k}: must be a string")
        if "enum" in spec and v not in spec["enum"]:
            raise ContractError(f"{k}: must be one of {spec['enum']}")
        if "maxLength" in spec and len(v) > spec["maxLength"]:
            raise ContractError(f"{k}: longer than {spec['maxLength']}")
        if "pattern" in spec and not re.fullmatch(spec["pattern"], v):
            raise ContractError(f"{k}: does not match {spec['description']}")
        if "enum" not in spec and spec.get("x-pic", "").startswith(("9", "S9")):
            try:
                Decimal(v)
            except InvalidOperation:
                raise ContractError(f"{k}: not a number") from None
        out[k] = v
    return out


def invoke(pid: str, fid: int, body: dict, engine: str = "cobol") -> dict:
    if engine not in ENGINES:
        raise ContractError(f"engine must be one of {ENGINES}")
    c = contract(pid, fid)
    values = validate(c["request_schema"], body)
    f, prog = service._cobol(pid, fid)
    stdin = twin.encode(twin.input_layout(prog), values)
    case = [{"id": "API", "stdin": stdin}]
    trusted = bool(service.get_project(pid)["trusted"])
    if engine == "cobol":
        res = sandbox.run_batch("cobol", f["text"], case, trusted=trusted)
        code_sha = f["sha256"]
    else:
        adapter, code, label = service._candidate(pid, fid, f"generated:{engine}")
        res = adapter.execute(code, case, trusted=trusted, jvm_mode=service.jvm_mode(pid, fid, f"generated:{engine}"))
        code_sha = service.sha(code)
    if res.get("compile") and res["compile"]["exit_code"] != 0:
        raise RuntimeError(f"{engine} compile failed")
    r = res["cases"][0]
    return {"engine": engine, "outputs": twin.parse_kv(r["stdout"]), "stdout": r["stdout"], "exit_code": r["exit_code"],
            "timed_out": r["timed_out"], "isolation": res.get("isolation"), "candidate_sha256": code_sha,
            "request_record": stdin}


def compare(pid: str, fid: int, body: dict, engines=("cobol", "python", "java")) -> dict:
    """Legacy-versus-modern preview: the same validated request through each engine."""
    out = {e: invoke(pid, fid, body, e) for e in engines}
    ref = out["cobol"]
    return {"results": out, "identical": {e: (r["stdout"], r["exit_code"]) == (ref["stdout"], ref["exit_code"])
                                          for e, r in out.items()}}


def generated_ui(pid: str, fid: int) -> dict:
    """Standalone HTML form generated from the contract; it calls the isolated invoke endpoint."""
    def build(f):
        c = contract(pid, fid)
        fields = []
        for name, spec in c["request_schema"]["properties"].items():
            label = html.escape(name)
            if "enum" in spec:
                opts = "".join(f'<option>{html.escape(v)}</option>' for v in spec["enum"])
                fields.append(f'<label>{label} <small>{html.escape(spec["description"])}</small><select name="{label}">{opts}</select></label>')
            else:
                pat = html.escape(spec["pattern"].strip("^$"))
                fields.append(f'<label>{label} <small>{html.escape(spec["description"])}</small>'
                              f'<input name="{label}" required pattern="{pat}" value="{html.escape(spec.get("example", ""))}"></label>')
        outputs = json.dumps([o["key"] for o in c["io"]["outputs"]])
        page = f"""<!doctype html>
<!-- Generated by RebirthProof API Resurrection v{API_VERSION} for {html.escape(c['program_id'])} (source sha256 {c['source_sha256']}). -->
<html><head><meta charset="utf-8"><title>{html.escape(c['program_id'])}</title>
<style>body{{font-family:system-ui;max-width:760px;margin:2rem auto}}label{{display:block;margin:.5rem 0}}input,select{{margin-left:.5rem}}
table{{border-collapse:collapse}}td,th{{border:1px solid #ccc;padding:.2rem .5rem}}.err{{color:#b00}}</style></head>
<body><h1>{html.escape(c['program_id'])}</h1><p>Calls run in RebirthProof's isolated workers. Results are not computed in this page.</p>
<form id="f">{''.join(fields)}<label>Engine <select name="__engine"><option>cobol</option><option>python</option><option>java</option></select></label>
<button>Run</button></form><div id="out"></div>
<script>
const BASE = location.protocol === 'file:' ? 'http://127.0.0.1:8000' : '';
const OUTPUTS = {outputs};
document.getElementById('f').onsubmit = async (e) => {{
  e.preventDefault(); const fd = new FormData(e.target); const engine = fd.get('__engine'); fd.delete('__engine');
  const body = Object.fromEntries(fd.entries());
  const r = await fetch(`${{BASE}}/api/projects/{pid}/apis/{fid}/invoke?engine=${{engine}}`, {{method: 'POST', headers: {{'Content-Type': 'application/json'}}, body: JSON.stringify(body)}});
  const d = await r.json(); const out = document.getElementById('out'); out.textContent = '';
  if (!r.ok) {{ const p = document.createElement('p'); p.className = 'err'; p.textContent = d.detail; out.appendChild(p); return; }}
  const t = document.createElement('table');
  for (const k of Object.keys(d.outputs)) {{ const tr = t.insertRow(); tr.insertCell().textContent = k; tr.insertCell().textContent = d.outputs[k]; }}
  out.appendChild(t);
}};
</script></body></html>
"""
        return f"{c['program_id'].lower()}-form.html", page, {"engines": list(ENGINES)}
    return enterprise.fresh_artifact(pid, fid, "ui:form", API_VERSION, build, with_evidence=False)
