from django.urls import path

from .views import WorkspaceDetailView, WorkspaceListCreateView

urlpatterns = [
    path("workspaces/", WorkspaceListCreateView.as_view(), name="workspace-list"),
    path("workspaces/<uuid:pk>/", WorkspaceDetailView.as_view(), name="workspace-detail"),
]
