from django.db.models import Count, OuterRef, Subquery

from .models import Workspace, WorkspaceMembership


def workspaces_for_user(user):
    """Every workspace the user belongs to, annotated for list serialization.

    This is the single entry point for workspace scoping. Views must not build
    their own `Workspace.objects` querysets, otherwise isolation becomes
    something each developer has to remember instead of a structural guarantee.
    """
    role_subquery = WorkspaceMembership.objects.filter(workspace=OuterRef("pk"), user=user).values(
        "role"
    )[:1]

    return Workspace.objects.filter(memberships__user=user).annotate(
        document_count=Count("documents", distinct=True),
        role=Subquery(role_subquery),
    )


def get_workspace_for_user(user, workspace_id):
    return workspaces_for_user(user).filter(pk=workspace_id).first()


def membership_for(user, workspace):
    return WorkspaceMembership.objects.filter(workspace=workspace, user=user).first()


def user_can_edit(user, workspace) -> bool:
    membership = membership_for(user, workspace)
    return membership is not None and membership.role in {
        WorkspaceMembership.Role.OWNER,
        WorkspaceMembership.Role.EDITOR,
    }
