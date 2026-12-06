import pytest

from apps.documents.models import Document
from apps.documents.storage import document_storage
from apps.workspaces.models import WorkspaceMembership

pytestmark = pytest.mark.django_db


def _upload(client, workspace, file):
    return client.post(
        f"/api/v1/workspaces/{workspace.id}/documents/",
        {"file": file},
        format="multipart",
    )


def test_upload_markdown_persists_file_and_metadata(auth_client, workspace, text_file):
    response = _upload(auth_client, workspace, text_file)
    assert response.status_code == 201, response.data

    document = Document.objects.get(pk=response.data["id"])
    assert document.original_filename == "notes.md"
    assert document.mime_type == "text/markdown"
    assert document.status == Document.Status.UPLOADED
    assert document.size_bytes == text_file.size
    assert len(document.checksum_sha256) == 64
    assert document_storage.exists(document.storage_key)


def test_upload_pdf(auth_client, workspace, pdf_file):
    response = _upload(auth_client, workspace, pdf_file)
    assert response.status_code == 201, response.data
    assert response.data["mime_type"] == "application/pdf"


def test_rejects_disallowed_extension(auth_client, workspace):
    from django.core.files.uploadedfile import SimpleUploadedFile

    file = SimpleUploadedFile("script.exe", b"MZ\x90\x00", content_type="application/octet-stream")
    response = _upload(auth_client, workspace, file)
    assert response.status_code == 400
    assert "file" in response.data["error"]["fields"]


def test_rejects_fake_pdf(auth_client, workspace):
    from django.core.files.uploadedfile import SimpleUploadedFile

    file = SimpleUploadedFile("fake.pdf", b"this is not a pdf", content_type="application/pdf")
    response = _upload(auth_client, workspace, file)
    assert response.status_code == 400
    assert "not a valid PDF" in response.data["error"]["fields"]["file"][0]


def test_rejects_binary_content_in_text_file(auth_client, workspace):
    from django.core.files.uploadedfile import SimpleUploadedFile

    file = SimpleUploadedFile("notes.md", b"hello\x00world", content_type="text/markdown")
    response = _upload(auth_client, workspace, file)
    assert response.status_code == 400


def test_rejects_oversized_file(auth_client, workspace, text_file, settings):
    settings.MAX_UPLOAD_SIZE_MB = 0
    response = _upload(auth_client, workspace, text_file)
    assert response.status_code == 400
    assert "too large" in response.data["error"]["fields"]["file"][0].lower()


def test_duplicate_content_in_same_workspace_conflicts(auth_client, workspace, text_file):
    first = _upload(auth_client, workspace, text_file)
    assert first.status_code == 201

    from django.core.files.uploadedfile import SimpleUploadedFile

    duplicate = SimpleUploadedFile(
        "notes-copy.md",
        b"# Lecture notes\n\nSupervised learning uses labelled examples.\n",
        content_type="text/markdown",
    )
    response = _upload(auth_client, workspace, duplicate)
    assert response.status_code == 409
    assert response.data["error"]["existing_document_id"] == first.data["id"]
    assert Document.objects.count() == 1


def test_same_content_allowed_in_another_workspace(auth_client, user, text_file):
    from django.core.files.uploadedfile import SimpleUploadedFile

    from apps.workspaces.services import create_workspace

    first_ws = create_workspace(owner=user, name="One")
    second_ws = create_workspace(owner=user, name="Two")

    assert _upload(auth_client, first_ws, text_file).status_code == 201
    # A fresh file object: Django closes uploads after a request consumes them.
    duplicate = SimpleUploadedFile(
        "notes.md",
        b"# Lecture notes\n\nSupervised learning uses labelled examples.\n",
        content_type="text/markdown",
    )
    assert _upload(auth_client, second_ws, duplicate).status_code == 201


def test_viewer_cannot_upload(workspace, other_user, other_client, text_file):
    WorkspaceMembership.objects.create(
        workspace=workspace, user=other_user, role=WorkspaceMembership.Role.VIEWER
    )
    response = _upload(other_client, workspace, text_file)
    assert response.status_code == 403


def test_documents_are_scoped_to_members(auth_client, other_client, workspace, text_file):
    _upload(auth_client, workspace, text_file)

    assert auth_client.get(f"/api/v1/workspaces/{workspace.id}/documents/").status_code == 200
    # Bob is not a member: the workspace is invisible, not merely read-only.
    assert other_client.get(f"/api/v1/workspaces/{workspace.id}/documents/").status_code == 404

    document = Document.objects.get()
    assert other_client.get(f"/api/v1/documents/{document.id}/").status_code == 404
    assert other_client.get(f"/api/v1/documents/{document.id}/download/").status_code == 404


def test_search_and_status_filter(auth_client, workspace, text_file):
    _upload(auth_client, workspace, text_file)

    # Phase 1 searches filenames; full-text content search arrives with the
    # ingestion pipeline (extracted text + tsvector) in Phase 2.
    found = auth_client.get(f"/api/v1/workspaces/{workspace.id}/documents/", {"search": "notes"})
    assert found.data["count"] == 1

    missing = auth_client.get(
        f"/api/v1/workspaces/{workspace.id}/documents/", {"search": "quantum"}
    )
    assert missing.data["count"] == 0

    filtered = auth_client.get(f"/api/v1/workspaces/{workspace.id}/documents/", {"status": "ready"})
    assert filtered.data["count"] == 0


def test_download_returns_file(auth_client, workspace, text_file):
    document_id = _upload(auth_client, workspace, text_file).data["id"]
    response = auth_client.get(f"/api/v1/documents/{document_id}/download/")
    assert response.status_code == 200
    assert b"Supervised learning" in b"".join(response.streaming_content)
    assert "attachment" in response["Content-Disposition"]


def test_delete_removes_row_and_file(auth_client, workspace, text_file):
    document_id = _upload(auth_client, workspace, text_file).data["id"]
    document = Document.objects.get(pk=document_id)
    storage_key = document.storage_key
    assert document_storage.exists(storage_key)

    response = auth_client.delete(f"/api/v1/documents/{document_id}/")
    assert response.status_code == 204
    assert not Document.objects.filter(pk=document_id).exists()
    assert not document_storage.exists(storage_key)


def test_viewer_cannot_delete(workspace, other_user, other_client, auth_client, text_file):
    WorkspaceMembership.objects.create(
        workspace=workspace, user=other_user, role=WorkspaceMembership.Role.VIEWER
    )
    document_id = _upload(auth_client, workspace, text_file).data["id"]
    response = other_client.delete(f"/api/v1/documents/{document_id}/")
    assert response.status_code == 403


def test_deleting_workspace_cleans_stored_files(auth_client, workspace, text_file):
    document_id = _upload(auth_client, workspace, text_file).data["id"]
    storage_key = Document.objects.get(pk=document_id).storage_key

    assert auth_client.delete(f"/api/v1/workspaces/{workspace.id}/").status_code == 204
    assert not document_storage.exists(storage_key)
