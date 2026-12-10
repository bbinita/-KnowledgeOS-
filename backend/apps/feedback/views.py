from django.http import Http404
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.models import AuditEvent, record_event
from apps.common.throttling import FeedbackRateThrottle
from apps.conversations.models import Message
from apps.rag.models import RagQuery
from apps.workspaces.selectors import get_workspace_for_user

from . import services
from .serializers import FeedbackSerializer, FeedbackWriteSerializer


def _workspace_or_404(user, workspace_id):
    workspace = get_workspace_for_user(user, workspace_id)
    if workspace is None:
        raise Http404
    return workspace


@extend_schema(request=FeedbackWriteSerializer, responses={200: FeedbackSerializer})
class QueryFeedbackView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [FeedbackRateThrottle]

    def post(self, request, workspace_id, query_id):
        workspace = _workspace_or_404(request.user, workspace_id)
        query = RagQuery.objects.filter(pk=query_id, workspace=workspace, user=request.user).first()
        if query is None:
            raise Http404
        payload = FeedbackWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        feedback = services.submit_query_feedback(
            workspace=workspace,
            user=request.user,
            query=query,
            rating=payload.validated_data["rating"],
            reason=payload.validated_data.get("reason", ""),
            comment=payload.validated_data.get("comment", ""),
        )
        record_event(
            workspace=workspace,
            actor=request.user,
            action=AuditEvent.Action.FEEDBACK_SUBMITTED,
            target_type="rag_query",
            target_id=query.id,
            metadata={"rating": feedback.rating, "reason": feedback.reason},
            request=request,
        )
        return Response(FeedbackSerializer(feedback).data, status=status.HTTP_200_OK)


@extend_schema(request=FeedbackWriteSerializer, responses={200: FeedbackSerializer})
class MessageFeedbackView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [FeedbackRateThrottle]

    def post(self, request, workspace_id, message_id):
        workspace = _workspace_or_404(request.user, workspace_id)
        message = (
            Message.objects.select_related("conversation")
            .filter(
                pk=message_id,
                conversation__workspace=workspace,
                conversation__created_by=request.user,
                role=Message.Role.ASSISTANT,
            )
            .first()
        )
        if message is None:
            raise Http404
        payload = FeedbackWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        feedback = services.submit_message_feedback(
            workspace=workspace,
            user=request.user,
            message=message,
            rating=payload.validated_data["rating"],
            reason=payload.validated_data.get("reason", ""),
            comment=payload.validated_data.get("comment", ""),
        )
        record_event(
            workspace=workspace,
            actor=request.user,
            action=AuditEvent.Action.FEEDBACK_SUBMITTED,
            target_type="message",
            target_id=message.id,
            metadata={"rating": feedback.rating, "reason": feedback.reason},
            request=request,
        )
        return Response(FeedbackSerializer(feedback).data, status=status.HTTP_200_OK)
