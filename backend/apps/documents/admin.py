from django.contrib import admin

from .models import Document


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
