from rest_framework import serializers

from .models import AnswerCitation, RagQuery


def feedback_for(obj, request) -> dict | None:
    """The requesting user's own vote for an answer target, if any."""
    if request is None or not getattr(request.user, "is_authenticated", False):
        return None
    feedback = obj.feedback.filter(user=request.user).first()
    if feedback is None:
        return None
    return {
        "rating": feedback.rating,
        "reason": feedback.reason,
        "comment": feedback.comment,
    }


class AskSerializer(serializers.Serializer):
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


class CitationSerializer(serializers.ModelSerializer):
    chunk_id = serializers.UUIDField(read_only=True, allow_null=True)
    document_id = serializers.UUIDField(read_only=True, allow_null=True)

    class Meta:
        model = AnswerCitation
        fields = [
            "marker",
            "chunk_id",
            "document_id",
            "filename",
            "chunk_index",
            "page_start",
            "page_end",
            "quote",
            "rank",
            "score",
        ]
        read_only_fields = fields


class RagQuerySerializer(serializers.ModelSerializer):
    citations = CitationSerializer(many=True, read_only=True)
    evidence_groups = serializers.SerializerMethodField()
    my_feedback = serializers.SerializerMethodField()

    class Meta:
        model = RagQuery
        fields = [
            "id",
            "question",
            "answer",
            "status",
            "retrieval_mode",
            "model",
            "embedding_model",
            "latency_ms",
            "retrieval_latency_ms",
            "generation_latency_ms",
            "prompt_tokens",
            "completion_tokens",
            "total_tokens",
            "retrieved_chunk_count",
            "error_message",
            "created_at",
            "citations",
            "evidence_groups",
            "my_feedback",
        ]
        read_only_fields = fields

    def get_my_feedback(self, obj: RagQuery) -> dict | None:
        return feedback_for(obj, self.context.get("request"))

    def get_evidence_groups(self, obj: RagQuery) -> list[dict]:
        """Citations grouped by document, for multi-document answers."""
        groups: dict[str, dict] = {}
        for citation in obj.citations.all():
            key = str(citation.document_id or citation.filename)
            group = groups.setdefault(
                key,
                {
                    "document_id": str(citation.document_id) if citation.document_id else None,
                    "filename": citation.filename,
                    "citations": [],
                },
            )
            group["citations"].append(CitationSerializer(citation).data)
        return list(groups.values())
