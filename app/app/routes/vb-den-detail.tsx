import { useEffect, useState, ViewTransition } from "react";
import { Link, useOutletContext, useParams } from "react-router";
import {
  ArrowLeft,
  Ban,
  CheckCircle2,
  FilePenLine,
  Send,
  Sparkles,
  UserPlus,
} from "lucide-react";
import {
  apiRequest,
  type DelegateCandidateItem,
  type IncomingDocItem,
  type TaskV2Item,
  type WorkspaceOutletContext,
} from "~/lib/api";
import { validateInternalDueDate } from "~/lib/nd30-paper-helpers";
import { DocumentCommentsAndHistory } from "~/components/workspace/document-comments-history";
import { ModuleHeader } from "~/components/workspace/module-surface";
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
  return [{ title: "Chi tiết Văn bản đến | Workspace - Trợ lý cơ sở" }];
}

const INCOMING_STATUS_LABELS: Record<string, { label: string; badgeClass: string }> = {
  tiep_nhan: {
    label: "Mới tiếp nhận",
    badgeClass: "bg-slate-100 text-[#374151] border border-slate-300",
  },
  cho_phan_cong: {
    label: "Chờ phân công",
    badgeClass: "bg-amber-50 text-[#A16207] border border-amber-200",
  },
  da_phan_cong: {
    label: "Đã phân công",
    badgeClass: "bg-[#EBF4FC] text-[#004B8F] border border-[#004B8F]/25",
  },
  dang_xu_ly: {
    label: "Đang xử lý",
    badgeClass: "bg-blue-50 text-[#004B8F] border border-blue-200",
  },
  da_xu_ly: {
    label: "Đã xử lý",
    badgeClass: "bg-emerald-50 text-[#15803D] border border-emerald-200",
  },
  thu_hoi: {
    label: "Đã thu hồi",
    badgeClass: "bg-red-50 text-[#B91C1C] border border-red-200",
  },
};

