import { useEffect, useState, ViewTransition } from "react";
import { Link, useOutletContext } from "react-router";
import { FilePlus2, Lock, Search } from "lucide-react";
import {
  apiRequest,
  type IncomingDocItem,
  type WorkspaceOutletContext,
} from "~/lib/api";
import { ModuleHeader } from "~/components/workspace/module-surface";
import { Badge } from "~/components/ui/badge";
import { Input } from "~/components/ui/input";

export function meta() {
  return [{ title: "Văn bản đến | Workspace - Trợ lý cơ sở" }];
}

const STATUS_LABELS: Record<string, string> = {
  tiep_nhan: "Mới tiếp nhận",
  cho_phan_cong: "Chờ phân công",
  da_phan_cong: "Đã phân công",
  dang_xu_ly: "Đang xử lý",
  da_xu_ly: "Đã hoàn thành",
  thu_hoi: "Thu hồi",
};

export default function VbDenListPage() {
  const ctx = useOutletContext<WorkspaceOutletContext>();
  const [docs, setDocs] = useState<IncomingDocItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [query, setQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [urgencyFilter, setUrgencyFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState("");

  const canCreateIncoming =
    ctx.currentUser?.role === "owner" ||
    ["super_admin", "ward_admin", "agency_leader", "dept_head", "clerk"].includes(
      ctx.currentUser?.rbac_role || "",
    );

  useEffect(() => {
    let active = true;
    async function load() {
      setLoading(true);
      setErrorMsg("");
      try {
        const qs = new URLSearchParams();
        qs.set("page", String(page));
        if (query.trim()) qs.set("q", query.trim());
        if (statusFilter) qs.set("status", statusFilter);
        if (urgencyFilter) qs.set("urgency", urgencyFilter);
        const res = await apiRequest<{
          total: number;
          documents: IncomingDocItem[];
        }>(`/api/van-ban/den?${qs.toString()}`);
        if (!active) return;
        setDocs(res.documents || []);
        setTotal(res.total || 0);
      } catch (err) {
        if (!active) return;
        setErrorMsg(
          err instanceof Error ? err.message : "Không thể tải Sổ văn bản đến.",
        );
      } finally {
        if (active) setLoading(false);
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, [page, query, statusFilter, urgencyFilter, ctx.currentUser?.email, ctx.activeTenantSlug]);

  return (
    <ViewTransition>
      <div className="space-y-5">
        <ModuleHeader.Root>
          <ModuleHeader.Content>
            <ModuleHeader.Eyebrow>
              VĂN BẢN · SỔ ĐĂNG KÝ VĂN BẢN ĐẾN CƠ QUAN
            </ModuleHeader.Eyebrow>
            <ModuleHeader.Title>Văn bản đến ({total})</ModuleHeader.Title>
            <ModuleHeader.Description>
              Theo dõi sổ văn bản đến theo đúng thẩm quyền cơ quan ({ctx.currentUser?.agency_id || "UBND"}) và phân quyền độ mật.
            </ModuleHeader.Description>
          </ModuleHeader.Content>
          {canCreateIncoming && (
            <ModuleHeader.Actions>
              <Link
                to="/van-ban/den/tao"
                className="inline-flex items-center gap-1.5 rounded-lg bg-[#004B8F] hover:bg-[#003B73] px-3.5 py-2 text-xs font-semibold text-white transition-colors"
              >
                <FilePlus2 aria-hidden="true" className="h-4 w-4" />
                Tạo văn bản đến
              </Link>
            </ModuleHeader.Actions>
          )}
        </ModuleHeader.Root>

        {errorMsg && (
          <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-[#B91C1C]">
            {errorMsg}
          </div>
        )}

        <div className="flex flex-wrap items-center gap-3 rounded-xl border border-[#E5E7EB] bg-white p-3.5">
          <div className="relative flex-1 min-w-[220px]">
            <Search
              aria-hidden="true"
              className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-[#6B7280]"
            />
            <Input
              id="vb-den-search"
              aria-label="Tìm kiếm văn bản đến"
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setPage(1);
              }}
              placeholder="Tìm số ký hiệu, trích yếu, cơ quan ban hành…"
              className="pl-9 bg-[#F9FAFB] border-[#E5E7EB]"
            />
          </div>
          <select
            aria-label="Lọc trạng thái văn bản đến"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="h-9 rounded-lg border border-[#E5E7EB] bg-white px-3 text-xs font-medium text-[#111827]"
          >
            <option value="">Tất cả trạng thái</option>
            {Object.entries(STATUS_LABELS).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
          <select
            aria-label="Lọc độ khẩn văn bản đến"
            value={urgencyFilter}
            onChange={(e) => setUrgencyFilter(e.target.value)}
            className="h-9 rounded-lg border border-[#E5E7EB] bg-white px-3 text-xs font-medium text-[#111827]"
          >
            <option value="">Mọi độ khẩn</option>
            <option value="thuong">Thường</option>
            <option value="khan">Khẩn</option>
            <option value="thuong_khan">Thượng khẩn</option>
            <option value="hoa_toc">Hỏa tốc</option>
          </select>
        </div>

        <div className="rounded-xl border border-[#E5E7EB] bg-white overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="border-b border-[#E5E7EB] bg-[#F3F4F6] text-[11px] font-bold uppercase tracking-wider text-[#4B5563]">
                <th className="px-3.5 py-3">SỐ ĐẾN</th>
                <th className="px-3.5 py-3">SỐ KÝ HIỆU</th>
                <th className="px-3.5 py-3">TRÍCH YẾU</th>
                <th className="px-3.5 py-3">CƠ QUAN BAN HÀNH</th>
                <th className="px-3.5 py-3">NGÀY NHẬN</th>
                <th className="px-3.5 py-3">HẠN XỬ LÝ</th>
                <th className="px-3.5 py-3">TRẠNG THÁI</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#F3F4F6]">
              {loading ? (
                <tr>
                  <td colSpan={7} className="p-8 text-center text-[#6B7280]">
                    Đang tải sổ văn bản đến…
                  </td>
                </tr>
              ) : docs.length === 0 ? (
                <tr>
                  <td colSpan={7} className="p-8 text-center text-[#6B7280]">
                    Không có văn bản đến nào phù hợp.
                  </td>
                </tr>
              ) : (
                docs.map((doc) => (
                  <tr key={doc.id} className="hover:bg-[#F9FAFB] transition-colors">
                    <td className="px-3.5 py-3 font-mono font-bold tabular-nums text-[#111827]">
                      #{doc.arrival_number}
                    </td>
                    <td className="px-3.5 py-3 font-mono font-semibold text-[#004B8F] whitespace-nowrap">
                      <Link to={`/van-ban/den/${doc.id}`} className="hover:underline">
                        {doc.doc_number}
                      </Link>
                    </td>
                    <td className="px-3.5 py-3 max-w-md">
                      <div className="flex items-center gap-1.5 flex-wrap">
                        {doc.security_level !== "thuong" && (
                          <Badge className="bg-red-100 text-[#B91C1C] border border-red-300 text-[10px]">
                            <Lock aria-hidden="true" className="h-2.5 w-2.5 mr-0.5" />
                            {doc.security_level === "toi_mat" ? "TỐI MẬT" : "MẬT"}
                          </Badge>
                        )}
                        {doc.urgency !== "thuong" && (
                          <Badge className="bg-amber-100 text-[#A16207] border border-amber-300 text-[10px]">
                            {doc.urgency.toUpperCase()}
                          </Badge>
                        )}
                        <Link
                          to={`/van-ban/den/${doc.id}`}
                          className="font-semibold text-[#111827] hover:text-[#004B8F]"
                        >
                          {doc.title}
                        </Link>
                      </div>
                    </td>
                    <td className="px-3.5 py-3 text-[#374151]">{doc.issuer}</td>
                    <td className="px-3.5 py-3 font-mono tabular-nums text-[#4B5563]">
                      {doc.received_date}
                    </td>
                    <td className="px-3.5 py-3 font-mono tabular-nums text-[#4B5563]">
                      {doc.due_date || "—"}
                    </td>
                    <td className="px-3.5 py-3">
                      <Badge variant="outline" className="text-[11px] bg-[#F9FAFB] border-[#E5E7EB]">
                        {STATUS_LABELS[doc.status] || doc.status}
                      </Badge>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </ViewTransition>
  );
}
