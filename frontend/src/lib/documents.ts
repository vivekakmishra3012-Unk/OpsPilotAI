import { getStoredAuth } from "@/lib/equipment";

export type DocumentCategory =
  | "manual"
  | "sop"
  | "incident_report"
  | "inspection"
  | "spec_sheet"
  | "other";

export type IngestionStatus =
  | "uploaded"
  | "queued"
  | "parsing"
  | "chunking"
  | "embedding"
  | "indexed"
  | "failed";

export interface DocumentVersionItem {
  id: string;
  version_number: number;
  file_name: string;
  file_ext: string;
  mime_type: string;
  file_size_bytes: number;
  status: IngestionStatus;
  error_message: string | null;
  retry_count: number;
  chunk_count: number;
  embedding_model: string | null;
  is_latest: boolean;
  indexed_at: string | null;
  created_at: string;
}

export interface DocumentItem {
  id: string;
  organization_id: string;
  equipment_id: string | null;
  title: string;
  category: DocumentCategory;
  latest_version_number: number;
  data_origin: string;
  latest_version: DocumentVersionItem | null;
  created_at: string;
  updated_at: string;
}

export interface DocumentListResponse {
  items: DocumentItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface SearchHit {
  citation_id: string;
  chunk_id: string;
  document_id: string;
  file_name: string;
  page_number: number | null;
  category: string;
  equipment_id: string | null;
  excerpt: string;
  dense_score: number | null;
  lexical_score: number | null;
  rrf_score: number;
  sources: string[];
}

export interface DocumentSearchResponse {
  query: string;
  mode: string;
  evidence_sufficiency: "sufficient" | "partial" | "insufficient";
  warnings: string[];
  hits: SearchHit[];
}

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") ?? "http://localhost:8000";

async function authedDocFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const { token, orgId } = getStoredAuth();
  if (!token || !orgId) throw new Error("AUTH_REQUIRED");
  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${token}`);
  headers.set("X-Organization-Id", orgId);
  if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers,
    cache: "no-store",
  });
  if (res.status === 401) throw new Error("AUTH_REQUIRED");
  if (!res.ok) {
    let msg = `Request failed (HTTP ${res.status})`;
    try {
      const body = (await res.json()) as { detail?: string };
      if (typeof body.detail === "string") msg = body.detail;
    } catch {
      // keep default
    }
    throw new Error(msg);
  }
  return (await res.json()) as T;
}

export function fetchDocuments(params: {
  category?: string;
  q?: string;
  page?: number;
  equipment_id?: string;
}): Promise<DocumentListResponse> {
  const sp = new URLSearchParams();
  if (params.equipment_id) sp.set("equipment_id", params.equipment_id);
  if (params.category) sp.set("category", params.category);
  if (params.q?.trim()) sp.set("q", params.q.trim());
  sp.set("page", String(params.page ?? 1));
  return authedDocFetch<DocumentListResponse>(`/api/v1/documents?${sp.toString()}`);
}

export function uploadDocument(formData: FormData): Promise<DocumentItem> {
  return authedDocFetch<DocumentItem>("/api/v1/documents", {
    method: "POST",
    body: formData,
  });
}

export function retryDocument(id: string): Promise<DocumentItem> {
  return authedDocFetch<DocumentItem>(`/api/v1/documents/${id}/retry`, { method: "POST" });
}

export function deleteDocument(id: string): Promise<{ message: string }> {
  return authedDocFetch<{ message: string }>(`/api/v1/documents/${id}`, { method: "DELETE" });
}

export function searchDocuments(payload: {
  query: string;
  mode: "hybrid" | "dense" | "lexical";
  category?: string;
  top_k?: number;
}): Promise<DocumentSearchResponse> {
  return authedDocFetch<DocumentSearchResponse>("/api/v1/documents/search", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}
