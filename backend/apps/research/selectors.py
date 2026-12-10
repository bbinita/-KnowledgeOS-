from .models import DocumentBrief, ResearchReport


def briefs_for_workspace(workspace):
    return (
        DocumentBrief.objects.filter(workspace=workspace)
        .select_related("document")
        .order_by("-updated_at")
    )


def report_for_workspace(workspace, report_id):
    return ResearchReport.objects.filter(workspace=workspace, pk=report_id).first()


def reports_for_workspace(workspace):
    return ResearchReport.objects.filter(workspace=workspace).order_by("-created_at")
