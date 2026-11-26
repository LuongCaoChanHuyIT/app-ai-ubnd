import { useEffect, useState, ViewTransition } from "react";
import { Link, useOutletContext } from "react-router";
import { FilePenLine, Lock, Search } from "lucide-react";
import {
  apiRequest,
  type OutgoingDocItem,
  type WorkspaceOutletContext,
} from "~/lib/api";
import { ModuleHeader } from "~/components/workspace/module-surface";
import { Badge } from "~/components/ui/badge";
import { Input } from "~/components/ui/input";

export function meta() {
  return [{ title: "Văn bản đi | Workspace - Trợ lý cơ sở" }];
}

const OUT_STATUS: Record<string, string> = {
  du_thao: "Dự thảo",
  cho_ky: "Chờ ký duyệt",
  hoan_thanh: "Đã phát hành",
};

export default function VbDiListPage() {
  const ctx = useOutletContext<WorkspaceOutletContext>();
  const [docs, setDocs] = useState<OutgoingDocItem[]>([]);
  const [query, setQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState("");

  useEffect(() => {
    let active = true;
    async function load() {
      setLoading(true);
      setErrorMsg("");
      try {
        const qs = new URLSearchParams();
        if (query.trim()) qs.set("q", query.trim());
        if (statusFilter) qs.set("status", statusFilter);
        const res = await apiRequest<{ documents: OutgoingDocItem[] }>(
          `/api/van-ban/di?${qs.toString()}`,
        );
        if (active) setDocs(res.documents || []);
      } catch (err) {
        if (active) {
          setErrorMsg(
            err instanceof Error ? err.message : "Không thể tải Sổ văn bản đi.",
          );
        }
      } finally {
        if (active) setLoading(false);
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, [query, statusFilter, ctx.currentUser?.email, ctx.activeTenantSlug]);

  return (
    <ViewTransition>
      <div className="space-y-5">
        <ModuleHeader.Root>
          <ModuleHeader.Content>
            <ModuleHeader.Eyebrow>
              VĂN BẢN · SỔ QUẢN LÝ PHÁT HÀNH VĂN BẢN ĐI
            </ModuleHeader.Eyebrow>
            <ModuleHeader.Title>Văn bản đi ({docs.length})</ModuleHeader.Title>
            <ModuleHeader.Description>
              Quản lý toàn bộ dự thảo chuyển từ Trình soạn thảo Nghị định 30, văn bản chờ ký và văn bản đã cấp số phát hành chính thức.
            </ModuleHeader.Description>
          </ModuleHeader.Content>
          <ModuleHeader.Actions>
            <Link
              to="/van-ban/soan-thao"
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#004B8F] hover:bg-[#003B73] px-3.5 py-2 text-xs font-semibold text-white transition-colors"
            >
              <FilePenLine aria-hidden="true" className="h-4 w-4" />
              Soạn thảo văn bản mới
            </Link>
          </ModuleHeader.Actions>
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
              id="vb-di-search"
              aria-label="Tìm kiếm văn bản đi"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Tìm số phát hành, trích yếu, nơi nhận…"
              className="pl-9 bg-[#F9FAFB] border-[#E5E7EB]"
            />
          </div>
          <select
            aria-label="Lọc trạng thái văn bản đi"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="h-9 rounded-lg border border-[#E5E7EB] bg-white px-3 text-xs font-medium"
          >
            <option value="">Tất cả trạng thái</option>
            <option value="du_thao">Dự thảo</option>
            <option value="cho_ky">Chờ ký duyệt</option>
            <option value="hoan_thanh">Đã phát hành</option>
          </select>
        </div>

        <div className="rounded-xl border border-[#E5E7EB] bg-white overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="border-b border-[#E5E7EB] bg-[#F3F4F6] text-[11px] font-bold uppercase tracking-wider text-[#4B5563]">
                <th className="px-3.5 py-3">SỐ PHÁT HÀNH</th>
                <th className="px-3.5 py-3">LOẠI VĂN BẢN</th>
                <th className="px-3.5 py-3">TRÍCH YẾU</th>
                <th className="px-3.5 py-3">NƠI NHẬN</th>
                <th className="px-3.5 py-3">NGƯỜI KÝ</th>
                <th className="px-3.5 py-3">NGÀY TẠO</th>
                <th className="px-3.5 py-3">TRẠNG THÁI</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#F3F4F6]">
              {loading ? (
                <tr>
                  <td colSpan={7} className="p-8 text-center text-[#6B7280]">
                    Đang tải sổ văn bản đi…
                  </td>
                </tr>
              ) : docs.length === 0 ? (
                <tr>
                  <td colSpan={7} className="p-8 text-center text-[#6B7280]">
                    Chưa có văn bản đi nào.
                  </td>
                </tr>
              ) : (
                docs.map((doc) => (
                  <tr key={doc.id} className="hover:bg-[#F9FAFB] transition-colors">
                    <td className="px-3.5 py-3 font-mono font-bold text-[#004B8F]">
                      <Link to={`/van-ban/di/${doc.id}`} className="hover:underline">
                        {doc.issue_number || "Chờ cấp số"}
                      </Link>
                    </td>
                    <td className="px-3.5 py-3">{doc.doc_type}</td>
                    <td className="px-3.5 py-3 max-w-md">
                      <div className="flex items-center gap-1.5 flex-wrap">
                        {doc.security_level !== "thuong" && (
                          <Badge className="bg-red-100 text-[#B91C1C] border border-red-300 text-[10px]">
                            <Lock aria-hidden="true" className="h-2.5 w-2.5 mr-0.5" />
                            MẬT
                          </Badge>
                        )}
                        <Link
                          to={`/van-ban/di/${doc.id}`}
                          className="font-semibold text-[#111827] hover:text-[#004B8F]"
                        >
                          {doc.title}
                        </Link>
                      </div>
                    </td>
                    <td className="px-3.5 py-3 text-[#374151]">{doc.recipient || "—"}</td>
                    <td className="px-3.5 py-3 text-[#374151]">{doc.signer || "—"}</td>
                    <td className="px-3.5 py-3 font-mono tabular-nums text-[#6B7280]">
                      {(doc.created_at || "").slice(0, 10)}
                    </td>
                    <td className="px-3.5 py-3">
                      <Badge
                        className={
                          doc.status === "hoan_thanh"
                            ? "bg-emerald-50 text-[#15803D] border border-emerald-200 text-[11px]"
                            : "bg-amber-50 text-[#A16207] border border-amber-200 text-[11px]"
                        }
                      >
                        {OUT_STATUS[doc.status] || doc.status}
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
