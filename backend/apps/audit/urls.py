from django.urls import path

from .views import WorkspaceAuditListView

urlpatterns = [
    path(
        "workspaces/<uuid:workspace_id>/audit/",
        WorkspaceAuditListView.as_view(),
        name="workspace-audit",
    ),
]
