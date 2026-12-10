from django.contrib import admin

from .models import Document, DocumentChunk


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ("original_filename", "workspace", "status", "size_bytes", "created_at")
    list_filter = ("status", "mime_type")
    search_fields = ("original_filename", "workspace__name", "uploaded_by__email")
    readonly_fields = (
        "id",
        "checksum_sha256",
        "storage_key",
        "created_at",
        "updated_at",
        "processed_at",
    )


@admin.register(DocumentChunk)
class DocumentChunkAdmin(admin.ModelAdmin):
    list_display = (
        "document",
        "chunk_index",
        "page_start",
        "page_end",
        "token_count",
        "embedding_model",
    )
    list_filter = ("embedding_model",)
    search_fields = ("document__original_filename", "content")
    readonly_fields = ("id", "content_tsv", "created_at", "updated_at")
    raw_id_fields = ("document", "workspace")
