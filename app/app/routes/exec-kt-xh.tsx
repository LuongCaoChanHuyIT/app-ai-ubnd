import { useEffect, useState, ViewTransition } from "react";
import { Link, useOutletContext } from "react-router";
import {
  BarChart3,
  ChevronDown,
  ChevronRight,
  Edit3,
  ExternalLink,
  TrendingUp,
} from "lucide-react";
import {
  apiRequest,
  type SocioEconomicIndicator,
  type TaskV2Item,
  type WorkspaceOutletContext,
} from "~/lib/api";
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
import { Progress } from "~/components/ui/progress";
import { Textarea } from "~/components/ui/textarea";

export function meta() {
  return [{ title: "Chỉ tiêu kinh tế – xã hội | Workspace - Trợ lý cơ sở" }];
}

const GROUP_ANCHORS = [
  { slug: "kinh-te", href: "#kinh-te", title: "I. Kinh tế" },
  { slug: "van-hoa-xa-hoi", href: "#van-hoa-xa-hoi", title: "II. Văn hóa – xã hội" },
  { slug: "moi-truong-do-thi", href: "#moi-truong-do-thi", title: "III. Môi trường – đô thị" },
  { slug: "cai-cach-hanh-chinh", href: "#cai-cach-hanh-chinh", title: "IV. CCHC – chuyển đổi số" },
  { slug: "quoc-phong-an-ninh", href: "#quoc-phong-an-ninh", title: "V. Quốc phòng – an ninh" },
  { slug: "xay-dung-dang", href: "#xay-dung-dang", title: "VI. Xây dựng Đảng – hệ thống chính trị" },
] as const;

const STATUS_META: Record<
  SocioEconomicIndicator["status"],
  { label: string; badgeClass: string }
> = {
  vuot_ke_hoach: {
    label: "Vượt kế hoạch",
    badgeClass: "bg-emerald-100 text-[#15803D] border border-emerald-300",
  },
  dat_ke_hoach: {
    label: "Đạt kế hoạch",
    badgeClass: "bg-[#EBF4FC] text-[#004B8F] border border-[#004B8F]/25",
  },
  dang_thuc_hien: {
    label: "Đang thực hiện",
    badgeClass: "bg-amber-100 text-[#A16207] border border-amber-300",
  },
  chua_co_so_lieu: {
    label: "Chưa có số liệu",
    badgeClass: "bg-[#F3F4F6] text-[#6B7280] border border-[#E5E7EB]",
  },
};

