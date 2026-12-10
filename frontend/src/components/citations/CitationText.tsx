import type { Citation } from "@/types";
import { cn } from "@/lib/utils";

const CITATION_GROUP = /(\[\d+(?:\s*,\s*\d+)*\])/g;
const CITATION_SINGLE = /^\[(\d+(?:\s*,\s*\d+)*)\]$/;

/**
 * Renders generated prose and turns validated `[n]` markers into source
 * buttons. Markers the backend stripped or that are missing from the citation
 * list stay as plain text, so a stale answer can never look like a live source.
 */
export function CitationText({
  text,
  citations,
  onSelect,
  className,
}: {
  text: string;
  citations: Citation[];
  onSelect?: (marker: number) => void;
  className?: string;
}) {
  const known = new Set(citations.map((citation) => citation.marker));
  const parts = text.split(CITATION_GROUP);

  return (
    <span className={cn("whitespace-pre-wrap", className)}>
      {parts.map((part, index) => {
        const match = part.match(CITATION_SINGLE);
        if (!match) return <span key={index}>{part}</span>;

        const markers = match[1]
          .split(",")
          .map((value) => Number(value.trim()))
          .filter((marker) => known.has(marker));

        if (markers.length === 0) return <span key={index}>{part}</span>;

        return (
          <span key={index}>
            {markers.map((marker) => (
              <CitationMarker
                key={marker}
                marker={marker}
                onSelect={onSelect}
                className="mx-0.5 align-baseline"
              />
            ))}
          </span>
        );
      })}
    </span>
  );
}

export function CitationMarker({
  marker,
  onSelect,
  className,
}: {
  marker: number;
  onSelect?: (marker: number) => void;
  className?: string;
}) {
  if (!onSelect) {
    return (
      <span
        className={cn(
          "inline-flex h-5 min-w-5 items-center justify-center rounded bg-primary/10 px-1 text-[11px] font-semibold text-primary",
          className,
        )}
      >
        {marker}
      </span>
    );
  }

  return (
    <button
      type="button"
      onClick={() => onSelect(marker)}
      className={cn(
        "inline-flex h-5 min-w-5 items-center justify-center rounded bg-primary/10 px-1 text-[11px] font-semibold text-primary transition-colors hover:bg-primary/20",
        className,
      )}
      aria-label={`Show source ${marker}`}
    >
      {marker}
    </button>
  );
}
