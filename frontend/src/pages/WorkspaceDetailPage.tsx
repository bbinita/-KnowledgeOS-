import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  BarChart3,
  BrainCircuit,
  CalendarDays,
  FileText,
  FolderOpen,
  Layers,
  MessageSquare,
  Pencil,
  ScrollText,
  Search,
  Sparkles,
  Trash2,
  UploadCloud,
  Users,
} from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { DocumentTable } from "@/components/documents/DocumentTable";
import { UploadDialog } from "@/components/documents/UploadDialog";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader, CardTitle } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import { Input, Select } from "@/components/ui/Input";
import { PageHeader } from "@/components/ui/PageHeader";
import { Skeleton } from "@/components/ui/Skeleton";
import { WorkspaceFormDialog } from "@/components/workspaces/WorkspaceFormDialog";
import { useToast } from "@/context/ToastContext";
import { api, getErrorMessage } from "@/lib/api";
import { formatDate, pluralize } from "@/lib/utils";
import type { DocumentItem } from "@/types";

const PAGE_SIZE = 10;

const roleTone = { owner: "brand", editor: "info", viewer: "neutral" } as const;

export function WorkspaceDetailPage() {
  const { workspaceId } = useParams<{ workspaceId: string }>();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { toast } = useToast();

  const workspaceQuery = useQuery({
    queryKey: ["workspace", workspaceId],
    queryFn: () => api.workspace(workspaceId as string),
    enabled: Boolean(workspaceId),
  });

  const [searchInput, setSearchInput] = useState("");
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setSearch(searchInput.trim());
      setPage(1);
    }, 300);
    return () => window.clearTimeout(timer);
  }, [searchInput]);

  const documentsQuery = useQuery({
    queryKey: ["documents", workspaceId, page, search, status],
    queryFn: () =>
      api.documents(workspaceId as string, { page, search, status }),
    enabled: Boolean(workspaceId) && Boolean(workspaceQuery.data),
    placeholderData: (previous) => previous,
    // Ingestion is asynchronous. Poll only while a document is still moving
    // through the pipeline, then stop so an idle page makes no requests.
    refetchInterval: (query) => {
      const data = query.state.data;
      if (!data) return false;
      const processing = data.results.some(
        (document) => document.status !== "ready" && document.status !== "failed",
      );
      return processing ? 2500 : false;
    },
  });

  const [uploadOpen, setUploadOpen] = useState(false);
  const [editOpen, setEditOpen] = useState(false);
  const [deleteWorkspaceOpen, setDeleteWorkspaceOpen] = useState(false);
  const [deletingWorkspace, setDeletingWorkspace] = useState(false);
  const [documentToDelete, setDocumentToDelete] = useState<DocumentItem | null>(null);
  const [deletingDocument, setDeletingDocument] = useState(false);

  if (workspaceQuery.isLoading) return <DetailSkeleton />;

  if (workspaceQuery.isError || !workspaceQuery.data) {
    return (
      <EmptyState
        icon={FolderOpen}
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
  const isOwner = workspace.role === "owner";
  const documents = documentsQuery.data?.results ?? [];
  const total = documentsQuery.data?.count ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const hasFilters = Boolean(search || status);

  const handleDeleteWorkspace = async () => {
    setDeletingWorkspace(true);
    try {
      await api.deleteWorkspace(workspace.id);
      void queryClient.invalidateQueries({ queryKey: ["workspaces"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
      toast({ title: "Workspace deleted", description: workspace.name, variant: "success" });
      navigate("/workspaces", { replace: true });
    } catch (error) {
      toast({ title: "Could not delete workspace", description: getErrorMessage(error), variant: "error" });
      setDeletingWorkspace(false);
      setDeleteWorkspaceOpen(false);
    }
  };

  const handleDeleteDocument = async () => {
    if (!documentToDelete) return;
    setDeletingDocument(true);
    try {
      await api.deleteDocument(documentToDelete.id);
      void queryClient.invalidateQueries({ queryKey: ["documents", workspaceId] });
      void queryClient.invalidateQueries({ queryKey: ["workspace", workspaceId] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
      toast({
        title: "Document deleted",
        description: documentToDelete.original_filename,
        variant: "success",
      });
      if (documents.length === 1 && page > 1) setPage((current) => current - 1);
      setDocumentToDelete(null);
    } catch (error) {
      toast({ title: "Could not delete document", description: getErrorMessage(error), variant: "error" });
    } finally {
      setDeletingDocument(false);
    }
  };

  return (
    <div>
      <div className="mb-4">
        <Link
          to="/workspaces"
          className="inline-flex items-center gap-1.5 text-sm text-muted transition-colors hover:text-foreground"
        >
          <ArrowLeft className="h-4 w-4" />
          Workspaces
        </Link>
      </div>

      <PageHeader
        title={workspace.name}
        description={workspace.description || "No description yet."}
        eyebrow={
          <Badge tone={roleTone[workspace.role] ?? "neutral"} className="capitalize">
            {workspace.role}
          </Badge>
        }
        actions={
          <>
            <Button
              variant="secondary"
              onClick={() => navigate(`/workspaces/${workspace.id}/chat`)}
            >
              <MessageSquare className="h-4 w-4" />
              Chat
            </Button>
            <Button
              variant="secondary"
              onClick={() => navigate(`/workspaces/${workspace.id}/research`)}
            >
              <Layers className="h-4 w-4" />
              Research
            </Button>
            <Button
              variant="secondary"
              onClick={() => navigate(`/workspaces/${workspace.id}/ask`)}
            >
              <Sparkles className="h-4 w-4" />
              Ask
            </Button>
            <Button
              variant="secondary"
              onClick={() => navigate(`/workspaces/${workspace.id}/agent`)}
            >
              <BrainCircuit className="h-4 w-4" />
              Agent
            </Button>
            <Button
              variant="secondary"
              onClick={() => navigate(`/workspaces/${workspace.id}/analytics`)}
            >
              <BarChart3 className="h-4 w-4" />
              Analytics
            </Button>
            {isOwner ? (
              <Button
                variant="ghost"
                onClick={() => navigate(`/workspaces/${workspace.id}/audit`)}
              >
                <ScrollText className="h-4 w-4" />
                Audit
              </Button>
            ) : null}
            {canEdit ? (
              <Button onClick={() => setUploadOpen(true)}>
                <UploadCloud className="h-4 w-4" />
                Upload
              </Button>
            ) : null}
            {isOwner ? (
              <>
                <Button variant="secondary" onClick={() => setEditOpen(true)}>
                  <Pencil className="h-4 w-4" />
                  Edit
                </Button>
                <Button variant="secondary" onClick={() => setDeleteWorkspaceOpen(true)}>
                  <Trash2 className="h-4 w-4" />
                  Delete
                </Button>
              </>
            ) : null}
          </>
        }
      />

      <div className="mb-6 grid gap-3 sm:grid-cols-3">
        <Card className="flex items-center gap-3 p-4">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-primary/10 text-primary">
            <FileText className="h-4 w-4" />
          </div>
          <div>
            <p className="text-xs text-muted">Documents</p>
            <p className="text-lg font-semibold leading-tight">{workspace.document_count}</p>
          </div>
        </Card>
        <Card className="flex items-center gap-3 p-4">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-accent/10 text-accent">
            <CalendarDays className="h-4 w-4" />
          </div>
          <div>
            <p className="text-xs text-muted">Created</p>
            <p className="text-sm font-medium leading-tight">{formatDate(workspace.created_at)}</p>
          </div>
        </Card>
        <Card className="flex items-center gap-3 p-4">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-success/10 text-success">
            <Users className="h-4 w-4" />
          </div>
          <div>
            <p className="text-xs text-muted">Your access</p>
            <p className="text-sm font-medium capitalize leading-tight">{workspace.role}</p>
          </div>
        </Card>
      </div>

      <Card>
        <CardHeader className="items-center border-b border-border pb-4">
          <div>
            <CardTitle>Document library</CardTitle>
            <p className="mt-1 text-sm text-muted">
              {pluralize(total, "document")} in this workspace
            </p>
          </div>
        </CardHeader>

        <div className="flex flex-col gap-2 border-b border-border p-4 sm:flex-row sm:items-center">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted" />
            <Input
              value={searchInput}
              onChange={(event) => setSearchInput(event.target.value)}
              placeholder="Search documents by filename…"
              className="pl-9"
              aria-label="Search documents"
            />
          </div>
          <Select
            value={status}
            onChange={(event) => {
              setStatus(event.target.value);
              setPage(1);
            }}
            className="sm:w-44"
            aria-label="Filter by status"
          >
            <option value="">All statuses</option>
            <option value="uploaded">Uploaded</option>
            <option value="queued">Queued</option>
            <option value="extracting">Extracting</option>
            <option value="chunking">Chunking</option>
            <option value="embedding">Embedding</option>
            <option value="ready">Ready</option>
            <option value="failed">Failed</option>
          </Select>
        </div>

        {documentsQuery.isLoading ? (
          <div className="space-y-3 p-5">
            {Array.from({ length: 4 }).map((_, index) => (
              <Skeleton key={index} className="h-14" />
            ))}
          </div>
        ) : documentsQuery.isError ? (
          <div className="p-8 text-center">
            <p className="text-sm font-medium">Could not load documents.</p>
            <Button className="mt-3" variant="secondary" size="sm" onClick={() => documentsQuery.refetch()}>
              Retry
            </Button>
          </div>
        ) : documents.length === 0 ? (
          <div className="p-4">
            <EmptyState
              className="border-0 bg-transparent py-10"
              icon={FileText}
              title={hasFilters ? "No matching documents" : "No documents yet"}
              description={
                hasFilters
                  ? "Try a different filename or clear the status filter."
                  : canEdit
                    ? "Upload PDFs, Markdown notes or text files to start building this knowledge base."
                    : "The workspace owner has not uploaded any documents yet."
              }
              action={
                hasFilters ? (
                  <Button
                    variant="secondary"
                    onClick={() => {
                      setSearchInput("");
                      setStatus("");
                    }}
                  >
                    Clear filters
                  </Button>
                ) : canEdit ? (
                  <Button onClick={() => setUploadOpen(true)}>
                    <UploadCloud className="h-4 w-4" />
                    Upload documents
                  </Button>
                ) : undefined
              }
            />
          </div>
        ) : (
          <DocumentTable
            documents={documents}
            canEdit={canEdit}
            onDelete={setDocumentToDelete}
          />
        )}

        {total > 0 ? (
          <div className="flex flex-col gap-3 border-t border-border px-5 py-3 sm:flex-row sm:items-center sm:justify-between">
            <p className="text-xs text-muted">
              Showing {(page - 1) * PAGE_SIZE + 1}–{Math.min(page * PAGE_SIZE, total)} of {total}
              <span className="ml-2 text-muted/70">Page {page} of {totalPages}</span>
            </p>
            <div className="flex gap-2">
              <Button
                size="sm"
                variant="secondary"
                disabled={!documentsQuery.data?.previous}
                onClick={() => setPage((current) => Math.max(1, current - 1))}
              >
                Previous
              </Button>
              <Button
                size="sm"
                variant="secondary"
                disabled={!documentsQuery.data?.next}
                onClick={() => setPage((current) => current + 1)}
              >
                Next
              </Button>
            </div>
          </div>
        ) : null}
      </Card>

      <UploadDialog
        workspaceId={workspace.id}
        open={uploadOpen}
        onClose={() => setUploadOpen(false)}
      />

      <WorkspaceFormDialog
        open={editOpen}
        onClose={() => setEditOpen(false)}
        workspace={workspace}
      />

      <ConfirmDialog
        open={deleteWorkspaceOpen}
        onClose={() => setDeleteWorkspaceOpen(false)}
        onConfirm={handleDeleteWorkspace}
        loading={deletingWorkspace}
        title="Delete this workspace?"
        description={`"${workspace.name}" and all of its documents will be permanently deleted, including the stored files. This cannot be undone.`}
        confirmLabel="Delete workspace"
      />

      <ConfirmDialog
        open={documentToDelete !== null}
        onClose={() => setDocumentToDelete(null)}
        onConfirm={handleDeleteDocument}
        loading={deletingDocument}
        title="Delete this document?"
        description={`"${documentToDelete?.original_filename ?? ""}" will be removed from the workspace and deleted from storage.`}
        confirmLabel="Delete document"
      />
    </div>
  );
}

function DetailSkeleton() {
  return (
    <div>
      <Skeleton className="h-4 w-28" />
      <Skeleton className="mt-4 h-8 w-72" />
      <Skeleton className="mt-2 h-4 w-96 max-w-full" />
      <div className="mt-6 grid gap-3 sm:grid-cols-3">
        {Array.from({ length: 3 }).map((_, index) => (
          <Skeleton key={index} className="h-[72px]" />
        ))}
      </div>
      <Skeleton className="mt-6 h-80" />
    </div>
  );
}
