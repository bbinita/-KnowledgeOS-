import type {
  DashboardData,
  DocumentItem,
  Paginated,
  User,
  Workspace,
} from "@/types";

const API_BASE = "/api/v1";

export class ApiError extends Error {
  status: number;
  code?: string;
  fields?: Record<string, string[] | string>;

  constructor(
    message: string,
    status: number,
    options?: { code?: string; fields?: Record<string, string[] | string> },
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = options?.code;
    this.fields = options?.fields;
  }
}

function getCookie(name: string): string | null {
  const match = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`));
  return match ? decodeURIComponent(match[1]) : null;
}

let csrfPromise: Promise<void> | null = null;

async function ensureCsrfCookie(): Promise<void> {
  if (getCookie("csrftoken")) return;
  if (!csrfPromise) {
    csrfPromise = fetch(`${API_BASE}/auth/csrf/`, { credentials: "include" })
      .then(() => undefined)
      .finally(() => {
        csrfPromise = null;
      });
  }
  return csrfPromise;
}

async function toApiError(response: Response): Promise<ApiError> {
  const payload = await response.json().catch(() => null);
  const error = payload?.error;
  return new ApiError(error?.message ?? `Request failed (${response.status}).`, response.status, {
    code: error?.code,
    fields: error?.fields,
  });
}

interface RequestOptions {
  method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
  body?: unknown;
  signal?: AbortSignal;
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const method = options.method ?? "GET";
  const headers: Record<string, string> = {};
  const isWrite = !["GET", "HEAD"].includes(method);

  if (isWrite) {
    await ensureCsrfCookie();
    const token = getCookie("csrftoken");
    if (token) headers["X-CSRFToken"] = token;
  }

  let body: BodyInit | undefined;
  if (options.body instanceof FormData) {
    body = options.body;
  } else if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(options.body);
  }

  const response = await fetch(`${API_BASE}${path}`, {
    method,
    credentials: "include",
    headers,
    body,
    signal: options.signal,
  });

  if (response.status === 204) return undefined as T;
  if (!response.ok) throw await toApiError(response);
  return (await response.json()) as T;
}

function queryString(params: Record<string, string | number | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "") search.set(key, String(value));
  }
  const result = search.toString();
  return result ? `?${result}` : "";
}

export const api = {
  me: () => request<User>("/auth/me/"),

  login: (data: { email: string; password: string }) =>
    request<User>("/auth/login/", { method: "POST", body: data }),

  register: (data: {
    email: string;
    password: string;
    first_name?: string;
    last_name?: string;
  }) => request<User>("/auth/register/", { method: "POST", body: data }),

  logout: () => request<void>("/auth/logout/", { method: "POST" }),

  updateProfile: (data: { first_name?: string; last_name?: string }) =>
    request<User>("/auth/me/", { method: "PATCH", body: data }),

  dashboard: () => request<DashboardData>("/dashboard/"),

  workspaces: () => request<Paginated<Workspace>>("/workspaces/?page_size=100"),

  workspace: (id: string) => request<Workspace>(`/workspaces/${id}/`),

  createWorkspace: (data: { name: string; description?: string }) =>
    request<Workspace>("/workspaces/", { method: "POST", body: data }),

  updateWorkspace: (id: string, data: { name?: string; description?: string }) =>
    request<Workspace>(`/workspaces/${id}/`, { method: "PATCH", body: data }),

  deleteWorkspace: (id: string) =>
    request<void>(`/workspaces/${id}/`, { method: "DELETE" }),

  documents: (
    workspaceId: string,
    params: { page?: number; search?: string; status?: string } = {},
  ) =>
    request<Paginated<DocumentItem>>(
      `/workspaces/${workspaceId}/documents/${queryString({
        page: params.page,
        search: params.search,
        status: params.status,
        page_size: 10,
      })}`,
    ),

  deleteDocument: (id: string) =>
    request<void>(`/documents/${id}/`, { method: "DELETE" }),

  downloadUrl: (id: string) => `${API_BASE}/documents/${id}/download/`,
};

/**
 * Upload uses XMLHttpRequest because fetch cannot report upload progress.
 * The CSRF/session contract is identical to `request`.
 */
export async function uploadDocument(
  workspaceId: string,
  file: File,
  options: { onProgress?: (percent: number) => void; signal?: AbortSignal } = {},
): Promise<DocumentItem> {
  await ensureCsrfCookie();
  const token = getCookie("csrftoken");

  return new Promise<DocumentItem>((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API_BASE}/workspaces/${workspaceId}/documents/`);
    xhr.withCredentials = true;
    if (token) xhr.setRequestHeader("X-CSRFToken", token);

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && options.onProgress) {
        options.onProgress(Math.round((event.loaded / event.total) * 100));
      }
    };

    xhr.onload = () => {
      let payload: unknown = null;
      try {
        payload = JSON.parse(xhr.responseText);
      } catch {
        payload = null;
      }
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(payload as DocumentItem);
        return;
      }
      const error = (payload as { error?: { message?: string; code?: string; fields?: Record<string, string[] | string> } } | null)?.error;
      reject(
        new ApiError(error?.message ?? `Upload failed (${xhr.status}).`, xhr.status, {
          code: error?.code,
          fields: error?.fields,
        }),
      );
    };

    xhr.onerror = () => reject(new ApiError("Network error while uploading.", 0));
    xhr.onabort = () => reject(new ApiError("Upload cancelled.", 0));

    options.signal?.addEventListener("abort", () => xhr.abort());

    const formData = new FormData();
    formData.append("file", file);
    xhr.send(formData);
  });
}

export function getErrorMessage(error: unknown, fallback = "Something went wrong."): string {
  if (error instanceof ApiError) {
    if (error.fields) {
      const first = Object.values(error.fields)[0];
      if (Array.isArray(first) && first.length > 0) return String(first[0]);
      if (typeof first === "string") return first;
    }
    return error.message;
  }
  if (error instanceof Error) return error.message;
  return fallback;
}

export function getFieldErrors(error: unknown): Record<string, string> {
  if (!(error instanceof ApiError) || !error.fields) return {};
  const result: Record<string, string> = {};
  for (const [field, value] of Object.entries(error.fields)) {
    result[field] = Array.isArray(value) ? String(value[0] ?? "") : String(value);
  }
  return result;
}
