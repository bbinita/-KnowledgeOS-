import logging

from django.http import FileResponse, Http404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.workspaces.selectors import get_workspace_for_user, user_can_edit

from . import services
from .selectors import documents_for_user, documents_for_workspace, filter_documents
from .serializers import DocumentSerializer, DocumentUploadSerializer
from .storage import document_storage

logger = logging.getLogger("apps.documents")


@extend_schema(request=DocumentUploadSerializer, responses={201: DocumentSerializer})
class WorkspaceDocumentListCreateView(generics.ListCreateAPIView):
    """List or upload documents inside one workspace."""

    serializer_class = DocumentSerializer
    permission_classes = [IsAuthenticated]

    def get_workspace(self):
        workspace = get_workspace_for_user(self.request.user, self.kwargs["workspace_id"])
        if workspace is None:
            # 404 rather than 403: do not reveal that a workspace exists.
            raise Http404
        return workspace

    def get_queryset(self):
        queryset = documents_for_workspace(self.get_workspace())
        return filter_documents(
            queryset,
            search=self.request.query_params.get("search"),
            status=self.request.query_params.get("status"),
            ordering=self.request.query_params.get("ordering"),
        )

    def create(self, request, *args, **kwargs):
        workspace = self.get_workspace()
        if not user_can_edit(request.user, workspace):
            raise PermissionDenied("Editor access is required to upload documents.")

        payload = DocumentUploadSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        document = services.upload_document(
            workspace=workspace, user=request.user, file=payload.validated_data["file"]
        )
        return Response(DocumentSerializer(document).data, status=status.HTTP_201_CREATED)


@extend_schema(responses={200: DocumentSerializer})
class DocumentDetailView(generics.RetrieveDestroyAPIView):
    serializer_class = DocumentSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return documents_for_user(self.request.user)

    def perform_destroy(self, instance):
        if not user_can_edit(self.request.user, instance.workspace):
            raise PermissionDenied("Editor access is required to delete documents.")
        services.delete_document(instance)


class DocumentDownloadView(APIView):
    """Authorized download. The media directory is never exposed directly."""

    permission_classes = [IsAuthenticated]

    @extend_schema(responses={(200, "application/octet-stream"): OpenApiTypes.BINARY})
    def get(self, request, pk):
        document = documents_for_user(request.user).filter(pk=pk).first()
        if document is None:
            raise Http404
        if not document_storage.exists(document.storage_key):
            logger.error(
                "document.file_missing",
                extra={"document_id": str(document.id), "storage_key": document.storage_key},
            )
            raise Http404("The stored file is missing.")

        response = FileResponse(
            open(document_storage.path(document.storage_key), "rb"),
            as_attachment=True,
            filename=document.original_filename,
            content_type=document.mime_type,
        )
        response["X-Content-Type-Options"] = "nosniff"
        return response
