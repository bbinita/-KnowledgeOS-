"""Append-only audit trail for workspace-scoped mutations.

Audit events are readable by the workspace owner. They deliberately store
object identifiers and action names, never document text, chat content or
provider credentials.
"""

import logging

from django.conf import settings
from django.db import models

from apps.common.models import TimeStampedModel
from apps.workspaces.models import Workspace

logger = logging.getLogger("apps.audit")


class AuditEvent(TimeStampedModel):
    class Action(models.TextChoices):
        WORKSPACE_CREATED = "workspace.created", "Workspace created"
        WORKSPACE_UPDATED = "workspace.updated", "Workspace updated"
        WORKSPACE_DELETED = "workspace.deleted", "Workspace deleted"
        DOCUMENT_UPLOADED = "document.uploaded", "Document uploaded"
        DOCUMENT_DELETED = "document.deleted", "Document deleted"
        DOCUMENT_DOWNLOADED = "document.downloaded", "Document downloaded"
        CONVERSATION_CREATED = "conversation.created", "Conversation created"
        CONVERSATION_DELETED = "conversation.deleted", "Conversation deleted"
        BRIEF_QUEUED = "brief.queued", "Study pack queued"
        REPORT_QUEUED = "report.queued", "Report queued"
        REPORT_DELETED = "report.deleted", "Report deleted"
        AGENT_QUEUED = "agent.queued", "Research agent run queued"
        FEEDBACK_SUBMITTED = "feedback.submitted", "Feedback submitted"

    workspace = models.ForeignKey(
        Workspace,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_events",
    )
    # Snapshots survive workspace deletion; the FK is only for scoped queries.
    workspace_name = models.CharField(max_length=120, blank=True, default="")
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_events",
    )
    actor_email = models.CharField(max_length=254, blank=True, default="")
    action = models.CharField(max_length=64, choices=Action.choices)
    target_type = models.CharField(max_length=64, blank=True, default="")
    target_id = models.CharField(max_length=64, blank=True, default="")
    metadata = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["workspace", "-created_at"], name="audit_workspace_created_idx"),
            models.Index(fields=["action"], name="audit_action_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.action} · {self.workspace_name or '—'}"


def record_event(
    *,
    workspace=None,
    actor=None,
    action: str,
    target_type: str = "",
    target_id: str = "",
    metadata: dict | None = None,
    request=None,
):
    """Write one event. Audit failures must never break the user action itself."""
    try:
        return AuditEvent.objects.create(
            workspace=workspace,
            workspace_name=getattr(workspace, "name", "")[:120],
            actor=actor if getattr(actor, "pk", None) else None,
            actor_email=getattr(actor, "email", "")[:254],
            action=action,
            target_type=target_type[:64],
            target_id=str(target_id)[:64],
            metadata=metadata or {},
            ip_address=_client_ip(request),
        )
    except Exception:  # pragma: no cover - defensive: auditing is not critical path
        logger.exception("audit.record_failed", extra={"action": action})
        return None


def _client_ip(request):
    if request is None:
        return None
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded:
        return forwarded.split(",")[0].strip()[:45] or None
    return request.META.get("REMOTE_ADDR")
