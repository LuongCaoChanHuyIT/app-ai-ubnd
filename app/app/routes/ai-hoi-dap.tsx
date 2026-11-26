import { startTransition, useEffect, useRef, useState, ViewTransition } from "react";
import { useNavigate, useOutletContext, useSearchParams } from "react-router";
import {
  ArrowDown,
  ArrowUp,
  CheckSquare,
  Copy,
  Edit3,
  Eye,
  Lock,
  MessageSquarePlus,
  MoreHorizontal,
  PanelLeftClose,
  PanelLeftOpen,
  Paperclip,
  RotateCcw,
  Search,
  ShieldAlert,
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
  groupConversationsByTime,
  type AiConversationMeta,
  type AiFileEntry,
  type AiMessageEntry,
  type LiveTaskCard,
} from "~/lib/ai-workspace-helpers";
import { buildM06TaskHandoffUrl } from "~/lib/m03-m05-helpers";
import {
  getActiveActorEmail,
  getActiveAuthToken,
  getActiveTenantSlug,
} from "~/lib/session";
import { FileTocModal } from "~/components/ai/file-toc-modal";
import { ToolTraceAccordion } from "~/components/ai/tool-trace-accordion";
import {
  DirectDocumentViewerDialog,
  type DocumentViewerTarget,
} from "~/components/workspace/document-viewer-dialog";
import { ModuleHeader } from "~/components/workspace/module-surface";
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

