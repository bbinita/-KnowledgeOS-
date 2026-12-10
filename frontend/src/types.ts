export type Role = "owner" | "editor" | "viewer";

export type DocumentStatus =
  | "uploaded"
  | "queued"
  | "extracting"
  | "chunking"
  | "embedding"
  | "ready"
  | "failed";

export interface User {
  id: string;
  email: string;
  first_name: string;
  last_name: string;
  display_name: string;
  is_staff: boolean;
  date_joined: string;
}

export interface Workspace {
  id: string;
  name: string;
  description: string;
  document_count: number;
  role: Role;
  created_at: string;
  updated_at: string;
}

export interface DocumentItem {
  id: string;
  workspace_id: string;
  original_filename: string;
  mime_type: string;
  size_bytes: number;
  status: DocumentStatus;
  page_count: number | null;
  error_message: string;
  created_at: string;
  updated_at: string;
}

export interface ActivityItem {
  type: "document.uploaded" | "workspace.created";
  at: string;
  title: string;
  workspace_id: string;
  workspace_name: string;
}

export interface DashboardData {
  workspace_count: number;
  document_count: number;
  storage_bytes: number;
  documents_by_status: Partial<Record<DocumentStatus, number>>;
  recent_documents: DocumentItem[];
  recent_activity: ActivityItem[];
  queries_7d: number;
  failed_queries_7d: number;
  helpful_feedback_7d: number;
  not_helpful_feedback_7d: number;
}

export interface Paginated<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export type RagStatus = "answered" | "insufficient_evidence" | "failed";
export type RetrievalMode = "hybrid" | "semantic" | "keyword";

export interface Citation {
  marker: number;
  chunk_id: string | null;
  document_id: string | null;
  filename: string;
  chunk_index: number;
  page_start: number | null;
  page_end: number | null;
  quote: string;
  /** Retrieval rank and score are present on RAG answers, not on research snapshots. */
  rank?: number;
  score?: number;
}

export type FeedbackRating = "helpful" | "not_helpful";
export type FeedbackReason =
  | "wrong_answer"
  | "wrong_citation"
  | "missing_information"
  | "other";

export interface MyFeedback {
  rating: FeedbackRating;
  reason: FeedbackReason | "";
  comment: string;
}

export interface FeedbackPayload {
  rating: FeedbackRating;
  reason?: FeedbackReason | "";
  comment?: string;
}

export interface RagAnswer {
  id: string;
  question: string;
  answer: string;
  status: RagStatus;
  retrieval_mode: RetrievalMode;
  model: string;
  embedding_model: string;
  latency_ms: number | null;
  retrieval_latency_ms: number | null;
  generation_latency_ms: number | null;
  prompt_tokens: number | null;
  completion_tokens: number | null;
  total_tokens: number | null;
  retrieved_chunk_count: number;
  error_message: string;
  created_at: string;
  citations: Citation[];
  evidence_groups?: EvidenceGroup[];
  my_feedback?: MyFeedback | null;
}

export interface EvidenceGroup {
  document_id: string | null;
  filename: string;
  citations: Citation[];
}

export interface Conversation {
  id: string;
  workspace_id: string;
  title: string;
  summary: string;
  has_memory: boolean;
  message_count: number;
  summary_seq: number;
  last_activity_at: string;
  created_at: string;
  updated_at: string;
}

export interface ChatMessage {
  id: string;
  conversation_id: string;
  role: "user" | "assistant";
  content: string;
  seq: number;
  status: RagStatus | "";
  error_message: string;
  model: string;
  retrieval_mode: RetrievalMode | "";
  latency_ms: number | null;
  retrieval_latency_ms: number | null;
  generation_latency_ms: number | null;
  total_tokens: number | null;
  retrieved_chunk_count: number;
  created_at: string;
  citations: Citation[];
  my_feedback?: MyFeedback | null;
}

export interface MessageList {
  count: number;
  truncated: boolean;
  results: ChatMessage[];
}

export interface ConversationTurn {
  conversation: Conversation;
  user: ChatMessage;
  assistant: ChatMessage;
  context_message_count: number;
  has_summary: boolean;
  rewritten: boolean;
}

export type GenerationStatus = "queued" | "running" | "ready" | "failed";

export interface BriefSection {
  heading: string;
  summary: string;
  page_start: number | null;
  page_end: number | null;
  markers: number[];
}

