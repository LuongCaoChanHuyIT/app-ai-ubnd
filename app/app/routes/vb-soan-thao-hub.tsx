import { useEffect, useState, ViewTransition } from "react";
import { Link, useOutletContext } from "react-router";
import {
  BookCheck,
  Clock,
  FilePenLine,
  FileText,
  Search,
  Settings2,
  Trash2,
} from "lucide-react";
import {
  apiRequest,
  type Nd30CatalogType,
  type Nd30DraftItem,
  type WorkspaceOutletContext,
} from "~/lib/api";
import { ND124_COMPLAINT_CATALOG } from "~/lib/nd30-paper-helpers";
import { matchesVietnameseQuery } from "~/lib/vietnamese-search";
import { ModuleHeader } from "~/components/workspace/module-surface";
import { Badge } from "~/components/ui/badge";
import { Button } from "~/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "~/components/ui/dialog";
import { Input } from "~/components/ui/input";

export function meta() {
  return [{ title: "Soạn thảo văn bản Nghị định 30 | Workspace - Trợ lý cơ sở" }];
}

export const ND30_CLIENT_CATALOG: readonly Nd30CatalogType[] = [
  {
    slug: "cong-van",
    doc_type: "Công văn",
    symbol_hint: "Số: …/UBND-VP",
    category: "Điều hành thường xuyên",
    description: "Trao đổi nghiệp vụ, đôn đốc tiến độ, phúc đáp cơ quan cấp trên và công dân.",
  },
  {
    slug: "quyet-dinh",
    doc_type: "Quyết định",
    symbol_hint: "Số: …/QĐ-UBND",
    category: "Áp dụng pháp luật",
    description: "Thành lập tổ công tác, phê duyệt phương án, khen thưởng, xử lý hành chính.",
  },
  {
    slug: "thong-bao",
    doc_type: "Thông báo",
    symbol_hint: "Số: …/TB-UBND",
    category: "Điều hành thường xuyên",
    description: "Thông báo kết luận cuộc họp, lịch tiếp công dân, thời gian nghỉ lễ, niêm yết.",
  },
  {
    slug: "to-trinh",
    doc_type: "Tờ trình",
    symbol_hint: "Số: …/TTr-UBND",
    category: "Tham mưu trình duyệt",
    description: "Kính trình HĐND hoặc cấp trên xem xét phê duyệt chủ trương, đề án, dự toán.",
  },
  {
    slug: "bao-cao",
    doc_type: "Báo cáo",
    symbol_hint: "Số: …/BC-UBND",
    category: "Tổng hợp định kỳ",
    description: "Báo cáo tình hình KT-XH tháng/quý/năm, báo cáo chuyên đề và kết quả giải quyết.",
  },
  {
    slug: "giay-moi",
    doc_type: "Giấy mời",
    symbol_hint: "Số: …/GM-UBND",
    category: "Hội họp & Tiếp dân",
    description: "Mời họp giao ban, hội nghị triển khai nhiệm vụ, buổi đối thoại hoặc hòa giải.",
  },
  {
    slug: "ke-hoach",
    doc_type: "Kế hoạch",
    symbol_hint: "Số: …/KH-UBND",
    category: "Hoạch định & Chuyên đề",
    description: "Xác định mục tiêu, chỉ tiêu, phân công phòng ban và tiến độ tổ chức thực hiện.",
  },
  {
    slug: "bien-ban",
    doc_type: "Biên bản",
    symbol_hint: "Số: …/BB-UBND",
    category: "Hội họp & Kiểm tra",
    description: "Ghi nhận nội dung cuộc họp, kiểm tra hiện trạng trật tự đô thị, hòa giải cơ sở.",
  },
  {
    slug: "chuong-trinh",
    doc_type: "Chương trình",
    symbol_hint: "Số: …/CTr-UBND",
    category: "Hoạch định & Chuyên đề",
    description: "Chương trình công tác trọng tâm năm, quý của UBND và hệ thống chính trị.",
  },
  {
    slug: "cong-dien",
    doc_type: "Công điện",
    symbol_hint: "Số: …/CĐ-UBND",
    category: "Chỉ đạo khẩn cấp",
    description: "Chỉ đạo hỏa tốc ứng phó mưa bão, ngập úng, dịch bệnh và tình huống khẩn cấp.",
  },
  {
    slug: "huong-dan",
    doc_type: "Hướng dẫn",
    symbol_hint: "Số: …/HD-UBND",
    category: "Nghiệp vụ chuyên môn",
    description: "Hướng dẫn chi tiết quy trình thực hiện thủ tục, biểu mẫu thống kê cho khu phố.",
  },
  {
    slug: "quy-che",
    doc_type: "Quy chế",
    symbol_hint: "Số: …/QC-UBND",
    category: "Quản trị nội bộ",
    description: "Quy chế làm việc của cơ quan, quy chế phối hợp liên ngành tại địa phương.",
  },
  {
    slug: "quy-dinh",
    doc_type: "Quy định",
    symbol_hint: "Số: …/QyĐ-UBND",
    category: "Quản trị nội bộ",
    description: "Quy định quản lý tài sản công, văn thư lưu trữ, tiếp nhận phản ánh nội bộ.",
  },
  {
    slug: "phuong-an",
    doc_type: "Phương án",
    symbol_hint: "Số: …/PA-UBND",
    category: "Hoạch định & Chuyên đề",
    description: "Phương án bảo đảm ANTT, PCCC, cưỡng chế hoặc bố trí lực lượng trực cao điểm.",
  },
  {
    slug: "giay-gioi-thieu",
    doc_type: "Giấy giới thiệu",
    symbol_hint: "Số: …/GGT-UBND",
    category: "Hành chính văn phòng",
    description: "Giới thiệu cán bộ, công chức đi liên hệ công tác, xác minh hồ sơ tại đơn vị bạn.",
  },
  ...ND124_COMPLAINT_CATALOG,
];

