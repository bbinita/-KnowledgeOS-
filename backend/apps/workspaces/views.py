from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated
from rest_framework.response import Response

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
        return Response(WorkspaceSerializer(workspace, context=self.get_serializer_context()).data)

    def perform_destroy(self, instance):
        services.delete_workspace(instance)