export interface BriefFinding {
  text: string;
  markers: number[];
}

export interface BriefTerm {
  term: string;
  definition: string;
  markers: number[];
}

export interface Flashcard {
  front: string;
  back: string;
  source: number;
  markers: number[];
}

export interface QuizItem {
  question: string;
  options: string[];
  answer_index: number;
  explanation: string;
  source: number;
  markers: number[];
}

export interface DocumentBrief {
  id: string;
  document_id: string;
  filename: string;
  status: GenerationStatus;
  summary: string;
  sections: BriefSection[];
  key_findings: BriefFinding[];
  glossary: BriefTerm[];
  flashcards: Flashcard[];
  quiz: QuizItem[];
  citations: Citation[];
  model: string;
  total_tokens: number | null;
  error_message: string;
  metadata: Record<string, unknown>;
  generated_at: string | null;
  created_at: string;
  updated_at: string;
}

export type ReportSection =
  | "introduction"
  | "findings"
  | "concepts"
  | "comparisons"
  | "evidence"
  | "limitations"
  | "conclusion";

export interface ResearchReport {
  id: string;
  title: string;
  focus: string;
  created_by: string | null;
  document_ids: string[];
  status: GenerationStatus;
  sections: Partial<Record<ReportSection, string>>;
  citations: Citation[];
  model: string;
  total_tokens: number | null;
  error_message: string;
  metadata: Record<string, unknown>;
  generated_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface DailyVolume {
  date: string;
  count: number;
}

export interface WorkspaceAnalytics {
  window_days: number;
  since: string;
  queries: {
    total: number;
    answered: number;
    insufficient_evidence: number;
    failed: number;
    failure_rate: number;
    answer_rate: number;
    daily: DailyVolume[];
  };
  latency_ms: {
    samples: number;
    p50: number | null;
    p95: number | null;
    average: number | null;
    retrieval_average: number | null;
    generation_average: number | null;
  };
  tokens: {
    total: number;
    prompt: number;
    completion: number;
    average_per_query: number | null;
  };
  feedback: {
    helpful: number;
    not_helpful: number;
    total: number;
    helpful_rate: number | null;
    by_reason: Record<string, number>;
  };
  documents: {
    total: number;
    storage_bytes: number;
    by_status: Partial<Record<DocumentStatus, number>>;
  };
  generation_failures: {
    briefs: number;
    reports: number;
    total: number;
  };
}

export interface AuditEventItem {
  id: string;
  action: string;
  workspace_name: string;
  actor_email: string;
  target_type: string;
  target_id: string;
  metadata: Record<string, unknown>;
  ip_address: string | null;
  created_at: string;
}

export type AgentStatus =
  | "queued"
  | "running"
  | "ready"
  | "insufficient_evidence"
  | "failed";

export interface AgentEvidence {
  chunk_id: string;
  document_id: string;
  filename: string;
  chunk_index: number;
  page_start: number | null;
  page_end: number | null;
  score: number;
  similarity: number | null;
  quote: string;
}

export interface AgentRun {
  id: string;
  question: string;
  status: AgentStatus;
  max_queries: number;
  plan: {
    source?: "model" | "fallback";
    model?: string;
    reason?: string;
    raw?: string;
  };
  queries: string[];
  evidence: AgentEvidence[];
  answer: string;
  citations: Citation[];
  model: string;
  total_tokens: number | null;
  latency_ms: number | null;
  error_message: string;
  created_by_email: string;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
}

export interface EvaluationSummary {
  questions: number;
  precision?: number;
  recall?: number;
  mrr?: number;
  hit_rate?: number;
  answered?: number;
  insufficient_evidence?: number;
  failed?: number;
  answered_rate?: number | null;
  insufficient_accuracy?: number | null;
  judged?: number;
  faithfulness?: number | null;
  relevance?: number | null;
  completeness?: number | null;
  citation_support?: number | null;
  citation_precision?: number | null;
  average_tokens?: number | null;
  average_latency_ms?: number | null;
}

export interface EvaluationRun {
  id: string;
  dataset_name: string;
  status: "running" | "completed" | "failed";
  config: Record<string, unknown>;
  retrieval_metrics: Record<string, { summary: EvaluationSummary }>;
  answer_metrics: { summary?: EvaluationSummary } | Record<string, never>;
  per_question?: Array<Record<string, unknown>>;
  error_message: string;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
}
