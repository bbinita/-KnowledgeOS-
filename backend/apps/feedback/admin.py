from django.contrib import admin

from .models import UserFeedback


@admin.register(UserFeedback)
class UserFeedbackAdmin(admin.ModelAdmin):
    list_display = ("user", "workspace", "rating", "reason", "created_at")
    list_filter = ("rating", "reason")
    search_fields = ("user__email", "workspace__name", "comment")
    readonly_fields = ("id", "created_at", "updated_at")
