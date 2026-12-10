import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  ArrowRight,
  FileText,
  FolderOpen,
  HardDrive,
  Plus,
  Sparkles,
  ThumbsUp,
  TriangleAlert,
  UploadCloud,
} from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { ActivityFeed } from "@/components/dashboard/ActivityFeed";
import { RecentDocuments } from "@/components/dashboard/RecentDocuments";
import { StatCard } from "@/components/dashboard/StatCard";
import { WorkspaceFormDialog } from "@/components/workspaces/WorkspaceFormDialog";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader, CardTitle } from "@/components/ui/Card";
import { PageHeader } from "@/components/ui/PageHeader";
import { Skeleton } from "@/components/ui/Skeleton";
import { useAuth } from "@/context/AuthContext";
import { api } from "@/lib/api";
import { formatBytes } from "@/lib/utils";
import type { DocumentStatus } from "@/types";

const PROCESSING_STATUSES: DocumentStatus[] = ["queued", "extracting", "chunking", "embedding"];

export function DashboardPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [createOpen, setCreateOpen] = useState(false);

  const dashboardQuery = useQuery({ queryKey: ["dashboard"], queryFn: api.dashboard });

  if (dashboardQuery.isLoading) return <DashboardSkeleton />;

  if (dashboardQuery.isError || !dashboardQuery.data) {
    return (
      <div>
        <PageHeader title="Dashboard" description="Your knowledge at a glance." />
        <Card className="p-8 text-center">
          <p className="text-sm font-medium">Could not load the dashboard.</p>
          <p className="mt-1 text-sm text-muted">Check that the API is running, then try again.</p>
          <Button className="mt-4" variant="secondary" onClick={() => dashboardQuery.refetch()}>
            Retry
          </Button>
        </Card>
      </div>
    );
  }

  const data = dashboardQuery.data;
  const processing = PROCESSING_STATUSES.reduce(
    (total, status) => total + (data.documents_by_status[status] ?? 0),
    0,
  );
  const firstName = user?.first_name || user?.display_name?.split(" ")[0] || "there";

  return (
    <div>
      <PageHeader
        title={`Welcome back, ${firstName}`}
        description="Keep your sources organized, ask grounded questions, and review answer quality from stored runs."
        actions={
          <>
            <Button variant="secondary" onClick={() => navigate("/workspaces")}>
              <FolderOpen className="h-4 w-4" />
              Workspaces
            </Button>
            <Button onClick={() => setCreateOpen(true)}>
              <Plus className="h-4 w-4" />
              New workspace
            </Button>
          </>
        }
      />

      {data.workspace_count === 0 ? (
        <Card className="relative mb-6 overflow-hidden p-7 sm:p-9">
          <div className="absolute -right-16 -top-20 h-64 w-64 rounded-full bg-primary/10 blur-3xl" />
          <div className="relative max-w-2xl">
            <Badge tone="brand">
              <Sparkles className="h-3.5 w-3.5" />
              Getting started
            </Badge>
            <h2 className="mt-4 text-xl font-semibold tracking-tight sm:text-2xl">
              Turn scattered documents into a research workspace
            </h2>
            <p className="mt-2 text-sm leading-relaxed text-muted">
              A workspace keeps related sources together, so retrieval and citations stay scoped to
              the documents you choose.
            </p>

            <div className="mt-6 grid gap-3 sm:grid-cols-3">
              {[
                { step: "1", title: "Create a workspace", text: "Name it after a project or topic." },
                { step: "2", title: "Upload sources", text: "PDFs, Markdown notes and text files." },
                {
                  step: "3",
                  title: "Ask grounded questions",
                  text: "Hybrid search, citations and feedback.",
                },
              ].map((item) => (
                <div key={item.step} className="rounded-xl border border-border bg-surface-2/50 p-4">
                  <div className="flex h-7 w-7 items-center justify-center rounded-full bg-primary/10 text-xs font-semibold text-primary">
                    {item.step}
                  </div>
                  <p className="mt-2.5 text-sm font-medium">{item.title}</p>
                  <p className="mt-1 text-xs leading-relaxed text-muted">{item.text}</p>
                </div>
              ))}
            </div>

            <Button className="mt-6" onClick={() => setCreateOpen(true)}>
              <Plus className="h-4 w-4" />
              Create your first workspace
            </Button>
          </div>
        </Card>
      ) : (
        <div className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <StatCard
            label="Workspaces"
            value={data.workspace_count}
            hint="Sources grouped by project"
            icon={FolderOpen}
          />
          <StatCard
            label="Documents"
            value={data.document_count}
            hint="Across all your workspaces"
            icon={FileText}
            tone="info"
          />
          <StatCard
            label="Storage used"
            value={formatBytes(data.storage_bytes)}
            hint="Uploaded source files"
            icon={HardDrive}
            tone="success"
          />
          <StatCard
            label="In processing"
            value={processing}
            hint={processing === 0 ? "Nothing queued right now" : "Queued or being indexed"}
            icon={UploadCloud}
            tone="warning"
          />
        </div>
      )}

      {data.workspace_count > 0 ? (
        <div className="mb-6 grid gap-4 sm:grid-cols-3">
          <StatCard
            label="Questions · 7 days"
            value={data.queries_7d}
            hint="Grounded asks and chat turns"
            icon={Activity}
            tone="info"
          />
          <StatCard
            label="Failed · 7 days"
            value={data.failed_queries_7d}
            hint={
              data.queries_7d > 0
                ? `${Math.round((data.failed_queries_7d / data.queries_7d) * 100)}% of all questions`
                : "No failures recorded"
            }
            icon={TriangleAlert}
            tone="warning"
          />
          <StatCard
            label="Helpful votes · 7 days"
            value={data.helpful_feedback_7d}
            hint={`${data.not_helpful_feedback_7d} not-helpful votes`}
            icon={ThumbsUp}
            tone="success"
          />
        </div>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <Card>
          <CardHeader className="items-center border-b border-border pb-4">
            <div>
              <CardTitle>Recent documents</CardTitle>
              <p className="mt-1 text-sm text-muted">The latest sources you added.</p>
            </div>
            <Link
              to="/workspaces"
              className="inline-flex items-center gap-1 text-sm font-medium text-primary hover:text-primary-hover"
            >
              View all
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </CardHeader>
          <RecentDocuments documents={data.recent_documents} />
        </Card>

        <Card>
          <CardHeader className="border-b border-border pb-4">
            <div>
              <CardTitle>Recent activity</CardTitle>
              <p className="mt-1 text-sm text-muted">Workspace and upload events.</p>
            </div>
          </CardHeader>
          <ActivityFeed items={data.recent_activity} />
        </Card>
      </div>

      <WorkspaceFormDialog
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        onCreated={(workspace) => navigate(`/workspaces/${workspace.id}`)}
      />
    </div>
  );
}

function DashboardSkeleton() {
  return (
    <div>
      <Skeleton className="h-8 w-64" />
      <Skeleton className="mt-2 h-4 w-96 max-w-full" />
      <div className="mt-8 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {Array.from({ length: 4 }).map((_, index) => (
          <Skeleton key={index} className="h-[116px]" />
        ))}
      </div>
      <div className="mt-6 grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <Skeleton className="h-72" />
        <Skeleton className="h-72" />
      </div>
    </div>
  );
}
