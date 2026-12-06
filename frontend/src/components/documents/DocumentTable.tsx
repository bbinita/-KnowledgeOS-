import { Download, FileText, Trash2 } from "lucide-react";

import { api } from "@/lib/api";
import { formatBytes, formatDate } from "@/lib/utils";
import type { DocumentItem } from "@/types";

import { StatusBadge } from "./StatusBadge";

interface DocumentTableProps {
  documents: DocumentItem[];
  canEdit: boolean;
  onDelete: (document: DocumentItem) => void;
}

export function DocumentTable({ documents, canEdit, onDelete }: DocumentTableProps) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[680px] text-sm">
        <thead>
          <tr className="border-b border-border text-left text-[11px] uppercase tracking-wider text-muted">
            <th className="px-5 py-3 font-medium">Document</th>
            <th className="px-3 py-3 font-medium">Status</th>
            <th className="px-3 py-3 font-medium">Size</th>
            <th className="px-3 py-3 font-medium">Uploaded</th>
            <th className="px-5 py-3 text-right font-medium">Actions</th>
          </tr>
        </thead>
        <tbody>
          {documents.map((document) => (
            <tr
              key={document.id}
              className="border-b border-border/70 last:border-0 hover:bg-surface-2/60"
            >
              <td className="px-5 py-3">
                <div className="flex items-center gap-3">
                  <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
                    <FileText className="h-4 w-4" />
                  </div>
                  <div className="min-w-0">
                    <p className="max-w-[280px] truncate font-medium">{document.original_filename}</p>
                    <p className="text-xs text-muted">{document.mime_type}</p>
                  </div>
                </div>
              </td>
              <td className="px-3 py-3">
                <StatusBadge status={document.status} />
              </td>
              <td className="whitespace-nowrap px-3 py-3 text-muted">
                {formatBytes(document.size_bytes)}
              </td>
              <td className="whitespace-nowrap px-3 py-3 text-muted">
                {formatDate(document.created_at)}
              </td>
              <td className="px-5 py-3">
                <div className="flex items-center justify-end gap-1">
                  <a
                    href={api.downloadUrl(document.id)}
                    className="rounded-md p-2 text-muted transition-colors hover:bg-surface-2 hover:text-foreground"
                    title="Download"
                    aria-label={`Download ${document.original_filename}`}
                  >
                    <Download className="h-4 w-4" />
                  </a>
                  {canEdit ? (
                    <button
                      type="button"
                      onClick={() => onDelete(document)}
                      className="rounded-md p-2 text-muted transition-colors hover:bg-danger/10 hover:text-danger"
                      title="Delete"
                      aria-label={`Delete ${document.original_filename}`}
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  ) : null}
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
