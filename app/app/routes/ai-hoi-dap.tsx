import { startTransition, useEffect, useMemo, useRef, useState, ViewTransition } from "react";
import { useNavigate, useOutletContext, useSearchParams } from "react-router";
import {
  AlertTriangle,
  ArrowDown,
  ArrowUp,
  Briefcase,
  Calculator,
  Check,
  CheckSquare,
  ChevronDown,
  ChevronRight,
  Copy,
  Download,
  Edit3,
  Eye,
  FileText,
  Lock,
  MessageSquarePlus,
  MoreHorizontal,
  PanelLeftClose,
  PanelLeftOpen,
  Paperclip,
  RotateCcw,
  Search,
  ShieldAlert,
  Sparkles,
  Square,
  ThumbsDown,
  ThumbsUp,
  Trash2,
  X,
} from "lucide-react";
import {
  apiRequest,
  COMPOSER_DISCLAIMER,
  EMPTY_STATE_DISCLAIMER,
  formatModelBadgeLabel,
  normalizeDepartmentId,
  resolveClientApiBase,
  type OfficialDoc,
  type WorkspaceOutletContext,
} from "~/lib/api";
import {
  QUICK_AI_STARTERS,
  exportConversationMarkdown,
  filterConversationsByQuery,
  formatConversationStartLabel,
  groupConversationsByTime,
  resolveDownloadFilename,
  resolveRightPaneMode,
  shouldAutoCollapseHistory,
  splitCalcNotes,
  type AiConversationMeta,
  type AiFileEntry,
  type AiMessageEntry,
  type AiToolStep,
  type ChatArtifactMeta,
  type LiveTaskCard,
  type WorkRefItem,
} from "~/lib/ai-workspace-helpers";
import {
  getActiveActorEmail,
  getActiveAuthToken,
  getActiveTenantSlug,
} from "~/lib/session";
import { ChatArtifactPanel } from "~/components/ai/chat-artifact-panel";
import { FileTocModal } from "~/components/ai/file-toc-modal";
import {
  DRAFT_COMMENT_TAGS,
  FeedbackSummaryBanner,
  MessageCommentDialog,
  QA_COMMENT_TAGS,
} from "~/components/ai/message-comment-dialog";
import { ToolTraceAccordion } from "~/components/ai/tool-trace-accordion";
import {
  ActiveWorkContextBar,
  WorkContextPanel,
} from "~/components/ai/work-context-panel";
import {
  DirectDocumentViewerDialog,
  type DocumentViewerTarget,
} from "~/components/workspace/document-viewer-dialog";
import { ModuleHeader } from "~/components/workspace/module-surface";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "~/components/ui/alert-dialog";
import { Badge } from "~/components/ui/badge";
import { Button } from "~/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "~/components/ui/dropdown-menu";
import { FormattedMarkdown } from "~/components/ui/formatted-markdown";
import { Input } from "~/components/ui/input";
import { Textarea } from "~/components/ui/textarea";
import { cn } from "~/lib/utils";

export function meta() {
  return [{ title: "AI Trợ lý — Hỏi đáp | Workspace - Trợ lý cơ sở" }];
}

function ReasoningBox({
  text,
  durationMs,
  defaultOpen = false,
}: {
  text?: string;
  durationMs?: number;
  defaultOpen?: boolean;
}) {
  const [open, setOpen] = useState(defaultOpen);
  if (!text || !text.trim()) return null;
  const secs = durationMs && durationMs > 0 ? `${(durationMs / 1000).toFixed(1)}s` : null;
  return (
    <div className="rounded-xl border border-[#E5E7EB] bg-[#F9FAFB] text-xs text-[#4B5563]">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="flex w-full items-center justify-between gap-2 px-3 py-2 text-left font-medium text-[#374151] transition-colors hover:bg-[#F3F4F6] rounded-xl"
      >
        <span className="inline-flex items-center gap-1.5">
          <Sparkles aria-hidden="true" className="h-3.5 w-3.5 text-[#004B8F]" />
          <span>Quá trình suy luận</span>
          {secs && <span className="text-[11px] text-[#6B7280] tabular-nums">({secs})</span>}
        </span>
        {open ? (
          <ChevronDown aria-hidden="true" className="h-3.5 w-3.5 text-[#6B7280]" />
        ) : (
          <ChevronRight aria-hidden="true" className="h-3.5 w-3.5 text-[#6B7280]" />
        )}
      </button>
      {open && (
        <div className="border-t border-[#E5E7EB] px-3 py-2.5 whitespace-pre-wrap leading-relaxed text-[12px] text-[#4B5563]">
          {text}
        </div>
      )}
    </div>
  );
}

function CalcNotesList({ notes }: { notes: Array<{ title: string | null; text: string }> }) {
  if (notes.length === 0) return null;
  return (
    <div className="mt-3 space-y-2">
      {notes.map((note, idx) => (
        <details
          key={idx}
          className="rounded-lg border border-[#CFE3F7] bg-[#F8FBFF] px-3 py-2 text-xs text-[#1E3A5F]"
        >
          <summary className="flex cursor-pointer items-center gap-1.5 font-semibold text-[#004B8F] select-none">
            <Calculator aria-hidden="true" className="h-3.5 w-3.5 shrink-0" />
            <span>{note.title || "Cách tính & đối chiếu số liệu"}</span>
          </summary>
          <pre className="mt-2 overflow-x-auto whitespace-pre-wrap font-mono text-[12px] leading-relaxed text-[#111827]">
            {note.text}
          </pre>
        </details>
      ))}
    </div>
  );
}

