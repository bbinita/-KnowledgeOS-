from django.urls import path

from .views import EvaluationRunDetailView, EvaluationRunListView

urlpatterns = [
    path("evaluation/runs/", EvaluationRunListView.as_view(), name="evaluation-runs"),
    path(
        "evaluation/runs/<uuid:pk>/",
        EvaluationRunDetailView.as_view(),
        name="evaluation-run-detail",
    ),
]
