from rest_framework.permissions import BasePermission

from .models import WorkspaceMembership


def _workspace_of(obj):
    return getattr(obj, "workspace", obj)


class IsWorkspaceMember(BasePermission):
    message = "You do not have access to this workspace."

    def has_object_permission(self, request, view, obj):
        return WorkspaceMembership.objects.filter(
            workspace=_workspace_of(obj), user=request.user
        ).exists()


class IsWorkspaceEditor(BasePermission):
    message = "Editor access is required for this action."

    def has_object_permission(self, request, view, obj):
        return WorkspaceMembership.objects.filter(
            workspace=_workspace_of(obj),
            user=request.user,
            role__in=[WorkspaceMembership.Role.OWNER, WorkspaceMembership.Role.EDITOR],
        ).exists()


class IsWorkspaceOwner(BasePermission):
    message = "Only the workspace owner can perform this action."

    def has_object_permission(self, request, view, obj):
        return WorkspaceMembership.objects.filter(
            workspace=_workspace_of(obj),
            user=request.user,
            role=WorkspaceMembership.Role.OWNER,
        ).exists()
