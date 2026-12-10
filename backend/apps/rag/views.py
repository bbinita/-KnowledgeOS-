from django.http import Http404
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.throttling import AskRateThrottle
from apps.workspaces.selectors import get_workspace_for_user

from . import services
from .models import RagQuery
from .serializers import AskSerializer, RagQuerySerializer


def _workspace_or_404(user, workspace_id):
    workspace = get_workspace_for_user(user, workspace_id)
    if workspace is None:
        # 404 rather than 403: membership is not disclosed to non-members.
        raise Http404
    return workspace


@extend_schema(request=AskSerializer, responses={200: RagQuerySerializer, 503: None})
class WorkspaceAskView(APIView):
    """Ask a grounded question inside one workspace."""

    permission_classes = [IsAuthenticated]
    throttle_classes = [AskRateThrottle]

    def post(self, request, workspace_id):
        workspace = _workspace_or_404(request.user, workspace_id)
        payload = AskSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data

        query = services.answer_question(
            workspace=workspace,
            user=request.user,
            question=data["question"],
            retrieval_mode=data.get("retrieval_mode", RagQuery.RetrievalMode.HYBRID),
            top_k=data.get("top_k"),
            document_ids=[str(value) for value in data.get("document_ids", [])] or None,
        )
        query = RagQuery.objects.prefetch_related("citations").get(pk=query.pk)
        return Response(
            RagQuerySerializer(query, context={"request": request}).data,
            status=status.HTTP_200_OK,
        )


@extend_schema(responses={200: RagQuerySerializer(many=True)})
class WorkspaceQueryListView(generics.ListAPIView):
    """The current user's recent questions in a workspace.

    Scoped to the requesting user: workspace membership grants access to
    documents, not to a colleague's question history.
    """

    serializer_class = RagQuerySerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        workspace = _workspace_or_404(self.request.user, self.kwargs["workspace_id"])
        return (
            RagQuery.objects.filter(workspace=workspace, user=self.request.user)
            .prefetch_related("citations")
            .order_by("-created_at")
        )
