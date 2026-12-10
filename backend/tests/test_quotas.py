import pytest
from django.test import override_settings

pytestmark = pytest.mark.django_db


@override_settings(WORKSPACE_MAX_DOCUMENTS=1)
def test_document_count_quota_is_enforced(auth_client, workspace, user, document_factory):
    document_factory(workspace=workspace, user=user, text="# One\n\nFirst document.", ingest=False)

    from django.core.files.uploadedfile import SimpleUploadedFile

    upload = SimpleUploadedFile(
        "second.md", b"# Two\n\nSecond document.", content_type="text/markdown"
    )
    response = auth_client.post(
        f"/api/v1/workspaces/{workspace.id}/documents/", {"file": upload}, format="multipart"
    )
    assert response.status_code == 400
    assert "limit of 1 documents" in response.data["error"]["fields"]["file"][0]


@override_settings(WORKSPACE_MAX_STORAGE_MB=1, WORKSPACE_MAX_DOCUMENTS=0)
def test_storage_quota_is_enforced(auth_client, workspace, user, document_factory):
    document_factory(
        workspace=workspace,
        user=user,
        text="# Big\n\n" + ("word " * 50_000),
        ingest=False,
    )

    from django.core.files.uploadedfile import SimpleUploadedFile

    # Just under 1 MiB alone, but it would push the workspace over the cap.
    body = b"x" * (900 * 1024)
    upload = SimpleUploadedFile("large.txt", body, content_type="text/plain")
    response = auth_client.post(
        f"/api/v1/workspaces/{workspace.id}/documents/", {"file": upload}, format="multipart"
    )
    assert response.status_code == 400
    assert "storage limit" in response.data["error"]["fields"]["file"][0]


@override_settings(WORKSPACE_MAX_DOCUMENTS=0, WORKSPACE_MAX_STORAGE_MB=0)
def test_zero_limits_disable_quota_checks(auth_client, workspace, user):
    from django.core.files.uploadedfile import SimpleUploadedFile

    upload = SimpleUploadedFile("ok.md", b"# Ok\n\nFine.", content_type="text/markdown")
    response = auth_client.post(
        f"/api/v1/workspaces/{workspace.id}/documents/", {"file": upload}, format="multipart"
    )
    assert response.status_code == 201, response.data
