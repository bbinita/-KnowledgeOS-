from django.urls import path

from .views import AgentRunCreateView, AgentRunDetailView, AgentRunListView

urlpatterns = [
    path(
        "workspaces/<uuid:workspace_id>/agent/",
        AgentRunListView.as_view(),
        name="workspace-agent-runs",
    ),
    path(
        "workspaces/<uuid:workspace_id>/agent/run/",
        AgentRunCreateView.as_view(),
        name="workspace-agent-run",
    ),
    path(
        "workspaces/<uuid:workspace_id>/agent/<uuid:run_id>/",
        AgentRunDetailView.as_view(),
        name="workspace-agent-run-detail",
    ),
]
