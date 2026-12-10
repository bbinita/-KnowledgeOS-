from django.contrib import admin

from .models import DocumentBrief, ResearchReport


@admin.register(DocumentBrief)
class DocumentBriefAdmin(admin.ModelAdmin):
    list_display = ("document", "workspace", "status", "total_tokens", "generated_at")
    list_filter = ("status",)
    search_fields = ("document__original_filename", "summary")
    readonly_fields = ("id", "created_at", "updated_at")


@admin.register(ResearchReport)
class ResearchReportAdmin(admin.ModelAdmin):
    list_display = ("title", "workspace", "status", "total_tokens", "created_at")
    list_filter = ("status",)
    search_fields = ("title", "focus")
    readonly_fields = ("id", "created_at", "updated_at")
