# API reference

Base path: `/api/v1`  
Interactive schema: `GET /api/docs/` (Swagger UI) · raw OpenAPI: `GET /api/schema/`

## Conventions

- JSON request/response bodies, except document upload (`multipart/form-data`).
- Authentication: Django session cookie. The SPA obtains it via login/register.
- Writes require `X-CSRFToken`, matching the `csrftoken` cookie.
- Timestamps are ISO-8601 UTC.
- Lists are paginated: `{ "count", "next", "previous", "results" }`. Default page size 20, max 100 (`page_size` query parameter).
- Errors use one envelope:

```json
{
  "error": {
    "message": "Validation failed.",
    "code": "request_failed",
    "fields": { "name": ["This field is required."] }
  }
}
```

Status codes: `200` OK, `201` created, `204` no content, `400` validation, `401` invalid credentials, `403` forbidden/CSRF, `404` not found or not a member, `409` conflict, `500` server error.

---

## Authentication

### `GET /auth/csrf/` (public)

Sets the `csrftoken` cookie and returns it. Call before the first write if the cookie is absent.

```json
{ "csrfToken": "..." }
```

### `POST /auth/register/` (public)

```json
{
  "email": "ada@example.com",
  "password": "Str0ngPass!23",
  "first_name": "Ada",
  "last_name": "Lovelace"
}
```

`201` → user object. Logs the user in and rotates the session/CSRF cookies.

Password rules: minimum 8 characters plus Django's similarity, common-password and numeric checks. Duplicate email returns `400` with `fields.email`.

### `POST /auth/login/` (public)

```json
{ "email": "ada@example.com", "password": "Str0ngPass!23" }
```

`200` → user object. Invalid credentials return `401` with a deliberately generic message.

### `POST /auth/logout/`

`204`. Requires session + CSRF.

### `GET /auth/me/` · `PATCH /auth/me/`

Returns the current user. `PATCH` accepts `first_name`, `last_name`.

```json
{
  "id": "1",
  "email": "ada@example.com",
  "first_name": "Ada",
  "last_name": "Lovelace",
  "display_name": "Ada Lovelace",
  "date_joined": "2026-12-06T15:00:00Z"
}
```

---

## Health

### `GET /health/` (public)

```json
{ "status": "ok", "database": "ok", "version": "0.1.0" }
```

Returns `503` with `"status": "degraded"` if the database check fails.

---

## Workspaces

### `GET /workspaces/`

Paginated list of workspaces the current user belongs to.

```json
{
  "count": 1,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": "4309b4e0-22d4-4a6a-a238-af140a4ae8c1",
      "name": "Machine Learning Research",
      "description": "Papers and notes",
      "document_count": 7,
      "role": "owner",
      "created_at": "2026-12-06T15:00:00Z",
      "updated_at": "2026-12-06T15:10:00Z"
    }
  ]
}
```

### `POST /workspaces/`

```json
{ "name": "Machine Learning Research", "description": "Papers and notes" }
```

`201` → workspace. Creates the workspace and an `owner` membership atomically.

### `GET /workspaces/{id}/`

`200` for members. Non-members receive `404`.

### `PATCH /workspaces/{id}/`

Owner only. Accepts `name`, `description`. Editors/viewers receive `403`.

### `DELETE /workspaces/{id}/`

Owner only. `204`. Cascades documents, memberships and stored files.

---

## Documents

### `GET /workspaces/{id}/documents/`

Query parameters:

| Parameter | Values | Notes |
|---|---|---|
| `page` | integer | pagination |
| `page_size` | 1–100 | default 20 |
| `search` | string | filename contains (case-insensitive) |
| `status` | `uploaded`, `queued`, `extracting`, `chunking`, `embedding`, `ready`, `failed` | exact match |
| `ordering` | `created_at`, `-created_at`, `original_filename`, `-original_filename`, `size_bytes`, `-size_bytes` | whitelist |

```json
{
  "count": 1,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": "e0b7...",
      "workspace_id": "4309...",
      "original_filename": "attention-paper.pdf",
      "mime_type": "application/pdf",
      "size_bytes": 182331,
      "status": "uploaded",
      "page_count": null,
      "error_message": "",
      "created_at": "2026-12-06T15:05:00Z",
      "updated_at": "2026-12-06T15:05:00Z"
    }
  ]
}
```

Phase 1 searches filenames only. Content search requires extracted text and arrives in Phase 2.

### `POST /workspaces/{id}/documents/`

`multipart/form-data` with one `file` field. Owner/editor only.

Validation:

- extensions `.pdf`, `.txt`, `.md`, `.markdown`
- max size `MAX_UPLOAD_SIZE_MB` (default 25 MB)
- PDF signature `%PDF-` and detected `application/pdf`
- text must be UTF-8 without NUL bytes and not detected as a binary format
- SHA-256 must be unique within the workspace

`201` → document. Duplicate content:

```json
{
  "error": {
    "message": "This document already exists in the workspace.",
    "code": "request_failed",
    "existing_document_id": "e0b7..."
  }
}
```

### `GET /documents/{id}/`

Member only. `404` for non-members.

### `DELETE /documents/{id}/`

Owner/editor only. `204`. Deletes the row and the stored file.

### `GET /documents/{id}/download/`

Member only. Streams the original file with `Content-Disposition: attachment`. `404` if the row is missing, the caller is not a member, or the stored file is gone.

---

## Dashboard

### `GET /dashboard/`

Everything is computed from real rows:

```json
{
  "workspace_count": 2,
  "document_count": 7,
  "storage_bytes": 5242880,
  "documents_by_status": { "uploaded": 7 },
  "recent_documents": [ /* 5 most recent DocumentSerializer objects */ ],
  "recent_activity": [
    {
      "type": "document.uploaded",
      "at": "2026-12-06T15:05:00Z",
      "title": "attention-paper.pdf",
      "workspace_id": "4309...",
      "workspace_name": "Machine Learning Research"
    }
  ]
}
```

`recent_activity` merges document uploads and workspace creations, newest first, capped at 8. Conversations join this feed in Phase 3.

---

## Example session (curl)

```bash
BASE=http://127.0.0.1:8000/api/v1
JAR=/tmp/kos-cookies.txt

curl -c "$JAR" -b "$JAR" "$BASE/auth/csrf/"
TOKEN=$(awk '$6 == "csrftoken" { print $7 }' "$JAR")

curl -c "$JAR" -b "$JAR" \
  -H "X-CSRFToken: $TOKEN" -H "Content-Type: application/json" \
  -d '{"email":"ada@example.com","password":"Str0ngPass!23","first_name":"Ada"}' \
  "$BASE/auth/register/"

# The CSRF token rotates on login/register — re-read it.
TOKEN=$(awk '$6 == "csrftoken" { print $7 }' "$JAR")

curl -c "$JAR" -b "$JAR" \
  -H "X-CSRFToken: $TOKEN" -H "Content-Type: application/json" \
  -d '{"name":"Research"}' "$BASE/workspaces/"
```

`scripts/smoke_test.sh` performs this entire flow through the Vite proxy, including upload, duplicate rejection, download and cleanup.
