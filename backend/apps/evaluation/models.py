from django.conf import settings
from django.db import models

from apps.common.models import TimeStampedModel


class EvaluationRun(TimeStampedModel):
    """One stored evaluation of retrieval and answer quality.

    Metrics are written by the `evaluate_quality` management command from real
    retrieval and provider calls. A run is an immutable measurement artifact:
    it is never edited after it completes, so reported numbers can be traced to
    a stored row and a configuration snapshot.
    """

    class Status(models.TextChoices):
        RUNNING = "running", "Running"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"

    dataset_name = models.CharField(max_length=200)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.RUNNING)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="evaluation_runs",
    )
    config = models.JSONField(default=dict, blank=True)
    retrieval_metrics = models.JSONField(default=dict, blank=True)
    answer_metrics = models.JSONField(default=dict, blank=True)
    per_question = models.JSONField(default=list, blank=True)
    error_message = models.TextField(blank=True, default="")
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["-created_at"], name="evaluation_created_idx"),
            models.Index(fields=["status"], name="evaluation_status_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.dataset_name} · {self.status}"
