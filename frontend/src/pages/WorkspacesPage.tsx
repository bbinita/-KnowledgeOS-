import { useQuery } from "@tanstack/react-query";
import { FolderOpen, Plus } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router-dom";

import { WorkspaceCard } from "@/components/workspaces/WorkspaceCard";
import { WorkspaceFormDialog } from "@/components/workspaces/WorkspaceFormDialog";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import { PageHeader } from "@/components/ui/PageHeader";
import { Skeleton } from "@/components/ui/Skeleton";
import { api } from "@/lib/api";

export function WorkspacesPage() {
  const [createOpen, setCreateOpen] = useState(false);
  const navigate = useNavigate();
  const workspacesQuery = useQuery({ queryKey: ["workspaces"], queryFn: api.workspaces });

  return (
    <div>
      <PageHeader
        title="Workspaces"
        description="Every workspace is an isolated knowledge base with its own documents and access."
        actions={
          <Button onClick={() => setCreateOpen(true)}>
            <Plus className="h-4 w-4" />
            New workspace
          </Button>
        }
      />

      {workspacesQuery.isLoading ? (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {Array.from({ length: 6 }).map((_, index) => (
            <Skeleton key={index} className="h-[190px]" />
          ))}
        </div>
      ) : workspacesQuery.isError ? (
        <Card className="p-8 text-center">
          <p className="text-sm font-medium">Could not load workspaces.</p>
          <Button className="mt-4" variant="secondary" onClick={() => workspacesQuery.refetch()}>
            Retry
          </Button>
        </Card>
      ) : workspacesQuery.data && workspacesQuery.data.results.length > 0 ? (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {workspacesQuery.data.results.map((workspace) => (
            <WorkspaceCard key={workspace.id} workspace={workspace} />
          ))}
        </div>
      ) : (
        <EmptyState
          icon={FolderOpen}
          title="No workspaces yet"
          description="Create your first workspace to start collecting the documents you want to research."
          action={
            <Button onClick={() => setCreateOpen(true)}>
              <Plus className="h-4 w-4" />
              Create workspace
            </Button>
          }
        />
      )}

      <WorkspaceFormDialog
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        onCreated={(workspace) => navigate(`/workspaces/${workspace.id}`)}
      />
    </div>
  );
}
