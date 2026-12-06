from django.db.models import Count, Sum

from apps.documents.models import Document
from apps.documents.serializers import DocumentSerializer
from apps.workspaces.selectors import workspaces_for_user


def build_dashboard(user) -> dict:
    """Aggregate the dashboard from real rows.

    No activity table yet: the honest source of "recent activity" in Phase 1 is
    document uploads and workspace creations. Conversations join this feed in
    Phase 3.
    """
    workspaces = workspaces_for_user(user)
    documents = Document.objects.filter(workspace__memberships__user=user).distinct()

    status_counts = {
        row["status"]: row["count"]
        # .order_by() clears Document.Meta.ordering, which would otherwise be
        # added to GROUP BY and produce one row per document instead of per status.
        for row in documents.order_by().values("status").annotate(count=Count("id"))
    }

    recent_documents = list(documents.select_related("workspace").order_by("-created_at")[:5])
    recent_workspaces = list(workspaces.order_by("-created_at")[:3])

    activity = []
    for document in recent_documents:
        activity.append(
            {
                "type": "document.uploaded",
                "at": document.created_at,
                "title": document.original_filename,
                "workspace_id": document.workspace_id,
                "workspace_name": document.workspace.name,
            }
        )
    for workspace in recent_workspaces:
        activity.append(
            {
                "type": "workspace.created",
                "at": workspace.created_at,
                "title": workspace.name,
                "workspace_id": workspace.id,
                "workspace_name": workspace.name,
            }
        )
    activity.sort(key=lambda item: item["at"], reverse=True)

    return {
        "workspace_count": workspaces.count(),
        "document_count": documents.count(),
        "storage_bytes": documents.aggregate(total=Sum("size_bytes"))["total"] or 0,
        "documents_by_status": status_counts,
        "recent_documents": DocumentSerializer(recent_documents, many=True).data,
        "recent_activity": activity[:8],
    }