export default function VbDenDetailPage() {
  const { docId } = useParams();
  const ctx = useOutletContext<WorkspaceOutletContext>();
  const [doc, setDoc] = useState<IncomingDocItem | null>(null);
  const [linkedTasks, setLinkedTasks] = useState<TaskV2Item[]>([]);
  const [candidates, setCandidates] = useState<DelegateCandidateItem[]>([]);
  const [suggestedInternalDue, setSuggestedInternalDue] = useState("");
  const [errorMsg, setErrorMsg] = useState("");
  const [statusNotice, setStatusNotice] = useState("");
  const [assigneeEmail, setAssigneeEmail] = useState("canbo.vp@ubnd.vn");
  const [deptId, setDeptId] = useState("VP");
  const [dueDate, setDueDate] = useState("");
  const [note, setNote] = useState("");
  const [needsReply, setNeedsReply] = useState(true);
  const [assigning, setAssigning] = useState(false);
  const [updatingStatus, setUpdatingStatus] = useState(false);

  // Intra-department delegation dialog state
  const [delegateTask, setDelegateTask] = useState<TaskV2Item | null>(null);
  const [delegateLead, setDelegateLead] = useState("");
  const [delegateCoords, setDelegateCoords] = useState("");
  const [delegateInternalDue, setDelegateInternalDue] = useState("");
  const [delegateNote, setDelegateNote] = useState("");
  const [delegating, setDelegating] = useState(false);
  const [dialogError, setDialogError] = useState("");
  const [historyRefreshKey, setHistoryRefreshKey] = useState(0);

  const canAssign =
    ctx.currentUser?.role === "owner" ||
    ["super_admin", "ward_admin", "agency_leader", "dept_head", "clerk"].includes(
      ctx.currentUser?.rbac_role || "",
    );

  const canDelegate =
    ctx.currentUser?.role === "owner" ||
    ["super_admin", "ward_admin", "agency_leader", "dept_head"].includes(
      ctx.currentUser?.rbac_role || "",
    );

  async function loadDetail() {
    if (!docId) return;
    setErrorMsg("");
    try {
      const res = await apiRequest<{
        document: IncomingDocItem;
        linked_tasks: TaskV2Item[];
      }>(`/api/van-ban/den/${docId}`);
      setDoc(res.document);
      setLinkedTasks(res.linked_tasks || []);
      setDueDate(res.document.due_date || "");
      if (res.document.department_id && res.document.department_id !== "ALL") {
        setDeptId(res.document.department_id);
      }
      if (canAssign) {
        const sug = await apiRequest<{
          due_date: string;
          suggested_internal_due_date: string;
          candidates: DelegateCandidateItem[];
        }>(`/api/van-ban/den/${docId}/delegate-suggestions`).catch(() => null);
        if (sug) {
          setCandidates(sug.candidates || []);
          setSuggestedInternalDue(sug.suggested_internal_due_date || "");
        }
      }
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Không thể mở văn bản đến.",
      );
    }
  }

  useEffect(() => {
    void loadDetail();
  }, [docId, ctx.currentUser?.email, ctx.activeTenantSlug]);

  async function handleAssign(e: React.FormEvent) {
    e.preventDefault();
    if (!docId || !assigneeEmail.trim() || assigning) return;
    setAssigning(true);
    setErrorMsg("");
    setStatusNotice("");
    try {
      await apiRequest(`/api/van-ban/den/${docId}/assign`, {
        method: "POST",
        body: {
          assignee_email: assigneeEmail.trim(),
          department_id: deptId,
          due_date: dueDate,
          priority: "cao",
          urgency: doc?.urgency || "thuong",
          needs_reply_doc: needsReply,
          note: note.trim(),
        },
      });
      setNote("");
      setStatusNotice("Đã phân công xử lý và thông báo cho cán bộ chủ trì.");
      setHistoryRefreshKey((k) => k + 1);
      await loadDetail();
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Phân công xử lý thất bại.",
      );
    } finally {
      setAssigning(false);
    }
  }

  async function handleDelegateSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!delegateTask || !delegateLead.trim() || delegating) return;
    const dueErr = validateInternalDueDate(delegateInternalDue, delegateTask.due_date);
    if (dueErr) {
      setDialogError(dueErr);
      return;
    }
    setDelegating(true);
    setDialogError("");
    setErrorMsg("");
    setStatusNotice("");
    try {
      const coords = delegateCoords
        .split(/[,;\s]+/)
        .map((s) => s.trim())
        .filter((s) => s.includes("@"));
      await apiRequest(`/api/van-ban/cong-viec/${delegateTask.id}/delegate`, {
        method: "POST",
        body: {
          lead_email: delegateLead.trim(),
          coordinator_emails: coords,
          internal_due_date: delegateInternalDue.trim(),
          note: delegateNote.trim(),
        },
      });
      setDelegateTask(null);
      setStatusNotice("Đã giao tiếp việc trong phòng cho chuyên viên phụ trách.");
      setHistoryRefreshKey((k) => k + 1);
      await loadDetail();
    } catch (err) {
      setDialogError(err instanceof Error ? err.message : "Không thể giao tiếp việc.");
    } finally {
      setDelegating(false);
    }
  }

  async function handlePatchStatus(nextStatus: "da_xu_ly" | "thu_hoi") {
    if (!docId || updatingStatus) return;
    setUpdatingStatus(true);
    setErrorMsg("");
    try {
      await apiRequest(`/api/van-ban/den/${docId}`, {
        method: "PATCH",
        body: { status: nextStatus },
      });
      setHistoryRefreshKey((k) => k + 1);
      await loadDetail();
    } catch (err) {
      setErrorMsg(
        err instanceof Error
          ? err.message
          : "Không thể cập nhật trạng thái văn bản đến.",
      );
    } finally {
      setUpdatingStatus(false);
    }
  }

  return (
    <ViewTransition>
      <div className="space-y-5">
        <ModuleHeader.Root>
          <ModuleHeader.Content>
            <ModuleHeader.Eyebrow>
              VĂN BẢN ĐẾN · HỒ SƠ CHI TIẾT & PHÂN CÔNG XỬ LÝ
            </ModuleHeader.Eyebrow>
            <ModuleHeader.Title>
              {doc ? `${doc.doc_number} — ${doc.title}` : "Chi tiết văn bản đến"}
            </ModuleHeader.Title>
          </ModuleHeader.Content>
          <ModuleHeader.Actions>
            <Link
              to="/van-ban/den"
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#E5E7EB] bg-white px-3 py-2 text-xs font-semibold text-[#111827]"
            >
              <ArrowLeft aria-hidden="true" className="h-4 w-4" />
              Quay lại
            </Link>
            {doc && (
              <Link
                to={`/van-ban/soan-thao/cong-van?incoming_doc_id=${doc.id}`}
                className="inline-flex items-center gap-1.5 rounded-lg bg-[#004B8F] hover:bg-[#003B73] px-3 py-2 text-xs font-semibold text-white"
              >
                <FilePenLine aria-hidden="true" className="h-4 w-4" />
                Soạn văn bản phúc đáp
              </Link>
            )}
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

        {doc && (
          <>
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 text-xs">
              <div className="lg:col-span-7 rounded-xl border border-[#E5E7EB] bg-white p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-[#E5E7EB]">
                  <div className="flex items-center gap-2">
                    <span className="text-[#6B7280]">Trạng thái sổ đến:</span>
                    <Badge
                      className={
                        INCOMING_STATUS_LABELS[doc.status]?.badgeClass ||
                        "bg-slate-100 text-[#374151]"
                      }
                    >
                      {INCOMING_STATUS_LABELS[doc.status]?.label || doc.status}
                    </Badge>
                  </div>
                  {canAssign && (
                    <div className="flex items-center gap-1.5 flex-wrap">
                      {doc.status !== "da_xu_ly" && doc.status !== "thu_hoi" && (
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          disabled={updatingStatus}
                          onClick={() => void handlePatchStatus("da_xu_ly")}
                          className="h-7 text-xs border-emerald-200 text-[#15803D] hover:bg-emerald-50"
                        >
                          <CheckCircle2 aria-hidden="true" className="h-3.5 w-3.5 mr-1" />
                          Đánh dấu đã xử lý
                        </Button>
                      )}
                      {doc.status !== "thu_hoi" && (
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          disabled={updatingStatus}
                          onClick={() => void handlePatchStatus("thu_hoi")}
                          className="h-7 text-xs border-red-200 text-[#B91C1C] hover:bg-red-50"
                        >
                          <Ban aria-hidden="true" className="h-3.5 w-3.5 mr-1" />
                          Thu hồi văn bản
                        </Button>
                      )}
                    </div>
                  )}
                </div>
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
                  <div>
                    <span className="text-[#6B7280]">Số đến: </span>
                    <span className="font-mono font-bold tabular-nums">#{doc.arrival_number}</span>
                  </div>
                  <div>
                    <span className="text-[#6B7280]">Cơ quan: </span>
                    <span className="font-semibold">{doc.issuer}</span>
                  </div>
                  <div>
                    <span className="text-[#6B7280]">Người ký: </span>
                    <span className="font-semibold">{doc.signer || "—"}</span>
                  </div>
                  <div>
                    <span className="text-[#6B7280]">Ngày ban hành: </span>
                    <span className="font-mono tabular-nums">{doc.issued_date}</span>
                  </div>
                  <div>
                    <span className="text-[#6B7280]">Ngày nhận: </span>
                    <span className="font-mono tabular-nums">{doc.received_date}</span>
                  </div>
                  <div>
                    <span className="text-[#6B7280]">Hạn xử lý: </span>
                    <span className="font-mono font-bold tabular-nums text-[#B91C1C]">
                      {doc.due_date || "—"}
                    </span>
                  </div>
                </div>
                <div className="rounded-lg bg-[#F9FAFB] border border-[#E5E7EB] p-3 whitespace-pre-wrap leading-relaxed text-[#111827]">
                  {doc.extracted_text || doc.title}
                </div>

                {linkedTasks.length > 0 && (
                  <div className="space-y-2 pt-2">
                    <h3 className="font-bold text-[#111827]">
                      Nhiệm vụ đã giao ({linkedTasks.length})
                    </h3>
                    {linkedTasks.map((t) => (
                      <div
                        key={t.id}
                        className="rounded-lg border border-[#E5E7EB] p-2.5 flex flex-wrap items-center justify-between gap-2"
                      >
                        <div className="min-w-0 space-y-0.5">
                          <p className="font-semibold text-[#111827]">{t.assignee}</p>
                          <p className="text-[11px] text-[#6B7280] tabular-nums">
                            Hạn: {t.due_date || "—"}
                            {t.internal_due_date ? ` · Hạn nội bộ: ${t.internal_due_date}` : ""}
                          </p>
                        </div>
                        <div className="flex items-center gap-1.5">
                          <Badge variant="outline">{t.workflow_stage}</Badge>
                          {canDelegate && t.workflow_stage !== "da_xong" && (
                            <Button
                              type="button"
                              size="sm"
                              variant="outline"
                              onClick={() => {
                                setDelegateTask(t);
                                setDelegateLead(candidates[0]?.email || "");
                                setDelegateCoords((t.coordinators || []).join(", "));
                                const rawPrefill =
                                  suggestedInternalDue || t.internal_due_date || t.due_date || "";
                                const clampedPrefill =
                                  t.due_date && rawPrefill && rawPrefill > t.due_date
                                    ? t.due_date
                                    : rawPrefill;
                                setDelegateInternalDue(clampedPrefill);
                                setDelegateNote(t.delegation_note || "");
                                setDialogError("");
                              }}
                              className="h-7 gap-1 border-[#004B8F]/30 text-[#004B8F] hover:bg-[#EBF4FC] text-[11px]"
                            >
                              <UserPlus aria-hidden="true" className="h-3 w-3" />
                              Giao tiếp trong phòng
                            </Button>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {canAssign && doc.status !== "thu_hoi" && (
                <form
                  onSubmit={(e) => void handleAssign(e)}
                  className="lg:col-span-5 rounded-xl border border-[#E5E7EB] bg-white p-4 space-y-3 h-fit"
                >
                  <h3 className="text-sm font-bold text-[#111827]">
                    Phân công xử lý
                  </h3>

                  {candidates.length > 0 && (
                    <div className="rounded-lg border border-[#CFE3F7] bg-[#F8FBFF] p-2.5 space-y-2">
                      <div className="flex items-center gap-1.5 text-[11px] font-semibold text-[#004B8F]">
                        <Sparkles aria-hidden="true" className="h-3.5 w-3.5" />
                        <span>AI gợi ý cán bộ theo lĩnh vực & tải việc</span>
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        {candidates.slice(0, 4).map((cand) => (
                          <button
                            key={cand.email}
                            type="button"
                            onClick={() => {
                              setAssigneeEmail(cand.email);
                              setDeptId(cand.department_id);
                            }}
                            className="rounded-md border border-[#CFE3F7] bg-white px-2 py-1 text-left text-[11px] text-[#111827] hover:border-[#004B8F] transition-colors"
                          >
                            <span className="font-semibold">{cand.full_name}</span>
                            <span className="text-[#4B5563] tabular-nums">
                              {cand.matches_field ? " · đúng lĩnh vực" : ""} · {cand.open_task_count} việc đang mở
                            </span>
                          </button>
                        ))}
                      </div>
                    </div>
                  )}

                  <div className="space-y-1">
                    <label htmlFor="asg-email" className="font-semibold">
                      Email cán bộ chủ trì
                    </label>
                    <Input
                      id="asg-email"
                      value={assigneeEmail}
                      onChange={(e) => setAssigneeEmail(e.target.value)}
                      required
                    />
                  </div>
                  <div className="grid grid-cols-2 gap-2.5">
                    <div className="space-y-1">
                      <label htmlFor="asg-dept" className="font-semibold">
                        Phòng ban
                      </label>
                      <Input
                        id="asg-dept"
                        value={deptId}
                        onChange={(e) => setDeptId(e.target.value)}
                      />
                    </div>
                    <div className="space-y-1">
                      <label htmlFor="asg-due" className="font-semibold">
                        Hạn xử lý
                      </label>
                      <Input
                        id="asg-due"
                        type="date"
                        value={dueDate}
                        onChange={(e) => setDueDate(e.target.value)}
                      />
                    </div>
                  </div>
                  <div className="space-y-1">
                    <label htmlFor="asg-note" className="font-semibold">
                      Ý kiến bút phê / chỉ đạo
                    </label>
                    <Textarea
                      id="asg-note"
                      rows={3}
                      value={note}
                      onChange={(e) => setNote(e.target.value)}
                      placeholder="Giao phòng chuyên môn chủ trì tham mưu…"
                    />
                  </div>
                  <label className="flex items-center gap-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={needsReply}
                      onChange={(e) => setNeedsReply(e.target.checked)}
                      className="rounded border-[#D1D5DB]"
                    />
                    <span>Yêu cầu dự thảo văn bản phúc đáp</span>
                  </label>
                  <Button
                    type="submit"
                    disabled={assigning}
                    className="w-full bg-[#004B8F] hover:bg-[#003B73] text-white font-semibold"
                  >
                    <Send aria-hidden="true" className="h-3.5 w-3.5 mr-1.5" />
                    {assigning ? "Đang chuyển giao…" : "Giao nhiệm vụ xử lý"}
                  </Button>
                </form>
              )}
            </div>

            <DocumentCommentsAndHistory
              docKind="den"
              docId={doc.id}
              currentUserEmail={ctx.currentUser?.email || ""}
              refreshKey={historyRefreshKey}
            />
          </>
        )}

        <Dialog
          open={Boolean(delegateTask)}
          onOpenChange={(o) => {
            if (!o) {
              setDelegateTask(null);
              setDialogError("");
            }
          }}
        >
          <DialogContent className="sm:max-w-md bg-white border-[#E5E7EB]">
            <DialogHeader>
              <DialogTitle className="text-base font-bold text-[#111827]">
                Giao tiếp trong phòng
              </DialogTitle>
            </DialogHeader>
            <form onSubmit={(e) => void handleDelegateSubmit(e)} className="space-y-3 text-xs">
              {dialogError && (
                <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-[#B91C1C]">
                  {dialogError}
                </div>
              )}
              <div className="space-y-1">
                <label htmlFor="del-lead" className="font-semibold">
                  Chuyên viên chủ trì (Email)
                </label>
                <Input
                  id="del-lead"
                  value={delegateLead}
                  onChange={(e) => setDelegateLead(e.target.value)}
                  required
                />
              </div>
              <div className="space-y-1">
                <label htmlFor="del-coords" className="font-semibold">
                  Chuyên viên phối hợp (cách nhau bằng dấu phẩy)
                </label>
                <Input
                  id="del-coords"
                  value={delegateCoords}
                  onChange={(e) => setDelegateCoords(e.target.value)}
                  placeholder="canbo1@ubnd.vn, canbo2@ubnd.vn"
                />
              </div>
              <div className="space-y-1">
                <label htmlFor="del-due" className="font-semibold">
                  Hạn nội bộ (không muộn hơn {delegateTask?.due_date || "hạn giao"})
                </label>
                <Input
                  id="del-due"
                  type="date"
                  max={delegateTask?.due_date || undefined}
                  value={delegateInternalDue}
                  onChange={(e) => setDelegateInternalDue(e.target.value)}
                />
              </div>
              <div className="space-y-1">
                <label htmlFor="del-note" className="font-semibold">
                  Chỉ đạo cụ thể của Trưởng phòng
                </label>
                <Textarea
                  id="del-note"
                  rows={3}
                  value={delegateNote}
                  onChange={(e) => setDelegateNote(e.target.value)}
                  placeholder="Yêu cầu kiểm tra hồ sơ gốc và báo cáo trước hạn nội bộ…"
                />
              </div>
              <DialogFooter className="gap-2">
                <Button type="button" variant="outline" onClick={() => setDelegateTask(null)}>
                  Hủy
                </Button>
                <Button
                  type="submit"
                  disabled={delegating}
                  className="bg-[#004B8F] hover:bg-[#003B73] text-white"
                >
                  {delegating ? "Đang giao tiếp…" : "Xác nhận giao tiếp"}
                </Button>
              </DialogFooter>
            </form>
          </DialogContent>
        </Dialog>
      </div>
    </ViewTransition>
  );
}
