"""Security Autopsy: bounded deterministic static analysis of uploaded/generated sources.

* confirmed   : pattern matched with high precision (e.g. AWS key format, private-key block, literal password
                assignment, eval/exec on data, shell=True, Java Runtime.exec, ObjectInputStream, MD5/SHA-1).
* suggestion  : weaker signals that need human review (secret-like field names with literal VALUE, insecure temp
                files, broad exception swallowing, http:// URLs).
Bandit / Semgrep are used only when installed (static, never execute code); their absence is reported.
No CVE or dependency-vulnerability coverage is claimed. All snippets are secret-redacted."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from . import service

SCANNER_VERSION = "1"

SECRET_PATTERNS = [
    ("aws-access-key-id", re.compile(r"\b(AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("private-key-block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----")),
    ("github-token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b")),
    ("slack-token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("generic-bearer", re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/-]{20,}=*")),
]
SECRET_NAME = r"(?:PASS(?:WORD|WD)?|PWD|SECRET|API[-_]?KEY|TOKEN|CREDENTIAL|PRIVATE[-_]?KEY)"
ASSIGN_SECRET = re.compile(rf"(?i)\b([\w-]*{SECRET_NAME}[\w-]*)\b\s*(?:PIC(?:TURE)?\s+\S+\s+)?"
                           rf"(?:=|:|\bVALUE\b(?:\s+IS)?)\s*([\"'])([^\"']{{4,}})\2")

RULES = {
    "python": [
        ("PY-EVAL", "confirmed", "high", re.compile(r"(?<![\w.])(eval|exec)\s*\("), "eval/exec of dynamic code"),
        ("PY-SHELL", "confirmed", "high", re.compile(r"shell\s*=\s*True"), "subprocess with shell=True"),
        ("PY-OS-SYSTEM", "confirmed", "high", re.compile(r"\bos\.(system|popen)\s*\("), "os.system/os.popen command execution"),
        ("PY-PICKLE", "confirmed", "high", re.compile(r"\b(pickle|cPickle|marshal)\.loads?\s*\("), "unsafe deserialisation"),
        ("PY-YAML", "confirmed", "medium", re.compile(r"\byaml\.load\s*\((?![^)]*Loader\s*=\s*yaml\.SafeLoader)"), "yaml.load without SafeLoader"),
        ("PY-HASH", "confirmed", "medium", re.compile(r"\bhashlib\.(md5|sha1)\s*\("), "weak hash algorithm"),
        ("PY-SQL-FMT", "suggestion", "medium", re.compile(r"(?i)\.execute\s*\(\s*f?[\"'].*(select|insert|update|delete).*(\{|%s?\b.*%)"), "SQL built from formatted strings"),
        ("PY-TEMP", "suggestion", "low", re.compile(r"\btempfile\.mktemp\s*\("), "insecure temporary file"),
        ("PY-BARE-EXCEPT", "suggestion", "low", re.compile(r"except\s*:\s*(pass)?\s*$"), "bare except swallows errors"),
    ],
    "java": [
        ("JAVA-EXEC", "confirmed", "high", re.compile(r"Runtime\.getRuntime\(\)\.exec\s*\(|new\s+ProcessBuilder\s*\("), "OS command execution"),
        ("JAVA-DESER", "confirmed", "high", re.compile(r"new\s+ObjectInputStream\s*\(|\.readObject\s*\("), "Java deserialisation"),
        ("JAVA-HASH", "confirmed", "medium", re.compile(r"MessageDigest\.getInstance\s*\(\s*\"(MD5|SHA-?1)\""), "weak hash algorithm"),
        ("JAVA-SQL-CONCAT", "suggestion", "medium", re.compile(r"(?i)(executeQuery|executeUpdate|prepareStatement)\s*\(\s*\".*\"\s*\+"), "SQL built by concatenation"),
        ("JAVA-RANDOM", "suggestion", "low", re.compile(r"new\s+java\.util\.Random\s*\(|new\s+Random\s*\("), "non-cryptographic random"),
        ("JAVA-CATCH-ALL", "suggestion", "low", re.compile(r"catch\s*\(\s*(Throwable|Exception)\s+\w+\s*\)\s*\{\s*\}"), "empty catch block"),
    ],
    "cobol": [
        ("COB-PLAIN-URL", "suggestion", "low", re.compile(r"(?i)\"http://"), "plain-HTTP endpoint literal"),
    ],
    "any": [
        ("ANY-HTTP", "suggestion", "low", re.compile(r"[\"']http://(?!localhost|127\.0\.0\.1)"), "plain-HTTP URL literal"),
    ],
}


def redact(text: str) -> str:
    """Replace secret values with a marker; keeps names and structure for review."""
    if not text:
        return text
    for _, pat in SECRET_PATTERNS:
        text = pat.sub(lambda m: m.group(0)[:4] + "[REDACTED]", text)
    return ASSIGN_SECRET.sub(lambda m: m.group(0).replace(m.group(3), "[REDACTED]"), text)


def _finding(rule, status, severity, path, line, col, desc, snippet, source="rebirthproof"):
    return {"rule": rule, "status": status, "severity": severity, "file": path, "line": line, "col": col,
            "description": desc, "snippet": redact(snippet.strip())[:200], "source": source}


def scan_text(path: str, lang: str, text: str) -> list[dict]:
    out = []
    lines = text.splitlines()
    for n, ln in enumerate(lines, 1):
        code = ln[6:72] if lang == "cobol" and len(ln) > 6 else ln
        if lang == "cobol" and len(ln) > 6 and ln[6] in "*/":
            code = ln[7:]  # comments still scanned for secrets
        for name, pat in SECRET_PATTERNS:
            m = pat.search(code)
            if m:
                out.append(_finding(f"SECRET-{name.upper()}", "confirmed", "critical", path, n, m.start() + 1,
                                    f"hard-coded credential ({name})", ln))
        m = ASSIGN_SECRET.search(code)
        if m and not re.fullmatch(r"(?i)(x+|\*+|changeme|redacted|none|null|spaces?)", m.group(3).strip()):
            out.append(_finding("SECRET-LITERAL", "confirmed", "high", path, n, m.start() + 1,
                                f"secret-like name '{m.group(1)}' assigned a literal value", ln))
        for rule, status, sev, pat, desc in RULES.get(lang, []) + RULES["any"]:
            m = pat.search(code)
            if m and not code.lstrip().startswith(("#", "//")):
                out.append(_finding(rule, status, sev, path, n, m.start() + 1, desc, ln))
    return out


def _bandit(files: list[dict]) -> dict:
    exe = shutil.which("bandit")
    if not exe:
        return {"status": "not-installed", "findings": []}
    with tempfile.TemporaryDirectory() as d:
        for f in files:
            p = Path(d) / Path(f["path"]).name
            p.write_text(f["text"], encoding="utf-8")
        r = subprocess.run([exe, "-q", "-f", "json", "-r", d], capture_output=True, text=True, timeout=120)
        try:
            data = json.loads(r.stdout or "{}")
        except json.JSONDecodeError:
            return {"status": "error", "findings": []}
    out = [_finding(x["test_id"], "confirmed" if x["issue_confidence"] == "HIGH" else "suggestion",
                    x["issue_severity"].lower(), Path(x["filename"]).name, x["line_number"], 1, x["issue_text"],
                    x.get("code", ""), source="bandit") for x in data.get("results", [])]
    return {"status": "ran", "findings": out}


def _semgrep(files: list[dict]) -> dict:
    return {"status": "not-installed" if not shutil.which("semgrep") else "not-run (no offline ruleset configured)",
            "findings": []}


def scan_project(pid: str) -> dict:
    proj = service.get_project(pid)
    files = []
    for f in proj["files"]:
        row = service.file_row(pid, f["id"])
        if row["language"] in ("cobol", "python", "java"):
            files.append(row)
    findings = []
    for f in files:
        findings += scan_text(f["path"], f["language"], f["text"])
    gen = []
    for a in proj["artifacts"]:
        if a["kind"] in ("python", "java"):
            art = service.get_artifact(pid, a["id"])
            gen += [{**x, "file": f"generated:{art['name']}"} for x in scan_text(art["name"], a["kind"], art["content"])]
    bandit = _bandit([f for f in files if f["language"] == "python"])
    findings += bandit["findings"]
    seen, uniq = set(), []
    for x in findings + gen:
        k = (x["rule"], x["file"], x["line"])
        if k not in seen:
            seen.add(k)
            uniq.append(x)
    counts = {"confirmed": sum(1 for x in uniq if x["status"] == "confirmed"),
              "suggestion": sum(1 for x in uniq if x["status"] == "suggestion")}
    report = {"scanner_version": SCANNER_VERSION, "files_scanned": [f["path"] for f in files],
              "generated_artifacts_scanned": len({x["file"] for x in gen}), "findings": uniq, "counts": counts,
              "tools": {"rebirthproof-patterns": "ran", "bandit": bandit["status"], "semgrep": _semgrep(files)["status"]},
              "source_hashes": {f["path"]: f["sha256"] for f in files},
              "coverage_note": "Pattern-based static checks only. No CVE, dependency or data-flow vulnerability "
                               "coverage is claimed. Secrets are redacted in every snippet."}
    service.save_artifact(pid, None, "security", "security.json", json.dumps(report),
                          {"source_hashes": report["source_hashes"], "version": SCANNER_VERSION})
    return report


def latest(pid: str) -> dict | None:
    a = service.latest_artifact(pid, "security")
    return json.loads(a["content"]) if a else None
