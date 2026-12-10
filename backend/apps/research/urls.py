from django.urls import path

from .views import (
    DocumentBriefView,
    WorkspaceBriefListView,
    WorkspaceReportDetailView,
    WorkspaceReportListCreateView,
)

urlpatterns = [
    path(
        "workspaces/<uuid:workspace_id>/briefs/",
        WorkspaceBriefListView.as_view(),
        name="workspace-briefs",
    ),
    path(
        "workspaces/<uuid:workspace_id>/documents/<uuid:document_id>/brief/",
        DocumentBriefView.as_view(),
        name="document-brief",
    ),
    path(
        "workspaces/<uuid:workspace_id>/reports/",
        WorkspaceReportListCreateView.as_view(),
        name="workspace-reports",
    ),
    path(
        "workspaces/<uuid:workspace_id>/reports/<uuid:report_id>/",
        WorkspaceReportDetailView.as_view(),
        name="workspace-report-detail",
    ),
]
