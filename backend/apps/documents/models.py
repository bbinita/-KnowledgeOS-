from django.conf import settings
from django.db import models

from apps.common.models import TimeStampedModel
from apps.workspaces.models import Workspace


class Document(TimeStampedModel):
    """An uploaded file plus its lifecycle state.

    Phase 1 stops at `uploaded`. The remaining statuses describe the ingestion
    pipeline that Phase 2 will drive through Celery; they exist now so the API
    contract does not change when processing is added.
    """

    class Status(models.TextChoices):
        UPLOADED = "uploaded", "Uploaded"
        QUEUED = "queued", "Queued"
        EXTRACTING = "extracting", "Extracting text"
        CHUNKING = "chunking", "Chunking"
        EMBEDDING = "embedding", "Embedding"
        READY = "ready", "Ready"
        FAILED = "failed", "Failed"

    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="documents")
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="uploaded_documents",
    )
    original_filename = models.CharField(max_length=255)
    storage_key = models.CharField(max_length=512, unique=True)
    mime_type = models.CharField(max_length=100)
    size_bytes = models.PositiveBigIntegerField()
    checksum_sha256 = models.CharField(max_length=64)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.UPLOADED)
    page_count = models.PositiveIntegerField(null=True, blank=True)
    error_message = models.TextField(blank=True, default="")
    metadata = models.JSONField(default=dict, blank=True)
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["workspace", "-created_at"], name="document_workspace_created_idx"
            ),
            models.Index(fields=["status"], name="document_status_idx"),
        ]
        constraints = [
            # Same bytes uploaded twice in one workspace is almost always a
            # mistake (or a retry); reject it instead of paying to embed twice.
            models.UniqueConstraint(
                fields=["workspace", "checksum_sha256"],
                name="unique_document_checksum_per_workspace",
            ),
        ]

    def __str__(self) -> str:
        return self.original_filename

    @property
    def extension(self) -> str:
        return (
            self.original_filename.rsplit(".", 1)[-1].lower()
            if "." in self.original_filename
            else ""
        )
