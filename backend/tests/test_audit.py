import pytest

from apps.audit.models import AuditEvent
from apps.workspaces.models import WorkspaceMembership

pytestmark = pytest.mark.django_db


def test_workspace_mutations_are_audited(auth_client, workspace):
    response = auth_client.post(
        "/api/v1/workspaces/", {"name": "New lab", "description": "Audit me"}, format="json"
    )
    assert response.status_code == 201
    created_id = response.data["id"]
    assert AuditEvent.objects.filter(
        action=AuditEvent.Action.WORKSPACE_CREATED, target_id=created_id
    ).exists()

    updated = auth_client.patch(
        f"/api/v1/workspaces/{workspace.id}/", {"name": "Renamed"}, format="json"
    )
    assert updated.status_code == 200
    assert AuditEvent.objects.filter(
        action=AuditEvent.Action.WORKSPACE_UPDATED, target_id=str(workspace.id)
    ).exists()


def test_owner_can_read_audit_trail(auth_client, workspace, user):
    from django.core.files.uploadedfile import SimpleUploadedFile

    upload = SimpleUploadedFile(
        "audit.md",
        b"# Notes\n\nReal content for the audit trail.",
        content_type="text/markdown",
    )
    assert (
        auth_client.post(
            f"/api/v1/workspaces/{workspace.id}/documents/",
            {"file": upload},
            format="multipart",
        ).status_code
        == 201
    )

    response = auth_client.get(f"/api/v1/workspaces/{workspace.id}/audit/")
    assert response.status_code == 200, response.data
    actions = {item["action"] for item in response.data["results"]}
    assert AuditEvent.Action.DOCUMENT_UPLOADED in actions
    assert all(item["actor_email"] == user.email for item in response.data["results"])


def test_audit_trail_is_owner_only(auth_client, workspace, other_user):
    WorkspaceMembership.objects.get_or_create(
        workspace=workspace, user=other_user, defaults={"role": WorkspaceMembership.Role.EDITOR}
    )
    from rest_framework.test import APIClient

    editor_client = APIClient()
    editor_client.force_authenticate(user=other_user)

    # A member sees the workspace but not the owner-only audit log.
    assert editor_client.get(f"/api/v1/workspaces/{workspace.id}/").status_code == 200
    assert editor_client.get(f"/api/v1/workspaces/{workspace.id}/audit/").status_code == 404


def test_audit_survives_workspace_deletion(auth_client, workspace):
    response = auth_client.delete(f"/api/v1/workspaces/{workspace.id}/")
    assert response.status_code == 204
    event = AuditEvent.objects.filter(action=AuditEvent.Action.WORKSPACE_DELETED).first()
    assert event is not None
    assert event.workspace is None
    assert event.workspace_name == workspace.name
