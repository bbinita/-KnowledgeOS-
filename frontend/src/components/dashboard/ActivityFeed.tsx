import { FileUp, FolderPlus } from "lucide-react";
import { Link } from "react-router-dom";

import { relativeTime } from "@/lib/utils";
import type { ActivityItem } from "@/types";

export function ActivityFeed({ items }: { items: ActivityItem[] }) {
  if (items.length === 0) {
    return (
      <p className="px-5 py-8 text-center text-sm text-muted">
        Activity appears here as you create workspaces and upload documents.
      </p>
    );
  }

  return (
    <ul className="divide-y divide-border/70">
      {items.map((item) => {
        const Icon = item.type === "document.uploaded" ? FileUp : FolderPlus;
        return (
          <li key={`${item.type}-${item.at}-${item.title}`} className="flex items-start gap-3 px-5 py-3.5">
            <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-surface-2 text-muted">
              <Icon className="h-4 w-4" />
            </div>
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm">
                <span className="text-muted">
                  {item.type === "document.uploaded" ? "Uploaded " : "Created "}
                </span>
                <span className="font-medium">{item.title}</span>
              </p>
              <p className="mt-0.5 text-xs text-muted">
                <Link
                  to={`/workspaces/${item.workspace_id}`}
                  className="hover:text-primary"
                >
                  {item.workspace_name}
                </Link>
                <span className="mx-1.5">·</span>
                {relativeTime(item.at)}
              </p>
            </div>
          </li>
        );
      })}
    </ul>
  );
}
