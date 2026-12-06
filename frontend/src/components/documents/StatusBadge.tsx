import type { DocumentStatus } from "@/types";

import { Badge } from "@/components/ui/Badge";

const config: Record<
  DocumentStatus,
  { label: string; tone: "neutral" | "brand" | "success" | "warning" | "danger" | "info" }
> = {
  uploaded: { label: "Uploaded", tone: "neutral" },
  queued: { label: "Queued", tone: "info" },
  extracting: { label: "Extracting", tone: "warning" },
  chunking: { label: "Chunking", tone: "warning" },
  embedding: { label: "Embedding", tone: "warning" },
  ready: { label: "Ready", tone: "success" },
  failed: { label: "Failed", tone: "danger" },
};

export function StatusBadge({ status }: { status: DocumentStatus }) {
  const item = config[status] ?? { label: status, tone: "neutral" as const };
  return (
    <Badge tone={item.tone}>
      <span className="h-1.5 w-1.5 rounded-full bg-current" />
      {item.label}
    </Badge>
  );
}
