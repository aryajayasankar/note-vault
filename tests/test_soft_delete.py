"""Tests for the soft-delete (trash) feature of the Notes API."""
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import text

from app.database import engine
from tests.conftest import AuthHeaders


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def create_note(client: TestClient, headers: AuthHeaders, title: str = "My note") -> int:
    response = client.post("/notes", json={"title": title, "content": "text"}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def ids(response: Response) -> list[int]:
    assert response.status_code == 200, response.text
    return [note["id"] for note in response.json()]


def row_exists_in_db(note_id: int) -> bool:
    """Look at the notes table directly, bypassing the API and its filters."""
    with engine.connect() as conn:
        count = conn.execute(
            text("SELECT COUNT(*) FROM notes WHERE id = :id"), {"id": note_id}
        ).scalar_one()
    return count == 1


# ---------------------------------------------------------------------------
# Required by the assignment
# ---------------------------------------------------------------------------
def test_delete_hides_note_from_list_and_get(client: TestClient, user_a: AuthHeaders) -> None:
    note_id = create_note(client, user_a)

    assert client.delete(f"/notes/{note_id}", headers=user_a).status_code == 204

    assert note_id not in ids(client.get("/notes", headers=user_a))
    assert client.get(f"/notes/{note_id}", headers=user_a).status_code == 404
    assert row_exists_in_db(note_id)  # soft delete: the row is still there


def test_deleted_note_appears_in_trash_with_deleted_at(client: TestClient, user_a: AuthHeaders) -> None:
    note_id = create_note(client, user_a)
    client.delete(f"/notes/{note_id}", headers=user_a)

    response = client.get("/notes/trash", headers=user_a)

    assert ids(response) == [note_id]
    assert response.json()[0]["deleted_at"] is not None


def test_restore_brings_note_back(client: TestClient, user_a: AuthHeaders) -> None:
    note_id = create_note(client, user_a)
    client.delete(f"/notes/{note_id}", headers=user_a)

    response = client.post(f"/notes/{note_id}/restore", headers=user_a)

    assert response.status_code == 200
    assert response.json()["id"] == note_id
    assert note_id in ids(client.get("/notes", headers=user_a))
    assert note_id not in ids(client.get("/notes/trash", headers=user_a))
    assert client.get(f"/notes/{note_id}", headers=user_a).status_code == 200


def test_restore_active_note_returns_409(client: TestClient, user_a: AuthHeaders) -> None:
    note_id = create_note(client, user_a)

    assert client.post(f"/notes/{note_id}/restore", headers=user_a).status_code == 409


def test_permanent_delete_active_note_returns_409(client: TestClient, user_a: AuthHeaders) -> None:
    note_id = create_note(client, user_a)

    assert client.delete(f"/notes/{note_id}/permanent", headers=user_a).status_code == 409
    assert note_id in ids(client.get("/notes", headers=user_a))  # untouched


def test_permanent_delete_trashed_note_removes_it_from_trash_and_db(
    client: TestClient, user_a: AuthHeaders
) -> None:
    note_id = create_note(client, user_a)
    client.delete(f"/notes/{note_id}", headers=user_a)

    assert client.delete(f"/notes/{note_id}/permanent", headers=user_a).status_code == 204

    assert note_id not in ids(client.get("/notes/trash", headers=user_a))
    assert not row_exists_in_db(note_id)


def test_other_user_cannot_see_restore_or_permanently_delete_trashed_note(
    client: TestClient, user_a: AuthHeaders, user_b: AuthHeaders
) -> None:
    note_id = create_note(client, user_a)
    client.delete(f"/notes/{note_id}", headers=user_a)

    # B cannot see it
    assert ids(client.get("/notes/trash", headers=user_b)) == []
    assert client.get(f"/notes/{note_id}", headers=user_b).status_code == 404
    # B cannot restore or permanently delete it
    assert client.post(f"/notes/{note_id}/restore", headers=user_b).status_code == 404
    assert client.delete(f"/notes/{note_id}/permanent", headers=user_b).status_code == 404
    # B emptying their own trash does not touch A's trash
    assert client.delete("/notes/trash", headers=user_b).status_code == 204

    # A's note is still safely in A's trash
    assert ids(client.get("/notes/trash", headers=user_a)) == [note_id]


def test_deleting_already_deleted_note_returns_404(client: TestClient, user_a: AuthHeaders) -> None:
    note_id = create_note(client, user_a)
    assert client.delete(f"/notes/{note_id}", headers=user_a).status_code == 204

    assert client.delete(f"/notes/{note_id}", headers=user_a).status_code == 404


# ---------------------------------------------------------------------------
# Extra edge cases
# ---------------------------------------------------------------------------
def test_update_deleted_note_returns_404(client: TestClient, user_a: AuthHeaders) -> None:
    note_id = create_note(client, user_a)
    client.delete(f"/notes/{note_id}", headers=user_a)

    response = client.patch(f"/notes/{note_id}", json={"title": "changed"}, headers=user_a)

    assert response.status_code == 404


def test_trash_is_ordered_newest_deletion_first(client: TestClient, user_a: AuthHeaders) -> None:
    older = create_note(client, user_a, "deleted earlier")
    newer = create_note(client, user_a, "deleted later")
    client.delete(f"/notes/{older}", headers=user_a)
    client.delete(f"/notes/{newer}", headers=user_a)
    # Both deletes can land in the same second, so push one back an hour to make
    # the order deterministic. Use the LOWER id as the newest deletion, so the
    # test fails if the endpoint sorted by id instead of deleted_at.
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE notes SET deleted_at = deleted_at - INTERVAL 1 HOUR WHERE id = :id"),
            {"id": newer},
        )

    assert ids(client.get("/notes/trash", headers=user_a)) == [older, newer]


def test_empty_trash_only_removes_my_trashed_notes(
    client: TestClient, user_a: AuthHeaders, user_b: AuthHeaders
) -> None:
    a_active = create_note(client, user_a, "A active")
    a_trashed = create_note(client, user_a, "A trashed")
    b_trashed = create_note(client, user_b, "B trashed")
    client.delete(f"/notes/{a_trashed}", headers=user_a)
    client.delete(f"/notes/{b_trashed}", headers=user_b)

    assert client.delete("/notes/trash", headers=user_a).status_code == 204

    assert ids(client.get("/notes/trash", headers=user_a)) == []
    assert not row_exists_in_db(a_trashed)
    assert ids(client.get("/notes", headers=user_a)) == [a_active]  # active note untouched
    assert ids(client.get("/notes/trash", headers=user_b)) == [b_trashed]  # other user untouched


def test_other_user_cannot_soft_delete_my_note(
    client: TestClient, user_a: AuthHeaders, user_b: AuthHeaders
) -> None:
    note_id = create_note(client, user_a)

    assert client.delete(f"/notes/{note_id}", headers=user_b).status_code == 404
    assert note_id in ids(client.get("/notes", headers=user_a))


def test_restore_and_permanent_on_missing_note_return_404(client: TestClient, user_a: AuthHeaders) -> None:
    assert client.post("/notes/999999/restore", headers=user_a).status_code == 404
    assert client.delete("/notes/999999/permanent", headers=user_a).status_code == 404


def test_trash_route_is_not_swallowed_by_note_id_route(client: TestClient, user_a: AuthHeaders) -> None:
    response = client.get("/notes/trash", headers=user_a)

    assert response.status_code == 200  # would be 422 if /{note_id} matched first
    assert response.json() == []