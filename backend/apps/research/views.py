from django.http import Http404
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.models import AuditEvent, record_event
from apps.common.throttling import ResearchRateThrottle
from apps.documents.models import Document
from apps.workspaces.selectors import get_workspace_for_user, user_can_edit

from . import services
from .models import DocumentBrief
from .selectors import report_for_workspace
from .serializers import (
    DocumentBriefSerializer,
    ResearchReportCreateSerializer,
    ResearchReportSerializer,
)


def _workspace_or_404(user, workspace_id):
    workspace = get_workspace_for_user(user, workspace_id)
    if workspace is None:
        raise Http404
    return workspace


def _document_or_404(workspace, document_id):
    document = Document.objects.filter(workspace=workspace, pk=document_id).first()
    if document is None:
        raise Http404
    return document


def _require_editor(user, workspace):
    if not user_can_edit(user, workspace):
        raise PermissionDenied("Viewers cannot generate research content.")


class WorkspaceBriefListView(generics.ListAPIView):
    serializer_class = DocumentBriefSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        workspace = _workspace_or_404(self.request.user, self.kwargs["workspace_id"])
        return services.list_briefs(workspace=workspace)


class DocumentBriefView(APIView):
    """Read or regenerate the study pack for one document."""

    permission_classes = [IsAuthenticated]

    def get_throttles(self):
        if self.request.method == "POST":
            return [ResearchRateThrottle()]
        return []

    @extend_schema(responses={200: DocumentBriefSerializer})
    def get(self, request, workspace_id, document_id):
        workspace = _workspace_or_404(request.user, workspace_id)
        document = _document_or_404(workspace, document_id)
        brief = (
            DocumentBrief.objects.select_related("document")
            .filter(workspace=workspace, document=document)
            .first()
        )
        if brief is None:
            raise Http404("No brief has been generated for this document.")
        return Response(DocumentBriefSerializer(brief).data)

    @extend_schema(request=None, responses={202: DocumentBriefSerializer})
    def post(self, request, workspace_id, document_id):
        workspace = _workspace_or_404(request.user, workspace_id)
        _require_editor(request.user, workspace)
        document = _document_or_404(workspace, document_id)
        brief = services.ensure_brief(workspace=workspace, document=document, user=request.user)
        record_event(
            workspace=workspace,
            actor=request.user,
            action=AuditEvent.Action.BRIEF_QUEUED,
            target_type="document_brief",
            target_id=brief.id,
            metadata={"document_id": str(document.id), "filename": document.original_filename},
            request=request,
        )
        return Response(DocumentBriefSerializer(brief).data, status=status.HTTP_202_ACCEPTED)


class WorkspaceReportListCreateView(generics.ListCreateAPIView):
    permission_classes = [IsAuthenticated]

    def get_serializer_class(self):
        if self.request.method == "POST":
            return ResearchReportCreateSerializer
        return ResearchReportSerializer

    def get_throttles(self):
        if self.request.method == "POST":
            return [ResearchRateThrottle()]
        return []

    def get_queryset(self):
        workspace = _workspace_or_404(self.request.user, self.kwargs["workspace_id"])
        return services.list_reports(workspace=workspace)

    @extend_schema(
        request=ResearchReportCreateSerializer, responses={202: ResearchReportSerializer}
    )
    def create(self, request, workspace_id):
        workspace = _workspace_or_404(request.user, workspace_id)
        _require_editor(request.user, workspace)
        payload = ResearchReportCreateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        report = services.create_report(
            workspace=workspace,
            user=request.user,
            title=data["title"],
            focus=data.get("focus", ""),
            document_ids=[str(value) for value in data.get("document_ids", [])] or None,
        )
        record_event(
            workspace=workspace,
            actor=request.user,
            action=AuditEvent.Action.REPORT_QUEUED,
            target_type="research_report",
            target_id=report.id,
            metadata={"title": report.title, "documents": len(report.document_ids)},
            request=request,
        )
        return Response(ResearchReportSerializer(report).data, status=status.HTTP_202_ACCEPTED)


class WorkspaceReportDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: ResearchReportSerializer})
    def get(self, request, workspace_id, report_id):
        workspace = _workspace_or_404(request.user, workspace_id)
        report = report_for_workspace(workspace, report_id)
        if report is None:
            raise Http404
        return Response(ResearchReportSerializer(report).data)

    def delete(self, request, workspace_id, report_id):
        workspace = _workspace_or_404(request.user, workspace_id)
        report = report_for_workspace(workspace, report_id)
        if report is None:
            raise Http404
        record_event(
            workspace=workspace,
            actor=request.user,
            action=AuditEvent.Action.REPORT_DELETED,
            target_type="research_report",
            target_id=report.id,
            metadata={"title": report.title},
            request=request,
        )
        services.delete_report(report=report, user=request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)
