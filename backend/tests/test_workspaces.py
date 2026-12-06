import pytest

from apps.workspaces.models import WorkspaceMembership

pytestmark = pytest.mark.django_db


def test_create_workspace_creates_owner_membership(auth_client, user):
    response = auth_client.post(
        "/api/v1/workspaces/",
        {"name": "  Machine Learning  ", "description": "Five papers"},
        format="json",
    )
    assert response.status_code == 201
    assert response.data["name"] == "Machine Learning"
    assert response.data["document_count"] == 0
    assert response.data["role"] == "owner"

    membership = WorkspaceMembership.objects.get(workspace_id=response.data["id"], user=user)
    assert membership.role == WorkspaceMembership.Role.OWNER


def test_list_only_returns_own_workspaces(auth_client, workspace, other_workspace):
    response = auth_client.get("/api/v1/workspaces/")
    assert response.status_code == 200
    ids = {item["id"] for item in response.data["results"]}
    assert str(workspace.id) in ids
    assert str(other_workspace.id) not in ids


def test_other_users_workspace_is_404(auth_client, other_workspace):
    response = auth_client.get(f"/api/v1/workspaces/{other_workspace.id}/")
    assert response.status_code == 404


def test_owner_can_update(auth_client, workspace):
    response = auth_client.patch(
        f"/api/v1/workspaces/{workspace.id}/",
        {"name": "Renamed", "description": "Updated"},
        format="json",
    )
    assert response.status_code == 200
    workspace.refresh_from_db()
    assert workspace.name == "Renamed"
    assert workspace.description == "Updated"


def test_viewer_member_cannot_update(workspace, other_user, other_client):
    WorkspaceMembership.objects.create(
        workspace=workspace, user=other_user, role=WorkspaceMembership.Role.VIEWER
    )
    response = other_client.patch(
        f"/api/v1/workspaces/{workspace.id}/", {"name": "Hijacked"}, format="json"
    )
    assert response.status_code == 403
    workspace.refresh_from_db()
    assert workspace.name == "ML Research"


def test_viewer_member_can_read(workspace, other_user, other_client):
    WorkspaceMembership.objects.create(
        workspace=workspace, user=other_user, role=WorkspaceMembership.Role.VIEWER
    )
    response = other_client.get(f"/api/v1/workspaces/{workspace.id}/")
    assert response.status_code == 200
    assert response.data["role"] == "viewer"


def test_owner_can_delete_workspace(auth_client, workspace):
    response = auth_client.delete(f"/api/v1/workspaces/{workspace.id}/")
    assert response.status_code == 204
    assert not workspace.__class__.objects.filter(pk=workspace.pk).exists()


def test_anonymous_cannot_list_workspaces(api_client):
    response = api_client.get("/api/v1/workspaces/")
    assert response.status_code in (401, 403)


def test_workspace_list_does_not_n_plus_one(auth_client, user, django_assert_num_queries):
    """Annotation must be used directly; eager fallback counts would scale with rows."""
    from apps.workspaces.services import create_workspace

    for index in range(5):
        create_workspace(owner=user, name=f"Workspace {index}")

    # One COUNT for pagination + one SELECT with the document_count/role subqueries.
    with django_assert_num_queries(2):
        response = auth_client.get("/api/v1/workspaces/")
    assert response.status_code == 200
    assert response.data["count"] == 5
    assert all(item["document_count"] == 0 for item in response.data["results"])
