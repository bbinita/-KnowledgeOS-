import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  BookOpen,
  Clock3,
  FileSearch,
  Layers,
  MessageSquare,
  Search,
  Send,
  ShieldCheck,
  Sparkles,
  TriangleAlert,
} from "lucide-react";
import { useRef, useState, type MutableRefObject } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { CitationText } from "@/components/citations/CitationText";
import { SourceList } from "@/components/citations/SourceList";
import { FeedbackButtons } from "@/components/feedback/FeedbackButtons";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import { PageHeader } from "@/components/ui/PageHeader";
import { Select, Textarea } from "@/components/ui/Input";
import { Skeleton } from "@/components/ui/Skeleton";
import { useToast } from "@/context/ToastContext";
import { api, getErrorMessage } from "@/lib/api";
import { cn, relativeTime } from "@/lib/utils";
import type { RagAnswer, RetrievalMode } from "@/types";

const statusTone = {
  answered: "success",
  insufficient_evidence: "warning",
  failed: "danger",
} as const;

const modeHelp: Record<RetrievalMode, string> = {
  hybrid: "Vector similarity and PostgreSQL full-text search, fused with reciprocal rank fusion.",
  semantic: "Cosine similarity over local embeddings only.",
  keyword: "PostgreSQL full-text search only; good for exact names and identifiers.",
};

