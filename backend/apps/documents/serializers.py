from rest_framework import serializers

from .models import Document


class DocumentSerializer(serializers.ModelSerializer):
    workspace_id = serializers.UUIDField(read_only=True)

    class Meta:
        model = Document
        fields = [
            "id",
            "workspace_id",
            "original_filename",
            "mime_type",
            "size_bytes",
            "status",
            "page_count",
            "error_message",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class DocumentUploadSerializer(serializers.Serializer):
    """Only asserts that a file was provided.

    Content validation lives in `documents.validators` so the same rules apply
    to API uploads today and background re-processing later.
    """

    file = serializers.FileField()
