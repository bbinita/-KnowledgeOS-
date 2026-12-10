"""Workspace observability built from stored rows.

Every number here is derived from real `RagQuery`, `UserFeedback`, document and
research rows. There is no synthetic baseline and no extrapolation: if a window
contains no traffic the response says so with zeros, not a placeholder chart.

The module is intentionally read-only. Keeping aggregation out of views means a
dashboard change cannot accidentally bypass workspace scoping.
"""

from datetime import timedelta

from django.db.models import Avg, Count, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from apps.documents.models import Document
from apps.feedback.models import UserFeedback
from apps.rag.models import RagQuery
from apps.research.models import DocumentBrief, GenerationStatus, ResearchReport

SUPPORTED_WINDOWS = {7, 30, 90}
DEFAULT_WINDOW = 30


def _percentile(values: list[int | float], fraction: float) -> float | None:
    """Linear-interpolation percentile over already-fetched values."""
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return float(ordered[0])
    position = fraction * (len(ordered) - 1)
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return float(ordered[lower] * (1 - weight) + ordered[upper] * weight)


def _daily_volume(queryset, since) -> list[dict]:
    rows = (
        queryset.filter(created_at__gte=since)
        .annotate(day=TruncDate("created_at"))
        .values("day")
        .annotate(count=Count("id"))
        .order_by("day")
    )
    return [{"date": row["day"].isoformat(), "count": row["count"]} for row in rows]


def build_workspace_analytics(workspace, *, days: int = DEFAULT_WINDOW) -> dict:
    days = days if days in SUPPORTED_WINDOWS else DEFAULT_WINDOW
    since = timezone.now() - timedelta(days=days)

    queries = RagQuery.objects.filter(workspace=workspace)
    window_queries = queries.filter(created_at__gte=since)

    status_rows = {
        row["status"]: row["count"]
        for row in window_queries.order_by().values("status").annotate(count=Count("id"))
    }
    total_queries = sum(status_rows.values())
    failed = status_rows.get(RagQuery.Status.FAILED, 0)
    answered = status_rows.get(RagQuery.Status.ANSWERED, 0)

    # Latency and token aggregates come from stored provider timings only.
    latency_rows = list(
        window_queries.exclude(latency_ms__isnull=True).values_list(
            "latency_ms", "retrieval_latency_ms", "generation_latency_ms"
        )
    )
    latencies = [row[0] for row in latency_rows]
    retrieval_latencies = [row[1] for row in latency_rows if row[1] is not None]
    generation_latencies = [row[2] for row in latency_rows if row[2] is not None]

    token_totals = window_queries.aggregate(
        total=Sum("total_tokens"),
        prompt=Sum("prompt_tokens"),
        completion=Sum("completion_tokens"),
        average=Avg("total_tokens"),
    )

    feedback = UserFeedback.objects.filter(workspace=workspace, created_at__gte=since)
    feedback_rows = {
        row["rating"]: row["count"]
        for row in feedback.order_by().values("rating").annotate(count=Count("id"))
    }
    helpful = feedback_rows.get(UserFeedback.Rating.HELPFUL, 0)
    not_helpful = feedback_rows.get(UserFeedback.Rating.NOT_HELPFUL, 0)
    rated = helpful + not_helpful
    reasons = {
        row["reason"]: row["count"]
        for row in feedback.exclude(reason="")
        .order_by()
        .values("reason")
        .annotate(count=Count("id"))
    }

    documents = Document.objects.filter(workspace=workspace)
    documents_by_status = {
        row["status"]: row["count"]
        for row in documents.order_by().values("status").annotate(count=Count("id"))
    }

    brief_failures = DocumentBrief.objects.filter(
        workspace=workspace,
        status=GenerationStatus.FAILED,
        created_at__gte=since,
    ).count()
    report_failures = ResearchReport.objects.filter(
        workspace=workspace,
        status=GenerationStatus.FAILED,
        created_at__gte=since,
    ).count()

    return {
        "window_days": days,
        "since": since,
        "queries": {
            "total": total_queries,
            "answered": answered,
            "insufficient_evidence": status_rows.get(RagQuery.Status.INSUFFICIENT_EVIDENCE, 0),
            "failed": failed,
            "failure_rate": (failed / total_queries) if total_queries else 0.0,
            "answer_rate": (answered / total_queries) if total_queries else 0.0,
            "daily": _daily_volume(queries, since),
        },
        "latency_ms": {
            "samples": len(latencies),
            "p50": _percentile(latencies, 0.50),
            "p95": _percentile(latencies, 0.95),
            "average": (sum(latencies) / len(latencies)) if latencies else None,
            "retrieval_average": (
                sum(retrieval_latencies) / len(retrieval_latencies) if retrieval_latencies else None
            ),
            "generation_average": (
                sum(generation_latencies) / len(generation_latencies)
                if generation_latencies
                else None
            ),
        },
        "tokens": {
            "total": token_totals["total"] or 0,
            "prompt": token_totals["prompt"] or 0,
            "completion": token_totals["completion"] or 0,
            "average_per_query": token_totals["average"],
        },
        "feedback": {
            "helpful": helpful,
            "not_helpful": not_helpful,
            "total": rated,
            "helpful_rate": (helpful / rated) if rated else None,
            "by_reason": reasons,
        },
        "documents": {
            "total": documents.count(),
            "storage_bytes": documents.aggregate(total=Sum("size_bytes"))["total"] or 0,
            "by_status": documents_by_status,
        },
        "generation_failures": {
            "briefs": brief_failures,
            "reports": report_failures,
            "total": brief_failures + report_failures,
        },
    }


def build_platform_snapshot() -> dict:
    """Small global snapshot for the health/status surface.

    Deliberately excludes user content. It answers "is the system working?"
    rather than "what are people asking?".
    """
    since = timezone.now() - timedelta(days=1)
    return {
        "queries_24h": RagQuery.objects.filter(created_at__gte=since).count(),
        "failed_queries_24h": RagQuery.objects.filter(
            created_at__gte=since, status=RagQuery.Status.FAILED
        ).count(),
        "documents_processing": Document.objects.filter(
            status__in=[
                Document.Status.QUEUED,
                Document.Status.EXTRACTING,
                Document.Status.CHUNKING,
                Document.Status.EMBEDDING,
            ]
        ).count(),
        "queued_briefs": DocumentBrief.objects.filter(
            status__in=[GenerationStatus.QUEUED, GenerationStatus.RUNNING]
        ).count(),
        "queued_reports": ResearchReport.objects.filter(
            status__in=[GenerationStatus.QUEUED, GenerationStatus.RUNNING]
        ).count(),
    }


__all__ = [
    "SUPPORTED_WINDOWS",
    "DEFAULT_WINDOW",
    "build_workspace_analytics",
    "build_platform_snapshot",
]
