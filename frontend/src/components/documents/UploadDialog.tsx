import { AlertCircle, CheckCircle2, FileText, Loader2, UploadCloud, X } from "lucide-react";
import { useRef, useState, type DragEvent } from "react";
import { useQueryClient } from "@tanstack/react-query";

import { Button } from "@/components/ui/Button";
import { Modal } from "@/components/ui/Modal";
import { useToast } from "@/context/ToastContext";
import { getErrorMessage, uploadDocument } from "@/lib/api";
import { cn, formatBytes } from "@/lib/utils";

const ALLOWED_EXTENSIONS = [".pdf", ".txt", ".md", ".markdown"];
const MAX_SIZE_BYTES = 25 * 1024 * 1024;

type ItemStatus = "ready" | "uploading" | "done" | "error";

interface QueueItem {
  id: string;
  file: File;
  progress: number;
  status: ItemStatus;
  error?: string;
}

function makeId(): string {
  return typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID()
    : `${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

function extensionOf(filename: string): string {
  const index = filename.lastIndexOf(".");
  return index === -1 ? "" : filename.slice(index).toLowerCase();
}

export function UploadDialog({
  workspaceId,
  open,
  onClose,
}: {
  workspaceId: string;
  open: boolean;
  onClose: () => void;
}) {
  const [items, setItems] = useState<QueueItem[]>([]);
  const [isDragging, setIsDragging] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const queryClient = useQueryClient();
  const { toast } = useToast();

  const uploading = items.some((item) => item.status === "uploading");
  const pending = items.filter((item) => item.status === "ready" || item.status === "error");
  const allDone = items.length > 0 && items.every((item) => item.status === "done");

  const addFiles = (fileList: FileList | File[]) => {
    const accepted: QueueItem[] = [];
    for (const file of Array.from(fileList)) {
      if (!ALLOWED_EXTENSIONS.includes(extensionOf(file.name))) {
        toast({
          title: "Unsupported file type",
          description: `${file.name} — use PDF, TXT or Markdown.`,
          variant: "error",
        });
        continue;
      }
      if (file.size > MAX_SIZE_BYTES) {
        toast({
          title: "File is too large",
          description: `${file.name} exceeds the 25 MB limit.`,
          variant: "error",
        });
        continue;
      }
      const duplicate = [...items, ...accepted].some(
        (item) => item.file.name === file.name && item.file.size === file.size,
      );
      if (duplicate) continue;
      accepted.push({ id: makeId(), file, progress: 0, status: "ready" });
    }
    if (accepted.length > 0) setItems((current) => [...current, ...accepted]);
  };

  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setIsDragging(false);
    if (uploading) return;
    addFiles(event.dataTransfer.files);
  };

  const updateItem = (id: string, patch: Partial<QueueItem>) => {
    setItems((current) => current.map((item) => (item.id === id ? { ...item, ...patch } : item)));
  };

  const startUploads = async () => {
    for (const item of pending) {
      updateItem(item.id, { status: "uploading", progress: 0, error: undefined });
      try {
        await uploadDocument(workspaceId, item.file, {
          onProgress: (progress) => updateItem(item.id, { progress }),
        });
        updateItem(item.id, { status: "done", progress: 100 });
        toast({ title: "Document uploaded", description: item.file.name, variant: "success" });
        void queryClient.invalidateQueries({ queryKey: ["documents", workspaceId] });
        void queryClient.invalidateQueries({ queryKey: ["workspace", workspaceId] });
        void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
      } catch (error) {
        const message = getErrorMessage(error, "Upload failed.");
        updateItem(item.id, { status: "error", error: message });
        toast({ title: "Upload failed", description: message, variant: "error" });
      }
    }
  };

  const close = () => {
    if (uploading) return;
    setItems([]);
    onClose();
  };

  return (
    <Modal
      open={open}
      onClose={close}
      closeDisabled={uploading}
      title="Upload documents"
      description="PDF, TXT and Markdown files up to 25 MB each."
      footer={
        <>
          <Button variant="secondary" onClick={close} disabled={uploading}>
            {allDone ? "Done" : "Close"}
          </Button>
          <Button onClick={startUploads} loading={uploading} disabled={pending.length === 0}>
            Upload {pending.length > 0 ? `${pending.length} file${pending.length === 1 ? "" : "s"}` : ""}
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <div
          onDragOver={(event) => {
            event.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={handleDrop}
          className={cn(
            "flex flex-col items-center justify-center rounded-xl border border-dashed px-6 py-10 text-center transition-colors",
            isDragging
              ? "border-primary bg-primary/5"
              : "border-border bg-surface-2/50 hover:border-primary/40",
          )}
        >
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-primary/10 text-primary">
            <UploadCloud className="h-5 w-5" />
          </div>
          <p className="mt-3 text-sm font-medium">
            Drag & drop files here, or{" "}
            <button
              type="button"
              onClick={() => inputRef.current?.click()}
              className="text-primary hover:text-primary-hover"
            >
              browse
            </button>
          </p>
          <p className="mt-1 text-xs text-muted">PDF, TXT or Markdown · up to 25 MB</p>
          <input
            ref={inputRef}
            type="file"
            multiple
            accept=".pdf,.txt,.md,.markdown"
            className="hidden"
            onChange={(event) => {
              if (event.target.files) addFiles(event.target.files);
              event.target.value = "";
            }}
          />
        </div>

        {items.length > 0 ? (
          <ul className="space-y-2">
            {items.map((item) => (
              <li key={item.id} className="rounded-lg border border-border bg-surface p-3">
                <div className="flex items-center gap-3">
                  <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-surface-2 text-muted">
                    <FileText className="h-4 w-4" />
                  </div>
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium">{item.file.name}</p>
                    <p className="text-xs text-muted">
                      {formatBytes(item.file.size)}
                      {item.status === "error" && item.error ? ` · ${item.error}` : ""}
                    </p>
                  </div>
                  <div className="shrink-0">
                    {item.status === "done" ? (
                      <CheckCircle2 className="h-5 w-5 text-success" />
                    ) : item.status === "error" ? (
                      <AlertCircle className="h-5 w-5 text-danger" />
                    ) : item.status === "uploading" ? (
                      <Loader2 className="h-5 w-5 animate-spin text-primary" />
                    ) : (
                      <button
                        type="button"
                        onClick={() => setItems((current) => current.filter((entry) => entry.id !== item.id))}
                        className="rounded p-1 text-muted hover:text-danger"
                        aria-label={`Remove ${item.file.name}`}
                      >
                        <X className="h-4 w-4" />
                      </button>
                    )}
                  </div>
                </div>
                {item.status === "uploading" ? (
                  <div className="mt-2.5 h-1.5 w-full overflow-hidden rounded-full bg-surface-2">
                    <div
                      className="h-full rounded-full bg-primary transition-all"
                      style={{ width: `${item.progress}%` }}
                    />
                  </div>
                ) : null}
              </li>
            ))}
          </ul>
        ) : null}

        {allDone ? (
          <p className="text-sm text-muted">
            All files uploaded. They will be processed once the ingestion pipeline lands in Phase 2.
          </p>
        ) : null}
      </div>
    </Modal>
  );
}
