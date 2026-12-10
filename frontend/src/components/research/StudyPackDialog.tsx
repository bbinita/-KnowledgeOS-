import { useMutation, useQueryClient } from "@tanstack/react-query";
import { BookOpen, Sparkles } from "lucide-react";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/Button";
import { Field, Select } from "@/components/ui/Input";
import { Modal } from "@/components/ui/Modal";
import { useToast } from "@/context/ToastContext";
import { api, getErrorMessage } from "@/lib/api";
import type { DocumentBrief, DocumentItem } from "@/types";

interface StudyPackDialogProps {
  workspaceId: string;
  documents: DocumentItem[];
  briefs: DocumentBrief[];
  open: boolean;
  onClose: () => void;
  onQueued: (brief: DocumentBrief) => void;
}

export function StudyPackDialog({
  workspaceId,
  documents,
  briefs,
  open,
  onClose,
  onQueued,
}: StudyPackDialogProps) {
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const [documentId, setDocumentId] = useState("");

  const existing = new Map(briefs.map((brief) => [brief.document_id, brief]));
  const selected = documents.find((document) => document.id === documentId);
  const selectedBrief = selected ? existing.get(selected.id) : undefined;

  useEffect(() => {
    if (!open) return;
    setDocumentId(documents[0]?.id ?? "");
  }, [open, documents]);

  const mutation = useMutation({
    mutationFn: () => api.generateBrief(workspaceId, documentId),
    onSuccess: (brief) => {
      void queryClient.invalidateQueries({ queryKey: ["briefs", workspaceId] });
      void queryClient.invalidateQueries({
        queryKey: ["brief", workspaceId, documentId],
      });
      toast({
        title: selectedBrief ? "Study pack regenerating" : "Study pack queued",
        description: brief.filename,
        variant: "success",
      });
      onQueued(brief);
      onClose();
    },
    onError: (error) => {
      toast({
        title: "Could not queue the study pack",
        description: getErrorMessage(error),
        variant: "error",
      });
    },
  });

  return (
    <Modal
      open={open}
      onClose={onClose}
      closeDisabled={mutation.isPending}
      title="Generate a study pack"
      description="A document is processed in bounded batches, then condensed into a summary, findings, glossary, flashcards and a quiz."
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={mutation.isPending}>
            Cancel
          </Button>
          <Button
            onClick={() => mutation.mutate()}
            loading={mutation.isPending}
            disabled={!documentId}
          >
            <Sparkles className="h-4 w-4" />
            {selectedBrief ? "Regenerate" : "Generate"}
          </Button>
        </>
      }
    >
      {documents.length === 0 ? (
        <div className="flex gap-3 rounded-xl border border-border bg-surface-2/40 p-4 text-sm text-muted">
          <BookOpen className="mt-0.5 h-4 w-4 shrink-0" />
          <p>
            No processed documents yet. Upload a file and wait until its status is
            <span className="font-medium text-foreground"> Ready</span>, then return here.
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          <Field label="Document" htmlFor="study-document">
            <Select
              id="study-document"
              value={documentId}
              onChange={(event) => setDocumentId(event.target.value)}
            >
              {documents.map((document) => (
                <option key={document.id} value={document.id}>
                  {document.original_filename}
                  {existing.has(document.id) ? " (has a study pack)" : ""}
                </option>
              ))}
            </Select>
          </Field>
          <div className="rounded-xl border border-border bg-surface-2/40 p-3.5 text-xs leading-relaxed text-muted">
            {selectedBrief ? (
              <>
                Regenerating replaces the current study pack for this document and uses
                fresh provider calls. Citations are validated against the document again.
              </>
            ) : (
              <>
                Generation runs in the background. You can leave this page; the study
                pack appears in the list when the worker finishes.
              </>
            )}
          </div>
        </div>
      )}
    </Modal>
  );
}
