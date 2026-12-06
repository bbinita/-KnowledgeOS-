import { FileText, FolderOpen } from "lucide-react";
import { Link } from "react-router-dom";

import { Badge } from "@/components/ui/Badge";
import { Card } from "@/components/ui/Card";
import { pluralize, relativeTime } from "@/lib/utils";
import type { Workspace } from "@/types";

const roleTone = {
  owner: "brand",
  editor: "info",
  viewer: "neutral",
} as const;

export function WorkspaceCard({ workspace }: { workspace: Workspace }) {
  return (
    <Link to={`/workspaces/${workspace.id}`} className="group block h-full">
      <Card className="flex h-full flex-col p-5 transition-all group-hover:-translate-y-0.5 group-hover:border-primary/40 group-hover:shadow-md">
        <div className="flex items-start justify-between gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-primary/10 text-primary">
            <FolderOpen className="h-5 w-5" />
          </div>
          <Badge tone={roleTone[workspace.role] ?? "neutral"} className="capitalize">
            {workspace.role}
          </Badge>
        </div>

        <h3 className="mt-4 truncate text-[15px] font-semibold">{workspace.name}</h3>
        <p className="mt-1 line-clamp-2 min-h-[2.5rem] text-sm text-muted">
          {workspace.description || "No description yet."}
        </p>

        <div className="mt-4 flex items-center gap-4 border-t border-border pt-3 text-xs text-muted">
          <span className="inline-flex items-center gap-1.5">
            <FileText className="h-3.5 w-3.5" />
            {pluralize(workspace.document_count, "document")}
          </span>
          <span>Updated {relativeTime(workspace.updated_at)}</span>
        </div>
      </Card>
    </Link>
  );
}
