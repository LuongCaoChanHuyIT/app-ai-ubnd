import { useEffect, useState, ViewTransition } from "react";
import { Link, useOutletContext, useParams } from "react-router";
import {
  Archive,
  ArrowLeft,
  Ban,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Hash,
  RotateCcw,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import {
  apiRequest,
  type OutgoingAiSummary,
  type OutgoingDocItem,
  type WorkspaceOutletContext,
} from "~/lib/api";
import { DocumentCommentsAndHistory } from "~/components/workspace/document-comments-history";
import { ModuleHeader } from "~/components/workspace/module-surface";
import { DocumentPaperSheet } from "~/components/workspace/nd30-paper";
import { Badge } from "~/components/ui/badge";
import { Button } from "~/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "~/components/ui/dialog";
import { Input } from "~/components/ui/input";
import { Textarea } from "~/components/ui/textarea";

export function meta() {
  return [{ title: "Chi tiết Văn bản đi | Workspace - Trợ lý cơ sở" }];
}

const OUTGOING_STATUS_BADGES: Record<string, { label: string; cls: string }> = {
  du_thao: { label: "Dự thảo", cls: "bg-slate-100 text-[#374151] border border-slate-300" },
  cho_ky: { label: "Chờ ký duyệt", cls: "bg-amber-50 text-[#A16207] border border-amber-200" },
  cho_phat_hanh: { label: "Chờ phát hành", cls: "bg-[#EBF4FC] text-[#004B8F] border border-[#004B8F]/25" },
  hoan_thanh: { label: "Đã phát hành", cls: "bg-emerald-50 text-[#15803D] border border-emerald-200" },
  tra_lai: { label: "Đã trả lại", cls: "bg-rose-50 text-[#B91C1C] border border-rose-200" },
  luu_tru: { label: "Đã lưu kho", cls: "bg-slate-100 text-[#4B5563] border border-slate-300" },
  thu_hoi: { label: "Đã thu hồi", cls: "bg-red-100 text-[#B91C1C] border border-red-300" },
};

export default function VbDiDetailPage() {
  const { docId } = useParams();
  const ctx = useOutletContext<WorkspaceOutletContext>();
  const [doc, setDoc] = useState<OutgoingDocItem | null>(null);
  const [aiSummary, setAiSummary] = useState<OutgoingAiSummary | null>(null);
  const [summaryOpen, setSummaryOpen] = useState(true);
  const [issueNum, setIssueNum] = useState("");
  const [suggestedNum, setSuggestedNum] = useState("");
  const [signer, setSigner] = useState("");
  const [saving, setSaving] = useState(false);
  const [actionBusy, setActionBusy] = useState(false);
  const [fetchingNext, setFetchingNext] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [statusNotice, setStatusNotice] = useState("");

  const [reasonMode, setReasonMode] = useState<"return" | "recall" | null>(null);
  const [reasonText, setReasonText] = useState("");
  const [dialogError, setDialogError] = useState("");
  const [historyRefreshKey, setHistoryRefreshKey] = useState(0);

  const canLeaderApprove =
    ctx.currentUser?.role === "owner" ||
    ["super_admin", "ward_admin", "agency_leader"].includes(ctx.currentUser?.rbac_role || "");

  const canApproveReturn =
    canLeaderApprove || ctx.currentUser?.rbac_role === "dept_head";

  const canManageLifecycle =
    canApproveReturn || ctx.currentUser?.rbac_role === "clerk";

  async function fetchNextIssueNumber(
    docType: string,
    departmentId: string,
    agencyId: string,
    applyImmediately = false,
  ) {
    setFetchingNext(true);
    try {
      const qs = new URLSearchParams({
        doc_type: docType || "Công văn",
        department_id: departmentId || "VP",
        agency_id: agencyId || "UBND",
      });
      const res = await apiRequest<{
        suggested_issue_number: string;
        next_seq: number;
        year: number;
      }>(`/api/van-ban/di/next-number?${qs.toString()}`);
      setSuggestedNum(res.suggested_issue_number);
      if (applyImmediately) {
        setIssueNum(res.suggested_issue_number);
      }
    } catch {
      // ignore suggestion fetch errors
    } finally {
      setFetchingNext(false);
    }
  }

  async function loadDetail() {
    if (!docId) return;
    setErrorMsg("");
    try {
      const [res, sumRes] = await Promise.all([
        apiRequest<{ document: OutgoingDocItem }>(`/api/van-ban/di/${docId}`),
        apiRequest<OutgoingAiSummary>(`/api/van-ban/di/${docId}/ai-summary`).catch(() => null),
      ]);
      setDoc(res.document);
      setAiSummary(sumRes);
      setIssueNum(res.document.issue_number || "");
      setSigner(res.document.signer || "");
      if (!res.document.issue_number) {
        void fetchNextIssueNumber(
          res.document.doc_type,
          res.document.department_id,
          res.document.agency_id,
          false,
        );
      }
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Không thể mở văn bản đi.",
      );
    }
  }

  useEffect(() => {
    void loadDetail();
  }, [docId, ctx.currentUser?.email, ctx.activeTenantSlug]);

  async function handleIssueNumber(e: React.FormEvent) {
    e.preventDefault();
    if (!docId || saving) return;
    setSaving(true);
    setErrorMsg("");
    setStatusNotice("");
    try {
      const res = await apiRequest<{ document: OutgoingDocItem }>(
        `/api/van-ban/di/${docId}`,
        {
          method: "PATCH",
          body: {
            issue_number: issueNum.trim(),
            signer: signer.trim(),
            status: issueNum.trim() ? "hoan_thanh" : "cho_ky",
          },
        },
      );
      setDoc(res.document);
      setHistoryRefreshKey((k) => k + 1);
      setStatusNotice("Đã cập nhật số phát hành văn bản đi.");
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Không thể cấp số phát hành.",
      );
    } finally {
      setSaving(false);
    }
  }

  async function handleLeaderApprove() {
    if (!docId || actionBusy) return;
    setActionBusy(true);
    setErrorMsg("");
    setStatusNotice("");
    try {
      const res = await apiRequest<{ document: OutgoingDocItem }>(
        `/api/van-ban/di/${docId}/leader-approve`,
        { method: "POST", body: { note: "Lãnh đạo đồng ý duyệt ký phát hành" } },
      );
      setDoc(res.document);
      setHistoryRefreshKey((k) => k + 1);
      setStatusNotice("Đã duyệt ký văn bản đi — chuyển Văn thư cấp số phát hành.");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Không thể duyệt ký văn bản.");
    } finally {
      setActionBusy(false);
    }
  }

  async function handleArchive() {
    if (!docId || actionBusy) return;
    setActionBusy(true);
    setErrorMsg("");
    setStatusNotice("");
    try {
      const res = await apiRequest<{ document: OutgoingDocItem }>(
        `/api/van-ban/di/${docId}/archive`,
        { method: "POST" },
      );
      setDoc(res.document);
      setHistoryRefreshKey((k) => k + 1);
      setStatusNotice("Đã chuyển văn bản vào trạng thái Lưu kho.");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Không thể lưu trữ văn bản.");
    } finally {
      setActionBusy(false);
    }
  }

  async function handleSubmitReason(e: React.FormEvent) {
    e.preventDefault();
    if (!docId || !reasonMode || !reasonText.trim() || actionBusy) return;
    setActionBusy(true);
    setDialogError("");
    setErrorMsg("");
    setStatusNotice("");
    try {
      const endpoint =
        reasonMode === "return"
          ? `/api/van-ban/di/${docId}/return`
          : `/api/van-ban/di/${docId}/recall`;
      const res = await apiRequest<{ document: OutgoingDocItem }>(endpoint, {
        method: "POST",
        body: { reason: reasonText.trim() },
      });
      setDoc(res.document);
      setHistoryRefreshKey((k) => k + 1);
      setStatusNotice(
        reasonMode === "return"
          ? "Đã trả lại dự thảo cho chuyên viên chỉnh sửa."
          : "Đã ban hành lệnh thu hồi văn bản đi.",
      );
      setReasonMode(null);
      setReasonText("");
    } catch (err) {
      setDialogError(err instanceof Error ? err.message : "Không thực hiện được thao tác.");
    } finally {
      setActionBusy(false);
    }
  }

  return (
    <ViewTransition>
      <div className="space-y-5">
        <ModuleHeader.Root>
          <ModuleHeader.Content>
            <ModuleHeader.Eyebrow>
              VĂN BẢN ĐI · TRANG GIẤY NGHỊ ĐỊNH 30 & CẤP SỐ PHÁT HÀNH
            </ModuleHeader.Eyebrow>
            <ModuleHeader.Title>
              {doc ? doc.title : "Chi tiết văn bản đi"}
            </ModuleHeader.Title>
          </ModuleHeader.Content>
          <ModuleHeader.Actions>
            {doc && (
              <Badge className={OUTGOING_STATUS_BADGES[doc.status]?.cls || "bg-slate-100 text-[#374151]"}>
                {OUTGOING_STATUS_BADGES[doc.status]?.label || doc.status}
              </Badge>
            )}
            <Link
              to="/van-ban/di"
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#E5E7EB] bg-white px-3 py-2 text-xs font-semibold text-[#111827]"
            >
              <ArrowLeft aria-hidden="true" className="h-4 w-4" />
              Sổ văn bản đi
            </Link>
          </ModuleHeader.Actions>
        </ModuleHeader.Root>

        {errorMsg && (
          <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-[#B91C1C]">
            {errorMsg}
          </div>
        )}
        {statusNotice && (
          <div role="status" className="rounded-xl border border-[#CFE3F7] bg-[#EBF4FC] px-4 py-2.5 text-xs text-[#001E3A]">
            {statusNotice}
          </div>
        )}

        {/* AI Executive Summary Card for Signer */}
        {aiSummary && (
          <section className="rounded-xl border border-[#CFE3F7] bg-[#F8FBFF] text-xs overflow-hidden">
            <button
              type="button"
              onClick={() => setSummaryOpen((v) => !v)}
              className="flex w-full items-center justify-between gap-2 px-4 py-3 text-left font-bold text-[#004B8F] hover:bg-[#EBF4FC]/70 transition-colors"
            >
              <span className="inline-flex items-center gap-2">
                <Sparkles aria-hidden="true" className="h-4 w-4" />
                <span>AI Tóm tắt chờ ký</span>
                <Badge className="bg-white text-[#004B8F] border border-[#CFE3F7] font-mono tabular-nums text-[10.5px]">
                  NĐ 30: {aiSummary.audit_score}/100
                </Badge>
              </span>
              {summaryOpen ? (
                <ChevronDown aria-hidden="true" className="h-4 w-4" />
              ) : (
                <ChevronRight aria-hidden="true" className="h-4 w-4" />
              )}
            </button>
            {summaryOpen && (
              <div className="border-t border-[#CFE3F7] px-4 py-3 space-y-2.5 bg-white/80">
                <p className="font-semibold text-[#111827]">{aiSummary.purpose}</p>
                <p className="text-[#4B5563]">
                  <span className="font-semibold text-[#111827]">Phạm vi nơi nhận: </span>
                  {aiSummary.recipient_scope}
                </p>
                {aiSummary.legal_bases.length > 0 && (
                  <div className="space-y-1">
                    <p className="font-semibold text-[#111827]">Căn cứ pháp lý trích yếu:</p>
                    <ul className="list-disc pl-5 space-y-0.5 text-[#374151]">
                      {aiSummary.legal_bases.map((b, i) => (
                        <li key={i}>{b}</li>
                      ))}
                    </ul>
                  </div>
                )}
                {aiSummary.key_points.length > 0 && (
                  <div className="space-y-1">
                    <p className="font-semibold text-[#111827]">Nội dung trọng tâm:</p>
                    <ul className="list-disc pl-5 space-y-0.5 text-[#374151]">
                      {aiSummary.key_points.map((pt, i) => (
                        <li key={i}>{pt}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            )}
          </section>
        )}

        {doc && (
          <>
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
              <div className="lg:col-span-8">
                <DocumentPaperSheet.Canvas text={doc.content} />
              </div>

              <div className="lg:col-span-4 space-y-4">
                <form
                  onSubmit={(e) => void handleIssueNumber(e)}
                  className="rounded-xl border border-[#E5E7EB] bg-white p-4 space-y-3 text-xs h-fit"
                >
                  <h3 className="text-sm font-bold text-[#111827]">
                    Cấp số phát hành
                  </h3>
                  {doc.return_reason && (
                    <div className="rounded-lg border border-rose-200 bg-rose-50 px-2.5 py-2 text-[#B91C1C]">
                      <strong>Lý do trả lại:</strong> {doc.return_reason}
                    </div>
                  )}
                  {doc.recall_reason && (
                    <div className="rounded-lg border border-red-300 bg-red-50 px-2.5 py-2 text-[#B91C1C]">
                      <strong>Lý do thu hồi:</strong> {doc.recall_reason}
                    </div>
                  )}
                  {doc.incoming_doc_id && (
                    <div className="flex items-center justify-between gap-2 rounded-lg border border-[#E5E7EB] bg-[#F9FAFB] px-2.5 py-2">
                      <span className="text-[#4B5563]">Hồ sơ phúc đáp:</span>
                      <Link
                        to={`/van-ban/den/${doc.incoming_doc_id}`}
                        className="font-mono font-bold tabular-nums text-[#004B8F] hover:underline"
                      >
                        Văn bản đến #{doc.incoming_doc_id}
                      </Link>
                    </div>
                  )}
                  {doc.task_id && (
                    <div className="flex items-center justify-between gap-2 rounded-lg border border-[#E5E7EB] bg-[#F9FAFB] px-2.5 py-2">
                      <span className="text-[#4B5563]">Nhiệm vụ liên kết:</span>
                      <Link
                        to="/van-ban/cong-viec"
                        className="font-mono font-bold tabular-nums text-[#004B8F] hover:underline"
                      >
                        Công việc #{doc.task_id}
                      </Link>
                    </div>
                  )}
                  <div className="space-y-1">
                    <div className="flex items-center justify-between gap-2">
                      <label htmlFor="di-issue-num" className="font-semibold">
                        Số và ký hiệu chính thức
                      </label>
                      <button
                        type="button"
                        disabled={fetchingNext}
                        onClick={() => {
                          if (suggestedNum && !issueNum) {
                            setIssueNum(suggestedNum);
                          } else if (doc) {
                            void fetchNextIssueNumber(
                              doc.doc_type,
                              doc.department_id,
                              doc.agency_id,
                              true,
                            );
                          }
                        }}
                        className="inline-flex items-center gap-1 rounded border border-[#004B8F]/30 bg-[#EBF4FC] px-2 py-0.5 text-[11px] font-semibold text-[#004B8F] hover:bg-[#CFE3F7] transition-colors"
                      >
                        <Hash aria-hidden="true" className="h-3 w-3" />
                        Lấy số tự động
                      </button>
                    </div>
                    <Input
                      id="di-issue-num"
                      value={issueNum}
                      onChange={(e) => setIssueNum(e.target.value)}
                      placeholder={
                        suggestedNum
                          ? `Gợi ý số kế tiếp: ${suggestedNum}`
                          : "Ví dụ: 419/UBND-VP"
                      }
                    />
                    {suggestedNum && !issueNum && (
                      <div className="pt-0.5">
                        <Badge
                          variant="outline"
                          className="font-mono tabular-nums text-[11px] border-[#E5E7EB]"
                        >
                          Số kế tiếp khả dụng: {suggestedNum}
                        </Badge>
                      </div>
                    )}
                  </div>
                  <div className="space-y-1">
                    <label htmlFor="di-signer" className="font-semibold">
                      Người ký ban hành
                    </label>
                    <Input
                      id="di-signer"
                      value={signer}
                      onChange={(e) => setSigner(e.target.value)}
                      placeholder="Chủ tịch UBND Phường"
                    />
                  </div>
                  <Button
                    type="submit"
                    disabled={saving || !canManageLifecycle || doc.status === "thu_hoi" || doc.status === "luu_tru" ||
                      (Boolean(issueNum.trim()) && !canLeaderApprove && !doc.approved_by)}
                    className="w-full bg-[#15803D] hover:bg-[#166534] text-white font-semibold"
                  >
                    <CheckCircle2 aria-hidden="true" className="h-3.5 w-3.5 mr-1.5" />
                    {saving ? "Đang lưu…" : "Xác nhận cấp số & phát hành"}
                  </Button>
                </form>

                {/* Lifecycle Actions Card */}
                {canManageLifecycle && (
                  <section className="rounded-xl border border-[#E5E7EB] bg-white p-4 space-y-2.5 text-xs">
                    <h3 className="text-sm font-bold text-[#111827]">
                      Luân chuyển & Kiểm soát văn bản đi
                    </h3>
                    <div className="grid grid-cols-1 gap-2">
                      {canLeaderApprove &&
                        !["cho_phat_hanh", "thu_hoi", "hoan_thanh", "luu_tru"].includes(doc.status) && (
                          <Button
                            type="button"
                            size="sm"
                            disabled={actionBusy}
                            onClick={() => void handleLeaderApprove()}
                            className="w-full justify-center gap-1.5 bg-[#004B8F] hover:bg-[#003B73] text-white text-xs"
                          >
                            <ShieldCheck aria-hidden="true" className="h-3.5 w-3.5" />
                            Lãnh đạo duyệt
                          </Button>
                        )}
                      {canApproveReturn && doc.status !== "thu_hoi" && doc.status !== "hoan_thanh" && (
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          disabled={actionBusy}
                          onClick={() => {
                            setReasonMode("return");
                            setReasonText("");
                            setDialogError("");
                          }}
                          className="w-full justify-center gap-1.5 border-amber-300 text-[#A16207] hover:bg-amber-50 text-xs"
                        >
                          <RotateCcw aria-hidden="true" className="h-3.5 w-3.5" />
                          Trả lại
                        </Button>
                      )}
                      {doc.status !== "luu_tru" && doc.status !== "thu_hoi" && (
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          disabled={actionBusy}
                          onClick={() => void handleArchive()}
                          className="w-full justify-center gap-1.5 border-[#E5E7EB] text-[#374151] hover:bg-[#F3F4F6] text-xs"
                        >
                          <Archive aria-hidden="true" className="h-3.5 w-3.5" />
                          Lưu trữ
                        </Button>
                      )}
                      {doc.status !== "thu_hoi" && (
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          disabled={actionBusy}
                          onClick={() => {
                            setReasonMode("recall");
                            setReasonText("");
                            setDialogError("");
                          }}
                          className="w-full justify-center gap-1.5 border-red-200 text-[#B91C1C] hover:bg-red-50 text-xs"
                        >
                          <Ban aria-hidden="true" className="h-3.5 w-3.5" />
                          Thu hồi
                        </Button>
                      )}
                    </div>
                  </section>
                )}
              </div>
            </div>

            <DocumentCommentsAndHistory
              docKind="di"
              docId={doc.id}
              currentUserEmail={ctx.currentUser?.email || ""}
              refreshKey={historyRefreshKey}
            />
          </>
        )}

        <Dialog
          open={Boolean(reasonMode)}
          onOpenChange={(o) => {
            if (!o) {
              setReasonMode(null);
              setDialogError("");
            }
          }}
        >
          <DialogContent className="sm:max-w-md bg-white border-[#E5E7EB]">
            <DialogHeader>
              <DialogTitle className="text-base font-bold text-[#111827]">
                {reasonMode === "return" ? "Trả lại dự thảo văn bản đi" : "Thu hồi văn bản đi"}
              </DialogTitle>
            </DialogHeader>
            <form onSubmit={(e) => void handleSubmitReason(e)} className="space-y-3 text-xs">
              {dialogError && (
                <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-[#B91C1C]">
                  {dialogError}
                </div>
              )}
              <div className="space-y-1">
                <label htmlFor="di-action-reason" className="font-semibold">
                  {reasonMode === "return" ? "Nội dung yêu cầu chỉnh sửa" : "Lý do thu hồi văn bản"}
                </label>
                <Textarea
                  id="di-action-reason"
                  rows={3}
                  value={reasonText}
                  onChange={(e) => setReasonText(e.target.value)}
                  placeholder="Nhập lý do chi tiết để lưu vào lịch sử xử lý…"
                  required
                />
              </div>
              <DialogFooter className="gap-2">
                <Button type="button" variant="outline" onClick={() => setReasonMode(null)}>
                  Hủy
                </Button>
                <Button
                  type="submit"
                  disabled={actionBusy || !reasonText.trim()}
                  className={
                    reasonMode === "recall"
                      ? "bg-[#B91C1C] hover:bg-rose-800 text-white"
                      : "bg-[#004B8F] hover:bg-[#003B73] text-white"
                  }
                >
                  {actionBusy ? "Đang xử lý…" : "Xác nhận"}
                </Button>
              </DialogFooter>
            </form>
          </DialogContent>
        </Dialog>
      </div>
    </ViewTransition>
  );
}
