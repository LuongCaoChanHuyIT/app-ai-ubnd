import { useEffect, useRef, useState } from "react";
import { Link, useOutletContext, useParams } from "react-router";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowUp,
  BookOpen,
  CalendarClock,
  CheckSquare,
  Database,
  FileText,
  Globe2,
  HelpCircle,
  ListTree,
  Lock,
  Sparkles,
  Trash2,
  Upload,
} from "lucide-react";
import {
  apiMultipartRequest,
  apiRequest,
  COMPOSER_DISCLAIMER,
  formatModelBadgeLabel,
  type AiNotebookMessage,
  type AiNotebookSummary,
  type OfficialDoc,
  type WorkspaceOutletContext,
} from "~/lib/api";
import type { AiFileEntry } from "~/lib/ai-workspace-helpers";
import { FileTocModal } from "~/components/ai/file-toc-modal";
import { Badge } from "~/components/ui/badge";
import { Button } from "~/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "~/components/ui/dialog";
import { FormattedMarkdown } from "~/components/ui/formatted-markdown";
import { Input } from "~/components/ui/input";
import { Textarea } from "~/components/ui/textarea";

export function meta() {
  return [{ title: "Chi tiết Sổ tay AI | Workspace - Trợ lý cơ sở" }];
}

const STUDY_STARTER_CARDS = [
  {
    key: "tom_tat",
    title: "Tóm tắt tài liệu",
    subtitle: "Tổng hợp bố cục, số liệu cốt lõi và kết luận từ tất cả nguồn",
    icon: Sparkles,
  },
  {
    key: "cau_hoi_thuong_gap",
    title: "Câu hỏi thường gặp",
    subtitle: "Rút trích bộ Hỏi – Đáp nghiệp vụ có dẫn chiếu nguồn#ID",
    icon: HelpCircle,
  },
  {
    key: "dong_thoi_gian",
    title: "Dòng thời gian",
    subtitle: "Lập trình tự các mốc ban hành, thời hạn báo cáo và hiệu lực",
    icon: CalendarClock,
  },
  {
    key: "viec_can_lam",
    title: "Việc cần làm",
    subtitle: "Trích xuất đầu việc giao phòng ban, chuyên viên từ hồ sơ",
    icon: CheckSquare,
  },
] as const;

