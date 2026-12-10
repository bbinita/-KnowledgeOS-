import { Loader2 } from "lucide-react";

import { Badge } from "@/components/ui/Badge";
import type { GenerationStatus } from "@/types";

const config: Record<
  GenerationStatus,
  { label: string; tone: "neutral" | "brand" | "success" | "warning" | "danger" | "info" }
> = {
  queued: { label: "Queued", tone: "info" },
  running: { label: "Generating", tone: "warning" },
  ready: { label: "Ready", tone: "success" },
  failed: { label: "Failed", tone: "danger" },
};

export function GenerationBadge({ status }: { status: GenerationStatus }) {
  const item = config[status] ?? { label: status, tone: "neutral" as const };
  return (
    <Badge tone={item.tone}>
      {status === "running" ? (
        <Loader2 className="h-3 w-3 animate-spin" />
      ) : (
        <span className="h-1.5 w-1.5 rounded-full bg-current" />
      )}
      {item.label}
    </Badge>
  );
}

export function isGenerating(status: GenerationStatus): boolean {
  return status === "queued" || status === "running";
}
