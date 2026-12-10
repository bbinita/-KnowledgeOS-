import { useQuery } from "@tanstack/react-query";
import {
  ChevronDown,
  FlaskConical,
  ShieldAlert,
  TriangleAlert,
} from "lucide-react";
import { useState } from "react";

import { Badge } from "@/components/ui/Badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import { PageHeader } from "@/components/ui/PageHeader";
import { Skeleton } from "@/components/ui/Skeleton";
import { api, getErrorMessage } from "@/lib/api";
import { cn, formatDateTime } from "@/lib/utils";
import type { EvaluationRun, EvaluationSummary } from "@/types";

export function QualityPage() {
  const runsQuery = useQuery({
    queryKey: ["evaluation-runs"],
    queryFn: () => api.evaluationRuns(),
    retry: false,
  });

  if (runsQuery.isLoading) return <QualitySkeleton />;

  if (runsQuery.isError) {
    return (
      <EmptyState
        icon={ShieldAlert}
        title="Quality reports are staff-only"
        description={getErrorMessage(runsQuery.error)}
      />
    );
  }

  const runs = runsQuery.data?.results ?? [];

  return (
    <div>
      <PageHeader
        title="Quality reports"
        description="Stored evaluation runs. Retrieval metrics are deterministic; answer metrics use an LLM judge and store the raw scores."
        eyebrow={<Badge tone="brand">Evaluation</Badge>}
      />

      <div className="mb-4 rounded-xl border border-border bg-surface-2/40 p-4 text-xs leading-relaxed text-muted">
        A run seeds the hand-checked corpus with real embeddings, measures it, and removes the
        temporary workspace. The stored row keeps the configuration and per-question results, so a
        number in documentation can be traced back to a run. The judge is not ground truth: read it
        as a cheap second opinion on faithfulness, relevance, completeness and citation support.
      </div>

      {runs.length === 0 ? (
        <EmptyState
          icon={FlaskConical}
          title="No evaluation runs yet"
          description="Run `uv run python manage.py evaluate_quality --answers` to create the first stored measurement."
        />
      ) : (
        <div className="space-y-4">
          {runs.map((run) => (
            <RunCard key={run.id} run={run} />
          ))}
        </div>
      )}
    </div>
  );
}

function RunCard({ run }: { run: EvaluationRun }) {
  const [open, setOpen] = useState(false);
  const answer = run.answer_metrics?.summary;
  const modes = Object.entries(run.retrieval_metrics ?? {});

  return (
    <Card>
      <CardHeader className="items-start">
        <div>
          <CardTitle className="flex items-center gap-2">
            <FlaskConical className="h-4 w-4 text-primary" />
            {run.dataset_name}
          </CardTitle>
          <p className="mt-1 text-xs text-muted">
            {formatDateTime(run.created_at)}
            {run.finished_at ? ` · finished ${formatDateTime(run.finished_at)}` : ""}
            {typeof run.config?.embedding_model === "string"
              ? ` · ${run.config.embedding_model}`
              : ""}
          </p>
        </div>
        <Badge
          tone={
            run.status === "completed" ? "success" : run.status === "failed" ? "danger" : "info"
          }
          className="shrink-0 capitalize"
        >
          {run.status}
        </Badge>
      </CardHeader>
      <CardContent className="space-y-4 pt-4">
        {run.status === "failed" ? (
          <p className="flex items-start gap-2 rounded-lg border border-danger/25 bg-danger/5 p-3 text-sm text-danger">
            <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0" />
            {run.error_message || "The run failed."}
          </p>
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="text-[11px] uppercase tracking-wide text-muted">
                  <tr>
                    <th className="pb-2 font-medium">Mode</th>
                    <th className="pb-2 font-medium">Precision@k</th>
                    <th className="pb-2 font-medium">Recall@k</th>
                    <th className="pb-2 font-medium">MRR</th>
                    <th className="pb-2 font-medium">Hit rate</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {modes.map(([mode, data]) => (
                    <tr key={mode}>
                      <td className="py-2 capitalize">{mode}</td>
                      <td className="py-2">{score(data.summary, "precision")}</td>
                      <td className="py-2">{score(data.summary, "recall")}</td>
                      <td className="py-2">{score(data.summary, "mrr")}</td>
                      <td className="py-2">{score(data.summary, "hit_rate")}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {answer ? (
              <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
                <AnswerMetric label="Faithfulness" summary={answer} keyName="faithfulness" />
                <AnswerMetric label="Relevance" summary={answer} keyName="relevance" />
                <AnswerMetric label="Completeness" summary={answer} keyName="completeness" />
                <AnswerMetric label="Citation support" summary={answer} keyName="citation_support" />
              </div>
            ) : (
              <p className="text-xs text-muted">
                This run measured retrieval only. Re-run with `--answers` to score answer quality.
              </p>
            )}

            <button
              type="button"
              onClick={() => setOpen((current) => !current)}
              className="inline-flex items-center gap-1.5 text-[11px] font-medium text-muted transition-colors hover:text-foreground"
              aria-expanded={open}
            >
              <ChevronDown className={cn("h-3.5 w-3.5 transition-transform", open && "rotate-180")} />
              Run configuration
            </button>
            {open ? (
              <pre className="overflow-x-auto rounded-lg border border-border bg-surface-2/40 p-3 text-[11px] text-muted">
                {JSON.stringify(run.config, null, 2)}
              </pre>
            ) : null}
          </>
        )}
      </CardContent>
    </Card>
  );
}

function AnswerMetric({
  label,
  summary,
  keyName,
}: {
  label: string;
  summary: EvaluationSummary;
  keyName: "faithfulness" | "relevance" | "completeness" | "citation_support";
}) {
  const value = summary[keyName];
  return (
    <div className="rounded-lg border border-border p-3">
      <p className="text-[11px] uppercase tracking-wide text-muted">{label}</p>
      <p className="mt-1 text-lg font-semibold">{value === null || value === undefined ? "—" : value.toFixed(3)}</p>
    </div>
  );
}

function score(summary: EvaluationSummary, key: "precision" | "recall" | "mrr" | "hit_rate") {
  const value = summary[key];
  return value === undefined ? "—" : value.toFixed(3);
}

function QualitySkeleton() {
  return (
    <div>
      <Skeleton className="h-8 w-56" />
      <Skeleton className="mt-2 h-4 w-96 max-w-full" />
      <Skeleton className="mt-6 h-40" />
      <Skeleton className="mt-4 h-40" />
    </div>
  );
}
