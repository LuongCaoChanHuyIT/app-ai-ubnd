import { useEffect, useRef, useState } from "react";
import {
  Link,
  redirect,
  useNavigate,
  useOutletContext,
  useParams,
  useSearchParams,
  type LoaderFunctionArgs,
} from "react-router";
import {
  ArrowLeft,
  ArrowUp,
  CheckCircle2,
  Download,
  FileOutput,
  Paperclip,
  Printer,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import {
  apiMultipartRequest,
  apiRequest,
  fetchBinaryBlob,
  type AuditReport,
  type Nd30DraftItem,
  type OutgoingDocItem,
  type WorkspaceOutletContext,
} from "~/lib/api";
import {
  applyAuthoritySignerOverride,
  formatAuditStatusLabel,
} from "~/lib/m03-m05-helpers";
import { ND30_CLIENT_CATALOG } from "~/routes/vb-soan-thao-hub";
import { DocumentPaperSheet } from "~/components/workspace/nd30-paper";
import { Badge } from "~/components/ui/badge";
import { Button } from "~/components/ui/button";
import { Input } from "~/components/ui/input";
import { Progress } from "~/components/ui/progress";
import { Textarea } from "~/components/ui/textarea";

export function meta() {
  return [{ title: "Trình soạn thảo Nghị định 30 | Workspace - Trợ lý cơ sở" }];
}

export async function loader({ params }: LoaderFunctionArgs) {
  const slug = (params.docSlug || "").trim().toLowerCase();
  const exists = ND30_CLIENT_CATALOG.some((item) => item.slug === slug);
  if (!exists) {
    return redirect("/van-ban/soan-thao", 302);
  }
  return { docSlug: slug };
}

export default function VbSoanThaoEditorPage() {
  const { docSlug } = useParams();
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();
  const ctx = useOutletContext<WorkspaceOutletContext>();

  const spec = ND30_CLIENT_CATALOG.find(
    (item) => item.slug === (docSlug || "").toLowerCase(),
  );

  const [draft, setDraft] = useState<Nd30DraftItem | null>(null);
  const [title, setTitle] = useState(searchParams.get("title") || "");
  const [content, setContent] = useState("");
  const [audit, setAudit] = useState<AuditReport | null>(null);
  const [previewVersion, setPreviewVersion] = useState(0);
  const [saveStatus, setSaveStatus] = useState<
    "idle" | "unsaved" | "saving" | "saved"
  >("saved");
  const autosaveTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const [aiPanelOpen, setAiPanelOpen] = useState(true);
  const [errorMsg, setErrorMsg] = useState("");
  const [publishNotice, setPublishNotice] = useState("");

  // Copilot state
  const [instruction, setInstruction] = useState("");
  const [refFileText, setRefFileText] = useState("");
  const [refFileName, setRefFileName] = useState("");
  const [copilotLog, setCopilotLog] = useState<
    { role: "user" | "assistant"; text: string }[]
  >([]);
  const [copilotBusy, setCopilotBusy] = useState(false);
  const refInputRef = useRef<HTMLInputElement | null>(null);

  const draftIdParam = searchParams.get("draftId");
  const incomingDocIdParam = searchParams.get("incoming_doc_id");
  const taskIdParam = searchParams.get("task_id");

  useEffect(() => {
    if (!spec) return;
    let active = true;
    async function initDraft() {
      setErrorMsg("");
      try {
        if (draftIdParam) {
          const res = await apiRequest<{
            draft: Nd30DraftItem;
            audit: AuditReport;
          }>(`/api/soan-thao/drafts/${draftIdParam}`);
          if (!active) return;
          setDraft(res.draft);
          setTitle(res.draft.title);
          setContent(res.draft.content);
          setAudit(res.audit);
          setPreviewVersion((v) => v + 1);
        } else {
          const res = await apiRequest<{
            draft: Nd30DraftItem;
            audit: AuditReport;
          }>("/api/soan-thao/drafts", {
            method: "POST",
            body: {
              doc_slug: spec?.slug,
              title:
                searchParams.get("title") ||
                `Triển khai nhiệm vụ công tác (${spec?.doc_type})`,
              incoming_doc_id: incomingDocIdParam
                ? Number(incomingDocIdParam)
                : null,
              task_id: taskIdParam ? Number(taskIdParam) : null,
            },
          });
          if (!active) return;
          setDraft(res.draft);
          setTitle(res.draft.title);
          setContent(res.draft.content);
          setAudit(res.audit);
          setPreviewVersion((v) => v + 1);
          const next = new URLSearchParams(searchParams);
          next.set("draftId", String(res.draft.id));
          setSearchParams(next, { replace: true });
        }
      } catch (err) {
        if (active) {
          setErrorMsg(
            err instanceof Error
              ? err.message
              : "Không thể khởi tạo dự thảo văn bản.",
          );
        }
      }
    }
    void initDraft();
    return () => {
      active = false;
    };
  }, [spec?.slug, draftIdParam, ctx.currentUser?.email, ctx.activeTenantSlug]);

  useEffect(() => {
    if (!draft || saveStatus !== "unsaved") return;
    if (autosaveTimerRef.current) {
      clearTimeout(autosaveTimerRef.current);
    }
    autosaveTimerRef.current = setTimeout(() => {
      void persistChanges(title, content);
    }, 900);
    return () => {
      if (autosaveTimerRef.current) {
        clearTimeout(autosaveTimerRef.current);
      }
    };
  }, [draft?.id, title, content, saveStatus]);

  async function persistChanges(nextTitle: string, nextContent: string) {
    if (!draft) return;
    if (autosaveTimerRef.current) {
      clearTimeout(autosaveTimerRef.current);
      autosaveTimerRef.current = null;
    }
    setSaveStatus("saving");
    try {
      const res = await apiRequest<{
        draft: Nd30DraftItem;
        audit: AuditReport;
      }>(`/api/soan-thao/drafts/${draft.id}`, {
        method: "PATCH",
        body: { title: nextTitle, content: nextContent },
      });
      setDraft(res.draft);
      setAudit(res.audit);
      setSaveStatus("saved");
    } catch {
      setSaveStatus("idle");
    }
  }

  async function handleExportDocx() {
    if (!draft) return;
    setErrorMsg("");
    try {
      await persistChanges(title, content);
      const { blob } = await fetchBinaryBlob(
        `/api/soan-thao/drafts/${draft.id}/export-docx`,
      );
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${draft.doc_slug}-${draft.id}.docx`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Không thể xuất tệp DOCX.",
      );
    }
  }

  async function handlePublishOutgoing() {
    if (!draft) return;
    setErrorMsg("");
    setPublishNotice("");
    try {
      await persistChanges(title, content);
      const res = await apiRequest<{
        draft: Nd30DraftItem;
        outgoing_document: OutgoingDocItem;
      }>(`/api/soan-thao/drafts/${draft.id}/publish-outgoing`, {
        method: "POST",
      });
      setDraft(res.draft);
      setPublishNotice(
        `Đã lưu vào Văn bản đi (#${res.outgoing_document.id}). Đang mở chi tiết…`,
      );
      setTimeout(() => {
        navigate(`/van-ban/di/${res.outgoing_document.id}`);
      }, 600);
    } catch (err) {
      setErrorMsg(
        err instanceof Error
          ? err.message
          : "Không thể lưu vào Sổ văn bản đi.",
      );
    }
  }

  async function handleRunCopilot(promptText: string) {
    if (!draft || !promptText.trim() || copilotBusy) return;
    setCopilotBusy(true);
    setErrorMsg("");
    setCopilotLog((prev) => [...prev, { role: "user", text: promptText.trim() }]);
    setInstruction("");
    try {
      const res = await apiRequest<{
        draft: Nd30DraftItem;
        audit: AuditReport;
        copilot_message: string;
      }>(`/api/soan-thao/drafts/${draft.id}/copilot`, {
        method: "POST",
        body: {
          instruction: promptText.trim(),
          reference_file_text: refFileText,
        },
      });
      setDraft(res.draft);
      setContent(res.draft.content);
      setAudit(res.audit);
      setPreviewVersion((v) => v + 1);
      setCopilotLog((prev) => [
        ...prev,
        { role: "assistant", text: res.copilot_message },
      ]);
    } catch (err) {
      setErrorMsg(
        err instanceof Error
          ? err.message
          : "Trợ lý AI soạn thảo không thể thực hiện yêu cầu.",
      );
    } finally {
      setCopilotBusy(false);
    }
  }

  async function handleAttachRefFile(file: File | null) {
    if (!file) return;
    setRefFileName(file.name);
    setErrorMsg("");
    try {
      const fd = new FormData();
      fd.append("file", file);
      const res = await apiMultipartRequest<{
        filename: string;
        extracted_text: string;
        warnings: string[];
      }>("/api/soan-thao/extract-reference", fd);
      setRefFileText(res.extracted_text || "");
    } catch (err) {
      setRefFileName("");
      setRefFileText("");
      setErrorMsg(
        err instanceof Error
          ? err.message
          : "Không thể trích xuất văn bản căn cứ đính kèm.",
      );
    }
  }

  if (!spec) {
    return (
      <div className="p-8 max-w-xl mx-auto text-center space-y-4">
        <div className="rounded-2xl border border-[#E5E7EB] bg-white p-8 space-y-3">
          <h1 className="text-base font-bold text-[#111827]">
            Không tìm thấy mẫu văn bản
          </h1>
          <p className="text-xs text-[#4B5563]">
            Đường dẫn mẫu văn bản không thuộc danh mục 15 thể loại chuẩn Nghị định 30/2020/NĐ-CP.
          </p>
          <Link
            to="/van-ban/soan-thao"
            className="inline-flex items-center gap-1.5 rounded-lg bg-[#004B8F] px-4 py-2 text-xs font-semibold text-white"
          >
            <ArrowLeft aria-hidden="true" className="h-3.5 w-3.5" />
            Về danh mục 15 mẫu văn bản
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="flex flex-col h-[calc(100dvh-4rem)] bg-[#F3F4F6] overflow-hidden">
      {/* Top Action Bar */}
      <header className="shrink-0 bg-white border-b border-[#E5E7EB] px-4 py-2.5 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 min-w-0 flex-1">
          <Link
            to="/van-ban/soan-thao"
            className="inline-flex items-center gap-1 rounded-lg border border-[#E5E7EB] px-2.5 py-1.5 text-xs font-semibold text-[#374151] hover:bg-[#F9FAFB]"
          >
            <ArrowLeft aria-hidden="true" className="h-3.5 w-3.5" />
            Quay lại
          </Link>
          <Badge className="bg-[#EBF4FC] text-[#004B8F] border border-[#004B8F]/25 text-xs shrink-0">
            {spec.doc_type}
          </Badge>
          <Input
            id="editor-draft-title"
            aria-label="Tiêu đề trích yếu dự thảo"
            value={title}
            onChange={(e) => {
              setTitle(e.target.value);
              setSaveStatus("unsaved");
            }}
            onBlur={() => void persistChanges(title, content)}
            className="max-w-md h-8 text-xs font-semibold bg-[#F9FAFB] border-[#E5E7EB]"
          />
          <span className="text-[11px] font-mono text-[#15803D] shrink-0">
            {saveStatus === "saving"
              ? "Đang lưu…"
              : saveStatus === "unsaved"
                ? "Chưa lưu…"
                : "Đã lưu"}
          </span>
        </div>

        <div className="flex items-center gap-1.5 flex-wrap">
          <Button
            type="button"
            size="sm"
            variant="outline"
            onClick={() => window.print()}
            className="h-8 text-xs border-[#E5E7EB]"
          >
            <Printer aria-hidden="true" className="h-3.5 w-3.5 mr-1" />
            Xuất PDF
          </Button>
          <Button
            type="button"
            size="sm"
            variant="outline"
            disabled={!draft}
            onClick={() => void handleExportDocx()}
            className="h-8 text-xs border-[#E5E7EB]"
          >
            <Download aria-hidden="true" className="h-3.5 w-3.5 mr-1 text-[#004B8F]" />
            Xuất DOCX
          </Button>
          <Button
            type="button"
            size="sm"
            disabled={!draft}
            onClick={() => void handlePublishOutgoing()}
            className="h-8 text-xs bg-[#004B8F] hover:bg-[#003B73] text-white font-semibold"
          >
            <FileOutput aria-hidden="true" className="h-3.5 w-3.5 mr-1" />
            Lưu vào văn bản đi
          </Button>
          <Button
            type="button"
            size="sm"
            variant="outline"
            onClick={() => setAiPanelOpen((v) => !v)}
            className="h-8 text-xs border-purple-200 bg-purple-50 text-[#6D28D9] font-semibold"
          >
            <Sparkles aria-hidden="true" className="h-3.5 w-3.5 mr-1" />
            AI Copilot
          </Button>
        </div>
      </header>

      {(errorMsg || publishNotice) && (
        <div
          role="status"
          className={`px-4 py-2 text-xs font-medium border-b ${
            errorMsg
              ? "bg-red-50 text-[#B91C1C] border-red-200"
              : "bg-emerald-50 text-[#15803D] border-emerald-200"
          }`}
        >
          {errorMsg || publishNotice}
        </div>
      )}

      {/* Split Pane Body */}
      <div className="flex-1 flex flex-col lg:flex-row min-h-0 overflow-hidden">
        {/* Left Pane: A4 Formatting Bar + DocumentPaperSheet + 5-Criteria Audit */}
        <div className="flex-1 overflow-y-auto p-4 space-y-4">
          {/* Formatting & Clerical Authority Toolbar */}
          <div className="rounded-xl border border-[#E5E7EB] bg-white px-3.5 py-2 flex flex-wrap items-center justify-between gap-2 text-xs">
            <div className="flex items-center gap-2 flex-wrap">
              <Badge variant="outline" className="font-serif text-xs border-[#E5E7EB]">
                Times New Roman
              </Badge>
              <Badge variant="outline" className="font-mono text-xs border-[#E5E7EB]">
                14pt · Khổ A4
              </Badge>
              <button
                type="button"
                onClick={() => {
                  const next = applyAuthoritySignerOverride(content, "ubnd");
                  setContent(next);
                  void persistChanges(title, next);
                }}
                className="px-2.5 py-1 rounded border border-[#E5E7EB] hover:bg-[#F3F4F6] font-medium"
              >
                Ký TM. UBND
              </button>
              <button
                type="button"
                onClick={() => {
                  const next = applyAuthoritySignerOverride(content, "chu_tich");
                  setContent(next);
                  void persistChanges(title, next);
                }}
                className="px-2.5 py-1 rounded border border-[#E5E7EB] hover:bg-[#F3F4F6] font-medium"
              >
                Ký Chủ tịch
              </button>
            </div>

            {audit && (
              <div className="flex items-center gap-2">
                <ShieldCheck aria-hidden="true" className="h-4 w-4 text-[#15803D]" />
                <span className="font-bold tabular-nums text-[#111827]">
                  Điểm NĐ30: {audit.score}/100
                </span>
              </div>
            )}
          </div>

          <DocumentPaperSheet
            value={content}
            onChange={(nextText) => {
              setContent(nextText);
              setSaveStatus("unsaved");
            }}
            previewVersion={previewVersion}
            actions={
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() => void persistChanges(title, content)}
                className="h-7 text-xs"
              >
                <CheckCircle2 aria-hidden="true" className="h-3.5 w-3.5 mr-1 text-[#15803D]" />
                Lưu & Kiểm định lại
              </Button>
            }
          />

          {/* 5-Criteria NĐ30 Audit Summary */}
          {audit && (
            <section className="rounded-xl border border-[#E5E7EB] bg-white p-4 space-y-3 text-xs">
              <div className="flex items-center justify-between gap-3">
                <span className="font-bold text-[#111827]">
                  Kiểm định 5 tiêu chí thể thức & pháp lý Nghị định 30/2020/NĐ-CP
                </span>
                <span className="font-mono font-bold tabular-nums text-[#004B8F]">
                  {audit.score}/100
                </span>
              </div>
              <Progress
                aria-label="Điểm chuẩn hóa thể thức Nghị định 30"
                value={audit.score}
                className="h-2"
              />
              <div className="grid grid-cols-1 md:grid-cols-5 gap-2">
                {audit.criteria.map((c) => (
                  <div
                    key={c.id}
                    className="rounded-lg border border-[#E5E7EB] bg-[#F9FAFB] p-2.5 space-y-1"
                  >
                    <div className="flex items-center justify-between gap-1">
                      <span className="font-bold text-[#111827] text-[11px]">
                        {c.name}
                      </span>
                    </div>
                    <Badge
                      variant="outline"
                      className={
                        c.status === "dat"
                          ? "border-emerald-300 bg-emerald-50 text-[#15803D] text-[10px]"
                          : c.status === "can_ra_soat"
                            ? "border-amber-300 bg-amber-50 text-[#A16207] text-[10px]"
                            : "border-red-300 bg-red-50 text-[#B91C1C] text-[10px]"
                      }
                    >
                      {formatAuditStatusLabel(c.status)}
                    </Badge>
                    <p className="text-[11px] text-[#4B5563] line-clamp-3">
                      {c.detail}
                    </p>
                  </div>
                ))}
              </div>
            </section>
          )}
        </div>

        {/* Right Rail: AI Copilot */}
        {aiPanelOpen && (
          <aside
            aria-label="Trợ lý AI soạn thảo văn bản"
            className="w-full lg:w-96 shrink-0 border-t lg:border-t-0 lg:border-l border-[#E5E7EB] bg-white flex flex-col max-h-[42vh] lg:max-h-none"
          >
            <div className="p-3.5 border-b border-[#E5E7EB] space-y-1">
              <div className="flex items-center gap-1.5 text-xs font-bold text-[#6D28D9]">
                <Sparkles aria-hidden="true" className="h-4 w-4" />
                <span>Trợ lý AI soạn thảo văn bản</span>
              </div>
              <p className="text-[11px] text-[#6B7280]">
                Ra lệnh bổ sung điều khoản, chuẩn hóa văn phong hành chính mà không làm xô lệch Quốc hiệu – Tiêu ngữ – Nơi nhận.
              </p>
            </div>

            <div className="flex-1 overflow-y-auto p-3 space-y-2.5 text-xs">
              <div className="flex flex-wrap gap-1.5">
                {[
                  "Bổ sung điều khoản phân công rõ tiến độ và đơn vị phối hợp",
                  "Chuẩn hóa lại văn phong trang trọng, chặt chẽ theo NĐ30",
                  "Bổ sung yêu cầu báo cáo kết quả định kỳ về Văn phòng HĐND & UBND",
                ].map((chip) => (
                  <button
                    key={chip}
                    type="button"
                    disabled={copilotBusy || !draft}
                    onClick={() => void handleRunCopilot(chip)}
                    className="text-left rounded-lg border border-[#E5E7EB] bg-[#F9FAFB] hover:border-[#6D28D9]/40 px-2.5 py-1.5 text-[11px] text-[#374151]"
                  >
                    + {chip}
                  </button>
                ))}
              </div>

              {refFileName && (
                <div className="rounded-lg border border-[#004B8F]/20 bg-[#EBF4FC] px-2.5 py-1.5 text-[11px] text-[#004B8F] font-medium">
                  Căn cứ đính kèm: {refFileName}
                </div>
              )}

              {copilotLog.map((entry, idx) => (
                <div
                  key={idx}
                  className={
                    entry.role === "user"
                      ? "ml-6 rounded-xl bg-[#004B8F] text-white px-3 py-2"
                      : "mr-4 rounded-xl border border-[#E5E7EB] bg-[#F9FAFB] px-3 py-2 text-[#111827]"
                  }
                >
                  {entry.text}
                </div>
              ))}
            </div>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (instruction.trim()) void handleRunCopilot(instruction);
              }}
              className="p-3 border-t border-[#E5E7EB] space-y-2"
            >
              <input
                ref={refInputRef}
                id="copilot-ref-file"
                aria-label="Đính kèm văn bản căn cứ cho AI Copilot"
                type="file"
                accept=".txt,.md,.csv,.docx,.pdf,.xlsx"
                className="hidden"
                onChange={(e) => {
                  const chosen = e.target.files?.[0] ?? null;
                  e.target.value = "";
                  void handleAttachRefFile(chosen);
                }}
              />
              <div className="flex items-end gap-1.5">
                <button
                  type="button"
                  onClick={() => refInputRef.current?.click()}
                  aria-label="Đính kèm tệp căn cứ"
                  className="h-9 w-9 shrink-0 flex items-center justify-center rounded-lg border border-[#E5E7EB] text-[#4B5563] hover:bg-[#F3F4F6]"
                >
                  <Paperclip aria-hidden="true" className="h-4 w-4" />
                </button>
                <Textarea
                  id="copilot-instruction-input"
                  aria-label="Yêu cầu AI chỉnh sửa dự thảo"
                  rows={2}
                  value={instruction}
                  onChange={(e) => setInstruction(e.target.value)}
                  placeholder="Nhập yêu cầu viết/sửa điều khoản…"
                  className="resize-none text-xs bg-[#F9FAFB] border-[#E5E7EB]"
                />
                <Button
                  type="submit"
                  disabled={!instruction.trim() || copilotBusy || !draft}
                  aria-label="Gửi lệnh cho Trợ lý AI soạn thảo"
                  className="h-9 w-9 shrink-0 p-0 bg-[#6D28D9] hover:bg-[#5B21B6] text-white rounded-lg"
                >
                  <ArrowUp aria-hidden="true" className="h-4 w-4" />
                </Button>
              </div>
            </form>
          </aside>
        )}
      </div>
    </div>
  );
}