type CatalogFilterGroup = "all" | "nd30" | "nd124";

export default function VbSoanThaoHubPage() {
  const ctx = useOutletContext<WorkspaceOutletContext>();
  const [docTypes, setDocTypes] = useState<readonly Nd30CatalogType[]>(
    ND30_CLIENT_CATALOG,
  );
  const [drafts, setDrafts] = useState<Nd30DraftItem[]>([]);
  const [query, setQuery] = useState("");
  const [filterGroup, setFilterGroup] = useState<CatalogFilterGroup>("all");
  const [templateDialogOpen, setTemplateDialogOpen] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");

  async function loadCatalog() {
    setErrorMsg("");
    try {
      const res = await apiRequest<{
        doc_types: Nd30CatalogType[];
        complaint_templates?: Nd30CatalogType[];
        all_templates?: Nd30CatalogType[];
        drafts: Nd30DraftItem[];
      }>("/api/soan-thao/catalog");
      if (res.all_templates && res.all_templates.length >= 15) {
        setDocTypes(res.all_templates);
      } else if (res.doc_types && res.doc_types.length >= 15) {
        setDocTypes([...res.doc_types, ...(res.complaint_templates || ND124_COMPLAINT_CATALOG)]);
      }
      setDrafts(res.drafts || []);
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Không thể tải danh mục soạn thảo.",
      );
    }
  }

  useEffect(() => {
    void loadCatalog();
  }, [ctx.currentUser?.email, ctx.activeTenantSlug]);

  async function handleDeleteDraft(draftId: number) {
    try {
      await apiRequest(`/api/soan-thao/drafts/${draftId}`, { method: "DELETE" });
      setDrafts((prev) => prev.filter((d) => d.id !== draftId));
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Không thể xóa bản nháp.",
      );
    }
  }

  const filteredTypes = docTypes.filter((item) => {
    const isNd124 = item.slug.startsWith("kn-");
    if (filterGroup === "nd30" && isNd124) return false;
    if (filterGroup === "nd124" && !isNd124) return false;
    return matchesVietnameseQuery(
      `${item.template_title || item.doc_type} ${item.doc_type} ${item.category} ${item.description}`,
      query,
    );
  });

  return (
    <ViewTransition>
      <div className="space-y-6">
        <ModuleHeader.Root>
          <ModuleHeader.Content>
            <ModuleHeader.Eyebrow>
              AI TRỢ LÝ · PHỤ LỤC I NGHỊ ĐỊNH 30/2020/NĐ-CP
            </ModuleHeader.Eyebrow>
            <ModuleHeader.Title>Soạn thảo văn bản hành chính</ModuleHeader.Title>
            <ModuleHeader.Description>
              Chọn một trong 15 thể loại văn bản chuẩn hóa để mở Trình soạn thảo trang giấy A4 kết hợp Trợ lý AI kiểm định thể thức 5 tiêu chí và xuất tệp .docx.
            </ModuleHeader.Description>
          </ModuleHeader.Content>
          <ModuleHeader.Actions>
            <Button
              type="button"
              variant="outline"
              onClick={() => setTemplateDialogOpen(true)}
              className="border-[#E5E7EB] text-xs font-semibold"
            >
              <Settings2 aria-hidden="true" className="h-4 w-4 mr-1.5 text-[#004B8F]" />
              Quản lý mẫu
            </Button>
          </ModuleHeader.Actions>
        </ModuleHeader.Root>

        {errorMsg && (
          <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-[#B91C1C]">
            {errorMsg}
          </div>
        )}

        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="relative w-full max-w-md">
            <Search
              aria-hidden="true"
              className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-[#6B7280]"
            />
            <Input
              id="nd30-catalog-search"
              aria-label="Tìm loại văn bản hành chính"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Tìm theo tên loại văn bản (Công văn, Quyết định, Khiếu nại…)"
              className="pl-9 bg-white border-[#E5E7EB]"
            />
          </div>

          <div role="group" aria-label="Lọc nhóm biểu mẫu" className="inline-flex flex-wrap gap-1.5">
            {(
              [
                { key: "all", label: `Tất cả (${docTypes.length})` },
                { key: "nd30", label: "Hành chính NĐ 30/2020" },
                { key: "nd124", label: "Giải quyết khiếu nại NĐ 124/2020" },
              ] as const
            ).map((pill) => (
              <button
                key={pill.key}
                type="button"
                aria-pressed={filterGroup === pill.key}
                onClick={() => setFilterGroup(pill.key)}
                className={
                  filterGroup === pill.key
                    ? "rounded-lg border border-[#004B8F] bg-[#EBF4FC] px-3 py-1.5 text-xs font-semibold text-[#004B8F] tabular-nums"
                    : "rounded-lg border border-[#E5E7EB] bg-white px-3 py-1.5 text-xs font-medium text-[#4B5563] hover:bg-[#F3F4F6] transition-colors tabular-nums"
                }
              >
                {pill.label}
              </button>
            ))}
          </div>
        </div>

        {/* NĐ30 & NĐ124 Document Type Grid */}
        <section aria-label="Danh mục 22 loại văn bản hành chính và giải quyết khiếu nại">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5 gap-3.5">
            {filteredTypes.map((item) => (
              <Link
                key={item.slug}
                to={`/van-ban/soan-thao/${item.slug}`}
                className="group flex flex-col justify-between rounded-xl border border-[#E5E7EB] bg-white p-4 hover:border-[#004B8F] hover:shadow-xs transition-colors"
              >
                <div className="space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#EBF4FC] text-[#004B8F]">
                      <FilePenLine aria-hidden="true" className="h-4 w-4" />
                    </span>
                    <Badge
                      variant="outline"
                      className="font-mono text-[10px] border-[#E5E7EB] bg-[#F9FAFB]"
                    >
                      {item.symbol_hint.replace(/\.\.\.\//g, "…/")}
                    </Badge>
                  </div>
                  <h3 className="text-sm font-bold text-[#111827] group-hover:text-[#004B8F]">
                    {item.template_title || item.doc_type}
                  </h3>
                  <p className="text-[11px] text-[#4B5563] line-clamp-3 leading-relaxed">
                    {item.description}
                  </p>
                </div>
                <div className="pt-3 mt-3 border-t border-[#F3F4F6] text-[11px] font-semibold text-[#004B8F]">
                  Mở khung soạn thảo →
                </div>
              </Link>
            ))}
          </div>
        </section>

        {/* Draft History (Autosave) */}
        <section className="space-y-3">
          <div className="flex items-center gap-2">
            <Clock aria-hidden="true" className="h-4 w-4 text-[#004B8F]" />
            <h3 className="text-sm font-bold text-[#111827]">
              Lịch sử soạn thảo ({drafts.length})
            </h3>
          </div>

          {drafts.length === 0 ? (
            <div className="rounded-xl border border-dashed border-[#D1D5DB] bg-white p-6 text-center text-xs text-[#6B7280]">
              Chưa có bản nháp nào được lưu tự động. Hãy chọn một mẫu văn bản ở trên để bắt đầu soạn thảo.
            </div>
          ) : (
            <div className="divide-y divide-[#E5E7EB] rounded-xl border border-[#E5E7EB] bg-white overflow-hidden">
              {drafts.map((d) => (
                <div
                  key={d.id}
                  className="p-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3 hover:bg-[#F9FAFB]"
                >
                  <div className="min-w-0 space-y-1">
                    <div className="flex items-center gap-2 flex-wrap">
                      <Badge className="bg-[#EBF4FC] text-[#004B8F] border border-[#004B8F]/20 text-[11px]">
                        {d.doc_type}
                      </Badge>
                      <Badge
                        variant="outline"
                        className="font-mono tabular-nums text-[11px] border-emerald-300 text-[#15803D] bg-emerald-50"
                      >
                        Đã lưu · {d.audit_score}/100 điểm NĐ30
                      </Badge>
                      {d.outgoing_doc_id && (
                        <Link
                          to={`/van-ban/di/${d.outgoing_doc_id}`}
                          className="text-[11px] font-semibold text-[#6D28D9] hover:underline"
                        >
                          Đã chuyển sang Văn bản đi #{d.outgoing_doc_id}
                        </Link>
                      )}
                    </div>
                    <Link
                      to={`/van-ban/soan-thao/${d.doc_slug}?draftId=${d.id}`}
                      className="block text-sm font-semibold text-[#111827] hover:text-[#004B8F] truncate"
                    >
                      {d.title}
                    </Link>
                  </div>

                  <div className="shrink-0 flex items-center gap-2">
                    <Link
                      to={`/van-ban/soan-thao/${d.doc_slug}?draftId=${d.id}`}
                      className="px-3 py-1.5 rounded-lg bg-[#F3F4F6] hover:bg-[#EBF4FC] text-xs font-semibold text-[#111827] hover:text-[#004B8F]"
                    >
                      Tiếp tục soạn
                    </Link>
                    <button
                      type="button"
                      onClick={() => void handleDeleteDraft(d.id)}
                      aria-label={`Xóa bản nháp ${d.title}`}
                      className="p-1.5 rounded-md text-[#6B7280] hover:text-[#B91C1C] hover:bg-red-50"
                    >
                      <Trash2 aria-hidden="true" className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        <Dialog open={templateDialogOpen} onOpenChange={setTemplateDialogOpen}>
          <DialogContent className="sm:max-w-xl bg-white border-[#E5E7EB]">
            <DialogHeader>
              <DialogTitle className="flex items-center gap-2 text-base font-bold text-[#111827]">
                <BookCheck aria-hidden="true" className="h-4 w-4 text-[#004B8F]" />
                Quản lý mẫu thể thức Nghị định 30/2020/NĐ-CP
              </DialogTitle>
            </DialogHeader>
            <div className="space-y-2.5 text-xs text-[#374151] leading-relaxed">
              <p>
                Hệ thống chuẩn hóa sẵn 15 thể loại văn bản hành chính theo Phụ lục I Nghị định 30/2020/NĐ-CP và Luật Tổ chức chính quyền địa phương số 65/2025/QH15:
              </p>
              <ul className="list-disc pl-5 space-y-1">
                <li>Phông chữ chuẩn: Times New Roman, cỡ chữ 13pt–14pt, khổ giấy A4 (lề trái 30mm, phải 15mm, trên/dưới 20mm).</li>
                <li>Tự động phân định thẩm quyền ký TM. ỦY BAN NHÂN DÂN (tập thể) và CHỦ TỊCH (thẩm quyền riêng).</li>
                <li>Tự động rà soát căn cứ pháp lý hết hiệu lực và từ ngữ khẩu ngữ trước khi chuyển sang Văn bản đi.</li>
              </ul>
              <div className="pt-2 flex justify-end">
                <Button
                  type="button"
                  onClick={() => setTemplateDialogOpen(false)}
                  className="bg-[#004B8F] text-white"
                >
                  Đóng
                </Button>
              </div>
            </div>
          </DialogContent>
        </Dialog>
      </div>
    </ViewTransition>
  );
}
