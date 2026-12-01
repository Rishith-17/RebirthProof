"""Ask Your Legacy: source-grounded retrieval over parser artifacts and stored verification evidence.

Index: SQLite FTS5 (bm25), rebuilt when any source hash or evidence record changes. Chunks are source
paragraphs/records/candidate files (cited by file + line range + snippet hash) and evidence records (cited by
table + id). Deterministic mode returns ranked, validated citations only. AI mode (optional Bedrock) answers
from the retrieved chunks; uploaded text is passed as untrusted data, secrets are redacted, and every citation
in the model's answer must reference a retrieved chunk or the answer is rejected."""
from __future__ import annotations

import hashlib
import json
import re

from . import db, security, service
from .cobol.lexer import UnsupportedSyntax
from .cobol.parser import parse_program
from .rules import extract_rules

INDEX_VERSION = "1"
STOP = set("""a an the is are was were be of to in on for and or not what which who how why when where does do did
this that these those it its with by from as at can will would should could there their about into than then
show me tell explain list give any all""".split())
SCHEMA = """
CREATE VIRTUAL TABLE IF NOT EXISTS ask_fts USING fts5(chunk_id UNINDEXED, project_id UNINDEXED, text,
  tokenize = 'unicode61 remove_diacritics 2');
CREATE TABLE IF NOT EXISTS ask_chunks (chunk_id TEXT PRIMARY KEY, project_id TEXT NOT NULL, kind TEXT NOT NULL,
  title TEXT NOT NULL, citation TEXT NOT NULL, text TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS ask_index_state (project_id TEXT PRIMARY KEY, state_hash TEXT NOT NULL, built_at REAL NOT NULL);
"""


def _ensure():
    with db.tx() as c:
        c.executescript(SCHEMA)


def _h(t: str) -> str:
    return hashlib.sha256(t.encode("utf-8")).hexdigest()[:16]


def _state(pid: str) -> str:
    parts = [INDEX_VERSION]
    parts += [f"{f['id']}:{f['sha256']}" for f in service.get_project(pid)["files"]]
    for table in ("runs", "verifications", "policy_runs", "mutation_runs", "repairs", "approvals"):
        r = db.q1(f"SELECT COUNT(*) n, MAX(id) m FROM {table} WHERE project_id = ?", (pid,))
        parts.append(f"{table}:{r['n']}:{r['m']}")
    return _h("|".join(parts))


def _src_chunk(pid, f, a, b, title, kind):
    lines = f["text"].splitlines()[a - 1:b]
    text = "\n".join(lines)
    return {"chunk_id": f"{f['id']}:{a}-{b}:{kind}", "kind": kind, "title": title, "text": text,
            "citation": {"type": "source", "file_id": f["id"], "file": f["path"], "start_line": a, "end_line": b,
                         "snippet_sha256": _h(text)}}


def _ev_chunk(table, rid, kind, title, text):
    return {"chunk_id": f"{table}:{rid}", "kind": kind, "title": title, "text": text,
            "citation": {"type": "evidence", "table": table, "id": rid}}


