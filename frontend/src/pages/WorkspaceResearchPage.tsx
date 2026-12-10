import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  BookOpen,
  FileSearch,
  FileText,
  Layers,
  Plus,
  Sparkles,
  Trash2,
} from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";

import { GenerationBadge, isGenerating } from "@/components/research/GenerationBadge";
import { ReportDialog } from "@/components/research/ReportDialog";
import { StudyPackDialog } from "@/components/research/StudyPackDialog";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { EmptyState } from "@/components/ui/EmptyState";
import { PageHeader } from "@/components/ui/PageHeader";
import { Skeleton } from "@/components/ui/Skeleton";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/context/ToastContext";
import { api, getErrorMessage } from "@/lib/api";
import { cn, pluralize, relativeTime } from "@/lib/utils";
import type { ResearchReport } from "@/types";

type Tab = "study" | "reports";

export function WorkspaceResearchPage() {
  const { workspaceId } = useParams<{ workspaceId: string }>();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const { user } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();
  const tab: Tab = searchParams.get("tab") === "reports" ? "reports" : "study";

  const [studyDialogOpen, setStudyDialogOpen] = useState(false);
  const [reportDialogOpen, setReportDialogOpen] = useState(false);
  const [reportToDelete, setReportToDelete] = useState<ResearchReport | null>(null);

  const workspaceQuery = useQuery({
    queryKey: ["workspace", workspaceId],
    queryFn: () => api.workspace(workspaceId as string),
    enabled: Boolean(workspaceId),
  });

  const documentsQuery = useQuery({
    queryKey: ["documents", workspaceId, "ready-all"],
    queryFn: () =>
      api.documents(workspaceId as string, { status: "ready", pageSize: 100 }),
    enabled: Boolean(workspaceId) && Boolean(workspaceQuery.data),
  });

  const briefsQuery = useQuery({
    queryKey: ["briefs", workspaceId],
    queryFn: () => api.briefs(workspaceId as string),
    enabled: Boolean(workspaceId) && Boolean(workspaceQuery.data),
    refetchInterval: (query) => {
      const data = query.state.data;
      return data?.results.some((brief) => isGenerating(brief.status)) ? 3000 : false;
    },
  });

  const reportsQuery = useQuery({
    queryKey: ["reports", workspaceId],
    queryFn: () => api.reports(workspaceId as string),
    enabled: Boolean(workspaceId) && Boolean(workspaceQuery.data),
    refetchInterval: (query) => {
      const data = query.state.data;
      return data?.results.some((report) => isGenerating(report.status)) ? 3000 : false;
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (reportId: string) => api.deleteReport(workspaceId as string, reportId),
    onSuccess: () => {
      setReportToDelete(null);
      void queryClient.invalidateQueries({ queryKey: ["reports", workspaceId] });
      toast({ title: "Report deleted", variant: "success" });
    },
    onError: (error) => {
      toast({
        title: "Could not delete the report",
        description: getErrorMessage(error),
        variant: "error",
      });
    },
  });

  const setTab = (next: Tab) => {
    setSearchParams(next === "reports" ? { tab: "reports" } : {});
  };

  if (workspaceQuery.isLoading) return <ResearchSkeleton />;

  if (workspaceQuery.isError || !workspaceQuery.data) {
    return (
      <EmptyState
        icon={BookOpen}
        title="Workspace not found"
        description="It may have been deleted, or your account does not have access to it."
        action={
          <Button variant="secondary" onClick={() => navigate("/workspaces")}>
            <ArrowLeft className="h-4 w-4" />
            Back to workspaces
          </Button>
        }
      />
    );
  }

  const workspace = workspaceQuery.data;
  const canEdit = workspace.role === "owner" || workspace.role === "editor";
  const readyDocuments = documentsQuery.data?.results ?? [];
  const briefs = briefsQuery.data?.results ?? [];
  const reports = reportsQuery.data?.results ?? [];
  const canDeleteReport = (report: ResearchReport) =>
    workspace.role === "owner" ||
    (Boolean(user) && report.created_by === user?.id);

  return (
    <div>
      <div className="mb-4">
        <Link
          to={`/workspaces/${workspace.id}`}
          className="inline-flex items-center gap-1.5 text-sm text-muted transition-colors hover:text-foreground"
        >
          <ArrowLeft className="h-4 w-4" />
          {workspace.name}
        </Link>
      </div>

      <PageHeader
        title="Research"
        description="Turn processed documents into cited study packs and multi-document reports. Generation runs asynchronously in the worker."
        eyebrow={
          <Badge tone="brand">
            <Sparkles className="h-3 w-3" />
            Map-reduce research
          </Badge>
        }
        actions={
          canEdit ? (
            tab === "study" ? (
              <Button onClick={() => setStudyDialogOpen(true)}>
                <Plus className="h-4 w-4" />
                New study pack
              </Button>
            ) : (
              <Button onClick={() => setReportDialogOpen(true)}>
                <Plus className="h-4 w-4" />
                New report
              </Button>
            )
          ) : null
        }
      />

      <div className="mb-5 grid gap-3 sm:grid-cols-3">
        <Card className="flex items-center gap-3 p-4">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-primary/10 text-primary">
            <FileText className="h-4 w-4" />
          </div>
          <div>
            <p className="text-xs text-muted">Ready documents</p>
            <p className="text-lg font-semibold leading-tight">{readyDocuments.length}</p>
          </div>
        </Card>
        <Card className="flex items-center gap-3 p-4">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-accent/10 text-accent">
            <BookOpen className="h-4 w-4" />
          </div>
          <div>
            <p className="text-xs text-muted">Study packs</p>
            <p className="text-lg font-semibold leading-tight">{briefs.length}</p>
          </div>
        </Card>
        <Card className="flex items-center gap-3 p-4">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-success/10 text-success">
            <Layers className="h-4 w-4" />
          </div>
          <div>
            <p className="text-xs text-muted">Reports</p>
            <p className="text-lg font-semibold leading-tight">{reports.length}</p>
          </div>
        </Card>
      </div>

      <div className="mb-5 inline-flex rounded-xl border border-border bg-surface p-1">
        <button
          type="button"
          onClick={() => setTab("study")}
          className={cn(
            "inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium transition-colors",
            tab === "study"
              ? "bg-primary text-primary-foreground"
              : "text-muted hover:text-foreground",
          )}
        >
          <BookOpen className="h-3.5 w-3.5" />
          Study packs
        </button>
        <button
          type="button"
          onClick={() => setTab("reports")}
          className={cn(
            "inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium transition-colors",
            tab === "reports"
              ? "bg-primary text-primary-foreground"
              : "text-muted hover:text-foreground",
          )}
        >
          <Layers className="h-3.5 w-3.5" />
          Reports
        </button>
      </div>

      {tab === "study" ? (
        briefsQuery.isLoading ? (
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {Array.from({ length: 3 }).map((_, index) => (
              <Skeleton key={index} className="h-52" />
            ))}
          </div>
        ) : briefsQuery.isError ? (
          <Card className="p-8 text-center">
            <p className="text-sm font-medium">Could not load study packs.</p>
            <Button
              className="mt-3"
              size="sm"
              variant="secondary"
              onClick={() => briefsQuery.refetch()}
            >
              Retry
            </Button>
          </Card>
        ) : briefs.length === 0 ? (
          <EmptyState
            icon={BookOpen}
            title="No study packs yet"
            description={
              canEdit
                ? "Generate a cited summary, key findings, glossary, flashcards and quiz from one processed document."
                : "The workspace editors have not generated a study pack yet."
            }
            action={
              canEdit ? (
                <Button onClick={() => setStudyDialogOpen(true)}>
                  <Plus className="h-4 w-4" />
                  New study pack
                </Button>
              ) : undefined
            }
          />
        ) : (
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {briefs.map((brief) => (
              <Link
                key={brief.id}
                to={`/workspaces/${workspace.id}/research/study/${brief.document_id}`}
                className="group"
              >
                <Card className="flex h-full flex-col p-5 transition-colors group-hover:border-primary/40">
                  <div className="mb-3 flex items-start justify-between gap-3">
                    <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-primary/10 text-primary">
                      <BookOpen className="h-4 w-4" />
                    </div>
                    <GenerationBadge status={brief.status} />
                  </div>
                  <p className="line-clamp-2 text-sm font-semibold">{brief.filename}</p>
                  {brief.status === "failed" ? (
                    <p className="mt-1.5 line-clamp-2 text-xs text-danger">
                      {brief.error_message || "Generation failed."}
                    </p>
                  ) : (
                    <p className="mt-1.5 flex flex-wrap gap-x-2 gap-y-0.5 text-[11px] text-muted">
                      <span>{pluralize(brief.sections.length, "section")}</span>
                      <span aria-hidden>·</span>
                      <span>{pluralize(brief.key_findings.length, "finding")}</span>
                      <span aria-hidden>·</span>
                      <span>{brief.flashcards.length} cards</span>
                    </p>
                  )}
                  <div className="mt-auto flex items-center justify-between pt-4 text-[11px] text-muted">
                    <span>{relativeTime(brief.updated_at)}</span>
                    {brief.generated_at ? <span>{brief.model || "grounded"}</span> : null}
                  </div>
                </Card>
              </Link>
            ))}
          </div>
        )
      ) : reportsQuery.isLoading ? (
        <div className="space-y-3">
          {Array.from({ length: 3 }).map((_, index) => (
            <Skeleton key={index} className="h-28" />
          ))}
        </div>
      ) : reportsQuery.isError ? (
        <Card className="p-8 text-center">
          <p className="text-sm font-medium">Could not load reports.</p>
          <Button
            className="mt-3"
            size="sm"
            variant="secondary"
            onClick={() => reportsQuery.refetch()}
          >
            Retry
          </Button>
        </Card>
      ) : reports.length === 0 ? (
        <EmptyState
          icon={FileSearch}
          title="No reports yet"
          description={
            canEdit
              ? "Select two or more documents (or one) and synthesize a cited research report with findings, comparisons and limitations."
              : "The workspace editors have not generated a research report yet."
          }
          action={
            canEdit ? (
              <Button onClick={() => setReportDialogOpen(true)}>
                <Plus className="h-4 w-4" />
                New report
              </Button>
            ) : undefined
          }
        />
      ) : (
        <div className="space-y-3">
          {reports.map((report) => (
            <Card key={report.id} className="overflow-hidden">
              <Link
                to={`/workspaces/${workspace.id}/research/reports/${report.id}`}
                className="block p-5 transition-colors hover:bg-surface-2/50"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-semibold">{report.title}</p>
                    {report.focus ? (
                      <p className="mt-1 line-clamp-2 text-xs text-muted">{report.focus}</p>
                    ) : null}
                    {report.status === "failed" ? (
                      <p className="mt-1.5 line-clamp-2 text-xs text-danger">
                        {report.error_message || "Generation failed."}
                      </p>
                    ) : null}
                  </div>
                  <GenerationBadge status={report.status} />
                </div>
                <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-muted">
                  <span>{pluralize(report.document_ids.length, "document")}</span>
                  <span aria-hidden>·</span>
                  <span>{pluralize(report.citations.length, "source")}</span>
                  <span aria-hidden>·</span>
                  <span>{relativeTime(report.created_at)}</span>
                </div>
              </Link>
              {canDeleteReport(report) ? (
                <div className="flex justify-end border-t border-border px-3 py-2">
                  <Button
                    size="sm"
                    variant="ghost"
                    className="text-muted hover:text-danger"
                    onClick={() => setReportToDelete(report)}
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                    Delete
                  </Button>
                </div>
              ) : null}
            </Card>
          ))}
        </div>
      )}

      <StudyPackDialog
        workspaceId={workspace.id}
        documents={readyDocuments}
        briefs={briefs}
        open={studyDialogOpen}
        onClose={() => setStudyDialogOpen(false)}
        onQueued={(brief) =>
          navigate(`/workspaces/${workspace.id}/research/study/${brief.document_id}`)
        }
      />

      <ReportDialog
        workspaceId={workspace.id}
        documents={readyDocuments}
        open={reportDialogOpen}
        onClose={() => setReportDialogOpen(false)}
        onCreated={(report) =>
          navigate(`/workspaces/${workspace.id}/research/reports/${report.id}`)
        }
      />

      <ConfirmDialog
        open={reportToDelete !== null}
        onClose={() => setReportToDelete(null)}
        onConfirm={() => {
          if (reportToDelete) deleteMutation.mutate(reportToDelete.id);
        }}
        loading={deleteMutation.isPending}
        title="Delete this report?"
        description={`"${reportToDelete?.title ?? ""}" will be permanently removed. The source documents are not affected.`}
        confirmLabel="Delete report"
      />
    </div>
  );
}

function ResearchSkeleton() {
  return (
    <div>
      <Skeleton className="h-4 w-32" />
      <Skeleton className="mt-4 h-8 w-48" />
      <Skeleton className="mt-2 h-4 w-96 max-w-full" />
      <div className="mt-6 grid gap-3 sm:grid-cols-3">
        {Array.from({ length: 3 }).map((_, index) => (
          <Skeleton key={index} className="h-[72px]" />
        ))}
      </div>
      <Skeleton className="mt-5 h-10 w-64" />
      <Skeleton className="mt-5 h-72" />
    </div>
  );
}
