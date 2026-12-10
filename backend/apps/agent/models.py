from django.conf import settings
from django.db import models

from apps.common.models import TimeStampedModel
from apps.workspaces.models import Workspace


class AgentRun(TimeStampedModel):
    """One bounded plan → search → collect → report run.

    The loop is deliberately fixed, not autonomous: the model may propose search
    queries (bounded by `max_queries`), retrieval is executed by the server, and
    a single synthesis call produces the answer. There is no unbounded "keep
    thinking" loop, so cost and latency have a known ceiling.

    Every intermediate artifact is stored so a run can be audited after the
    fact: which queries were planned, which chunks were used, and which
    citations the final answer actually contained.
    """

    class Status(models.TextChoices):
        QUEUED = "queued", "Queued"
        RUNNING = "running", "Running"
        READY = "ready", "Ready"
        INSUFFICIENT_EVIDENCE = "insufficient_evidence", "Insufficient evidence"
        FAILED = "failed", "Failed"

    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="agent_runs")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="agent_runs",
    )
    question = models.TextField()
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.QUEUED)
    max_queries = models.PositiveSmallIntegerField(default=4)
    plan = models.JSONField(default=dict, blank=True)
    queries = models.JSONField(default=list, blank=True)
    evidence = models.JSONField(default=list, blank=True)
    answer = models.TextField(blank=True, default="")
    citations = models.JSONField(default=list, blank=True)
    model = models.CharField(max_length=120, blank=True, default="")
    total_tokens = models.PositiveIntegerField(null=True, blank=True)
    latency_ms = models.PositiveIntegerField(null=True, blank=True)
    error_message = models.TextField(blank=True, default="")
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["workspace", "-created_at"], name="agent_workspace_created_idx"),
            models.Index(fields=["status"], name="agent_status_idx"),
        ]

    def __str__(self) -> str:
        return self.question[:80]
