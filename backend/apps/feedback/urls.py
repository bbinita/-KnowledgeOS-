from django.urls import path

from .views import MessageFeedbackView, QueryFeedbackView

urlpatterns = [
    path(
        "workspaces/<uuid:workspace_id>/queries/<uuid:query_id>/feedback/",
        QueryFeedbackView.as_view(),
        name="query-feedback",
    ),
    path(
        "workspaces/<uuid:workspace_id>/messages/<uuid:message_id>/feedback/",
        MessageFeedbackView.as_view(),
        name="message-feedback",
    ),
]
