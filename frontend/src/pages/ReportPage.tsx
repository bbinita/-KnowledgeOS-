import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  FileSearch,
  Layers,
  Sparkles,
  Trash2,
  TriangleAlert,
} from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { GenerationBadge, isGenerating } from "@/components/research/GenerationBadge";
import { ReportView } from "@/components/research/ReportView";
import { Button } from "@/components/ui/Button";
import { Card, CardContent } from "@/components/ui/Card";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { EmptyState } from "@/components/ui/EmptyState";
import { PageHeader } from "@/components/ui/PageHeader";
import { Skeleton } from "@/components/ui/Skeleton";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/context/ToastContext";
import { api, getErrorMessage } from "@/lib/api";
import { formatDateTime } from "@/lib/utils";

export function ReportPage() {
  const { workspaceId, reportId } = useParams<{
    workspaceId: string;
    reportId: string;
  }>();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const { user } = useAuth();
  const [deleteOpen, setDeleteOpen] = useState(false);

  const workspaceQuery = useQuery({
    queryKey: ["workspace", workspaceId],
    queryFn: () => api.workspace(workspaceId as string),
    enabled: Boolean(workspaceId),
  });

  const reportQuery = useQuery({
    queryKey: ["report", workspaceId, reportId],
    queryFn: () => api.report(workspaceId as string, reportId as string),
    enabled: Boolean(workspaceId) && Boolean(reportId),
    retry: false,
    refetchInterval: (query) => {
      const data = query.state.data;
      return data && isGenerating(data.status) ? 3000 : false;
    },
  });

  const deleteMutation = useMutation({
    mutationFn: () => api.deleteReport(workspaceId as string, reportId as string),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["reports", workspaceId] });
      toast({ title: "Report deleted", variant: "success" });
      navigate(`/workspaces/${workspaceId}/research?tab=reports`, { replace: true });
    },
    onError: (error) => {
      setDeleteOpen(false);
      toast({
        title: "Could not delete the report",
        description: getErrorMessage(error),
        variant: "error",
      });
    },
  });

  if (workspaceQuery.isLoading) return <ReportSkeleton />;
  if (workspaceQuery.isError || !workspaceQuery.data) {
    return (
      <EmptyState
        icon={FileSearch}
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
  const report = reportQuery.data;
  const canDelete =
    Boolean(report) &&
    (workspace.role === "owner" || (Boolean(user) && report?.created_by === user?.id));
  const documentCount =
    report && typeof report.metadata.document_count === "number"
      ? report.metadata.document_count
      : (report?.document_ids.length ?? 0);

  return (
    <div>
      <div className="mb-4">
        <Link
          to={`/workspaces/${workspace.id}/research?tab=reports`}
          className="inline-flex items-center gap-1.5 text-sm text-muted transition-colors hover:text-foreground"
        >
          <ArrowLeft className="h-4 w-4" />
          {workspace.name} · Research
        </Link>
      </div>

      <PageHeader
        title={report?.title ?? "Research report"}
        description={
          report
            ? report.focus || `Synthesized from ${documentCount} selected documents.`
            : undefined
        }
        eyebrow={
          report ? <GenerationBadge status={report.status} /> : (
            <span className="inline-flex items-center gap-1.5 text-xs text-muted">
              <Layers className="h-3.5 w-3.5" />
              Research report
            </span>
          )
        }
        actions={
          canDelete ? (
            <Button variant="secondary" onClick={() => setDeleteOpen(true)}>
              <Trash2 className="h-4 w-4" />
              Delete
            </Button>
          ) : null
        }
      />

      {reportQuery.isLoading ? (
        <ReportSkeleton />
      ) : reportQuery.isError ? (
        <EmptyState
          icon={FileSearch}
          title="Report not found"
          description="It may have been deleted, or it belongs to a different workspace."
          action={
            <Button
              variant="secondary"
              onClick={() => navigate(`/workspaces/${workspace.id}/research?tab=reports`)}
            >
              <ArrowLeft className="h-4 w-4" />
              Back to reports
            </Button>
          }
        />
      ) : report ? (
        report.status === "failed" ? (
          <Card>
            <CardContent className="space-y-4">
              <div className="flex gap-3 rounded-xl border border-danger/25 bg-danger/5 p-4 text-sm">
                <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0 text-danger" />
                <div>
                  <p className="font-medium text-danger">Generation failed</p>
                  <p className="mt-1 text-xs leading-relaxed text-muted">
                    {report.error_message || "The provider did not return a valid result."}
                  </p>
                </div>
              </div>
              {workspace.role !== "viewer" ? (
                <Button
                  variant="secondary"
                  onClick={() => navigate(`/workspaces/${workspace.id}/research?tab=reports`)}
                >
                  <Sparkles className="h-4 w-4" />
                  Create another report
                </Button>
              ) : null}
            </CardContent>
          </Card>
        ) : isGenerating(report.status) ? (
          <Card>
            <CardContent className="space-y-4">
              <div className="flex items-center gap-2 text-sm font-medium">
                <Layers className="h-4 w-4 text-primary" />
                {report.status === "queued"
                  ? "Queued. The worker will start shortly."
                  : `Synthesizing ${documentCount} documents into a cited report…`}
              </div>
              <p className="text-xs text-muted">
                Each document is mapped into validated notes, then one reduce call writes
                the report. This page refreshes automatically.
              </p>
              <div className="space-y-3">
                <Skeleton className="h-5 w-1/3" />
                <Skeleton className="h-24" />
                <Skeleton className="h-5 w-1/4" />
                <Skeleton className="h-32" />
              </div>
            </CardContent>
          </Card>
        ) : (
          <>
            <div className="mb-5 flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-muted">
              <span>{documentCount} documents</span>
              <span>{report.citations.length} sources</span>
              {report.total_tokens !== null ? <span>{report.total_tokens} tokens</span> : null}
              {report.model ? <span>{report.model}</span> : null}
              {report.generated_at ? (
                <span>generated {formatDateTime(report.generated_at)}</span>
              ) : null}
            </div>
            <ReportView report={report} />
          </>
        )
      ) : null}

      <ConfirmDialog
        open={deleteOpen}
        onClose={() => setDeleteOpen(false)}
        onConfirm={() => deleteMutation.mutate()}
        loading={deleteMutation.isPending}
        title="Delete this report?"
        description={`"${report?.title ?? ""}" will be permanently removed. The source documents are not affected.`}
        confirmLabel="Delete report"
      />
    </div>
  );
}

function ReportSkeleton() {
  return (
    <div>
      <Skeleton className="h-4 w-40" />
      <Skeleton className="mt-4 h-8 w-80 max-w-full" />
      <Skeleton className="mt-2 h-4 w-96 max-w-full" />
      <Skeleton className="mt-6 h-48" />
      <Skeleton className="mt-5 h-40" />
    </div>
  );
}
