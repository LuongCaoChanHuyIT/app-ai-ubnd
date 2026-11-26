import { useDeferredValue, useEffect, useRef, useState, ViewTransition } from "react";
import {
  Link,
  useOutletContext,
  useSearchParams,
  type ShouldRevalidateFunctionArgs,
} from "react-router";
import {
  AlertTriangle,
  Database,
  Eye,
  FileCheck2,
  FileSpreadsheet,
  FileText,
  Folder,
  FolderPlus,
  Search,
  Upload,
} from "lucide-react";
import {
  apiMultipartRequest,
  apiRequest,
  type DocTier,
  type ExtractedTableItem,
  type KbFolderItem,
  type OfficialDoc,
  type WorkspaceOutletContext,
} from "~/lib/api";
import { formatTierLabel } from "~/lib/m03-m05-helpers";
import { matchesVietnameseQuery } from "~/lib/vietnamese-search";
import {
  DirectDocumentViewerDialog,
  type DocumentViewerTarget,
} from "~/components/workspace/document-viewer-dialog";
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

export function meta() {
  return [{ title: "Trung tâm dữ liệu | Workspace - Trợ lý cơ sở" }];
}

export function shouldRevalidate({
  currentUrl,
  nextUrl,
  defaultShouldRevalidate,
}: ShouldRevalidateFunctionArgs) {
  if (currentUrl.pathname === nextUrl.pathname) {
    return false;
  }
  return defaultShouldRevalidate;
}

