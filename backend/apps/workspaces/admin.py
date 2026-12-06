from django.contrib import admin

from .models import Workspace, WorkspaceMembership


class MembershipInline(admin.TabularInline):
    model = WorkspaceMembership
    extra = 0
    autocomplete_fields = ["user"]


@admin.register(Workspace)
class WorkspaceAdmin(admin.ModelAdmin):
    list_display = ("name", "owner", "document_count", "created_at")
    search_fields = ("name", "owner__email")
    autocomplete_fields = ["owner"]
    inlines = [MembershipInline]

    @admin.display(description="Documents")
    def document_count(self, obj):
        return obj.documents.count()


@admin.register(WorkspaceMembership)
class WorkspaceMembershipAdmin(admin.ModelAdmin):
    list_display = ("workspace", "user", "role", "created_at")
    list_filter = ("role",)
    search_fields = ("workspace__name", "user__email")
    autocomplete_fields = ["workspace", "user"]
