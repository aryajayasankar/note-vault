from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import ColumnElement, delete, select
from sqlalchemy.orm import Session

from app.models import Note, User
from app.schemas import NoteCreate, NoteUpdate


_IS_ACTIVE: ColumnElement[bool] = Note.deleted_at.is_(None)
_IS_TRASHED: ColumnElement[bool] = Note.deleted_at.is_not(None)


def _owned_by(user: User) -> ColumnElement[bool]:
    """Filter: the note belongs to this user."""
    return Note.user_id == user.id


def _utcnow() -> datetime:
    """Current UTC time without tzinfo (MySQL DATETIME stores no timezone)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _not_found() -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found")


# ---------------------------------------------------------------------------
# Lookups
# ---------------------------------------------------------------------------
def get_owned_note(db: Session, user: User, note_id: int) -> Note:
    """Return an ACTIVE note owned by the user, else 404 (missing, not yours, or trashed)."""
    stmt = select(Note).where(Note.id == note_id, _owned_by(user), _IS_ACTIVE)
    note = db.scalar(stmt)
    if note is None:
        raise _not_found()
    return note


def get_owned_note_any_state(db: Session, user: User, note_id: int) -> Note:
    """Return a note owned by the user whether active OR trashed, else 404.

    Only restore and permanent delete use this: they must be able to find
    trashed notes, which get_owned_note deliberately hides.
    """
    stmt = select(Note).where(Note.id == note_id, _owned_by(user))
    note = db.scalar(stmt)
    if note is None:
        raise _not_found()
    return note


# ---------------------------------------------------------------------------
# Active notes (existing endpoints)
# ---------------------------------------------------------------------------
def list_notes(db: Session, user: User) -> list[Note]:
    stmt = (
        select(Note)
        .where(_owned_by(user), _IS_ACTIVE)
        .order_by(Note.is_pinned.desc(), Note.updated_at.desc())
    )
    return list(db.scalars(stmt))


def create_note(db: Session, user: User, payload: NoteCreate) -> Note:
    note = Note(**payload.model_dump(), user_id=user.id)
    db.add(note)
    db.commit()
    db.refresh(note)
    return note


def update_note(db: Session, user: User, note_id: int, payload: NoteUpdate) -> Note:
    note = get_owned_note(db, user, note_id)  # trashed notes -> 404
    changes = payload.model_dump(exclude_unset=True, exclude_none=True)
    for field, value in changes.items():
        setattr(note, field, value)

    db.commit()
    db.refresh(note)
    return note


def delete_note(db: Session, user: User, note_id: int) -> None:
    """Soft delete: move the note to the trash. The row stays in the database.

    Already-trashed notes are not found by get_owned_note, so they give 404.
    """
    note = get_owned_note(db, user, note_id)
    note.deleted_at = _utcnow()
    db.commit()


# ---------------------------------------------------------------------------
# Trash
# ---------------------------------------------------------------------------
def list_trash(db: Session, user: User) -> list[Note]:
    """The user's trashed notes, most recently deleted first."""
    stmt = (
        select(Note)
        .where(_owned_by(user), _IS_TRASHED)
        .order_by(Note.deleted_at.desc(), Note.id.desc())
    )
    return list(db.scalars(stmt))


def empty_trash(db: Session, user: User) -> None:
    """Permanently delete every trashed note of this user. Active notes are untouched.

    Rows in note_tags are removed by the database's ON DELETE CASCADE.
    """
    db.execute(delete(Note).where(_owned_by(user), _IS_TRASHED))
    db.commit()


def restore_note(db: Session, user: User, note_id: int) -> Note:
    """Move a trashed note back to active. 409 if it is not in the trash."""
    note = get_owned_note_any_state(db, user, note_id)
    if note.deleted_at is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Note is not in the trash")
    note.deleted_at = None
    db.commit()
    db.refresh(note)
    return note


def permanently_delete_note(db: Session, user: User, note_id: int) -> None:
    """Remove a trashed note for good. 409 if the note is still active."""
    note = get_owned_note_any_state(db, user, note_id)
    if note.deleted_at is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Note is still active; move it to the trash first",
        )
    db.delete(note)
    db.commit()


# ---------------------------------------------------------------------------
# Maintenance (bonus): purge old trash for ALL users
# ---------------------------------------------------------------------------
TRASH_RETENTION = timedelta(days=30)


def purge_expired_trash(
    db: Session, older_than: timedelta = TRASH_RETENTION, now: datetime | None = None
) -> int:
    """Permanently delete notes (of every user) that have been in the trash longer
    than `older_than`. Used by scripts/purge_trash.py; not exposed as an endpoint.
    Returns the number of notes removed.
    """
    cutoff = (now or _utcnow()) - older_than
    result = db.execute(delete(Note).where(_IS_TRASHED, Note.deleted_at < cutoff))
    db.commit()
    return result.rowcount