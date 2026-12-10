from django.urls import path

from .views import WorkspaceAskView, WorkspaceQueryListView

urlpatterns = [
    path("workspaces/<uuid:workspace_id>/ask/", WorkspaceAskView.as_view(), name="workspace-ask"),
    path(
        "workspaces/<uuid:workspace_id>/queries/",
        WorkspaceQueryListView.as_view(),
        name="workspace-queries",
    ),
]