export default function KbDataCenterPage() {
  const ctx = useOutletContext<WorkspaceOutletContext>();
  const [searchParams, setSearchParams] = useSearchParams();
  const activeTab =
    searchParams.get("tab") === "kho-bang" ? "kho-bang" : "tai-lieu";
  const selectedFolderParam = searchParams.get("folder");
  const selectedFolderId = selectedFolderParam
    ? Number(selectedFolderParam)
    : null;

  const [folders, setFolders] = useState<KbFolderItem[]>([]);
  const [documents, setDocuments] = useState<OfficialDoc[]>([]);
  const [tables, setTables] = useState<ExtractedTableItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState("");

  const [query, setQuery] = useState("");
  const deferredQuery = useDeferredValue(query);
  const [tierFilter, setTierFilter] = useState<"all" | DocTier>("all");
  const [viewerTarget, setViewerTarget] = useState<DocumentViewerTarget | null>(
    null,
  );

  // Create Folder modal
  const [folderDialogOpen, setFolderDialogOpen] = useState(false);
  const [folderName, setFolderName] = useState("");

  // Upload Document modal
  const [uploadDialogOpen, setUploadDialogOpen] = useState(false);
  const [docNumber, setDocNumber] = useState("VB-NOIBO");
  const [docTitle, setDocTitle] = useState("");
  const [docTier, setDocTier] = useState<DocTier>("kho_rieng");
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const uploadInputRef = useRef<HTMLInputElement | null>(null);

  const canManageDocs =
    Boolean(ctx.currentUser?.can_manage_docs) ||
    ctx.currentUser?.role === "owner" ||
    ["super_admin", "ward_admin", "agency_leader", "dept_head"].includes(
      ctx.currentUser?.rbac_role || "",
    );

  async function loadAll() {
    setLoading(true);
    setErrorMsg("");
    try {
      const [fRes, dRes, tRes] = await Promise.all([
        apiRequest<{ folders: KbFolderItem[] }>("/api/kb/folders"),
        apiRequest<{ documents: OfficialDoc[] }>("/api/kb/documents"),
        apiRequest<{ tables: ExtractedTableItem[] }>("/api/kb/tables"),
      ]);
      setFolders(fRes.folders || []);
      setDocuments(dRes.documents || []);
      setTables(tRes.tables || []);
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Không thể tải Trung tâm dữ liệu.",
      );
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadAll();
  }, [ctx.currentUser?.email, ctx.activeTenantSlug]);

  function selectTab(nextTab: "tai-lieu" | "kho-bang") {
    const next = new URLSearchParams(searchParams);
    next.set("tab", nextTab);
    setSearchParams(next, { replace: true });
  }

  function selectFolder(folderId: number | null) {
    const next = new URLSearchParams(searchParams);
    if (folderId === null) next.delete("folder");
    else next.set("folder", String(folderId));
    setSearchParams(next, { replace: true });
  }

  async function handleCreateFolder(e: React.FormEvent) {
    e.preventDefault();
    if (!folderName.trim()) return;
    setErrorMsg("");
    try {
      const res = await apiRequest<{ folder: KbFolderItem }>("/api/kb/folders", {
        method: "POST",
        body: {
          name: folderName.trim(),
          parent_id: selectedFolderId,
        },
      });
      setFolders((prev) => [...prev, res.folder]);
      setFolderName("");
      setFolderDialogOpen(false);
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Không thể tạo thư mục kho.",
      );
    }
  }

  async function handleUploadDoc(e: React.FormEvent) {
    e.preventDefault();
    if (!uploadFile || uploading) return;
    setUploading(true);
    setErrorMsg("");
    try {
      const form = new FormData();
      form.append("file", uploadFile);
      form.append("doc_number", docNumber.trim() || "VB-NOIBO");
      form.append("title", docTitle.trim());
      form.append("tier", docTier);
      if (selectedFolderId !== null) {
        form.append("folder_id", String(selectedFolderId));
      }
      await apiMultipartRequest<{
        document: OfficialDoc;
        extracted_table_count: number;
      }>("/api/kb/documents/upload", form);
      setUploadDialogOpen(false);
      setUploadFile(null);
      setDocTitle("");
      if (uploadInputRef.current) uploadInputRef.current.value = "";
      await loadAll();
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Tải tài liệu lên kho thất bại.",
      );
    } finally {
      setUploading(false);
    }
  }

  const filteredDocs = documents.filter((d) => {
    const docFolderId = (d as OfficialDoc & { folder_id?: number | null })
      .folder_id;
    if (selectedFolderId !== null && docFolderId !== selectedFolderId) {
      return false;
    }
    if (tierFilter !== "all" && d.tier !== tierFilter) return false;
    if (!deferredQuery.trim()) return true;
    return matchesVietnameseQuery(
      `${d.doc_number} ${d.title} ${d.issuer} ${d.summary}`,
      deferredQuery,
    );
  });

  const filteredTables = tables.filter((tb) => {
    if (!deferredQuery.trim()) return true;
    return matchesVietnameseQuery(
      `${tb.source_title} ${tb.sheet_name} ${tb.headers.join(" ")}`,
      deferredQuery,
    );
  });

  const cumulativeWarningCount = tables.filter(
    (tb) => tb.has_cumulative_warning,
  ).length;

  return (
    <ViewTransition>
      <div className="space-y-5">
        <ModuleHeader.Root>
          <ModuleHeader.Content>
            <ModuleHeader.Eyebrow>
              AI TRỢ LÝ · KHO TRI THỨC & BẢNG SỐ LIỆU
            </ModuleHeader.Eyebrow>
            <ModuleHeader.Title>Trung tâm dữ liệu nội bộ</ModuleHeader.Title>
            <ModuleHeader.Description>
              Quản lý cây thư mục hồ sơ của cơ quan, tra cứu văn bản tiếng Việt không dấu và bóc tách KHO BẢNG Excel kèm kiểm soát cảnh báo dòng lũy kế.
            </ModuleHeader.Description>
          </ModuleHeader.Content>
          <ModuleHeader.Actions>
            <Link
              to="/admin/ai/kho-du-lieu-noi-bo/cho-duyet"
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#E5E7EB] bg-white px-3 py-2 text-xs font-semibold text-[#111827] hover:bg-[#F3F4F6] transition-colors"
            >
              <FileCheck2 aria-hidden="true" className="h-4 w-4 text-[#004B8F]" />
              Rà soát dữ liệu
            </Link>
            {canManageDocs && (
              <Button
                type="button"
                onClick={() => setUploadDialogOpen(true)}
                className="bg-[#004B8F] hover:bg-[#003B73] text-white font-semibold"
              >
                <Upload aria-hidden="true" className="h-4 w-4 mr-1.5" />
                Nạp tài liệu / Excel
              </Button>
            )}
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

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          {/* Left Folder Tree */}
          <aside
            aria-label="Cây thư mục kho dữ liệu"
            className="lg:col-span-3 rounded-xl border border-[#E5E7EB] bg-white p-3.5 space-y-3 h-fit"
          >
            <div className="flex items-center justify-between gap-2">
              <h3 className="text-xs font-bold uppercase tracking-wider text-[#4B5563]">
                Thư mục cơ quan
              </h3>
              {canManageDocs && (
                <button
                  type="button"
                  onClick={() => setFolderDialogOpen(true)}
                  aria-label="Tạo thư mục mới"
                  className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-semibold text-[#004B8F] hover:bg-[#EBF4FC]"
                >
                  <FolderPlus aria-hidden="true" className="h-3.5 w-3.5" />
                  Thêm
                </button>
              )}
            </div>

            <div className="space-y-1">
              <button
                type="button"
                onClick={() => selectFolder(null)}
                className={`flex w-full items-center justify-between rounded-lg px-2.5 py-2 text-xs font-medium transition-colors ${
                  selectedFolderId === null
                    ? "bg-[#EBF4FC] text-[#004B8F] font-semibold"
                    : "text-[#374151] hover:bg-[#F3F4F6]"
                }`}
              >
                <span className="inline-flex items-center gap-2 truncate">
                  <Database aria-hidden="true" className="h-3.5 w-3.5 shrink-0" />
                  Toàn bộ kho ({documents.length})
                </span>
              </button>

              {folders.map((folder) => {
                const active = selectedFolderId === folder.id;
                return (
                  <button
                    key={folder.id}
                    type="button"
                    onClick={() => selectFolder(folder.id)}
                    className={`flex w-full items-center justify-between rounded-lg px-2.5 py-2 text-xs font-medium transition-colors ${
                      folder.parent_id ? "pl-6" : ""
                    } ${
                      active
                        ? "bg-[#EBF4FC] text-[#004B8F] font-semibold"
                        : "text-[#374151] hover:bg-[#F3F4F6]"
                    }`}
                  >
                    <span className="inline-flex items-center gap-2 truncate">
                      <Folder aria-hidden="true" className="h-3.5 w-3.5 shrink-0" />
                      <span className="truncate">{folder.name}</span>
                    </span>
                    <span className="text-[10px] font-mono text-[#6B7280]">
                      {folder.department_id}
                    </span>
                  </button>
                );
              })}
            </div>
          </aside>

          {/* Right Content: Tabs TÀI LIỆU & KHO BẢNG */}
          <div className="lg:col-span-9 space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 rounded-xl border border-[#E5E7EB] bg-white p-3">
              <div
                role="tablist"
                aria-label="Chế độ xem Trung tâm dữ liệu"
                className="inline-flex rounded-lg bg-[#F3F4F6] p-1 gap-1"
              >
                <button
                  type="button"
                  role="tab"
                  aria-selected={activeTab === "tai-lieu"}
                  onClick={() => selectTab("tai-lieu")}
                  className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-bold transition-colors ${
                    activeTab === "tai-lieu"
                      ? "bg-white text-[#004B8F] shadow-2xs"
                      : "text-[#4B5563] hover:text-[#111827]"
                  }`}
                >
                  <FileText aria-hidden="true" className="h-3.5 w-3.5" />
                  TÀI LIỆU ({filteredDocs.length})
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={activeTab === "kho-bang"}
                  onClick={() => selectTab("kho-bang")}
                  className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-bold transition-colors ${
                    activeTab === "kho-bang"
                      ? "bg-white text-[#004B8F] shadow-2xs"
                      : "text-[#4B5563] hover:text-[#111827]"
                  }`}
                >
                  <FileSpreadsheet aria-hidden="true" className="h-3.5 w-3.5" />
                  KHO BẢNG ({filteredTables.length})
                  {cumulativeWarningCount > 0 && (
                    <Badge className="bg-amber-100 text-[#A16207] border border-amber-300 text-[10px] font-mono tabular-nums">
                      {cumulativeWarningCount} cảnh báo
                    </Badge>
                  )}
                </button>
              </div>

              <div className="relative flex-1 max-w-sm">
                <Search
                  aria-hidden="true"
                  className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-[#6B7280]"
                />
                <Input
                  id="kb-search-input"
                  aria-label="Tìm kiếm tài liệu hoặc bảng số liệu"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Tìm số hiệu, trích yếu, tên sheet không dấu…"
                  className="pl-9 bg-[#F9FAFB] border-[#E5E7EB]"
                />
              </div>
            </div>

            {activeTab === "tai-lieu" ? (
              <div className="space-y-3">
                <div className="flex items-center gap-1.5 flex-wrap">
                  {(
                    [
                      ["all", "Tất cả tầng"],
                      ["trung_uong", "Trung ương"],
                      ["dia_phuong", "Địa phương"],
                      ["kho_rieng", "Kho riêng cơ quan"],
                    ] as const
                  ).map(([val, label]) => (
                    <button
                      key={val}
                      type="button"
                      onClick={() => setTierFilter(val)}
                      className={`px-2.5 py-1 rounded-lg text-xs font-semibold border transition-colors ${
                        tierFilter === val
                          ? "bg-[#EBF4FC] text-[#004B8F] border-[#004B8F]/30"
                          : "bg-white text-[#4B5563] border-[#E5E7EB] hover:bg-[#F3F4F6]"
                      }`}
                    >
                      {label}
                    </button>
                  ))}
                </div>

                {loading ? (
                  <div className="rounded-xl border border-[#E5E7EB] bg-white p-8 text-center text-xs text-[#6B7280]">
                    Đang tải danh mục văn bản nội bộ…
                  </div>
                ) : filteredDocs.length === 0 ? (
                  <div className="rounded-xl border border-[#E5E7EB] bg-white p-8 text-center text-xs text-[#6B7280]">
                    Không có tài liệu nào khớp điều kiện lọc hiện tại.
                  </div>
                ) : (
                  <div className="divide-y divide-[#E5E7EB] rounded-xl border border-[#E5E7EB] bg-white overflow-hidden">
                    {filteredDocs.map((doc) => (
                      <div
                        key={doc.id}
                        className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-4 hover:bg-[#F9FAFB] transition-colors"
                      >
                        <div className="space-y-1 min-w-0">
                          <div className="flex items-center gap-2 flex-wrap">
                            <span className="font-mono text-xs font-bold text-[#004B8F]">
                              {doc.doc_number}
                            </span>
                            <Badge
                              variant="outline"
                              className="text-[11px] border-[#E5E7EB] bg-[#F9FAFB]"
                            >
                              {formatTierLabel(doc.tier)}
                            </Badge>
                            {doc.status !== "con_hieu_luc" && (
                              <Badge className="bg-amber-100 text-[#A16207] border border-amber-300 text-[10px]">
                                Cần rà soát hiệu lực
                              </Badge>
                            )}
                          </div>
                          <h4 className="text-sm font-semibold text-[#111827]">
                            {doc.title}
                          </h4>
                          <p className="text-xs text-[#4B5563] line-clamp-2">
                            {doc.summary}
                          </p>
                        </div>

                        <div className="shrink-0 flex items-center gap-2">
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            onClick={() =>
                              setViewerTarget({ kind: "official", doc })
                            }
                            className="text-xs border-[#E5E7EB]"
                          >
                            <Eye aria-hidden="true" className="h-3.5 w-3.5 mr-1 text-[#004B8F]" />
                            Xem văn bản
                          </Button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ) : (
              <div className="space-y-4">
                {filteredTables.length === 0 ? (
                  <div className="rounded-xl border border-dashed border-[#D1D5DB] bg-white p-8 text-center text-xs text-[#6B7280]">
                    Chưa có bảng số liệu bóc tách nào trong KHO BẢNG. Hãy nạp tệp .xlsx để hệ thống tự động tách từng sheet và kiểm tra dòng lũy kế.
                  </div>
                ) : (
                  filteredTables.map((tb) => (
                    <article
                      key={tb.id}
                      className="rounded-xl border border-[#E5E7EB] bg-white overflow-hidden shadow-2xs"
                    >
                      <div className="border-b border-[#E5E7EB] bg-[#F9FAFB] px-4 py-3 flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2 min-w-0">
                          <FileSpreadsheet
                            aria-hidden="true"
                            className="h-4 w-4 text-[#15803D] shrink-0"
                          />
                          <span className="text-xs font-bold text-[#111827] truncate">
                            {tb.source_title}
                          </span>
                          <Badge
                            variant="outline"
                            className="font-mono text-[11px] bg-white border-[#E5E7EB]"
                          >
                            Sheet: {tb.sheet_name}
                          </Badge>
                        </div>
                        {tb.has_cumulative_warning && (
                          <Badge className="bg-amber-100 text-[#A16207] border border-amber-400 text-[11px] font-semibold">
                            <AlertTriangle
                              aria-hidden="true"
                              className="h-3.5 w-3.5 mr-1"
                            />
                            Cảnh báo dòng Lũy kế / Cộng dồn
                          </Badge>
                        )}
                      </div>

                      {tb.has_cumulative_warning && tb.warning_detail && (
                        <div
                          role="alert"
                          className="border-b border-amber-200 bg-amber-50/90 px-4 py-2 text-xs text-amber-950 font-medium"
                        >
                          {tb.warning_detail}
                        </div>
                      )}

                      <div className="overflow-x-auto">
                        <table className="w-full text-left border-collapse text-xs">
                          <thead>
                            <tr className="border-b border-[#E5E7EB] bg-[#F3F4F6]">
                              {tb.headers.map((h, i) => (
                                <th
                                  key={i}
                                  className="px-3 py-2 font-bold text-[#111827] whitespace-nowrap"
                                >
                                  {h || `Cột ${i + 1}`}
                                </th>
                              ))}
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-[#F3F4F6]">
                            {tb.rows.slice(0, 12).map((row, rIdx) => (
                              <tr key={rIdx} className="hover:bg-[#F9FAFB]">
                                {row.map((cell, cIdx) => (
                                  <td
                                    key={cIdx}
                                    className="px-3 py-1.5 text-[#374151] tabular-nums"
                                  >
                                    {cell}
                                  </td>
                                ))}
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </article>
                  ))
                )}
              </div>
            )}
          </div>
        </div>

        <DirectDocumentViewerDialog
          open={Boolean(viewerTarget)}
          onOpenChange={(open) => {
            if (!open) setViewerTarget(null);
          }}
          target={viewerTarget}
        />

        {/* Create Folder Dialog */}
        <Dialog open={folderDialogOpen} onOpenChange={setFolderDialogOpen}>
          <DialogContent className="sm:max-w-md bg-white border-[#E5E7EB]">
            <DialogHeader>
              <DialogTitle className="text-base font-bold text-[#111827]">
                Tạo thư mục kho dữ liệu
              </DialogTitle>
            </DialogHeader>
            <form
              onSubmit={(e) => void handleCreateFolder(e)}
              className="space-y-4"
            >
              <div className="space-y-1.5">
                <label
                  htmlFor="kb-folder-name"
                  className="text-xs font-semibold text-[#111827]"
                >
                  Tên thư mục
                </label>
                <Input
                  id="kb-folder-name"
                  value={folderName}
                  onChange={(e) => setFolderName(e.target.value)}
                  placeholder="Ví dụ: Hồ sơ giải phóng mặt bằng 2026"
                  required
                />
              </div>
              <DialogFooter className="gap-2">
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => setFolderDialogOpen(false)}
                >
                  Hủy
                </Button>
                <Button
                  type="submit"
                  className="bg-[#004B8F] hover:bg-[#003B73] text-white"
                >
                  Tạo thư mục
                </Button>
              </DialogFooter>
            </form>
          </DialogContent>
        </Dialog>

        {/* Upload KB Document / Excel Dialog */}
        <Dialog open={uploadDialogOpen} onOpenChange={setUploadDialogOpen}>
          <DialogContent className="sm:max-w-lg bg-white border-[#E5E7EB]">
            <DialogHeader>
              <DialogTitle className="text-base font-bold text-[#111827]">
                Nạp tài liệu hoặc bảng số liệu Excel vào Kho
              </DialogTitle>
            </DialogHeader>
            <form
              onSubmit={(e) => void handleUploadDoc(e)}
              className="space-y-4"
            >
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="space-y-1.5">
                  <label
                    htmlFor="kb-doc-number"
                    className="text-xs font-semibold text-[#111827]"
                  >
                    Số ký hiệu
                  </label>
                  <Input
                    id="kb-doc-number"
                    value={docNumber}
                    onChange={(e) => setDocNumber(e.target.value)}
                    placeholder="Ví dụ: 128/BC-UBND"
                    required
                  />
                </div>
                <div className="space-y-1.5">
                  <label
                    htmlFor="kb-doc-tier"
                    className="text-xs font-semibold text-[#111827]"
                  >
                    Phân tầng kho
                  </label>
                  <select
                    id="kb-doc-tier"
                    value={docTier}
                    onChange={(e) => setDocTier(e.target.value as DocTier)}
                    className="h-9 w-full rounded-md border border-[#E5E7EB] bg-white px-3 text-xs font-medium text-[#111827]"
                  >
                    <option value="kho_rieng">Kho riêng cơ quan</option>
                    <option value="dia_phuong">Văn bản địa phương</option>
                    <option value="trung_uong">Văn bản Trung ương</option>
                  </select>
                </div>
              </div>
              <div className="space-y-1.5">
                <label
                  htmlFor="kb-doc-title"
                  className="text-xs font-semibold text-[#111827]"
                >
                  Trích yếu tên tài liệu (để trống sẽ tự rút trích)
                </label>
                <Input
                  id="kb-doc-title"
                  value={docTitle}
                  onChange={(e) => setDocTitle(e.target.value)}
                  placeholder="Ví dụ: Báo cáo thu ngân sách tháng 11/2026"
                />
              </div>
              <div className="space-y-1.5">
                <label
                  htmlFor="kb-upload-file"
                  className="text-xs font-semibold text-[#111827]"
                >
                  Chọn tệp (.xlsx, .docx, .pdf, .txt)
                </label>
                <Input
                  ref={uploadInputRef}
                  id="kb-upload-file"
                  type="file"
                  accept=".xlsx,.docx,.pdf,.txt,.md,.csv"
                  onChange={(e) => setUploadFile(e.target.files?.[0] ?? null)}
                  required
                />
              </div>
              <DialogFooter className="gap-2">
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => setUploadDialogOpen(false)}
                >
                  Hủy
                </Button>
                <Button
                  type="submit"
                  disabled={!uploadFile || uploading}
                  className="bg-[#004B8F] hover:bg-[#003B73] text-white"
                >
                  {uploading ? "Đang phân tích & nạp kho…" : "Nạp vào Trung tâm dữ liệu"}
                </Button>
              </DialogFooter>
            </form>
          </DialogContent>
        </Dialog>
      </div>
    </ViewTransition>
  );
}
