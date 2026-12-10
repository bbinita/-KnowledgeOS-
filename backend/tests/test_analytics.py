import pytest

from apps.feedback.models import UserFeedback
from apps.rag.models import RagQuery
from apps.research.models import DocumentBrief, GenerationStatus

pytestmark = pytest.mark.django_db


def _make_query(workspace, user, status=RagQuery.Status.ANSWERED, **extra):
    return RagQuery.objects.create(
        workspace=workspace,
        user=user,
        question="seed question",
        answer="Answer [1]." if status == RagQuery.Status.ANSWERED else "",
        status=status,
        **extra,
    )


def _seed(workspace, user):
    _make_query(
        workspace,
        user,
        latency_ms=120,
        retrieval_latency_ms=20,
        generation_latency_ms=100,
        prompt_tokens=100,
        completion_tokens=20,
        total_tokens=120,
    )
    for _ in range(3):
        _make_query(
            workspace,
            user,
            status=RagQuery.Status.FAILED,
            latency_ms=300,
            total_tokens=50,
        )
    _make_query(
        workspace,
        user,
        status=RagQuery.Status.INSUFFICIENT_EVIDENCE,
        latency_ms=90,
    )

    targets = list(RagQuery.objects.filter(workspace=workspace).order_by("created_at"))
    UserFeedback.objects.create(
        workspace=workspace,
        user=user,
        rag_query=targets[0],
        rating=UserFeedback.Rating.HELPFUL,
    )
    UserFeedback.objects.create(
        workspace=workspace,
        user=user,
        rag_query=targets[1],
        rating=UserFeedback.Rating.NOT_HELPFUL,
        reason=UserFeedback.Reason.WRONG_ANSWER,
    )
    UserFeedback.objects.create(
        workspace=workspace,
        user=user,
        rag_query=targets[2],
        rating=UserFeedback.Rating.NOT_HELPFUL,
        reason=UserFeedback.Reason.WRONG_CITATION,
    )


def test_workspace_analytics_reports_stored_traffic(auth_client, workspace, user):
    _seed(workspace, user)

    response = auth_client.get(f"/api/v1/workspaces/{workspace.id}/analytics/?days=7")
    assert response.status_code == 200, response.data
    data = response.data

    assert data["window_days"] == 7
    assert data["queries"]["total"] == 5
    assert data["queries"]["answered"] == 1
    assert data["queries"]["failed"] == 3
    assert data["queries"]["insufficient_evidence"] == 1
    assert data["queries"]["failure_rate"] == pytest.approx(0.6)
    assert data["queries"]["answer_rate"] == pytest.approx(0.2)
    assert data["latency_ms"]["samples"] == 5
    assert data["latency_ms"]["p50"] > 0
    assert data["latency_ms"]["p95"] >= data["latency_ms"]["p50"]
    assert data["tokens"]["total"] == 120 + 50 * 3
    assert data["feedback"]["helpful"] == 1
    assert data["feedback"]["not_helpful"] == 2
    assert data["feedback"]["helpful_rate"] == pytest.approx(1 / 3)
    assert data["feedback"]["by_reason"]["wrong_answer"] == 1
    assert len(data["queries"]["daily"]) == 1


def test_analytics_ignores_other_workspaces_and_rejects_non_members(
    auth_client, other_client, workspace, other_workspace, user, other_user
):
    _seed(workspace, user)
    _seed(other_workspace, other_user)

    response = auth_client.get(f"/api/v1/workspaces/{workspace.id}/analytics/")
    assert response.status_code == 200
    assert response.data["queries"]["total"] == 5

    forbidden = other_client.get(f"/api/v1/workspaces/{workspace.id}/analytics/")
    assert forbidden.status_code == 404


def test_analytics_counts_generation_failures(auth_client, workspace, user, document_factory):
    document = document_factory(
        workspace=workspace, user=user, text="# Note\n\nSome real content here.", ingest=False
    )
    DocumentBrief.objects.create(
        workspace=workspace,
        document=document,
        created_by=user,
        status=GenerationStatus.FAILED,
        error_message="Provider timed out",
    )

    response = auth_client.get(f"/api/v1/workspaces/{workspace.id}/analytics/?days=30")
    assert response.status_code == 200
    assert response.data["generation_failures"]["briefs"] == 1
    assert response.data["generation_failures"]["total"] == 1


def test_dashboard_includes_last_seven_days_activity(auth_client, workspace, user):
    _seed(workspace, user)
    response = auth_client.get("/api/v1/dashboard/")
    assert response.status_code == 200
    assert response.data["queries_7d"] == 5
    assert response.data["failed_queries_7d"] == 3
    assert response.data["helpful_feedback_7d"] == 1
    assert response.data["not_helpful_feedback_7d"] == 2
