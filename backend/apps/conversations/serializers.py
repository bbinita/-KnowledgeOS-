from rest_framework import serializers

from apps.rag.models import RagQuery
from apps.rag.serializers import CitationSerializer, feedback_for

from .models import Conversation, Message


class ConversationSerializer(serializers.ModelSerializer):
    workspace_id = serializers.UUIDField(read_only=True)
    has_memory = serializers.SerializerMethodField()

    class Meta:
        model = Conversation
        fields = [
            "id",
            "workspace_id",
            "title",
            "summary",
            "has_memory",
            "message_count",
            "summary_seq",
            "last_activity_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_has_memory(self, obj: Conversation) -> bool:
        return bool(obj.summary)


class ConversationCreateSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=200, required=False, allow_blank=True)


class ConversationRenameSerializer(serializers.Serializer):
    title = serializers.CharField(min_length=1, max_length=200, trim_whitespace=True)


class MessageSerializer(serializers.ModelSerializer):
    conversation_id = serializers.UUIDField(read_only=True)
    citations = serializers.SerializerMethodField()
    model = serializers.SerializerMethodField()
    retrieval_mode = serializers.SerializerMethodField()
    latency_ms = serializers.SerializerMethodField()
    retrieval_latency_ms = serializers.SerializerMethodField()
    generation_latency_ms = serializers.SerializerMethodField()
    total_tokens = serializers.SerializerMethodField()
    retrieved_chunk_count = serializers.SerializerMethodField()
    my_feedback = serializers.SerializerMethodField()

    class Meta:
        model = Message
        fields = [
            "id",
            "conversation_id",
            "role",
            "content",
            "seq",
            "status",
            "error_message",
            "model",
            "retrieval_mode",
            "latency_ms",
            "retrieval_latency_ms",
            "generation_latency_ms",
            "total_tokens",
            "retrieved_chunk_count",
            "created_at",
            "citations",
            "my_feedback",
        ]
        read_only_fields = fields

    def get_my_feedback(self, obj: Message) -> dict | None:
        return feedback_for(obj, self.context.get("request"))

    def get_citations(self, obj: Message):
        query = obj.rag_query
        if query is None:
            return []
        return CitationSerializer(query.citations.all(), many=True).data

    def get_model(self, obj: Message) -> str:
        return obj.rag_query.model if obj.rag_query else ""

    def get_retrieval_mode(self, obj: Message) -> str:
        return obj.rag_query.retrieval_mode if obj.rag_query else ""

    def get_latency_ms(self, obj: Message):
        return obj.rag_query.latency_ms if obj.rag_query else None

    def get_retrieval_latency_ms(self, obj: Message):
        return obj.rag_query.retrieval_latency_ms if obj.rag_query else None

    def get_generation_latency_ms(self, obj: Message):
        return obj.rag_query.generation_latency_ms if obj.rag_query else None

    def get_total_tokens(self, obj: Message):
        return obj.rag_query.total_tokens if obj.rag_query else None

    def get_retrieved_chunk_count(self, obj: Message) -> int:
        return obj.rag_query.retrieved_chunk_count if obj.rag_query else 0


class ConversationAskSerializer(serializers.Serializer):
    question = serializers.CharField(min_length=3, max_length=2000, trim_whitespace=True)
    retrieval_mode = serializers.ChoiceField(
        choices=RagQuery.RetrievalMode.choices,
        default=RagQuery.RetrievalMode.HYBRID,
        required=False,
    )
    top_k = serializers.IntegerField(min_value=1, max_value=12, required=False)
    document_ids = serializers.ListField(
        child=serializers.UUIDField(),
        required=False,
        allow_empty=False,
        max_length=50,
    )


class TurnSerializer(serializers.Serializer):
    conversation = ConversationSerializer()
    user = MessageSerializer()
    assistant = MessageSerializer()
    context_message_count = serializers.IntegerField()
    has_summary = serializers.BooleanField()
    rewritten = serializers.BooleanField()
