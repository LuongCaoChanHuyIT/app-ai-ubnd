import { useDeferredValue, useEffect, useState, ViewTransition } from "react";
import {
  Link,
  useOutletContext,
  useSearchParams,
  type ShouldRevalidateFunctionArgs,
} from "react-router";
import {
  CalendarClock,
  CheckCircle2,
  FilePenLine,
  Filter,
  Play,
  Plus,
  RotateCcw,
  Search,
  Send,
  Undo2,
  UserPlus,
} from "lucide-react";
import {
  apiRequest,
  type TaskV2Item,
  type WorkspaceOutletContext,
} from "~/lib/api";
import { validateInternalDueDate } from "~/lib/nd30-paper-helpers";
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
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "~/components/ui/popover";
import { Textarea } from "~/components/ui/textarea";

export function meta() {
  return [{ title: "Công việc của tôi | Workspace - Trợ lý cơ sở" }];
}

export function shouldRevalidate({
  currentUrl,
  nextUrl,
  defaultShouldRevalidate,
}: ShouldRevalidateFunctionArgs) {
  if (currentUrl.pathname === nextUrl.pathname) return false;
  return defaultShouldRevalidate;
}

const TASK_TABS = [
  { key: "can_lam", label: "Cần làm" },
  { key: "cho_duyet", label: "Chờ duyệt" },
  { key: "theo_doi", label: "Theo dõi" },
  { key: "da_xong", label: "Đã xong" },
  { key: "tat_ca", label: "Tất cả" },
] as const;

type TaskTabKey = (typeof TASK_TABS)[number]["key"];

