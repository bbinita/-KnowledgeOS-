from rest_framework import serializers

from .models import AgentRun


class AgentRunCreateSerializer(serializers.Serializer):
    question = serializers.CharField(min_length=3, max_length=2000, trim_whitespace=True)
    max_queries = serializers.IntegerField(min_value=1, max_value=8, required=False)


class AgentRunSerializer(serializers.ModelSerializer):
    created_by_email = serializers.EmailField(source="created_by.email", read_only=True)

    class Meta:
        model = AgentRun
        fields = [
            "id",
            "question",
            "status",
            "max_queries",
            "plan",
            "queries",
            "evidence",
            "answer",
            "citations",
            "model",
            "total_tokens",
            "latency_ms",
            "error_message",
            "created_by_email",
            "started_at",
            "finished_at",
            "created_at",
        ]
        read_only_fields = fields
