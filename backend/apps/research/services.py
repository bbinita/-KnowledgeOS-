import logging
from uuid import UUID

from django.db import transaction
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.documents.models import Document
from apps.workspaces.models import WorkspaceMembership

from .models import DocumentBrief, GenerationStatus, ResearchReport
from .selectors import briefs_for_workspace, reports_for_workspace

logger = logging.getLogger("apps.research")

MAX_REPORT_DOCUMENTS = 20


def ensure_brief(*, workspace, document: Document, user) -> DocumentBrief:
    """Create or reset a brief and queue generation after commit."""
    if document.workspace_id != workspace.id:
        raise ValidationError({"document": ["This document is not in the workspace."]})
    if document.status != Document.Status.READY:
        raise ValidationError({"document": ["Only processed documents can be summarized."]})

    brief, _ = DocumentBrief.objects.update_or_create(
        document=document,
        defaults={
            "workspace": workspace,
            "created_by": user,
            "status": GenerationStatus.QUEUED,
            "error_message": "",
        },
    )
    _queue_brief(brief)
    logger.info(
        "research.brief.queued",
        extra={"brief_id": str(brief.id), "document_id": str(document.id)},
    )
    return brief


def create_report(
    *,
    workspace,
    user,
    title: str,
    focus: str = "",
    document_ids: list[str] | None = None,
) -> ResearchReport:
    documents = _resolve_documents(workspace, document_ids)
    if not documents:
        ready = Document.objects.filter(workspace=workspace, status=Document.Status.READY).exists()
        raise ValidationError(
            {
                "document_ids": [
                    "No processed documents are available. Upload and ingest a document first."
                    if not ready
                    else "Select at least one processed document."
                ]
            }
        )
    report = ResearchReport.objects.create(
        workspace=workspace,
        created_by=user,
        title=title.strip()[:200],
        focus=focus.strip(),
        document_ids=[str(document.id) for document in documents],
        status=GenerationStatus.QUEUED,
    )
    _queue_report(report)
    logger.info(
        "research.report.queued",
        extra={"report_id": str(report.id), "documents": len(documents)},
    )
    return report


def delete_report(*, report: ResearchReport, user) -> None:
    membership = WorkspaceMembership.objects.filter(workspace=report.workspace, user=user).first()
    is_owner = membership is not None and membership.role == WorkspaceMembership.Role.OWNER
    if report.created_by_id != user.id and not is_owner:
        raise PermissionDenied("Only the report author or the workspace owner can delete it.")
    report.delete()


def list_briefs(*, workspace):
    return briefs_for_workspace(workspace)


def list_reports(*, workspace):
    return reports_for_workspace(workspace)


def _resolve_documents(workspace, document_ids: list[str] | None) -> list[Document]:
    queryset = Document.objects.filter(workspace=workspace, status=Document.Status.READY).order_by(
        "original_filename"
    )
    if document_ids:
        valid: list[UUID] = []
        for raw in document_ids:
            try:
                valid.append(UUID(str(raw)))
            except (ValueError, TypeError):
                raise ValidationError({"document_ids": ["One or more ids are invalid."]}) from None
        queryset = queryset.filter(id__in=valid)
    documents = list(queryset[:MAX_REPORT_DOCUMENTS])
    if document_ids and len(documents) != len({str(value) for value in document_ids}):
        raise ValidationError(
            {
                "document_ids": [
                    "Every selected document must exist in this workspace and be processed."
                ]
            }
        )
    return documents


def _queue_brief(brief: DocumentBrief) -> None:
    from .tasks import generate_document_brief_task

    transaction.on_commit(lambda: generate_document_brief_task.delay(str(brief.id)))


def _queue_report(report: ResearchReport) -> None:
    from .tasks import generate_research_report_task

    transaction.on_commit(lambda: generate_research_report_task.delay(str(report.id)))
