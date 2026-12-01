"""SQLite persistence (stdlib sqlite3, parameterised queries only)."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from contextlib import contextmanager

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, created_at REAL NOT NULL, trusted INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS files (
  id INTEGER PRIMARY KEY AUTOINCREMENT, project_id TEXT NOT NULL REFERENCES projects(id),
  path TEXT NOT NULL, sha256 TEXT NOT NULL, size INTEGER NOT NULL, language TEXT NOT NULL,
  UNIQUE(project_id, path));
CREATE TABLE IF NOT EXISTS artifacts (
  id INTEGER PRIMARY KEY AUTOINCREMENT, project_id TEXT NOT NULL REFERENCES projects(id),
  file_id INTEGER, kind TEXT NOT NULL, name TEXT NOT NULL, sha256 TEXT NOT NULL,
  content TEXT NOT NULL, meta TEXT NOT NULL DEFAULT '{}', created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS rules (
  project_id TEXT NOT NULL, file_id INTEGER NOT NULL, rule_id TEXT NOT NULL, fingerprint TEXT NOT NULL,
  data TEXT NOT NULL, review_status TEXT NOT NULL DEFAULT 'unreviewed', review_note TEXT NOT NULL DEFAULT '',
  updated_at REAL NOT NULL, PRIMARY KEY(project_id, file_id, rule_id));
CREATE TABLE IF NOT EXISTS runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT, project_id TEXT NOT NULL REFERENCES projects(id),
  kind TEXT NOT NULL, cobol_file_id INTEGER NOT NULL, candidate TEXT NOT NULL, seed INTEGER,
  summary TEXT NOT NULL, result TEXT NOT NULL, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS ai_cache (
  key TEXT PRIMARY KEY, source_sha TEXT NOT NULL, model TEXT NOT NULL, prompt_version TEXT NOT NULL,
  response TEXT NOT NULL, created_at REAL NOT NULL);
"""

_lock = threading.Lock()


def connect() -> sqlite3.Connection:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(config.DATA_DIR / "rebirthproof.db", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    _migrate(conn)
    return conn


MIGRATIONS = {  # Phase 1.5: target-specific verification evidence (additive, backward compatible)
    "runs": {"target": "TEXT", "toolchain": "TEXT", "source_sha256": "TEXT", "candidate_sha256": "TEXT",
             "config_hash": "TEXT"},
}


def _migrate(conn: sqlite3.Connection):
    for table, cols in MIGRATIONS.items():
        have = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
        for col, typ in cols.items():
            if col not in have:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typ}")
    conn.execute("CREATE TABLE IF NOT EXISTS benchmarks (id INTEGER PRIMARY KEY AUTOINCREMENT, project_id TEXT NOT NULL,"
                 " file_id INTEGER NOT NULL, config_hash TEXT NOT NULL, result TEXT NOT NULL, created_at REAL NOT NULL)")
    conn.executescript(PHASE2_SCHEMA)
    conn.executescript(PHASE4_SCHEMA)
    conn.commit()


PHASE4_SCHEMA = """
CREATE TABLE IF NOT EXISTS datasets (
  id INTEGER PRIMARY KEY AUTOINCREMENT, project_id TEXT NOT NULL, name TEXT NOT NULL, kind TEXT NOT NULL,
  sha256 TEXT NOT NULL, size INTEGER NOT NULL, path TEXT NOT NULL, synthetic INTEGER NOT NULL DEFAULT 0,
  created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS migrations (
  id INTEGER PRIMARY KEY AUTOINCREMENT, project_id TEXT NOT NULL, dataset_id INTEGER NOT NULL, mapping TEXT NOT NULL,
  mapping_sha256 TEXT NOT NULL, status TEXT NOT NULL, report TEXT NOT NULL, target_path TEXT, target_sha256 TEXT,
  created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS reconciliations (
  id INTEGER PRIMARY KEY AUTOINCREMENT, project_id TEXT NOT NULL, migration_id INTEGER NOT NULL, target TEXT NOT NULL,
  target_sha256 TEXT NOT NULL, status TEXT NOT NULL, report TEXT NOT NULL, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS replays (
  id INTEGER PRIMARY KEY AUTOINCREMENT, project_id TEXT NOT NULL, file_id INTEGER NOT NULL, candidate TEXT NOT NULL,
  dataset_id INTEGER NOT NULL, domain TEXT NOT NULL, source_sha256 TEXT NOT NULL, candidate_sha256 TEXT NOT NULL,
  dataset_sha256 TEXT NOT NULL, config_hash TEXT NOT NULL, order_sha256 TEXT NOT NULL, summary TEXT NOT NULL,
  result TEXT NOT NULL, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS policy_versions (
  id INTEGER PRIMARY KEY AUTOINCREMENT, project_id TEXT NOT NULL, policy_id TEXT NOT NULL, version INTEGER NOT NULL,
  content TEXT NOT NULL, sha256 TEXT NOT NULL, status TEXT NOT NULL, author TEXT NOT NULL, note TEXT NOT NULL,
  created_at REAL NOT NULL, UNIQUE(project_id, policy_id, version));
CREATE TABLE IF NOT EXISTS gate_configs (
  project_id TEXT PRIMARY KEY, config TEXT NOT NULL, sha256 TEXT NOT NULL, updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS waivers (
  id INTEGER PRIMARY KEY AUTOINCREMENT, project_id TEXT NOT NULL, gate TEXT NOT NULL, candidate_sha256 TEXT NOT NULL,
  evidence_state TEXT NOT NULL, reason TEXT NOT NULL, approver TEXT NOT NULL, role TEXT NOT NULL, expires_at REAL,
  created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS releases (
  id INTEGER PRIMARY KEY AUTOINCREMENT, project_id TEXT NOT NULL, file_id INTEGER NOT NULL, version_id INTEGER NOT NULL,
  candidate TEXT NOT NULL, target TEXT NOT NULL, candidate_sha256 TEXT NOT NULL, manifest TEXT NOT NULL,
  manifest_sha256 TEXT NOT NULL, gates TEXT NOT NULL, kind TEXT NOT NULL, rollback_of INTEGER, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS active_release (
  project_id TEXT NOT NULL, file_id INTEGER NOT NULL, release_id INTEGER NOT NULL, updated_at REAL NOT NULL,
  PRIMARY KEY(project_id, file_id));
CREATE TABLE IF NOT EXISTS versions (
  id INTEGER PRIMARY KEY AUTOINCREMENT, project_id TEXT NOT NULL, file_id INTEGER, kind TEXT NOT NULL, ref TEXT NOT NULL,
  sha256 TEXT NOT NULL, content TEXT NOT NULL, meta TEXT NOT NULL, parent_id INTEGER, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS audit_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT, project_id TEXT NOT NULL, event TEXT NOT NULL, subject TEXT NOT NULL,
  actor TEXT NOT NULL, evidence TEXT NOT NULL, prev_hash TEXT NOT NULL, hash TEXT NOT NULL, created_at REAL NOT NULL);
CREATE TRIGGER IF NOT EXISTS versions_no_update BEFORE UPDATE ON versions BEGIN SELECT RAISE(ABORT, 'versions are immutable'); END;
CREATE TRIGGER IF NOT EXISTS versions_no_delete BEFORE DELETE ON versions BEGIN SELECT RAISE(ABORT, 'versions are immutable'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit_events BEGIN SELECT RAISE(ABORT, 'audit events are append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit_events BEGIN SELECT RAISE(ABORT, 'audit events are append-only'); END;
CREATE TRIGGER IF NOT EXISTS releases_no_update BEFORE UPDATE ON releases BEGIN SELECT RAISE(ABORT, 'releases are immutable'); END;
"""


