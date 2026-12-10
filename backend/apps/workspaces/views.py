from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated
from rest_framework.response import Response

from apps.audit.models import AuditEvent, record_event

from . import services
from .permissions import IsWorkspaceMember, IsWorkspaceOwner
from .selectors import workspaces_for_user
from .serializers import WorkspaceSerializer, WorkspaceWriteSerializer


@extend_schema(request=WorkspaceWriteSerializer, responses={201: WorkspaceSerializer})
class WorkspaceListCreateView(generics.ListCreateAPIView):
    serializer_class = WorkspaceSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return workspaces_for_user(self.request.user).order_by("-created_at")

    def create(self, request, *args, **kwargs):
        payload = WorkspaceWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        workspace = services.create_workspace(owner=request.user, **payload.validated_data)
        record_event(
            workspace=workspace,
            actor=request.user,
            action=AuditEvent.Action.WORKSPACE_CREATED,
            target_type="workspace",
            target_id=workspace.id,
            request=request,
        )
        return Response(
            WorkspaceSerializer(workspace, context=self.get_serializer_context()).data,
            status=status.HTTP_201_CREATED,
        )


@extend_schema(request=WorkspaceWriteSerializer, responses={200: WorkspaceSerializer})
class WorkspaceDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = WorkspaceSerializer
    lookup_field = "pk"

    def get_queryset(self):
        return workspaces_for_user(self.request.user)

    def get_permissions(self):
        if self.request.method in SAFE_METHODS:
            return [IsAuthenticated(), IsWorkspaceMember()]
        return [IsAuthenticated(), IsWorkspaceOwner()]

    def update(self, request, *args, **kwargs):
        workspace = self.get_object()
        payload = WorkspaceWriteSerializer(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        workspace = services.update_workspace(workspace=workspace, **payload.validated_data)
        record_event(
            workspace=workspace,
            actor=request.user,
            action=AuditEvent.Action.WORKSPACE_UPDATED,
            target_type="workspace",
            target_id=workspace.id,
            request=request,
        )
        return Response(WorkspaceSerializer(workspace, context=self.get_serializer_context()).data)

    def perform_destroy(self, instance):
        record_event(
            workspace=instance,
            actor=self.request.user,
            action=AuditEvent.Action.WORKSPACE_DELETED,
            target_type="workspace",
            target_id=instance.id,
            request=self.request,
        )
        services.delete_workspace(instance)
