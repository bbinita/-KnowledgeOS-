from django.urls import path

from .views import (
    ConversationDetailView,
    ConversationMessageListCreateView,
    WorkspaceConversationListCreateView,
)

urlpatterns = [
    path(
        "workspaces/<uuid:workspace_id>/conversations/",
        WorkspaceConversationListCreateView.as_view(),
        name="workspace-conversations",
    ),
    path(
        "workspaces/<uuid:workspace_id>/conversations/<uuid:pk>/",
        ConversationDetailView.as_view(),
        name="conversation-detail",
    ),
    path(
        "workspaces/<uuid:workspace_id>/conversations/<uuid:pk>/messages/",
        ConversationMessageListCreateView.as_view(),
        name="conversation-messages",
    ),
]
