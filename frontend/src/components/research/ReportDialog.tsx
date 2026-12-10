import { useMutation, useQueryClient } from "@tanstack/react-query";
import { FileSearch, Sparkles } from "lucide-react";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/Button";
import { Field, Input, Textarea } from "@/components/ui/Input";
import { Modal } from "@/components/ui/Modal";
import { useToast } from "@/context/ToastContext";
import { api, getErrorMessage } from "@/lib/api";
import type { DocumentItem, ResearchReport } from "@/types";

interface ReportDialogProps {
  workspaceId: string;
  documents: DocumentItem[];
  open: boolean;
  onClose: () => void;
  onCreated: (report: ResearchReport) => void;
}

export function ReportDialog({
  workspaceId,
  documents,
  open,
  onClose,
  onCreated,
}: ReportDialogProps) {
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const [title, setTitle] = useState("");
  const [focus, setFocus] = useState("");
  const [selected, setSelected] = useState<Set<string>>(new Set());

  useEffect(() => {
    if (!open) return;
    setTitle("");
    setFocus("");
    setSelected(new Set(documents.map((document) => document.id)));
  }, [open, documents]);

  const toggle = (documentId: string) => {
    setSelected((current) => {
      const next = new Set(current);
      if (next.has(documentId)) next.delete(documentId);
      else next.add(documentId);
      return next;
    });
  };

  const mutation = useMutation({
    mutationFn: () =>
      api.createReport(workspaceId, {
        title: title.trim(),
        focus: focus.trim(),
        document_ids: [...selected],
      }),
    onSuccess: (report) => {
      void queryClient.invalidateQueries({ queryKey: ["reports", workspaceId] });
      toast({
        title: "Report queued",
        description: "The worker is synthesizing the selected documents.",
        variant: "success",
      });
      onCreated(report);
      onClose();
    },
    onError: (error) => {
      toast({
        title: "Could not queue the report",
        description: getErrorMessage(error),
        variant: "error",
      });
    },
  });

  const valid = title.trim().length >= 3 && selected.size > 0;

  return (
    <Modal
      open={open}
      onClose={onClose}
      closeDisabled={mutation.isPending}
      title="Create a research report"
      description="Each document is mapped into cited notes, then one reduce call synthesizes the report. Only validated citations survive."
      size="lg"
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={mutation.isPending}>
            Cancel
          </Button>
          <Button
            onClick={() => mutation.mutate()}
            loading={mutation.isPending}
            disabled={!valid}
          >
            <Sparkles className="h-4 w-4" />
            Generate report
          </Button>
        </>
      }
    >
      {documents.length === 0 ? (
        <div className="flex gap-3 rounded-xl border border-border bg-surface-2/40 p-4 text-sm text-muted">
          <FileSearch className="mt-0.5 h-4 w-4 shrink-0" />
          <p>
            No processed documents yet. Upload and ingest at least one document before
            generating a report.
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          <Field label="Report title" htmlFor="report-title">
            <Input
              id="report-title"
              value={title}
              onChange={(event) => setTitle(event.target.value.slice(0, 200))}
              placeholder="e.g. How the two papers differ on retrieval"
              autoFocus
            />
          </Field>

          <Field
            label="Focus (optional)"
            htmlFor="report-focus"
            hint="Narrow the synthesis without limiting which evidence can be cited."
          >
            <Textarea
              id="report-focus"
              rows={2}
              value={focus}
              onChange={(event) => setFocus(event.target.value.slice(0, 1000))}
              placeholder="Compare their methods and note where the evidence is thin."
            />
          </Field>

          <div>
            <div className="mb-1.5 flex items-center justify-between">
              <span className="text-sm font-medium">Documents</span>
              <span className="text-[11px] text-muted">
                {selected.size} of {documents.length} selected
              </span>
            </div>
            <div className="max-h-56 space-y-1 overflow-y-auto rounded-xl border border-border p-1.5">
              {documents.map((document) => (
                <label
                  key={document.id}
                  className="flex cursor-pointer items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm transition-colors hover:bg-surface-2"
                >
                  <input
                    type="checkbox"
                    checked={selected.has(document.id)}
                    onChange={() => toggle(document.id)}
                    className="h-4 w-4 rounded border-border accent-[var(--color-primary)]"
                  />
                  <span className="min-w-0 flex-1 truncate">{document.original_filename}</span>
                  <span className="shrink-0 text-[11px] text-muted">
                    {document.page_count ? `${document.page_count} pages` : "text"}
                  </span>
                </label>
              ))}
            </div>
          </div>
        </div>
      )}
    </Modal>
  );
}
