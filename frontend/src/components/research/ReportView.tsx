import { FileSearch } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { CitationText } from "@/components/citations/CitationText";
import { SourceList } from "@/components/citations/SourceList";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import type { ReportSection, ResearchReport } from "@/types";

const SECTION_ORDER: Array<{ key: ReportSection; label: string; hint?: string }> = [
  { key: "introduction", label: "Introduction" },
  { key: "findings", label: "Key findings" },
  { key: "concepts", label: "Key concepts" },
  {
    key: "comparisons",
    label: "Comparisons across sources",
    hint: "Where the documents agree, differ, or are not directly comparable.",
  },
  {
    key: "evidence",
    label: "Evidence base",
    hint: "What the cited passages actually establish.",
  },
  {
    key: "limitations",
    label: "Limitations and gaps",
    hint: "What the available sources do not settle.",
  },
  { key: "conclusion", label: "Conclusion" },
];

export function ReportView({ report }: { report: ResearchReport }) {
  const [selected, setSelected] = useState<number | null>(null);
  const citationRefs = useRef<Record<number, HTMLDivElement | null>>({});

  useEffect(() => {
    if (selected === null) return;
    citationRefs.current[selected]?.scrollIntoView({
      behavior: "smooth",
      block: "center",
    });
  }, [selected]);

  const sections = SECTION_ORDER.filter(({ key }) => (report.sections[key] ?? "").trim());

  return (
    <div className="space-y-5">
      {sections.length === 0 ? (
        <Card>
          <CardContent className="flex gap-3 text-sm text-muted">
            <FileSearch className="mt-0.5 h-4 w-4 shrink-0" />
            This report has no rendered sections yet.
          </CardContent>
        </Card>
      ) : (
        sections.map(({ key, label, hint }) => (
          <Card key={key}>
            <CardHeader>
              <div>
                <CardTitle>{label}</CardTitle>
                {hint ? <p className="mt-1 text-xs text-muted">{hint}</p> : null}
              </div>
            </CardHeader>
            <CardContent className="pt-3 text-[15px] leading-7">
              <CitationText
                text={report.sections[key] ?? ""}
                citations={report.citations}
                onSelect={setSelected}
              />
            </CardContent>
          </Card>
        ))
      )}

      {report.citations.length > 0 ? (
        <Card>
          <CardContent>
            <SourceList
              citations={report.citations}
              selected={selected}
              onSelect={setSelected}
              citationRefs={citationRefs}
              meta={`${report.citations.length} cited passages`}
            />
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}
