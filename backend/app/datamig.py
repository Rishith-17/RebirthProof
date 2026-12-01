"""Database Resurrection: CSV and SQLite dataset migration with exact reconciliation.

Scope: delimited CSV (UTF-8) and SQLite 3 files only. Not arbitrary legacy databases (no VSAM, IMS, DB2 dumps, EBCDIC).
Uploaded SQLite files are untrusted: header check, size limit, read-only immutable URI, extension loading disabled,
trusted_schema=OFF, query_only, and an authorizer that permits only reads of real tables (no views/triggers/functions
beyond count). Originals are stored once, hashed and made read-only; every use re-verifies the hash. Migration writes
a NEW SQLite file inside a single transaction; any unexpected error or a reject ratio above the limit rolls back and
discards it. Money columns are compared with exact Decimal arithmetic."""
from __future__ import annotations

import csv
import io
import json
import os
import re
import sqlite3
import stat
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from . import config, db, history, service

MAX_DATASET_BYTES = 20 * 1024 * 1024
TYPE_RE = re.compile(r"^(integer|date|boolean|decimal:\d{1,2}|text:\d{1,5})$")
IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
BOOL_TRUE, BOOL_FALSE = {"y", "yes", "true", "1", "t"}, {"n", "no", "false", "0", "f"}


class DataError(ValueError):
    pass


# ---- dataset storage --------------------------------------------------------------------------------
def _dir(pid):
    d = service.project_dir(pid) / "datasets"
    d.mkdir(parents=True, exist_ok=True)
    return d


def register(pid: str, name: str, data: bytes, synthetic: bool = False) -> dict:
    service.get_project(pid)
    if len(data) > MAX_DATASET_BYTES:
        raise DataError(f"dataset exceeds {MAX_DATASET_BYTES} bytes")
    base = re.sub(r"[^A-Za-z0-9._-]", "_", Path(name).name)[:100] or "dataset"
    if data.startswith(b"SQLite format 3\x00"):
        kind = "sqlite"
    elif base.lower().endswith(".csv"):
        if b"\x00" in data:
            raise DataError("CSV contains NUL bytes")
        try:
            data.decode("utf-8")
        except UnicodeDecodeError as e:
            raise DataError("CSV must be UTF-8") from e
        kind = "csv"
    else:
        raise DataError("only .csv (UTF-8) and SQLite 3 files are supported")
    sha = service.sha(data.decode("latin-1"))
    hit = db.q1("SELECT * FROM datasets WHERE project_id = ? AND sha256 = ? AND name = ?", (pid, sha, base))
    if hit:
        return hit
    with db.tx() as c:
        did = c.execute("INSERT INTO datasets (project_id, name, kind, sha256, size, path, synthetic, created_at) VALUES "
                        "(?,?,?,?,?,?,?,?)", (pid, base, kind, sha, len(data), "", int(synthetic), db.now())).lastrowid
    path = _dir(pid) / f"{did}-{base}"
    path.write_bytes(data)
    os.chmod(path, stat.S_IREAD)  # originals are preserved read-only
    with db.tx() as c:
        c.execute("UPDATE datasets SET path = ? WHERE id = ?", (str(path), did))
    history.audit(pid, "dataset.registered", f"dataset:{did}", "system", {"name": base, "sha256": sha, "kind": kind})
    return get(pid, did)


def get(pid: str, did: int) -> dict:
    d = db.q1("SELECT * FROM datasets WHERE id = ? AND project_id = ?", (did, pid))
    if not d:
        raise service.NotFound("dataset not found")
    return d


def list_datasets(pid: str) -> list[dict]:
    return db.q("SELECT id, name, kind, sha256, size, synthetic, created_at FROM datasets WHERE project_id = ? ORDER BY id",
                (pid,))


def _read_verified(d: dict) -> bytes:
    data = Path(d["path"]).read_bytes()
    if service.sha(data.decode("latin-1")) != d["sha256"]:
        raise DataError(f"dataset {d['id']} no longer matches its recorded hash (original modified?)")
    return data


