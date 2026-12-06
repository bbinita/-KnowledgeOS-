from django.db import transaction

from .models import Workspace, WorkspaceMembership


@transaction.atomic
def create_workspace(*, owner, name: str, description: str = "") -> Workspace:
    """Create a workspace and its owner membership atomically.

    Without the membership row, the creator would not be able to see their own
    workspace (all reads are membership-scoped).
    """
    workspace = Workspace.objects.create(
        owner=owner,
        name=name.strip(),
        description=(description or "").strip(),
    )
    WorkspaceMembership.objects.create(
        workspace=workspace,
        user=owner,
        role=WorkspaceMembership.Role.OWNER,
    )
    return workspace


def update_workspace(
    *, workspace: Workspace, name: str | None = None, description: str | None = None
) -> Workspace:
    update_fields = []
    if name is not None:
        workspace.name = name.strip()
        update_fields.append("name")
    if description is not None:
        workspace.description = description.strip()
        update_fields.append("description")
    if update_fields:
        workspace.save(update_fields=[*update_fields, "updated_at"])
    return workspace


def delete_workspace(workspace: Workspace) -> None:
    """Delete a workspace, its documents (cascade) and the stored files.

    Files live outside the database, so they need explicit cleanup; otherwise
    every deleted workspace would leak its uploads on disk.
    """
    from apps.documents.storage import document_storage

    storage_keys = list(workspace.documents.values_list("storage_key", flat=True))
    workspace.delete()
    for key in storage_keys:
        document_storage.delete(key)
