from rest_framework import serializers

from .models import Workspace
from .selectors import membership_for


class WorkspaceSerializer(serializers.ModelSerializer):
    """Read representation used by list/detail endpoints."""

    document_count = serializers.SerializerMethodField()
    role = serializers.SerializerMethodField()

    class Meta:
        model = Workspace
        fields = ["id", "name", "description", "document_count", "role", "created_at", "updated_at"]
        read_only_fields = fields

    def get_document_count(self, obj) -> int:
        # `document_count` is annotated by the selector; fall back for freshly
        # created objects that were not fetched through it. Avoid passing
        # obj.documents.count() as getattr's default — it would run eagerly and
        # turn the list endpoint into an N+1 query.
        annotated = getattr(obj, "document_count", None)
        if annotated is not None:
            return annotated
        return obj.documents.count()

    def get_role(self, obj) -> str | None:
        annotated = getattr(obj, "role", None)
        if annotated:
            return annotated
        request = self.context.get("request")
        if request is None:
            return None
        membership = membership_for(request.user, obj)
        return membership.role if membership else None


class WorkspaceWriteSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120)
    description = serializers.CharField(required=False, allow_blank=True, default="")

    def validate_name(self, value: str) -> str:
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Workspace name cannot be empty.")
        return value
