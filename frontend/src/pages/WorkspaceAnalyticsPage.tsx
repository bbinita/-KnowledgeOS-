import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  AlertTriangle,
  ArrowLeft,
  Coins,
  FileText,
  Gauge,
  ThumbsUp,
  Timer,
} from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";

import { Badge } from "@/components/ui/Badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import { Select } from "@/components/ui/Input";
import { PageHeader } from "@/components/ui/PageHeader";
import { Skeleton } from "@/components/ui/Skeleton";
import { api, getErrorMessage } from "@/lib/api";
import { cn, formatBytes, formatDate, pluralize } from "@/lib/utils";
import type { WorkspaceAnalytics } from "@/types";

type OutcomeTone = "success" | "warning" | "danger";

export function WorkspaceAnalyticsPage() {
  const { workspaceId } = useParams<{ workspaceId: string }>();
  const [days, setDays] = useState(30);

  const workspaceQuery = useQuery({
    queryKey: ["workspace", workspaceId],
    queryFn: () => api.workspace(workspaceId as string),
    enabled: Boolean(workspaceId),
  });

  const analyticsQuery = useQuery({
    queryKey: ["analytics", workspaceId, days],
    queryFn: () => api.analytics(workspaceId as string, days),
    enabled: Boolean(workspaceId),
  });

  if (workspaceQuery.isLoading || analyticsQuery.isLoading) return <AnalyticsSkeleton />;

  if (workspaceQuery.isError || analyticsQuery.isError || !analyticsQuery.data) {
    return (
      <EmptyState
        icon={Activity}
        title="Analytics unavailable"
        description={getErrorMessage(analyticsQuery.error ?? workspaceQuery.error)}
        action={
          <Link
            to="/workspaces"
            className="inline-flex h-10 items-center gap-2 rounded-lg border border-border px-4 text-sm font-medium transition-colors hover:bg-surface-2"
          >
            <ArrowLeft className="h-4 w-4" />
            Back to workspaces
          </Link>
        }
      />
    );
  }

  const data = analyticsQuery.data;
  const hasTraffic = data.queries.total > 0;

  return (
    <div>
      <div className="mb-4">
        <Link
          to={`/workspaces/${workspaceId}`}
          className="inline-flex items-center gap-1.5 text-sm text-muted transition-colors hover:text-foreground"
        >
          <ArrowLeft className="h-4 w-4" />
          {workspaceQuery.data?.name ?? "Workspace"}
        </Link>
      </div>

      <PageHeader
        title="Quality & operations"
        description="Every number is calculated from stored queries, citations, feedback and generation runs."
        eyebrow={<Badge tone="brand">Observability</Badge>}
        actions={
          <Select
            aria-label="Analytics window"
            value={days}
            onChange={(event) => setDays(Number(event.target.value))}
            className="w-36"
          >
            <option value={7}>Last 7 days</option>
            <option value={30}>Last 30 days</option>
            <option value={90}>Last 90 days</option>
          </Select>
        }
      />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard
          icon={Activity}
          label="Questions"
          value={data.queries.total.toLocaleString()}
          detail={`${data.queries.answered} answered · ${data.queries.insufficient_evidence} insufficient`}
        />
        <MetricCard
          icon={Gauge}
          label="Answer rate"
          value={percent(data.queries.answer_rate)}
          detail={`${percent(data.queries.failure_rate)} failed`}
          tone={data.queries.failure_rate > 0.2 ? "danger" : "default"}
        />
        <MetricCard
          icon={Timer}
          label="p95 latency"
          value={data.latency_ms.p95 ? `${Math.round(data.latency_ms.p95)} ms` : "—"}
          detail={`${data.latency_ms.samples} timed samples`}
        />
        <MetricCard
          icon={ThumbsUp}
          label="Helpful rate"
          value={data.feedback.helpful_rate === null ? "—" : percent(data.feedback.helpful_rate)}
          detail={
            data.feedback.total === 0
              ? "No votes yet"
              : `${data.feedback.helpful} of ${data.feedback.total} votes`
          }
        />
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
        <Card>
          <CardHeader>
            <CardTitle>Question volume</CardTitle>
            <span className="text-xs text-muted">{data.window_days}-day window</span>
          </CardHeader>
          <CardContent>
            {hasTraffic && data.queries.daily.length > 0 ? (
              <DailyBars data={data.queries.daily} />
            ) : (
              <p className="py-12 text-center text-sm text-muted">
                No questions in this window. Ask one or run chat to populate this chart.
              </p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Outcomes</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <StatusRow
              label="Answered"
              value={data.queries.answered}
              total={data.queries.total}
              tone="success"
            />
            <StatusRow
              label="Insufficient evidence"
              value={data.queries.insufficient_evidence}
              total={data.queries.total}
              tone="warning"
            />
            <StatusRow
              label="Failed"
              value={data.queries.failed}
              total={data.queries.total}
              tone="danger"
            />
            {data.generation_failures.total > 0 ? (
              <div className="flex items-start gap-2 rounded-lg border border-danger/20 bg-danger/5 p-3 text-xs text-danger">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                <span>
                  {pluralize(data.generation_failures.briefs, "brief")} and{" "}
                  {pluralize(data.generation_failures.reports, "report")} failed in this window.
                </span>
              </div>
            ) : null}
          </CardContent>
        </Card>
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle>Latency</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            <StatLine label="p50" value={ms(data.latency_ms.p50)} />
            <StatLine label="p95" value={ms(data.latency_ms.p95)} />
            <StatLine label="Average" value={ms(data.latency_ms.average)} />
            <div className="border-t border-border pt-3">
              <StatLine label="Retrieval" value={ms(data.latency_ms.retrieval_average)} />
              <StatLine label="Generation" value={ms(data.latency_ms.generation_average)} />
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Tokens</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            <div className="flex items-center gap-2 text-muted">
              <Coins className="h-4 w-4" />
              <span>{data.tokens.total.toLocaleString()} total</span>
            </div>
            <StatLine label="Prompt" value={data.tokens.prompt.toLocaleString()} />
            <StatLine label="Completion" value={data.tokens.completion.toLocaleString()} />
            <StatLine
              label="Per question"
              value={
                data.tokens.average_per_query
                  ? Math.round(data.tokens.average_per_query).toLocaleString()
                  : "—"
              }
            />
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Feedback</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="flex items-center justify-between text-sm">
              <span className="text-muted">Helpful</span>
              <Badge tone="success">{data.feedback.helpful}</Badge>
            </div>
            <div className="flex items-center justify-between text-sm">
              <span className="text-muted">Not helpful</span>
              <Badge tone="danger">{data.feedback.not_helpful}</Badge>
            </div>
            <div className="border-t border-border pt-3">
              {Object.keys(data.feedback.by_reason).length === 0 ? (
                <p className="text-xs text-muted">No failure reasons recorded.</p>
              ) : (
                <div className="space-y-2">
                  {Object.entries(data.feedback.by_reason).map(([reason, count]) => (
                    <div key={reason} className="flex items-center justify-between text-xs">
                      <span className="capitalize text-muted">{reason.replace(/_/g, " ")}</span>
                      <span className="font-medium">{count}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </CardContent>
        </Card>
      </div>

      <Card className="mt-4">
        <CardHeader>
          <CardTitle>Corpus</CardTitle>
          <span className="inline-flex items-center gap-1.5 text-xs text-muted">
            <FileText className="h-3.5 w-3.5" />
            {pluralize(data.documents.total, "document")} · {formatBytes(data.documents.storage_bytes)}
          </span>
        </CardHeader>
        <CardContent>
          <div className="flex flex-wrap gap-2">
            {Object.entries(data.documents.by_status).length === 0 ? (
              <p className="text-sm text-muted">No documents yet.</p>
            ) : (
              Object.entries(data.documents.by_status).map(([status, count]) => (
                <span
                  key={status}
                  className="inline-flex items-center gap-2 rounded-lg border border-border px-3 py-1.5 text-xs"
                >
                  <span className="capitalize text-muted">{status}</span>
                  <span className="font-semibold">{count}</span>
                </span>
              ))
            )}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

function MetricCard({
  icon: Icon,
  label,
  value,
  detail,
  tone = "default",
}: {
  icon: typeof Activity;
  label: string;
  value: string;
  detail: string;
  tone?: "default" | "danger";
}) {
  return (
    <Card>
      <CardContent className="p-5">
        <div className="flex items-center justify-between">
          <p className="text-xs font-medium uppercase tracking-wide text-muted">{label}</p>
          <span
            className={cn(
              "flex h-8 w-8 items-center justify-center rounded-lg",
              tone === "danger" ? "bg-danger/10 text-danger" : "bg-primary/10 text-primary",
            )}
          >
            <Icon className="h-4 w-4" />
          </span>
        </div>
        <p className="mt-3 text-2xl font-semibold tracking-tight">{value}</p>
        <p className="mt-1 text-xs text-muted">{detail}</p>
      </CardContent>
    </Card>
  );
}

function DailyBars({ data }: { data: WorkspaceAnalytics["queries"]["daily"] }) {
  const max = Math.max(...data.map((item) => item.count), 1);
  return (
    <div className="flex h-44 items-end gap-1.5 overflow-x-auto pb-2">
      {data.map((item) => (
        <div key={item.date} className="group flex min-w-6 flex-1 flex-col items-center gap-1.5">
          <span className="text-[10px] font-medium text-muted opacity-0 transition-opacity group-hover:opacity-100">
            {item.count}
          </span>
          <div
            className="flex w-full items-end justify-center"
            title={`${formatDate(item.date)}: ${pluralize(item.count, "question")}`}
          >
            <div
              className="w-full rounded-t-md bg-primary/70 transition-colors group-hover:bg-primary"
              style={{ height: `${Math.max(6, (item.count / max) * 130)}px` }}
            />
          </div>
          <span className="whitespace-nowrap text-[9px] text-muted">
            {new Date(item.date).getDate()}
          </span>
        </div>
      ))}
    </div>
  );
}

function StatusRow({
  label,
  value,
  total,
  tone,
}: {
  label: string;
  value: number;
  total: number;
  tone: OutcomeTone;
}) {
  const ratio = total > 0 ? value / total : 0;
  return (
    <div>
      <div className="mb-1.5 flex items-center justify-between text-xs">
        <span className="text-muted">{label}</span>
        <span className="font-medium">{value}</span>
      </div>
      <div className="h-2 overflow-hidden rounded-full bg-surface-2">
        <div
          className={cn(
            "h-full rounded-full",
            tone === "success" && "bg-success",
            tone === "warning" && "bg-warning",
            tone === "danger" && "bg-danger",
          )}
          style={{ width: `${Math.max(0, ratio * 100)}%` }}
        />
      </div>
    </div>
  );
}

function StatLine({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between">
      <span className="text-muted">{label}</span>
      <span className="font-medium">{value}</span>
    </div>
  );
}

function percent(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  return `${Math.round(value * 100)}%`;
}

function ms(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  return `${Math.round(value)} ms`;
}

function AnalyticsSkeleton() {
  return (
    <div>
      <Skeleton className="h-4 w-32" />
      <Skeleton className="mt-4 h-8 w-64" />
      <Skeleton className="mt-2 h-4 w-96 max-w-full" />
      <div className="mt-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {[0, 1, 2, 3].map((item) => (
          <Skeleton key={item} className="h-32" />
        ))}
      </div>
      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Skeleton className="h-64" />
        <Skeleton className="h-64" />
      </div>
    </div>
  );
}
