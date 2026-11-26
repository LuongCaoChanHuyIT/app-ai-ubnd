import { useDeferredValue, useEffect, useState, ViewTransition } from "react";
import { useOutletContext } from "react-router";
import { LayoutGrid, List, Search } from "lucide-react";
import {
  apiRequest,
  type OfficerWorkloadItem,
  type WorkspaceOutletContext,
} from "~/lib/api";
import { matchesVietnameseQuery } from "~/lib/vietnamese-search";
import { ModuleHeader } from "~/components/workspace/module-surface";
import { Badge } from "~/components/ui/badge";
import { Input } from "~/components/ui/input";

export function meta() {
  return [{ title: "Theo dõi cán bộ | Workspace - Trợ lý cơ sở" }];
}

export default function ExecOfficerWorkloadPage() {
  const ctx = useOutletContext<WorkspaceOutletContext>();
  const [officers, setOfficers] = useState<OfficerWorkloadItem[]>([]);
  const [summary, setSummary] = useState({
    total_officers: 0,
    with_overdue: 0,
    overloaded: 0,
    avg_sla_pct: 100,
  });
  const [query, setQuery] = useState("");
  const deferredQuery = useDeferredValue(query);
  const [deptFilter, setDeptFilter] = useState("");
  const [kpiFilter, setKpiFilter] = useState<"all" | "overdue" | "overloaded">(
    "all",
  );
  const [sortBy, setSortBy] = useState<
    "overdue_desc" | "workload_desc" | "sla_asc"
  >("overdue_desc");
  const [viewMode, setViewMode] = useState<"card" | "table">("table");
  const [errorMsg, setErrorMsg] = useState("");

  useEffect(() => {
    let active = true;
    async function load() {
      setErrorMsg("");
      try {
        const qs = new URLSearchParams();
        qs.set("sort", sortBy);
        if (deptFilter) qs.set("department_id", deptFilter);
        if (kpiFilter !== "all") qs.set("filter_mode", kpiFilter);
        const res = await apiRequest<{
          summary: typeof summary;
          officers: OfficerWorkloadItem[];
        }>(`/api/dieu-hanh/can-bo?${qs.toString()}`);
        if (!active) return;
        setSummary(res.summary);
        setOfficers(res.officers || []);
      } catch (err) {
        if (active) {
          setErrorMsg(
            err instanceof Error
              ? err.message
              : "Không thể tải bảng theo dõi khối lượng công việc cán bộ.",
          );
        }
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, [deptFilter, kpiFilter, sortBy, ctx.currentUser?.email, ctx.activeTenantSlug]);

  const filtered = officers.filter((o) =>
    matchesVietnameseQuery(
      `${o.full_name} ${o.email} ${o.position} ${o.department_id}`,
      deferredQuery,
    ),
  );

  return (
    <ViewTransition>
      <div className="space-y-5">
        <ModuleHeader.Root>
          <ModuleHeader.Content>
            <ModuleHeader.Eyebrow>
              ĐIỀU HÀNH · GIÁM SÁT TẢI CÔNG VIỆC & KỶ LUẬT HÀNH CHÍNH
            </ModuleHeader.Eyebrow>
            <ModuleHeader.Title>Theo dõi cán bộ</ModuleHeader.Title>
            <ModuleHeader.Description>
              Đánh giá khối lượng đầu việc đang xử lý, hồ sơ quá hạn và tỷ lệ hoàn thành đúng hạn (SLA 30 ngày) của đội ngũ cán bộ, công chức.
            </ModuleHeader.Description>
          </ModuleHeader.Content>
        </ModuleHeader.Root>

        {errorMsg && (
          <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-[#B91C1C]">
            {errorMsg}
          </div>
        )}

        {/* 4 Clickable KPI Filter Cards */}
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          <button
            type="button"
            onClick={() => setKpiFilter("all")}
            className={`text-left rounded-xl border p-4 space-y-1 transition-colors ${
              kpiFilter === "all"
                ? "border-[#004B8F] bg-[#EBF4FC]/60"
                : "border-[#E5E7EB] bg-white hover:bg-[#F9FAFB]"
            }`}
          >
            <span className="text-[11px] font-bold uppercase text-[#4B5563]">
              TỔNG CÁN BỘ
            </span>
            <p className="text-2xl font-bold font-mono tabular-nums text-[#111827]">
              {summary.total_officers}
            </p>
          </button>

          <button
            type="button"
            onClick={() => setKpiFilter("overdue")}
            className={`text-left rounded-xl border p-4 space-y-1 transition-colors ${
              kpiFilter === "overdue"
                ? "border-red-400 bg-red-50"
                : "border-[#E5E7EB] bg-white hover:bg-[#F9FAFB]"
            }`}
          >
            <span className="text-[11px] font-bold uppercase text-[#B91C1C]">
              CÓ VIỆC QUÁ HẠN
            </span>
            <p className="text-2xl font-bold font-mono tabular-nums text-[#B91C1C]">
              {summary.with_overdue}
            </p>
          </button>

          <button
            type="button"
            onClick={() => setKpiFilter("overloaded")}
            className={`text-left rounded-xl border p-4 space-y-1 transition-colors ${
              kpiFilter === "overloaded"
                ? "border-amber-400 bg-amber-50"
                : "border-[#E5E7EB] bg-white hover:bg-[#F9FAFB]"
            }`}
          >
            <span className="text-[11px] font-bold uppercase text-[#A16207]">
              QUÁ TẢI (≥12 VIỆC)
            </span>
            <p className="text-2xl font-bold font-mono tabular-nums text-[#A16207]">
              {summary.overloaded}
            </p>
          </button>

          <div className="rounded-xl border border-[#E5E7EB] bg-white p-4 space-y-1">
            <span className="text-[11px] font-bold uppercase text-[#15803D]">
              ĐÚNG HẠN TB (30D)
            </span>
            <p className="text-2xl font-bold font-mono tabular-nums text-[#15803D]">
              {summary.avg_sla_pct.toFixed(1)}%
            </p>
          </div>
        </div>

        {/* Toolbar + Thẻ / Bảng Toggle */}
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#E5E7EB] bg-white p-3.5">
          <div className="flex flex-wrap items-center gap-2.5 flex-1">
            <div className="relative min-w-[220px] flex-1 max-w-sm">
              <Search
                aria-hidden="true"
                className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-[#6B7280]"
              />
              <Input
                id="wl-search-input"
                aria-label="Tìm kiếm cán bộ"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Tìm họ tên, email, chức vụ…"
                className="pl-9 bg-[#F9FAFB] border-[#E5E7EB]"
              />
            </div>

            <select
              aria-label="Lọc phòng ban cán bộ"
              value={deptFilter}
              onChange={(e) => setDeptFilter(e.target.value)}
              className="h-9 rounded-lg border border-[#E5E7EB] bg-white px-3 text-xs font-medium"
            >
              <option value="">Tất cả phòng ban</option>
              <option value="VP">Văn phòng HĐND & UBND</option>
              <option value="KT">Phòng Kinh tế</option>
              <option value="VHXH">Phòng Văn hóa – Xã hội</option>
              <option value="NNMT">Phòng Nông nghiệp & Môi trường</option>
              <option value="TTPVHCC">Trung tâm PVHCC</option>
            </select>

            <select
              aria-label="Sắp xếp bảng tải cán bộ"
              value={sortBy}
              onChange={(e) =>
                setSortBy(
                  e.target.value as
                    | "overdue_desc"
                    | "workload_desc"
                    | "sla_asc",
                )
              }
              className="h-9 rounded-lg border border-[#E5E7EB] bg-white px-3 text-xs font-medium"
            >
              <option value="overdue_desc">Ưu tiên có việc quá hạn</option>
              <option value="workload_desc">Số việc đang ôm giảm dần</option>
              <option value="sla_asc">SLA thấp đến cao</option>
            </select>
          </div>

          <div
            role="group"
            aria-label="Chuyển chế độ hiển thị Thẻ hoặc Bảng"
            className="inline-flex rounded-lg bg-[#F3F4F6] p-1 gap-1"
          >
            <button
              type="button"
              onClick={() => setViewMode("card")}
              className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-xs font-bold ${
                viewMode === "card"
                  ? "bg-white text-[#004B8F] shadow-2xs"
                  : "text-[#4B5563]"
              }`}
            >
              <LayoutGrid aria-hidden="true" className="h-3.5 w-3.5" />
              Thẻ
            </button>
            <button
              type="button"
              onClick={() => setViewMode("table")}
              className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-xs font-bold ${
                viewMode === "table"
                  ? "bg-white text-[#004B8F] shadow-2xs"
                  : "text-[#4B5563]"
              }`}
            >
              <List aria-hidden="true" className="h-3.5 w-3.5" />
              Bảng
            </button>
          </div>
        </div>

        {viewMode === "card" ? (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {filtered.map((o) => (
              <article
                key={o.email}
                className="rounded-xl border border-[#E5E7EB] bg-white p-4 space-y-3 text-xs"
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h3 className="text-sm font-bold text-[#111827]">
                      {o.full_name}
                    </h3>
                    <p className="text-[#6B7280]">{o.position}</p>
                  </div>
                  <Badge variant="outline" className="font-mono text-[10px]">
                    {o.department_id} · {o.agency_id}
                  </Badge>
                </div>
                <div className="grid grid-cols-3 gap-2 rounded-lg bg-[#F9FAFB] p-2.5 text-center font-mono tabular-nums">
                  <div>
                    <p className="text-[10px] text-[#6B7280]">ĐANG ÔM</p>
                    <p className="text-sm font-bold text-[#111827]">
                      {o.active_tasks}
                    </p>
                  </div>
                  <div>
                    <p className="text-[10px] text-[#6B7280]">QUÁ HẠN</p>
                    <p className="text-sm font-bold text-[#B91C1C]">
                      {o.overdue_tasks}
                    </p>
                  </div>
                  <div>
                    <p className="text-[10px] text-[#6B7280]">SLA</p>
                    <p className="text-sm font-bold text-[#15803D]">
                      {o.sla_pct.toFixed(0)}%
                    </p>
                  </div>
                </div>
              </article>
            ))}
          </div>
        ) : (
          <div className="rounded-xl border border-[#E5E7EB] bg-white overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-[#E5E7EB] bg-[#F3F4F6] text-[11px] font-bold uppercase tracking-wider text-[#4B5563]">
                  <th className="px-3.5 py-3">CÁN BỘ</th>
                  <th className="px-3.5 py-3">PHÒNG</th>
                  <th className="px-3.5 py-3">CƠ QUAN</th>
                  <th className="px-3.5 py-3">ĐANG ÔM</th>
                  <th className="px-3.5 py-3">QUÁ HẠN</th>
                  <th className="px-3.5 py-3">SLA</th>
                  <th className="px-3.5 py-3">TUẦN</th>
                  <th className="px-3.5 py-3">TRẠNG THÁI</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F3F4F6]">
                {filtered.map((o) => (
                  <tr key={o.email} className="hover:bg-[#F9FAFB]">
                    <td className="px-3.5 py-3">
                      <p className="font-bold text-[#111827]">{o.full_name}</p>
                      <p className="text-[11px] text-[#6B7280]">{o.position}</p>
                    </td>
                    <td className="px-3.5 py-3 font-mono font-semibold text-[#004B8F]">
                      {o.department_id}
                    </td>
                    <td className="px-3.5 py-3 font-mono">{o.agency_id}</td>
                    <td className="px-3.5 py-3 font-mono font-bold tabular-nums">
                      {o.active_tasks}
                    </td>
                    <td className="px-3.5 py-3 font-mono font-bold tabular-nums text-[#B91C1C]">
                      {o.overdue_tasks}
                    </td>
                    <td className="px-3.5 py-3 font-mono font-bold tabular-nums text-[#15803D]">
                      {o.sla_pct.toFixed(1)}%
                    </td>
                    <td className="px-3.5 py-3 font-mono tabular-nums">
                      {o.weekly_done} xong
                    </td>
                    <td className="px-3.5 py-3">
                      <Badge
                        className={
                          o.load_status === "qua_tai"
                            ? "bg-amber-100 text-[#A16207] border border-amber-300 text-[11px]"
                            : o.load_status === "co_qua_han"
                              ? "bg-red-100 text-[#B91C1C] border border-red-300 text-[11px]"
                              : "bg-emerald-50 text-[#15803D] border border-emerald-200 text-[11px]"
                        }
                      >
                        {o.load_status === "qua_tai"
                          ? "Quá tải"
                          : o.load_status === "co_qua_han"
                            ? "Có quá hạn"
                            : "Ổn định"}
                      </Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </ViewTransition>
  );
}
