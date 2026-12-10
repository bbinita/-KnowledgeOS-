import type { MutableRefObject } from "react";

import { cn } from "@/lib/utils";
import type { Citation } from "@/types";

interface SourceListProps {
  citations: Citation[];
  selected?: number | null;
  onSelect?: (marker: number) => void;
  citationRefs?: MutableRefObject<Record<number, HTMLDivElement | null>>;
  title?: string;
  meta?: string;
  className?: string;
}

/**
 * One citation card per marker. The same component serves RAG answers, study
 * packs and reports, so page ranges, chunk labels and the quote cap stay
 * consistent everywhere.
 */
export function SourceList({
  citations,
  selected = null,
  onSelect,
  citationRefs,
  title = "Sources",
  meta,
  className,
}: SourceListProps) {
  if (citations.length === 0) return null;

  return (
    <div className={cn("space-y-3", className)}>
      <div className="flex items-center justify-between gap-3">
        <h3 className="text-xs font-semibold uppercase tracking-wider text-muted">
          {title} · {citations.length}
        </h3>
        {meta ? <span className="text-[11px] text-muted">{meta}</span> : null}
      </div>
      <div className="space-y-2.5">
        {citations.map((citation) => (
          <div
            key={citation.marker}
            ref={(node) => {
              if (citationRefs) citationRefs.current[citation.marker] = node;
            }}
            className={cn(
              "rounded-xl border p-3.5 transition-colors",
              selected === citation.marker
                ? "border-primary/50 bg-primary/5"
                : "border-border bg-surface-2/40",
            )}
          >
            <div className="mb-2 flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => onSelect?.(citation.marker)}
                disabled={!onSelect}
                className="flex h-6 min-w-6 items-center justify-center rounded-md bg-primary px-1.5 text-xs font-semibold text-primary-foreground disabled:cursor-default"
                aria-label={`Source ${citation.marker}`}
              >
                {citation.marker}
              </button>
              <span className="truncate text-sm font-medium">{citation.filename}</span>
              {citation.page_start ? (
                <span className="text-[11px] text-muted">
                  {citation.page_start === citation.page_end
                    ? `page ${citation.page_start}`
                    : `pages ${citation.page_start}–${citation.page_end}`}
                </span>
              ) : null}
              <span className="ml-auto text-[11px] text-muted">
                chunk {citation.chunk_index + 1}
              </span>
            </div>
            <p className="line-clamp-5 whitespace-pre-wrap text-xs leading-relaxed text-muted">
              {citation.quote}
            </p>
          </div>
        ))}
      </div>
    </div>
  );
}
