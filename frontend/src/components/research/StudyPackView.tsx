import { CheckCircle2, ChevronDown, RotateCw, XCircle } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { CitationMarker, CitationText } from "@/components/citations/CitationText";
import { SourceList } from "@/components/citations/SourceList";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { cn } from "@/lib/utils";
import type { DocumentBrief, Flashcard, QuizItem } from "@/types";

export function StudyPackView({ brief }: { brief: DocumentBrief }) {
  const [selected, setSelected] = useState<number | null>(null);
  const citationRefs = useRef<Record<number, HTMLDivElement | null>>({});

  useEffect(() => {
    if (selected === null) return;
    citationRefs.current[selected]?.scrollIntoView({
      behavior: "smooth",
      block: "center",
    });
  }, [selected]);

  const hasSummary = Boolean(brief.summary) && brief.sections.length === 0;

  return (
    <div className="space-y-5">
      {hasSummary ? (
        <Card>
          <CardHeader>
            <CardTitle>Overview</CardTitle>
          </CardHeader>
          <CardContent className="pt-3 text-[15px] leading-7">
            <CitationText
              text={brief.summary}
              citations={brief.citations}
              onSelect={setSelected}
            />
          </CardContent>
        </Card>
      ) : null}

      {brief.sections.length > 0 ? (
        <Card>
          <CardHeader>
            <CardTitle>Section summaries</CardTitle>
            <span className="text-[11px] text-muted">{brief.sections.length} sections</span>
          </CardHeader>
          <CardContent className="space-y-5 pt-4">
            {brief.sections.map((section, index) => (
              <section key={`${section.heading}-${index}`} className="space-y-1.5">
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="text-sm font-semibold">{section.heading}</h3>
                  {section.page_start ? (
                    <span className="text-[11px] text-muted">
                      {section.page_start === section.page_end
                        ? `page ${section.page_start}`
                        : `pages ${section.page_start}–${section.page_end}`}
                    </span>
                  ) : null}
                </div>
                <div className="text-sm leading-7 text-muted">
                  <CitationText
                    text={section.summary}
                    citations={brief.citations}
                    onSelect={setSelected}
                  />
                </div>
              </section>
            ))}
          </CardContent>
        </Card>
      ) : null}

      {brief.key_findings.length > 0 ? (
        <Card>
          <CardHeader>
            <CardTitle>Key findings</CardTitle>
            <span className="text-[11px] text-muted">
              {brief.key_findings.length} findings
            </span>
          </CardHeader>
          <CardContent className="pt-4">
            <ul className="space-y-3">
              {brief.key_findings.map((finding, index) => (
                <li key={index} className="flex gap-3 text-sm leading-7">
                  <span className="mt-1 flex h-5 w-5 shrink-0 items-center justify-center rounded-md bg-primary/10 text-[11px] font-semibold text-primary">
                    {index + 1}
                  </span>
                  <span>
                    <CitationText
                      text={finding.text}
                      citations={brief.citations}
                      onSelect={setSelected}
                    />
                  </span>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      ) : null}

      {brief.glossary.length > 0 ? (
        <Card>
          <CardHeader>
            <CardTitle>Glossary</CardTitle>
            <span className="text-[11px] text-muted">{brief.glossary.length} terms</span>
          </CardHeader>
          <CardContent className="grid gap-3 pt-4 sm:grid-cols-2">
            {brief.glossary.map((term, index) => (
              <div
                key={`${term.term}-${index}`}
                className="rounded-xl border border-border bg-surface-2/40 p-3.5"
              >
                <p className="text-sm font-semibold">{term.term}</p>
                <p className="mt-1 text-sm leading-relaxed text-muted">
                  <CitationText
                    text={term.definition}
                    citations={brief.citations}
                    onSelect={setSelected}
                  />
                </p>
              </div>
            ))}
          </CardContent>
        </Card>
      ) : null}

      {brief.flashcards.length > 0 ? (
        <Card>
          <CardHeader>
            <CardTitle>Flashcards</CardTitle>
            <span className="text-[11px] text-muted">
              {brief.flashcards.length} cards
            </span>
          </CardHeader>
          <CardContent className="pt-4">
            <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
              {brief.flashcards.map((card, index) => (
                <FlashcardCard
                  key={index}
                  card={card}
                  number={index + 1}
                  citations={brief.citations}
                  onSelect={setSelected}
                />
              ))}
            </div>
          </CardContent>
        </Card>
      ) : null}

      {brief.quiz.length > 0 ? (
        <Card>
          <CardHeader>
            <CardTitle>Quiz</CardTitle>
            <span className="text-[11px] text-muted">{brief.quiz.length} questions</span>
          </CardHeader>
          <CardContent className="space-y-4 pt-4">
            {brief.quiz.map((item, index) => (
              <QuizCard
                key={index}
                item={item}
                number={index + 1}
                citations={brief.citations}
                onSelect={setSelected}
              />
            ))}
          </CardContent>
        </Card>
      ) : null}

      <Card>
        <CardContent>
          <SourceList
            citations={brief.citations}
            selected={selected}
            onSelect={setSelected}
            citationRefs={citationRefs}
            meta={`${brief.citations.length} cited passages`}
          />
        </CardContent>
      </Card>
    </div>
  );
}

function FlashcardCard({
  card,
  number,
  citations,
  onSelect,
}: {
  card: Flashcard;
  number: number;
  citations: DocumentBrief["citations"];
  onSelect: (marker: number) => void;
}) {
  const [flipped, setFlipped] = useState(false);

  return (
    <div className="flex min-h-[170px] flex-col rounded-xl border border-border bg-surface-2/40 p-4">
      <div className="mb-2 flex items-center justify-between">
        <span className="text-[10px] font-semibold uppercase tracking-wider text-muted">
          Card {number}
        </span>
        <CitationMarker marker={card.source} onSelect={onSelect} />
      </div>
      <div className="flex-1 text-sm leading-relaxed">
        {flipped ? (
          <CitationText text={card.back} citations={citations} onSelect={onSelect} />
        ) : (
          <p className="font-medium">{card.front}</p>
        )}
      </div>
      <button
        type="button"
        onClick={() => setFlipped((current) => !current)}
        className="mt-3 inline-flex items-center gap-1 self-start text-[11px] font-medium text-primary hover:underline"
      >
        <RotateCw className="h-3 w-3" />
        {flipped ? "Show question" : "Show answer"}
      </button>
    </div>
  );
}

function QuizCard({
  item,
  number,
  citations,
  onSelect,
}: {
  item: QuizItem;
  number: number;
  citations: DocumentBrief["citations"];
  onSelect: (marker: number) => void;
}) {
  const [choice, setChoice] = useState<number | null>(null);
  const answered = choice !== null;

  return (
    <div className="rounded-xl border border-border bg-surface-2/30 p-4">
      <div className="mb-3 flex items-start justify-between gap-3">
        <p className="text-sm font-medium">
          {number}. {item.question}
        </p>
        <CitationMarker marker={item.source} onSelect={onSelect} />
      </div>
      <div className="grid gap-2 sm:grid-cols-2">
        {item.options.map((option, index) => {
          const correct = answered && index === item.answer_index;
          const wrong = answered && choice === index && index !== item.answer_index;
          return (
            <button
              key={index}
              type="button"
              disabled={answered}
              onClick={() => setChoice(index)}
              className={cn(
                "flex items-center gap-2 rounded-lg border px-3 py-2 text-left text-sm transition-colors",
                correct
                  ? "border-success/40 bg-success/10 text-success"
                  : wrong
                    ? "border-danger/40 bg-danger/10 text-danger"
                    : "border-border bg-surface hover:bg-surface-2",
                answered && "disabled:cursor-default",
              )}
            >
              {correct ? (
                <CheckCircle2 className="h-4 w-4 shrink-0" />
              ) : wrong ? (
                <XCircle className="h-4 w-4 shrink-0" />
              ) : (
                <span className="flex h-4 w-4 shrink-0 items-center justify-center rounded-full border border-border text-[10px]">
                  {String.fromCharCode(65 + index)}
                </span>
              )}
              <span>{option}</span>
            </button>
          );
        })}
      </div>
      {answered ? (
        <div className="mt-3 space-y-2 border-t border-border pt-3 text-xs leading-relaxed text-muted">
          <p className="inline-flex items-center gap-1.5 font-medium">
            <ChevronDown className="h-3.5 w-3.5" />
            {choice === item.answer_index ? "Correct" : "Answer"}
          </p>
          {item.explanation ? (
            <p>
              <CitationText
                text={item.explanation}
                citations={citations}
                onSelect={onSelect}
              />
            </p>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
