"""Tests for the bonus purge of notes deleted more than 30 days ago."""
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.database import SessionLocal, engine
from app.services.note_service import purge_expired_trash
from scripts.purge_trash import main as purge_script
from tests.conftest import AuthHeaders
from tests.test_soft_delete import create_note, ids, row_exists_in_db


def _set_deleted_days_ago(note_id: int, days: int) -> None:
    """Pretend the note was trashed `days` days ago (UTC, like the app)."""
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE notes SET deleted_at = UTC_TIMESTAMP() - INTERVAL :days DAY WHERE id = :id"),
            {"days": days, "id": note_id},
        )


def test_purge_removes_only_notes_trashed_more_than_30_days_ago(
    client: TestClient, user_a: AuthHeaders, user_b: AuthHeaders
) -> None:
    a_old = create_note(client, user_a, "A old trash")
    a_recent = create_note(client, user_a, "A recent trash")
    a_active = create_note(client, user_a, "A active")
    b_old = create_note(client, user_b, "B old trash")
    for note_id, headers in ((a_old, user_a), (a_recent, user_a), (b_old, user_b)):
        client.delete(f"/notes/{note_id}", headers=headers)
    _set_deleted_days_ago(a_old, 31)
    _set_deleted_days_ago(a_recent, 5)
    _set_deleted_days_ago(b_old, 45)

    with SessionLocal() as db:
        removed = purge_expired_trash(db)

    assert removed == 2
    assert not row_exists_in_db(a_old)
    assert not row_exists_in_db(b_old)  # works across all users
    assert ids(client.get("/notes/trash", headers=user_a)) == [a_recent]  # recent trash kept
    assert ids(client.get("/notes", headers=user_a)) == [a_active]  # active notes never purged


def test_purge_script_uses_days_argument(client: TestClient, user_a: AuthHeaders) -> None:
    note_id = create_note(client, user_a)
    client.delete(f"/notes/{note_id}", headers=user_a)
    _set_deleted_days_ago(note_id, 10)

    assert purge_script(["--days", "30"]) == 0  # 10 days old: kept
    assert row_exists_in_db(note_id)

    assert purge_script(["--days", "7"]) == 1  # older than 7 days: purged
    assert not row_exists_in_db(note_id)