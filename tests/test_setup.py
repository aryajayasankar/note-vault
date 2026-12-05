from fastapi.testclient import TestClient

from app.database import engine
from tests.conftest import AuthHeaders


def test_app_is_connected_to_the_test_database() -> None:
    """Safety net: the app must never point at the development database."""
    assert engine.url.database is not None
    assert engine.url.database.endswith("_test")


def test_existing_crud_still_works(client: TestClient, user_a: AuthHeaders) -> None:
    """Create, list, get and update behave exactly as before the soft-delete change."""
    created = client.post("/notes", json={"title": "Hello", "content": "World"}, headers=user_a)
    assert created.status_code == 201
    note_id = created.json()["id"]
    assert "deleted_at" not in created.json()  # normal responses are unchanged

    listed = client.get("/notes", headers=user_a)
    assert listed.status_code == 200
    assert [n["id"] for n in listed.json()] == [note_id]

    fetched = client.get(f"/notes/{note_id}", headers=user_a)
    assert fetched.status_code == 200

    updated = client.patch(f"/notes/{note_id}", json={"title": "Hello again"}, headers=user_a)
    assert updated.status_code == 200
    assert updated.json()["title"] == "Hello again"