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
}

export interface Paginated<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}
