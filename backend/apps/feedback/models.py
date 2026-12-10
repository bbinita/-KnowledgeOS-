from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.common.models import TimeStampedModel
from apps.conversations.models import Message
from apps.rag.models import RagQuery
from apps.workspaces.models import Workspace


class UserFeedback(TimeStampedModel):
    """One user's judgement of one answer.

    Feedback targets either a one-off RAG query or an assistant message in a
    private conversation. Exactly one target is set. The unique constraints make
    the endpoint an upsert: changing a vote updates the row instead of stacking
    contradictory ones.
    """

    class Rating(models.TextChoices):
        HELPFUL = "helpful", "Helpful"
        NOT_HELPFUL = "not_helpful", "Not helpful"

    class Reason(models.TextChoices):
        WRONG_ANSWER = "wrong_answer", "Wrong answer"
        WRONG_CITATION = "wrong_citation", "Wrong citation"
        MISSING_INFORMATION = "missing_information", "Missing information"
        OTHER = "other", "Other"

    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="feedback")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="feedback",
    )
    rag_query = models.ForeignKey(
        RagQuery,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="feedback",
    )
    message = models.ForeignKey(
        Message,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="feedback",
    )
    rating = models.CharField(max_length=16, choices=Rating.choices)
    reason = models.CharField(max_length=24, choices=Reason.choices, blank=True, default="")
    comment = models.TextField(blank=True, default="")
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "rag_query"],
                name="unique_feedback_per_user_query",
            ),
            models.UniqueConstraint(
                fields=["user", "message"],
                name="unique_feedback_per_user_message",
            ),
            models.CheckConstraint(
                condition=(
                    Q(rag_query__isnull=False, message__isnull=True)
                    | Q(rag_query__isnull=True, message__isnull=False)
                ),
                name="feedback_exactly_one_target",
            ),
        ]
        indexes = [
            models.Index(fields=["workspace", "-created_at"], name="feedback_workspace_idx"),
            models.Index(fields=["rating"], name="feedback_rating_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.user} · {self.rating}"
