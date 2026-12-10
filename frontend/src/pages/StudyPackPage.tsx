import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  BookOpen,
  RefreshCw,
  Sparkles,
  TriangleAlert,
} from "lucide-react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { GenerationBadge, isGenerating } from "@/components/research/GenerationBadge";
import { StudyPackView } from "@/components/research/StudyPackView";
import { Button } from "@/components/ui/Button";
import { Card, CardContent } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import { PageHeader } from "@/components/ui/PageHeader";
import { Skeleton } from "@/components/ui/Skeleton";
import { useToast } from "@/context/ToastContext";
import { api, getErrorMessage } from "@/lib/api";
import { formatDateTime } from "@/lib/utils";

export function StudyPackPage() {
  const { workspaceId, documentId } = useParams<{
    workspaceId: string;
    documentId: string;
  }>();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { toast } = useToast();

  const workspaceQuery = useQuery({
    queryKey: ["workspace", workspaceId],
    queryFn: () => api.workspace(workspaceId as string),
    enabled: Boolean(workspaceId),
  });

  const briefQuery = useQuery({
    queryKey: ["brief", workspaceId, documentId],
    queryFn: () => api.brief(workspaceId as string, documentId as string),
    enabled: Boolean(workspaceId) && Boolean(documentId),
    retry: false,
    refetchInterval: (query) => {
      const data = query.state.data;
      return data && isGenerating(data.status) ? 3000 : false;
    },
  });

  const regenerate = useMutation({
    mutationFn: () => api.generateBrief(workspaceId as string, documentId as string),
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: ["brief", workspaceId, documentId],
      });
      void queryClient.invalidateQueries({ queryKey: ["briefs", workspaceId] });
      toast({
        title: "Study pack regenerating",
        description: "The worker is processing the document again.",
        variant: "success",
      });
    },
    onError: (error) => {
      toast({
        title: "Could not regenerate",
        description: getErrorMessage(error),
        variant: "error",
      });
    },
  });

  if (workspaceQuery.isLoading) return <StudyPackSkeleton />;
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
  const brief = briefQuery.data;

  return (
    <div>
      <div className="mb-4">
        <Link
          to={`/workspaces/${workspace.id}/research`}
          className="inline-flex items-center gap-1.5 text-sm text-muted transition-colors hover:text-foreground"
        >
          <ArrowLeft className="h-4 w-4" />
          {workspace.name} · Research
        </Link>
      </div>

      <PageHeader
        title={brief?.filename ?? "Study pack"}
        description="A cited summary, key findings, glossary, flashcards and quiz generated from this document."
        eyebrow={
          brief ? <GenerationBadge status={brief.status} /> : (
            <span className="inline-flex items-center gap-1.5 text-xs text-muted">
              <BookOpen className="h-3.5 w-3.5" />
              Study pack
            </span>
          )
        }
        actions={
          canEdit && brief ? (
            <Button
              variant="secondary"
              onClick={() => regenerate.mutate()}
              loading={regenerate.isPending}
              disabled={isGenerating(brief.status)}
            >
              <RefreshCw className="h-4 w-4" />
              Regenerate
            </Button>
          ) : null
        }
      />

      {briefQuery.isLoading ? (
        <StudyPackSkeleton />
      ) : briefQuery.isError ? (
        <EmptyState
          icon={BookOpen}
          title="No study pack here"
          description="This document has no generated study pack yet. Generate one from a processed document in this workspace."
          action={
            <Button variant="secondary" onClick={() => navigate(`/workspaces/${workspace.id}/research`)}>
              <ArrowLeft className="h-4 w-4" />
              Back to research
            </Button>
          }
        />
      ) : brief ? (
        brief.status === "failed" ? (
          <Card>
            <CardContent className="space-y-3">
              <div className="flex gap-3 rounded-xl border border-danger/25 bg-danger/5 p-4 text-sm">
                <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0 text-danger" />
                <div>
                  <p className="font-medium text-danger">Generation failed</p>
                  <p className="mt-1 text-xs leading-relaxed text-muted">
                    {brief.error_message || "The provider did not return a valid result."}
                  </p>
                </div>
              </div>
              {canEdit ? (
                <Button onClick={() => regenerate.mutate()} loading={regenerate.isPending}>
                  <RefreshCw className="h-4 w-4" />
                  Try again
                </Button>
              ) : null}
            </CardContent>
          </Card>
        ) : isGenerating(brief.status) ? (
          <Card>
            <CardContent className="space-y-4">
              <div className="flex items-center gap-2 text-sm font-medium">
                <Sparkles className="h-4 w-4 text-primary" />
                {brief.status === "queued"
                  ? "Queued. The worker will start shortly."
                  : "Reading the document in bounded batches…"}
              </div>
              <p className="text-xs text-muted">
                This page refreshes automatically while the study pack is generated.
              </p>
              <div className="space-y-3">
                <Skeleton className="h-5 w-1/3" />
                <Skeleton className="h-20" />
                <Skeleton className="h-5 w-1/4" />
                <Skeleton className="h-28" />
              </div>
            </CardContent>
          </Card>
        ) : (
          <>
            <div className="mb-5 flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-muted">
              <span>{brief.sections.length} sections</span>
              <span>{brief.key_findings.length} findings</span>
              <span>{brief.flashcards.length} flashcards</span>
              <span>{brief.quiz.length} quiz questions</span>
              <span>{brief.citations.length} sources</span>
              {brief.total_tokens !== null ? <span>{brief.total_tokens} tokens</span> : null}
              {brief.model ? <span>{brief.model}</span> : null}
              {brief.generated_at ? (
                <span>generated {formatDateTime(brief.generated_at)}</span>
              ) : null}
            </div>
            <StudyPackView brief={brief} />
          </>
        )
      ) : null}
    </div>
  );
}

function StudyPackSkeleton() {
  return (
    <div>
      <Skeleton className="h-4 w-40" />
      <Skeleton className="mt-4 h-8 w-72" />
      <Skeleton className="mt-2 h-4 w-96 max-w-full" />
      <Skeleton className="mt-6 h-56" />
      <Skeleton className="mt-5 h-40" />
    </div>
  );
}
