from rest_framework import serializers

from apps.documents.serializers import DocumentSerializer


class HealthSerializer(serializers.Serializer):
    status = serializers.CharField()
    database = serializers.CharField()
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
