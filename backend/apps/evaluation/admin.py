from django.contrib import admin

from .models import EvaluationRun


@admin.register(EvaluationRun)
class EvaluationRunAdmin(admin.ModelAdmin):
    list_display = ("dataset_name", "status", "created_at", "finished_at")
    list_filter = ("status",)
    readonly_fields = (
        "dataset_name",
        "status",
        "created_by",
        "config",
        "retrieval_metrics",
        "answer_metrics",
        "per_question",
        "error_message",
        "started_at",
        "finished_at",
        "created_at",
        "updated_at",
    )
