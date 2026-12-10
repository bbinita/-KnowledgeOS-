from django.contrib import admin

from .models import AuditEvent


@admin.register(AuditEvent)
class AuditEventAdmin(admin.ModelAdmin):
    list_display = ("action", "workspace_name", "actor_email", "created_at")
    list_filter = ("action",)
    search_fields = ("workspace_name", "actor_email", "target_id")
    readonly_fields = (
        "workspace",
        "workspace_name",
        "actor",
        "actor_email",
        "action",
        "target_type",
        "target_id",
        "metadata",
        "ip_address",
        "created_at",
        "updated_at",
    )
