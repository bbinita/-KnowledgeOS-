from rest_framework import serializers

from .models import DocumentBrief, ResearchReport


class ResearchCitationSerializer(serializers.Serializer):
    marker = serializers.IntegerField()
    chunk_id = serializers.CharField(allow_null=True)
    document_id = serializers.CharField(allow_null=True)
    filename = serializers.CharField()
    chunk_index = serializers.IntegerField()
    page_start = serializers.IntegerField(allow_null=True)
    page_end = serializers.IntegerField(allow_null=True)
    quote = serializers.CharField()


class DocumentBriefSerializer(serializers.ModelSerializer):
    document_id = serializers.UUIDField(read_only=True)
    filename = serializers.CharField(source="document.original_filename", read_only=True)
    citations = ResearchCitationSerializer(many=True, read_only=True)

    class Meta:
        model = DocumentBrief
        fields = [
            "id",
            "document_id",
            "filename",
            "status",
            "summary",
            "sections",
            "key_findings",
            "glossary",
            "flashcards",
            "quiz",
            "citations",
            "model",
            "total_tokens",
            "error_message",
            "metadata",
            "generated_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class ResearchReportSerializer(serializers.ModelSerializer):
    created_by = serializers.UUIDField(source="created_by_id", read_only=True)
    citations = ResearchCitationSerializer(many=True, read_only=True)

    class Meta:
        model = ResearchReport
        fields = [
            "id",
            "title",
            "focus",
            "created_by",
            "document_ids",
            "status",
            "sections",
            "citations",
            "model",
            "total_tokens",
            "error_message",
            "metadata",
            "generated_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class ResearchReportCreateSerializer(serializers.Serializer):
    title = serializers.CharField(min_length=3, max_length=200, trim_whitespace=True)
    focus = serializers.CharField(
        required=False, allow_blank=True, max_length=1000, trim_whitespace=True
    )
    document_ids = serializers.ListField(
        child=serializers.UUIDField(),
        required=False,
        allow_empty=False,
        max_length=20,
    )
