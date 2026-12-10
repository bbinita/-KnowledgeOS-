from django.http import Http404
from drf_spectacular.utils import extend_schema
from rest_framework import generics
from rest_framework.permissions import IsAuthenticated

from apps.workspaces.models import WorkspaceMembership
from apps.workspaces.selectors import get_workspace_for_user

from .models import AuditEvent
from .serializers import AuditEventSerializer


@extend_schema(responses={200: AuditEventSerializer(many=True)})
class WorkspaceAuditListView(generics.ListAPIView):
    """Owner-only audit trail for one workspace."""

    serializer_class = AuditEventSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        workspace = get_workspace_for_user(self.request.user, self.kwargs["workspace_id"])
        if workspace is None:
            raise Http404
        membership = WorkspaceMembership.objects.filter(
            workspace=workspace, user=self.request.user
        ).first()
        if membership is None or membership.role != WorkspaceMembership.Role.OWNER:
            raise Http404
        return AuditEvent.objects.filter(workspace=workspace).order_by("-created_at")