export function WorkspaceAskPage() {
  const { workspaceId } = useParams<{ workspaceId: string }>();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { toast } = useToast();

  const [question, setQuestion] = useState("");
  const [mode, setMode] = useState<RetrievalMode>("hybrid");
  const [answer, setAnswer] = useState<RagAnswer | null>(null);
  const [selectedCitation, setSelectedCitation] = useState<number | null>(null);
  const citationRefs = useRef<Record<number, HTMLDivElement | null>>({});

  const workspaceQuery = useQuery({
    queryKey: ["workspace", workspaceId],
    queryFn: () => api.workspace(workspaceId as string),
    enabled: Boolean(workspaceId),
  });

  const historyQuery = useQuery({
    queryKey: ["queries", workspaceId],
    queryFn: () => api.queries(workspaceId as string),
    enabled: Boolean(workspaceId) && Boolean(workspaceQuery.data),
  });

  const askMutation = useMutation({
    mutationFn: (payload: { question: string; retrieval_mode: RetrievalMode }) =>
      api.ask(workspaceId as string, payload),
    onSuccess: (data) => {
      setAnswer(data);
      setSelectedCitation(null);
      void queryClient.invalidateQueries({ queryKey: ["queries", workspaceId] });
      if (data.status === "insufficient_evidence") {
        toast({
          title: "No grounded answer",
          description: "The retrieved passages did not contain enough evidence.",
          variant: "info",
        });
      }
    },
    onError: (error) => {
      toast({
        title: "Could not answer the question",
        description: getErrorMessage(error),
        variant: "error",
      });
    },
  });

  const submit = () => {
    const trimmed = question.trim();
    if (trimmed.length < 3 || askMutation.isPending) return;
    askMutation.mutate({ question: trimmed, retrieval_mode: mode });
  };

  const openCitation = (marker: number) => {
    setSelectedCitation(marker);
    citationRefs.current[marker]?.scrollIntoView({ behavior: "smooth", block: "center" });
  };

  if (workspaceQuery.isLoading) return <AskSkeleton />;

  if (workspaceQuery.isError || !workspaceQuery.data) {
    return (
      <EmptyState
        icon={BookOpen}
        title="Workspace not found"
        description="It may have been deleted, or your account does not have access to it."
        action={
          <Button variant="secondary" onClick={() => navigate("/workspaces")}>
            <ArrowLeft className="h-4 w-4" />
            Back to workspaces
          </Button>
        }
      />
    );
  }

  const workspace = workspaceQuery.data;
  const history = historyQuery.data?.results ?? [];

  return (
    <div>
      <div className="mb-4">
        <Link
          to={`/workspaces/${workspace.id}`}
          className="inline-flex items-center gap-1.5 text-sm text-muted transition-colors hover:text-foreground"
        >
          <ArrowLeft className="h-4 w-4" />
          {workspace.name}
        </Link>
      </div>

      <PageHeader
        title="Ask this workspace"
        description="Answers are generated only from your processed documents, with citations to the passages used."
        eyebrow={
          <Badge tone="brand">
            <Sparkles className="h-3 w-3" />
            Grounded RAG
          </Badge>
        }
      />

      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_320px]">
        <div className="space-y-5">
          <Card>
            <CardContent className="space-y-3">
              <Textarea
                rows={4}
                value={question}
                onChange={(event) => setQuestion(event.target.value.slice(0, 2000))}
                onKeyDown={(event) => {
                  if ((event.metaKey || event.ctrlKey) && event.key === "Enter") {
                    event.preventDefault();
                    submit();
                  }
                }}
                placeholder="Ask something answerable from this workspace, for example: What does the paper say about hybrid retrieval?"
                aria-label="Question"
                className="min-h-28 resize-y"
                autoFocus
              />
              <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <div className="flex flex-wrap items-center gap-3">
                  <Select
                    value={mode}
                    onChange={(event) => setMode(event.target.value as RetrievalMode)}
                    className="w-44"
                    aria-label="Retrieval mode"
                  >
                    <option value="hybrid">Hybrid search</option>
                    <option value="semantic">Semantic only</option>
                    <option value="keyword">Keyword only</option>
                  </Select>
                  <p className="max-w-md text-xs text-muted">{modeHelp[mode]}</p>
                </div>
                <Button
                  onClick={submit}
                  loading={askMutation.isPending}
                  disabled={question.trim().length < 3}
                  className="shrink-0"
                >
                  {askMutation.isPending ? null : <Send className="h-4 w-4" />}
                  Ask
                </Button>
              </div>
              <p className="text-[11px] text-muted/80">
                {question.length}/2000 · Ctrl/⌘ + Enter to send. The model is instructed to say
                when the evidence is insufficient.
              </p>
            </CardContent>
          </Card>

          {askMutation.isPending ? (
            <Card>
              <CardContent className="space-y-3 p-6">
                <div className="flex items-center gap-2 text-sm text-muted">
                  <Search className="h-4 w-4 animate-pulse" />
                  Retrieving passages and generating a grounded answer…
                </div>
                <Skeleton className="h-4 w-2/3" />
                <Skeleton className="h-4 w-full" />
                <Skeleton className="h-4 w-5/6" />
              </CardContent>
            </Card>
          ) : answer ? (
            <AnswerCard
              workspaceId={workspace.id}
              answer={answer}
              selectedCitation={selectedCitation}
              onSelectCitation={openCitation}
              citationRefs={citationRefs}
            />
          ) : (
            <Card>
              <CardContent>
                <EmptyState
                  className="border-0 bg-transparent py-10"
                  icon={MessageSquare}
                  title="Ask your first question"
                  description={
                    workspace.document_count === 0
                      ? "This workspace has no documents yet. Upload a PDF, Markdown or text file, then come back."
                      : "Try asking for a definition, a comparison, or what a document says about a specific topic."
                  }
                  action={
                    workspace.document_count === 0 ? (
                      <Button
                        variant="secondary"
                        onClick={() => navigate(`/workspaces/${workspace.id}`)}
                      >
                        <ArrowLeft className="h-4 w-4" />
                        Go to documents
                      </Button>
                    ) : undefined
                  }
                />
              </CardContent>
            </Card>
          )}
        </div>

        <div className="space-y-5">
          <Card>
            <CardHeader>
              <CardTitle>How grounding works</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4 pt-3">
              <Step
                icon={Search}
                title="Retrieve"
                text="Your question is embedded locally and matched against indexed passages."
              />
              <Step
                icon={Layers}
                title="Fuse"
                text="Vector and full-text rankings are merged so exact terms and meaning both count."
              />
              <Step
                icon={ShieldCheck}
                title="Validate"
                text="Only citations that point to retrieved chunks survive; invented markers are removed."
              />
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Your recent questions</CardTitle>
            </CardHeader>
            <CardContent className="pt-3">
              {historyQuery.isLoading ? (
                <div className="space-y-2">
                  <Skeleton className="h-12" />
                  <Skeleton className="h-12" />
                </div>
              ) : history.length === 0 ? (
                <p className="text-sm text-muted">
                  Questions you ask here are saved for this workspace.
                </p>
              ) : (
                <div className="space-y-1.5">
                  {history.map((item) => (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => {
                        setAnswer(item);
                        setQuestion(item.question);
                        setMode(item.retrieval_mode);
                        setSelectedCitation(null);
                      }}
                      className={cn(
                        "w-full rounded-lg px-2.5 py-2 text-left transition-colors hover:bg-surface-2",
                        answer?.id === item.id && "bg-surface-2",
                      )}
                    >
                      <span className="line-clamp-2 text-sm font-medium">{item.question}</span>
                      <span className="mt-1 flex items-center gap-2 text-[11px] text-muted">
                        <Clock3 className="h-3 w-3" />
                        {relativeTime(item.created_at)}
                        <span
                          className={cn(
                            "h-1.5 w-1.5 rounded-full",
                            item.status === "answered"
                              ? "bg-success"
                              : item.status === "insufficient_evidence"
                                ? "bg-warning"
                                : "bg-danger",
                          )}
                        />
                        {item.status.replace("_", " ")}
                      </span>
                    </button>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}

function Step({
  icon: Icon,
  title,
  text,
}: {
  icon: typeof Search;
  title: string;
  text: string;
}) {
  return (
    <div className="flex gap-3">
      <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
        <Icon className="h-4 w-4" />
      </div>
      <div>
        <p className="text-sm font-medium">{title}</p>
        <p className="mt-0.5 text-xs leading-relaxed text-muted">{text}</p>
      </div>
    </div>
  );
}

function AnswerCard({
  workspaceId,
  answer,
  selectedCitation,
  onSelectCitation,
  citationRefs,
}: {
  workspaceId: string;
  answer: RagAnswer;
  selectedCitation: number | null;
  onSelectCitation: (marker: number) => void;
  citationRefs: MutableRefObject<Record<number, HTMLDivElement | null>>;
}) {
  const insufficient = answer.status === "insufficient_evidence";
  const failed = answer.status === "failed";

  return (
    <Card className="overflow-hidden">
      <CardHeader className="items-start border-b border-border pb-4">
        <div>
          <CardTitle className="flex items-center gap-2">
            {failed ? (
              <TriangleAlert className="h-4 w-4" />
            ) : insufficient ? (
              <FileSearch className="h-4 w-4" />
            ) : (
              <Sparkles className="h-4 w-4" />
            )}
            {failed ? "Request failed" : "Answer"}
          </CardTitle>
          <p className="mt-1 line-clamp-2 text-sm text-muted">{answer.question}</p>
        </div>
        <Badge tone={statusTone[answer.status]} className="shrink-0 capitalize">
          {answer.status.replace("_", " ")}
        </Badge>
      </CardHeader>

      <CardContent className="space-y-5">
        {failed ? (
          <div className="rounded-xl border border-danger/25 bg-danger/5 p-4 text-sm text-danger">
            {answer.error_message || "This request did not complete. Please try again."}
          </div>
        ) : (
          <div
            className={cn(
              "text-[15px] leading-7",
              insufficient && "rounded-xl border border-warning/25 bg-warning/5 p-4 text-sm",
            )}
          >
            <CitationText
              text={answer.answer}
              citations={answer.citations}
              onSelect={onSelectCitation}
            />
          </div>
        )}

        <SourceList
          citations={answer.citations}
          selected={selectedCitation}
          onSelect={onSelectCitation}
          citationRefs={citationRefs}
          meta={`${answer.retrieved_chunk_count} passages retrieved`}
        />

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border pt-3">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-muted">
            {answer.model ? <span>{answer.model}</span> : null}
            {answer.latency_ms !== null ? <span>{answer.latency_ms} ms total</span> : null}
            {answer.total_tokens !== null ? <span>{answer.total_tokens} tokens</span> : null}
            <span>{answer.retrieval_mode} retrieval</span>
          </div>
          {!failed && answer.status === "answered" ? (
            <FeedbackButtons
              workspaceId={workspaceId}
              targetId={answer.id}
              kind="query"
              initial={answer.my_feedback}
            />
          ) : null}
        </div>
      </CardContent>
    </Card>
  );
}

function AskSkeleton() {
  return (
    <div>
      <Skeleton className="h-4 w-32" />
      <Skeleton className="mt-4 h-8 w-64" />
      <Skeleton className="mt-2 h-4 w-96 max-w-full" />
      <div className="mt-6 grid gap-5 lg:grid-cols-[minmax(0,1fr)_320px]">
        <Skeleton className="h-72" />
        <Skeleton className="h-72" />
      </div>
    </div>
  );
}
