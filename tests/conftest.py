"""Shared pytest setup for the Notes API.

SAFETY: before ANY app module is imported, DATABASE_URL is replaced with
TEST_DATABASE_URL. The app's engine, its sessions and Alembic are therefore
connected only to the test database (e.g. notes_test) and can never touch
the development data.
"""
import os
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from dotenv import dotenv_values
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parent.parent

# Real environment variables win over values from .env.
_env = {**dotenv_values(ROOT / ".env"), **os.environ}
TEST_DATABASE_URL = _env.get("TEST_DATABASE_URL")

if not TEST_DATABASE_URL:
    raise RuntimeError("TEST_DATABASE_URL is not set. Add it to .env (database name must end in _test).")

TEST_DB_NAME = make_url(TEST_DATABASE_URL).database
if not TEST_DB_NAME or not TEST_DB_NAME.endswith("_test"):
    raise RuntimeError(f"Refusing to run tests: database {TEST_DB_NAME!r} does not end with '_test'.")

# Must happen BEFORE importing anything from app.*
os.environ["DATABASE_URL"] = TEST_DATABASE_URL

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.database import engine  # noqa: E402
from app.main import app  # noqa: E402

AuthHeaders = dict[str, str]
TEST_PASSWORD = "password123"


@pytest.fixture(scope="session", autouse=True)
def _test_database() -> Iterator[None]:
    """Once per test run: create the test DB if missing, then migrate it to head."""
    server_engine = create_engine(make_url(TEST_DATABASE_URL).set(database=""))
    with server_engine.connect() as conn:
        conn.execute(text(f"CREATE DATABASE IF NOT EXISTS `{TEST_DB_NAME}`"))
    server_engine.dispose()

    command.upgrade(Config(str(ROOT / "alembic.ini")), "head")
    yield
    engine.dispose()


@pytest.fixture(autouse=True)
def _clean_tables() -> Iterator[None]:
    """Before every test: empty all tables (children first, because of foreign keys)."""
    with engine.begin() as conn:
        for table in ("note_tags", "notes", "tags", "users"):
            conn.execute(text(f"DELETE FROM {table}"))
    yield


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def register_and_login(client: TestClient) -> Callable[[str], AuthHeaders]:
    """Factory: register a user with the given email, log in, return auth headers."""

    def _register_and_login(email: str) -> AuthHeaders:
        response = client.post(
            "/auth/register",
            json={"email": email, "name": email.split("@")[0], "password": TEST_PASSWORD},
        )
        assert response.status_code == 201, response.text

        response = client.post("/auth/login", data={"username": email, "password": TEST_PASSWORD})
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    return _register_and_login


@pytest.fixture
def user_a(register_and_login: Callable[[str], AuthHeaders]) -> AuthHeaders:
    return register_and_login("user_a@example.com")


@pytest.fixture
def user_b(register_and_login: Callable[[str], AuthHeaders]) -> AuthHeaders:
    return register_and_login("user_b@example.com")