def build_chunks(pid: str) -> list[dict]:
    chunks = []
    for meta in service.get_project(pid)["files"]:
        f = service.file_row(pid, meta["id"])
        n = len(f["text"].splitlines())
        if f["language"] == "cobol":
            try:
                prog = parse_program(f["text"])
            except UnsupportedSyntax as e:
                chunks.append(_src_chunk(pid, f, 1, n, f"{f['path']} (unsupported: {e.message})", "source"))
                continue
            for p in prog.paragraphs:
                chunks.append(_src_chunk(pid, f, p["loc"][0], p["loc"][1], f"paragraph {p['name']}", "paragraph"))
            recs = sorted(prog.records, key=lambda r: r.line)
            first = recs[0].line if recs else (prog.paragraphs[0]["loc"][0] if prog.paragraphs else n + 1)
            if first > 1:  # identification division and header comments (documentation, untrusted)
                chunks.append(_src_chunk(pid, f, 1, first - 1, f"{f['path']} header and comments", "header"))
            for i, r in enumerate(recs):
                end = (recs[i + 1].line - 1) if i + 1 < len(recs) else r.line
                chunks.append(_src_chunk(pid, f, r.line, max(r.line, end), f"data {r.name}", "data"))
            for r in extract_rules(prog, f["text"], f["path"]):
                e = r["evidence"]
                c = _src_chunk(pid, f, e["start_line"], e["end_line"], f"rule {r['rule_id']} ({r['category']})", "rule")
                c["chunk_id"] = f"rule:{f['id']}:{r['rule_id']}"
                c["text"] = (f"{r['rule_id']} {r['category']} {r['kind']} criticality {r['criticality']}\n"
                             f"condition: {r['condition'] or r['formula']}\nmeaning: {r['condition_english'] or ''}\n"
                             f"actions: {'; '.join(r['actions'])}\nfields: {', '.join(r['fields'])}\n" + c["text"])
                chunks.append(c)
        else:
            for a in range(1, n + 1, 40):
                chunks.append(_src_chunk(pid, f, a, min(n, a + 39), f"{f['path']} lines {a}-{min(n, a + 39)}", "source"))
    for r in db.q("SELECT id, kind, candidate, summary FROM runs WHERE project_id = ? ORDER BY id DESC LIMIT 50", (pid,)):
        s = json.loads(r["summary"])
        hl = s.get("headline") or s.get("minimal_counterexample")
        chunks.append(_ev_chunk("runs", r["id"], "verification", f"{r['kind']} run {r['id']} {r['candidate']}",
                                f"{r['kind']} run {r['id']} candidate {r['candidate']} target {s.get('target')} "
                                f"verdict {s.get('verdict')} cases {s.get('cases')} mismatches {s.get('mismatches')} "
                                f"outcomes {json.dumps(s.get('outcomes'))} failure counterexample "
                                f"{json.dumps(hl) if hl else 'none'}"))
    for r in db.q("SELECT id, candidate, target, status, result FROM verifications WHERE project_id = ? ORDER BY id DESC"
                  " LIMIT 20", (pid,)):
        res = json.loads(r["result"])
        ce = res.get("counterexample") or {}
        chunks.append(_ev_chunk("verifications", r["id"], "verification", f"symbolic check {r['id']} {r['candidate']}",
                                f"symbolic Z3 verification {r['id']} candidate {r['candidate']} status {r['status']} "
                                f"counterexample {json.dumps(ce.get('inputs'))} unsupported "
                                f"{json.dumps(res.get('unsupported'))} unreachable "
                                f"{json.dumps(res.get('unreachable_outcomes', {}).get('never_taken'))}"))
    for r in db.q("SELECT id, result FROM policy_runs WHERE project_id = ? ORDER BY id DESC LIMIT 10", (pid,)):
        res = json.loads(r["result"])
        lines = [f"policy {res['policy_id']} legacy defect investigation run {r['id']}"]
        for c in res["candidates"]:
            for x in c["findings"]:
                lines.append(f"{c['candidate']} {x['assertion']} {x['classification'].replace('-', ' ')} "
                             f"({x['classification']}): {x['statement']} original violations "
                             f"{x['original_violations']} candidate violations {x['candidate_violations']}")
        chunks.append(_ev_chunk("policy_runs", r["id"], "policy", f"policy run {r['id']}", "\n".join(lines)))
    for r in db.q("SELECT id, candidate, result FROM mutation_runs WHERE project_id = ? ORDER BY id DESC LIMIT 10", (pid,)):
        s = json.loads(r["result"])["summary"]
        surv = [m["description"] + f" line {m['line']}" for m in json.loads(r["result"])["mutants"] if m["status"] == "survived"]
        chunks.append(_ev_chunk("mutation_runs", r["id"], "mutation", f"mutation run {r['id']}",
                                f"mutation testing run {r['id']} {r['candidate']} counts {json.dumps(s['counts'])} "
                                f"score {s['mutation_score']} surviving mutants {'; '.join(surv) or 'none'}"))
    for r in db.q("SELECT id, base_candidate, target, method, status, patch FROM repairs WHERE project_id = ?", (pid,)):
        chunks.append(_ev_chunk("repairs", r["id"], "history", f"repair {r['id']}",
                                f"migration history repair {r['id']} of {r['base_candidate']} ({r['target']}) method "
                                f"{r['method']} status {r['status']}\n{r['patch'][:1500]}"))
    for r in db.q("SELECT id, subject, decision, approver, role, note FROM approvals WHERE project_id = ?", (pid,)):
        chunks.append(_ev_chunk("approvals", r["id"], "history", f"approval {r['id']}",
                                f"migration history approval {r['id']} {r['decision']} {r['subject']} by {r['role']} "
                                f"{r['approver']}: {r['note']}"))
    for c in chunks:
        c["text"] = security.redact(c["text"])
    return chunks


def ensure_index(pid: str) -> dict:
    _ensure()
    state = _state(pid)
    cur = db.q1("SELECT state_hash FROM ask_index_state WHERE project_id = ?", (pid,))
    if cur and cur["state_hash"] == state:
        return {"rebuilt": False, "state_hash": state}
    chunks = build_chunks(pid)
    with db.tx() as c:
        c.execute("DELETE FROM ask_fts WHERE project_id = ?", (pid,))
        c.execute("DELETE FROM ask_chunks WHERE project_id = ?", (pid,))
        for ch in chunks:
            cid = f"{pid}/{ch['chunk_id']}"
            c.execute("INSERT INTO ask_fts (chunk_id, project_id, text) VALUES (?,?,?)",
                      (cid, pid, ch["title"] + "\n" + ch["text"]))
            c.execute("INSERT OR REPLACE INTO ask_chunks VALUES (?,?,?,?,?,?)",
                      (cid, pid, ch["kind"], ch["title"], json.dumps(ch["citation"]), ch["text"]))
        c.execute("INSERT OR REPLACE INTO ask_index_state VALUES (?,?,?)", (pid, state, db.now()))
    return {"rebuilt": True, "state_hash": state, "chunks": len(chunks)}


