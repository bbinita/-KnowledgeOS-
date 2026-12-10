import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, ScrollText, ShieldAlert } from "lucide-react";
import { Link, useParams } from "react-router-dom";

import { Badge } from "@/components/ui/Badge";
import { Card, CardContent } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import { PageHeader } from "@/components/ui/PageHeader";
import { Skeleton } from "@/components/ui/Skeleton";
import { api, getErrorMessage } from "@/lib/api";
import { formatDateTime } from "@/lib/utils";

const actionTone: Record<string, "success" | "warning" | "danger" | "info" | "neutral"> = {
  "workspace.created": "success",
  "workspace.updated": "info",
  "workspace.deleted": "danger",
  "document.uploaded": "success",
  "document.deleted": "danger",
  "document.downloaded": "info",
  "report.queued": "info",
  "report.deleted": "warning",
  "feedback.submitted": "warning",
};

export function WorkspaceAuditPage() {
  const { workspaceId } = useParams<{ workspaceId: string }>();

  const workspaceQuery = useQuery({
    queryKey: ["workspace", workspaceId],
    queryFn: () => api.workspace(workspaceId as string),
    enabled: Boolean(workspaceId),
  });

  const auditQuery = useQuery({
    queryKey: ["audit", workspaceId],
    queryFn: () => api.auditEvents(workspaceId as string),
    enabled: Boolean(workspaceId),
  });

  if (workspaceQuery.isLoading || auditQuery.isLoading) return <AuditSkeleton />;

  if (auditQuery.isError) {
    return (
      <EmptyState
        icon={ShieldAlert}
        title="Audit log unavailable"
        description={getErrorMessage(auditQuery.error)}
        action={
          <Link
            to={`/workspaces/${workspaceId}`}
            className="text-sm font-medium text-primary hover:underline"
          >
            Back to workspace
          </Link>
        }
      />
    );
  }

  const events = auditQuery.data?.results ?? [];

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
        title="Audit log"
        description="Append-only record of workspace mutations. Visible to the workspace owner only; document and chat content is never stored here."
        eyebrow={<Badge tone="neutral">Owner only</Badge>}
      />

      {events.length === 0 ? (
        <EmptyState
          icon={ScrollText}
          title="No audit events yet"
          description="Uploading documents, generating reports and changing workspace settings will appear here."
        />
      ) : (
        <Card>
          <CardContent className="divide-y divide-border p-0">
            {events.map((event) => (
              <div key={event.id} className="flex flex-col gap-2 p-4 sm:flex-row sm:items-start sm:justify-between">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone={actionTone[event.action] ?? "neutral"}>{event.action}</Badge>
                    <span className="text-xs text-muted">{event.actor_email || "system"}</span>
                  </div>
                  <p className="mt-1.5 text-sm">
                    {event.target_type ? (
                      <span className="text-muted">
                        {event.target_type} · <span className="font-mono text-xs">{event.target_id}</span>
                      </span>
                    ) : (
                      <span className="text-muted">No target</span>
                    )}
                  </p>
                  {Object.keys(event.metadata).length > 0 ? (
                    <p className="mt-1 line-clamp-2 text-xs text-muted">
                      {Object.entries(event.metadata)
                        .map(([key, value]) => `${key}: ${String(value)}`)
                        .join(" · ")}
                    </p>
                  ) : null}
                </div>
                <div className="shrink-0 text-left text-xs text-muted sm:text-right">
                  <p>{formatDateTime(event.created_at)}</p>
                  {event.ip_address ? <p className="mt-0.5 font-mono">{event.ip_address}</p> : null}
                </div>
              </div>
            ))}
          </CardContent>
        </Card>
      )}
    </div>
  );
}

function AuditSkeleton() {
  return (
    <div>
      <Skeleton className="h-4 w-32" />
      <Skeleton className="mt-4 h-8 w-56" />
      <Skeleton className="mt-2 h-4 w-96 max-w-full" />
      <Skeleton className="mt-6 h-96" />
    </div>
  );
}