# ---- untrusted SQLite ----------------------------------------------------------------------------------------
def _safe_sqlite(path: str) -> tuple[sqlite3.Connection, set[str]]:
    uri = Path(path).resolve().as_uri().replace("file://", "file:", 1) + "?mode=ro&immutable=1"
    conn = sqlite3.connect(uri, uri=True)
    if hasattr(conn, "enable_load_extension"):
        conn.enable_load_extension(False)
    conn.execute("PRAGMA trusted_schema = OFF")
    conn.execute("PRAGMA query_only = ON")
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")}
    allowed_fn = {"count"}

    def auth(action, a1, a2, dbname, trigger):
        if trigger is not None:
            return sqlite3.SQLITE_DENY  # never run schema-defined triggers/views
        if action == sqlite3.SQLITE_SELECT:
            return sqlite3.SQLITE_OK
        if action == sqlite3.SQLITE_READ:
            return sqlite3.SQLITE_OK if a1 in tables or a1 == "sqlite_master" else sqlite3.SQLITE_DENY
        if action == sqlite3.SQLITE_FUNCTION:
            return sqlite3.SQLITE_OK if (a2 or "").lower() in allowed_fn else sqlite3.SQLITE_DENY
        if action == sqlite3.SQLITE_PRAGMA and a1 == "table_info":
            return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY
    conn.set_authorizer(auth)
    return conn, tables


def _q(name: str) -> str:
    if not IDENT.match(name):
        raise DataError(f"unsupported identifier {name!r}")
    return f'"{name}"'


def load_rows(pid: str, did: int, table: str | None = None) -> tuple[list[str], list[dict], list[str]]:
    """Returns (columns, rows as {col: str|None}, warnings). Values stay text so conversion is explicit."""
    d = get(pid, did)
    data = _read_verified(d)
    warnings = []
    if d["kind"] == "csv":
        text = data.decode("utf-8-sig")
        rdr = csv.reader(io.StringIO(text))
        header = next(rdr, None)
        if not header:
            raise DataError("CSV has no header row")
        rows = []
        for n, r in enumerate(rdr, 2):
            if len(r) != len(header):
                warnings.append(f"line {n}: {len(r)} fields, expected {len(header)}")
                r = (r + [""] * len(header))[:len(header)]
            rows.append({h: (v if v != "" else None) for h, v in zip(header, r)})
        return header, rows, warnings
    conn, tables = _safe_sqlite(d["path"])
    try:
        if table is None or table not in tables:
            raise DataError(f"table must be one of {sorted(tables)}")
        cols = [r[1] for r in conn.execute(f"PRAGMA table_info({_q(table)})")]
        types = {r[1]: (r[2] or "").upper() for r in conn.execute(f"PRAGMA table_info({_q(table)})")}
        rows = []
        for r in conn.execute(f"SELECT {', '.join(_q(c) for c in cols)} FROM {_q(table)}"):
            row = {}
            for cname, v in zip(cols, r):
                if isinstance(v, float):
                    warnings.append(f"{cname}: REAL (binary floating point) value {v!r}; exact money reconciliation "
                                    "is not possible for this column")
                row[cname] = None if v is None else str(v)
            rows.append(row)
        if any("REAL" in t or "FLOA" in t or "DOUB" in t for t in types.values()):
            warnings.append("declared floating-point column(s): " + ", ".join(c for c, t in types.items()
                                                                              if "REAL" in t or "FLOA" in t or "DOUB" in t))
        return cols, rows, list(dict.fromkeys(warnings))[:50]
    finally:
        conn.close()


def _infer(values: list[str | None]) -> str:
    vs = [v for v in values if v is not None]
    if not vs:
        return "text:1"
    if all(re.fullmatch(r"-?\d{1,18}", v) for v in vs):
        return "integer"
    if all(re.fullmatch(r"-?\d+\.\d+", v) or re.fullmatch(r"-?\d+", v) for v in vs):
        return f"decimal:{max(len(v.partition('.')[2]) for v in vs)}"
    if all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", v) for v in vs):
        return "date"
    if all(v.lower() in BOOL_TRUE | BOOL_FALSE for v in vs):
        return "boolean"
    return f"text:{max(len(v) for v in vs)}"


