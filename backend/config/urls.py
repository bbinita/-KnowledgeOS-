from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.common.views import DashboardView, HealthView, WorkspaceAnalyticsView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/health/", HealthView.as_view(), name="health"),
    path("api/v1/dashboard/", DashboardView.as_view(), name="dashboard"),
    path(
        "api/v1/workspaces/<uuid:workspace_id>/analytics/",
        WorkspaceAnalyticsView.as_view(),
        name="workspace-analytics",
    ),
    path("api/v1/auth/", include("apps.accounts.urls")),
    path("api/v1/", include("apps.workspaces.urls")),
    path("api/v1/", include("apps.documents.urls")),
    path("api/v1/", include("apps.rag.urls")),
    path("api/v1/", include("apps.conversations.urls")),
    path("api/v1/", include("apps.research.urls")),
    path("api/v1/", include("apps.evaluation.urls")),
    path("api/v1/", include("apps.feedback.urls")),
    path("api/v1/", include("apps.audit.urls")),
    path("api/v1/", include("apps.agent.urls")),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
]
