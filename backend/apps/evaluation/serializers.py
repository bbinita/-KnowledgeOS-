from rest_framework import serializers

from .models import EvaluationRun


class EvaluationRunSerializer(serializers.ModelSerializer):
    class Meta:
        model = EvaluationRun
        fields = [
            "id",
            "dataset_name",
            "status",
            "config",
            "retrieval_metrics",
            "answer_metrics",
            "per_question",
            "error_message",
            "started_at",
            "finished_at",
            "created_at",
        ]
        read_only_fields = fields


class EvaluationRunSummarySerializer(serializers.ModelSerializer):
    """List view omits per-question data to keep the payload small."""

    class Meta:
        model = EvaluationRun
        fields = [
            "id",
            "dataset_name",
            "status",
            "config",
            "retrieval_metrics",
            "answer_metrics",
            "error_message",
            "started_at",
            "finished_at",
            "created_at",
        ]
        read_only_fields = fields
