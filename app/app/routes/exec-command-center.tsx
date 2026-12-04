import { useEffect, useState, ViewTransition } from "react";
import { Link, useOutletContext } from "react-router";
import {
  AlertTriangle,
  Calendar,
  RefreshCw,
  Sparkles,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  apiRequest,
  type CommandCenterSnapshot,
  type WorkspaceOutletContext,
} from "~/lib/api";
import { WardHotspotMap } from "~/components/executive/ward-hotspot-map";
import { ModuleHeader } from "~/components/workspace/module-surface";
import { Badge } from "~/components/ui/badge";
import { Button } from "~/components/ui/button";

export function meta() {
  return [{ title: "Trung tâm điều hành | Workspace - Trợ lý cơ sở" }];
}

const PIE_COLORS = ["#004B8F", "#15803D", "#D97706", "#B91C1C"];

export default function ExecCommandCenterPage() {
  const ctx = useOutletContext<WorkspaceOutletContext>();
  const [period, setPeriod] = useState<"today" | "7d" | "30d" | "quarter">("30d");
  const [snap, setSnap] = useState<CommandCenterSnapshot | null>(null);
  const [briefingText, setBriefingText] = useState("");
  const [refreshingAi, setRefreshingAi] = useState(false);
  const [mounted, setMounted] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");

  useEffect(() => {
    setMounted(true);
  }, []);

  useEffect(() => {
    let active = true;
    async function load() {
      setErrorMsg("");
      try {
        const res = await apiRequest<CommandCenterSnapshot>(
          `/api/dieu-hanh/trung-tam?period=${period}`,
        );
        if (!active) return;
        setSnap(res);
        setBriefingText(res.ai_briefing);
      } catch (err) {
        if (active) {
          setErrorMsg(
            err instanceof Error
              ? err.message
              : "Không thể tải dữ liệu Trung tâm điều hành.",
          );
        }
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, [period, ctx.currentUser?.email, ctx.activeTenantSlug]);

  async function handleRefreshBriefing() {
    setRefreshingAi(true);
    try {
      const res = await apiRequest<{ briefing: string }>(
        "/api/dieu-hanh/trung-tam/ai-briefing",
        { method: "POST" },
      );
      setBriefingText(res.briefing);
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Không thể làm mới tóm tắt AI.",
      );
    } finally {
      setRefreshingAi(false);
    }
  }

  return (
    <ViewTransition>
      <div className="space-y-5">
        <ModuleHeader.Root>
          <ModuleHeader.Content>
            <ModuleHeader.Eyebrow>
              ĐIỀU HÀNH · TRUNG TÂM CHỈ HUY CHÍNH QUYỀN SỐ
            </ModuleHeader.Eyebrow>
            <ModuleHeader.Title>Trung tâm điều hành</ModuleHeader.Title>
            <ModuleHeader.Description>
              Tổng hợp thời gian thực 6 chỉ số North Star, bản đồ điểm nóng địa bàn, tiến độ cơ quan – phòng ban và lịch họp trọng tâm.
            </ModuleHeader.Description>
          </ModuleHeader.Content>
          <ModuleHeader.Actions>
            <div
              role="group"
              aria-label="Kỳ thống kê điều hành"
              className="inline-flex rounded-lg border border-[#E5E7EB] bg-white p-1 gap-1 text-xs"
            >
              {(
                [
                  ["today", "Hôm nay"],
                  ["7d", "7 ngày"],
                  ["30d", "30 ngày"],
                  ["quarter", "Quý"],
                ] as const
              ).map(([k, label]) => (
                <button
                  key={k}
                  type="button"
                  onClick={() => setPeriod(k)}
                  className={`px-2.5 py-1 rounded-md font-semibold ${
                    period === k
                      ? "bg-[#004B8F] text-white"
                      : "text-[#4B5563] hover:bg-[#F3F4F6]"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
          </ModuleHeader.Actions>
        </ModuleHeader.Root>

        {errorMsg && (
          <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-[#B91C1C]">
            {errorMsg}
          </div>
        )}

        {/* AI Executive Briefing */}
        <section className="rounded-xl border border-purple-200 bg-gradient-to-r from-[#F5F3FF] to-white p-4 space-y-2">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-[#6D28D9]">
              <Sparkles aria-hidden="true" className="h-4 w-4" />
              <span>AI TÓM TẮT ĐIỀU HÀNH</span>
            </div>
            <Button
              type="button"
              size="sm"
              variant="outline"
              disabled={refreshingAi}
              onClick={() => void handleRefreshBriefing()}
              className="h-7 text-xs border-purple-200 bg-white text-[#6D28D9]"
            >
              <RefreshCw aria-hidden="true" className="h-3 w-3 mr-1" />
              {refreshingAi ? "Đang tổng hợp…" : "Làm mới"}
            </Button>
          </div>
          <p className="text-sm text-[#111827] leading-relaxed">
            {briefingText || "Đang tổng hợp số liệu điều hành toàn phường…"}
          </p>
        </section>

        {/* Live Alerts */}
        <section className="rounded-xl border border-amber-200 bg-amber-50/70 px-4 py-3 flex flex-wrap items-center justify-between gap-2 text-xs">
          <div className="flex items-center gap-2 font-bold text-[#A16207]">
            <AlertTriangle aria-hidden="true" className="h-4 w-4 shrink-0" />
            <span>CẢNH BÁO TRỰC TIẾP:</span>
          </div>
          <div className="flex flex-wrap items-center gap-3 flex-1">
            {(snap?.live_alerts || []).length === 0 ? (
              <span className="text-[#15803D] font-medium">
                Toàn bộ hồ sơ và phản ánh trong ngưỡng kiểm soát an toàn.
              </span>
            ) : (
              snap?.live_alerts.map((al, idx) => (
                <Link
                  key={idx}
                  to={al.href}
                  className="font-semibold text-[#B91C1C] hover:underline"
                >
                  • {al.title}
                </Link>
              ))
            )}
          </div>
        </section>

        {/* 6 North Star KPIs */}
        <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-3">
          {(snap?.north_star_kpis || []).map((kpi) => (
            <div
              key={kpi.key}
              className="rounded-xl border border-[#E5E7EB] bg-white p-3.5 space-y-1"
            >
              <span className="text-[11px] font-bold uppercase text-[#4B5563]">
                {kpi.label}
              </span>
              <p className="text-xl font-bold font-mono tabular-nums text-[#004B8F]">
                {kpi.display_value}
              </p>
              <p className="text-[11px] text-[#6B7280]">{kpi.trend_text}</p>
            </div>
          ))}
        </div>

        {/* Ward Hotspot SVG Map + 4 Analytics Widgets */}
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
          <div className="xl:col-span-5">
            <WardHotspotMap
              hotspots={snap?.hotspots || []}
              communeName={snap?.commune_name || ctx.communeName}
            />
          </div>

          <div className="xl:col-span-7 grid grid-cols-1 md:grid-cols-2 gap-4">
            {/* Widget 1: 30d SLA Trend */}
            <div className="rounded-xl border border-[#E5E7EB] bg-white p-4 space-y-2">
              <h3 className="text-xs font-bold uppercase tracking-wider text-[#111827]">
                Xu hướng tỷ lệ đúng hạn
              </h3>
              <div className="h-44">
                {mounted && Boolean(snap?.sla_trend_30d.length) && snap ? (
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={snap.sla_trend_30d}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" />
                      <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                      <YAxis domain={[80, 100]} tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Line
                        type="monotone"
                        dataKey="sla_pct"
                        stroke="#004B8F"
                        strokeWidth={2.5}
                      />
                    </LineChart>
                  </ResponsiveContainer>
                ) : (
                  <div className="h-full flex items-center justify-center text-xs text-[#6B7280]">
                    Chưa có dữ liệu lịch sử SLA
                  </div>
                )}
              </div>
            </div>

            {/* Widget 2: Pipeline Funnel */}
            <div className="rounded-xl border border-[#E5E7EB] bg-white p-4 space-y-2.5">
              <h3 className="text-xs font-bold uppercase tracking-wider text-[#111827]">
                Funnel hồ sơ
              </h3>
              <div className="space-y-2 pt-1">
                {(snap?.pipeline_funnel || []).map((st) => (
                  <div key={st.stage} className="space-y-1 text-xs">
                    <div className="flex justify-between font-medium">
                      <span>{st.stage}</span>
                      <span className="font-mono font-bold tabular-nums text-[#004B8F]">
                        {st.count}
                      </span>
                    </div>
                    <div className="h-2 rounded-full bg-[#F3F4F6] overflow-hidden">
                      <div
                        className="h-full bg-[#004B8F] rounded-full"
                        style={{ width: `${Math.min(100, Math.max(12, st.count * 12))}%` }}
                      />
                    </div>
                  </div>
                ))}
              </div>
            </div>

            {/* Widget 3: Field Volume */}
            <div className="rounded-xl border border-[#E5E7EB] bg-white p-4 space-y-2">
              <h3 className="text-xs font-bold uppercase tracking-wider text-[#111827]">
                Khối lượng hồ sơ theo lĩnh vực
              </h3>
              <div className="h-44">
                {mounted && snap ? (
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={snap.field_volume}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" />
                      <XAxis dataKey="field" tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Bar dataKey="count" fill="#004B8F" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                ) : (
                  <div className="h-full flex items-center justify-center text-xs text-[#6B7280]">
                    Phân bổ theo lĩnh vực hành chính
                  </div>
                )}
              </div>
            </div>

            {/* Widget 4: Status Distribution Donut */}
            <div className="rounded-xl border border-[#E5E7EB] bg-white p-4 space-y-2">
              <h3 className="text-xs font-bold uppercase tracking-wider text-[#111827]">
                Phân bố trạng thái hồ sơ
              </h3>
              <div className="h-44">
                {mounted && snap ? (
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={snap.status_distribution}
                        dataKey="value"
                        nameKey="name"
                        innerRadius={35}
                        outerRadius={62}
                      >
                        {snap.status_distribution.map((_, idx) => (
                          <Cell
                            key={idx}
                            fill={PIE_COLORS[idx % PIE_COLORS.length]}
                          />
                        ))}
                      </Pie>
                      <Tooltip />
                    </PieChart>
                  </ResponsiveContainer>
                ) : (
                  <div className="h-full flex items-center justify-center text-xs text-[#6B7280]">
                    Tỷ trọng trạng thái xử lý
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>

        {/* Agency & Department Comparison Matrices */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <section className="rounded-xl border border-[#E5E7EB] bg-white overflow-hidden">
            <div className="px-4 py-3 border-b border-[#E5E7EB] bg-[#F9FAFB]">
              <h3 className="text-xs font-bold uppercase tracking-wider text-[#111827]">
                So sánh cơ quan
              </h3>
            </div>
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-[#E5E7EB] bg-[#F3F4F6] text-[11px] font-bold text-[#4B5563]">
                  <th className="px-3 py-2">CƠ QUAN</th>
                  <th className="px-3 py-2">TỔNG VIỆC</th>
                  <th className="px-3 py-2">QUÁ HẠN</th>
                  <th className="px-3 py-2">SLA</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F3F4F6]">
                {(snap?.agency_matrix || []).map((ag) => (
                  <tr key={ag.agency_id}>
                    <td className="px-3 py-2.5 font-semibold text-[#111827]">
                      {ag.agency_name} ({ag.agency_id})
                    </td>
                    <td className="px-3 py-2.5 font-mono tabular-nums">{ag.total_tasks}</td>
                    <td className="px-3 py-2.5 font-mono tabular-nums text-[#B91C1C]">
                      {ag.overdue_tasks}
                    </td>
                    <td className="px-3 py-2.5 font-mono font-bold tabular-nums text-[#15803D]">
                      {ag.sla_pct.toFixed(1)}%
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>

          <section className="rounded-xl border border-[#E5E7EB] bg-white overflow-hidden">
            <div className="px-4 py-3 border-b border-[#E5E7EB] bg-[#F9FAFB]">
              <h3 className="text-xs font-bold uppercase tracking-wider text-[#111827]">
                So sánh phòng ban
              </h3>
            </div>
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-[#E5E7EB] bg-[#F3F4F6] text-[11px] font-bold text-[#4B5563]">
                  <th className="px-3 py-2">PHÒNG / BAN</th>
                  <th className="px-3 py-2">TỔNG VIỆC</th>
                  <th className="px-3 py-2">HOÀN THÀNH</th>
                  <th className="px-3 py-2">SLA</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F3F4F6]">
                {(snap?.department_matrix || []).map((dp) => (
                  <tr key={dp.department_id}>
                    <td className="px-3 py-2.5 font-semibold text-[#111827]">
                      {dp.department_name}
                    </td>
                    <td className="px-3 py-2.5 font-mono tabular-nums">{dp.total_tasks}</td>
                    <td className="px-3 py-2.5 font-mono tabular-nums">{dp.completed_tasks}</td>
                    <td className="px-3 py-2.5 font-mono font-bold tabular-nums text-[#004B8F]">
                      {dp.sla_pct.toFixed(1)}%
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        </div>

        {/* Bottom Operational Trio: Top Workload Officers, Hot Feedbacks, Upcoming Meetings */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 text-xs">
          <section className="rounded-xl border border-[#E5E7EB] bg-white p-4 space-y-2.5">
            <div className="flex items-center justify-between">
              <h3 className="font-bold text-[#111827]">Cán bộ tải nhiều việc</h3>
              <Link to="/dieu-hanh/can-bo" className="text-[#004B8F] font-semibold hover:underline">
                Xem tất cả
              </Link>
            </div>
            <div className="divide-y divide-[#F3F4F6]">
              {(snap?.top_workload_officers || []).slice(0, 5).map((o) => (
                <div key={o.email} className="py-2 flex items-center justify-between gap-2">
                  <span className="font-medium text-[#111827] truncate">{o.full_name}</span>
                  <Badge variant="outline" className="font-mono tabular-nums">
                    {o.active_tasks} việc
                  </Badge>
                </div>
              ))}
            </div>
          </section>

          <section className="rounded-xl border border-[#E5E7EB] bg-white p-4 space-y-2.5">
            <div className="flex items-center justify-between">
              <h3 className="font-bold text-[#111827]">Phản ánh nóng</h3>
              <Link to="/admin/phan-anh" className="text-[#004B8F] font-semibold hover:underline">
                Quản lý phản ánh
              </Link>
            </div>
            <div className="divide-y divide-[#F3F4F6]">
              {(snap?.trending_feedbacks || []).slice(0, 4).map((fb) => (
                <div key={fb.id} className="py-2 space-y-0.5">
                  <p className="font-mono text-[10px] text-[#004B8F]">
                    {fb.code} · {fb.neighborhood}
                  </p>
                  <p className="font-medium text-[#111827] line-clamp-1">{fb.title}</p>
                </div>
              ))}
            </div>
          </section>

          <section className="rounded-xl border border-[#E5E7EB] bg-white p-4 space-y-2.5">
            <div className="flex items-center justify-between">
              <h3 className="font-bold text-[#111827] flex items-center gap-1.5">
                <Calendar aria-hidden="true" className="h-3.5 w-3.5 text-[#004B8F]" />
                Phiên họp sắp tới
              </h3>
              <Link to="/admin/lich-hop" className="text-[#004B8F] font-semibold hover:underline">
                Lịch họp
              </Link>
            </div>
            <div className="divide-y divide-[#F3F4F6]">
              {(snap?.upcoming_meetings || []).slice(0, 4).map((mt) => (
                <div key={mt.id} className="py-2 space-y-0.5">
                  <p className="font-medium text-[#111827] line-clamp-1">{mt.title}</p>
                  <p className="text-[11px] text-[#6B7280] font-mono tabular-nums">
                    {mt.starts_at.replace("T", " ").slice(0, 16)} · {mt.room_name}
                  </p>
                </div>
              ))}
            </div>
          </section>
        </div>
      </div>
    </ViewTransition>
  );
}
