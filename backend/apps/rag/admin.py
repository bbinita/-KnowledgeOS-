from django.contrib import admin

from .models import AnswerCitation, RagQuery


class AnswerCitationInline(admin.TabularInline):
    model = AnswerCitation
    extra = 0
    readonly_fields = (
        "marker",
        "filename",
        "page_start",
        "page_end",
        "rank",
        "score",
        "quote",
    )


@admin.register(RagQuery)
class RagQueryAdmin(admin.ModelAdmin):
    list_display = (
        "question",
        "workspace",
        "status",
        "retrieval_mode",
        "total_tokens",
        "latency_ms",
        "created_at",
    )
    list_filter = ("status", "retrieval_mode")
    search_fields = ("question", "answer", "workspace__name")
    readonly_fields = ("id", "created_at", "updated_at")
    inlines = [AnswerCitationInline]
