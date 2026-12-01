import { useEffect, useState } from "react";
import {
  Briefcase,
  CheckCircle2,
  FileCheck2,
  FileEdit,
  Play,
  Send,
  X,
} from "lucide-react";
import { apiRequest } from "~/lib/api";
import type { WorkRefItem } from "~/lib/ai-workspace-helpers";
import { Badge } from "~/components/ui/badge";
import { Button } from "~/components/ui/button";

interface WorkTaskDetail {
  id: number;
  title: string;
  description?: string;
  due_date?: string;
  assignee?: string;
  workflow_stage?: string;
  status?: string;
  progress?: number;
  ref_doc_number?: string;
  incoming_doc_id?: number | null;
}

interface WorkIncomingDetail {
  id: number;
  doc_number: string;
  title?: string;
  summary?: string;
  issuer?: string;
  due_date?: string;
  status?: string;
}

interface WorkReplyDispatch {
  id: number;
  doc_number?: string;
  doc_type?: string;
  summary: string;
  status?: string;
  issued_date?: string;
}

interface WorkContextApiResponse {
  task: WorkTaskDetail | null;
  incoming_doc: WorkIncomingDetail | null;
  reply_dispatches: WorkReplyDispatch[];
  sibling_tasks: WorkTaskDetail[];
}

const STAGE_LABEL_MAP: Record<string, string> = {
  moi_giao: "Chưa bắt đầu",
  dang_xu_ly: "Đang xử lý",
  cho_duyet: "Chờ duyệt",
  tra_lai: "Đã trả lại",
  da_xong: "Đã xong",
};

export function ActiveWorkContextBar({
  activeWork,
  workPanelOpen,
  onOpenWorkPanel,
  onClearWork,
}: {
  activeWork: WorkRefItem;
  workPanelOpen: boolean;
  onOpenWorkPanel: () => void;
  onClearWork: () => void;
}) {
  return (
    <div className="flex items-center justify-between gap-2 rounded-xl border border-[#CFE3F7] bg-[#EBF4FC]/90 px-3 py-2 text-xs text-[#001E3A]">
      <div className="flex min-w-0 items-center gap-2">
        <Briefcase aria-hidden="true" className="h-3.5 w-3.5 shrink-0 text-[#004B8F]" />
        <span className="shrink-0 font-semibold text-[#004B8F]">Đang nói về:</span>
        <span className="truncate font-medium">
          {activeWork.code} — {activeWork.title}
        </span>
      </div>
      <div className="flex shrink-0 items-center gap-1.5">
        <button
          type="button"
          onClick={onOpenWorkPanel}
          className="rounded-md border border-[#004B8F]/25 bg-white px-2.5 py-1 text-[11.5px] font-semibold text-[#004B8F] transition-colors hover:bg-[#CFE3F7]/40"
        >
          {workPanelOpen ? "Đang mở Bảng việc" : "Bảng việc"}
        </button>
        <button
          type="button"
          onClick={onClearWork}
          aria-label="Bỏ việc đang nói về"
          title="Bỏ việc đang nói về"
          className="inline-flex h-6 w-6 items-center justify-center rounded-md text-[#4B5563] transition-colors hover:bg-white hover:text-[#111827]"
        >
          <X aria-hidden="true" className="h-3.5 w-3.5" />
        </button>
      </div>
    </div>
  );
}

