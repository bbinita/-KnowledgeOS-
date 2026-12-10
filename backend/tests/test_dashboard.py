import pytest

from apps.documents.models import Document

pytestmark = pytest.mark.django_db


def test_health(api_client):
    response = api_client.get("/api/v1/health/")
    assert response.status_code == 200
    assert response.data == {
        "status": "ok",
        "database": "ok",
        "cache": "ok",
        "version": "0.1.0",
    }


def test_dashboard_counts_real_rows(auth_client, workspace, other_workspace, text_file, pdf_file):
    text_response = auth_client.post(
        f"/api/v1/workspaces/{workspace.id}/documents/", {"file": text_file}, format="multipart"
    )
    assert text_response.status_code == 201, text_response.data
    pdf_response = auth_client.post(
        f"/api/v1/workspaces/{workspace.id}/documents/", {"file": pdf_file}, format="multipart"
    )
    assert pdf_response.status_code == 201, pdf_response.data
    # Belongs to another user and must not leak into Alice's dashboard.
    other_client_document = Document.objects.create(
        workspace=other_workspace,
        uploaded_by=other_workspace.owner,
        original_filename="secret.pdf",
        storage_key="workspaces/x/y/secret.pdf",
        mime_type="application/pdf",
        size_bytes=10,
        checksum_sha256="a" * 64,
    )

    response = auth_client.get("/api/v1/dashboard/")
    assert response.status_code == 200
    assert response.data["workspace_count"] == 1
    assert response.data["document_count"] == 2
    assert response.data["documents_by_status"]["uploaded"] == 2
    assert response.data["storage_bytes"] == text_file.size + pdf_file.size

    titles = [doc["original_filename"] for doc in response.data["recent_documents"]]
    assert "notes.md" in titles
    assert "secret.pdf" not in titles

    activity_types = {item["type"] for item in response.data["recent_activity"]}
    assert "document.uploaded" in activity_types
    assert "workspace.created" in activity_types
    assert other_client_document.original_filename not in str(response.data)


def test_dashboard_for_new_user_is_empty(auth_client):
    response = auth_client.get("/api/v1/dashboard/")
    assert response.status_code == 200
    assert response.data["workspace_count"] == 0
    assert response.data["document_count"] == 0
    assert response.data["recent_documents"] == []
