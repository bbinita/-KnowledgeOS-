from django.db.models import Q

from .models import Document

ORDERING_WHITELIST = {
    "created_at",
    "-created_at",
    "original_filename",
    "-original_filename",
    "size_bytes",
    "-size_bytes",
}


def documents_for_workspace(workspace):
    return Document.objects.filter(workspace=workspace)


def documents_for_user(user):
    return Document.objects.filter(workspace__memberships__user=user).distinct()


def get_document_for_user(user, document_id):
    return documents_for_user(user).filter(pk=document_id).first()


def filter_documents(
    queryset, *, search: str | None = None, status: str | None = None, ordering: str | None = None
):
    if search:
        queryset = queryset.filter(Q(original_filename__icontains=search.strip()))
    if status and status in Document.Status.values:
        queryset = queryset.filter(status=status)
    if ordering in ORDERING_WHITELIST:
        queryset = queryset.order_by(ordering)
    else:
        queryset = queryset.order_by("-created_at")
    return queryset
