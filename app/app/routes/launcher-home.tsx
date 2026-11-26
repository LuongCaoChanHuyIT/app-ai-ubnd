import { Link, redirect, useOutletContext, type LoaderFunctionArgs } from "react-router";
import {
  BarChart3,
  BookOpen,
  Building2,
  CheckSquare,
  Database,
  FileCheck2,
  FileInput,
  FileOutput,
  FilePenLine,
  MessageSquareText,
  Network,
  Radar,
  Tags,
  UserCog,
  Users,
} from "lucide-react";
import {
  apiRequest,
  extractServerAuthHeaders,
  resolveServerApiBase,
  type RbacUser,
  type WorkspaceOutletContext,
} from "~/lib/api";
import { ModuleHeader } from "~/components/workspace/module-surface";
import { Card } from "~/components/ui/card";

export async function loader({ request }: LoaderFunctionArgs) {
  const url = new URL(request.url);
  const forceGrid = url.searchParams.get("grid") === "1";
  if (!forceGrid) {
    try {
      const me = await apiRequest<{ user: RbacUser }>("/api/auth/me", {
        baseUrl: resolveServerApiBase(),
        headers: extractServerAuthHeaders(request),
      });
      if (!me.user.home_launcher_mode) {
        const suffix = url.search ? url.search : "";
        return redirect(`/ai/hoi-dap${suffix}`, 302);
      }
    } catch {
      const suffix = url.search ? url.search : "";
      return redirect(`/ai/hoi-dap${suffix}`, 302);
    }
  }
  return { launcherMode: true };
}

const LAUNCHER_TILES = [
  { label: "Trợ lý công vụ", desc: "Hỏi đáp AI & kiểm toán tệp", href: "/ai/hoi-dap", icon: MessageSquareText },
  { label: "Sổ tay AI", desc: "Nghiên cứu hồ sơ đóng khung", href: "/ai/so-tay", icon: BookOpen },
  { label: "Soạn thảo văn bản", desc: "15 mẫu chuẩn Nghị định 30", href: "/van-ban/soan-thao", icon: FilePenLine },
  { label: "Trung tâm dữ liệu", desc: "Kho tri thức & bảng số liệu", href: "/admin/ai/kho-du-lieu-noi-bo", icon: Database },
  { label: "Rà soát dữ liệu", desc: "Duyệt & kiểm soát hiệu lực", href: "/admin/ai/kho-du-lieu-noi-bo/cho-duyet", icon: FileCheck2 },
  { label: "Công việc của tôi", desc: "Theo dõi & xử lý nhiệm vụ", href: "/van-ban/cong-viec", icon: CheckSquare },
  { label: "Văn bản đến", desc: "Tiếp nhận & phân công", href: "/van-ban/den", icon: FileInput },
  { label: "Văn bản đi", desc: "Phát hành & lưu sổ", href: "/van-ban/di", icon: FileOutput },
  { label: "Chỉ tiêu KT – XH", desc: "32 chỉ tiêu kế hoạch năm", href: "/dashboard/kinh-te-xa-hoi", icon: BarChart3 },
  { label: "Trung tâm điều hành", desc: "Chỉ huy & bản đồ điểm nóng", href: "/dieu-hanh", icon: Radar },
  { label: "Theo dõi cán bộ", desc: "Khối lượng & tỷ lệ đúng hạn", href: "/dieu-hanh/can-bo", icon: Users },
  { label: "Tài khoản cán bộ", desc: "Danh bạ & phân quyền RBAC", href: "/admin/can-bo", icon: UserCog },
  { label: "Quản lý cơ quan", desc: "Đảng ủy, UBND, UBMTTQ", href: "/admin/co-quan", icon: Building2 },
  { label: "Quản lý phòng ban", desc: "Phòng ban & lãnh đạo phụ trách", href: "/admin/phong-ban", icon: Network },
  { label: "Quản lý lĩnh vực", desc: "15 lĩnh vực hành chính", href: "/admin/linh-vuc", icon: Tags },
] as const;

export default function LauncherHomeRoute() {
  const outlet = useOutletContext<WorkspaceOutletContext | undefined>();
  const communeName = outlet?.communeName ?? "Phường Chợ Quán";

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <ModuleHeader.Root>
        <ModuleHeader.Content>
          <ModuleHeader.Eyebrow>
            Không gian làm việc số · {communeName}
          </ModuleHeader.Eyebrow>
          <ModuleHeader.Title>Bảng ứng dụng công vụ</ModuleHeader.Title>
          <ModuleHeader.Description>
            Chọn nhanh phân hệ nghiệp vụ hoặc chuyển về giao diện Trợ lý công vụ mặc định từ trình đơn tài khoản.
          </ModuleHeader.Description>
        </ModuleHeader.Content>
      </ModuleHeader.Root>

      <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-3.5">
        {LAUNCHER_TILES.map((tile) => {
          const Icon = tile.icon;
          return (
            <Link key={tile.href} to={tile.href} className="group focus-visible:outline-none">
              <Card className="h-full border-[#E5E7EB] bg-white p-4 rounded-xl hover:border-[#004B8F]/50 hover:shadow-xs transition-colors">
                <div className="flex items-start gap-3">
                  <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-[#EBF4FC] text-[#004B8F] group-hover:bg-[#004B8F] group-hover:text-white transition-colors">
                    <Icon aria-hidden="true" className="h-5 w-5" />
                  </div>
                  <div className="min-w-0 space-y-1">
                    <p className="text-sm font-semibold text-[#111827] truncate">
                      {tile.label}
                    </p>
                    <p className="text-xs text-[#4B5563] line-clamp-2">
                      {tile.desc}
                    </p>
                  </div>
                </div>
              </Card>
            </Link>
          );
        })}
      </div>
    </div>
  );
}
