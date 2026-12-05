# Soft Delete for Notes

Deleting a note now moves it to a **trash** instead of removing the row. From the trash a
note can be restored or removed permanently.

## Design decisions

- **`notes.deleted_at`** (`DATETIME`, nullable, indexed, no default). `NULL` = active,
  a UTC timestamp = in the trash. Existing rows get `NULL`, so they stay active.
  Migration: `add deleted_at to notes` (upgrade and downgrade both tested).
- **One place for the filter.** `note_service.py` defines `_IS_ACTIVE`, `_IS_TRASHED`
  and `_owned_by(user)` once; every query is built from them, so no endpoint repeats or
  forgets the `deleted_at` condition.
- **Two lookups.** `get_owned_note()` returns only *active* notes and is used by
  GET / PATCH / DELETE `/notes/{id}`. `get_owned_note_any_state()` also finds trashed
  notes and is used only by restore and permanent delete, which then return 409 if the
  note is in the wrong state.
- **Ownership is part of every query** (`WHERE user_id = me`), so another user's note is
  simply "not found" (404). We never reveal that it exists.
- **Thin routes.** All logic is in `note_service.py`; each route is a single call.
- **Separate trash schema.** `NoteTrashRead` = `NoteRead` + `deleted_at`, used only by
  `GET /notes/trash`, so the existing responses are unchanged.

## Endpoints

| Endpoint | Result |
|---|---|
| `DELETE /notes/{id}` | 204, moves to trash (404 if missing, not yours, already trashed) |
| `GET /notes`, `GET/PATCH /notes/{id}` | Active notes only (deleted → 404) |
| `GET /notes/trash` | My trashed notes, newest deletion first, with `deleted_at` |
| `DELETE /notes/trash` | 204, permanently deletes my trashed notes only |
| `POST /notes/{id}/restore` | 200 + note; 409 if not in trash |
| `DELETE /notes/{id}/permanent` | 204; 409 if still active |

## Leak points found and how they were handled

1. **List, get, update and delete by id**: all go through the shared active filter, so a
   trashed note cannot be listed, read, edited or "deleted again" (404).
2. **Route order**: `/notes/trash` would be captured by `/notes/{note_id}` and fail with
   422 (`"trash"` is not an int). Both `/trash` routes are declared **before** `/{note_id}`.
3. **Relationships**: `User.notes` and `Tag.notes` load notes with their own query and do
   **not** apply the service filter, so they return trashed notes. No endpoint uses them
   today. They are kept (`User.notes` is needed for the delete cascade), and read-only
   `User.active_notes` / `Tag.active_notes` relationships were added whose join includes
   `deleted_at IS NULL`. Any code that displays notes through a relationship should use
   `active_notes`.
4. **Other users' trash**: trash listing, emptying, restore and permanent delete are all
   scoped to the current user; `DELETE /notes/trash` deletes only
   `user_id = me AND deleted_at IS NOT NULL`. Tag links are removed by the
   `note_tags` foreign key's `ON DELETE CASCADE`.

## Running it

    uv run alembic upgrade head          # apply the migration
    uv run pytest -v                     # run the tests

Tests use a **separate MySQL database** set in `.env` as `TEST_DATABASE_URL` (its name
must end in `_test`, e.g. `notes_test`). `tests/conftest.py` points the app at that
database before importing it, migrates it with Alembic and empties the tables before
every test, so development data is never touched.

**Bonus, purge old trash:** `uv run python -m scripts.purge_trash [--days 30]`
permanently deletes notes of all users that were trashed more than 30 days ago
(intended for a daily cron job). Logic: `note_service.purge_expired_trash()`;
tested in `tests/test_purge.py`.