INTENTS = {"verification": ("fail", "failure", "mismatch", "counterexample", "verify", "verification", "sat", "unsat",
                            "wrong", "bug", "defect"),
           "policy": ("policy", "inherited", "legacy defect", "violation", "violate", "overtime", "approved"),
           "history": ("history", "repair", "patch", "approved", "approval", "changed", "migration"),
           "mutation": ("mutant", "mutation", "survive", "survived", "survivor")}


def _terms(q: str) -> list[str]:
    toks = re.findall(r"[A-Za-z0-9]+", q.lower())
    return [t for t in toks if t not in STOP and len(t) > 1][:24]


def search(pid: str, question: str, k: int = 8) -> list[dict]:
    if not question.strip() or len(question) > 1000:
        raise ValueError("question must be 1..1000 characters")
    ensure_index(pid)
    terms = _terms(question)
    if not terms:
        return []
    match = " OR ".join(f'"{t}"' for t in terms)
    rows = db.q("SELECT ask_fts.chunk_id cid, bm25(ask_fts) score, c.kind, c.title, c.citation, c.text FROM ask_fts "
                "JOIN ask_chunks c ON c.chunk_id = ask_fts.chunk_id WHERE ask_fts MATCH ? AND ask_fts.project_id = ? "
                "ORDER BY score LIMIT 40", (match, pid))
    ql = question.lower()
    boosts = {kind for kind, words in INTENTS.items() if any(w in ql for w in words)}
    for r in rows:
        r["rank"] = r["score"] - (4.0 if r["kind"] in boosts else 0.0)
    rows.sort(key=lambda r: r["rank"])
    out = []
    for r in rows[:k]:
        out.append({"chunk_id": r["cid"], "kind": r["kind"], "title": r["title"], "citation": json.loads(r["citation"]),
                    "text": r["text"][:1500], "bm25": round(r["score"], 3)})
    return out


def validate_citation(pid: str, c: dict) -> dict:
    if c["type"] == "source":
        try:
            f = service.file_row(pid, c["file_id"])
        except service.NotFound:
            return {"valid": False, "reason": "file no longer exists"}
        lines = f["text"].splitlines()
        if not 1 <= c["start_line"] <= c["end_line"] <= len(lines):
            return {"valid": False, "reason": "line range outside file"}
        snippet = "\n".join(lines[c["start_line"] - 1:c["end_line"]])
        if _h(snippet) != c["snippet_sha256"]:
            return {"valid": False, "reason": "source changed since indexing (stale)"}
        return {"valid": True}
    if c["type"] == "evidence" and c["table"] in ("runs", "verifications", "policy_runs", "mutation_runs", "repairs",
                                                  "approvals"):
        ok = db.q1(f"SELECT id FROM {c['table']} WHERE id = ? AND project_id = ?", (c["id"], pid))
        return {"valid": bool(ok), "reason": None if ok else "evidence record not found"}
    return {"valid": False, "reason": "unknown citation type"}


def ask(pid: str, question: str, mode: str = "deterministic", invoke=None) -> dict:
    hits = search(pid, question)
    for h in hits:
        h["validation"] = validate_citation(pid, h["citation"])
    hits = [h for h in hits if h["validation"]["valid"]]
    base = {"question": question, "mode": mode, "index": ensure_index(pid)["state_hash"],
            "evidence": hits, "grounded": bool(hits)}
    if mode == "deterministic" or not hits:
        base["answer"] = _summary(question, hits)
        base["answer_source"] = "deterministic evidence search (no AI): ranked source and evidence excerpts"
        return base
    from . import ai
    res = ai.answer_from_evidence(question, hits, invoke=invoke)
    base.update(answer=res["answer"], answer_source=f"Bedrock model {res['model']} (AI-generated, cites retrieved "
                f"evidence only; verify before relying on it)", citations=res["citations"], cached=res["cached"])
    return base


def _summary(question: str, hits: list[dict]) -> str:
    if not hits:
        return "No indexed source or evidence matches this question. Nothing is inferred without evidence."
    out = [f"Found {len(hits)} matching excerpt(s). Top matches:"]
    for h in hits[:5]:
        c = h["citation"]
        where = (f"{c['file']}:{c['start_line']}-{c['end_line']}" if c["type"] == "source" else f"{c['table']}#{c['id']}")
        terms = _terms(question)
        lines = [ln.strip() for ln in h["text"].splitlines() if ln.strip()]
        best = max(lines, key=lambda ln: sum(t in ln.lower() for t in terms), default="")
        out.append(f"- [{where}] {h['title']}: {best[:160]}")
    return "\n".join(out)