def inspect(pid: str, did: int) -> dict:
    d = get(pid, did)
    tables = {}
    if d["kind"] == "sqlite":
        conn, tset = _safe_sqlite(d["path"])
        names = sorted(tset)
        conn.close()
    else:
        names = [None]
    for t in names:
        cols, rows, warns = load_rows(pid, did, t)
        tables[t or "csv"] = {"rows": len(rows), "warnings": warns, "columns": [
            {"name": c, "inferred_type": _infer([r[c] for r in rows]), "nulls": sum(1 for r in rows if r[c] is None),
             "distinct": len({r[c] for r in rows}), "sample": [r[c] for r in rows[:3]]} for c in cols]}
    return {"dataset": {k: d[k] for k in ("id", "name", "kind", "sha256", "size", "synthetic")}, "tables": tables,
            "scope_note": "CSV and SQLite 3 only; inferred types are suggestions and must be confirmed in the mapping"}


# ---- conversion ------------------------------------------------------------------------------------------
def convert(v: str | None, typ: str, required: bool):
    if v is None or v.strip() == "":
        if required:
            raise DataError("missing required value")
        return None
    v = v.strip()
    if typ == "integer":
        if not re.fullmatch(r"-?\d{1,18}", v):
            raise DataError(f"not an integer: {v!r}")
        return int(v)
    if typ.startswith("decimal:"):
        s = int(typ.split(":")[1])
        if not re.fullmatch(r"-?\d+(\.\d+)?", v):
            raise DataError(f"not a decimal: {v!r}")
        d = Decimal(v)
        q = d.quantize(Decimal(1).scaleb(-s))
        if q != d:
            raise DataError(f"{v!r} has more than {s} decimal places (no silent rounding)")
        return format(q, "f")
    if typ == "date":
        try:
            return date.fromisoformat(v).isoformat()
        except ValueError:
            raise DataError(f"invalid date: {v!r}") from None
    if typ == "boolean":
        if v.lower() in BOOL_TRUE:
            return 1
        if v.lower() in BOOL_FALSE:
            return 0
        raise DataError(f"not a boolean: {v!r}")
    n = int(typ.split(":")[1])
    if len(v) > n:
        raise DataError(f"text longer than {n}")
    return v


def validate_mapping(m: dict, columns: list[str]) -> dict:
    if not IDENT.match(m.get("target_table", "")):
        raise DataError("target_table must be a simple identifier")
    cols = m.get("columns") or []
    if not cols:
        raise DataError("mapping needs columns")
    tnames = set()
    for c in cols:
        if c["source"] not in columns:
            raise DataError(f"unknown source column {c['source']!r}")
        if not IDENT.match(c["target"]) or c["target"] in tnames:
            raise DataError(f"bad or duplicate target column {c['target']!r}")
        if not TYPE_RE.match(c["type"]):
            raise DataError(f"unsupported type {c['type']!r}")
        if c.get("money") and not c["type"].startswith("decimal:"):
            raise DataError(f"money column {c['target']} must be decimal (no floats)")
        tnames.add(c["target"])
    pk = m.get("primary_key") or []
    if not pk or not set(pk) <= tnames:
        raise DataError("primary_key must list target columns")
    return m


def _convert_rows(rows, m):
    good, rejected, seen = [], [], {}
    for i, r in enumerate(rows):
        out, errs = {}, []
        for c in m["columns"]:
            try:
                out[c["target"]] = convert(r.get(c["source"]), c["type"], c.get("required", False) or
                                           c["target"] in m["primary_key"])
            except DataError as e:
                errs.append(f"{c['source']}: {e}")
        if not errs:
            key = tuple(out[k] for k in m["primary_key"])
            if key in seen:
                errs.append(f"duplicate primary key {key} (first at source row {seen[key] + 1})")
            else:
                seen[key] = i
        if errs:
            rejected.append({"source_row": i + 1, "errors": errs, "record": r})
        else:
            good.append((i + 1, out))
    return good, rejected


