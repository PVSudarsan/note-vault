from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.models import Note
from app.schemas import NoteCreate, NoteUpdate
from app.services import note_service


def make_note(db_session, user, title="Test note"):
    return note_service.create_note(
        db_session, user, NoteCreate(title=title, content="content")
    )


def test_delete_hides_note_from_active_endpoints_and_lists_in_trash(db_session, users):
    user_a, _ = users
    note = make_note(db_session, user_a)

    note_service.delete_note(db_session, user_a, note.id)

    assert note_service.list_notes(db_session, user_a) == []
    with pytest.raises(HTTPException) as exc:
        note_service.get_owned_note(db_session, user_a, note.id)
    assert exc.value.status_code == 404

    trashed = note_service.list_trashed_notes(db_session, user_a)
    assert len(trashed) == 1
    assert trashed[0].id == note.id
    assert trashed[0].deleted_at is not None


def test_restore_returns_note_to_active_list(db_session, users):
    user_a, _ = users
    note = make_note(db_session, user_a)
    note_service.delete_note(db_session, user_a, note.id)

    restored = note_service.restore_note(db_session, user_a, note.id)

    assert restored.deleted_at is None
    assert [item.id for item in note_service.list_notes(db_session, user_a)] == [note.id]
    assert note_service.list_trashed_notes(db_session, user_a) == []


def test_restoring_active_note_returns_409(db_session, users):
    user_a, _ = users
    note = make_note(db_session, user_a)

    with pytest.raises(HTTPException) as exc:
        note_service.restore_note(db_session, user_a, note.id)
    assert exc.value.status_code == 409


def test_permanent_delete_active_note_returns_409(db_session, users):
    user_a, _ = users
    note = make_note(db_session, user_a)

    with pytest.raises(HTTPException) as exc:
        note_service.permanently_delete_note(db_session, user_a, note.id)
    assert exc.value.status_code == 409


def test_permanent_delete_trashed_note_removes_database_row(db_session, users):
    user_a, _ = users
    note = make_note(db_session, user_a)
    note_service.delete_note(db_session, user_a, note.id)

    note_service.permanently_delete_note(db_session, user_a, note.id)

    assert db_session.get(Note, note.id) is None
    assert note_service.list_trashed_notes(db_session, user_a) == []


def test_user_cannot_read_restore_or_permanently_delete_other_users_trash(db_session, users):
    user_a, user_b = users
    note = make_note(db_session, user_a)
    note_service.delete_note(db_session, user_a, note.id)

    assert note_service.list_trashed_notes(db_session, user_b) == []
    for operation in (
        lambda: note_service.restore_note(db_session, user_b, note.id),
        lambda: note_service.permanently_delete_note(db_session, user_b, note.id),
    ):
        with pytest.raises(HTTPException) as exc:
            operation()
        assert exc.value.status_code == 404

    assert db_session.get(Note, note.id) is not None


def test_deleting_already_deleted_note_returns_404(db_session, users):
    user_a, _ = users
    note = make_note(db_session, user_a)
    note_service.delete_note(db_session, user_a, note.id)

    with pytest.raises(HTTPException) as exc:
        note_service.delete_note(db_session, user_a, note.id)
    assert exc.value.status_code == 404


def test_normal_update_does_not_update_trashed_note(db_session, users):
    user_a, _ = users
    note = make_note(db_session, user_a)
    note_service.delete_note(db_session, user_a, note.id)

    with pytest.raises(HTTPException) as exc:
        note_service.update_note(
            db_session, user_a, note.id, NoteUpdate(title="Changed")
        )
    assert exc.value.status_code == 404


def test_empty_trash_keeps_active_notes_and_only_deletes_owners_trash(db_session, users):
    user_a, user_b = users
    active_note = make_note(db_session, user_a, "Active")
    trashed_note = make_note(db_session, user_a, "Trashed")
    other_user_note = make_note(db_session, user_b, "Other user's trash")

    note_service.delete_note(db_session, user_a, trashed_note.id)
    note_service.delete_note(db_session, user_b, other_user_note.id)

    active_id = active_note.id
    trashed_id = trashed_note.id
    other_user_note_id = other_user_note.id
    note_service.empty_trash(db_session, user_a)

    assert db_session.get(Note, active_id) is not None
    assert db_session.get(Note, trashed_id) is None
    assert db_session.get(Note, other_user_note_id) is not None


def test_trash_is_ordered_newest_deletion_first(db_session, users):
    user_a, _ = users
    first = make_note(db_session, user_a, "First")
    second = make_note(db_session, user_a, "Second")
    first.deleted_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=1)
    second.deleted_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db_session.commit()

    trashed = note_service.list_trashed_notes(db_session, user_a)

    assert [note.id for note in trashed] == [second.id, first.id]