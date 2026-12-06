import { FileText } from "lucide-react";
import { Link } from "react-router-dom";

import { StatusBadge } from "@/components/documents/StatusBadge";
import { formatBytes, relativeTime } from "@/lib/utils";
import type { DocumentItem } from "@/types";

export function RecentDocuments({ documents }: { documents: DocumentItem[] }) {
  if (documents.length === 0) {
    return (
      <p className="px-5 py-8 text-center text-sm text-muted">
        No documents yet. Open a workspace to upload your first source.
      </p>
    );
  }

  return (
    <ul className="divide-y divide-border/70">
      {documents.map((document) => (
        <li key={document.id}>
          <Link
            to={`/workspaces/${document.workspace_id}`}
            className="flex items-center gap-3 px-5 py-3 transition-colors hover:bg-surface-2/60"
          >
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
              <FileText className="h-4 w-4" />
            </div>
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-medium">{document.original_filename}</p>
              <p className="text-xs text-muted">
                {formatBytes(document.size_bytes)} · {relativeTime(document.created_at)}
              </p>
            </div>
            <StatusBadge status={document.status} />
          </Link>
        </li>
      ))}
    </ul>
  );
}
