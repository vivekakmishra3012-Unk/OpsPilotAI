"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  BookMarked,
  CheckCircle2,
  History,
  Lightbulb,
  Loader2,
  MessageSquare,
  Plus,
  Send,
  ShieldAlert,
  Trash2,
  Wrench,
  X,
} from "lucide-react";
import Link from "next/link";
import { useState, type FormEvent } from "react";
import { StatusBadge } from "@/components/status-badge";
import { WorkspaceShell } from "@/components/workspace-shell";
import {
  createConversation,
  deleteConversation,
  fetchConversationDetail,
  fetchConversations,
  streamConversationMessage,
  type CitationItem,
  type CopilotStructuredPayload,
} from "@/lib/copilot";
import { fetchEquipmentList } from "@/lib/equipment";

const QUICK_PROMPTS = [
  "What is the maximum radial vibration limit stated in our manual?",
  "Summarize recommended bearing lubrication intervals and specs.",
  "What safety checks apply before opening a motor housing?",
];

export default function CopilotPage() {
  const queryClient = useQueryClient();
  const [selectedConvId, setSelectedConvId] = useState<string | null>(null);
  const [selectedEquipmentId, setSelectedEquipmentId] = useState<string>("");
  const [draft, setDraft] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [streamStatus, setStreamStatus] = useState<string | null>(null);
  const [streamText, setStreamText] = useState("");
  const [streamError, setStreamError] = useState<string | null>(null);
  const [activeCitation, setActiveCitation] = useState<CitationItem | null>(null);

  const convsQuery = useQuery({
    queryKey: ["conversations"],
    queryFn: fetchConversations,
    retry: false,
  });

  const detailQuery = useQuery({
    queryKey: ["conversation-detail", selectedConvId],
    queryFn: () => fetchConversationDetail(selectedConvId!),
    enabled: Boolean(selectedConvId),
    retry: false,
  });

  const equipmentQuery = useQuery({
    queryKey: ["equipment-select"],
    queryFn: () => fetchEquipmentList({ page: 1, pageSize: 50 }),
    retry: false,
  });

  const createConvMut = useMutation({
    mutationFn: () =>
      createConversation({
        title: "New Conversation",
        equipment_id: selectedEquipmentId || null,
      }),
    onSuccess: (conv) => {
      queryClient.invalidateQueries({ queryKey: ["conversations"] });
      setSelectedConvId(conv.id);
    },
  });

  const deleteConvMut = useMutation({
    mutationFn: deleteConversation,
    onSuccess: (_res, id) => {
      queryClient.invalidateQueries({ queryKey: ["conversations"] });
      if (selectedConvId === id) setSelectedConvId(null);
    },
  });

  async function sendPrompt(promptText: string) {
    const content = promptText.trim();
    if (!content || streaming) return;
    setStreamError(null);
    setStreamText("");
    setStreamStatus("Initializing thread...");
    setStreaming(true);

    try {
      let convId = selectedConvId;
      if (!convId) {
        const created = await createConversation({
          title: content.slice(0, 60),
          equipment_id: selectedEquipmentId || null,
        });
        convId = created.id;
        setSelectedConvId(convId);
        queryClient.invalidateQueries({ queryKey: ["conversations"] });
      }
      setDraft("");

      await streamConversationMessage(
        convId,
        { content, equipment_id: selectedEquipmentId || null },
        {
          onStatus: (_step, message) => setStreamStatus(message),
          onToken: (delta) => setStreamText((prev) => prev + delta),
          onDone: (payload) => {
            setStreamStatus(null);
            setStreamText("");
            queryClient.invalidateQueries({ queryKey: ["conversation-detail", convId] });
            queryClient.invalidateQueries({ queryKey: ["conversations"] });
            const firstCit = payload.structured_payload?.citations?.[0];
            if (firstCit) setActiveCitation(firstCit);
          },
          onError: (msg) => {
            setStreamError(msg);
            setStreamStatus(null);
          },
        },
      );
    } catch (err) {
      setStreamError(err instanceof Error ? err.message : "Failed to send message.");
    } finally {
      setStreaming(false);
    }
  }

  function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    sendPrompt(draft);
  }

  const isAuthRequired =
    convsQuery.isError &&
    convsQuery.error instanceof Error &&
    convsQuery.error.message === "AUTH_REQUIRED";

  return (
    <WorkspaceShell
      title="AI Copilot Studio"
      subtitle="Evidence-grounded troubleshooting with epistemic separation & clickable citations"
      actions={
        <select
          value={selectedEquipmentId}
          onChange={(e) => setSelectedEquipmentId(e.target.value)}
          aria-label="Scope to equipment"
          className="h-8 rounded border border-[var(--border-strong)] bg-[var(--bg-elevated)] px-2.5 font-mono text-[11px] focus:border-[var(--accent)] focus:outline-none"
        >
          <option value="">All Plant Assets</option>
          {(equipmentQuery.data?.items ?? []).map((eq) => (
            <option key={eq.id} value={eq.id}>
              {eq.equipment_code} · {eq.name}
            </option>
          ))}
        </select>
      }
    >
      {isAuthRequired ? (
        <div className="flex flex-col items-center justify-center rounded border border-dashed border-[var(--border-strong)] bg-[var(--bg-surface)] px-6 py-16 text-center">
          <MessageSquare className="h-8 w-8 text-[var(--text-muted)]" />
          <h2 className="mt-3 text-sm font-semibold">Sign in to open the AI Copilot</h2>
          <p className="mt-1 max-w-md text-xs text-[var(--text-secondary)]">
            Copilot conversations, retrieved manual excerpts, and equipment context are isolated per
            organization and authenticated user.
          </p>
          <Link
            href="/login"
            className="mt-5 inline-flex h-9 items-center rounded bg-[var(--text-primary)] px-4 text-xs font-semibold text-[var(--bg-canvas)] hover:opacity-90"
          >
            Sign In
          </Link>
        </div>
      ) : (
        <div className="grid min-h-[calc(100vh-8.5rem)] gap-3 lg:grid-cols-12">
          {/* Left: Thread History */}
          <section className="flex flex-col rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] lg:col-span-3">
            <div className="flex items-center justify-between border-b border-[var(--border-hairline)] px-3 py-2.5">
              <span className="font-mono text-[10px] font-medium uppercase tracking-wider text-[var(--text-muted)]">
                Threads
              </span>
              <button
                type="button"
                onClick={() => createConvMut.mutate()}
                disabled={createConvMut.isPending}
                className="inline-flex h-7 items-center gap-1 rounded border border-[var(--border-strong)] bg-[var(--bg-elevated)] px-2 text-[11px] font-medium hover:border-[var(--accent)] hover:text-[var(--accent)]"
              >
                <Plus className="h-3 w-3" />
                New
              </button>
            </div>
            <div className="flex-1 space-y-1 overflow-y-auto p-2">
              {(convsQuery.data ?? []).length === 0 && (
                <p className="px-2 py-6 text-center font-mono text-[10px] text-[var(--text-muted)]">
                  No conversations yet
                </p>
              )}
              {convsQuery.data?.map((conv) => {
                const active = conv.id === selectedConvId;
                return (
                  <div
                    key={conv.id}
                    className={`group flex items-center justify-between gap-1 rounded border px-2.5 py-2 text-xs transition-colors ${
                      active
                        ? "border-[var(--accent)]/40 bg-[var(--accent-muted)] text-[var(--accent)]"
                        : "border-transparent text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)]"
                    }`}
                  >
                    <button
                      type="button"
                      onClick={() => setSelectedConvId(conv.id)}
                      className="flex-1 truncate text-left"
                    >
                      {conv.title}
                    </button>
                    <button
                      type="button"
                      onClick={() => deleteConvMut.mutate(conv.id)}
                      aria-label={`Delete ${conv.title}`}
                      className="opacity-0 transition-opacity hover:text-[var(--err)] group-hover:opacity-100"
                    >
                      <Trash2 className="h-3 w-3" />
                    </button>
                  </div>
                );
              })}
            </div>
          </section>

          {/* Center: Grounded Epistemic Conversation */}
          <section
            className={`flex flex-col rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] ${
              activeCitation ? "lg:col-span-6" : "lg:col-span-9"
            }`}
          >
            <div className="flex-1 space-y-4 overflow-y-auto p-4">
              {(!selectedConvId || (detailQuery.data?.messages.length ?? 0) === 0) && !streaming && (
                <div className="flex h-full flex-col items-center justify-center py-12 text-center">
                  <BookMarked className="h-7 w-7 text-[var(--accent)]" />
                  <h2 className="mt-3 text-sm font-semibold">Grounded Industrial Copilot</h2>
                  <p className="mt-1 max-w-md text-xs text-[var(--text-secondary)]">
                    Answers distinguish Verified Facts, Historical Observations, Hypotheses, and
                    Recommended Steps. When evidence is insufficient, the copilot abstains explicitly.
                  </p>
                  <div className="mt-5 grid w-full max-w-lg gap-2">
                    {QUICK_PROMPTS.map((q) => (
                      <button
                        key={q}
                        type="button"
                        onClick={() => sendPrompt(q)}
                        className="rounded border border-[var(--border-hairline)] bg-[var(--bg-elevated)] px-3 py-2 text-left text-xs text-[var(--text-secondary)] transition-colors hover:border-[var(--accent)]/40 hover:text-[var(--text-primary)]"
                      >
                        {q}
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {detailQuery.data?.messages.map((msg) => (
                <div key={msg.id} className="space-y-2">
                  {msg.role === "user" ? (
                    <div className="ml-auto max-w-[85%] rounded border border-[var(--border-strong)] bg-[var(--bg-elevated)] px-3.5 py-2.5 text-xs">
                      <p className="mb-1 font-mono text-[9px] uppercase tracking-wider text-[var(--text-muted)]">
                        Engineer Query
                      </p>
                      <p className="whitespace-pre-wrap text-[var(--text-primary)]">{msg.content}</p>
                    </div>
                  ) : (
                    <AssistantStructuredCard
                      payload={msg.structured_payload}
                      fallbackText={msg.content}
                      onSelectCitation={setActiveCitation}
                    />
                  )}
                </div>
              ))}

              {streaming && (
                <div className="space-y-2 rounded border border-[var(--accent)]/30 bg-[var(--bg-elevated)] p-3.5 text-xs">
                  <div className="flex items-center gap-2 font-mono text-[10px] text-[var(--accent)]">
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    <span>{streamStatus ?? "Processing..."}</span>
                  </div>
                  {streamText && (
                    <p className="whitespace-pre-wrap text-[var(--text-primary)]">{streamText}</p>
                  )}
                </div>
              )}

              {streamError && (
                <div className="flex items-start gap-2 rounded border border-[var(--err)]/40 bg-[var(--err-muted)] p-3 text-xs text-[var(--err)]">
                  <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
                  <span>{streamError}</span>
                </div>
              )}
            </div>

            {/* Composer */}
            <form
              onSubmit={handleSubmit}
              className="flex items-center gap-2 border-t border-[var(--border-hairline)] p-3"
            >
              <input
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                disabled={streaming}
                placeholder="Ask about equipment limits, maintenance procedures, or past faults..."
                className="h-10 flex-1 rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-3 text-xs placeholder:text-[var(--text-muted)] focus:border-[var(--accent)] focus:outline-none disabled:opacity-60"
              />
              <button
                type="submit"
                disabled={streaming || !draft.trim()}
                className="inline-flex h-10 items-center gap-1.5 rounded bg-[var(--text-primary)] px-4 text-xs font-semibold text-[var(--bg-canvas)] hover:opacity-90 disabled:opacity-50"
              >
                <Send className="h-3.5 w-3.5" />
                Send
              </button>
            </form>
          </section>

          {/* Right: Citation Evidence Inspector Drawer */}
          {activeCitation && (
            <aside className="flex flex-col rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] lg:col-span-3">
              <div className="flex items-center justify-between border-b border-[var(--border-hairline)] px-3 py-2.5">
                <span className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--accent)]">
                  Evidence · {activeCitation.citation_id}
                </span>
                <button
                  type="button"
                  onClick={() => setActiveCitation(null)}
                  aria-label="Close citation inspector"
                  className="text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
              <div className="space-y-3 overflow-y-auto p-3.5 text-xs">
                <div>
                  <p className="font-semibold text-[var(--text-primary)]">{activeCitation.file_name}</p>
                  <p className="mt-0.5 font-mono text-[10px] text-[var(--text-muted)]">
                    Page {activeCitation.page_number ?? "n/a"} · {activeCitation.category}
                  </p>
                </div>
                <div className="flex flex-wrap gap-1.5 font-mono text-[10px] tabular-nums">
                  <span className="rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-1.5 py-0.5">
                    RRF {activeCitation.rrf_score.toFixed(4)}
                  </span>
                  {activeCitation.dense_score != null && (
                    <span className="rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-1.5 py-0.5">
                      D {activeCitation.dense_score.toFixed(3)}
                    </span>
                  )}
                  {activeCitation.lexical_score != null && (
                    <span className="rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-1.5 py-0.5">
                      L {activeCitation.lexical_score.toFixed(3)}
                    </span>
                  )}
                </div>
                <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-canvas)] p-3 font-mono text-[11px] leading-relaxed text-[var(--text-secondary)]">
                  {activeCitation.excerpt}
                </div>
              </div>
            </aside>
          )}
        </div>
      )}
    </WorkspaceShell>
  );
}

