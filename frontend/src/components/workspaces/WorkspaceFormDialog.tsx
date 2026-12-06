import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/Button";
import { Field, Input, Textarea } from "@/components/ui/Input";
import { Modal } from "@/components/ui/Modal";
import { useToast } from "@/context/ToastContext";
import { api, getErrorMessage, getFieldErrors } from "@/lib/api";
import type { Workspace } from "@/types";

interface WorkspaceFormDialogProps {
  open: boolean;
  onClose: () => void;
  workspace?: Workspace;
  onCreated?: (workspace: Workspace) => void;
}

export function WorkspaceFormDialog({
  open,
  onClose,
  workspace,
  onCreated,
}: WorkspaceFormDialogProps) {
  const isEdit = Boolean(workspace);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [submitting, setSubmitting] = useState(false);
  const queryClient = useQueryClient();
  const { toast } = useToast();

  useEffect(() => {
    if (!open) return;
    setName(workspace?.name ?? "");
    setDescription(workspace?.description ?? "");
    setErrors({});
  }, [open, workspace]);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!name.trim()) {
      setErrors({ name: "Workspace name is required." });
      return;
    }
    setSubmitting(true);
    setErrors({});
    try {
      const payload = { name: name.trim(), description: description.trim() };
      const result = workspace
        ? await api.updateWorkspace(workspace.id, payload)
        : await api.createWorkspace(payload);

      void queryClient.invalidateQueries({ queryKey: ["workspaces"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
      if (workspace) {
        queryClient.setQueryData(["workspace", workspace.id], result);
      }
      toast({
        title: isEdit ? "Workspace updated" : "Workspace created",
        description: result.name,
        variant: "success",
      });
      onClose();
      onCreated?.(result);
    } catch (error) {
      const fieldErrors = getFieldErrors(error);
      setErrors(fieldErrors);
      if (Object.keys(fieldErrors).length === 0) {
        toast({ title: "Could not save workspace", description: getErrorMessage(error), variant: "error" });
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      closeDisabled={submitting}
      title={isEdit ? "Edit workspace" : "New workspace"}
      description={
        isEdit
          ? "Rename the workspace or update its description."
          : "Group related documents so questions stay scoped to the right sources."
      }
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={submitting}>
            Cancel
          </Button>
          <Button type="submit" form="workspace-form" loading={submitting}>
            {isEdit ? "Save changes" : "Create workspace"}
          </Button>
        </>
      }
    >
      <form id="workspace-form" onSubmit={handleSubmit} className="space-y-4" noValidate>
        <Field label="Name" htmlFor="workspace-name" error={errors.name}>
          <Input
            id="workspace-name"
            value={name}
            onChange={(event) => setName(event.target.value)}
            placeholder="Machine Learning Research"
            maxLength={120}
            required
            autoFocus
          />
        </Field>
        <Field
          label="Description"
          htmlFor="workspace-description"
          error={errors.description}
          hint="Optional. What is this workspace for?"
        >
          <Textarea
            id="workspace-description"
            value={description}
            onChange={(event) => setDescription(event.target.value)}
            placeholder="Papers, notes and docs for the retrieval experiments."
            rows={3}
          />
        </Field>
      </form>
    </Modal>
  );
}
