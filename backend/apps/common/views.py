from django.db import connection
from drf_spectacular.utils import extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .dashboard import build_dashboard
from .serializers import DashboardSerializer, HealthSerializer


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

        healthy = database == "ok"
        return Response(
            {
                "status": "ok" if healthy else "degraded",
                "database": database,
                "version": "0.1.0",
            },
            status=200 if healthy else 503,
        )


class DashboardView(APIView):
    @extend_schema(responses={200: DashboardSerializer})
    def get(self, request):
        return Response(build_dashboard(request.user))