function CitationChip({
  cid,
  citations,
  onSelect,
}: {
  cid: string;
  citations: CitationItem[];
  onSelect: (c: CitationItem) => void;
}) {
  const match = citations.find((c) => c.citation_id === cid);
  if (!match) return null;
  return (
    <button
      type="button"
      onClick={() => onSelect(match)}
      className="ml-1 inline-flex items-center rounded border border-[var(--accent)]/40 bg-[var(--accent-muted)] px-1.5 py-0.5 font-mono text-[9px] font-semibold text-[var(--accent)] hover:bg-[var(--accent)]/20"
    >
      {cid}
    </button>
  );
}

function AssistantStructuredCard({
  payload,
  fallbackText,
  onSelectCitation,
}: {
  payload: CopilotStructuredPayload | null;
  fallbackText: string;
  onSelectCitation: (c: CitationItem) => void;
}) {
  if (!payload) {
    return (
      <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-elevated)] p-3.5 text-xs">
        {fallbackText}
      </div>
    );
  }

  return (
    <div className="space-y-3 rounded border border-[var(--border-hairline)] bg-[var(--bg-elevated)] p-4 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="font-mono text-[9px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
            OpsPilot Response
          </span>
          <StatusBadge
            status={
              payload.evidence_sufficiency === "sufficient"
                ? "healthy"
                : payload.evidence_sufficiency === "partial"
                  ? "degraded"
                  : "unreachable"
            }
            customLabel={payload.evidence_sufficiency.toUpperCase()}
          />
        </div>
        <span className="font-mono text-[9px] text-[var(--text-muted)]">
          {payload.model_provider ? `${payload.model_provider}/${payload.model_name}` : "retrieval-only"} ·{" "}
          {payload.prompt_version}
        </span>
      </div>

      <p className="leading-relaxed text-[var(--text-primary)]">{payload.summary}</p>

      {payload.warnings.map((w, i) => (
        <div
          key={i}
          className="flex items-center gap-1.5 rounded border border-[var(--warn)]/35 bg-[var(--warn-muted)] px-2.5 py-1.5 text-[11px] text-[var(--warn)]"
        >
          <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
          <span>{w}</span>
        </div>
      ))}

      {payload.verified_facts.length > 0 && (
        <div className="space-y-1.5 rounded border border-[var(--ok)]/30 bg-[var(--bg-surface)] p-3">
          <p className="flex items-center gap-1.5 font-mono text-[10px] font-semibold uppercase text-[var(--ok)]">
            <CheckCircle2 className="h-3.5 w-3.5" /> Verified Facts
          </p>
          <ul className="space-y-1 text-[var(--text-secondary)]">
            {payload.verified_facts.map((f, idx) => (
              <li key={idx}>
                • {f.statement}
                {f.citation_ids.map((cid) => (
                  <CitationChip key={cid} cid={cid} citations={payload.citations} onSelect={onSelectCitation} />
                ))}
              </li>
            ))}
          </ul>
        </div>
      )}

      {payload.historical_observations.length > 0 && (
        <div className="space-y-1.5 rounded border border-[var(--accent)]/30 bg-[var(--bg-surface)] p-3">
          <p className="flex items-center gap-1.5 font-mono text-[10px] font-semibold uppercase text-[var(--accent)]">
            <History className="h-3.5 w-3.5" /> Historical Observations
          </p>
          <ul className="space-y-1 text-[var(--text-secondary)]">
            {payload.historical_observations.map((h, idx) => (
              <li key={idx}>
                • {h.statement}
                {h.citation_ids.map((cid) => (
                  <CitationChip key={cid} cid={cid} citations={payload.citations} onSelect={onSelectCitation} />
                ))}
              </li>
            ))}
          </ul>
        </div>
      )}

      {payload.hypotheses.length > 0 && (
        <div className="space-y-1.5 rounded border border-[var(--warn)]/30 bg-[var(--bg-surface)] p-3">
          <p className="flex items-center gap-1.5 font-mono text-[10px] font-semibold uppercase text-[var(--warn)]">
            <Lightbulb className="h-3.5 w-3.5" /> Hypotheses
          </p>
          <ul className="space-y-1.5 text-[var(--text-secondary)]">
            {payload.hypotheses.map((h, idx) => (
              <li key={idx}>
                <span>• {h.statement}</span>
                {h.supporting_citation_ids.map((cid) => (
                  <CitationChip key={cid} cid={cid} citations={payload.citations} onSelect={onSelectCitation} />
                ))}
                {h.missing_info && (
                  <p className="ml-3 mt-0.5 font-mono text-[10px] text-[var(--text-muted)]">
                    To verify: {h.missing_info}
                  </p>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}

      {payload.recommended_next_steps.length > 0 && (
        <div className="space-y-1.5 rounded border border-[var(--border-strong)] bg-[var(--bg-surface)] p-3">
          <p className="flex items-center gap-1.5 font-mono text-[10px] font-semibold uppercase text-[var(--text-primary)]">
            <Wrench className="h-3.5 w-3.5" /> Recommended Next Steps
          </p>
          <ul className="space-y-1.5 text-[var(--text-secondary)]">
            {payload.recommended_next_steps.map((s, idx) => (
              <li key={idx}>
                <span>{idx + 1}. {s.step}</span>
                {s.citation_ids.map((cid) => (
                  <CitationChip key={cid} cid={cid} citations={payload.citations} onSelect={onSelectCitation} />
                ))}
                {s.safety_note && (
                  <p className="ml-3 mt-0.5 font-mono text-[10px] text-[var(--warn)]">
                    Safety: {s.safety_note}
                  </p>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}

      {payload.citations.length > 0 && (
        <div className="flex flex-wrap items-center gap-1 border-t border-[var(--border-hairline)] pt-2">
          <span className="font-mono text-[9px] uppercase text-[var(--text-muted)]">Sources:</span>
          {payload.citations.map((c) => (
            <CitationChip
              key={c.citation_id}
              cid={c.citation_id}
              citations={payload.citations}
              onSelect={onSelectCitation}
            />
          ))}
        </div>
      )}
    </div>
  );
}