export default function AiHoiDapRoute() {
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();
  const outlet = useOutletContext<WorkspaceOutletContext | undefined>();
  const _deptId = normalizeDepartmentId(
    outlet?.currentUser?.role === "officer"
      ? outlet.currentUser.department_id
      : searchParams.get("dept"),
  );
  void _deptId;

  const activeConvParam = searchParams.get("id") || "";

  const [historyOpen, setHistoryOpen] = useState(true);
  const [conversations, setConversations] = useState<AiConversationMeta[]>([]);
  const [hasMoreConversations, setHasMoreConversations] = useState(false);
  const [loadingMoreConversations, setLoadingMoreConversations] = useState(false);
  const [searchingHistory, setSearchingHistory] = useState(false);
  const [historyQuery, setHistoryQuery] = useState("");
  const [renamingConvId, setRenamingConvId] = useState<string | null>(null);
  const [renameDraft, setRenameDraft] = useState("");

  const [activeConv, setActiveConv] = useState<AiConversationMeta | null>(null);
  const [loadingThread, setLoadingThread] = useState(() => Boolean(activeConvParam));
  const [files, setFiles] = useState<AiFileEntry[]>([]);
  const [filesExpanded, setFilesExpanded] = useState(false);
  const [messages, setMessages] = useState<AiMessageEntry[]>([]);
  const [taskCards, setTaskCards] = useState<LiveTaskCard[]>([]);

  const [sensitiveMode, setSensitiveMode] = useState(false);
  const [airGappedMode, setAirGappedMode] = useState(false);
  const [input, setInput] = useState("");
  const [editingMsgId, setEditingMsgId] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [pendingUserMessage, setPendingUserMessage] = useState<string | null>(null);
  const [streamingReasoning, setStreamingReasoning] = useState("");
  const [streamingReasoningMs, setStreamingReasoningMs] = useState(0);
  const [streamingSteps, setStreamingSteps] = useState<AiToolStep[]>([]);
  const [streamingDelta, setStreamingDelta] = useState("");
  const [activeRunId, setActiveRunId] = useState<string | null>(null);

  const [statusNote, setStatusNote] = useState<string | null>(null);
  const [tocFile, setTocFile] = useState<AiFileEntry | null>(null);
  const [heldConfirmFile, setHeldConfirmFile] = useState<AiFileEntry | null>(null);
  const [viewerTarget, setViewerTarget] = useState<DocumentViewerTarget | null>(null);

  const [commentDialogMsg, setCommentDialogMsg] = useState<AiMessageEntry | null>(null);
  const [commentInitialRating, setCommentInitialRating] = useState<"helpful" | "unhelpful">("unhelpful");

  // 3rd-pane mutually exclusive state: ChatArtifactPanel vs WorkContextPanel
  const [activeArtifact, setActiveArtifact] = useState<ChatArtifactMeta | null>(null);
  const [artifactOpen, setArtifactOpen] = useState(false);
  const [artifactExpanded, setArtifactExpanded] = useState(false);

  const [activeWork, setActiveWork] = useState<WorkRefItem | null>(null);
  const [workPanelOpen, setWorkPanelOpen] = useState(false);

  const [showScrollBottom, setShowScrollBottom] = useState(false);

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const activePromptRef = useRef<string>("");
  const skipNextFetchForIdRef = useRef<string | null>(null);
  const historySearchMountedRef = useRef(false);
  const activeConvParamRef = useRef(activeConvParam);
  activeConvParamRef.current = activeConvParam;
  const streamRunSeqRef = useRef(0);
  const historyToggleBtnRef = useRef<HTMLButtonElement | null>(null);
  const historyDrawerRef = useRef<HTMLElement | null>(null);

  function resetStreamState() {
    setBusy(false);
    setPendingUserMessage(null);
    setStreamingDelta("");
    setStreamingReasoning("");
    setStreamingReasoningMs(0);
    setStreamingSteps([]);
    setActiveRunId(null);
  }

  const canApproveWork =
    outlet?.currentUser?.role === "owner" ||
    ["super_admin", "ward_admin", "agency_leader", "dept_head"].includes(
      outlet?.currentUser?.rbac_role || "",
    );

  const latestConversationArtifact = useMemo(() => {
    for (let i = messages.length - 1; i >= 0; i -= 1) {
      const arts = messages[i]?.artifacts;
      if (arts && arts.length > 0) return arts[arts.length - 1];
    }
    return null;
  }, [messages]);

  async function refreshSidebarAndCards(queryText = historyQuery) {
    const qs = new URLSearchParams({ limit: "50", offset: "0" });
    if (queryText.trim()) qs.set("q", queryText.trim());
    const [convRes, cardRes] = await Promise.all([
      apiRequest<{ conversations: AiConversationMeta[]; has_more?: boolean }>(
        `/api/ai/conversations?${qs.toString()}`,
      ),
      apiRequest<{ cards: LiveTaskCard[] }>("/api/ai/live-task-cards"),
    ]);
    setConversations(convRes.conversations);
    setHasMoreConversations(Boolean(convRes.has_more));
    setTaskCards(cardRes.cards);
  }

  useEffect(() => {
    void refreshSidebarAndCards("").catch(() => {});
    if (typeof window !== "undefined" && shouldAutoCollapseHistory(window.innerWidth, false)) {
      setHistoryOpen(false);
    }
  }, []);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const onResize = () => {
      if (shouldAutoCollapseHistory(window.innerWidth, artifactOpen || workPanelOpen)) {
        setHistoryOpen(false);
      }
    };
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, [artifactOpen, workPanelOpen]);

  useEffect(() => {
    if (!historyOpen || typeof window === "undefined" || window.innerWidth >= 1024) return;
    const prevFocus = document.activeElement as HTMLElement | null;
    historyDrawerRef.current?.focus();
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setHistoryOpen(false);
        historyToggleBtnRef.current?.focus();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      if (prevFocus && typeof prevFocus.focus === "function" && document.contains(prevFocus)) {
        prevFocus.focus();
      }
    };
  }, [historyOpen]);

  useEffect(() => {
    if (!historySearchMountedRef.current) {
      historySearchMountedRef.current = true;
      return;
    }
    let cancelled = false;
    const timer = setTimeout(() => {
      setSearchingHistory(true);
      const qs = new URLSearchParams({ limit: "50", offset: "0" });
      if (historyQuery.trim()) qs.set("q", historyQuery.trim());
      void apiRequest<{ conversations: AiConversationMeta[]; has_more?: boolean }>(
        `/api/ai/conversations?${qs.toString()}`,
      )
        .then((res) => {
          if (!cancelled) {
            setConversations(res.conversations);
            setHasMoreConversations(Boolean(res.has_more));
          }
        })
        .catch(() => {})
        .finally(() => {
          if (!cancelled) setSearchingHistory(false);
        });
    }, 300);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [historyQuery]);

  async function handleLoadMoreConversations() {
    if (loadingMoreConversations || !hasMoreConversations) return;
    setLoadingMoreConversations(true);
    try {
      const qs = new URLSearchParams({
        limit: "50",
        offset: String(conversations.length),
      });
      if (historyQuery.trim()) qs.set("q", historyQuery.trim());
      const res = await apiRequest<{ conversations: AiConversationMeta[]; has_more?: boolean }>(
        `/api/ai/conversations?${qs.toString()}`,
      );
      setConversations((prev) => {
        const seen = new Set(prev.map((p) => p.public_id));
        const extra = res.conversations.filter((item) => !seen.has(item.public_id));
        return [...prev, ...extra];
      });
      setHasMoreConversations(Boolean(res.has_more));
    } catch {
      // ignore pagination failure
    } finally {
      setLoadingMoreConversations(false);
    }
  }

  useEffect(() => {
    if (!activeConvParam) {
      streamRunSeqRef.current += 1;
      abortRef.current?.abort();
      resetStreamState();
      setEditingMsgId(null);
      setAirGappedMode(false);
      setSensitiveMode(false);
      setLoadingThread(false);
      setActiveConv(null);
      setMessages([]);
      setFiles([]);
      setActiveArtifact(null);
      setArtifactOpen(false);
      setArtifactExpanded(false);
      setActiveWork(null);
      setWorkPanelOpen(false);
      return;
    }
    if (skipNextFetchForIdRef.current === activeConvParam) {
      skipNextFetchForIdRef.current = null;
      setLoadingThread(false);
      return;
    }
    // Switching conversations: abort active stream, reset draft/mode state, and show skeleton while loading
    streamRunSeqRef.current += 1;
    abortRef.current?.abort();
    resetStreamState();
    setEditingMsgId(null);
    setAirGappedMode(false);
    setLoadingThread(true);
    setMessages([]);
    setFiles([]);
    setActiveArtifact(null);
    setArtifactOpen(false);
    setArtifactExpanded(false);
    setActiveWork(null);
    setWorkPanelOpen(false);
    let cancelled = false;
    void apiRequest<{
      conversation: AiConversationMeta;
      files: AiFileEntry[];
      messages: AiMessageEntry[];
    }>(`/api/ai/conversations/${encodeURIComponent(activeConvParam)}`)
      .then((res) => {
        if (!cancelled) {
          setActiveConv(res.conversation);
          setSensitiveMode(Boolean(res.conversation.is_sensitive));
          setFiles(res.files);
          setMessages(res.messages);
          const hasHeld = res.files.some((f) => f.hold_status === "held");
          if (hasHeld) setFilesExpanded(true);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setActiveConv(null);
          setFiles([]);
          setMessages([]);
        }
      })
      .finally(() => {
        if (!cancelled) setLoadingThread(false);
      });
    return () => {
      cancelled = true;
    };
  }, [activeConvParam]);

  useEffect(() => {
    const el = scrollRef.current;
    if (el && (messages.length > 0 || pendingUserMessage || streamingDelta)) {
      el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
    }
  }, [messages.length, pendingUserMessage, streamingDelta]);

  function openRightPane(trigger: "artifact" | "work" | "close") {
    const next = resolveRightPaneMode(artifactOpen, workPanelOpen, trigger);
    setArtifactOpen(next.artifactOpen);
    setWorkPanelOpen(next.workOpen);
    if (!next.artifactOpen) setArtifactExpanded(false);
    if (
      (next.artifactOpen || next.workOpen) &&
      typeof window !== "undefined" &&
      shouldAutoCollapseHistory(window.innerWidth, true)
    ) {
      setHistoryOpen(false);
    }
  }

  function handleOpenArtifact(art: ChatArtifactMeta) {
    setActiveArtifact(art);
    openRightPane("artifact");
  }

  function handleSelectWorkRef(item: WorkRefItem, openPanel = true) {
    setActiveWork(item);
    if (openPanel) {
      openRightPane("work");
    }
  }

  async function ensureConversationId(): Promise<string> {
    if (activeConv?.public_id) return activeConv.public_id;
    const created = await apiRequest<{ conversation: AiConversationMeta }>(
      "/api/ai/conversations",
      {
        method: "POST",
        body: { mode: "nghiep_vu", is_sensitive: sensitiveMode },
      },
    );
    const cid = created.conversation.public_id;
    skipNextFetchForIdRef.current = cid;
    setActiveConv(created.conversation);
    const next = new URLSearchParams(searchParams);
    next.set("id", cid);
    setSearchParams(next, { replace: true });
    await refreshSidebarAndCards();
    return cid;
  }

  function handleStartNewConversation(nextSensitive = false) {
    streamRunSeqRef.current += 1;
    abortRef.current?.abort();
    resetStreamState();
    setActiveConv(null);
    setMessages([]);
    setFiles([]);
    setEditingMsgId(null);
    setActiveArtifact(null);
    setActiveWork(null);
    openRightPane("close");
    setSensitiveMode(nextSensitive);
    if (!nextSensitive) setAirGappedMode(false);
    if (typeof window !== "undefined" && window.innerWidth < 1024) {
      setHistoryOpen(false);
    }
    const next = new URLSearchParams(searchParams);
    next.delete("id");
    setSearchParams(next);
  }

  async function uploadFilesToConversation(rawFiles: File[]) {
    if (rawFiles.length === 0) return;
    setUploading(true);
    setStatusNote(null);
    try {
      const cid = await ensureConversationId();
      const base = resolveClientApiBase();
      const headers: Record<string, string> = {
        "X-Actor-Email": getActiveActorEmail(),
        "X-Tenant-Slug": getActiveTenantSlug(),
      };
      const tok = getActiveAuthToken();
      if (tok) headers.Authorization = `Bearer ${tok}`;

      let latestFiles: AiFileEntry[] = files;
      for (const f of rawFiles) {
        const fd = new FormData();
        fd.append("file", f);
        fd.append("security_level", airGappedMode ? "mat" : "thuong");
        const resp = await fetch(
          `${base}/api/ai/conversations/${encodeURIComponent(cid)}/files`,
          { method: "POST", headers, body: fd },
        );
        const body = (await resp.json()) as { files?: AiFileEntry[]; detail?: string };
        if (!resp.ok) {
          throw new Error(body.detail || "Không thể đính kèm tệp.");
        }
        latestFiles = body.files ?? latestFiles;
      }
      setFiles(latestFiles);
      setFilesExpanded(true);
      const newlyHeld = latestFiles.find((item) => item.hold_status === "held");
      if (newlyHeld) {
        setHeldConfirmFile(newlyHeld);
      }
    } catch (err) {
      setStatusNote(err instanceof Error ? err.message : "Lỗi đính kèm tài liệu.");
    } finally {
      setUploading(false);
    }
  }

  async function handleApproveHeldFile(file: AiFileEntry) {
    if (!activeConv) return;
    try {
      const res = await apiRequest<{ file: AiFileEntry }>(
        `/api/ai/conversations/${encodeURIComponent(activeConv.public_id)}/files/${file.id}/approve-held`,
        { method: "POST" },
      );
      setFiles((prev) => prev.map((f) => (f.id === file.id ? res.file : f)));
      setStatusNote(`Đã xác nhận cho phép AI đọc tệp ${file.filename}.`);
    } catch (err) {
      setStatusNote(err instanceof Error ? err.message : "Không phê duyệt được tệp.");
    } finally {
      setHeldConfirmFile(null);
    }
  }

  async function handleStopGeneration() {
    abortRef.current?.abort();
    const cid = activeConv?.public_id;
    const promptVal = activePromptRef.current;
    if (cid) {
      try {
        await apiRequest(`/api/ai/conversations/${encodeURIComponent(cid)}/run/cancel`, {
          method: "POST",
          body: { run_id: activeRunId, prompt: promptVal },
        });
        const detail = await apiRequest<{
          conversation: AiConversationMeta;
          files: AiFileEntry[];
          messages: AiMessageEntry[];
        }>(`/api/ai/conversations/${encodeURIComponent(cid)}`);
        setActiveConv(detail.conversation);
        setFiles(detail.files);
        setMessages(detail.messages);
      } catch {
        // ignore cancel race
      }
    }
    setBusy(false);
    setPendingUserMessage(null);
    setStreamingDelta("");
    setStreamingReasoning("");
    setStreamingSteps([]);
    setActiveRunId(null);
  }

  async function handleSend(customPrompt?: string, regenerateLast = false) {
    const text = (customPrompt ?? input).trim();
    if ((!text && !regenerateLast) || busy) return;

    const mySeq = ++streamRunSeqRef.current;
    setBusy(true);
    setStatusNote(null);
    setStreamingReasoning("");
    setStreamingReasoningMs(0);
    setStreamingSteps([]);
    setStreamingDelta("");
    setActiveRunId(null);
    activePromptRef.current = text;
    if (text) setPendingUserMessage(text);
    const targetEditId = editingMsgId;
    if (!customPrompt) {
      setInput("");
      setEditingMsgId(null);
    }

    const controller = new AbortController();
    abortRef.current = controller;

    try {
      const cid = await ensureConversationId();
      if (streamRunSeqRef.current !== mySeq) return;
      const base = resolveClientApiBase();
      const headers: Record<string, string> = {
        "Content-Type": "application/json",
        "X-Actor-Email": getActiveActorEmail(),
        "X-Tenant-Slug": getActiveTenantSlug(),
      };
      const tok = getActiveAuthToken();
      if (tok) headers.Authorization = `Bearer ${tok}`;

      const resp = await fetch(
        `${base}/api/ai/conversations/${encodeURIComponent(cid)}/messages/stream`,
        {
          method: "POST",
          headers,
          signal: controller.signal,
          body: JSON.stringify({
            message: text,
            air_gapped: airGappedMode,
            edit_message_id: targetEditId ?? undefined,
            regenerate_last: regenerateLast,
            work_context: activeWork
              ? {
                  task_id: activeWork.task_id,
                  incoming_doc_id: activeWork.incoming_doc_id,
                  code: activeWork.code,
                  title: activeWork.title,
                }
              : undefined,
          }),
        },
      );

      if (!resp.ok || !resp.body) {
        const errBody = (await resp.json().catch(() => ({}))) as { detail?: string };
        throw new Error(errBody.detail || "Không thể gửi câu hỏi.");
      }

      const reader = resp.body.getReader();
      const decoder = new TextDecoder("utf-8");
      let buffer = "";
      let donePayload: {
        conversation: AiConversationMeta;
        messages: AiMessageEntry[];
        files: AiFileEntry[];
      } | null = null;

      while (true) {
        if (streamRunSeqRef.current !== mySeq) break;
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const blocks = buffer.split("\n\n");
        buffer = blocks.pop() ?? "";
        for (const block of blocks) {
          if (streamRunSeqRef.current !== mySeq) break;
          const lines = block.split("\n");
          let evName = "message";
          let dataRaw = "";
          for (const ln of lines) {
            if (ln.startsWith("event:")) evName = ln.slice(6).trim();
            else if (ln.startsWith("data:")) dataRaw += ln.slice(5).trim();
          }
          if (!dataRaw) continue;
          try {
            const payload = JSON.parse(dataRaw);
            if (evName === "run_started" && payload.run_id) {
              setActiveRunId(String(payload.run_id));
            } else if (evName === "reasoning") {
              setStreamingReasoning(String(payload.text || ""));
              setStreamingReasoningMs(Number(payload.duration_ms || 0));
            } else if (evName === "code_step") {
              setStreamingSteps((prev) => [...prev, payload as AiToolStep]);
            } else if (evName === "delta") {
              setStreamingDelta((prev) => prev + String(payload.text || ""));
            } else if (evName === "artifact" && payload.artifact_id) {
              handleOpenArtifact(payload as ChatArtifactMeta);
            } else if (evName === "done") {
              donePayload = payload;
            }
          } catch {
            // ignore malformed SSE chunk
          }
        }
      }

      if (streamRunSeqRef.current !== mySeq || (activeConvParamRef.current && activeConvParamRef.current !== cid)) {
        return;
      }

      if (donePayload) {
        const finalData = donePayload;
        startTransition(() => {
          setPendingUserMessage(null);
          setStreamingDelta("");
          setStreamingReasoning("");
          setStreamingSteps([]);
          setActiveConv(finalData.conversation);
          setMessages(finalData.messages);
          setFiles(finalData.files);
        });
      } else {
        const detail = await apiRequest<{
          conversation: AiConversationMeta;
          files: AiFileEntry[];
          messages: AiMessageEntry[];
        }>(`/api/ai/conversations/${encodeURIComponent(cid)}`);
        if (streamRunSeqRef.current !== mySeq || (activeConvParamRef.current && activeConvParamRef.current !== cid)) {
          return;
        }
        setActiveConv(detail.conversation);
        setMessages(detail.messages);
        setFiles(detail.files);
      }
      await refreshSidebarAndCards();
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        if (streamRunSeqRef.current === mySeq) {
          resetStreamState();
        }
        return;
      }
      if (streamRunSeqRef.current === mySeq) {
        setPendingUserMessage(null);
        setStreamingDelta("");
        if (!customPrompt && text) setInput(text);
        setStatusNote(err instanceof Error ? err.message : "Không thể gửi câu hỏi.");
      }
    } finally {
      if (streamRunSeqRef.current === mySeq) {
        abortRef.current = null;
        setBusy(false);
        setActiveRunId(null);
      }
    }
  }

  async function handleCommitRename(convId: string) {
    const cleaned = renameDraft.trim();
    if (!cleaned) {
      setRenamingConvId(null);
      return;
    }
    try {
      await apiRequest(`/api/ai/conversations/${encodeURIComponent(convId)}`, {
        method: "PATCH",
        body: { title: cleaned },
      });
      if (activeConv?.public_id === convId) {
        setActiveConv({ ...activeConv, title: cleaned });
      }
      await refreshSidebarAndCards();
    } finally {
      setRenamingConvId(null);
    }
  }

  async function handleDeleteConversation(convId: string) {
    await apiRequest(`/api/ai/conversations/${encodeURIComponent(convId)}`, {
      method: "DELETE",
    });
    if (activeConv?.public_id === convId) {
      handleStartNewConversation(false);
    }
    await refreshSidebarAndCards();
  }

  function handleExportMarkdown() {
    const md = exportConversationMarkdown(activeConv?.title || "Cuộc trò chuyện", messages);
    const blob = new Blob([md], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    const safeTitle = (activeConv?.title || "hoi-dap-ai")
      .replace(/[^\p{L}\p{N}_-]+/gu, "-")
      .replace(/^-+|-+$/g, "")
      .slice(0, 60);
    a.download = `${safeTitle || "hoi-dap-ai"}.md`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  async function handleRemoveFile(fileId: number) {
    if (!activeConv) return;
    await apiRequest(
      `/api/ai/conversations/${encodeURIComponent(activeConv.public_id)}/files/${fileId}`,
      { method: "DELETE" },
    );
    setFiles((prev) => prev.filter((f) => f.id !== fileId));
  }

  async function handleDownloadFile(file: AiFileEntry) {
    if (!activeConv) return;
    try {
      const base = resolveClientApiBase().replace(/\/+$/, "");
      const headers: Record<string, string> = {
        "X-Actor-Email": getActiveActorEmail(),
        "X-Tenant-Slug": getActiveTenantSlug(),
      };
      const tok = getActiveAuthToken();
      if (tok) headers.Authorization = `Bearer ${tok}`;
      const res = await fetch(
        `${base}/api/ai/conversations/${encodeURIComponent(activeConv.public_id)}/files/${file.id}/download`,
        { method: "GET", headers },
      );
      if (!res.ok) {
        throw new Error("Không tải được tệp đính kèm.");
      }
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = resolveDownloadFilename(
        res.headers.get("content-disposition"),
        res.headers.get("content-type"),
        file.filename || `tep-${file.id}`,
      );
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setStatusNote(err instanceof Error ? err.message : "Không tải được tệp đính kèm.");
    }
  }

  async function handleSubmitFeedback(
    msgId: number,
    rating: "helpful" | "unhelpful",
    tags: string[] = [],
    comment = "",
  ) {
    const res = await apiRequest<{ feedback?: AiMessageEntry["feedback"] }>(
      `/api/ai/messages/${msgId}/feedback`,
      {
        method: "POST",
        body: { rating, tags, comment },
      },
    );
    if (res.feedback) {
      setMessages((prev) =>
        prev.map((m) => (m.id === msgId ? { ...m, feedback: res.feedback } : m)),
      );
    }
    setStatusNote("Đã ghi nhận phản hồi chất lượng câu trả lời.");
  }

  async function handleOpenDocCode(code: string) {
    const matchedFile = files.find(
      (f) => f.file_code === code || f.source_code === code,
    );
    if (matchedFile) {
      setTocFile(matchedFile);
      return;
    }
    try {
      const res = await apiRequest<{ documents: OfficialDoc[] }>(
        `/api/kb/documents?q=${encodeURIComponent(code)}`,
      );
      if (res.documents[0]) {
        setViewerTarget({ kind: "official", doc: res.documents[0] });
      }
    } catch {
      // ignore
    }
  }

  function handleArtifactSaved(updated: ChatArtifactMeta) {
    setActiveArtifact(updated);
    setMessages((prev) =>
      prev.map((m) =>
        m.artifacts?.some((a) => a.artifact_id === updated.artifact_id)
          ? {
              ...m,
              artifacts: m.artifacts.map((a) =>
                a.artifact_id === updated.artifact_id ? updated : a,
              ),
            }
          : m,
      ),
    );
    setStatusNote(`Đã lưu bản thảo phiên bản v${updated.version_no}.`);
  }

  const filteredConversations = filterConversationsByQuery(conversations, historyQuery);
  const groupedConversations = groupConversationsByTime(filteredConversations);
  const streamingParsed = splitCalcNotes(streamingDelta, true);

  return (
    <div className="flex h-full w-full overflow-hidden bg-[#F9FAFB]">
      <input
        id="hoi-dap-file-upload"
        name="files"
        ref={fileInputRef}
        type="file"
        multiple
        accept=".pdf,.png,.jpg,.jpeg,.docx,.xlsx,.csv,.txt,.md,.json"
        className="hidden"
        onChange={(ev) => {
          const list = Array.from(ev.target.files ?? []);
          ev.target.value = "";
          void uploadFilesToConversation(list);
        }}
      />

      {/* Screen-reader / structural ModuleHeader (visually sr-only in full-viewport chat mode) */}
      <div className="sr-only">
        <ModuleHeader.Root>
          <ModuleHeader.Content>
            <ModuleHeader.Title>Trợ lý công vụ AI</ModuleHeader.Title>
          </ModuleHeader.Content>
        </ModuleHeader.Root>
      </div>

      {/* Pane 1: Conversation History Sidebar */}
      {historyOpen && (
        <>
          <button
            type="button"
            aria-label="Đóng lịch sử hội thoại"
            onClick={() => setHistoryOpen(false)}
            className="fixed inset-0 z-20 bg-black/30 lg:hidden"
          />
          <aside
            ref={historyDrawerRef}
            tabIndex={-1}
            aria-label="Lịch sử hội thoại"
            className="fixed inset-y-0 left-0 z-30 flex w-72 shrink-0 flex-col border-r border-[#E5E7EB] bg-[#F3F4F6] h-full shadow-xl focus:outline-none lg:static lg:z-auto lg:shadow-none"
          >
          <div className="p-3 space-y-2.5 border-b border-[#E5E7EB]">
            <div className="flex items-center gap-1.5">
              <Button
                type="button"
                variant="outline"
                onClick={() => handleStartNewConversation(false)}
                className="h-9 flex-1 justify-start gap-2 rounded-lg border-[#E5E7EB] bg-white text-[13px] font-medium text-[#111827] hover:border-[#004B8F]/40"
              >
                <MessageSquarePlus aria-hidden="true" className="h-4 w-4 text-[#004B8F]" />
                Cuộc trò chuyện mới
              </Button>
              <button
                type="button"
                aria-label="Đóng lịch sử hội thoại"
                onClick={() => setHistoryOpen(false)}
                className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-[#E5E7EB] bg-white text-[#4B5563] hover:bg-[#F3F4F6] lg:hidden"
              >
                <X aria-hidden="true" className="h-4 w-4" />
              </button>
            </div>

            <div className="relative">
              <Search aria-hidden="true" className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-[#6B7280]" />
              <Input
                id="hoi-dap-history-search"
                name="history_query"
                aria-label="Tìm cuộc trò chuyện"
                value={historyQuery}
                onChange={(e) => setHistoryQuery(e.target.value)}
                placeholder="Tìm cuộc trò chuyện…"
                className="h-9 rounded-lg border-[#E5E7EB] bg-white pl-8 text-[13px]"
              />
            </div>

            {/* Hybrid Privacy Controls */}
            <div className="rounded-lg border border-[#E5E7EB] bg-white p-2 space-y-1.5 text-[11.5px]">
              <label className="flex items-center justify-between gap-2 cursor-pointer font-medium text-[#111827]">
                <span className="inline-flex items-center gap-1.5">
                  <ShieldAlert aria-hidden="true" className="h-3.5 w-3.5 text-[#A16207]" />
                  Phiên nhạy cảm (RAM)
                </span>
                <input
                  id="hoi-dap-sensitive-mode"
                  name="sensitive_mode"
                  type="checkbox"
                  checked={sensitiveMode}
                  onChange={(e) => handleStartNewConversation(e.target.checked)}
                />
              </label>
              {sensitiveMode && (
                <label className="flex items-center justify-between gap-2 cursor-pointer text-[#4B5563] pt-1 border-t border-[#E5E7EB]">
                  <span className="inline-flex items-center gap-1.5">
                    <Lock aria-hidden="true" className="h-3 w-3 text-[#B91C1C]" />
                    Chế độ Mật (Nội bộ)
                  </span>
                  <input
                    id="hoi-dap-airgapped-mode"
                    name="air_gapped_mode"
                    type="checkbox"
                    checked={airGappedMode}
                    onChange={(e) => setAirGappedMode(e.target.checked)}
                  />
                </label>
              )}
            </div>
          </div>

          <div className="flex-1 overflow-y-auto px-2 py-2.5 space-y-3">
            {searchingHistory ? (
              <p className="px-3 py-4 text-center text-xs text-[#6B7280]">Đang tìm…</p>
            ) : groupedConversations.length === 0 ? (
              <p className="px-3 py-6 text-center text-xs text-[#6B7280]">
                {historyQuery.trim() ? "Không tìm thấy cuộc trò chuyện phù hợp." : "Chưa có lịch sử hội thoại"}
              </p>
            ) : (
              groupedConversations.map((grp) => (
                <div key={grp.label} className="space-y-1">
                  <p className="px-2.5 text-[11px] font-semibold uppercase tracking-wider text-[#6B7280]">
                    {grp.label}
                  </p>
                  {grp.items.map((c) => {
                    const isSelected = activeConv?.public_id === c.public_id;
                    const isRenaming = renamingConvId === c.public_id;
                    return (
                      <div
                        key={c.public_id}
                        className={cn(
                          "group flex items-center justify-between gap-1 rounded-lg px-2.5 py-2 text-[13px] transition-colors",
                          isSelected
                            ? "bg-white text-[#004B8F] font-semibold shadow-2xs border border-[#E5E7EB]"
                            : "text-[#111827] hover:bg-white/70",
                        )}
                      >
                        {isRenaming ? (
                          <div className="flex flex-1 items-center gap-1">
                            <Input
                              id={`rename-conv-${c.public_id}`}
                              name="conversation_title"
                              aria-label="Nhập tên mới cho cuộc trò chuyện"
                              value={renameDraft}
                              onChange={(e) => setRenameDraft(e.target.value)}
                              onKeyDown={(e) => {
                                if (e.key === "Enter") {
                                  e.preventDefault();
                                  void handleCommitRename(c.public_id);
                                } else if (e.key === "Escape") {
                                  setRenamingConvId(null);
                                }
                              }}
                              className="h-7 bg-white px-2 text-xs"
                            />
                            <button
                              type="button"
                              aria-label="Lưu tên cuộc trò chuyện"
                              onClick={() => void handleCommitRename(c.public_id)}
                              className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-[#004B8F] text-white"
                            >
                              <Check aria-hidden="true" className="h-3.5 w-3.5" />
                            </button>
                          </div>
                        ) : (
                          <>
                            <button
                              type="button"
                              onClick={() => {
                                const next = new URLSearchParams(searchParams);
                                next.set("id", c.public_id);
                                setSearchParams(next);
                                if (typeof window !== "undefined" && window.innerWidth < 1024) {
                                  setHistoryOpen(false);
                                }
                              }}
                              className="min-w-0 flex-1 text-left"
                            >
                              <div className="flex items-center gap-1.5 min-w-0">
                                {busy && activeConv?.public_id === c.public_id && (
                                  <span
                                    aria-label="Đang tạo phản hồi"
                                    className="h-2 w-2 shrink-0 rounded-full bg-emerald-500 animate-pulse"
                                  />
                                )}
                                <p className="truncate">{c.title}</p>
                              </div>
                              <p className="text-[11px] font-normal text-[#6B7280] tabular-nums">
                                {formatConversationStartLabel(c.created_at || c.updated_at)}
                              </p>
                            </button>

                            <DropdownMenu>
                              <DropdownMenuTrigger asChild>
                                <button
                                  type="button"
                                  aria-label="Tùy chọn hội thoại"
                                  className="h-7 w-7 shrink-0 inline-flex items-center justify-center rounded-md text-[#6B7280] hover:bg-[#F3F4F6] hover:text-[#111827]"
                                >
                                  <MoreHorizontal aria-hidden="true" className="h-4 w-4" />
                                </button>
                              </DropdownMenuTrigger>
                              <DropdownMenuContent align="end" className="w-40 bg-white border-[#E5E7EB]">
                                <DropdownMenuItem
                                  onClick={() => {
                                    setRenamingConvId(c.public_id);
                                    setRenameDraft(c.title);
                                  }}
                                  className="text-xs cursor-pointer"
                                >
                                  Đổi tên
                                </DropdownMenuItem>
                                <DropdownMenuItem
                                  onClick={() => void handleDeleteConversation(c.public_id)}
                                  className="text-xs text-[#B91C1C] cursor-pointer"
                                >
                                  Xóa
                                </DropdownMenuItem>
                              </DropdownMenuContent>
                            </DropdownMenu>
                          </>
                        )}
                      </div>
                    );
                  })}
                </div>
              ))
            )}
            {hasMoreConversations && (
              <div className="pt-1">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={loadingMoreConversations}
                  onClick={() => void handleLoadMoreConversations()}
                  className="h-8 w-full rounded-lg border-[#E5E7EB] bg-white text-xs text-[#4B5563] hover:text-[#111827]"
                >
                  {loadingMoreConversations ? "Đang tải…" : "Xem thêm"}
                </Button>
              </div>
            )}
          </div>
        </aside>
        </>
      )}

      {/* Pane 2: Main Chat Pane */}
      <div
        className="relative flex min-w-0 flex-1 flex-col h-full bg-[#F9FAFB]"
        onDragOver={(ev) => ev.preventDefault()}
        onDrop={(ev) => {
          ev.preventDefault();
          const dropped = Array.from(ev.dataTransfer.files ?? []);
          if (dropped.length > 0) void uploadFilesToConversation(dropped);
        }}
      >
        {/* Top Chat Sub-Header Bar */}
        <div className="flex h-12 shrink-0 items-center justify-between gap-2 border-b border-[#E5E7EB] bg-white px-4">
          <div className="flex items-center gap-2 min-w-0">
            <Button
              ref={historyToggleBtnRef}
              type="button"
              variant="ghost"
              size="icon"
              aria-label={historyOpen ? "Ẩn lịch sử" : "Hiện lịch sử"}
              onClick={() => {
                const nextOpen = !historyOpen;
                if (
                  nextOpen &&
                  (artifactOpen || workPanelOpen) &&
                  typeof window !== "undefined" &&
                  shouldAutoCollapseHistory(window.innerWidth, true)
                ) {
                  openRightPane("close");
                }
                setHistoryOpen(nextOpen);
              }}
              className="h-8 w-8 text-[#4B5563]"
            >
              {historyOpen ? (
                <PanelLeftClose aria-hidden="true" className="h-4 w-4" />
              ) : (
                <PanelLeftOpen aria-hidden="true" className="h-4 w-4" />
              )}
            </Button>
            <div className="min-w-0">
              <p className="text-sm font-semibold text-[#111827] truncate">
                {activeConv ? activeConv.title : "Trợ lý AI"}
              </p>
              {activeConv && (
                <p className="text-[11px] text-[#6B7280] tabular-nums truncate">
                  {formatConversationStartLabel(activeConv.created_at || activeConv.updated_at)}
                </p>
              )}
            </div>
            {sensitiveMode && (
              <Badge className="bg-amber-100 text-[#A16207] border border-amber-300 text-[10.5px]">
                Phiên nhạy cảm · Không lưu DB
              </Badge>
            )}
            {airGappedMode && (
              <Badge className="bg-rose-100 text-[#B91C1C] border border-rose-300 text-[10.5px]">
                Chế độ Mật · Nội bộ 100%
              </Badge>
            )}
          </div>

          <div className="flex shrink-0 items-center gap-1.5">
            {latestConversationArtifact && (
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => handleOpenArtifact(activeArtifact || latestConversationArtifact)}
                className="h-7 gap-1 border-[#004B8F]/30 bg-[#EBF4FC]/60 text-[#004B8F] hover:bg-[#CFE3F7]/60 text-xs"
              >
                <FileText aria-hidden="true" className="h-3.5 w-3.5" />
                Mở bản thảo
              </Button>
            )}

            {activeWork && (
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => openRightPane(workPanelOpen ? "close" : "work")}
                className="h-7 gap-1 border-[#E5E7EB] text-[#111827] hover:bg-[#F3F4F6] text-xs"
              >
                <Briefcase aria-hidden="true" className="h-3.5 w-3.5 text-[#004B8F]" />
                Bảng việc
              </Button>
            )}

            {sensitiveMode && activeConv && (
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => void handleDeleteConversation(activeConv.public_id)}
                className="h-7 gap-1 border-rose-200 bg-rose-50 text-[#B91C1C] hover:bg-rose-100 text-xs"
              >
                <Trash2 aria-hidden="true" className="h-3.5 w-3.5" />
                Xóa sạch phiên nhạy cảm
              </Button>
            )}

            {activeConv && (
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    aria-label="Tùy chọn cuộc trò chuyện"
                    className="h-8 w-8 text-[#4B5563]"
                  >
                    <MoreHorizontal aria-hidden="true" className="h-4 w-4" />
                  </Button>
                </DropdownMenuTrigger>
                <DropdownMenuContent align="end" className="w-48 bg-white border-[#E5E7EB]">
                  <DropdownMenuItem
                    onClick={handleExportMarkdown}
                    className="gap-2 text-xs cursor-pointer"
                  >
                    <Download aria-hidden="true" className="h-3.5 w-3.5" />
                    Tải Markdown
                  </DropdownMenuItem>
                  {!sensitiveMode && (
                    <DropdownMenuItem
                      onClick={() => {
                        setHistoryOpen(true);
                        setRenamingConvId(activeConv.public_id);
                        setRenameDraft(activeConv.title);
                      }}
                      className="gap-2 text-xs cursor-pointer"
                    >
                      <Edit3 aria-hidden="true" className="h-3.5 w-3.5" />
                      Đổi tên cuộc trò chuyện
                    </DropdownMenuItem>
                  )}
                  <DropdownMenuItem
                    onClick={() => void handleDeleteConversation(activeConv.public_id)}
                    className="gap-2 text-xs text-[#B91C1C] cursor-pointer"
                  >
                    <Trash2 aria-hidden="true" className="h-3.5 w-3.5" />
                    Xóa cuộc trò chuyện
                  </DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
            )}
          </div>
        </div>

        {statusNote && (
          <div role="status" aria-live="polite" className="mx-auto mt-2 w-full max-w-3xl px-4">
            <div className="rounded-lg border border-[#CFE3F7] bg-[#EBF4FC] px-3 py-2 text-xs text-[#001E3A] flex items-center justify-between">
              <span>{statusNote}</span>
              <button type="button" aria-label="Đóng thông báo" onClick={() => setStatusNote(null)}>
                <X aria-hidden="true" className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        )}

        {/* Messages Scroll Area */}
        <div
          ref={scrollRef}
          onScroll={(ev) => {
            const el = ev.currentTarget;
            setShowScrollBottom(el.scrollHeight - el.scrollTop - el.clientHeight > 180);
          }}
          className="flex-1 overflow-y-auto [scrollbar-gutter:stable] px-4 sm:px-6 py-6 flex flex-col"
        >
          {loadingThread ? (
            <div
              role="status"
              aria-label="Đang tải cuộc trò chuyện…"
              className="mx-auto w-full max-w-3xl space-y-4 py-4"
            >
              <div className="ml-auto h-12 w-2/3 rounded-2xl bg-[#E5E7EB]/70 animate-pulse" />
              <div className="h-28 w-full rounded-2xl border border-[#E5E7EB] bg-white p-4 space-y-2.5">
                <div className="h-3.5 w-1/3 rounded bg-[#E5E7EB] animate-pulse" />
                <div className="h-3 w-full rounded bg-[#F3F4F6] animate-pulse" />
                <div className="h-3 w-4/5 rounded bg-[#F3F4F6] animate-pulse" />
              </div>
              <p className="text-center text-xs text-[#6B7280]">Đang tải cuộc trò chuyện…</p>
            </div>
          ) : messages.length === 0 && !pendingUserMessage ? (
            <div className="my-auto mx-auto w-full max-w-3xl space-y-6">
              <div className="space-y-1.5">
                <h1 className="text-[28px] sm:text-[32px] font-bold tracking-tight text-[#111827]">
                  Xin chào,
                </h1>
                <p className="text-[15px] text-[#4B5563]">
                  Hôm nay tôi có thể giúp gì cho bạn?
                </p>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                {taskCards.map((card) => (
                  <button
                    key={card.key}
                    type="button"
                    onClick={() => void handleSend(card.prompt)}
                    className="rounded-xl border border-[#E5E7EB] bg-white p-4 text-left hover:border-[#004B8F]/50 hover:shadow-xs transition-colors space-y-1"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-semibold text-[#111827]">
                        {card.title}
                      </span>
                      <Badge
                        className={cn(
                          "font-mono tabular-nums text-xs border",
                          card.urgent
                            ? "bg-rose-50 text-[#B91C1C] border-rose-200"
                            : "bg-[#EBF4FC] text-[#004B8F] border-[#004B8F]/20",
                        )}
                      >
                        {card.count}
                      </Badge>
                    </div>
                    <p className="text-xs text-[#4B5563] leading-relaxed">
                      {card.description}
                    </p>
                  </button>
                ))}
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <span className="text-xs font-medium text-[#6B7280]">Tác vụ nhanh:</span>
                {QUICK_AI_STARTERS.map((starter) => (
                  <button
                    key={starter.key}
                    type="button"
                    onClick={() => void handleSend(starter.prompt)}
                    className="inline-flex items-center gap-1.5 rounded-full border border-[#E5E7EB] bg-white px-3 py-1 text-xs font-medium text-[#111827] transition-colors hover:border-[#004B8F]/50 hover:bg-[#EBF4FC]/50 hover:text-[#004B8F]"
                  >
                    <Sparkles aria-hidden="true" className="h-3 w-3 text-[#004B8F]" />
                    {starter.label}
                  </button>
                ))}
              </div>

              <p className="text-center text-xs text-[#6B7280]">
                {EMPTY_STATE_DISCLAIMER}
              </p>
            </div>
          ) : (
            <ViewTransition enter="fade-in" default="none">
              <div className="mx-auto w-full max-w-3xl space-y-6">
                {messages.map((msg, idx) => {
                  const isUser = msg.role === "user";
                  const isLastAssistant = !isUser && idx === messages.length - 1;
                  const parsed = isUser ? null : splitCalcNotes(msg.content, false);
                  return (
                    <div
                      key={msg.id}
                      className={cn("flex flex-col gap-1.5", isUser ? "items-end" : "items-start")}
                    >
                      {isUser ? (
                        <>
                          {msg.attachment_ids && msg.attachment_ids.length > 0 && (
                            <div className="flex flex-wrap justify-end gap-1.5 max-w-[80%]">
                              {files
                                .filter((f) => msg.attachment_ids?.includes(f.id))
                                .map((f) => (
                                  <span
                                    key={f.id}
                                    className="inline-flex items-center gap-1 rounded-md border border-[#E5E7EB] bg-white px-2 py-0.5 text-[11.5px] text-[#4B5563]"
                                  >
                                    <Paperclip aria-hidden="true" className="h-3 w-3 text-[#004B8F]" />
                                    <span className="max-w-[180px] truncate">{f.filename}</span>
                                  </span>
                                ))}
                            </div>
                          )}
                          <div className="max-w-[88%] sm:max-w-[80%] rounded-2xl rounded-tr-md bg-[#004B8F] px-4 py-3 text-[15px] leading-[1.65] text-white whitespace-pre-wrap">
                            {msg.content}
                          </div>
                          <div className="flex items-center gap-1.5 text-[11.5px] text-[#6B7280]">
                            <button
                              type="button"
                              onClick={() => void navigator.clipboard?.writeText(msg.content)}
                              className="inline-flex items-center gap-1 rounded-md px-2 py-1 hover:bg-[#E5E7EB]/60 hover:text-[#111827]"
                            >
                              <Copy aria-hidden="true" className="h-3 w-3" />
                              Sao chép
                            </button>
                            <button
                              type="button"
                              onClick={() => {
                                setEditingMsgId(msg.id);
                                setInput(msg.content);
                              }}
                              className="inline-flex items-center gap-1 rounded-md px-2 py-1 hover:bg-[#E5E7EB]/60 hover:text-[#111827]"
                            >
                              <Edit3 aria-hidden="true" className="h-3 w-3" />
                              Sửa & gửi lại
                            </button>
                          </div>
                        </>
                      ) : (
                        <div className="w-full space-y-2">
                          <ReasoningBox text={msg.reasoning_text} durationMs={msg.reasoning_ms} />
                          <ToolTraceAccordion steps={msg.tool_steps} />

                          {msg.model_used && (
                            <Badge variant="outline" className="border-[#6D28D9]/30 bg-[#F5F3FF] text-[#6D28D9] text-[10.5px]">
                              {formatModelBadgeLabel(msg.model_used)}
                            </Badge>
                          )}

                          <div className="rounded-2xl border border-[#E5E7EB] bg-white p-4 sm:p-5 shadow-2xs">
                            <FormattedMarkdown
                              content={parsed ? parsed.body : msg.content}
                              className="text-[15px] leading-[1.7] text-[#111827]"
                              onOpenDocCode={(code) => void handleOpenDocCode(code)}
                            />

                            {parsed && <CalcNotesList notes={parsed.notes} />}

                            {/* Inline Artifact Cards */}
                            {msg.artifacts && msg.artifacts.length > 0 && (
                              <div className="mt-3 space-y-2">
                                {msg.artifacts.map((art) => (
                                  <button
                                    key={art.artifact_id}
                                    type="button"
                                    onClick={() => handleOpenArtifact(art)}
                                    className="flex w-full items-center justify-between gap-3 rounded-xl border border-[#CFE3F7] bg-[#F8FBFF] px-3.5 py-2.5 text-left transition-colors hover:border-[#004B8F]/50 hover:bg-[#EBF4FC]"
                                  >
                                    <div className="flex min-w-0 items-center gap-2.5">
                                      <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[#004B8F] text-white">
                                        <FileText aria-hidden="true" className="h-4 w-4" />
                                      </span>
                                      <div className="min-w-0">
                                        <p className="truncate text-xs font-semibold text-[#111827]">
                                          {art.title}
                                        </p>
                                        <p className="text-[11px] text-[#4B5563] tabular-nums">
                                          {art.doc_type} · Phiên bản v{art.version_no} · Chuẩn NĐ 30/2020
                                        </p>
                                      </div>
                                    </div>
                                    <span className="shrink-0 rounded-md bg-white px-2.5 py-1 text-xs font-semibold text-[#004B8F] border border-[#004B8F]/25">
                                      Mở bản thảo
                                    </span>
                                  </button>
                                ))}
                              </div>
                            )}

                            {/* Inline Work Reference Chips */}
                            {msg.work_refs && msg.work_refs.length > 0 && (
                              <div className="mt-3 pt-2.5 border-t border-[#E5E7EB] flex flex-wrap items-center gap-1.5">
                                {msg.work_refs.map((wf, wi) => (
                                  <button
                                    key={`${wf.task_id ?? "doc"}-${wf.incoming_doc_id ?? wi}`}
                                    type="button"
                                    onClick={() => handleSelectWorkRef(wf, true)}
                                    className="inline-flex items-center gap-1.5 rounded-lg border border-[#004B8F]/25 bg-[#F8FBFF] px-2.5 py-1 text-[11.5px] font-medium text-[#004B8F] transition-colors hover:bg-[#EBF4FC]"
                                  >
                                    <Briefcase aria-hidden="true" className="h-3 w-3 shrink-0" />
                                    <span className="font-mono">{wf.code}</span>
                                    <span className="max-w-[220px] truncate">{wf.title}</span>
                                  </button>
                                ))}
                              </div>
                            )}

                            {msg.citations && msg.citations.length > 0 && (
                              <div className="mt-3 pt-2.5 border-t border-[#E5E7EB] flex flex-wrap items-center gap-1.5">
                                {msg.citations.map((cit, ci) => (
                                  <button
                                    key={ci}
                                    type="button"
                                    onClick={() =>
                                      void handleOpenDocCode(cit.doc_number || cit.source_code || "")
                                    }
                                    className="inline-flex items-center gap-1 rounded-md border border-[#004B8F]/25 bg-[#EBF4FC]/60 px-2 py-0.5 text-[11px] font-medium text-[#004B8F] hover:bg-[#CFE3F7]"
                                  >
                                    <Eye aria-hidden="true" className="h-3 w-3" />
                                    {cit.doc_number} · {cit.title}
                                  </button>
                                ))}
                              </div>
                            )}
                          </div>

                          {/* Assistant Action & Feedback Bar */}
                          <div className="flex flex-wrap items-center gap-1.5 pt-0.5 text-xs text-[#4B5563]">
                            <button
                              type="button"
                              onClick={() => void navigator.clipboard?.writeText(msg.content)}
                              className="inline-flex h-7 items-center gap-1 rounded-md px-2 hover:bg-[#E5E7EB]/60"
                            >
                              <Copy aria-hidden="true" className="h-3.5 w-3.5" />
                              Sao chép
                            </button>
                            {isLastAssistant && (
                              <button
                                type="button"
                                disabled={busy}
                                onClick={() => void handleSend("", true)}
                                className="inline-flex h-7 items-center gap-1 rounded-md px-2 hover:bg-[#E5E7EB]/60"
                              >
                                <RotateCcw aria-hidden="true" className="h-3.5 w-3.5" />
                                Tạo lại
                              </button>
                            )}
                            <button
                              type="button"
                              onClick={() => void handleSubmitFeedback(msg.id, "helpful")}
                              className="inline-flex h-7 items-center gap-1 rounded-md px-2 hover:bg-emerald-50 hover:text-[#15803D]"
                            >
                              <ThumbsUp aria-hidden="true" className="h-3.5 w-3.5" />
                              Hữu ích
                            </button>
                            <button
                              type="button"
                              onClick={() => {
                                setCommentInitialRating("unhelpful");
                                setCommentDialogMsg(msg);
                              }}
                              className="inline-flex h-7 items-center gap-1 rounded-md px-2 hover:bg-rose-50 hover:text-[#B91C1C]"
                            >
                              <ThumbsDown aria-hidden="true" className="h-3.5 w-3.5" />
                              Chưa tốt
                            </button>
                            <button
                              type="button"
                              onClick={() => {
                                setCommentInitialRating(
                                  msg.feedback?.[0]?.rating === "helpful" ? "helpful" : "unhelpful",
                                );
                                setCommentDialogMsg(msg);
                              }}
                              className="inline-flex h-7 items-center gap-1 rounded-md border border-[#E5E7EB] bg-white px-2.5 font-medium text-[#111827] hover:bg-[#F3F4F6]"
                            >
                              Nhận xét
                            </button>
                            <button
                              type="button"
                              onClick={() => {
                                const qs = new URLSearchParams({
                                  newTask: "1",
                                  title: `Triển khai: ${msg.content.slice(0, 90).replace(/[#*`|]/g, "").trim()}`,
                                  desc: msg.content.slice(0, 280).trim(),
                                  ref: msg.citations?.[0]?.doc_number || "Trợ lý AI",
                                });
                                navigate(`/van-ban/cong-viec?${qs.toString()}`);
                              }}
                              className="inline-flex h-7 items-center gap-1 rounded-md border border-[#004B8F]/25 bg-white px-2.5 text-[#004B8F] hover:bg-[#EBF4FC]"
                            >
                              <CheckSquare aria-hidden="true" className="h-3.5 w-3.5" />
                              Giao việc
                            </button>
                          </div>

                          <FeedbackSummaryBanner feedback={msg.feedback} />
                        </div>
                      )}
                    </div>
                  );
                })}

                {(busy || pendingUserMessage) && (
                  <div className="space-y-3" role="status" aria-live="polite">
                    {pendingUserMessage && (
                      <div className="flex justify-end">
                        <div className="max-w-[80%] rounded-2xl rounded-tr-md bg-[#004B8F] px-4 py-3 text-[15px] text-white whitespace-pre-wrap">
                          {pendingUserMessage}
                        </div>
                      </div>
                    )}

                    {streamingReasoning && (
                      <ReasoningBox
                        text={streamingReasoning}
                        durationMs={streamingReasoningMs}
                        defaultOpen
                      />
                    )}
                    {streamingSteps.length > 0 && <ToolTraceAccordion steps={streamingSteps} />}

                    {streamingDelta ? (
                      <div className="rounded-2xl border border-[#E5E7EB] bg-white p-4 sm:p-5 shadow-2xs">
                        <FormattedMarkdown
                          content={streamingParsed.body}
                          className="text-[15px] leading-[1.7] text-[#111827]"
                          onOpenDocCode={(code) => void handleOpenDocCode(code)}
                        />
                        <CalcNotesList notes={streamingParsed.notes} />
                      </div>
                    ) : (
                      <div className="rounded-xl border border-[#E5E7EB] bg-white px-4 py-3 text-xs text-[#4B5563] inline-flex items-center gap-2">
                        <span aria-hidden="true" className="h-2 w-2 rounded-full bg-[#004B8F] animate-pulse" />
                        Trợ lý AI đang kiểm tra dữ liệu và đối chiếu văn bản…
                      </div>
                    )}
                  </div>
                )}
              </div>
            </ViewTransition>
          )}
        </div>

        {/* Floating Scroll-to-Bottom Button */}
        {showScrollBottom && (
          <button
            type="button"
            onClick={() =>
              scrollRef.current?.scrollTo({
                top: scrollRef.current.scrollHeight,
                behavior: "smooth",
              })
            }
            className="absolute bottom-36 right-6 inline-flex items-center gap-1 rounded-full border border-[#E5E7EB] bg-white px-3 py-1.5 text-xs font-medium text-[#111827] shadow-md hover:bg-[#F3F4F6]"
          >
            <ArrowDown aria-hidden="true" className="h-3.5 w-3.5" />
            Về cuối
          </button>
        )}

        {/* Bottom Floating Composer */}
        <div className="shrink-0 px-4 sm:px-6 pb-3 pt-1">
          <div className="mx-auto w-full max-w-3xl space-y-2">
            {/* Active Work Context Bar */}
            {activeWork && (
              <ActiveWorkContextBar
                activeWork={activeWork}
                workPanelOpen={workPanelOpen}
                onOpenWorkPanel={() => openRightPane(workPanelOpen ? "close" : "work")}
                onClearWork={() => {
                  setActiveWork(null);
                  if (workPanelOpen) openRightPane("close");
                }}
              />
            )}

            {/* Attached Files Strip */}
            {files.length > 0 && (
              <div className="rounded-xl border border-[#E5E7EB] bg-white px-3.5 py-2 shadow-2xs space-y-2">
                <button
                  type="button"
                  onClick={() => setFilesExpanded((v) => !v)}
                  className="flex w-full items-center justify-between text-xs font-semibold text-[#111827]"
                >
                  <span className="tabular-nums">
                    Tài liệu trong hội thoại ({files.length}/20)
                  </span>
                  <span className="text-[#004B8F]">{filesExpanded ? "Thu gọn" : "Mở rộng"}</span>
                </button>
                {filesExpanded && (
                  <div className="divide-y divide-[#E5E7EB] text-xs">
                    {files.map((f) => {
                      const isHeld = f.hold_status === "held";
                      return (
                        <div key={f.id} className="flex flex-wrap items-center justify-between gap-2 py-1.5">
                          <div className="flex flex-wrap items-center gap-2 min-w-0">
                            <Badge className="bg-[#EBF4FC] text-[#004B8F] border border-[#004B8F]/25 font-mono text-[10.5px]">
                              {f.file_code}
                            </Badge>
                            <span className="font-medium text-[#111827] truncate max-w-[220px]">
                              {f.filename}
                            </span>
                            {isHeld ? (
                              <span className="inline-flex items-center gap-1 rounded-md border border-rose-200 bg-rose-50 px-1.5 py-0.5 text-[11px] font-medium text-[#B91C1C]">
                                <AlertTriangle aria-hidden="true" className="h-3 w-3" />
                                Có dấu MẬT — đang cách ly
                              </span>
                            ) : (
                              <span className="text-[11px] text-[#15803D]">Đã sẵn sàng</span>
                            )}
                            {f.attention_warning && (
                              <span
                                title={f.attention_warning.full}
                                className="inline-flex items-center gap-1 rounded-md border border-amber-200 bg-amber-50 px-1.5 py-0.5 text-[11px] font-medium text-[#A16207]"
                              >
                                <AlertTriangle aria-hidden="true" className="h-3 w-3" />
                                {f.attention_warning.short}
                              </span>
                            )}
                            <span className="text-[11px] text-[#6B7280] tabular-nums">
                              {f.segment_count} đoạn
                            </span>
                          </div>
                          <div className="flex items-center gap-1.5">
                            {isHeld && (
                              <button
                                type="button"
                                onClick={() => setHeldConfirmFile(f)}
                                className="rounded-md border border-rose-300 bg-rose-50 px-2 py-0.5 text-[11px] font-semibold text-[#B91C1C] hover:bg-rose-100"
                              >
                                Xác nhận dùng
                              </button>
                            )}
                            <button
                              type="button"
                              onClick={() => setTocFile(f)}
                              className="rounded-md border border-[#E5E7EB] px-2 py-0.5 text-[11px] font-medium text-[#004B8F] hover:bg-[#EBF4FC]"
                            >
                              Xem mục lục
                            </button>
                            <button
                              type="button"
                              aria-label={`Tải tệp ${f.filename}`}
                              onClick={() => void handleDownloadFile(f)}
                              className="inline-flex items-center gap-1 rounded-md border border-[#E5E7EB] px-2 py-0.5 text-[11px] font-medium text-[#374151] hover:bg-[#F3F4F6]"
                            >
                              <Download aria-hidden="true" className="h-3 w-3" />
                              Tải tệp
                            </button>
                            <button
                              type="button"
                              onClick={() => void handleRemoveFile(f.id)}
                              className="rounded-md px-2 py-0.5 text-[11px] text-[#B91C1C] hover:bg-rose-50"
                            >
                              Gỡ
                            </button>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            )}

            {editingMsgId !== null && (
              <div className="flex items-center justify-between rounded-lg bg-[#EBF4FC] px-3 py-1.5 text-xs text-[#004B8F]">
                <span>Đang sửa câu hỏi trước và gửi lại từ nhánh này…</span>
                <button
                  type="button"
                  onClick={() => {
                    setEditingMsgId(null);
                    setInput("");
                  }}
                  className="font-semibold hover:underline"
                >
                  Hủy sửa
                </button>
              </div>
            )}

            <div className="rounded-2xl border border-[#E5E7EB] bg-white p-3 shadow-sm focus-within:border-[#004B8F]/60 focus-within:ring-2 focus-within:ring-[#CFE3F7]">
              <Textarea
                id="hoi-dap-composer"
                name="prompt"
                aria-label="Soạn câu hỏi"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onPaste={(ev) => {
                  const pasted = Array.from(ev.clipboardData.files ?? []);
                  if (pasted.length > 0) void uploadFilesToConversation(pasted);
                }}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    void handleSend();
                  }
                }}
                placeholder="Soạn câu hỏi…"
                rows={2}
                className="min-h-[48px] resize-none border-0 p-1 text-[15px] leading-6 shadow-none focus-visible:ring-0"
              />
              <div className="flex items-center justify-between pt-2">
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  disabled={uploading || busy}
                  onClick={() => fileInputRef.current?.click()}
                  title="Đính kèm tài liệu (PDF, ảnh PNG/JPG, Word, Excel, CSV, TXT, Markdown — tối đa 25MB/tệp, 20 tệp/hội thoại; kéo thả hoặc dán cũng được)"
                  aria-label="Đính kèm tài liệu"
                  className="h-8 w-8 rounded-lg text-[#4B5563] hover:bg-[#F3F4F6] hover:text-[#111827]"
                >
                  <Paperclip aria-hidden="true" className="h-4 w-4" />
                </Button>

                {busy ? (
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    onClick={() => void handleStopGeneration()}
                    aria-label="Dừng tạo phản hồi"
                    className="h-8 gap-1.5 rounded-lg border-rose-300 bg-rose-50 px-3 text-xs font-semibold text-[#B91C1C] hover:bg-rose-100"
                  >
                    <Square aria-hidden="true" className="h-3 w-3 fill-current" />
                    Dừng tạo phản hồi
                  </Button>
                ) : (
                  <Button
                    type="button"
                    size="icon"
                    disabled={!input.trim()}
                    onClick={() => void handleSend()}
                    aria-label="Gửi câu hỏi"
                    className="h-8 w-8 rounded-lg bg-[#004B8F] hover:bg-[#003C73] disabled:bg-[#F3F4F6] disabled:text-[#6B7280] text-white"
                  >
                    <ArrowUp aria-hidden="true" className="h-4 w-4" />
                  </Button>
                )}
              </div>
            </div>

            {(messages.length > 0 || Boolean(pendingUserMessage)) && (
              <p className="text-center text-[11.5px] text-[#6B7280]">
                {COMPOSER_DISCLAIMER}
              </p>
            )}
          </div>
        </div>
      </div>

      {/* Pane 3: Mutually Exclusive Right Drawer (ChatArtifactPanel OR WorkContextPanel) */}
      {artifactOpen && activeArtifact && (
        <div
          className={cn(
            artifactExpanded
              ? "fixed inset-0 z-40 bg-slate-100"
              : "fixed inset-0 z-40 bg-slate-100 lg:static lg:z-auto lg:w-[46%] lg:min-w-[400px] lg:max-w-[820px] shrink-0 h-full",
          )}
        >
          <ChatArtifactPanel
            artifact={activeArtifact}
            isStreaming={busy}
            expanded={artifactExpanded}
            onExpandedChange={setArtifactExpanded}
            onSaved={handleArtifactSaved}
            onClose={() => openRightPane("close")}
          />
        </div>
      )}

      {workPanelOpen && activeWork && (
        <div className="fixed inset-0 z-40 bg-white lg:static lg:z-auto lg:w-[380px] xl:w-[420px] shrink-0 h-full">
          <WorkContextPanel
            activeWork={activeWork}
            canApprove={canApproveWork}
            onSelectWork={(next) => handleSelectWorkRef(next, true)}
            onDraftReplyPrompt={(prompt) => void handleSend(prompt)}
            onClose={() => openRightPane("close")}
            onWorkMutated={() => void refreshSidebarAndCards().catch(() => {})}
          />
        </div>
      )}

      {/* Confidential HELD Attachment Guard Dialog */}
      <AlertDialog
        open={Boolean(heldConfirmFile)}
        onOpenChange={(open) => !open && setHeldConfirmFile(null)}
      >
        <AlertDialogContent className="bg-white border-[#E5E7EB]">
          <AlertDialogHeader>
            <AlertDialogTitle className="text-[#111827]">
              Sử dụng tệp có dấu MẬT?
            </AlertDialogTitle>
            <AlertDialogDescription className="text-xs text-[#4B5563] leading-relaxed">
              Tệp <strong>{heldConfirmFile?.filename}</strong> có dấu chỉ mức độ bảo mật (MẬT / TỐI MẬT) nên hệ thống đang tự động cách ly, chưa gửi vào ngữ cảnh AI. Bạn chỉ nên bấm <strong>Vẫn sử dụng</strong> sau khi xác nhận đây là bản đã giải mật hoặc thuộc phạm vi được phép xử lý nội bộ.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel
              onClick={() => {
                if (heldConfirmFile) {
                  void handleRemoveFile(heldConfirmFile.id);
                }
                setHeldConfirmFile(null);
              }}
            >
              Bỏ tệp
            </AlertDialogCancel>
            <AlertDialogAction
              onClick={() => {
                if (heldConfirmFile) {
                  void handleApproveHeldFile(heldConfirmFile);
                }
              }}
              className="bg-[#B91C1C] text-white hover:bg-rose-800"
            >
              Vẫn sử dụng
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>

      {/* Structured 6-Tag Feedback Dialog */}
      <MessageCommentDialog
        open={Boolean(commentDialogMsg)}
        onOpenChange={(open) => !open && setCommentDialogMsg(null)}
        initialRating={commentInitialRating}
        initialTags={commentDialogMsg?.feedback?.[0]?.tags ?? []}
        initialNote={commentDialogMsg?.feedback?.[0]?.comment ?? ""}
        tags={
          commentDialogMsg?.artifacts && commentDialogMsg.artifacts.length > 0
            ? DRAFT_COMMENT_TAGS
            : QA_COMMENT_TAGS
        }
        onSubmit={(rating, selectedTags, note) => {
          if (commentDialogMsg) {
            void handleSubmitFeedback(commentDialogMsg.id, rating, selectedTags, note);
          }
        }}
      />

      <FileTocModal
        open={Boolean(tocFile)}
        onOpenChange={(o) => !o && setTocFile(null)}
        file={tocFile}
      />
      <DirectDocumentViewerDialog
        open={Boolean(viewerTarget)}
        onOpenChange={(o) => !o && setViewerTarget(null)}
        target={viewerTarget}
      />
    </div>
  );
}
