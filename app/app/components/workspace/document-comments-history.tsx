import { useEffect, useState } from "react";
import { Check, Clock, MessageSquare, Pencil, Send, Trash2, X } from "lucide-react";
import {
  apiRequest,
  type DocumentCommentItem,
  type DocumentHistoryItem,
} from "~/lib/api";
import { Badge } from "~/components/ui/badge";
import { Button } from "~/components/ui/button";
import { Textarea } from "~/components/ui/textarea";
import { cn } from "~/lib/utils";

const HISTORY_ACTION_LABELS: Record<string, string> = {
  CREATE: "Khởi tạo / Tiếp nhận",
  UPDATE: "Cập nhật hồ sơ",
  ASSIGN: "Phân công xử lý",
  DELEGATE_TASK: "Giao tiếp trong phòng",
  RETURN_TASK: "Trả lại nhiệm vụ",
  REDO_TASK: "Yêu cầu làm lại",
  LEADER_APPROVE: "Lãnh đạo phê duyệt",
  RETURN_DRAFT: "Trả lại chỉnh sửa",
  ISSUE_NUMBER: "Cấp số phát hành",
  ARCHIVE: "Lưu kho hồ sơ",
  RECALL: "Thu hồi văn bản",
};

export function DocumentCommentsAndHistory({
  docKind,
  docId,
  currentUserEmail,
  refreshKey = 0,
}: {
  docKind: "den" | "di";
  docId: number;
  currentUserEmail: string;
  refreshKey?: number;
}) {
  const [activeTab, setActiveTab] = useState<"comments" | "history">("comments");
  const [comments, setComments] = useState<DocumentCommentItem[]>([]);
  const [history, setHistory] = useState<DocumentHistoryItem[]>([]);
  const [newBody, setNewBody] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editBody, setEditBody] = useState("");
  const [errorMsg, setErrorMsg] = useState("");

  async function loadAll() {
    setErrorMsg("");
    try {
      const [cRes, hRes] = await Promise.all([
        apiRequest<{ comments: DocumentCommentItem[] }>(`/api/van-ban/${docKind}/${docId}/comments`),
        apiRequest<{ history: DocumentHistoryItem[] }>(`/api/van-ban/${docKind}/${docId}/history`),
      ]);
      setComments(cRes.comments || []);
      setHistory(hRes.history || []);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Không tải được trao đổi và lịch sử.");
    }
  }

  useEffect(() => {
    void loadAll();
  }, [docKind, docId, currentUserEmail, refreshKey]);

  async function handleCreateComment(e: React.FormEvent) {
    e.preventDefault();
    if (!newBody.trim() || submitting) return;
    setSubmitting(true);
    setErrorMsg("");
    try {
      const res = await apiRequest<{ comment: DocumentCommentItem }>(
        `/api/van-ban/${docKind}/${docId}/comments`,
        { method: "POST", body: { body: newBody.trim() } },
      );
      setComments((prev) => [...prev, res.comment]);
      setNewBody("");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Không gửi được bình luận.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleSaveEdit(commentId: number) {
    if (!editBody.trim()) return;
    setErrorMsg("");
    try {
      const res = await apiRequest<{ comment: DocumentCommentItem }>(
        `/api/van-ban/${docKind}/${docId}/comments/${commentId}`,
        { method: "PATCH", body: { body: editBody.trim() } },
      );
      setComments((prev) => prev.map((c) => (c.id === commentId ? res.comment : c)));
      setEditingId(null);
      setEditBody("");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Không sửa được bình luận.");
    }
  }

  async function handleDeleteComment(commentId: number) {
    setErrorMsg("");
    try {
      await apiRequest(`/api/van-ban/${docKind}/${docId}/comments/${commentId}`, {
        method: "DELETE",
      });
      setComments((prev) => prev.filter((c) => c.id !== commentId));
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Không xóa được bình luận.");
    }
  }

  const normalizedMe = currentUserEmail.trim().toLowerCase();

  return (
    <section
      aria-label="Trao đổi nội bộ và lịch sử xử lý văn bản"
      className="rounded-xl border border-[#E5E7EB] bg-white p-4 space-y-4 text-xs"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E5E7EB] pb-2.5">
        <div role="tablist" aria-label="Phân mục trao đổi và lịch sử" className="inline-flex rounded-lg bg-[#F3F4F6] p-1 gap-1">
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "comments"}
            onClick={() => setActiveTab("comments")}
            className={cn(
              "inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 font-semibold transition-colors",
              activeTab === "comments"
                ? "bg-white text-[#004B8F] shadow-2xs"
                : "text-[#4B5563] hover:text-[#111827]",
            )}
          >
            <MessageSquare aria-hidden="true" className="h-3.5 w-3.5" />
            Bình luận
            <span className="rounded bg-[#EBF4FC] px-1.5 py-0.2 font-mono tabular-nums text-[10.5px] text-[#004B8F]">
              {comments.length}
            </span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "history"}
            onClick={() => setActiveTab("history")}
            className={cn(
              "inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 font-semibold transition-colors",
              activeTab === "history"
                ? "bg-white text-[#004B8F] shadow-2xs"
                : "text-[#4B5563] hover:text-[#111827]",
            )}
          >
            <Clock aria-hidden="true" className="h-3.5 w-3.5" />
            Lịch sử xử lý
            <span className="rounded bg-[#EBF4FC] px-1.5 py-0.2 font-mono tabular-nums text-[10.5px] text-[#004B8F]">
              {history.length}
            </span>
          </button>
        </div>
      </div>

      {errorMsg && (
        <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-[#B91C1C]">
          {errorMsg}
        </div>
      )}

      {activeTab === "comments" ? (
        <div className="space-y-3">
          {comments.length === 0 ? (
            <p className="rounded-lg border border-dashed border-[#D1D5DB] bg-[#F9FAFB] p-4 text-center text-[#6B7280]">
              Chưa có ý kiến trao đổi nội bộ nào cho văn bản này.
            </p>
          ) : (
            <div className="space-y-2.5">
              {comments.map((c) => {
                const isAuthor = c.author_email.toLowerCase() === normalizedMe;
                const isEditing = editingId === c.id;
                return (
                  <article
                    key={c.id}
                    className="rounded-lg border border-[#E5E7EB] bg-[#F9FAFB] p-3 space-y-1.5"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2 min-w-0">
                        <span className="font-bold text-[#111827] truncate">
                          {c.author_name || c.author_email}
                        </span>
                        <span className="font-mono text-[11px] text-[#6B7280] tabular-nums">
                          {c.created_at.slice(0, 16).replace("T", " ")}
                        </span>
                      </div>
                      {isAuthor && !isEditing && (
                        <div className="flex items-center gap-1 shrink-0">
                          <button
                            type="button"
                            aria-label="Sửa bình luận"
                            onClick={() => {
                              setEditingId(c.id);
                              setEditBody(c.body);
                            }}
                            className="inline-flex h-6 w-6 items-center justify-center rounded text-[#4B5563] hover:bg-white hover:text-[#004B8F]"
                          >
                            <Pencil aria-hidden="true" className="h-3.5 w-3.5" />
                          </button>
                          <button
                            type="button"
                            aria-label="Xóa bình luận"
                            onClick={() => void handleDeleteComment(c.id)}
                            className="inline-flex h-6 w-6 items-center justify-center rounded text-[#4B5563] hover:bg-white hover:text-[#B91C1C]"
                          >
                            <Trash2 aria-hidden="true" className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      )}
                    </div>

                    {isEditing ? (
                      <div className="space-y-2 pt-1">
                        <Textarea
                          aria-label="Chỉnh sửa nội dung bình luận"
                          value={editBody}
                          onChange={(e) => setEditBody(e.target.value)}
                          rows={2}
                          className="bg-white text-xs"
                        />
                        <div className="flex items-center justify-end gap-1.5">
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            onClick={() => {
                              setEditingId(null);
                              setEditBody("");
                            }}
                            className="h-7 text-xs"
                          >
                            <X aria-hidden="true" className="h-3 w-3 mr-1" />
                            Hủy
                          </Button>
                          <Button
                            type="button"
                            size="sm"
                            onClick={() => void handleSaveEdit(c.id)}
                            className="h-7 bg-[#004B8F] text-white text-xs"
                          >
                            <Check aria-hidden="true" className="h-3 w-3 mr-1" />
                            Lưu sửa
                          </Button>
                        </div>
                      </div>
                    ) : (
                      <p className="text-[#111827] whitespace-pre-wrap leading-relaxed">
                        {c.body}
                      </p>
                    )}
                  </article>
                );
              })}
            </div>
          )}

          <form onSubmit={(e) => void handleCreateComment(e)} className="space-y-2 pt-1">
            <Textarea
              id={`doc-comment-input-${docKind}-${docId}`}
              aria-label="Thêm bình luận trao đổi nội bộ"
              value={newBody}
              onChange={(e) => setNewBody(e.target.value)}
              rows={2}
              placeholder="Nhập ghi chú trao đổi nghiệp vụ hoặc đề xuất xử lý…"
              className="bg-white text-xs"
            />
            <div className="flex justify-end">
              <Button
                type="submit"
                size="sm"
                disabled={submitting || !newBody.trim()}
                className="h-8 gap-1.5 bg-[#004B8F] hover:bg-[#003B73] text-white text-xs"
              >
                <Send aria-hidden="true" className="h-3.5 w-3.5" />
                {submitting ? "Đang gửi…" : "Gửi bình luận"}
              </Button>
            </div>
          </form>
        </div>
      ) : (
        <div className="space-y-2.5">
          {history.length === 0 ? (
            <p className="rounded-lg border border-dashed border-[#D1D5DB] bg-[#F9FAFB] p-4 text-center text-[#6B7280]">
              Chưa có nhật ký luân chuyển cho văn bản này.
            </p>
          ) : (
            <ol className="space-y-2 border-l-2 border-[#CFE3F7] pl-4">
              {history.map((item) => (
                <li key={item.id} className="relative rounded-lg border border-[#E5E7EB] bg-[#F9FAFB] p-2.5 space-y-1">
                  <span
                    aria-hidden="true"
                    className="absolute -left-[21px] top-3.5 h-2.5 w-2.5 rounded-full bg-[#004B8F] ring-2 ring-white"
                  />
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <Badge className="bg-[#EBF4FC] text-[#004B8F] border border-[#004B8F]/20 text-[10.5px]">
                        {HISTORY_ACTION_LABELS[item.action] || item.action}
                      </Badge>
                      <span className="font-semibold text-[#111827]">
                        {item.actor_name || item.actor_email}
                      </span>
                    </div>
                    <span className="font-mono text-[11px] text-[#6B7280] tabular-nums">
                      {item.created_at.slice(0, 16).replace("T", " ")}
                    </span>
                  </div>
                  {item.detail && (
                    <p className="text-[#4B5563] leading-relaxed">{item.detail}</p>
                  )}
                </li>
              ))}
            </ol>
          )}
        </div>
      )}
    </section>
  );
}
