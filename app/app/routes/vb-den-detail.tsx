import { useEffect, useState, ViewTransition } from "react";
import { Link, useOutletContext, useParams } from "react-router";
import { ArrowLeft, Ban, CheckCircle2, FilePenLine, Send } from "lucide-react";
import {
  apiRequest,
  type IncomingDocItem,
  type TaskV2Item,
  type WorkspaceOutletContext,
} from "~/lib/api";
import { ModuleHeader } from "~/components/workspace/module-surface";
import { Badge } from "~/components/ui/badge";
import { Button } from "~/components/ui/button";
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
  const [errorMsg, setErrorMsg] = useState("");
  const [assigneeEmail, setAssigneeEmail] = useState("canbo.vp@ubnd.vn");
  const [deptId, setDeptId] = useState("VP");
  const [dueDate, setDueDate] = useState("");
  const [note, setNote] = useState("");
  const [needsReply, setNeedsReply] = useState(true);
  const [assigning, setAssigning] = useState(false);
  const [updatingStatus, setUpdatingStatus] = useState(false);

  const canAssign =
    ctx.currentUser?.role === "owner" ||
    ["super_admin", "ward_admin", "agency_leader", "dept_head", "clerk"].includes(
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
      await loadDetail();
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Phân công xử lý thất bại.",
      );
    } finally {
      setAssigning(false);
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

        {doc && (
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
                  <span className="font-mono">{doc.issued_date}</span>
                </div>
                <div>
                  <span className="text-[#6B7280]">Ngày nhận: </span>
                  <span className="font-mono">{doc.received_date}</span>
                </div>
                <div>
                  <span className="text-[#6B7280]">Hạn xử lý: </span>
                  <span className="font-mono font-bold text-[#B91C1C]">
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
                      className="rounded-lg border border-[#E5E7EB] p-2.5 flex items-center justify-between gap-2"
                    >
                      <span>{t.assignee}</span>
                      <Badge variant="outline">{t.workflow_stage}</Badge>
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
        )}
      </div>
    </ViewTransition>
  );
}
