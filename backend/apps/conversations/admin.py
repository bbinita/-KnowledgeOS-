from django.contrib import admin

from .models import Conversation, Message


class MessageInline(admin.TabularInline):
    model = Message
    extra = 0
    fields = ("seq", "role", "status", "content", "rag_query", "created_at")
    readonly_fields = fields
    ordering = ("seq",)
    show_change_link = True


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "workspace",
        "created_by",
        "message_count",
        "summary_seq",
        "last_activity_at",
    )
    search_fields = ("title", "summary", "workspace__name", "created_by__email")
    list_filter = ("workspace",)
    readonly_fields = ("id", "created_at", "updated_at", "message_count", "summary_seq")
    inlines = [MessageInline]


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ("conversation", "seq", "role", "status", "created_at")
    list_filter = ("role", "status")
    search_fields = ("content", "conversation__title")
    readonly_fields = ("id", "created_at", "updated_at")