def preview(pid: str, did: int, mapping: dict, table: str | None = None, limit: int = 20) -> dict:
    cols, rows, warns = load_rows(pid, did, table)
    m = validate_mapping(mapping, cols)
    good, rejected = _convert_rows(rows, m)
    return {"source_rows": len(rows), "would_migrate": len(good), "would_reject": len(rejected), "warnings": warns,
            "sample": [r for _, r in good[:limit]], "rejected": rejected[:limit], "dry_run": True}


def execute(pid: str, did: int, mapping: dict, table: str | None = None, max_reject_ratio: float = 0.1,
            fail_after: int | None = None) -> dict:
    """fail_after: test hook to simulate a crash mid-transaction (proves rollback)."""
    d = get(pid, did)
    cols, rows, warns = load_rows(pid, did, table)
    m = validate_mapping({**mapping, "source_table": table}, cols)
    good, rejected = _convert_rows(rows, m)
    msha = service.sha(json.dumps(m, sort_keys=True))
    with db.tx() as c:
        mid = c.execute("INSERT INTO migrations (project_id, dataset_id, mapping, mapping_sha256, status, report, created_at)"
                        " VALUES (?,?,?,?,?,?,?)", (pid, did, db.dumps(m), msha, "running", "{}", db.now())).lastrowid
    out_dir = service.project_dir(pid) / "migrations"
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"{mid}-{m['target_table']}.sqlite"
    report = {"source_dataset": {"id": did, "name": d["name"], "sha256": d["sha256"]}, "source_table": table,
              "source_rows": len(rows), "migrated": 0, "rejected": len(rejected), "rejected_records": rejected[:500],
              "warnings": warns, "mapping_sha256": msha}
    ratio = len(rejected) / max(1, len(rows))
    status = "failed"
    conn = sqlite3.connect(target)
    try:
        if ratio > max_reject_ratio:
            raise DataError(f"reject ratio {ratio:.3f} exceeds limit {max_reject_ratio}; nothing written")
        sqltype = lambda t: "INTEGER" if t in ("integer", "boolean") else "TEXT"  # noqa: E731 (decimals as exact text)
        ddl = ", ".join(f"{_q(c['target'])} {sqltype(c['type'])}" for c in m["columns"])
        conn.execute("BEGIN")
        conn.execute(f"CREATE TABLE {_q(m['target_table'])} ({ddl}, PRIMARY KEY ({', '.join(_q(k) for k in m['primary_key'])}))")
        names = [c["target"] for c in m["columns"]]
        for n, (src_row, rec) in enumerate(good):
            if fail_after is not None and n >= fail_after:
                raise RuntimeError("simulated failure during migration")
            conn.execute(f"INSERT INTO {_q(m['target_table'])} ({', '.join(_q(x) for x in names)}) VALUES "
                         f"({', '.join('?' for _ in names)})", [rec[x] for x in names])
        conn.execute("COMMIT")
        status, report["migrated"] = "succeeded", len(good)
    except Exception as e:  # noqa: BLE001 - recorded and rolled back
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        report["error"] = f"{type(e).__name__}: {e}"
        report["rolled_back"] = True
    finally:
        conn.close()
    tsha = None
    if status == "succeeded":
        tsha = service.sha(target.read_bytes().decode("latin-1"))
    else:
        target.unlink(missing_ok=True)
    with db.tx() as c:
        c.execute("UPDATE migrations SET status = ?, report = ?, target_path = ?, target_sha256 = ? WHERE id = ?",
                  (status, db.dumps(report), str(target) if tsha else None, tsha, mid))
    history.audit(pid, f"migration.{status}", f"migration:{mid}", "system",
                  {"dataset_sha256": d["sha256"], "mapping_sha256": msha, "target_sha256": tsha,
                   "migrated": report["migrated"], "rejected": len(rejected)})
    return {"migration_id": mid, "status": status, **report, "target_sha256": tsha}


