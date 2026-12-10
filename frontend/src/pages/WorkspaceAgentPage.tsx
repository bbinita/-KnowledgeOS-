import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  BrainCircuit,
  ChevronDown,
  ListChecks,
  Loader2,
  Search,
  Send,
  Sparkles,
  TriangleAlert,
} from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";

import { CitationText } from "@/components/citations/CitationText";
import { SourceList } from "@/components/citations/SourceList";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import { Field, Input, Textarea } from "@/components/ui/Input";
import { PageHeader } from "@/components/ui/PageHeader";
import { Skeleton } from "@/components/ui/Skeleton";
import { useToast } from "@/context/ToastContext";
import { api, getErrorMessage } from "@/lib/api";
import { cn, relativeTime } from "@/lib/utils";
import type { AgentRun, AgentStatus } from "@/types";

const statusTone: Record<AgentStatus, "success" | "warning" | "danger" | "info" | "neutral"> = {
  queued: "neutral",
  running: "info",
  ready: "success",
  insufficient_evidence: "warning",
  failed: "danger",
};

export function WorkspaceAgentPage() {
  const { workspaceId } = useParams<{ workspaceId: string }>();
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const [question, setQuestion] = useState("");
  const [maxQueries, setMaxQueries] = useState(4);

  const workspaceQuery = useQuery({
    queryKey: ["workspace", workspaceId],
    queryFn: () => api.workspace(workspaceId as string),
    enabled: Boolean(workspaceId),
  });

  const runsQuery = useQuery({
    queryKey: ["agent-runs", workspaceId],
    queryFn: () => api.agentRuns(workspaceId as string),
    enabled: Boolean(workspaceId),
    refetchInterval: (query) => {
      const data = query.state.data;
      if (!data) return false;
      const running = data.results.some(
        (run) => run.status === "queued" || run.status === "running",
      );
      return running ? 2000 : false;
    },
  });

  const runMutation = useMutation({
    mutationFn: () =>
      api.runAgent(workspaceId as string, {
        question: question.trim(),
        max_queries: maxQueries,
      }),
    onSuccess: () => {
      setQuestion("");
      void queryClient.invalidateQueries({ queryKey: ["agent-runs", workspaceId] });
      toast({
        title: "Research agent queued",
        description: "Planning searches, collecting evidence and composing a cited answer.",
        variant: "success",
      });
    },
    onError: (error) => {
      toast({ title: "Could not start the agent", description: getErrorMessage(error), variant: "error" });
    },
  });

  const workspace = workspaceQuery.data;
  const canRun = workspace?.role === "owner" || workspace?.role === "editor";
  const runs = runsQuery.data?.results ?? [];

  if (workspaceQuery.isLoading) return <AgentSkeleton />;

  if (workspaceQuery.isError || !workspace) {
    return (
      <EmptyState
        icon={BrainCircuit}
        title="Workspace not found"
        description="It may have been deleted, or your account does not have access."
        action={
          <Link to="/workspaces" className="text-sm font-medium text-primary hover:underline">
            Back to workspaces
          </Link>
        }
      />
    );
  }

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
        title="Research agent"
        description="A bounded plan → search → collect → report loop. It can make at most two model calls and a fixed number of retrieval queries per run."
        eyebrow={<Badge tone="brand">Bounded agent</Badge>}
      />

      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div className="space-y-4">
          {runsQuery.isLoading ? (
            <Skeleton className="h-64" />
          ) : runsQuery.isError ? (
            <EmptyState
              icon={TriangleAlert}
              title="Could not load runs"
              description={getErrorMessage(runsQuery.error)}
            />
          ) : runs.length === 0 ? (
            <EmptyState
              icon={BrainCircuit}
              title="No agent runs yet"
              description="Ask a research question. The agent plans a few searches, retrieves evidence from this workspace and writes a cited answer."
            />
          ) : (
            runs.map((run) => <RunCard key={run.id} run={run} />)
          )}
        </div>

        <Card className="h-fit lg:sticky lg:top-6">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-primary" />
              New run
            </CardTitle>
          </CardHeader>
          <CardContent>
            <form
              className="space-y-4"
              onSubmit={(event) => {
                event.preventDefault();
                if (question.trim().length >= 3 && canRun) runMutation.mutate();
              }}
            >
              <Field label="Research question" htmlFor="agent-question">
                <Textarea
                  id="agent-question"
                  rows={5}
                  maxLength={2000}
                  value={question}
                  onChange={(event) => setQuestion(event.target.value)}
                  placeholder="Compare how the documents describe chunk overlap and page boundaries."
                  disabled={!canRun}
                />
              </Field>
              <Field
                label="Search queries"
                htmlFor="agent-max-queries"
                hint="Upper bound for the planning step. More queries cost more retrieval time."
              >
                <Input
                  id="agent-max-queries"
                  type="number"
                  min={1}
                  max={8}
                  value={maxQueries}
                  onChange={(event) =>
                    setMaxQueries(Math.min(8, Math.max(1, Number(event.target.value) || 1)))
                  }
                  disabled={!canRun}
                />
              </Field>
              {!canRun ? (
                <p className="rounded-lg border border-border bg-surface-2/60 p-3 text-xs text-muted">
                  Viewers can read runs but need editor access to start one.
                </p>
              ) : null}
              <Button
                type="submit"
                className="w-full"
                loading={runMutation.isPending}
                disabled={!canRun || question.trim().length < 3}
              >
                <Send className="h-4 w-4" />
                Run agent
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

function RunCard({ run }: { run: AgentRun }) {
  const [open, setOpen] = useState(false);
  const [selected, setSelected] = useState<number | null>(null);
  const active = run.status === "queued" || run.status === "running";
  const failed = run.status === "failed";

  return (
    <Card className="overflow-hidden">
      <CardHeader className="items-start">
        <div className="min-w-0">
          <CardTitle className="flex items-center gap-2 text-sm">
            {active ? (
              <Loader2 className="h-4 w-4 animate-spin text-primary" />
            ) : failed ? (
              <TriangleAlert className="h-4 w-4 text-danger" />
            ) : (
              <BrainCircuit className="h-4 w-4 text-primary" />
            )}
            <span className="line-clamp-1">{run.question}</span>
          </CardTitle>
          <p className="mt-1 text-xs text-muted">
            {run.created_by_email} · {relativeTime(run.created_at)}
            {run.latency_ms !== null ? ` · ${run.latency_ms} ms` : ""}
            {run.total_tokens !== null ? ` · ${run.total_tokens} tokens` : ""}
          </p>
        </div>
        <Badge tone={statusTone[run.status]} className="shrink-0 capitalize">
          {run.status.replace("_", " ")}
        </Badge>
      </CardHeader>
      <CardContent className="space-y-4 pt-4">
        {active ? (
          <p className="flex items-center gap-2 rounded-lg border border-border bg-surface-2/50 p-3 text-sm text-muted">
            <Loader2 className="h-4 w-4 animate-spin" />
            Planning searches and collecting evidence…
          </p>
        ) : failed ? (
          <p className="rounded-lg border border-danger/25 bg-danger/5 p-3 text-sm text-danger">
            {run.error_message || "The run failed."}
          </p>
        ) : (
          <div className="rounded-xl border border-border bg-surface-2/40 p-4 text-sm leading-7">
            <CitationText
              text={run.answer}
              citations={run.citations}
              onSelect={run.citations.length > 0 ? setSelected : undefined}
            />
          </div>
        )}

        {run.citations.length > 0 ? (
          <SourceList
            citations={run.citations}
            selected={selected}
            onSelect={setSelected}
            title="Evidence"
            meta={`${run.evidence.length} passages collected`}
          />
        ) : null}

        <button
          type="button"
          onClick={() => setOpen((current) => !current)}
          className="inline-flex items-center gap-1.5 rounded-md text-[11px] font-medium text-muted transition-colors hover:text-foreground"
          aria-expanded={open}
        >
          <ChevronDown className={cn("h-3.5 w-3.5 transition-transform", open && "rotate-180")} />
          Trace · {run.queries.length} queries · {run.evidence.length} passages
        </button>

        {open ? (
          <div className="space-y-4 rounded-xl border border-border bg-surface-2/30 p-4">
            <div>
              <p className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-muted">
                <ListChecks className="h-3.5 w-3.5" />
                Plan ({run.plan.source ?? "unknown"})
              </p>
              <div className="flex flex-wrap gap-1.5">
                {run.queries.length === 0 ? (
                  <span className="text-xs text-muted">No plan recorded.</span>
                ) : (
                  run.queries.map((query) => (
                    <span
                      key={query}
                      className="rounded-md border border-border bg-surface px-2 py-1 text-xs"
                    >
                      {query}
                    </span>
                  ))
                )}
              </div>
              {run.plan.reason ? (
                <p className="mt-2 text-xs text-warning">Fallback: {run.plan.reason}</p>
              ) : null}
            </div>

            <div>
              <p className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-muted">
                <Search className="h-3.5 w-3.5" />
                Collected evidence
              </p>
              <div className="space-y-2">
                {run.evidence.length === 0 ? (
                  <span className="text-xs text-muted">No evidence collected.</span>
                ) : (
                  run.evidence.map((item) => (
                    <div key={item.chunk_id} className="rounded-lg border border-border bg-surface p-2.5">
                      <p className="text-[11px] font-medium">
                        {item.filename}
                        {item.page_start ? ` · p.${item.page_start}` : ""}
                        <span className="ml-2 font-normal text-muted">
                          score {item.score.toFixed(3)}
                        </span>
                      </p>
                      <p className="mt-1 line-clamp-2 text-xs text-muted">{item.quote}</p>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}

function AgentSkeleton() {
  return (
    <div>
      <Skeleton className="h-4 w-32" />
      <Skeleton className="mt-4 h-8 w-64" />
      <Skeleton className="mt-2 h-4 w-96 max-w-full" />
      <div className="mt-6 grid gap-5 lg:grid-cols-[minmax(0,1fr)_340px]">
        <Skeleton className="h-80" />
        <Skeleton className="h-80" />
      </div>
    </div>
  );
}
