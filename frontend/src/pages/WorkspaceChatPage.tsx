import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  ChevronDown,
  Loader2,
  MessageSquare,
  Pencil,
  Plus,
  Send,
  Sparkles,
  Trash2,
  TriangleAlert,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";

import { CitationText } from "@/components/citations/CitationText";
import { SourceList } from "@/components/citations/SourceList";
import { FeedbackButtons } from "@/components/feedback/FeedbackButtons";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { EmptyState } from "@/components/ui/EmptyState";
import { Select, Textarea } from "@/components/ui/Input";
import { Modal } from "@/components/ui/Modal";
import { PageHeader } from "@/components/ui/PageHeader";
import { Skeleton } from "@/components/ui/Skeleton";
import { useToast } from "@/context/ToastContext";
import { api, getErrorMessage } from "@/lib/api";
import { cn, relativeTime } from "@/lib/utils";
import type { ChatMessage, Conversation, RetrievalMode } from "@/types";

const modeHelp: Record<RetrievalMode, string> = {
  hybrid: "Vector + keyword search",
  semantic: "Vector similarity only",
  keyword: "Full-text search only",
};

export function WorkspaceChatPage() {
  const { workspaceId } = useParams<{ workspaceId: string }>();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const [searchParams, setSearchParams] = useSearchParams();
  const selectedId = searchParams.get("c");

  const [question, setQuestion] = useState("");
  const [mode, setMode] = useState<RetrievalMode>("hybrid");
  const [renameTarget, setRenameTarget] = useState<Conversation | null>(null);
  const [renameTitle, setRenameTitle] = useState("");
  const [deleteTarget, setDeleteTarget] = useState<Conversation | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);

  const workspaceQuery = useQuery({
    queryKey: ["workspace", workspaceId],
    queryFn: () => api.workspace(workspaceId as string),
    enabled: Boolean(workspaceId),
  });

  const conversationsQuery = useQuery({
    queryKey: ["conversations", workspaceId],
    queryFn: () => api.conversations(workspaceId as string),
    enabled: Boolean(workspaceId) && Boolean(workspaceQuery.data),
  });

  const messagesQuery = useQuery({
    queryKey: ["messages", workspaceId, selectedId],
    queryFn: () => api.messages(workspaceId as string, selectedId as string),
    enabled: Boolean(workspaceId) && Boolean(selectedId) && Boolean(workspaceQuery.data),
  });

  const createMutation = useMutation({
    mutationFn: () => api.createConversation(workspaceId as string),
    onSuccess: (conversation) => {
      void queryClient.invalidateQueries({ queryKey: ["conversations", workspaceId] });
      setSearchParams({ c: conversation.id });
    },
    onError: (error) => {
      toast({
        title: "Could not start a chat",
        description: getErrorMessage(error),
        variant: "error",
      });
    },
  });

  const sendMutation = useMutation({
    mutationFn: (payload: { question: string; retrieval_mode: RetrievalMode }) =>
      api.sendMessage(workspaceId as string, selectedId as string, payload),
    onSuccess: (turn) => {
      setQuestion("");
      void queryClient.invalidateQueries({
        queryKey: ["messages", workspaceId, selectedId],
      });
      void queryClient.invalidateQueries({ queryKey: ["conversations", workspaceId] });
      if (turn.assistant.status === "insufficient_evidence") {
        toast({
          title: "No grounded answer",
          description: "The retrieved passages did not contain enough evidence.",
          variant: "info",
        });
      } else if (turn.assistant.status === "failed") {
        toast({
          title: "The answer failed",
          description: turn.assistant.error_message || "Please try again.",
          variant: "error",
        });
      }
    },
    onError: (error) => {
      // A failed turn is still persisted with its error, so reload the thread
      // instead of leaving the optimistic pending bubble on screen.
      void queryClient.invalidateQueries({
        queryKey: ["messages", workspaceId, selectedId],
      });
      toast({
        title: "Could not send the message",
        description: getErrorMessage(error),
        variant: "error",
      });
    },
  });

  const renameMutation = useMutation({
    mutationFn: (payload: { id: string; title: string }) =>
      api.renameConversation(workspaceId as string, payload.id, payload.title),
    onSuccess: () => {
      setRenameTarget(null);
      void queryClient.invalidateQueries({ queryKey: ["conversations", workspaceId] });
    },
    onError: (error) => {
      toast({ title: "Could not rename", description: getErrorMessage(error), variant: "error" });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => api.deleteConversation(workspaceId as string, id),
    onSuccess: (_, id) => {
      setDeleteTarget(null);
      if (selectedId === id) setSearchParams({}, { replace: true });
      void queryClient.invalidateQueries({ queryKey: ["conversations", workspaceId] });
      toast({ title: "Conversation deleted", variant: "success" });
    },
    onError: (error) => {
      toast({
        title: "Could not delete conversation",
        description: getErrorMessage(error),
        variant: "error",
      });
    },
  });

  // Open the most recent thread when the page is reached without a selection.
  useEffect(() => {
    if (selectedId) return;
    const first = conversationsQuery.data?.results[0];
    if (first) setSearchParams({ c: first.id }, { replace: true });
  }, [conversationsQuery.data, selectedId, setSearchParams]);

  const messageCount = messagesQuery.data?.results.length ?? 0;
  useEffect(() => {
    const node = scrollRef.current;
    if (node) node.scrollTop = node.scrollHeight;
  }, [messageCount, selectedId, sendMutation.isPending]);

  if (workspaceQuery.isLoading) return <ChatSkeleton />;

  if (workspaceQuery.isError || !workspaceQuery.data) {
    return (
      <EmptyState
        icon={MessageSquare}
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
  const conversations = conversationsQuery.data?.results ?? [];
  const selectedConversation =
    conversations.find((conversation) => conversation.id === selectedId) ?? null;
  const messages = messagesQuery.data?.results ?? [];
  const canSend = question.trim().length >= 3 && Boolean(selectedId) && !sendMutation.isPending;

  const submit = () => {
    if (!canSend) return;
    sendMutation.mutate({ question: question.trim(), retrieval_mode: mode });
  };

  const openRename = (conversation: Conversation) => {
    setRenameTarget(conversation);
    setRenameTitle(conversation.title);
  };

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
        title="Chat"
        description="Multi-turn research chat grounded in this workspace. Follow-ups use recent turns plus a rolling summary, not the whole transcript."
        eyebrow={
          <Badge tone="brand">
            <Sparkles className="h-3 w-3" />
            Conversation memory
          </Badge>
        }
        actions={
          <Button onClick={() => createMutation.mutate()} loading={createMutation.isPending}>
            <Plus className="h-4 w-4" />
            New chat
          </Button>
        }
      />

      <div className="grid gap-5 lg:grid-cols-[280px_minmax(0,1fr)]">
        <Card className="h-fit overflow-hidden">
          <CardHeader className="items-center pb-3">
            <CardTitle>Conversations</CardTitle>
            <span className="text-xs text-muted">{conversations.length}</span>
          </CardHeader>
          <div className="border-t border-border p-2">
            {conversationsQuery.isLoading ? (
              <div className="space-y-2 p-1">
                <Skeleton className="h-14" />
                <Skeleton className="h-14" />
                <Skeleton className="h-14" />
              </div>
            ) : conversations.length === 0 ? (
              <p className="p-3 text-sm text-muted">
                No conversations yet. Start one to ask follow-up questions.
              </p>
            ) : (
              <div className="space-y-1">
                {conversations.map((conversation) => (
                  <div
                    key={conversation.id}
                    className={cn(
                      "group relative rounded-xl border transition-colors",
                      conversation.id === selectedId
                        ? "border-primary/30 bg-primary/5"
                        : "border-transparent hover:bg-surface-2",
                    )}
                  >
                    <button
                      type="button"
                      onClick={() => setSearchParams({ c: conversation.id })}
                      className="w-full rounded-xl px-3 py-2.5 pr-16 text-left"
                    >
                      <span className="line-clamp-1 text-sm font-medium">
                        {conversation.title}
                      </span>
                      <span className="mt-1 flex items-center gap-1.5 text-[11px] text-muted">
                        {relativeTime(conversation.last_activity_at)}
                        <span aria-hidden>·</span>
                        {conversation.message_count} messages
                        {conversation.has_memory ? (
                          <>
                            <span aria-hidden>·</span>
                            <span className="text-primary">memory</span>
                          </>
                        ) : null}
                      </span>
                    </button>
                    <div className="absolute right-1.5 top-2 flex gap-0.5 opacity-60 transition-opacity group-hover:opacity-100 group-focus-within:opacity-100">
                      <button
                        type="button"
                        onClick={() => openRename(conversation)}
                        className="rounded-md p-1.5 text-muted hover:bg-surface-2 hover:text-foreground"
                        aria-label={`Rename ${conversation.title}`}
                      >
                        <Pencil className="h-3.5 w-3.5" />
                      </button>
                      <button
                        type="button"
                        onClick={() => setDeleteTarget(conversation)}
                        className="rounded-md p-1.5 text-muted hover:bg-danger/10 hover:text-danger"
                        aria-label={`Delete ${conversation.title}`}
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
          <div className="border-t border-border px-4 py-3 text-[11px] leading-relaxed text-muted">
            Chats are private to you. Teammates can use the same documents without seeing
            your conversation.
          </div>
        </Card>

        <Card className="flex min-h-[560px] flex-col overflow-hidden lg:h-[calc(100vh-13rem)]">
          {!selectedId ? (
            <CardContent className="flex flex-1 items-center justify-center">
              <EmptyState
                className="border-0 bg-transparent"
                icon={MessageSquare}
                title="Start a conversation"
                description="Ask a question, then follow up naturally. The assistant remembers the thread while keeping retrieval grounded in your documents."
                action={
                  <Button onClick={() => createMutation.mutate()} loading={createMutation.isPending}>
                    <Plus className="h-4 w-4" />
                    New chat
                  </Button>
                }
              />
            </CardContent>
          ) : (
            <>
              <div className="flex items-center justify-between gap-3 border-b border-border px-4 py-3 sm:px-5">
                <div className="min-w-0">
                  <h2 className="truncate text-sm font-semibold">
                    {selectedConversation?.title ?? "Conversation"}
                  </h2>
                  <p className="mt-0.5 text-[11px] text-muted">
                    {selectedConversation
                      ? `${selectedConversation.message_count} messages · ${relativeTime(
                          selectedConversation.last_activity_at,
                        )}`
                      : "Loading thread…"}
                  </p>
                </div>
                <div className="flex shrink-0 gap-1">
                  {selectedConversation ? (
                    <>
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => openRename(selectedConversation)}
                      >
                        <Pencil className="h-3.5 w-3.5" />
                        Rename
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        className="text-muted hover:text-danger"
                        onClick={() => setDeleteTarget(selectedConversation)}
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </Button>
                    </>
                  ) : null}
                </div>
              </div>

              <div
                ref={scrollRef}
                className="min-h-0 flex-1 space-y-5 overflow-y-auto px-4 py-5 sm:px-5"
              >
                {messagesQuery.isLoading ? (
                  <div className="space-y-4">
                    <Skeleton className="ml-auto h-16 w-2/3" />
                    <Skeleton className="h-28 w-5/6" />
                    <Skeleton className="ml-auto h-14 w-1/2" />
                    <Skeleton className="h-24 w-4/5" />
                  </div>
                ) : messagesQuery.isError ? (
                  <div className="rounded-xl border border-danger/25 bg-danger/5 p-4 text-sm">
                    <p className="font-medium text-danger">Could not load this conversation.</p>
                    <p className="mt-1 text-muted">{getErrorMessage(messagesQuery.error)}</p>
                    <Button
                      size="sm"
                      variant="secondary"
                      className="mt-3"
                      onClick={() => messagesQuery.refetch()}
                    >
                      Retry
                    </Button>
                  </div>
                ) : messages.length === 0 ? (
                  <div className="flex h-full items-center justify-center">
                    <EmptyState
                      className="border-0 bg-transparent"
                      icon={Sparkles}
                      title="Ask the first question"
                      description={
                        workspace.document_count === 0
                          ? "This workspace has no documents yet. Upload one, wait for processing, then ask again."
                          : "Try asking for a definition, a comparison, or what a specific document says about a topic."
                      }
                    />
                  </div>
                ) : (
                  messages.map((message) =>
                    message.role === "user" ? (
                      <UserBubble key={message.id} message={message} />
                    ) : (
                      <AssistantBubble
                        key={message.id}
                        workspaceId={workspace.id}
                        message={message}
                      />
                    ),
                  )
                )}

                {sendMutation.isPending ? <PendingBubble /> : null}
              </div>

              <div className="border-t border-border bg-surface p-3 sm:p-4">
                <Textarea
                  rows={2}
                  value={question}
                  onChange={(event) => setQuestion(event.target.value.slice(0, 2000))}
                  onKeyDown={(event) => {
                    if ((event.metaKey || event.ctrlKey) && event.key === "Enter") {
                      event.preventDefault();
                      submit();
                    }
                  }}
                  placeholder="Ask a follow-up, for example: How does that compare with the second method?"
                  aria-label="Message"
                  className="min-h-16 resize-none"
                  disabled={sendMutation.isPending}
                />
                <div className="mt-2.5 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                  <div className="flex items-center gap-2">
                    <Select
                      value={mode}
                      onChange={(event) => setMode(event.target.value as RetrievalMode)}
                      className="h-9 w-40 text-xs"
                      aria-label="Retrieval mode"
                      disabled={sendMutation.isPending}
                    >
                      <option value="hybrid">Hybrid search</option>
                      <option value="semantic">Semantic only</option>
                      <option value="keyword">Keyword only</option>
                    </Select>
                    <span className="text-[11px] text-muted">{modeHelp[mode]}</span>
                  </div>
                  <div className="flex items-center justify-between gap-3 sm:justify-end">
                    <span className="text-[11px] text-muted">{question.length}/2000</span>
                    <Button
                      onClick={submit}
                      loading={sendMutation.isPending}
                      disabled={!canSend}
                      size="sm"
                    >
                      {sendMutation.isPending ? null : <Send className="h-3.5 w-3.5" />}
                      Send
                    </Button>
                  </div>
                </div>
              </div>
            </>
          )}
        </Card>
      </div>

      <Modal
        open={renameTarget !== null}
        onClose={() => setRenameTarget(null)}
        title="Rename conversation"
        size="sm"
        closeDisabled={renameMutation.isPending}
        footer={
          <>
            <Button
              variant="secondary"
              onClick={() => setRenameTarget(null)}
              disabled={renameMutation.isPending}
            >
              Cancel
            </Button>
            <Button
              onClick={() => {
                if (!renameTarget) return;
                const title = renameTitle.trim();
                if (!title) return;
                renameMutation.mutate({ id: renameTarget.id, title });
              }}
              loading={renameMutation.isPending}
              disabled={!renameTitle.trim()}
            >
              Save
            </Button>
          </>
        }
      >
        <label className="block text-sm font-medium" htmlFor="conversation-title">
          Title
        </label>
        <input
          id="conversation-title"
          value={renameTitle}
          onChange={(event) => setRenameTitle(event.target.value.slice(0, 200))}
          className="mt-1.5 h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm focus:border-primary/60 focus:outline-none focus:ring-2 focus:ring-ring/20"
          autoFocus
        />
      </Modal>

      <ConfirmDialog
        open={deleteTarget !== null}
        onClose={() => setDeleteTarget(null)}
        onConfirm={() => {
          if (deleteTarget) deleteMutation.mutate(deleteTarget.id);
        }}
        loading={deleteMutation.isPending}
        title="Delete this conversation?"
        description={`"${deleteTarget?.title ?? ""}" and its messages will be permanently removed. This cannot be undone.`}
        confirmLabel="Delete conversation"
      />
    </div>
  );
}

function UserBubble({ message }: { message: ChatMessage }) {
  return (
    <div className="flex justify-end">
      <div className="max-w-[88%] rounded-2xl rounded-br-md bg-primary px-4 py-2.5 text-sm leading-relaxed text-primary-foreground">
        <p className="whitespace-pre-wrap">{message.content}</p>
      </div>
    </div>
  );
}

function AssistantBubble({
  workspaceId,
  message,
}: {
  workspaceId: string;
  message: ChatMessage;
}) {
  const [sourcesOpen, setSourcesOpen] = useState(false);
  const [selected, setSelected] = useState<number | null>(null);
  const citationRefs = useRef<Record<number, HTMLDivElement | null>>({});

  useEffect(() => {
    if (selected === null || !sourcesOpen) return;
    citationRefs.current[selected]?.scrollIntoView({
      behavior: "smooth",
      block: "center",
    });
  }, [selected, sourcesOpen]);

  const failed = message.status === "failed";
  const insufficient = message.status === "insufficient_evidence";
  const openCitation = (marker: number) => {
    setSelected(marker);
    setSourcesOpen(true);
  };

  return (
    <div className="flex gap-2.5">
      <div className="mt-1 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
        <Sparkles className="h-3.5 w-3.5" />
      </div>
      <div className="min-w-0 flex-1">
        {failed ? (
          <div className="flex gap-2 rounded-xl border border-danger/25 bg-danger/5 p-3.5 text-sm text-danger">
            <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0" />
            <div>
              <p className="font-medium">This answer failed.</p>
              <p className="mt-1 text-xs leading-relaxed opacity-90">
                {message.error_message ||
                  message.content ||
                  "The provider did not return an answer. Please try again."}
              </p>
            </div>
          </div>
        ) : (
          <div
            className={cn(
              "rounded-xl border text-sm leading-7",
              insufficient
                ? "border-warning/25 bg-warning/5 p-3.5 text-muted"
                : "border-border bg-surface-2/40 p-3.5",
            )}
          >
            <CitationText
              text={message.content}
              citations={message.citations}
              onSelect={message.citations.length > 0 ? openCitation : undefined}
            />
          </div>
        )}

        {message.citations.length > 0 ? (
          <div className="mt-2">
            <button
              type="button"
              onClick={() => setSourcesOpen((current) => !current)}
              className="inline-flex items-center gap-1.5 rounded-md px-1 py-0.5 text-[11px] font-medium text-muted transition-colors hover:text-foreground"
              aria-expanded={sourcesOpen}
            >
              <ChevronDown
                className={cn("h-3.5 w-3.5 transition-transform", sourcesOpen && "rotate-180")}
              />
              Sources · {message.citations.length}
            </button>
            {sourcesOpen ? (
              <SourceList
                className="mt-2.5"
                citations={message.citations}
                selected={selected}
                onSelect={openCitation}
                citationRefs={citationRefs}
                title="Sources"
                meta={`${message.retrieved_chunk_count} passages retrieved`}
              />
            ) : null}
          </div>
        ) : null}

        <div className="mt-1.5 flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-0.5 text-[10px] text-muted/80">
            <span>{relativeTime(message.created_at)}</span>
            {message.model ? <span>{message.model}</span> : null}
            {message.retrieval_mode ? <span>{message.retrieval_mode}</span> : null}
            {message.latency_ms !== null ? <span>{message.latency_ms} ms</span> : null}
            {message.total_tokens !== null ? <span>{message.total_tokens} tokens</span> : null}
          </div>
          {!failed && message.status === "answered" ? (
            <FeedbackButtons
              workspaceId={workspaceId}
              targetId={message.id}
              kind="message"
              initial={message.my_feedback}
            />
          ) : null}
        </div>
      </div>
    </div>
  );
}

function PendingBubble() {
  return (
    <div className="flex gap-2.5">
      <div className="mt-1 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
        <Sparkles className="h-3.5 w-3.5" />
      </div>
      <div className="flex items-center gap-2 rounded-xl border border-border bg-surface-2/40 px-3.5 py-3 text-sm text-muted">
        <Loader2 className="h-4 w-4 animate-spin" />
        Searching your documents and composing a cited answer…
      </div>
    </div>
  );
}

function ChatSkeleton() {
  return (
    <div>
      <Skeleton className="h-4 w-32" />
      <Skeleton className="mt-4 h-8 w-48" />
      <Skeleton className="mt-2 h-4 w-96 max-w-full" />
      <div className="mt-6 grid gap-5 lg:grid-cols-[280px_minmax(0,1fr)]">
        <Skeleton className="h-80" />
        <Skeleton className="h-[560px]" />
      </div>
    </div>
  );
}
