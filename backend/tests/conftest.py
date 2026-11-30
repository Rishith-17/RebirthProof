import io
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config, db, sandbox  # noqa: E402

SAMPLES = config.SAMPLES_DIR / "wholesale"
COBOL_SRC = (SAMPLES / "WHLBILL.cbl").read_text(encoding="utf-8")
FAULTY_SRC = (SAMPLES / "faulty_migration_whlbill.py").read_text(encoding="utf-8")

needs_docker = pytest.mark.skipif(not sandbox.isolation_status()["isolated"],
                                  reason="isolated Docker worker unavailable")
needs_java = pytest.mark.skipif(not sandbox.kind_available("java"), reason="isolated Java worker unavailable")
FAULTY_JAVA_SRC = (SAMPLES / "FaultyMigrationWhlbill.java").read_text(encoding="utf-8")


@pytest.fixture(autouse=True)
def tmp_data(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path / "data")
    db.reset()
    yield tmp_path
    db.reset()


@pytest.fixture
def client():
    from fastapi.testclient import TestClient
    from app.main import app
    return TestClient(app)


def make_zip(entries: dict[str, str | bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return buf.getvalue()


@pytest.fixture
def demo_zip() -> bytes:
    return make_zip({"billing/WHLBILL.cbl": COBOL_SRC, "billing/faulty_migration_whlbill.py": FAULTY_SRC,
                     "billing/README.bin": b"ignored"})