export default function AiSoTayDetailPage() {
  const { notebookId } = useParams();
  const ctx = useOutletContext<WorkspaceOutletContext>();
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const chatEndRef = useRef<HTMLDivElement | null>(null);

  const [notebook, setNotebook] = useState<AiNotebookSummary | null>(null);
  const [sources, setSources] = useState<AiFileEntry[]>([]);
  const [messages, setMessages] = useState<AiNotebookMessage[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [question, setQuestion] = useState("");

  const [tocTarget, setTocTarget] = useState<AiFileEntry | null>(null);
  const [kbPickerOpen, setKbPickerOpen] = useState(false);
  const [kbDocs, setKbDocs] = useState<OfficialDoc[]>([]);
  const [kbQuery, setKbQuery] = useState("");

  const nbIdNum = Number(notebookId || "0");

  async function loadDetail() {
    if (!nbIdNum) return;
    setLoading(true);
    setErrorMsg("");
    try {
      const res = await apiRequest<{
        notebook: AiNotebookSummary;
        sources: AiFileEntry[];
        messages: AiNotebookMessage[];
      }>(`/api/ai/notebooks/${nbIdNum}`);
      setNotebook(res.notebook);
      setSources(res.sources || []);
      setMessages(res.messages || []);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Không thể mở Sổ tay AI.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadDetail();
  }, [nbIdNum, ctx.currentUser?.email, ctx.activeTenantSlug]);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ block: "end" });
  }, [messages.length]);

  async function handleToggleShare() {
    if (!notebook) return;
    setErrorMsg("");
    try {
      const res = await apiRequest<{ notebook: AiNotebookSummary }>(
        `/api/ai/notebooks/${notebook.id}`,
        {
          method: "PATCH",
          body: { is_shared: !notebook.is_shared },
        },
      );
      setNotebook((prev) =>
        prev ? { ...prev, is_shared: res.notebook.is_shared } : res.notebook,
      );
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Không thể đổi chế độ chia sẻ.");
    }
  }

  async function handleUploadFiles(fileList: FileList | null) {
    if (!fileList || fileList.length === 0 || !nbIdNum) return;
    setUploading(true);
    setErrorMsg("");
    try {
      for (const f of Array.from(fileList)) {
        const form = new FormData();
        form.append("file", f);
        const res = await apiMultipartRequest<{ sources: AiFileEntry[] }>(
          `/api/ai/notebooks/${nbIdNum}/sources`,
          form,
        );
        setSources(res.sources || []);
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Tải tệp nguồn thất bại.");
    } finally {
      setUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  }

  async function openKbPicker() {
    setKbPickerOpen(true);
    try {
      const res = await apiRequest<{ documents: OfficialDoc[] }>("/api/kb/documents");
      setKbDocs(res.documents || []);
    } catch {
      setKbDocs([]);
    }
  }

  async function handleAttachKbDoc(docId: number) {
    if (!nbIdNum) return;
    setUploading(true);
    setErrorMsg("");
    try {
      const form = new FormData();
      form.append("official_doc_id", String(docId));
      const res = await apiMultipartRequest<{ sources: AiFileEntry[] }>(
        `/api/ai/notebooks/${nbIdNum}/sources`,
        form,
      );
      setSources(res.sources || []);
      setKbPickerOpen(false);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Không thể đính kèm văn bản từ kho.");
    } finally {
      setUploading(false);
    }
  }

  async function handleRemoveSource(srcId: number) {
    if (!nbIdNum) return;
    setErrorMsg("");
    try {
      await apiRequest(`/api/ai/notebooks/${nbIdNum}/sources/${srcId}`, {
        method: "DELETE",
      });
      setSources((prev) => prev.filter((s) => s.id !== srcId));
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Không thể gỡ tài liệu nguồn.");
    }
  }

  async function submitNotebookAsk(params: {
    questionText?: string;
    quickAction?: "tom_tat" | "cau_hoi_thuong_gap" | "dong_thoi_gian" | "viec_can_lam";
    displayPrompt: string;
  }) {
    if (!nbIdNum || busy || sources.length === 0) return;
    setBusy(true);
    setErrorMsg("");
    const optimisticUser: AiNotebookMessage = {
      id: Date.now(),
      role: "user",
      content: params.displayPrompt,
    };
    setMessages((prev) => [...prev, optimisticUser]);
    if (!params.quickAction) setQuestion("");

    try {
      const res = await apiRequest<{ reply: AiNotebookMessage }>(
        `/api/ai/notebooks/${nbIdNum}/ask`,
        {
          method: "POST",
          body: {
            question: params.questionText ?? "",
            quick_action: params.quickAction ?? null,
          },
        },
      );
      setMessages((prev) => [...prev, res.reply]);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Không thể thực hiện truy vấn Sổ tay AI.");
    } finally {
      setBusy(false);
    }
  }

  function openCitationCode(code: string) {
    const found = sources.find(
      (s) => s.source_code === code || s.file_code === code,
    );
    if (found) setTocTarget(found);
  }

  const filteredKbDocs = kbDocs.filter((d) => {
    if (!kbQuery.trim()) return true;
    const q = kbQuery.toLowerCase();
    return (
      d.doc_number.toLowerCase().includes(q) ||
      d.title.toLowerCase().includes(q)
    );
  });

  return (
    <div className="flex flex-col lg:flex-row h-[calc(100dvh-3.5rem)] bg-[#F9FAFB] overflow-hidden">
      {/* Left Rail: Nguồn (N/50) */}
      <aside
        aria-label="Danh sách tài liệu nguồn sổ tay"
        className="w-full lg:w-80 shrink-0 border-b lg:border-b-0 lg:border-r border-[#E5E7EB] bg-white flex flex-col max-h-[38vh] lg:max-h-none"
      >
        <div className="p-3.5 border-b border-[#E5E7EB] space-y-2.5">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-bold uppercase tracking-wider text-[#111827]">
              Nguồn ({sources.length}/50)
            </span>
            <Badge
              variant="outline"
              className="font-mono tabular-nums text-[11px] border-[#004B8F]/25 text-[#004B8F] bg-[#EBF4FC]"
            >
              Tối đa 50 tệp
            </Badge>
          </div>
          <div className="grid grid-cols-2 gap-2">
            <input
              ref={fileInputRef}
              id="nb-source-file-input"
              aria-label="Tải tệp nguồn lên sổ tay"
              type="file"
              multiple
              accept=".pdf,.docx,.xlsx,.txt,.md,.csv"
              className="hidden"
              onChange={(e) => void handleUploadFiles(e.target.files)}
            />
            <Button
              type="button"
              size="sm"
              disabled={uploading || sources.length >= 50}
              onClick={() => fileInputRef.current?.click()}
              className="bg-[#004B8F] hover:bg-[#003B73] text-white text-xs h-8"
            >
              <Upload aria-hidden="true" className="h-3.5 w-3.5 mr-1" />
              {uploading ? "Đang nạp…" : "Tải tệp lên"}
            </Button>
            <Button
              type="button"
              size="sm"
              variant="outline"
              disabled={uploading || sources.length >= 50}
              onClick={() => void openKbPicker()}
              className="border-[#E5E7EB] text-[#111827] text-xs h-8"
            >
              <Database aria-hidden="true" className="h-3.5 w-3.5 mr-1 text-[#004B8F]" />
              Từ Kho nội bộ
            </Button>
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-2.5 space-y-2">
          {sources.length === 0 ? (
            <div className="rounded-xl border border-dashed border-[#D1D5DB] p-4 text-center text-xs text-[#6B7280]">
              Chưa có nguồn nào ({sources.length}/50). Hãy tải lên tệp PDF, DOCX, XLSX hoặc chọn văn bản từ Trung tâm dữ liệu.
            </div>
          ) : (
            sources.map((src) => {
              const code = src.source_code || src.file_code;
              const hasWarn = (src.warnings?.length || 0) > 0;
              return (
                <div
                  key={src.id}
                  className="rounded-xl border border-[#E5E7EB] bg-[#F9FAFB] p-2.5 space-y-1.5"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="flex items-center gap-1.5">
                        <Badge className="bg-[#EBF4FC] text-[#004B8F] border border-[#004B8F]/20 font-mono text-[10px]">
                          {code}
                        </Badge>
                        {(src.table_count ?? 0) > 0 && (
                          <span className="text-[10px] font-mono text-[#15803D]">
                            {src.table_count} bảng
                          </span>
                        )}
                      </div>
                      <p className="mt-1 text-xs font-semibold text-[#111827] truncate" title={src.filename}>
                        {src.filename}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => void handleRemoveSource(src.id)}
                      aria-label={`Xóa nguồn ${src.filename}`}
                      className="p-1 rounded text-[#6B7280] hover:text-[#B91C1C] hover:bg-red-50"
                    >
                      <Trash2 aria-hidden="true" className="h-3.5 w-3.5" />
                    </button>
                  </div>
                  {hasWarn && (
                    <p className="flex items-center gap-1 text-[11px] text-[#A16207] font-medium">
                      <AlertTriangle aria-hidden="true" className="h-3 w-3 shrink-0" />
                      <span className="truncate">{src.warnings[0]}</span>
                    </p>
                  )}
                  <div className="flex items-center justify-between pt-1">
                    <span className="text-[11px] text-[#6B7280] font-mono tabular-nums">
                      {src.segment_count} mục lục
                    </span>
                    <button
                      type="button"
                      onClick={() => setTocTarget(src)}
                      className="inline-flex items-center gap-1 text-[11px] font-semibold text-[#004B8F] hover:underline"
                    >
                      <ListTree aria-hidden="true" className="h-3 w-3" />
                      Hồ sơ & Mục lục
                    </button>
                  </div>
                </div>
              );
            })
          )}
        </div>
      </aside>

      {/* Center Grounded Notebook Workspace */}
      <section className="flex-1 flex flex-col min-w-0 overflow-hidden">
        <header className="shrink-0 bg-white border-b border-[#E5E7EB] px-4 py-2.5 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 min-w-0">
            <Link
              to="/ai/so-tay"
              className="inline-flex items-center gap-1 rounded-lg border border-[#E5E7EB] px-2.5 py-1 text-xs font-medium text-[#4B5563] hover:bg-[#F3F4F6]"
            >
              <ArrowLeft aria-hidden="true" className="h-3.5 w-3.5" />
              Danh sách
            </Link>
            <BookOpen aria-hidden="true" className="h-4 w-4 text-[#004B8F] shrink-0" />
            <h1 className="text-sm sm:text-base font-bold text-[#111827] truncate">
              {loading ? "Đang mở sổ tay…" : notebook?.title || "Sổ tay AI"}
            </h1>
          </div>

          <div className="flex items-center gap-2">
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => void handleToggleShare()}
              disabled={!notebook}
              className={
                notebook?.is_shared
                  ? "border-[#15803D]/30 bg-emerald-50 text-[#15803D] text-xs h-8"
                  : "border-[#E5E7EB] bg-white text-[#374151] text-xs h-8"
              }
            >
              {notebook?.is_shared ? (
                <>
                  <Globe2 aria-hidden="true" className="h-3.5 w-3.5 mr-1.5" />
                  Chia sẻ: Đang bật
                </>
              ) : (
                <>
                  <Lock aria-hidden="true" className="h-3.5 w-3.5 mr-1.5" />
                  Chia sẻ
                </>
              )}
            </Button>
          </div>
        </header>

        <div className="bg-[#EBF4FC]/70 border-b border-[#004B8F]/15 px-4 py-1.5 text-[11px] text-[#004B8F] font-medium">
          Mỗi sổ tay là một kho tài liệu riêng — Trợ lý AI chỉ đối chiếu từ {sources.length}/50 nguồn đã nạp bên trái, tuyệt đối không suy diễn ngoài hồ sơ.
        </div>

        {errorMsg && (
          <div role="alert" className="mx-4 mt-3 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-[#B91C1C]">
            {errorMsg}
          </div>
        )}

        <div className="flex-1 overflow-y-auto px-4 py-4 space-y-4">
          {/* 4 Study Starter Cards */}
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-2.5">
            {STUDY_STARTER_CARDS.map((card) => {
              const Icon = card.icon;
              return (
                <button
                  key={card.key}
                  type="button"
                  disabled={busy || sources.length === 0}
                  onClick={() =>
                    void submitNotebookAsk({
                      quickAction: card.key,
                      displayPrompt: card.title,
                    })
                  }
                  className="text-left rounded-xl border border-[#E5E7EB] bg-white hover:border-[#004B8F]/40 p-3 space-y-1 disabled:opacity-50 transition-colors"
                >
                  <div className="flex items-center gap-1.5 text-xs font-bold text-[#004B8F]">
                    <Icon aria-hidden="true" className="h-3.5 w-3.5 shrink-0" />
                    <span>{card.title}</span>
                  </div>
                  <p className="text-[11px] text-[#4B5563] line-clamp-2 leading-snug">
                    {card.subtitle}
                  </p>
                </button>
              );
            })}
          </div>

          {messages.length === 0 ? (
            <div className="rounded-2xl border border-[#E5E7EB] bg-white p-8 text-center space-y-2">
              <FileText aria-hidden="true" className="h-7 w-7 mx-auto text-[#004B8F]" />
              <p className="text-sm font-semibold text-[#111827]">
                Chọn một thẻ tác vụ nghiên cứu ở trên hoặc đặt câu hỏi chuyên sâu bên dưới
              </p>
              <p className="text-xs text-[#6B7280] max-w-xl mx-auto">
                Mọi câu trả lời đều kèm nhãn trích dẫn bấm được dạng [doc:nguồn#ID] để kiểm chứng trực tiếp hồ sơ & mục lục.
              </p>
            </div>
          ) : (
            <div className="space-y-3 max-w-4xl mx-auto">
              {messages.map((m, idx) => (
                <div
                  key={m.id || idx}
                  className={
                    m.role === "user"
                      ? "ml-auto max-w-2xl rounded-2xl bg-[#004B8F] text-white px-4 py-2.5 text-sm"
                      : "rounded-2xl border border-[#E5E7EB] bg-white p-4 space-y-2 shadow-2xs"
                  }
                >
                  {m.role === "user" ? (
                    <p className="whitespace-pre-wrap">{m.content}</p>
                  ) : (
                    <>
                      <FormattedMarkdown
                        content={m.content}
                        onOpenDocCode={openCitationCode}
                      />
                      {m.model_used && (
                        <div className="pt-1 border-t border-[#F3F4F6] flex items-center justify-end">
                          <span className="text-[11px] font-mono text-[#6B7280]">
                            {formatModelBadgeLabel(m.model_used)}
                          </span>
                        </div>
                      )}
                    </>
                  )}
                </div>
              ))}
              <div ref={chatEndRef} />
            </div>
          )}
        </div>

        {/* Grounded Composer */}
        <footer className="shrink-0 border-t border-[#E5E7EB] bg-white px-4 py-3">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (!question.trim()) return;
              void submitNotebookAsk({
                questionText: question.trim(),
                displayPrompt: question.trim(),
              });
            }}
            className="max-w-4xl mx-auto space-y-1.5"
          >
            <div className="flex items-end gap-2">
              <Textarea
                id="notebook-ask-textarea"
                aria-label="Đặt câu hỏi dựa trên tài liệu nguồn trong sổ tay"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    if (question.trim() && sources.length > 0 && !busy) {
                      void submitNotebookAsk({
                        questionText: question.trim(),
                        displayPrompt: question.trim(),
                      });
                    }
                  }
                }}
                disabled={sources.length === 0 || busy}
                rows={2}
                placeholder={
                  sources.length === 0
                    ? "Vui lòng nạp ít nhất 1 tài liệu nguồn ở cột trái trước khi hỏi đáp…"
                    : "Đặt câu hỏi đối chiếu số liệu, điều khoản trong sổ tay này…"
                }
                className="resize-none bg-[#F9FAFB] border-[#E5E7EB] text-sm"
              />
              <Button
                type="submit"
                disabled={!question.trim() || sources.length === 0 || busy}
                aria-label="Gửi câu hỏi sổ tay AI"
                className="h-10 w-10 shrink-0 rounded-xl bg-[#004B8F] hover:bg-[#003B73] text-white p-0"
              >
                <ArrowUp aria-hidden="true" className="h-4 w-4" />
              </Button>
            </div>
            <p className="text-[11px] text-[#6B7280] text-center">{COMPOSER_DISCLAIMER}</p>
          </form>
        </footer>
      </section>

      <FileTocModal
        open={Boolean(tocTarget)}
        onOpenChange={(open) => {
          if (!open) setTocTarget(null);
        }}
        file={tocTarget}
      />

      <Dialog open={kbPickerOpen} onOpenChange={setKbPickerOpen}>
        <DialogContent className="sm:max-w-xl bg-white border-[#E5E7EB]">
          <DialogHeader>
            <DialogTitle className="text-base font-bold text-[#111827]">
              Đính kèm văn bản từ Trung tâm dữ liệu
            </DialogTitle>
          </DialogHeader>
          <div className="space-y-3">
            <Input
              id="kb-picker-search"
              aria-label="Tìm văn bản trong Trung tâm dữ liệu"
              value={kbQuery}
              onChange={(e) => setKbQuery(e.target.value)}
              placeholder="Lọc theo số hiệu hoặc trích yếu văn bản…"
            />
            <div className="max-h-72 overflow-y-auto divide-y divide-[#E5E7EB] rounded-xl border border-[#E5E7EB]">
              {filteredKbDocs.length === 0 ? (
                <p className="p-4 text-xs text-center text-[#6B7280]">
                  Không tìm thấy văn bản phù hợp trong kho nội bộ.
                </p>
              ) : (
                filteredKbDocs.map((doc) => (
                  <div
                    key={doc.id}
                    className="flex items-center justify-between gap-3 p-3 text-xs"
                  >
                    <div className="min-w-0">
                      <p className="font-mono font-semibold text-[#004B8F]">
                        {doc.doc_number}
                      </p>
                      <p className="text-[#111827] truncate">{doc.title}</p>
                    </div>
                    <Button
                      type="button"
                      size="sm"
                      disabled={uploading}
                      onClick={() => void handleAttachKbDoc(doc.id)}
                      className="shrink-0 bg-[#004B8F] hover:bg-[#003B73] text-white text-xs"
                    >
                      Đính kèm
                    </Button>
                  </div>
                ))
              )}
            </div>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