export default function ExecKtXhPage() {
  const ctx = useOutletContext<WorkspaceOutletContext>();
  const [indicators, setIndicators] = useState<SocioEconomicIndicator[]>([]);
  const [heroKpis, setHeroKpis] = useState<SocioEconomicIndicator[]>([]);
  const [statusCounts, setStatusCounts] = useState({
    vuot_ke_hoach: 0,
    dat_ke_hoach: 0,
    dang_thuc_hien: 0,
    chua_co_so_lieu: 0,
  });
  const [cityComparison, setCityComparison] = useState<
    { code: string; name: string; ward_value: string; city_value: string; comparison_note: string }[]
  >([]);
  const [directiveTasks, setDirectiveTasks] = useState<TaskV2Item[]>([]);
  const [scope, setScope] = useState<"dept" | "mine">("dept");
  const [direction, setDirection] = useState<"received" | "assigned">("received");
  const [expandedIds, setExpandedIds] = useState<Set<number>>(new Set());
  const [errorMsg, setErrorMsg] = useState("");

  // Edit indicator modal
  const [editing, setEditing] = useState<SocioEconomicIndicator | null>(null);
  const [editActual, setEditActual] = useState("");
  const [editPct, setEditPct] = useState("100");
  const [editStatus, setEditStatus] =
    useState<SocioEconomicIndicator["status"]>("dat_ke_hoach");
  const [editNote, setEditNote] = useState("");

  const canEdit =
    ctx.currentUser?.role === "owner" ||
    ["super_admin", "ward_admin", "agency_leader", "dept_head"].includes(
      ctx.currentUser?.rbac_role || "",
    );

  async function loadData() {
    setErrorMsg("");
    try {
      const res = await apiRequest<{
        indicators: SocioEconomicIndicator[];
        hero_kpis: SocioEconomicIndicator[];
        status_counts: typeof statusCounts;
        city_comparison: typeof cityComparison;
        directive_tasks: TaskV2Item[];
      }>(
        `/api/dieu-hanh/kinh-te-xa-hoi?scope=${scope}&direction=${direction}`,
      );
      setIndicators(res.indicators || []);
      setHeroKpis(res.hero_kpis || []);
      setStatusCounts(res.status_counts);
      setCityComparison(res.city_comparison || []);
      setDirectiveTasks(res.directive_tasks || []);
    } catch (err) {
      setErrorMsg(
        err instanceof Error
          ? err.message
          : "Không thể tải bảng chỉ tiêu kinh tế – xã hội.",
      );
    }
  }

  useEffect(() => {
    void loadData();
  }, [scope, direction, ctx.currentUser?.email, ctx.activeTenantSlug]);

  function toggleExpand(id: number) {
    setExpandedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  function openEditor(ind: SocioEconomicIndicator) {
    setEditing(ind);
    setEditActual(ind.actual_text);
    setEditPct(String(ind.progress_pct));
    setEditStatus(ind.status);
    setEditNote(ind.note || "");
  }

  async function handleSaveIndicator(e: React.FormEvent) {
    e.preventDefault();
    if (!editing) return;
    setErrorMsg("");
    try {
      await apiRequest(`/api/dieu-hanh/kinh-te-xa-hoi/${editing.id}`, {
        method: "PATCH",
        body: {
          actual_text: editActual,
          progress_pct: Number(editPct) || 0,
          status: editStatus,
          note: editNote,
        },
      });
      setEditing(null);
      await loadData();
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Không thể lưu cập nhật chỉ tiêu.",
      );
    }
  }

  return (
    <ViewTransition>
      <div className="space-y-6">
        <ModuleHeader.Root>
          <ModuleHeader.Content>
            <ModuleHeader.Eyebrow>
              ĐIỀU HÀNH · NGHỊ QUYẾT PHÁT TRIỂN KINH TẾ – XÃ HỘI NĂM 2026
            </ModuleHeader.Eyebrow>
            <ModuleHeader.Title>
              Chỉ tiêu kinh tế – xã hội ({indicators.length} chỉ tiêu)
            </ModuleHeader.Title>
            <ModuleHeader.Description>
              Theo dõi 32 chỉ tiêu pháp lệnh thuộc 6 nhóm lĩnh vực, 6 KPI trọng tâm và bảng đối chiếu bình quân toàn Thành phố.
            </ModuleHeader.Description>
          </ModuleHeader.Content>
        </ModuleHeader.Root>

        {errorMsg && (
          <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-[#B91C1C]">
            {errorMsg}
          </div>
        )}

        {/* 4 Status Overview Cards */}
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          {(
            [
              ["vuot_ke_hoach", "Vượt kế hoạch", statusCounts.vuot_ke_hoach, "text-[#15803D]"],
              ["dat_ke_hoach", "Đạt kế hoạch", statusCounts.dat_ke_hoach, "text-[#004B8F]"],
              ["dang_thuc_hien", "Đang thực hiện", statusCounts.dang_thuc_hien, "text-[#A16207]"],
              ["chua_co_so_lieu", "Chưa có số liệu", statusCounts.chua_co_so_lieu, "text-[#6B7280]"],
            ] as const
          ).map(([key, label, val, colorCls]) => (
            <div
              key={key}
              className="rounded-xl border border-[#E5E7EB] bg-white p-4 space-y-1"
            >
              <span className="text-xs font-semibold text-[#4B5563]">{label}</span>
              <p className={`text-2xl font-bold font-mono tabular-nums ${colorCls}`}>
                {val}
              </p>
            </div>
          ))}
        </div>

        {/* 6 Hero KPIs */}
        <section className="space-y-2.5">
          <div className="flex items-center gap-2">
            <TrendingUp aria-hidden="true" className="h-4 w-4 text-[#004B8F]" />
            <h3 className="text-sm font-bold text-[#111827]">
              6 Chỉ tiêu trọng tâm điều hành
            </h3>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3.5">
            {heroKpis.map((kpi) => (
              <div
                key={kpi.id}
                className="rounded-xl border border-[#E5E7EB] bg-white p-4 space-y-2.5"
              >
                <div className="flex items-start justify-between gap-2">
                  <span className="text-xs font-bold text-[#111827]">
                    {kpi.name}
                  </span>
                  <Badge className={`text-[10px] ${STATUS_META[kpi.status].badgeClass}`}>
                    {STATUS_META[kpi.status].label}
                  </Badge>
                </div>
                <div className="flex items-baseline justify-between gap-2">
                  <span className="text-lg font-bold font-mono tabular-nums text-[#004B8F]">
                    {kpi.actual_text}
                  </span>
                  <span className="text-xs text-[#6B7280] tabular-nums">
                    KH: {kpi.target_text} ({kpi.progress_pct.toFixed(1)}%)
                  </span>
                </div>
                <Progress
                  aria-label={`Tiến độ ${kpi.name}`}
                  value={Math.min(100, kpi.progress_pct)}
                  className="h-2"
                />
              </div>
            ))}
          </div>
        </section>

        {/* Sticky 6 Group Anchor Bar */}
        <nav
          aria-label="Điều hướng nhanh 6 nhóm chỉ tiêu KT-XH"
          className="sticky top-0 z-10 flex flex-wrap gap-1.5 rounded-xl border border-[#E5E7EB] bg-white/95 p-2 shadow-2xs"
        >
          {GROUP_ANCHORS.map((g) => (
            <a
              key={g.slug}
              href={g.href}
              className="rounded-lg px-3 py-1.5 text-xs font-semibold text-[#374151] hover:bg-[#EBF4FC] hover:text-[#004B8F] transition-colors"
            >
              {g.title}
            </a>
          ))}
        </nav>

        {/* 6 Sectoral Groups (32 Indicators) */}
        <div className="space-y-5">
          {GROUP_ANCHORS.map((grp) => {
            const grpItems = indicators.filter((i) => i.group_slug === grp.slug);
            return (
              <section
                key={grp.slug}
                id={grp.slug}
                className="rounded-xl border border-[#E5E7EB] bg-white overflow-hidden"
              >
                <div className="bg-[#F3F4F6] border-b border-[#E5E7EB] px-4 py-3 flex items-center justify-between">
                  <h3 className="text-sm font-bold text-[#111827]">
                    {grp.title} ({grpItems.length} chỉ tiêu)
                  </h3>
                  <BarChart3 aria-hidden="true" className="h-4 w-4 text-[#004B8F]" />
                </div>

                <div className="divide-y divide-[#F3F4F6]">
                  {grpItems.map((ind) => {
                    const expanded = expandedIds.has(ind.id);
                    return (
                      <div key={ind.id} className="p-3.5 space-y-2 text-xs">
                        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                          <button
                            type="button"
                            onClick={() => toggleExpand(ind.id)}
                            className="flex items-center gap-2 text-left min-w-0"
                          >
                            {expanded ? (
                              <ChevronDown aria-hidden="true" className="h-4 w-4 text-[#004B8F] shrink-0" />
                            ) : (
                              <ChevronRight aria-hidden="true" className="h-4 w-4 text-[#6B7280] shrink-0" />
                            )}
                            <span className="font-mono text-[11px] font-bold text-[#004B8F]">
                              {ind.code}
                            </span>
                            <span className="font-semibold text-[#111827]">
                              {ind.name}
                            </span>
                          </button>

                          <div className="flex items-center gap-2.5 flex-wrap pl-6 sm:pl-0">
                            <span className="font-mono tabular-nums text-[#4B5563]">
                              KH: {ind.target_text}
                            </span>
                            <span className="font-mono font-bold tabular-nums text-[#111827]">
                              TH: {ind.actual_text}
                            </span>
                            <Badge className={`text-[10px] ${STATUS_META[ind.status].badgeClass}`}>
                              {STATUS_META[ind.status].label}
                            </Badge>
                            {canEdit && (
                              <button
                                type="button"
                                onClick={() => openEditor(ind)}
                                aria-label={`Cập nhật chỉ tiêu ${ind.code}`}
                                className="p-1 rounded text-[#6B7280] hover:text-[#004B8F] hover:bg-[#EBF4FC]"
                              >
                                <Edit3 aria-hidden="true" className="h-3.5 w-3.5" />
                              </button>
                            )}
                          </div>
                        </div>

                        {expanded && (
                          <div className="ml-6 rounded-lg bg-[#F9FAFB] border border-[#E5E7EB] p-3 space-y-1.5 text-[#374151]">
                            <Progress
                              aria-label={`Mức hoàn thành ${ind.code}`}
                              value={Math.min(100, ind.progress_pct)}
                              className="h-1.5"
                            />
                            <p>
                              <span className="font-semibold">Ghi chú chuyên môn: </span>
                              {ind.note || "Đang tổng hợp báo cáo định kỳ từ các bộ phận."}
                            </p>
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              </section>
            );
          })}
        </div>

        {/* City Comparison Table */}
        <section className="rounded-xl border border-[#E5E7EB] bg-white overflow-hidden">
          <div className="px-4 py-3 border-b border-[#E5E7EB] bg-[#F9FAFB] space-y-0.5">
            <h3 className="text-sm font-bold text-[#111827]">
              So sánh với Thành phố
            </h3>
            <p className="text-[11px] text-[#6B7280]">
              Lưu ý phương pháp luận: Số liệu đối chiếu tính theo lũy kế cùng kỳ năm 2026, không cộng ngang với số phát sinh riêng từng tháng.
            </p>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-[#E5E7EB] bg-[#F3F4F6] text-[11px] font-bold uppercase text-[#4B5563]">
                  <th className="px-3.5 py-2.5">MÃ</th>
                  <th className="px-3.5 py-2.5">CHỈ TIÊU ĐỐI CHIẾU</th>
                  <th className="px-3.5 py-2.5">KẾT QUẢ PHƯỜNG</th>
                  <th className="px-3.5 py-2.5">TOÀN THÀNH PHỐ</th>
                  <th className="px-3.5 py-2.5">NHẬN ĐỊNH TƯƠNG QUAN</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F3F4F6]">
                {cityComparison.map((row) => (
                  <tr key={row.code}>
                    <td className="px-3.5 py-2.5 font-mono font-bold text-[#004B8F]">
                      {row.code}
                    </td>
                    <td className="px-3.5 py-2.5 font-semibold text-[#111827]">
                      {row.name}
                    </td>
                    <td className="px-3.5 py-2.5 font-mono font-bold tabular-nums text-[#15803D]">
                      {row.ward_value}
                    </td>
                    <td className="px-3.5 py-2.5 font-mono tabular-nums text-[#374151]">
                      {row.city_value}
                    </td>
                    <td className="px-3.5 py-2.5 text-[#4B5563]">
                      {row.comparison_note}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        {/* Directive Tasks Linked Widget */}
        <section className="rounded-xl border border-[#E5E7EB] bg-white p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-bold text-[#111827]">
              Chỉ đạo, điều hành (Nhiệm vụ trọng tâm)
            </h3>
            <div className="flex items-center gap-2 flex-wrap">
              <div className="inline-flex rounded-lg bg-[#F3F4F6] p-0.5 text-xs">
                <button
                  type="button"
                  onClick={() => setScope("dept")}
                  className={`px-2.5 py-1 rounded-md font-semibold ${
                    scope === "dept" ? "bg-white text-[#004B8F]" : "text-[#4B5563]"
                  }`}
                >
                  Đơn vị
                </button>
                <button
                  type="button"
                  onClick={() => setScope("mine")}
                  className={`px-2.5 py-1 rounded-md font-semibold ${
                    scope === "mine" ? "bg-white text-[#004B8F]" : "text-[#4B5563]"
                  }`}
                >
                  Cá nhân
                </button>
              </div>
              <div className="inline-flex rounded-lg bg-[#F3F4F6] p-0.5 text-xs">
                <button
                  type="button"
                  onClick={() => setDirection("received")}
                  className={`px-2.5 py-1 rounded-md font-semibold ${
                    direction === "received" ? "bg-white text-[#004B8F]" : "text-[#4B5563]"
                  }`}
                >
                  Nhận giao
                </button>
                <button
                  type="button"
                  onClick={() => setDirection("assigned")}
                  className={`px-2.5 py-1 rounded-md font-semibold ${
                    direction === "assigned" ? "bg-white text-[#004B8F]" : "text-[#4B5563]"
                  }`}
                >
                  Theo dõi
                </button>
              </div>
              <Link
                to="/van-ban/cong-viec"
                className="inline-flex items-center gap-1 text-xs font-semibold text-[#004B8F] hover:underline"
              >
                Mở Công việc của tôi
                <ExternalLink aria-hidden="true" className="h-3 w-3" />
              </Link>
            </div>
          </div>

          <div className="divide-y divide-[#F3F4F6] text-xs">
            {directiveTasks.slice(0, 5).map((t) => (
              <div
                key={t.id}
                className="py-2.5 flex items-center justify-between gap-3"
              >
                <span className="font-medium text-[#111827] truncate">
                  {t.title}
                </span>
                <span className="font-mono tabular-nums text-[#6B7280] shrink-0">
                  Hạn: {t.due_date}
                </span>
              </div>
            ))}
          </div>
        </section>

        <Dialog
          open={Boolean(editing)}
          onOpenChange={(open) => {
            if (!open) setEditing(null);
          }}
        >
          <DialogContent className="sm:max-w-md bg-white border-[#E5E7EB]">
            <DialogHeader>
              <DialogTitle className="text-base font-bold text-[#111827]">
                Cập nhật thực hiện chỉ tiêu {editing?.code}
              </DialogTitle>
            </DialogHeader>
            <form
              onSubmit={(e) => void handleSaveIndicator(e)}
              className="space-y-3 text-xs"
            >
              <div className="space-y-1">
                <label htmlFor="ind-actual" className="font-semibold">
                  Kết quả thực hiện
                </label>
                <Input
                  id="ind-actual"
                  value={editActual}
                  onChange={(e) => setEditActual(e.target.value)}
                  required
                />
              </div>
              <div className="grid grid-cols-2 gap-2.5">
                <div className="space-y-1">
                  <label htmlFor="ind-pct" className="font-semibold">
                    Tỷ lệ đạt (%)
                  </label>
                  <Input
                    id="ind-pct"
                    type="number"
                    step="0.1"
                    value={editPct}
                    onChange={(e) => setEditPct(e.target.value)}
                    required
                  />
                </div>
                <div className="space-y-1">
                  <label htmlFor="ind-status" className="font-semibold">
                    Trạng thái
                  </label>
                  <select
                    id="ind-status"
                    value={editStatus}
                    onChange={(e) =>
                      setEditStatus(
                        e.target.value as SocioEconomicIndicator["status"],
                      )
                    }
                    className="h-9 w-full rounded-md border border-[#E5E7EB] bg-white px-2.5"
                  >
                    <option value="vuot_ke_hoach">Vượt kế hoạch</option>
                    <option value="dat_ke_hoach">Đạt kế hoạch</option>
                    <option value="dang_thuc_hien">Đang thực hiện</option>
                    <option value="chua_co_so_lieu">Chưa có số liệu</option>
                  </select>
                </div>
              </div>
              <div className="space-y-1">
                <label htmlFor="ind-note" className="font-semibold">
                  Ghi chú giải trình
                </label>
                <Textarea
                  id="ind-note"
                  rows={2}
                  value={editNote}
                  onChange={(e) => setEditNote(e.target.value)}
                />
              </div>
              <DialogFooter className="gap-2">
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => setEditing(null)}
                >
                  Hủy
                </Button>
                <Button
                  type="submit"
                  className="bg-[#004B8F] text-white"
                >
                  Lưu số liệu
                </Button>
              </DialogFooter>
            </form>
          </DialogContent>
        </Dialog>
      </div>
    </ViewTransition>
  );
}
