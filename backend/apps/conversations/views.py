from django.http import Http404
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.models import AuditEvent, record_event
from apps.common.throttling import AskRateThrottle
from apps.workspaces.selectors import get_workspace_for_user

from . import services
from .models import Message
from .selectors import get_conversation_for_user
from .serializers import (
    ConversationAskSerializer,
    ConversationCreateSerializer,
    ConversationRenameSerializer,
    ConversationSerializer,
    MessageSerializer,
    TurnSerializer,
)

MESSAGE_LIMIT = 500


def _workspace_or_404(user, workspace_id):
    workspace = get_workspace_for_user(user, workspace_id)
    if workspace is None:
        raise Http404
    return workspace


def _conversation_or_404(user, workspace_id, conversation_id):
    workspace = _workspace_or_404(user, workspace_id)
    conversation = get_conversation_for_user(user, workspace, conversation_id)
    if conversation is None:
        # Another member's chat is indistinguishable from a missing one.
        raise Http404
    return workspace, conversation


class WorkspaceConversationListCreateView(generics.ListCreateAPIView):
    """List the requesting user's conversations, or start a new one."""

    serializer_class = ConversationSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        workspace = _workspace_or_404(self.request.user, self.kwargs["workspace_id"])
        return services.list_conversations(workspace=workspace, user=self.request.user)

    @extend_schema(request=ConversationCreateSerializer, responses={201: ConversationSerializer})
    def create(self, request, workspace_id):
        workspace = _workspace_or_404(request.user, workspace_id)
        payload = ConversationCreateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        conversation = services.create_conversation(
            workspace=workspace,
            user=request.user,
            title=payload.validated_data.get("title"),
        )
        record_event(
            workspace=workspace,
            actor=request.user,
            action=AuditEvent.Action.CONVERSATION_CREATED,
            target_type="conversation",
            target_id=conversation.id,
            request=request,
        )
        return Response(ConversationSerializer(conversation).data, status=status.HTTP_201_CREATED)


class ConversationDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: ConversationSerializer})
    def get(self, request, workspace_id, pk):
        _, conversation = _conversation_or_404(request.user, workspace_id, pk)
        return Response(ConversationSerializer(conversation).data)

    @extend_schema(request=ConversationRenameSerializer, responses={200: ConversationSerializer})
    def patch(self, request, workspace_id, pk):
        _, conversation = _conversation_or_404(request.user, workspace_id, pk)
        payload = ConversationRenameSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        conversation = services.rename_conversation(conversation, payload.validated_data["title"])
        return Response(ConversationSerializer(conversation).data)

    def delete(self, request, workspace_id, pk):
        workspace, conversation = _conversation_or_404(request.user, workspace_id, pk)
        record_event(
            workspace=workspace,
            actor=request.user,
            action=AuditEvent.Action.CONVERSATION_DELETED,
            target_type="conversation",
            target_id=conversation.id,
            request=request,
        )
        services.delete_conversation(conversation)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ConversationMessageListCreateView(APIView):
    """Append a turn, or read the thread in order.

    The thread is returned in one bounded response (500 messages). Chat needs
    chronological context more than it needs pagination, and the cap keeps a
    pathological conversation from becoming an unbounded payload.
    """

    permission_classes = [IsAuthenticated]

    def get_throttles(self):
        if self.request.method == "POST":
            return [AskRateThrottle()]
        return []

    def get(self, request, workspace_id, pk):
        _, conversation = _conversation_or_404(request.user, workspace_id, pk)
        queryset = (
            Message.objects.filter(conversation=conversation)
            .select_related("rag_query")
            .prefetch_related("rag_query__citations")
            .order_by("seq")
        )
        total = queryset.count()
        messages = list(queryset[:MESSAGE_LIMIT])
        return Response(
            {
                "count": total,
                "truncated": total > MESSAGE_LIMIT,
                "results": MessageSerializer(
                    messages, many=True, context={"request": request}
                ).data,
            }
        )

    @extend_schema(request=ConversationAskSerializer, responses={201: TurnSerializer})
    def post(self, request, workspace_id, pk):
        _, conversation = _conversation_or_404(request.user, workspace_id, pk)
        payload = ConversationAskSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        turn = services.add_turn(
            conversation=conversation,
            question=data["question"],
            retrieval_mode=data.get("retrieval_mode", "hybrid"),
            top_k=data.get("top_k"),
            document_ids=[str(value) for value in data.get("document_ids", [])] or None,
        )
        return Response(
            TurnSerializer(turn, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )
