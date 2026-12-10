from rest_framework import serializers

from .models import UserFeedback


class FeedbackWriteSerializer(serializers.Serializer):
    rating = serializers.ChoiceField(choices=UserFeedback.Rating.choices)
    reason = serializers.ChoiceField(
        choices=UserFeedback.Reason.choices,
        required=False,
        allow_blank=True,
        default="",
    )
    comment = serializers.CharField(
        required=False, allow_blank=True, max_length=2000, trim_whitespace=True, default=""
    )

    def validate(self, attrs):
        if attrs.get("rating") == UserFeedback.Rating.HELPFUL:
            # A reason describes a problem; it is only meaningful for a downvote.
            attrs["reason"] = ""
        return attrs


class FeedbackSerializer(serializers.ModelSerializer):
    query_id = serializers.UUIDField(source="rag_query_id", read_only=True, allow_null=True)
    message_id = serializers.UUIDField(read_only=True, allow_null=True)

    class Meta:
        model = UserFeedback
        fields = [
            "id",
            "query_id",
            "message_id",
            "rating",
            "reason",
            "comment",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields
