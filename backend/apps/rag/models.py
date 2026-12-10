from django.conf import settings
from django.db import models

from apps.common.models import TimeStampedModel
from apps.documents.models import Document, DocumentChunk
from apps.workspaces.models import Workspace


class RagQuery(TimeStampedModel):
    """One grounded question, its answer and the operational facts around it.

    Persisting failures as well as answers matters: "the model was rate limited"
    and "there was no evidence" are different product states, and Phase 4 will
    measure both. Token counts come from the provider response, not estimates.
    """

    class Status(models.TextChoices):
        ANSWERED = "answered", "Answered"
        INSUFFICIENT_EVIDENCE = "insufficient_evidence", "Insufficient evidence"
        FAILED = "failed", "Failed"

    class RetrievalMode(models.TextChoices):
        HYBRID = "hybrid", "Hybrid (vector + full-text)"
        SEMANTIC = "semantic", "Semantic only"
        KEYWORD = "keyword", "Keyword only"

    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="queries")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="rag_queries",
    )
    question = models.TextField()
    answer = models.TextField(blank=True, default="")
    status = models.CharField(max_length=24, choices=Status.choices)
    retrieval_mode = models.CharField(
        max_length=16,
        choices=RetrievalMode.choices,
        default=RetrievalMode.HYBRID,
    )
    model = models.CharField(max_length=120, blank=True, default="")
    embedding_model = models.CharField(max_length=120, blank=True, default="")
    latency_ms = models.PositiveIntegerField(null=True, blank=True)
    retrieval_latency_ms = models.PositiveIntegerField(null=True, blank=True)
    generation_latency_ms = models.PositiveIntegerField(null=True, blank=True)
    prompt_tokens = models.PositiveIntegerField(null=True, blank=True)
    completion_tokens = models.PositiveIntegerField(null=True, blank=True)
    total_tokens = models.PositiveIntegerField(null=True, blank=True)
    retrieved_chunk_count = models.PositiveIntegerField(default=0)
    error_message = models.TextField(blank=True, default="")
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["workspace", "-created_at"], name="ragquery_workspace_created_idx"
            ),
        ]

    def __str__(self) -> str:
        return self.question[:80]


class AnswerCitation(TimeStampedModel):
    """A validated citation to a real chunk.

    Snapshot fields (`filename`, `page_*`, `quote`) keep the citation readable
    even if the source document is later deleted. The chunk FK is for inspection
    and evaluation, not for rendering.
    """

    query = models.ForeignKey(RagQuery, on_delete=models.CASCADE, related_name="citations")
    chunk = models.ForeignKey(
        DocumentChunk,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="answer_citations",
    )
    document = models.ForeignKey(
        Document,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="answer_citations",
    )
    marker = models.PositiveIntegerField()
    filename = models.CharField(max_length=255)
    chunk_index = models.PositiveIntegerField()
    page_start = models.PositiveIntegerField(null=True, blank=True)
    page_end = models.PositiveIntegerField(null=True, blank=True)
    quote = models.TextField()
    rank = models.PositiveIntegerField()
    score = models.FloatField(default=0.0)

    class Meta:
        ordering = ["marker"]
        constraints = [
            models.UniqueConstraint(fields=["query", "marker"], name="unique_citation_marker"),
        ]

    def __str__(self) -> str:
        return f"[{self.marker}] {self.filename}"
