from fastapi import APIRouter, status

from app.core.deps import CurrentUser
from app.database import SessionDep
from app.models import Note
from app.schemas import NoteCreate, NoteRead, NoteTrashRead, NoteUpdate
from app.services import note_service

# BaseURL/notes
router = APIRouter(prefix="/notes", tags=["notes"])

# ROUTE ORDER MATTERS: FastAPI matches routes top to bottom. The fixed "/trash"
# paths must be declared BEFORE "/{note_id}", otherwise "/notes/trash" would be
# captured by "/{note_id}" and fail with 422 trying to parse "trash" as an int.


# C
@router.post("", response_model=NoteRead, status_code=status.HTTP_201_CREATED)
def create_note(payload: NoteCreate, db: SessionDep, user: CurrentUser) -> Note:
    return note_service.create_note(db, user, payload)


# R  GET /notes  (active notes only)
@router.get("", response_model=list[NoteRead])
def list_notes(db: SessionDep, user: CurrentUser) -> list[Note]:
    return note_service.list_notes(db, user)


# ---- Trash (declared before /{note_id}) ----

# GET /notes/trash  (my trashed notes, newest deletion first)
@router.get("/trash", response_model=list[NoteTrashRead])
def list_trash(db: SessionDep, user: CurrentUser) -> list[Note]:
    return note_service.list_trash(db, user)


# DELETE /notes/trash  (empty my trash permanently)
@router.delete("/trash", status_code=status.HTTP_204_NO_CONTENT)
def empty_trash(db: SessionDep, user: CurrentUser) -> None:
    note_service.empty_trash(db, user)


# ---- Single note ----

# R  GET /notes/{id}  (active note only)
@router.get("/{note_id}", response_model=NoteRead)
def get_note(note_id: int, db: SessionDep, user: CurrentUser) -> Note:
    return note_service.get_owned_note(db, user, note_id)


# U  PATCH /notes/{id}  (active note only)
@router.patch("/{note_id}", response_model=NoteRead)
def update_note(note_id: int, payload: NoteUpdate, db: SessionDep, user: CurrentUser) -> Note:
    return note_service.update_note(db, user, note_id, payload)


# D  DELETE /notes/{id}  (soft delete: move to trash)
@router.delete("/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_note(note_id: int, db: SessionDep, user: CurrentUser) -> None:
    note_service.delete_note(db, user, note_id)


# POST /notes/{id}/restore  (trash -> active; 409 if not in trash)
@router.post("/{note_id}/restore", response_model=NoteRead)
def restore_note(note_id: int, db: SessionDep, user: CurrentUser) -> Note:
    return note_service.restore_note(db, user, note_id)


# DELETE /notes/{id}/permanent  (remove for good; 409 if still active)
@router.delete("/{note_id}/permanent", status_code=status.HTTP_204_NO_CONTENT)
def permanently_delete_note(note_id: int, db: SessionDep, user: CurrentUser) -> None:
    note_service.permanently_delete_note(db, user, note_id)