export default function VbCongViecPage() {
  const ctx = useOutletContext<WorkspaceOutletContext>();
  const [searchParams, setSearchParams] = useSearchParams();
  const rawTab = (searchParams.get("tab") || "can_lam") as TaskTabKey;
  const activeTab: TaskTabKey = TASK_TABS.some((t) => t.key === rawTab)
    ? rawTab
    : "can_lam";

  const [counts, setCounts] = useState<Record<TaskTabKey, number>>({
    can_lam: 0,
    cho_duyet: 0,
    theo_doi: 0,
    da_xong: 0,
    tat_ca: 0,
  });
  const [tasks, setTasks] = useState<TaskV2Item[]>([]);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState("");
  const [busyId, setBusyId] = useState<number | null>(null);

  // Search & 7 Filter Dimensions
  const [query, setQuery] = useState("");
  const deferredQuery = useDeferredValue(query);
  const [dueFilter, setDueFilter] = useState("tat_ca");
  const [myRole, setMyRole] = useState("tat_ca");
  const [urgency, setUrgency] = useState("tat_ca");
  const [priority, setPriority] = useState("tat_ca");
  const [agencyFilter, setAgencyFilter] = useState("");
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");
  const [needsReplyDoc, setNeedsReplyDoc] = useState(false);

  // Create Task Modal
  const [createOpen, setCreateOpen] = useState(
    searchParams.get("newTask") === "1",
  );
  const [newTitle, setNewTitle] = useState(searchParams.get("title") || "");
  const [newDesc, setNewDesc] = useState(searchParams.get("desc") || "");
  const [newRefDoc, setNewRefDoc] = useState(searchParams.get("ref") || "");
  const [newAssignee, setNewAssignee] = useState(
    ctx.currentUser?.email || "canbo.vp@ubnd.vn",
  );
  const [newDue, setNewDue] = useState(
    new Date(Date.now() + 5 * 86400_000).toISOString().slice(0, 10),
  );
  const [newPrio, setNewPrio] = useState<"cao" | "trung_binh" | "thap">("cao");
  const [newUrgency, setNewUrgency] = useState<
    "thuong" | "khan" | "thuong_khan" | "hoa_toc"
  >("thuong");
  const [newNeedsReply, setNewNeedsReply] = useState(false);

  const canApprove =
    ctx.currentUser?.role === "owner" ||
    ["super_admin", "ward_admin", "agency_leader", "dept_head"].includes(
      ctx.currentUser?.rbac_role || "",
    );

  async function loadTasks() {
    setLoading(true);
    setErrorMsg("");
    try {
      const qs = new URLSearchParams();
      qs.set("tab", activeTab);
      if (deferredQuery.trim()) qs.set("q", deferredQuery.trim());
      if (dueFilter !== "tat_ca") qs.set("due_filter", dueFilter);
      if (myRole !== "tat_ca") qs.set("my_role", myRole);
      if (urgency !== "tat_ca") qs.set("urgency", urgency);
      if (priority !== "tat_ca") qs.set("priority", priority);
      if (agencyFilter) qs.set("agency_id", agencyFilter);
      if (fromDate) qs.set("from_date", fromDate);
      if (toDate) qs.set("to_date", toDate);
      if (needsReplyDoc) qs.set("needs_reply_doc", "true");

      const res = await apiRequest<{
        counts: Record<TaskTabKey, number>;
        tasks: TaskV2Item[];
      }>(`/api/van-ban/cong-viec?${qs.toString()}`);
      setCounts(res.counts);
      setTasks(res.tasks || []);
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Không thể tải danh sách công việc.",
      );
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadTasks();
  }, [
    activeTab,
    deferredQuery,
    dueFilter,
    myRole,
    urgency,
    priority,
    agencyFilter,
    fromDate,
    toDate,
    needsReplyDoc,
    ctx.currentUser?.email,
    ctx.activeTenantSlug,
  ]);

  function selectTab(next: TaskTabKey) {
    const params = new URLSearchParams(searchParams);
    params.set("tab", next);
    params.delete("newTask");
    setSearchParams(params, { replace: true });
  }

  async function handleTransition(
    taskId: number,
    stage: "dang_xu_ly" | "cho_duyet" | "da_xong",
  ) {
    setBusyId(taskId);
    setErrorMsg("");
    try {
      await apiRequest(`/api/van-ban/cong-viec/${taskId}`, {
        method: "PATCH",
        body: { workflow_stage: stage },
      });
      await loadTasks();
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Không thể cập nhật tiến độ nhiệm vụ.",
      );
    } finally {
      setBusyId(null);
    }
  }

  const [delegateTarget, setDelegateTarget] = useState<TaskV2Item | null>(null);
  const [delegateLead, setDelegateLead] = useState("");
  const [delegateCoords, setDelegateCoords] = useState("");
  const [delegateInternalDue, setDelegateInternalDue] = useState("");
  const [delegateNote, setDelegateNote] = useState("");

  const [extTarget, setExtTarget] = useState<TaskV2Item | null>(null);
  const [extNewDue, setExtNewDue] = useState("");
  const [extReason, setExtReason] = useState("");

  const [returnTarget, setReturnTarget] = useState<TaskV2Item | null>(null);
  const [returnReason, setReturnReason] = useState("");

  const [redoTarget, setRedoTarget] = useState<TaskV2Item | null>(null);
  const [redoPoints, setRedoPoints] = useState("");
  const [dialogError, setDialogError] = useState("");

  async function handleDelegateTask(e: React.FormEvent) {
    e.preventDefault();
    if (!delegateTarget || !delegateLead.trim() || busyId !== null) return;
    const dueErr = validateInternalDueDate(delegateInternalDue, delegateTarget.due_date);
    if (dueErr) {
      setDialogError(dueErr);
      return;
    }
    setBusyId(delegateTarget.id);
    setDialogError("");
    setErrorMsg("");
    try {
      const coords = delegateCoords
        .split(/[,;\s]+/)
        .map((s) => s.trim())
        .filter((s) => s.includes("@"));
      await apiRequest(`/api/van-ban/cong-viec/${delegateTarget.id}/delegate`, {
        method: "POST",
        body: {
          lead_email: delegateLead.trim(),
          coordinator_emails: coords,
          internal_due_date: delegateInternalDue.trim(),
          note: delegateNote.trim(),
        },
      });
      setDelegateTarget(null);
      await loadTasks();
    } catch (err) {
      setDialogError(err instanceof Error ? err.message : "Không thể giao tiếp công việc.");
    } finally {
      setBusyId(null);
    }
  }

  async function handleRequestExtension(e: React.FormEvent) {
    e.preventDefault();
    if (!extTarget || !extNewDue.trim() || !extReason.trim() || busyId !== null) return;
    setBusyId(extTarget.id);
    setDialogError("");
    setErrorMsg("");
    try {
      await apiRequest(`/api/van-ban/cong-viec/${extTarget.id}/extensions`, {
        method: "POST",
        body: { new_due_date: extNewDue.trim(), reason: extReason.trim() },
      });
      setExtTarget(null);
      setExtNewDue("");
      setExtReason("");
      await loadTasks();
    } catch (err) {
      setDialogError(err instanceof Error ? err.message : "Không thể gửi yêu cầu gia hạn.");
    } finally {
      setBusyId(null);
    }
  }

  async function handleDecideExtension(taskId: number, extId: number, approved: boolean) {
    setBusyId(taskId);
    setErrorMsg("");
    try {
      await apiRequest(`/api/van-ban/cong-viec/${taskId}/extensions/${extId}`, {
        method: "PATCH",
        body: { approved, review_note: approved ? "Đồng ý gia hạn" : "Không đồng ý gia hạn" },
      });
      await loadTasks();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Không thể xử lý yêu cầu gia hạn.");
    } finally {
      setBusyId(null);
    }
  }

  async function handleReturnTask(e: React.FormEvent) {
    e.preventDefault();
    if (!returnTarget || !returnReason.trim() || busyId !== null) return;
    setBusyId(returnTarget.id);
    setDialogError("");
    setErrorMsg("");
    try {
      await apiRequest(`/api/van-ban/cong-viec/${returnTarget.id}/return`, {
        method: "POST",
        body: { reason: returnReason.trim() },
      });
      setReturnTarget(null);
      setReturnReason("");
      await loadTasks();
    } catch (err) {
      setDialogError(err instanceof Error ? err.message : "Không thể trả lại công việc.");
    } finally {
      setBusyId(null);
    }
  }

  async function handleRedoTask(e: React.FormEvent) {
    e.preventDefault();
    if (!redoTarget || !redoPoints.trim() || busyId !== null) return;
    setBusyId(redoTarget.id);
    setDialogError("");
    setErrorMsg("");
    try {
      await apiRequest(`/api/van-ban/cong-viec/${redoTarget.id}/redo`, {
        method: "POST",
        body: { points_to_fix: redoPoints.trim() },
      });
      setRedoTarget(null);
      setRedoPoints("");
      await loadTasks();
    } catch (err) {
      setDialogError(err instanceof Error ? err.message : "Không thể yêu cầu làm lại.");
    } finally {
      setBusyId(null);
    }
  }

  async function handleCreateTask(e: React.FormEvent) {
    e.preventDefault();
    if (!newTitle.trim() || !newAssignee.trim()) return;
    setErrorMsg("");
    try {
      await apiRequest("/api/van-ban/cong-viec", {
        method: "POST",
        body: {
          title: newTitle.trim(),
          description: newDesc.trim() || newTitle.trim(),
          department_id:
            ctx.currentUser?.org_department_id ||
            ctx.currentUser?.department_id ||
            "VP",
          assignee: newAssignee.trim(),
          due_date: newDue,
          priority: newPrio,
          urgency: newUrgency,
          needs_reply_doc: newNeedsReply,
          ref_doc_number: newRefDoc.trim(),
        },
      });
      setCreateOpen(false);
      setNewTitle("");
      setNewDesc("");
      setNewRefDoc("");
      await loadTasks();
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Không thể giao nhiệm vụ mới.",
      );
    }
  }

  const activeFilterCount =
    (dueFilter !== "tat_ca" ? 1 : 0) +
    (myRole !== "tat_ca" ? 1 : 0) +
    (urgency !== "tat_ca" ? 1 : 0) +
    (priority !== "tat_ca" ? 1 : 0) +
    (agencyFilter ? 1 : 0) +
    (fromDate || toDate ? 1 : 0) +
    (needsReplyDoc ? 1 : 0);

  return (
    <ViewTransition>
      <div className="space-y-5">
        <ModuleHeader.Root>
          <ModuleHeader.Content>
            <ModuleHeader.Eyebrow>
              VĂN BẢN & ĐIỀU PHỐI · ĐỒNG BỘ TRỰC TIẾP VỚI TRỢ LÝ CÔNG VỤ
            </ModuleHeader.Eyebrow>
            <ModuleHeader.Title>Công việc của tôi</ModuleHeader.Title>
            <ModuleHeader.Description>
              Quản lý nhiệm vụ theo 5 trạng thái xử lý và 7 chiều lọc nghiệp vụ, đồng bộ tức thời số đếm với 4 thẻ nhắc việc trên trang Hỏi đáp AI.
            </ModuleHeader.Description>
          </ModuleHeader.Content>
          <ModuleHeader.Actions>
            <Button
              type="button"
              onClick={() => setCreateOpen(true)}
              className="bg-[#004B8F] hover:bg-[#003B73] text-white font-semibold"
            >
              <Plus aria-hidden="true" className="h-4 w-4 mr-1.5" />
              Giao việc mới
            </Button>
          </ModuleHeader.Actions>
        </ModuleHeader.Root>

        {errorMsg && (
          <div
            role="alert"
            className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs font-medium text-[#B91C1C]"
          >
            {errorMsg}
          </div>
        )}

        {/* 5 Tabs + Search + 7-Dimension Filter Popover */}
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 rounded-xl border border-[#E5E7EB] bg-white p-3">
          <div
            role="tablist"
            aria-label="Năm phân mục công việc"
            className="flex flex-wrap gap-1 bg-[#F3F4F6] p-1 rounded-lg"
          >
            {TASK_TABS.map((t) => {
              const selected = activeTab === t.key;
              return (
                <button
                  key={t.key}
                  type="button"
                  role="tab"
                  aria-selected={selected}
                  onClick={() => selectTab(t.key)}
                  className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-bold transition-colors ${
                    selected
                      ? "bg-white text-[#004B8F] shadow-2xs"
                      : "text-[#4B5563] hover:text-[#111827]"
                  }`}
                >
                  <span>{t.label}</span>
                  <Badge
                    variant="outline"
                    className="font-mono tabular-nums text-[10px] bg-white border-[#E5E7EB]"
                  >
                    {counts[t.key] ?? 0}
                  </Badge>
                </button>
              );
            })}
          </div>

          <div className="flex items-center gap-2">
            <div className="relative flex-1 sm:w-64">
              <Search
                aria-hidden="true"
                className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-[#6B7280]"
              />
              <Input
                id="task-v2-search"
                aria-label="Tìm kiếm công việc"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Tìm đầu việc, số hiệu VB…"
                className="pl-9 bg-[#F9FAFB] border-[#E5E7EB]"
              />
            </div>

            <Popover>
              <PopoverTrigger asChild>
                <Button
                  type="button"
                  variant="outline"
                  className="border-[#E5E7EB] text-xs font-semibold"
                >
                  <Filter aria-hidden="true" className="h-3.5 w-3.5 mr-1.5 text-[#004B8F]" />
                  Bộ lọc
                  {activeFilterCount > 0 && (
                    <Badge className="ml-1.5 bg-[#004B8F] text-white text-[10px] font-mono tabular-nums">
                      {activeFilterCount}
                    </Badge>
                  )}
                </Button>
              </PopoverTrigger>
              <PopoverContent
                align="end"
                className="w-80 sm:w-96 bg-white border-[#E5E7EB] p-4 space-y-3 text-xs"
              >
                <div className="flex items-center justify-between">
                  <span className="font-bold text-[#111827]">
                    Bộ lọc 7 chiều công việc
                  </span>
                  <button
                    type="button"
                    onClick={() => {
                      setDueFilter("tat_ca");
                      setMyRole("tat_ca");
                      setUrgency("tat_ca");
                      setPriority("tat_ca");
                      setAgencyFilter("");
                      setFromDate("");
                      setToDate("");
                      setNeedsReplyDoc(false);
                    }}
                    className="text-[#004B8F] font-semibold hover:underline"
                  >
                    Đặt lại
                  </button>
                </div>

                <div className="grid grid-cols-2 gap-2.5">
                  <div className="space-y-1">
                    <label htmlFor="f-due" className="font-semibold text-[#374151]">
                      Hạn xử lý
                    </label>
                    <select
                      id="f-due"
                      value={dueFilter}
                      onChange={(e) => setDueFilter(e.target.value)}
                      className="h-8 w-full rounded border border-[#E5E7EB] bg-white px-2"
                    >
                      <option value="tat_ca">Tất cả hạn</option>
                      <option value="qua_han">Quá hạn</option>
                      <option value="hom_nay">Hôm nay</option>
                      <option value="7_ngay_toi">7 ngày tới</option>
                      <option value="khong_han">Không hạn</option>
                    </select>
                  </div>

                  <div className="space-y-1">
                    <label htmlFor="f-role" className="font-semibold text-[#374151]">
                      Vai trò của tôi
                    </label>
                    <select
                      id="f-role"
                      value={myRole}
                      onChange={(e) => setMyRole(e.target.value)}
                      className="h-8 w-full rounded border border-[#E5E7EB] bg-white px-2"
                    >
                      <option value="tat_ca">Mọi vai trò</option>
                      <option value="chu_tri">Chủ trì</option>
                      <option value="phoi_hop">Phối hợp</option>
                      <option value="duyet">Duyệt</option>
                      <option value="giao_viec">Giao việc</option>
                    </select>
                  </div>

                  <div className="space-y-1">
                    <label htmlFor="f-urgency" className="font-semibold text-[#374151]">
                      Độ khẩn
                    </label>
                    <select
                      id="f-urgency"
                      value={urgency}
                      onChange={(e) => setUrgency(e.target.value)}
                      className="h-8 w-full rounded border border-[#E5E7EB] bg-white px-2"
                    >
                      <option value="tat_ca">Tất cả</option>
                      <option value="khan_tro_len">Khẩn trở lên</option>
                      <option value="thuong">Thường</option>
                    </select>
                  </div>

                  <div className="space-y-1">
                    <label htmlFor="f-prio" className="font-semibold text-[#374151]">
                      Ưu tiên
                    </label>
                    <select
                      id="f-prio"
                      value={priority}
                      onChange={(e) => setPriority(e.target.value)}
                      className="h-8 w-full rounded border border-[#E5E7EB] bg-white px-2"
                    >
                      <option value="tat_ca">Tất cả</option>
                      <option value="cao">Cao</option>
                      <option value="thuong">Thường</option>
                      <option value="thap">Thấp</option>
                    </select>
                  </div>
                </div>

                <div className="space-y-1">
                  <label htmlFor="f-agency" className="font-semibold text-[#374151]">
                    Cơ quan ban hành
                  </label>
                  <select
                    id="f-agency"
                    value={agencyFilter}
                    onChange={(e) => setAgencyFilter(e.target.value)}
                    className="h-8 w-full rounded border border-[#E5E7EB] bg-white px-2"
                  >
                    <option value="">Tất cả cơ quan khả dụng</option>
                    <option value="UBND">UBND Phường</option>
                    <option value="DU">Đảng ủy Phường</option>
                    <option value="UBMTTQ">Ủy ban MTTQ</option>
                  </select>
                </div>

                <div className="grid grid-cols-2 gap-2.5">
                  <div className="space-y-1">
                    <label htmlFor="f-from" className="font-semibold text-[#374151]">
                      Từ ngày
                    </label>
                    <Input
                      id="f-from"
                      type="date"
                      value={fromDate}
                      onChange={(e) => setFromDate(e.target.value)}
                      className="h-8 text-xs"
                    />
                  </div>
                  <div className="space-y-1">
                    <label htmlFor="f-to" className="font-semibold text-[#374151]">
                      Đến ngày
                    </label>
                    <Input
                      id="f-to"
                      type="date"
                      value={toDate}
                      onChange={(e) => setToDate(e.target.value)}
                      className="h-8 text-xs"
                    />
                  </div>
                </div>

                <label className="flex items-center gap-2 pt-1 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={needsReplyDoc}
                    onChange={(e) => setNeedsReplyDoc(e.target.checked)}
                    className="rounded border-[#D1D5DB] text-[#004B8F]"
                  />
                  <span className="font-medium text-[#111827]">
                    Chỉ việc cần soạn văn bản trả lời
                  </span>
                </label>
              </PopoverContent>
            </Popover>
          </div>
        </div>

        {/* Tasks List */}
        {loading ? (
          <div className="rounded-xl border border-[#E5E7EB] bg-white p-8 text-center text-xs text-[#6B7280]">
            Đang tải danh sách nhiệm vụ…
          </div>
        ) : tasks.length === 0 ? (
          <div className="rounded-xl border border-dashed border-[#D1D5DB] bg-white p-10 text-center text-xs text-[#6B7280]">
            Không có nhiệm vụ nào khớp với phân mục và bộ lọc hiện tại.
          </div>
        ) : (
          <div className="divide-y divide-[#E5E7EB] rounded-xl border border-[#E5E7EB] bg-white overflow-hidden">
            {tasks.map((task) => {
              const stage = task.workflow_stage || "dang_xu_ly";
              const isDone = stage === "da_xong" || task.status === "hoan_thanh";
              return (
                <article
                  key={task.id}
                  className="p-4 flex flex-col lg:flex-row lg:items-center justify-between gap-3 hover:bg-[#F9FAFB] transition-colors"
                >
                  <div className="space-y-1.5 min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <Badge className="bg-[#EBF4FC] text-[#004B8F] border border-[#004B8F]/20 font-mono text-[11px]">
                        {task.department_id}
                      </Badge>
                      {task.ref_doc_number && (
                        <Badge variant="outline" className="font-mono text-[11px]">
                          VB: {task.ref_doc_number}
                        </Badge>
                      )}
                      {task.urgency !== "thuong" && (
                        <Badge className="bg-red-100 text-[#B91C1C] border border-red-300 text-[10px]">
                          {task.urgency === "hoa_toc" ? "HỎA TỐC" : "KHẨN"}
                        </Badge>
                      )}
                      {task.needs_reply_doc && (
                        <Badge className="bg-purple-50 text-[#6D28D9] border border-purple-200 text-[10px]">
                          Cần VB phúc đáp
                        </Badge>
                      )}
                      <span className="text-xs text-[#6B7280] font-mono tabular-nums">
                        Hạn: {task.due_date || "Không hạn"}
                      </span>
                      {task.internal_due_date && (
                        <Badge className="bg-amber-50 text-[#A16207] border border-amber-200 font-mono tabular-nums text-[10px]">
                          Hạn nội bộ: {task.internal_due_date}
                        </Badge>
                      )}
                      {(task.reopen_count ?? 0) > 0 && (
                        <Badge className="bg-rose-50 text-[#B91C1C] border border-rose-200 tabular-nums text-[10px]">
                          Làm lại lần {task.reopen_count}
                        </Badge>
                      )}
                      {stage === "tra_lai" && (
                        <Badge className="bg-rose-100 text-[#B91C1C] border border-rose-300 text-[10px]">
                          Đã trả lại
                        </Badge>
                      )}
                    </div>
                    <h3 className="text-sm font-bold text-[#111827]">
                      {task.title}
                    </h3>
                    <p className="text-xs text-[#4B5563] line-clamp-2">
                      {task.description} · Chủ trì: <span className="font-medium text-[#111827]">{task.assignee}</span>
                    </p>
                    {task.redo_note && (
                      <p className="text-[11px] text-[#B91C1C] bg-rose-50 border border-rose-200 rounded-md px-2 py-1">
                        <strong>Yêu cầu chỉnh sửa:</strong> {task.redo_note}
                      </p>
                    )}
                    {task.return_reason && (
                      <p className="text-[11px] text-[#A16207] bg-amber-50 border border-amber-200 rounded-md px-2 py-1">
                        <strong>Lý do trả lại:</strong> {task.return_reason}
                      </p>
                    )}
                    {task.pending_extensions && task.pending_extensions.length > 0 && (
                      <div className="space-y-1.5 pt-1">
                        {task.pending_extensions.map((ext) => (
                          <div
                            key={ext.id}
                            className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-200 bg-amber-50 px-2.5 py-1.5 text-[11px] text-[#78350F]"
                          >
                            <span className="tabular-nums">
                              <strong>Đề nghị gia hạn</strong> đến {ext.new_due_date}: {ext.reason}
                            </span>
                            {canApprove && (
                              <div className="flex items-center gap-1.5">
                                <button
                                  type="button"
                                  disabled={busyId === task.id}
                                  onClick={() => void handleDecideExtension(task.id, ext.id, true)}
                                  className="rounded bg-[#15803D] px-2 py-0.5 font-semibold text-white hover:bg-emerald-800"
                                >
                                  Đồng ý
                                </button>
                                <button
                                  type="button"
                                  disabled={busyId === task.id}
                                  onClick={() => void handleDecideExtension(task.id, ext.id, false)}
                                  className="rounded border border-rose-300 bg-white px-2 py-0.5 font-semibold text-[#B91C1C] hover:bg-rose-50"
                                >
                                  Từ chối
                                </button>
                              </div>
                            )}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  <div className="shrink-0 flex items-center gap-2 flex-wrap">
                    <Link
                      to={`/van-ban/soan-thao/cong-van?title=${encodeURIComponent(
                        `Phúc đáp ${task.ref_doc_number || task.title}`,
                      )}${task.incoming_doc_id ? `&incoming_doc_id=${task.incoming_doc_id}` : ""}&task_id=${task.id}`}
                      className="inline-flex items-center gap-1 rounded-lg border border-[#E5E7EB] bg-white px-2.5 py-1.5 text-xs font-semibold text-[#004B8F] hover:bg-[#EBF4FC] transition-colors"
                    >
                      <FilePenLine aria-hidden="true" className="h-3.5 w-3.5" />
                      Soạn văn bản trả lời
                    </Link>

                    {!isDone && canApprove && (
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        disabled={busyId === task.id}
                        onClick={() => {
                          setDelegateTarget(task);
                          setDelegateLead("");
                          setDelegateCoords((task.coordinators || []).join(", "));
                          setDelegateInternalDue(task.internal_due_date || task.due_date || "");
                          setDelegateNote(task.delegation_note || "");
                          setDialogError("");
                        }}
                        className="h-8 gap-1 border-[#E5E7EB] text-xs"
                      >
                        <UserPlus aria-hidden="true" className="h-3.5 w-3.5" />
                        Giao tiếp trong phòng
                      </Button>
                    )}

                    {!isDone && (
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        disabled={busyId === task.id}
                        onClick={() => {
                          setExtTarget(task);
                          setExtNewDue(task.due_date || "");
                          setExtReason("");
                          setDialogError("");
                        }}
                        className="h-8 gap-1 border-[#E5E7EB] text-xs"
                      >
                        <CalendarClock aria-hidden="true" className="h-3.5 w-3.5" />
                        Xin gia hạn
                      </Button>
                    )}

                    {!isDone && stage !== "tra_lai" && (
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        disabled={busyId === task.id}
                        onClick={() => {
                          setReturnTarget(task);
                          setReturnReason("");
                          setDialogError("");
                        }}
                        className="h-8 gap-1 border-amber-200 text-[#A16207] hover:bg-amber-50 text-xs"
                      >
                        <Undo2 aria-hidden="true" className="h-3.5 w-3.5" />
                        Trả lại
                      </Button>
                    )}

                    {!isDone && stage === "moi_giao" && (
                      <Button
                        type="button"
                        size="sm"
                        disabled={busyId === task.id}
                        onClick={() =>
                          void handleTransition(task.id, "dang_xu_ly")
                        }
                        className="bg-[#004B8F] hover:bg-[#003B73] text-white text-xs"
                      >
                        <Play aria-hidden="true" className="h-3.5 w-3.5 mr-1" />
                        Bắt đầu xử lý
                      </Button>
                    )}

                    {!isDone && stage === "dang_xu_ly" && (
                      <Button
                        type="button"
                        size="sm"
                        disabled={busyId === task.id}
                        onClick={() =>
                          void handleTransition(task.id, "cho_duyet")
                        }
                        className="bg-[#004B8F] hover:bg-[#003B73] text-white text-xs"
                      >
                        <Send aria-hidden="true" className="h-3.5 w-3.5 mr-1" />
                        Nộp duyệt
                      </Button>
                    )}

                    {!isDone && stage === "cho_duyet" && canApprove && (
                      <>
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          disabled={busyId === task.id}
                          onClick={() => {
                            setRedoTarget(task);
                            setRedoPoints("");
                            setDialogError("");
                          }}
                          className="h-8 gap-1 border-rose-200 text-[#B91C1C] hover:bg-rose-50 text-xs"
                        >
                          <RotateCcw aria-hidden="true" className="h-3.5 w-3.5" />
                          Yêu cầu làm lại
                        </Button>
                        <Button
                          type="button"
                          size="sm"
                          disabled={busyId === task.id}
                          onClick={() => void handleTransition(task.id, "da_xong")}
                          className="bg-[#15803D] hover:bg-[#166534] text-white text-xs"
                        >
                          <CheckCircle2
                            aria-hidden="true"
                            className="h-3.5 w-3.5 mr-1"
                          />
                          Duyệt kết quả
                        </Button>
                      </>
                    )}
                  </div>
                </article>
              );
            })}
          </div>
        )}

        {/* Create Task Dialog */}
        <Dialog open={createOpen} onOpenChange={setCreateOpen}>
          <DialogContent className="sm:max-w-lg bg-white border-[#E5E7EB]">
            <DialogHeader>
              <DialogTitle className="text-base font-bold text-[#111827]">
                Giao nhiệm vụ xử lý mới
              </DialogTitle>
            </DialogHeader>
            <form
              onSubmit={(e) => void handleCreateTask(e)}
              className="space-y-4"
            >
              <div className="space-y-1.5">
                <label
                  htmlFor="nt-title"
                  className="text-xs font-semibold text-[#111827]"
                >
                  Tên nhiệm vụ
                </label>
                <Input
                  id="nt-title"
                  value={newTitle}
                  onChange={(e) => setNewTitle(e.target.value)}
                  placeholder="Nhập tiêu đề công việc giao xử lý…"
                  required
                />
              </div>
              <div className="space-y-1.5">
                <label
                  htmlFor="nt-desc"
                  className="text-xs font-semibold text-[#111827]"
                >
                  Nội dung chỉ đạo chi tiết
                </label>
                <Textarea
                  id="nt-desc"
                  value={newDesc}
                  onChange={(e) => setNewDesc(e.target.value)}
                  rows={3}
                  placeholder="Yêu cầu cụ thể, sản phẩm đầu ra…"
                />
              </div>
              <div className="space-y-1.5">
                <label
                  htmlFor="nt-ref-doc"
                  className="text-xs font-semibold text-[#111827]"
                >
                  Số hiệu văn bản / hồ sơ căn cứ
                </label>
                <Input
                  id="nt-ref-doc"
                  value={newRefDoc}
                  onChange={(e) => setNewRefDoc(e.target.value)}
                  placeholder="Ví dụ: 31/2024/QH15 hoặc PA-2026-10"
                />
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="space-y-1.5">
                  <label
                    htmlFor="nt-assignee"
                    className="text-xs font-semibold text-[#111827]"
                  >
                    Cán bộ chủ trì (Email / Họ tên)
                  </label>
                  <Input
                    id="nt-assignee"
                    value={newAssignee}
                    onChange={(e) => setNewAssignee(e.target.value)}
                    required
                  />
                </div>
                <div className="space-y-1.5">
                  <label
                    htmlFor="nt-due"
                    className="text-xs font-semibold text-[#111827]"
                  >
                    Hạn hoàn thành
                  </label>
                  <Input
                    id="nt-due"
                    type="date"
                    value={newDue}
                    onChange={(e) => setNewDue(e.target.value)}
                    required
                  />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1.5">
                  <label
                    htmlFor="nt-prio"
                    className="text-xs font-semibold text-[#111827]"
                  >
                    Mức ưu tiên
                  </label>
                  <select
                    id="nt-prio"
                    value={newPrio}
                    onChange={(e) =>
                      setNewPrio(e.target.value as "cao" | "trung_binh" | "thap")
                    }
                    className="h-9 w-full rounded-md border border-[#E5E7EB] bg-white px-3 text-xs"
                  >
                    <option value="cao">Cao</option>
                    <option value="trung_binh">Thường</option>
                    <option value="thap">Thấp</option>
                  </select>
                </div>
                <div className="space-y-1.5">
                  <label
                    htmlFor="nt-urg"
                    className="text-xs font-semibold text-[#111827]"
                  >
                    Độ khẩn
                  </label>
                  <select
                    id="nt-urg"
                    value={newUrgency}
                    onChange={(e) =>
                      setNewUrgency(
                        e.target.value as
                          | "thuong"
                          | "khan"
                          | "thuong_khan"
                          | "hoa_toc",
                      )
                    }
                    className="h-9 w-full rounded-md border border-[#E5E7EB] bg-white px-3 text-xs"
                  >
                    <option value="thuong">Thường</option>
                    <option value="khan">Khẩn</option>
                    <option value="thuong_khan">Thượng khẩn</option>
                    <option value="hoa_toc">Hỏa tốc</option>
                  </select>
                </div>
              </div>
              <label className="flex items-center gap-2 text-xs text-[#111827] cursor-pointer">
                <input
                  type="checkbox"
                  checked={newNeedsReply}
                  onChange={(e) => setNewNeedsReply(e.target.checked)}
                  className="rounded border-[#D1D5DB]"
                />
                <span>Yêu cầu dự thảo văn bản phúc đáp</span>
              </label>
              <DialogFooter className="gap-2">
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => setCreateOpen(false)}
                >
                  Hủy
                </Button>
                <Button
                  type="submit"
                  className="bg-[#004B8F] hover:bg-[#003B73] text-white"
                >
                  Giao nhiệm vụ
                </Button>
              </DialogFooter>
            </form>
          </DialogContent>
        </Dialog>

        {/* Delegate Dialog */}
        <Dialog
          open={Boolean(delegateTarget)}
          onOpenChange={(o) => {
            if (!o) {
              setDelegateTarget(null);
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
            <form onSubmit={(e) => void handleDelegateTask(e)} className="space-y-3 text-xs">
              {dialogError && (
                <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-[#B91C1C]">
                  {dialogError}
                </div>
              )}
              <div className="space-y-1">
                <label htmlFor="cv-del-lead" className="font-semibold">
                  Chuyên viên chủ trì (Email)
                </label>
                <Input
                  id="cv-del-lead"
                  value={delegateLead}
                  onChange={(e) => setDelegateLead(e.target.value)}
                  required
                />
              </div>
              <div className="space-y-1">
                <label htmlFor="cv-del-coords" className="font-semibold">
                  Chuyên viên phối hợp (Email)
                </label>
                <Input
                  id="cv-del-coords"
                  value={delegateCoords}
                  onChange={(e) => setDelegateCoords(e.target.value)}
                />
              </div>
              <div className="space-y-1">
                <label htmlFor="cv-del-due" className="font-semibold">
                  Hạn nội bộ (tối đa {delegateTarget?.due_date || "hạn giao"})
                </label>
                <Input
                  id="cv-del-due"
                  type="date"
                  max={delegateTarget?.due_date || undefined}
                  value={delegateInternalDue}
                  onChange={(e) => setDelegateInternalDue(e.target.value)}
                />
              </div>
              <div className="space-y-1">
                <label htmlFor="cv-del-note" className="font-semibold">
                  Ghi chú giao việc
                </label>
                <Textarea
                  id="cv-del-note"
                  rows={2}
                  value={delegateNote}
                  onChange={(e) => setDelegateNote(e.target.value)}
                />
              </div>
              <DialogFooter className="gap-2">
                <Button type="button" variant="outline" onClick={() => setDelegateTarget(null)}>
                  Hủy
                </Button>
                <Button type="submit" disabled={busyId !== null} className="bg-[#004B8F] text-white">
                  {busyId !== null ? "Đang xử lý…" : "Xác nhận giao tiếp"}
                </Button>
              </DialogFooter>
            </form>
          </DialogContent>
        </Dialog>

        {/* Request Extension Dialog */}
        <Dialog
          open={Boolean(extTarget)}
          onOpenChange={(o) => {
            if (!o) {
              setExtTarget(null);
              setDialogError("");
            }
          }}
        >
          <DialogContent className="sm:max-w-md bg-white border-[#E5E7EB]">
            <DialogHeader>
              <DialogTitle className="text-base font-bold text-[#111827]">
                Xin gia hạn xử lý công việc
              </DialogTitle>
            </DialogHeader>
            <form onSubmit={(e) => void handleRequestExtension(e)} className="space-y-3 text-xs">
              {dialogError && (
                <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-[#B91C1C]">
                  {dialogError}
                </div>
              )}
              <div className="space-y-1">
                <label htmlFor="cv-ext-due" className="font-semibold">
                  Hạn mới đề xuất
                </label>
                <Input
                  id="cv-ext-due"
                  type="date"
                  value={extNewDue}
                  onChange={(e) => setExtNewDue(e.target.value)}
                  required
                />
              </div>
              <div className="space-y-1">
                <label htmlFor="cv-ext-reason" className="font-semibold">
                  Lý do xin gia hạn
                </label>
                <Textarea
                  id="cv-ext-reason"
                  rows={3}
                  value={extReason}
                  onChange={(e) => setExtReason(e.target.value)}
                  placeholder="Nêu rõ vướng mắc khách quan hoặc tiến độ xác minh thực tế…"
                  required
                />
              </div>
              <DialogFooter className="gap-2">
                <Button type="button" variant="outline" onClick={() => setExtTarget(null)}>
                  Hủy
                </Button>
                <Button type="submit" disabled={busyId !== null} className="bg-[#004B8F] text-white">
                  {busyId !== null ? "Đang gửi…" : "Gửi đề nghị gia hạn"}
                </Button>
              </DialogFooter>
            </form>
          </DialogContent>
        </Dialog>

        {/* Return Task Dialog */}
        <Dialog
          open={Boolean(returnTarget)}
          onOpenChange={(o) => {
            if (!o) {
              setReturnTarget(null);
              setDialogError("");
            }
          }}
        >
          <DialogContent className="sm:max-w-md bg-white border-[#E5E7EB]">
            <DialogHeader>
              <DialogTitle className="text-base font-bold text-[#111827]">
                Trả lại công việc
              </DialogTitle>
            </DialogHeader>
            <form onSubmit={(e) => void handleReturnTask(e)} className="space-y-3 text-xs">
              {dialogError && (
                <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-[#B91C1C]">
                  {dialogError}
                </div>
              )}
              <div className="space-y-1">
                <label htmlFor="cv-ret-reason" className="font-semibold">
                  Lý do trả lại
                </label>
                <Textarea
                  id="cv-ret-reason"
                  rows={3}
                  value={returnReason}
                  onChange={(e) => setReturnReason(e.target.value)}
                  placeholder="Nêu rõ lý do cần phân công lại hoặc bổ sung thông tin đầu vào…"
                  required
                />
              </div>
              <DialogFooter className="gap-2">
                <Button type="button" variant="outline" onClick={() => setReturnTarget(null)}>
                  Hủy
                </Button>
                <Button type="submit" disabled={busyId !== null} className="bg-[#A16207] text-white">
                  {busyId !== null ? "Đang xử lý…" : "Xác nhận trả lại"}
                </Button>
              </DialogFooter>
            </form>
          </DialogContent>
        </Dialog>

        {/* Redo Task Dialog */}
        <Dialog
          open={Boolean(redoTarget)}
          onOpenChange={(o) => {
            if (!o) {
              setRedoTarget(null);
              setDialogError("");
            }
          }}
        >
          <DialogContent className="sm:max-w-md bg-white border-[#E5E7EB]">
            <DialogHeader>
              <DialogTitle className="text-base font-bold text-[#111827]">
                Yêu cầu làm lại kết quả
              </DialogTitle>
            </DialogHeader>
            <form onSubmit={(e) => void handleRedoTask(e)} className="space-y-3 text-xs">
              {dialogError && (
                <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-[#B91C1C]">
                  {dialogError}
                </div>
              )}
              <div className="space-y-1">
                <label htmlFor="cv-redo-points" className="font-semibold">
                  Nội dung cần chỉnh sửa / bổ sung
                </label>
                <Textarea
                  id="cv-redo-points"
                  rows={3}
                  value={redoPoints}
                  onChange={(e) => setRedoPoints(e.target.value)}
                  placeholder="Ghi rõ các điểm còn thiếu căn cứ, số liệu hoặc thể thức…"
                  required
                />
              </div>
              <DialogFooter className="gap-2">
                <Button type="button" variant="outline" onClick={() => setRedoTarget(null)}>
                  Hủy
                </Button>
                <Button type="submit" disabled={busyId !== null} className="bg-[#B91C1C] text-white">
                  {busyId !== null ? "Đang gửi…" : "Gửi yêu cầu làm lại"}
                </Button>
              </DialogFooter>
            </form>
          </DialogContent>
        </Dialog>
      </div>
    </ViewTransition>
  );
}