PHASE2_SCHEMA = """
CREATE TABLE IF NOT EXISTS verifications (
  id INTEGER PRIMARY KEY AUTOINCREMENT, project_id TEXT NOT NULL, file_id INTEGER NOT NULL, candidate TEXT NOT NULL,
  target TEXT NOT NULL, status TEXT NOT NULL, source_sha256 TEXT NOT NULL, candidate_sha256 TEXT NOT NULL,
  config_hash TEXT NOT NULL, cache_key TEXT NOT NULL, result TEXT NOT NULL, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS repairs (
  id INTEGER PRIMARY KEY AUTOINCREMENT, project_id TEXT NOT NULL, file_id INTEGER NOT NULL, base_candidate TEXT NOT NULL,
  base_sha256 TEXT NOT NULL, target TEXT NOT NULL, attempt INTEGER NOT NULL, method TEXT NOT NULL, patch TEXT NOT NULL,
  code TEXT NOT NULL, code_sha256 TEXT NOT NULL, status TEXT NOT NULL, evidence TEXT NOT NULL, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS approvals (
  id INTEGER PRIMARY KEY AUTOINCREMENT, project_id TEXT NOT NULL, subject TEXT NOT NULL, subject_sha256 TEXT NOT NULL,
  decision TEXT NOT NULL, approver TEXT NOT NULL, role TEXT NOT NULL, note TEXT NOT NULL, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS accepted_candidates (
  project_id TEXT NOT NULL, file_id INTEGER NOT NULL, target TEXT NOT NULL, candidate TEXT NOT NULL,
  candidate_sha256 TEXT NOT NULL, approval_id INTEGER NOT NULL, created_at REAL NOT NULL,
  PRIMARY KEY(project_id, file_id, target));
CREATE TABLE IF NOT EXISTS policy_runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT, project_id TEXT NOT NULL, file_id INTEGER NOT NULL, policy_sha256 TEXT NOT NULL,
  result TEXT NOT NULL, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS mutation_runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT, project_id TEXT NOT NULL, file_id INTEGER NOT NULL, candidate TEXT NOT NULL,
  candidate_sha256 TEXT NOT NULL, result TEXT NOT NULL, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS mutation_cache (key TEXT PRIMARY KEY, result TEXT NOT NULL, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS passports (
  id INTEGER PRIMARY KEY AUTOINCREMENT, project_id TEXT NOT NULL, file_id INTEGER NOT NULL, candidate TEXT NOT NULL,
  content_sha256 TEXT NOT NULL, passport TEXT NOT NULL, report TEXT NOT NULL, created_at REAL NOT NULL);
"""


_conn: sqlite3.Connection | None = None


def conn() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        _conn = connect()
    return _conn


def reset():
    """Used by tests after changing DATA_DIR."""
    global _conn
    if _conn is not None:
        _conn.close()
    _conn = None


@contextmanager
def tx():
    with _lock:
        c = conn()
        try:
            yield c
            c.commit()
        except Exception:
            c.rollback()
            raise


def q(sql: str, args: tuple = ()) -> list[dict]:
    with _lock:
        return [dict(r) for r in conn().execute(sql, args).fetchall()]


def q1(sql: str, args: tuple = ()) -> dict | None:
    rows = q(sql, args)
    return rows[0] if rows else None


def now() -> float:
    return time.time()


def dumps(o) -> str:
    return json.dumps(o, separators=(",", ":"), default=str)
