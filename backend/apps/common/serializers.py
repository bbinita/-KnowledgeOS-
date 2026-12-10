from rest_framework import serializers

from apps.documents.serializers import DocumentSerializer


class HealthSerializer(serializers.Serializer):
    status = serializers.CharField()
    database = serializers.CharField()
    cache = serializers.CharField()
    version = serializers.CharField()


class ActivitySerializer(serializers.Serializer):
    type = serializers.CharField()
    at = serializers.DateTimeField()
    title = serializers.CharField()
    workspace_id = serializers.UUIDField()
    workspace_name = serializers.CharField()


class DashboardSerializer(serializers.Serializer):
    workspace_count = serializers.IntegerField()
    document_count = serializers.IntegerField()
    storage_bytes = serializers.IntegerField()
    documents_by_status = serializers.DictField(child=serializers.IntegerField())
    recent_documents = DocumentSerializer(many=True)
    recent_activity = ActivitySerializer(many=True)
    queries_7d = serializers.IntegerField()
    helpful_feedback_7d = serializers.IntegerField()
    not_helpful_feedback_7d = serializers.IntegerField()
    failed_queries_7d = serializers.IntegerField()


class DailyVolumeSerializer(serializers.Serializer):
    date = serializers.DateField()
    count = serializers.IntegerField()


class QueryStatsSerializer(serializers.Serializer):
    total = serializers.IntegerField()
    answered = serializers.IntegerField()
    insufficient_evidence = serializers.IntegerField()
    failed = serializers.IntegerField()
    failure_rate = serializers.FloatField()
    answer_rate = serializers.FloatField()
    daily = DailyVolumeSerializer(many=True)


class LatencyStatsSerializer(serializers.Serializer):
    samples = serializers.IntegerField()
    p50 = serializers.FloatField(allow_null=True)
    p95 = serializers.FloatField(allow_null=True)
    average = serializers.FloatField(allow_null=True)
    retrieval_average = serializers.FloatField(allow_null=True)
    generation_average = serializers.FloatField(allow_null=True)


class TokenStatsSerializer(serializers.Serializer):
    total = serializers.IntegerField()
    prompt = serializers.IntegerField()
    completion = serializers.IntegerField()
    average_per_query = serializers.FloatField(allow_null=True)


class FeedbackStatsSerializer(serializers.Serializer):
    helpful = serializers.IntegerField()
    not_helpful = serializers.IntegerField()
    total = serializers.IntegerField()
    helpful_rate = serializers.FloatField(allow_null=True)
    by_reason = serializers.DictField(child=serializers.IntegerField())


class DocumentStatsSerializer(serializers.Serializer):
    total = serializers.IntegerField()
    storage_bytes = serializers.IntegerField()
    by_status = serializers.DictField(child=serializers.IntegerField())


class GenerationFailureSerializer(serializers.Serializer):
    briefs = serializers.IntegerField()
    reports = serializers.IntegerField()
    total = serializers.IntegerField()


class WorkspaceAnalyticsSerializer(serializers.Serializer):
    window_days = serializers.IntegerField()
    since = serializers.DateTimeField()
    queries = QueryStatsSerializer()
    latency_ms = LatencyStatsSerializer()
    tokens = TokenStatsSerializer()
    feedback = FeedbackStatsSerializer()
    documents = DocumentStatsSerializer()
    generation_failures = GenerationFailureSerializer()
