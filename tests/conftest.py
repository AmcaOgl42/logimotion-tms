import os
import tempfile
from pathlib import Path

import pytest

_tmp = tempfile.mkdtemp()
os.environ["TMS_DATEN"] = _tmp
os.environ["TMS_DATENBANK"] = f"sqlite:///{Path(_tmp, 'test.db').as_posix()}"

from fastapi.testclient import TestClient  # noqa: E402

from tms.__main__ import datenbank_aktualisieren  # noqa: E402
from tms.db import SessionLocal  # noqa: E402
from tms.main import app  # noqa: E402

datenbank_aktualisieren()

DATEN = Path(__file__).parent / "daten"


@pytest.fixture
def db():
    s = SessionLocal()
    yield s
    s.close()


@pytest.fixture
def client():
    c = TestClient(app)
    c.post("/anmelden", data={"name": "Test"})
    return c


@pytest.fixture
def fahrplan():
    return (DATEN / "fahrplan.xml").read_bytes()
