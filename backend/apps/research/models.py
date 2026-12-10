from django.conf import settings
from django.db import models

from apps.common.models import TimeStampedModel
from apps.documents.models import Document
from apps.workspaces.models import Workspace


class GenerationStatus(models.TextChoices):
    QUEUED = "queued", "Queued"
    RUNNING = "running", "Running"
    READY = "ready", "Ready"
    FAILED = "failed", "Failed"


class DocumentBrief(TimeStampedModel):
    """AI-derived study pack for one document.

    The work is asynchronous because a long PDF needs several bounded LLM calls
    (map-reduce). Every generated string is citation-checked against the chunks
    that were actually sent, and the snapshots in `citations` keep the evidence
    readable if the document is later deleted or re-ingested.
    """

    document = models.OneToOneField(Document, on_delete=models.CASCADE, related_name="brief")
    workspace = models.ForeignKey(
        Workspace, on_delete=models.CASCADE, related_name="document_briefs"
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="document_briefs",
    )
    status = models.CharField(
        max_length=16, choices=GenerationStatus.choices, default=GenerationStatus.QUEUED
    )
    summary = models.TextField(blank=True, default="")
    sections = models.JSONField(default=list, blank=True)
    key_findings = models.JSONField(default=list, blank=True)
    glossary = models.JSONField(default=list, blank=True)
    flashcards = models.JSONField(default=list, blank=True)
    quiz = models.JSONField(default=list, blank=True)
    citations = models.JSONField(default=list, blank=True)
    model = models.CharField(max_length=120, blank=True, default="")
    total_tokens = models.PositiveIntegerField(null=True, blank=True)
    error_message = models.TextField(blank=True, default="")
    metadata = models.JSONField(default=dict, blank=True)
    generated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-updated_at"]
        indexes = [
            models.Index(fields=["workspace", "status"], name="brief_workspace_status_idx"),
        ]

    def __str__(self) -> str:
        return f"Brief: {self.document.original_filename}"


class ResearchReport(TimeStampedModel):
    """A structured, cited report across one or more documents.

    `document_ids` is a snapshot of the intended sources, not a foreign key:
    reports remain readable if a document is deleted, and the citation
    snapshots keep the evidence trail.
    """

    class Section(models.TextChoices):
        INTRODUCTION = "introduction", "Introduction"
        FINDINGS = "findings", "Findings"
        CONCEPTS = "concepts", "Concepts"
        COMPARISONS = "comparisons", "Comparisons"
        EVIDENCE = "evidence", "Evidence"
        LIMITATIONS = "limitations", "Limitations"
        CONCLUSION = "conclusion", "Conclusion"

    workspace = models.ForeignKey(
        Workspace, on_delete=models.CASCADE, related_name="research_reports"
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="research_reports",
    )
    title = models.CharField(max_length=200)
    focus = models.TextField(blank=True, default="")
    document_ids = models.JSONField(default=list, blank=True)
    status = models.CharField(
        max_length=16, choices=GenerationStatus.choices, default=GenerationStatus.QUEUED
    )
    sections = models.JSONField(default=dict, blank=True)
    citations = models.JSONField(default=list, blank=True)
    model = models.CharField(max_length=120, blank=True, default="")
    total_tokens = models.PositiveIntegerField(null=True, blank=True)
    error_message = models.TextField(blank=True, default="")
    metadata = models.JSONField(default=dict, blank=True)
    generated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["workspace", "status"], name="report_workspace_status_idx"),
        ]

    def __str__(self) -> str:
        return self.title
