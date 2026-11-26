import { useEffect, useState, ViewTransition } from "react";
import { Link, useNavigate, useOutletContext } from "react-router";
import {
  BookOpen,
  FileSpreadsheet,
  FolderOpen,
  Globe2,
  Lock,
  Plus,
  Search,
  Trash2,
} from "lucide-react";
import {
  apiRequest,
  type AiNotebookSummary,
  type WorkspaceOutletContext,
} from "~/lib/api";
import { matchesVietnameseQuery } from "~/lib/vietnamese-search";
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
  return [{ title: "Sổ tay AI | Workspace - Trợ lý cơ sở" }];
}

export default function AiSoTayListPage() {
  const ctx = useOutletContext<WorkspaceOutletContext>();
  const navigate = useNavigate();
  const [notebooks, setNotebooks] = useState<AiNotebookSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState("");
  const [query, setQuery] = useState("");
  const [scopeFilter, setScopeFilter] = useState<"all" | "mine" | "shared">("all");

  const [createOpen, setCreateOpen] = useState(false);
  const [newTitle, setNewTitle] = useState("");
  const [newDesc, setNewDesc] = useState("");
  const [newShared, setNewShared] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const actorEmail = (ctx.currentUser?.email || "").toLowerCase();

  async function loadNotebooks() {
    setLoading(true);
    setErrorMsg("");
    try {
      const res = await apiRequest<{ notebooks: AiNotebookSummary[] }>("/api/ai/notebooks");
      setNotebooks(res.notebooks || []);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Không thể tải danh sách Sổ tay AI.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadNotebooks();
  }, [ctx.currentUser?.email, ctx.activeTenantSlug]);

  async function handleCreateNotebook(e: React.FormEvent) {
    e.preventDefault();
    if (!newTitle.trim() || submitting) return;
    setSubmitting(true);
    setErrorMsg("");
    try {
      const res = await apiRequest<{ notebook: AiNotebookSummary }>("/api/ai/notebooks", {
        method: "POST",
        body: {
          title: newTitle.trim(),
          description: newDesc.trim(),
          is_shared: newShared,
        },
      });
      setCreateOpen(false);
      setNewTitle("");
      setNewDesc("");
      setNewShared(false);
      navigate(`/ai/so-tay/${res.notebook.id}`);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Không thể tạo sổ tay mới.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleDeleteNotebook(nb: AiNotebookSummary) {
    setErrorMsg("");
    try {
      await apiRequest(`/api/ai/notebooks/${nb.id}`, { method: "DELETE" });
      setNotebooks((prev) => prev.filter((item) => item.id !== nb.id));
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Không thể xóa sổ tay.");
    }
  }

  const filtered = notebooks.filter((nb) => {
    const isMine = nb.owner_email.toLowerCase() === actorEmail;
    if (scopeFilter === "mine" && !isMine) return false;
    if (scopeFilter === "shared" && !nb.is_shared) return false;
    if (!query.trim()) return true;
    return matchesVietnameseQuery(`${nb.title} ${nb.description} ${nb.owner_email}`, query);
  });

  return (
    <ViewTransition>
      <div className="space-y-5">
        <ModuleHeader.Root>
          <ModuleHeader.Content>
            <ModuleHeader.Eyebrow>
              AI TRỢ LÝ · KHO HỒ SƠ ĐÓNG KHUNG
            </ModuleHeader.Eyebrow>
            <ModuleHeader.Title>Sổ tay AI</ModuleHeader.Title>
            <ModuleHeader.Description>
              Mỗi sổ tay là một kho tài liệu riêng — Trợ lý AI chỉ trả lời dựa nghiêm ngặt trên tối đa 50 nguồn tài liệu bạn nạp vào sổ tay, kèm trích dẫn [doc:nguồn#ID].
            </ModuleHeader.Description>
          </ModuleHeader.Content>
          <ModuleHeader.Actions>
            <Button
              type="button"
              onClick={() => setCreateOpen(true)}
              className="bg-[#004B8F] hover:bg-[#003B73] text-white font-semibold"
            >
              <Plus aria-hidden="true" className="h-4 w-4 mr-1.5" />
              Tạo sổ tay mới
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

        <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3 rounded-xl border border-[#E5E7EB] bg-white p-3.5">
          <div className="relative flex-1 max-w-md">
            <Search
              aria-hidden="true"
              className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-[#6B7280]"
            />
            <Input
              id="notebook-search-input"
              aria-label="Tìm kiếm sổ tay AI"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Tìm theo tên sổ tay, chuyên đề, người tạo…"
              className="pl-9 bg-[#F9FAFB] border-[#E5E7EB]"
            />
          </div>
          <div className="flex items-center gap-1.5" role="group" aria-label="Bộ lọc phạm vi sổ tay">
            {(
              [
                ["all", "Tất cả"],
                ["mine", "Của tôi"],
                ["shared", "Chia sẻ cơ quan"],
              ] as const
            ).map(([key, label]) => (
              <button
                key={key}
                type="button"
                onClick={() => setScopeFilter(key)}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold border transition-colors ${
                  scopeFilter === key
                    ? "bg-[#EBF4FC] text-[#004B8F] border-[#004B8F]/30"
                    : "bg-white text-[#4B5563] border-[#E5E7EB] hover:bg-[#F3F4F6]"
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        {loading ? (
          <div className="rounded-xl border border-[#E5E7EB] bg-white p-8 text-center text-sm text-[#6B7280]">
            Đang tải danh sách sổ tay AI…
          </div>
        ) : filtered.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-[#D1D5DB] bg-white p-10 text-center space-y-3">
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-[#EBF4FC] text-[#004B8F]">
              <BookOpen aria-hidden="true" className="h-6 w-6" />
            </div>
            <h2 className="text-base font-bold text-[#111827]">
              Chưa có sổ tay AI nào phù hợp
            </h2>
            <p className="mx-auto max-w-lg text-xs text-[#4B5563] leading-relaxed">
              Mỗi sổ tay là một kho tài liệu riêng (tối đa 50 tệp PDF, DOCX, XLSX hoặc văn bản nội bộ) phục vụ nghiên cứu chuyên đề, thẩm tra hồ sơ và trích xuất mốc tiến độ.
            </p>
            <div>
              <Button
                type="button"
                onClick={() => setCreateOpen(true)}
                className="bg-[#004B8F] hover:bg-[#003B73] text-white"
              >
                <Plus aria-hidden="true" className="h-4 w-4 mr-1.5" />
                Tạo sổ tay mới
              </Button>
            </div>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            {filtered.map((nb) => {
              const canDelete =
                nb.owner_email.toLowerCase() === actorEmail ||
                ctx.currentUser?.role === "owner";
              return (
                <article
                  key={nb.id}
                  className="group flex flex-col justify-between rounded-xl border border-[#E5E7EB] bg-white p-4 shadow-xs hover:border-[#004B8F]/40 transition-colors"
                >
                  <div className="space-y-2.5">
                    <div className="flex items-start justify-between gap-2">
                      <div className="flex items-center gap-2 min-w-0">
                        <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[#EBF4FC] text-[#004B8F]">
                          <FolderOpen aria-hidden="true" className="h-4 w-4" />
                        </span>
                        <Link
                          to={`/ai/so-tay/${nb.id}`}
                          className="text-sm font-bold text-[#111827] hover:text-[#004B8F] truncate"
                        >
                          {nb.title}
                        </Link>
                      </div>
                      <Badge
                        variant="outline"
                        className={
                          nb.is_shared
                            ? "border-[#15803D]/30 bg-emerald-50 text-[#15803D] text-[11px]"
                            : "border-[#E5E7EB] bg-[#F9FAFB] text-[#4B5563] text-[11px]"
                        }
                      >
                        {nb.is_shared ? (
                          <span className="inline-flex items-center gap-1">
                            <Globe2 aria-hidden="true" className="h-3 w-3" />
                            Chia sẻ
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1">
                            <Lock aria-hidden="true" className="h-3 w-3" />
                            Riêng tư
                          </span>
                        )}
                      </Badge>
                    </div>
                    <p className="text-xs text-[#4B5563] line-clamp-2 min-h-[2rem]">
                      {nb.description || "Kho tài liệu đóng khung phục vụ tra cứu và tổng hợp hồ sơ chuyên đề."}
                    </p>
                  </div>

                  <div className="mt-4 pt-3 border-t border-[#F3F4F6] flex items-center justify-between gap-2 text-xs">
                    <div className="flex items-center gap-2 flex-wrap">
                      <Badge className="bg-[#EBF4FC] text-[#004B8F] border border-[#004B8F]/20 font-mono tabular-nums text-[11px]">
                        {nb.source_count}/50 nguồn
                      </Badge>
                      {nb.table_count > 0 && (
                        <Badge variant="outline" className="font-mono tabular-nums text-[11px] border-[#E5E7EB]">
                          <FileSpreadsheet aria-hidden="true" className="h-3 w-3 mr-1 text-[#15803D]" />
                          {nb.table_count} bảng
                        </Badge>
                      )}
                      <span className="text-[11px] text-[#6B7280] font-mono">{nb.agency_id}</span>
                    </div>
                    <div className="flex items-center gap-1.5">
                      {canDelete && (
                        <button
                          type="button"
                          onClick={() => void handleDeleteNotebook(nb)}
                          aria-label={`Xóa sổ tay ${nb.title}`}
                          className="p-1.5 rounded-md text-[#6B7280] hover:text-[#B91C1C] hover:bg-red-50 transition-colors"
                        >
                          <Trash2 aria-hidden="true" className="h-3.5 w-3.5" />
                        </button>
                      )}
                      <Link
                        to={`/ai/so-tay/${nb.id}`}
                        className="px-2.5 py-1 rounded-lg bg-[#F3F4F6] hover:bg-[#EBF4FC] text-[#111827] hover:text-[#004B8F] font-semibold text-xs transition-colors"
                      >
                        Mở sổ tay
                      </Link>
                    </div>
                  </div>
                </article>
              );
            })}
          </div>
        )}

        <Dialog open={createOpen} onOpenChange={setCreateOpen}>
          <DialogContent className="sm:max-w-lg bg-white border-[#E5E7EB]">
            <DialogHeader>
              <DialogTitle className="text-base font-bold text-[#111827]">
                Tạo sổ tay mới
              </DialogTitle>
            </DialogHeader>
            <form onSubmit={(e) => void handleCreateNotebook(e)} className="space-y-4">
              <div className="space-y-1.5">
                <label htmlFor="nb-title-input" className="text-xs font-semibold text-[#111827]">
                  Tên sổ tay chuyên đề
                </label>
                <Input
                  id="nb-title-input"
                  value={newTitle}
                  onChange={(e) => setNewTitle(e.target.value)}
                  placeholder="Ví dụ: Hồ sơ cưỡng chế trật tự xây dựng Quý IV/2026"
                  required
                />
              </div>
              <div className="space-y-1.5">
                <label htmlFor="nb-desc-input" className="text-xs font-semibold text-[#111827]">
                  Mô tả phạm vi hồ sơ
                </label>
                <Textarea
                  id="nb-desc-input"
                  value={newDesc}
                  onChange={(e) => setNewDesc(e.target.value)}
                  placeholder="Ghi chú phạm vi tài liệu nguồn, phòng ban phối hợp…"
                  rows={3}
                />
              </div>
              <label className="flex items-center gap-2 text-xs text-[#374151] cursor-pointer">
                <input
                  type="checkbox"
                  checked={newShared}
                  onChange={(e) => setNewShared(e.target.checked)}
                  className="rounded border-[#D1D5DB] text-[#004B8F]"
                />
                <span>Chia sẻ cho cán bộ cùng cơ quan ({ctx.currentUser?.agency_id || "UBND"}) cùng tra cứu</span>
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
                  disabled={!newTitle.trim() || submitting}
                  className="bg-[#004B8F] hover:bg-[#003B73] text-white"
                >
                  {submitting ? "Đang khởi tạo…" : "Khởi tạo sổ tay"}
                </Button>
              </DialogFooter>
            </form>
          </DialogContent>
        </Dialog>
      </div>
    </ViewTransition>
  );
}
