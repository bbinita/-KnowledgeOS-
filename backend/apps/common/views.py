from django.core.cache import cache
from django.db import connection
from django.http import Http404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.workspaces.selectors import get_workspace_for_user

from .analytics import build_workspace_analytics
from .dashboard import build_dashboard
from .serializers import (
    DashboardSerializer,
    HealthSerializer,
    WorkspaceAnalyticsSerializer,
)


class HealthView(APIView):
    """Liveness/readiness probe used by deployment tooling."""

    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(responses={200: HealthSerializer, 503: HealthSerializer})
    def get(self, request):
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
            database = "ok"
        except Exception:  # pragma: no cover - only fails when DB is down
            database = "error"

        try:
            cache.set("health:probe", "1", timeout=5)
            cache_ok = cache.get("health:probe") == "1"
            cache_status = "ok" if cache_ok else "error"
        except Exception:  # pragma: no cover - only fails when the cache is down
            cache_status = "error"

        healthy = database == "ok"
        return Response(
            {
                "status": "ok" if healthy else "degraded",
                "database": database,
                "cache": cache_status,
                "version": "0.1.0",
            },
            status=200 if healthy else 503,
        )


class DashboardView(APIView):
    @extend_schema(responses={200: DashboardSerializer})
    def get(self, request):
        return Response(build_dashboard(request.user))


class WorkspaceAnalyticsView(APIView):
    """Answer quality and operations for one workspace, from stored rows."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name="days",
                type=int,
                location=OpenApiParameter.QUERY,
                description="Window in days: 7, 30 or 90. Defaults to 30.",
            )
        ],
        responses={200: WorkspaceAnalyticsSerializer},
    )
    def get(self, request, workspace_id):
        workspace = get_workspace_for_user(request.user, workspace_id)
        if workspace is None:
            raise Http404
        try:
            days = int(request.query_params.get("days", 30))
        except (TypeError, ValueError):
            days = 30
        return Response(build_workspace_analytics(workspace, days=days))
