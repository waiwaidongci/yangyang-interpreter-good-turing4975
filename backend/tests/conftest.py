"""Shared fixtures: one scratch database, wiped between tests."""
import os
import sys
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

BASE_URL = os.environ.setdefault("DATABASE_URL", "postgresql://lab@127.0.0.1:55432/lab")
os.environ.setdefault("REDIS_URL", "redis://127.0.0.1:56379/0")
os.environ.setdefault("JWT_SECRET", "0123456789abcdef0123456789abcdef")

import psycopg  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

TEST_DB = f"lab_test_{uuid4().hex[:10]}"
ADMIN = BASE_URL.rsplit("/", 1)[0] + "/postgres"
TEST_URL = BASE_URL.rsplit("/", 1)[0] + f"/{TEST_DB}"
os.environ["DATABASE_URL"] = TEST_URL

from src.app import app  # noqa: E402
from src.database import migrate, pool  # noqa: E402
from src.enums import Role  # noqa: E402
from src.models import users  # noqa: E402
from src.security import password_digest  # noqa: E402

PASSWORD = "Local-interpreter-2026!"


def pytest_configure(config):
    with psycopg.connect(ADMIN, autocommit=True) as conn:
        conn.execute(f"CREATE DATABASE {TEST_DB}")
    pool.open(wait=True)
    migrate()


def pytest_unconfigure(config):
    pool.close()
    with psycopg.connect(ADMIN, autocommit=True) as conn:
        conn.execute(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)")


@pytest.fixture
def client():
    """Every test starts from an empty ledger with the three local accounts."""
    from src.cache import client as redis_client
    redis_client.flushdb()
    with pool.connection() as conn:
        conn.execute("TRUNCATE handoff_slips, language_renames, reviews, runs, "
                     "datasets, audit_events, users RESTART IDENTITY CASCADE")
        conn.execute("ALTER SEQUENCE handoff_ledger_seq RESTART WITH 1")
        for role in Role:
            users.insert(conn, role.value, role.value, password_digest(PASSWORD))
    yield TestClient(app)


def login(client, username):
    token = client.post("/api/auth/login", json={"username": username, "password": PASSWORD}).json()
    return {"Authorization": f"Bearer {token['access_token']}"}
