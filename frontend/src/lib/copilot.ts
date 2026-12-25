import { getStoredAuth } from "@/lib/equipment";

export interface CitationItem {
  citation_id: string;
  chunk_id: string;
  document_id: string;
  file_name: string;
  page_number: number | null;
  category: string;
  excerpt: string;
  dense_score: number | null;
  lexical_score: number | null;
  rrf_score: number;
  sources: string[];
}

export interface EpistemicClaim {
  statement: string;
  citation_ids: string[];
}

export interface HypothesisClaim {
  statement: string;
  supporting_citation_ids: string[];
  missing_info: string;
}

export interface NextStepItem {
  step: string;
  safety_note: string;
  citation_ids: string[];
}

export interface CopilotStructuredPayload {
  summary: string;
  verified_facts: EpistemicClaim[];
  historical_observations: EpistemicClaim[];
  hypotheses: HypothesisClaim[];
  recommended_next_steps: NextStepItem[];
  citations: CitationItem[];
  evidence_sufficiency: "sufficient" | "partial" | "insufficient";
  unverified_citations_removed: string[];
  warnings: string[];
  prompt_version: string;
  model_provider: string | null;
  model_name: string | null;
  fallback_used: boolean;
  input_tokens: number;
  output_tokens: number;
}

export interface ChatMessageItem {
  id: string;
  conversation_id: string;
  role: "user" | "assistant" | "system";
  content: string;
  structured_payload: CopilotStructuredPayload | null;
  created_at: string;
}

export interface ConversationItem {
  id: string;
  organization_id: string;
  user_id: string;
  equipment_id: string | null;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface ConversationDetail extends ConversationItem {
  messages: ChatMessageItem[];
}

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") ?? "http://localhost:8000";

function authHeaders(json = true): Headers {
  const { token, orgId } = getStoredAuth();
  if (!token || !orgId) throw new Error("AUTH_REQUIRED");
  const h = new Headers();
  h.set("Authorization", `Bearer ${token}`);
  h.set("X-Organization-Id", orgId);
  if (json) h.set("Content-Type", "application/json");
  return h;
}

async function reqJson<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: authHeaders(Boolean(init.body)),
    cache: "no-store",
  });
  if (res.status === 401) throw new Error("AUTH_REQUIRED");
  if (!res.ok) {
    let msg = `Request failed (HTTP ${res.status})`;
    try {
      const b = (await res.json()) as { detail?: string };
      if (typeof b.detail === "string") msg = b.detail;
    } catch {
      // default
    }
    throw new Error(msg);
  }
  return (await res.json()) as T;
}

export function fetchConversations(): Promise<ConversationItem[]> {
  return reqJson<ConversationItem[]>("/api/v1/conversations");
}

export function createConversation(payload: {
  title?: string;
  equipment_id?: string | null;
}): Promise<ConversationItem> {
  return reqJson<ConversationItem>("/api/v1/conversations", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchConversationDetail(id: string): Promise<ConversationDetail> {
  return reqJson<ConversationDetail>(`/api/v1/conversations/${id}`);
}

export function deleteConversation(id: string): Promise<{ message: string }> {
  return reqJson<{ message: string }>(`/api/v1/conversations/${id}`, { method: "DELETE" });
}

export interface StreamCallbacks {
  onStatus?: (step: string, message: string) => void;
  onToken?: (delta: string) => void;
  onDone?: (payload: {
    message_id: string;
    structured_payload: CopilotStructuredPayload;
  }) => void;
  onError?: (message: string) => void;
}

export async function streamConversationMessage(
  conversationId: string,
  payload: { content: string; equipment_id?: string | null },
  callbacks: StreamCallbacks,
): Promise<void> {
  const res = await fetch(`${API_BASE_URL}/api/v1/conversations/${conversationId}/messages`, {
    method: "POST",
    headers: authHeaders(true),
    body: JSON.stringify(payload),
  });
  if (res.status === 401) throw new Error("AUTH_REQUIRED");
  if (!res.ok || !res.body) {
    throw new Error(`Stream request failed (HTTP ${res.status})`);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const frames = buffer.split("\n\n");
    buffer = frames.pop() ?? "";

    for (const frame of frames) {
      const lines = frame.split("\n");
      let event = "message";
      let dataLine = "";
      for (const line of lines) {
        if (line.startsWith("event:")) event = line.slice(6).trim();
        if (line.startsWith("data:")) dataLine += line.slice(5).trim();
      }
      if (!dataLine) continue;
      try {
        const parsed = JSON.parse(dataLine) as Record<string, unknown>;
        if (event === "status") {
          callbacks.onStatus?.(String(parsed.step ?? ""), String(parsed.message ?? ""));
        } else if (event === "token") {
          callbacks.onToken?.(String(parsed.delta ?? ""));
        } else if (event === "done") {
          callbacks.onDone?.({
            message_id: String(parsed.message_id ?? ""),
            structured_payload: parsed.structured_payload as CopilotStructuredPayload,
          });
        } else if (event === "error") {
          callbacks.onError?.(String(parsed.message ?? "Generation error."));
        }
      } catch {
        // Ignore malformed SSE frame
      }
    }
  }
}