def get_migration(pid: str, mid: int) -> dict:
    r = db.q1("SELECT * FROM migrations WHERE id = ? AND project_id = ?", (mid, pid))
    if not r:
        raise service.NotFound("migration not found")
    r["mapping"], r["report"] = json.loads(r["mapping"]), json.loads(r["report"])
    return r


def _target_rows(m: dict, path: str) -> list[dict]:
    conn = sqlite3.connect(Path(path).resolve().as_uri().replace("file://", "file:", 1) + "?mode=ro", uri=True)
    try:
        names = [c["target"] for c in m["columns"]]
        return [dict(zip(names, r)) for r in conn.execute(
            f"SELECT {', '.join(_q(x) for x in names)} FROM {_q(m['target_table'])}")]
    finally:
        conn.close()


def _norm(v, typ):
    if v is None:
        return None
    if typ.startswith("decimal:"):
        return Decimal(str(v))
    if typ in ("integer", "boolean"):
        return int(v)
    return str(v)


def reconcile(pid: str, mid: int, external_dataset_id: int | None = None, external_mapping: dict | None = None) -> dict:
    """Compare every source record (converted with the migration mapping) against the migrated target, by primary key.
    external_*: reconcile against an externally migrated dataset instead (its own column mapping to target names)."""
    mig = get_migration(pid, mid)
    m = mig["mapping"]
    cols, rows, _ = load_rows(pid, mig["dataset_id"], m.get("source_table"))
    good, rejected = _convert_rows(rows, m)
    types = {c["target"]: c["type"] for c in m["columns"]}
    if external_dataset_id is None:
        if mig["status"] != "succeeded":
            raise DataError("migration did not succeed; nothing to reconcile")
        data = Path(mig["target_path"]).read_bytes()
        tsha = service.sha(data.decode("latin-1"))
        target_name = f"migration:{mid}"
        target_rows = _target_rows(m, mig["target_path"])
        tamper = tsha != mig["target_sha256"]
    else:
        ext = get(pid, external_dataset_id)
        ecols, erows, _ = load_rows(pid, external_dataset_id)
        emap = external_mapping or {}
        target_rows = []
        for r in erows:
            rec = {}
            for t, typ in types.items():
                src = emap.get(t, t)
                if src not in ecols:
                    raise DataError(f"external dataset lacks a column for {t} (map it)")
                try:
                    rec[t] = convert(r.get(src), typ, False)
                except DataError:
                    rec[t] = r.get(src)  # unparseable target value: compared as-is, will mismatch
            target_rows.append(rec)
        tsha, target_name, tamper = ext["sha256"], f"dataset:{external_dataset_id}", False
    key = lambda rec: tuple(_norm(rec[k], types[k]) for k in m["primary_key"])  # noqa: E731
    expected = {key(r): (src, r) for src, r in good}
    actual = {}
    dup_target = []
    for r in target_rows:
        k = key(r)
        if k in actual:
            dup_target.append([str(x) for x in k])
        actual[k] = r
    missing = [[str(x) for x in k] for k in expected if k not in actual]
    extra = [[str(x) for x in k] for k in actual if k not in expected]
    mismatches = []
    for k, (src, e) in expected.items():
        a = actual.get(k)
        if a is None:
            continue
        for col, typ in types.items():
            ev, av = _norm(e[col], typ), a[col]
            try:
                av = _norm(av, typ)
            except (InvalidOperation, ValueError):
                pass
            if ev != av:
                mismatches.append({"key": [str(x) for x in k], "source_row": src, "column": col,
                                   "expected": None if ev is None else str(ev), "actual": None if av is None else str(av)})
    money = {}
    for c in m["columns"]:
        if c.get("money"):
            t = c["target"]
            es = sum((Decimal(str(e[t])) for _, e in expected.values() if e[t] is not None), Decimal(0))
            as_ = Decimal(0)
            for r in actual.values():
                try:
                    if r[t] is not None:
                        as_ += Decimal(str(r[t]))
                except InvalidOperation:
                    pass
            money[t] = {"expected_total": format(es, "f"), "actual_total": format(as_, "f"),
                        "difference": format(as_ - es, "f"), "exact": True}
    clean = not (missing or extra or mismatches or dup_target or tamper) and all(
        Decimal(v["difference"]) == 0 for v in money.values())
    report = {"target": target_name, "target_sha256": tsha, "target_modified_since_migration": tamper,
              "counts": {"source_rows": len(rows), "rejected_at_migration": len(rejected), "expected": len(expected),
                         "target_rows": len(target_rows), "matched": len(expected) - len(missing) -
                         len({tuple(x["key"]) for x in mismatches}), "missing_in_target": len(missing),
                         "unexpected_in_target": len(extra), "field_mismatches": len(mismatches),
                         "duplicate_keys_in_target": len(dup_target)},
              "missing": missing[:200], "unexpected": extra[:200], "mismatches": mismatches[:500], "money": money,
              "status": "RECONCILED" if clean else "DISCREPANCIES-FOUND"}
    with db.tx() as c:
        report["reconciliation_id"] = c.execute(
            "INSERT INTO reconciliations (project_id, migration_id, target, target_sha256, status, report, created_at)"
            " VALUES (?,?,?,?,?,?,?)", (pid, mid, target_name, tsha, report["status"], db.dumps(report), db.now())).lastrowid
    history.audit(pid, "reconciliation", f"migration:{mid}", "system",
                  {"status": report["status"], "target": target_name, "counts": report["counts"]})
    return report


