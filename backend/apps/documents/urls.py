from django.urls import path

from .views import DocumentDetailView, DocumentDownloadView, WorkspaceDocumentListCreateView

urlpatterns = [
    path(
        "workspaces/<uuid:workspace_id>/documents/",
        WorkspaceDocumentListCreateView.as_view(),
        name="workspace-documents",
    ),
    path("documents/<uuid:pk>/", DocumentDetailView.as_view(), name="document-detail"),
    path("documents/<uuid:pk>/download/", DocumentDownloadView.as_view(), name="document-download"),
]
