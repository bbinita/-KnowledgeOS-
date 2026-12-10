from django.conf import settings
from django.db import models

from apps.common.models import TimeStampedModel
from apps.workspaces.models import Workspace


class Conversation(TimeStampedModel):
    """A private, persistent research chat inside one workspace.

    Conversations belong to the user who created them, not to the workspace:
    membership grants access to sources, not to a colleague's chat history.

    `message_count` is the last sequence number assigned to a message and
    `summary_seq` is the last message folded into `summary`. Those two numbers,
    not timestamps, define the bounded context window and make the rolling
    summary deterministic even when messages share a timestamp.
    """

    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="conversations")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="conversations",
    )
    title = models.CharField(max_length=200)
    summary = models.TextField(blank=True, default="")
    summary_seq = models.PositiveIntegerField(default=0)
    message_count = models.PositiveIntegerField(default=0)
    last_activity_at = models.DateTimeField(auto_now=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-last_activity_at"]
        indexes = [
            models.Index(
                fields=["workspace", "created_by", "-last_activity_at"],
                name="conversation_owner_idx",
            ),
        ]

    def __str__(self) -> str:
        return self.title


class Message(TimeStampedModel):
    """One user question or one assistant answer.

    Assistant messages link to the `RagQuery` that produced them, so citations
    and usage metrics are not duplicated. `seq` is assigned while the
    conversation row is locked, which keeps ordering and context windows stable.
    """

    class Role(models.TextChoices):
        USER = "user", "User"
        ASSISTANT = "assistant", "Assistant"

    class Status(models.TextChoices):
        ANSWERED = "answered", "Answered"
        INSUFFICIENT_EVIDENCE = "insufficient_evidence", "Insufficient evidence"
        FAILED = "failed", "Failed"

    conversation = models.ForeignKey(
        Conversation, on_delete=models.CASCADE, related_name="messages"
    )
    role = models.CharField(max_length=12, choices=Role.choices)
    content = models.TextField()
    seq = models.PositiveIntegerField()
    status = models.CharField(max_length=24, choices=Status.choices, blank=True, default="")
    error_message = models.TextField(blank=True, default="")
    rag_query = models.OneToOneField(
        "rag.RagQuery",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="conversation_message",
    )
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["conversation", "seq"]
        constraints = [
            models.UniqueConstraint(
                fields=["conversation", "seq"], name="unique_message_seq_per_conv"
            ),
        ]
        indexes = [
            models.Index(fields=["conversation", "seq"], name="message_conversation_seq_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.role}: {self.content[:60]}"
