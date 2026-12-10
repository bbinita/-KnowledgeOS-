from django.contrib import admin

from .models import AgentRun


@admin.register(AgentRun)
class AgentRunAdmin(admin.ModelAdmin):
    list_display = ("question", "workspace", "status", "total_tokens", "created_at")
    list_filter = ("status",)
    search_fields = ("question", "workspace__name")
    readonly_fields = (
        "workspace",
        "created_by",
        "question",
        "status",
        "max_queries",
        "plan",
        "queries",
        "evidence",
        "answer",
        "citations",
        "model",
        "total_tokens",
        "latency_ms",
        "error_message",
        "started_at",
        "finished_at",
        "created_at",
        "updated_at",
    )