def export_csv(pid: str, mid: int, what: str = "migrated") -> tuple[str, str]:
    mig = get_migration(pid, mid)
    buf = io.StringIO()
    w = csv.writer(buf)
    if what == "rejected":
        w.writerow(["source_row", "errors", "record"])
        for r in mig["report"]["rejected_records"]:
            w.writerow([r["source_row"], "; ".join(r["errors"]), json.dumps(r["record"])])
        return f"migration-{mid}-rejected.csv", buf.getvalue()
    if mig["status"] != "succeeded":
        raise DataError("no migrated data")
    names = [c["target"] for c in mig["mapping"]["columns"]]
    w.writerow(names)
    for r in _target_rows(mig["mapping"], mig["target_path"]):
        w.writerow(["" if r[n] is None else r[n] for n in names])
    return f"migration-{mid}-{mig['mapping']['target_table']}.csv", buf.getvalue()


def latest_reconciliation(pid: str) -> dict | None:
    r = db.q1("SELECT * FROM reconciliations WHERE project_id = ? ORDER BY id DESC LIMIT 1", (pid,))
    return r and {**json.loads(r["report"]), "migration_id": r["migration_id"], "created_at": r["created_at"]}


DEMO_MAPPING = {"target_table": "accounts", "primary_key": ["account_id"], "columns": [
    {"source": "ACCT_NO", "target": "account_id", "type": "integer", "required": True},
    {"source": "CUST_NAME", "target": "name", "type": "text:60", "required": True},
    {"source": "REGION", "target": "region", "type": "text:10", "required": True},
    {"source": "BALANCE", "target": "balance", "type": "decimal:2", "required": True, "money": True},
    {"source": "OPENED", "target": "opened_on", "type": "date", "required": True},
    {"source": "ACTIVE", "target": "is_active", "type": "boolean", "required": True}]}


def load_demo(pid: str) -> list[dict]:
    out = []
    for p in sorted((config.SAMPLES_DIR / "datamig").iterdir()):
        if p.suffix in (".csv", ".sqlite"):
            out.append(register(pid, p.name, p.read_bytes(), synthetic=True))
    for p in sorted((config.SAMPLES_DIR / "history").glob("*.csv")):
        out.append(register(pid, p.name, p.read_bytes(), synthetic=True))
    return out