export function WorkContextPanel({
  activeWork,
  canApprove = false,
  onSelectWork,
  onDraftReplyPrompt,
  onClose,
  onWorkMutated,
}: {
  activeWork: WorkRefItem;
  canApprove?: boolean;
  onSelectWork: (next: WorkRefItem) => void;
  onDraftReplyPrompt: (prompt: string) => void;
  onClose: () => void;
  onWorkMutated?: () => void;
}) {
  const [data, setData] = useState<WorkContextApiResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [mutating, setMutating] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  async function loadContext() {
    setLoading(true);
    setNotice(null);
    try {
      const qs = new URLSearchParams();
      if (activeWork.task_id) qs.set("task_id", String(activeWork.task_id));
      if (activeWork.incoming_doc_id) qs.set("incoming_doc_id", String(activeWork.incoming_doc_id));
      const res = await apiRequest<WorkContextApiResponse>(`/api/ai/work-context?${qs.toString()}`);
      setData(res);
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Không tải được chi tiết công việc.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadContext();
  }, [activeWork.task_id, activeWork.incoming_doc_id]);

  async function handleUpdateStage(
    taskId: number,
    nextStage: "dang_xu_ly" | "cho_duyet" | "da_xong",
    nextProgress: number,
  ) {
    setMutating(true);
    setNotice(null);
    try {
      await apiRequest(`/api/van-ban/cong-viec/${taskId}`, {
        method: "PATCH",
        body: {
          workflow_stage: nextStage,
          progress: nextProgress,
          status: nextStage === "da_xong" ? "hoan_thanh" : "dang_thuc_hien",
        },
      });
      await loadContext();
      onWorkMutated?.();
      setNotice(`Đã cập nhật trạng thái sang "${STAGE_LABEL_MAP[nextStage]}".`);
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Không cập nhật được trạng thái việc.");
    } finally {
      setMutating(false);
    }
  }

  const currentTask = data?.task ?? null;
  const incomingDoc = data?.incoming_doc ?? null;
  const replyDispatches = data?.reply_dispatches ?? [];
  const siblingTasks = data?.sibling_tasks ?? [];

  return (
    <aside
      aria-label="Bảng việc đang trao đổi"
      className="flex h-full w-full flex-col border-l border-[#E5E7EB] bg-white"
    >
      <header className="flex items-center justify-between gap-2 border-b border-[#E5E7EB] px-4 py-3">
        <div className="flex min-w-0 items-center gap-2">
          <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-[#EBF4FC] text-[#004B8F]">
            <Briefcase aria-hidden="true" className="h-4 w-4" />
          </span>
          <div className="min-w-0">
            <h2 className="truncate text-sm font-bold text-[#111827]">Bảng việc</h2>
            <p className="truncate text-[11px] text-[#6B7280]">{activeWork.code}</p>
          </div>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Đóng Bảng việc"
          className="inline-flex h-7 w-7 items-center justify-center rounded-md text-[#6B7280] transition-colors hover:bg-[#F3F4F6] hover:text-[#111827]"
        >
          <X aria-hidden="true" className="h-4 w-4" />
        </button>
      </header>

      <div className="flex-1 overflow-y-auto p-4 space-y-4 text-xs">
        {notice && (
          <div
            role="status"
            className="rounded-lg border border-[#CFE3F7] bg-[#EBF4FC] px-3 py-2 text-[#001E3A]"
          >
            {notice}
          </div>
        )}

        {loading ? (
          <div className="rounded-lg border border-[#E5E7EB] bg-[#F9FAFB] p-4 text-center text-[#6B7280]">
            Đang tải hồ sơ công việc…
          </div>
        ) : (
          <>
            {/* Section 1: Việc của tôi */}
            <section className="rounded-xl border border-[#E5E7EB] bg-[#F9FAFB] p-3.5 space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-xs font-bold uppercase tracking-wider text-[#4B5563]">
                  Việc của tôi
                </h3>
                {currentTask && (
                  <Badge className="bg-[#EBF4FC] text-[#004B8F] border border-[#004B8F]/20 text-[10.5px]">
                    {STAGE_LABEL_MAP[currentTask.workflow_stage || "dang_xu_ly"] ||
                      currentTask.workflow_stage}
                  </Badge>
                )}
              </div>

              {currentTask ? (
                <>
                  <p className="text-sm font-semibold text-[#111827] leading-snug">
                    {currentTask.title}
                  </p>
                  {currentTask.description && (
                    <p className="text-xs text-[#4B5563] leading-relaxed">
                      {currentTask.description}
                    </p>
                  )}
                  <div className="flex flex-wrap items-center gap-3 text-[11.5px] text-[#6B7280]">
                    <span className="tabular-nums">
                      Hạn: <strong className="text-[#111827]">{currentTask.due_date || "Chưa đặt"}</strong>
                    </span>
                    <span className="tabular-nums">
                      Tiến độ: <strong className="text-[#111827]">{currentTask.progress ?? 0}%</strong>
                    </span>
                  </div>

                  <div className="flex flex-wrap gap-1.5 pt-1">
                    {currentTask.workflow_stage === "moi_giao" && (
                      <Button
                        type="button"
                        size="sm"
                        disabled={mutating}
                        onClick={() => void handleUpdateStage(currentTask.id, "dang_xu_ly", 25)}
                        className="h-7 gap-1 bg-[#004B8F] text-white hover:bg-[#003C73] text-xs"
                      >
                        <Play aria-hidden="true" className="h-3 w-3" />
                        Bắt đầu
                      </Button>
                    )}
                    {currentTask.workflow_stage !== "da_xong" &&
                      currentTask.workflow_stage !== "cho_duyet" && (
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          disabled={mutating}
                          onClick={() => void handleUpdateStage(currentTask.id, "cho_duyet", 90)}
                          className="h-7 gap-1 border-[#004B8F]/30 text-[#004B8F] hover:bg-[#EBF4FC] text-xs"
                        >
                          <Send aria-hidden="true" className="h-3 w-3" />
                          Nộp kết quả
                        </Button>
                      )}
                    {canApprove && currentTask.workflow_stage === "cho_duyet" && (
                      <Button
                        type="button"
                        size="sm"
                        disabled={mutating}
                        onClick={() => void handleUpdateStage(currentTask.id, "da_xong", 100)}
                        className="h-7 gap-1 bg-[#15803D] text-white hover:bg-emerald-800 text-xs"
                      >
                        <CheckCircle2 aria-hidden="true" className="h-3 w-3" />
                        Duyệt kết quả
                      </Button>
                    )}
                  </div>
                </>
              ) : (
                <p className="text-xs text-[#6B7280]">
                  {incomingDoc
                    ? `Văn bản đến ${incomingDoc.doc_number}: ${incomingDoc.title || incomingDoc.summary || ""}`
                    : activeWork.title}
                </p>
              )}
            </section>

            {/* Section 2: Văn bản trả lời */}
            <section className="rounded-xl border border-[#E5E7EB] bg-white p-3.5 space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-xs font-bold uppercase tracking-wider text-[#4B5563]">
                  Văn bản trả lời
                </h3>
                <span className="text-[11px] text-[#6B7280] tabular-nums">
                  {replyDispatches.length}
                </span>
              </div>

              {replyDispatches.length > 0 ? (
                <div className="space-y-2">
                  {replyDispatches.map((rd) => (
                    <div
                      key={rd.id}
                      className="rounded-lg border border-[#E5E7EB] bg-[#F9FAFB] px-2.5 py-2 space-y-0.5"
                    >
                      <div className="flex items-center gap-1.5 font-semibold text-[#111827]">
                        <FileCheck2 aria-hidden="true" className="h-3.5 w-3.5 text-[#004B8F]" />
                        <span>{rd.doc_number || `VB đi #${rd.id}`}</span>
                      </div>
                      <p className="text-[11.5px] text-[#4B5563] line-clamp-2">{rd.summary}</p>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-xs text-[#6B7280]">
                  Chưa có văn bản trả lời gắn với đầu việc này.
                </p>
              )}

              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() =>
                  onDraftReplyPrompt(
                    `Soạn công văn báo cáo / trả lời về nội dung: ${currentTask?.title || incomingDoc?.title || incomingDoc?.summary || activeWork.title}`,
                  )
                }
                className="h-7 w-full justify-center gap-1.5 border-[#004B8F]/30 text-[#004B8F] hover:bg-[#EBF4FC] text-xs"
              >
                <FileEdit aria-hidden="true" className="h-3.5 w-3.5" />
                Soạn dự thảo văn bản trả lời
              </Button>
            </section>

            {/* Section 3: Các việc của văn bản */}
            <section className="rounded-xl border border-[#E5E7EB] bg-white p-3.5 space-y-2">
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-xs font-bold uppercase tracking-wider text-[#4B5563]">
                  Các việc của văn bản
                </h3>
                <span className="text-[11px] text-[#6B7280] tabular-nums">
                  {siblingTasks.length}
                </span>
              </div>

              {siblingTasks.length === 0 ? (
                <p className="text-xs text-[#6B7280]">Không có đầu việc liên quan khác.</p>
              ) : (
                <div className="space-y-1.5">
                  {siblingTasks.map((st) => {
                    const isCurrent = st.id === activeWork.task_id;
                    return (
                      <button
                        key={st.id}
                        type="button"
                        onClick={() =>
                          onSelectWork({
                            incoming_doc_id: st.incoming_doc_id ?? activeWork.incoming_doc_id,
                            task_id: st.id,
                            code: st.ref_doc_number || `CV#${st.id}`,
                            title: st.title,
                            due_date: st.due_date || "",
                            status_label:
                              STAGE_LABEL_MAP[st.workflow_stage || "dang_xu_ly"] ||
                              st.workflow_stage ||
                              "",
                          })
                        }
                        className={
                          isCurrent
                            ? "w-full rounded-lg border border-[#004B8F]/40 bg-[#EBF4FC]/60 p-2.5 text-left"
                            : "w-full rounded-lg border border-[#E5E7EB] bg-white p-2.5 text-left transition-colors hover:bg-[#F9FAFB]"
                        }
                      >
                        <p className="font-semibold text-[#111827] line-clamp-2">{st.title}</p>
                        <div className="mt-1 flex items-center justify-between text-[11px] text-[#6B7280] tabular-nums">
                          <span>{st.assignee || "Chưa gán"}</span>
                          <span>Hạn {st.due_date || "—"}</span>
                        </div>
                      </button>
                    );
                  })}
                </div>
              )}
            </section>
          </>
        )}
      </div>
    </aside>
  );
}