export default function AiHoiDapRoute() {
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();
  const outlet = useOutletContext<WorkspaceOutletContext | undefined>();
  const deptId = normalizeDepartmentId(
    outlet?.currentUser?.role === "officer"
      ? outlet.currentUser.department_id
      : searchParams.get("dept"),
  );

  const activeConvParam = searchParams.get("id") || "";

  const [historyOpen, setHistoryOpen] = useState(true);
  const [conversations, setConversations] = useState<AiConversationMeta[]>([]);
  const [historyQuery, setHistoryQuery] = useState("");
  const [activeConv, setActiveConv] = useState<AiConversationMeta | null>(null);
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
  const [statusNote, setStatusNote] = useState<string | null>(null);
  const [tocFile, setTocFile] = useState<AiFileEntry | null>(null);
  const [viewerTarget, setViewerTarget] = useState<DocumentViewerTarget | null>(null);
  const [commentingMsgId, setCommentingMsgId] = useState<number | null>(null);
  const [commentText, setCommentText] = useState("");
  const [showScrollBottom, setShowScrollBottom] = useState(false);

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const scrollRef = useRef<HTMLDivElement | null>(null);

  async function refreshSidebarAndCards() {
    const [convRes, cardRes] = await Promise.all([
      apiRequest<{ conversations: AiConversationMeta[] }>("/api/ai/conversations"),
      apiRequest<{ cards: LiveTaskCard[] }>("/api/ai/live-task-cards"),
    ]);
    setConversations(convRes.conversations);
    setTaskCards(cardRes.cards);
  }

  useEffect(() => {
    void refreshSidebarAndCards().catch(() => {});
  }, []);

  useEffect(() => {
    if (!activeConvParam) {
      setActiveConv(null);
      setMessages([]);
      setFiles([]);
      return;
    }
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
        }
      })
      .catch(() => {
        if (!cancelled) {
          setActiveConv(null);
          setFiles([]);
          setMessages([]);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [activeConvParam]);

  useEffect(() => {
    const el = scrollRef.current;
    if (el && (messages.length > 0 || pendingUserMessage)) {
      el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
    }
  }, [messages.length, pendingUserMessage]);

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
    setActiveConv(created.conversation);
    const next = new URLSearchParams(searchParams);
    next.set("id", cid);
    setSearchParams(next, { replace: true });
    await refreshSidebarAndCards();
    return cid;
  }

  function handleStartNewConversation(nextSensitive = false) {
    setActiveConv(null);
    setMessages([]);
    setFiles([]);
    setEditingMsgId(null);
    setSensitiveMode(nextSensitive);
    if (!nextSensitive) setAirGappedMode(false);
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
    } catch (err) {
      setStatusNote(err instanceof Error ? err.message : "Lỗi đính kèm tài liệu.");
    } finally {
      setUploading(false);
    }
  }

  async function handleSend(customPrompt?: string, regenerateLast = false) {
    const text = (customPrompt ?? input).trim();
    if ((!text && !regenerateLast) || busy) return;

    setBusy(true);
    setStatusNote(null);
    if (text) setPendingUserMessage(text);
    const targetEditId = editingMsgId;
    if (!customPrompt) {
      setInput("");
      setEditingMsgId(null);
    }

    try {
      const cid = await ensureConversationId();
      const res = await apiRequest<{
        conversation: AiConversationMeta;
        messages: AiMessageEntry[];
        files: AiFileEntry[];
      }>(`/api/ai/conversations/${encodeURIComponent(cid)}/messages`, {
        method: "POST",
        body: {
          message: text,
          air_gapped: airGappedMode,
          edit_message_id: targetEditId ?? undefined,
          regenerate_last: regenerateLast,
        },
      });
      startTransition(() => {
        setPendingUserMessage(null);
        setActiveConv(res.conversation);
        setMessages(res.messages);
        setFiles(res.files);
      });
      await refreshSidebarAndCards();
    } catch (err) {
      setPendingUserMessage(null);
      if (!customPrompt && text) setInput(text);
      setStatusNote(err instanceof Error ? err.message : "Không thể gửi câu hỏi.");
    } finally {
      setBusy(false);
    }
  }

  async function handleRenameConversation(conv: AiConversationMeta) {
    const nextTitle = window.prompt("Đổi tên cuộc trò chuyện:", conv.title);
    if (!nextTitle || !nextTitle.trim()) return;
    await apiRequest(`/api/ai/conversations/${encodeURIComponent(conv.public_id)}`, {
      method: "PATCH",
      body: { title: nextTitle.trim() },
    });
    if (activeConv?.public_id === conv.public_id) {
      setActiveConv({ ...activeConv, title: nextTitle.trim() });
    }
    await refreshSidebarAndCards();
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

  async function handleRemoveFile(fileId: number) {
    if (!activeConv) return;
    await apiRequest(
      `/api/ai/conversations/${encodeURIComponent(activeConv.public_id)}/files/${fileId}`,
      { method: "DELETE" },
    );
    setFiles((prev) => prev.filter((f) => f.id !== fileId));
  }

  async function handleFeedback(msgId: number, rating: "helpful" | "unhelpful", comment = "") {
    await apiRequest(`/api/ai/messages/${msgId}/feedback`, {
      method: "POST",
      body: { rating, comment },
    });
    setStatusNote("Đã ghi nhận phản hồi chất lượng câu trả lời.");
    setCommentingMsgId(null);
    setCommentText("");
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

  const filteredConversations = conversations.filter((c) => {
    const kw = historyQuery.trim().toLowerCase();
    return !kw || c.title.toLowerCase().includes(kw);
  });
  const groupedConversations = groupConversationsByTime(filteredConversations);

  return (
    <div className="flex h-full w-full overflow-hidden bg-[#F9FAFB]">
      <input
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

      {/* Left Pane: Conversation History */}
      {historyOpen && (
        <aside className="flex w-72 shrink-0 flex-col border-r border-[#E5E7EB] bg-[#F3F4F6] h-full">
          <div className="p-3 space-y-2.5 border-b border-[#E5E7EB]">
            <Button
              type="button"
              variant="outline"
              onClick={() => handleStartNewConversation(false)}
              className="h-9 w-full justify-start gap-2 rounded-lg border-[#E5E7EB] bg-white text-[13px] font-medium text-[#111827] hover:border-[#004B8F]/40"
            >
              <MessageSquarePlus aria-hidden="true" className="h-4 w-4 text-[#004B8F]" />
              Cuộc trò chuyện mới
            </Button>

            <div className="relative">
              <Search aria-hidden="true" className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-[#6B7280]" />
              <Input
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
                    type="checkbox"
                    checked={airGappedMode}
                    onChange={(e) => setAirGappedMode(e.target.checked)}
                  />
                </label>
              )}
            </div>
          </div>

          <div className="flex-1 overflow-y-auto px-2 py-2.5 space-y-3">
            {groupedConversations.length === 0 ? (
              <p className="px-3 py-6 text-center text-xs text-[#6B7280]">
                Chưa có lịch sử hội thoại
              </p>
            ) : (
              groupedConversations.map((grp) => (
                <div key={grp.label} className="space-y-1">
                  <p className="px-2.5 text-[11px] font-semibold uppercase tracking-wider text-[#6B7280]">
                    {grp.label}
                  </p>
                  {grp.items.map((c) => {
                    const isSelected = activeConv?.public_id === c.public_id;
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
                        <button
                          type="button"
                          onClick={() => {
                            const next = new URLSearchParams(searchParams);
                            next.set("id", c.public_id);
                            setSearchParams(next);
                          }}
                          className="min-w-0 flex-1 text-left"
                        >
                          <p className="truncate">{c.title}</p>
                          <p className="text-[11px] font-normal text-[#6B7280] tabular-nums">
                            Bắt đầu {(c.created_at || c.updated_at).slice(5, 16).replace("T", " ")}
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
                          <DropdownMenuContent align="end" className="w-36 bg-white border-[#E5E7EB]">
                            <DropdownMenuItem
                              onClick={() => void handleRenameConversation(c)}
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
                      </div>
                    );
                  })}
                </div>
              ))
            )}
          </div>
        </aside>
      )}

      {/* Right Main Chat Pane */}
      <div
        className="relative flex min-w-0 flex-1 flex-col h-full bg-[#F9FAFB]"
        onDragOver={(ev) => ev.preventDefault()}
        onDrop={(ev) => {
          ev.preventDefault();
          const dropped = Array.from(ev.dataTransfer.files ?? []);
          if (dropped.length > 0) void uploadFilesToConversation(dropped);
        }}
      >
        {/* Top Chat Bar */}
        <div className="flex h-12 shrink-0 items-center justify-between gap-3 border-b border-[#E5E7EB] bg-white px-4">
          <div className="flex items-center gap-2 min-w-0">
            <Button
              type="button"
              variant="ghost"
              size="icon"
              aria-label={historyOpen ? "Ẩn lịch sử" : "Hiện lịch sử"}
              onClick={() => setHistoryOpen((v) => !v)}
              className="h-8 w-8 text-[#4B5563]"
            >
              {historyOpen ? (
                <PanelLeftClose aria-hidden="true" className="h-4 w-4" />
              ) : (
                <PanelLeftOpen aria-hidden="true" className="h-4 w-4" />
              )}
            </Button>
            <span className="text-sm font-semibold text-[#111827] truncate">
              {activeConv ? activeConv.title : "Trợ lý AI"}
            </span>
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
          {messages.length === 0 && !pendingUserMessage ? (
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
                      <Badge className="bg-[#EBF4FC] text-[#004B8F] border border-[#004B8F]/20 font-mono tabular-nums text-xs">
                        {card.count}
                      </Badge>
                    </div>
                    <p className="text-xs text-[#4B5563] leading-relaxed">
                      {card.description}
                    </p>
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
                          <ToolTraceAccordion steps={msg.tool_steps} />

                          {msg.model_used && (
                            <Badge variant="outline" className="border-[#6D28D9]/30 bg-[#F5F3FF] text-[#6D28D9] text-[10.5px]">
                              {formatModelBadgeLabel(msg.model_used)}
                            </Badge>
                          )}

                          <div className="rounded-2xl border border-[#E5E7EB] bg-white p-4 sm:p-5 shadow-2xs">
                            <FormattedMarkdown
                              content={msg.content}
                              className="text-[15px] leading-[1.7] text-[#111827]"
                              onOpenDocCode={(code) => void handleOpenDocCode(code)}
                            />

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
                              onClick={() => void handleFeedback(msg.id, "helpful")}
                              className="inline-flex h-7 items-center gap-1 rounded-md px-2 hover:bg-emerald-50 hover:text-[#15803D]"
                            >
                              <ThumbsUp aria-hidden="true" className="h-3.5 w-3.5" />
                              Hữu ích
                            </button>
                            <button
                              type="button"
                              onClick={() => void handleFeedback(msg.id, "unhelpful")}
                              className="inline-flex h-7 items-center gap-1 rounded-md px-2 hover:bg-rose-50 hover:text-[#B91C1C]"
                            >
                              <ThumbsDown aria-hidden="true" className="h-3.5 w-3.5" />
                              Chưa tốt
                            </button>
                            <button
                              type="button"
                              onClick={() => setCommentingMsgId(commentingMsgId === msg.id ? null : msg.id)}
                              className="inline-flex h-7 items-center gap-1 rounded-md border border-[#E5E7EB] bg-white px-2.5 font-medium text-[#111827] hover:bg-[#F3F4F6]"
                            >
                              Nhận xét
                            </button>
                            <button
                              type="button"
                              onClick={() =>
                                navigate(
                                  buildM06TaskHandoffUrl({
                                    deptId,
                                    title: `Triển khai: ${msg.content.slice(0, 90).replace(/[#*`|]/g, "")}`,
                                    desc: msg.content.slice(0, 280),
                                    ref: msg.citations?.[0]?.doc_number || "Trợ lý AI",
                                  }),
                                )
                              }
                              className="inline-flex h-7 items-center gap-1 rounded-md border border-[#004B8F]/25 bg-white px-2.5 text-[#004B8F] hover:bg-[#EBF4FC]"
                            >
                              <CheckSquare aria-hidden="true" className="h-3.5 w-3.5" />
                              Giao việc
                            </button>
                          </div>

                          {commentingMsgId === msg.id && (
                            <div className="flex items-center gap-2 rounded-xl border border-[#E5E7EB] bg-white p-2.5">
                              <Input
                                aria-label="Nhập nhận xét chi tiết cho câu trả lời AI"
                                value={commentText}
                                onChange={(e) => setCommentText(e.target.value)}
                                placeholder="Nhập góp ý để cải thiện câu trả lời hành chính…"
                                className="h-8 text-xs"
                              />
                              <Button
                                type="button"
                                size="sm"
                                onClick={() => void handleFeedback(msg.id, "unhelpful", commentText)}
                                className="h-8 bg-[#004B8F] text-white text-xs"
                              >
                                Gửi góp ý
                              </Button>
                            </div>
                          )}
                        </div>
                      )}
                    </div>
                  );
                })}

                {pendingUserMessage && (
                  <div className="space-y-3" role="status" aria-live="polite">
                    <div className="flex justify-end">
                      <div className="max-w-[80%] rounded-2xl rounded-tr-md bg-[#004B8F] px-4 py-3 text-[15px] text-white">
                        {pendingUserMessage}
                      </div>
                    </div>
                    <div className="rounded-xl border border-[#E5E7EB] bg-white px-4 py-3 text-xs text-[#4B5563] inline-flex items-center gap-2">
                      <span aria-hidden="true" className="h-2 w-2 rounded-full bg-[#004B8F] animate-pulse" />
                      Trợ lý AI đang kiểm tra dữ liệu và đối chiếu văn bản…
                    </div>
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
                    {files.map((f) => (
                      <div key={f.id} className="flex flex-wrap items-center justify-between gap-2 py-1.5">
                        <div className="flex items-center gap-2 min-w-0">
                          <Badge className="bg-[#EBF4FC] text-[#004B8F] border border-[#004B8F]/25 font-mono text-[10.5px]">
                            {f.file_code}
                          </Badge>
                          <span className="font-medium text-[#111827] truncate">{f.filename}</span>
                          <span className="text-[11px] text-[#15803D]">Đã sẵn sàng</span>
                          <span className="text-[11px] text-[#6B7280] tabular-nums">
                            {f.segment_count} đoạn
                          </span>
                        </div>
                        <div className="flex items-center gap-1.5">
                          <button
                            type="button"
                            onClick={() => setTocFile(f)}
                            className="rounded-md border border-[#E5E7EB] px-2 py-0.5 text-[11px] font-medium text-[#004B8F] hover:bg-[#EBF4FC]"
                          >
                            Xem mục lục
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
                    ))}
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

                <Button
                  type="button"
                  size="icon"
                  disabled={busy || !input.trim()}
                  onClick={() => void handleSend()}
                  aria-label="Gửi câu hỏi"
                  className="h-8 w-8 rounded-lg bg-[#004B8F] hover:bg-[#003C73] disabled:bg-[#F3F4F6] disabled:text-[#6B7280] text-white"
                >
                  <ArrowUp aria-hidden="true" className="h-4 w-4" />
                </Button>
              </div>
            </div>

            <p className="text-center text-[11.5px] text-[#6B7280]">
              {COMPOSER_DISCLAIMER}
            </p>
          </div>
        </div>
      </div>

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
