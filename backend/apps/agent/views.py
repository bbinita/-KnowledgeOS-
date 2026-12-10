from django.http import Http404
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.audit.models import AuditEvent, record_event
from apps.common.throttling import ResearchRateThrottle
from apps.workspaces.selectors import get_workspace_for_user, user_can_edit

from . import services
from .models import AgentRun
from .serializers import AgentRunCreateSerializer, AgentRunSerializer


def _workspace_or_404(user, workspace_id):
    workspace = get_workspace_for_user(user, workspace_id)
    if workspace is None:
        raise Http404
    return workspace


@extend_schema(responses={200: AgentRunSerializer(many=True)})
class AgentRunListView(generics.ListAPIView):
    serializer_class = AgentRunSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        workspace = _workspace_or_404(self.request.user, self.kwargs["workspace_id"])
        return services.list_agent_runs(workspace=workspace)


class AgentRunCreateView(generics.CreateAPIView):
    """Queue one bounded research-agent run. Generation requires editor."""

    serializer_class = AgentRunCreateSerializer
    permission_classes = [IsAuthenticated]

    def get_throttles(self):
        return [ResearchRateThrottle()]

    @extend_schema(request=AgentRunCreateSerializer, responses={202: AgentRunSerializer})
    def create(self, request, workspace_id):
        workspace = _workspace_or_404(request.user, workspace_id)
        if not user_can_edit(request.user, workspace):
            raise PermissionDenied("Editor access is required to run the research agent.")
        payload = AgentRunCreateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        run = services.create_agent_run(
            workspace=workspace,
            user=request.user,
            question=payload.validated_data["question"],
            max_queries=payload.validated_data.get("max_queries"),
        )
        record_event(
            workspace=workspace,
            actor=request.user,
            action=AuditEvent.Action.AGENT_QUEUED,
            target_type="agent_run",
            target_id=run.id,
            metadata={"max_queries": run.max_queries},
            request=request,
        )
        return Response(AgentRunSerializer(run).data, status=status.HTTP_202_ACCEPTED)


@extend_schema(responses={200: AgentRunSerializer})
class AgentRunDetailView(generics.RetrieveAPIView):
    serializer_class = AgentRunSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        workspace = _workspace_or_404(self.request.user, self.kwargs["workspace_id"])
        run = AgentRun.objects.filter(workspace=workspace, pk=self.kwargs["run_id"]).first()
        if run is None:
            raise Http404
        return run
