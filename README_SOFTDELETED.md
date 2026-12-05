# Soft Delete for Notes

## How it works

Notes are not physically removed when a user calls `DELETE /notes/{id}`. The service sets `notes.deleted_at` to the current UTC timestamp instead. A `NULL` value means the note is active; a timestamp means it is in the trash. The Alembic migration adds this nullable column without a default, so existing notes remain active, and adds an index for filtering.

## Endpoints

| Method | Endpoint | Behaviour |
|---|---|---|
| `DELETE` | `/notes/{id}` | Move an active owned note to trash (`204`) |
| `GET` | `/notes` | List active notes |
| `GET` | `/notes/{id}` | Read an active owned note |
| `PATCH` | `/notes/{id}` | Update an active owned note |
| `GET` | `/notes/trash` | List the current user's deleted notes, newest first |
| `DELETE` | `/notes/trash` | Permanently remove only the current user's trashed notes |
| `POST` | `/notes/{id}/restore` | Restore a trashed note (`deleted_at = NULL`) |
| `DELETE` | `/notes/{id}/permanent` | Permanently remove one trashed note |

Normal note lookup, listing and update use an active-note query. Restore and permanent deletion use their own lookup because those operations must find deleted rows. Missing or non-owned notes return `404`; restoring an active note or permanently deleting an active note returns `409`.

## Ownership and relationship considerations

Every service query includes the authenticated user's `user_id`, including trash listing, restore, permanent deletion and empty-trash operations. This prevents one user from reading or changing another user's notes.

The `User.notes` and `Tag.notes` ORM relationships are ordinary SQLAlchemy relationships; they do not automatically exclude soft-deleted rows. The current API does not return either relationship in its response schemas and does not use relationship collections to build note lists. Any future service that loads notes through `user.notes` or `tag.notes` must explicitly filter `Note.deleted_at IS NULL` (or use an explicitly filtered query) before returning active notes. The trash endpoint deliberately queries `Note` directly with `deleted_at IS NOT NULL`.

## Migration and tests

Apply the migration with:

```bash
uv run alembic upgrade head
```

Roll it back with:

```bash
uv run alembic downgrade -1
```

Run tests with:

```bash
uv run pytest
```

Tests use a separate in-memory SQLite database and must never point at the development MySQL database.