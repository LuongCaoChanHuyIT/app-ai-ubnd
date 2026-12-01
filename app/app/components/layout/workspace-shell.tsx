import { useEffect, useState } from "react";
import {
  Link,
  Outlet,
  useLocation,
  useNavigate,
  useNavigation,
  useRevalidator,
  useSearchParams,
} from "react-router";
import {
  BarChart3,
  Bell,
  BookOpen,
  Building2,
  CheckSquare,
  ChevronLeft,
  ChevronRight,
  Database,
  FileCheck2,
  FileInput,
  FileOutput,
  FilePenLine,
  FilePlus2,
  LayoutGrid,
  Lock,
  LogOut,
  MapPin,
  Menu,
  MessageSquareText,
  Network,
  Plug,
  Radar,
  RotateCcw,
  Settings,
  Tags,
  User,
  UserCog,
  Users,
  X,
} from "lucide-react";
import {
  apiRequest,
  LEGAL_DISCLAIMER_TEXT,
  logoutSession,
  normalizeDepartmentId,
  resolveClientApiBase,
  type Department,
  type DepartmentId,
  type NotificationItem,
  type RbacUser,
  type TenantSummary,
  type WorkspaceOutletContext,
} from "~/lib/api";
import {
  canAccessM07Admin,
  isDepartmentLockedForUser,
  normalizeAdminTab,
  normalizeM04Tab,
  resolveEffectiveDepartmentForUser,
} from "~/lib/m06-m07-helpers";
import {
  DEFAULT_ACTOR_EMAIL,
  ensureBrowserIdentityCookies,
  setActiveActorEmail,
  setActiveTenantSlug,
} from "~/lib/session";
import { Badge } from "~/components/ui/badge";
import { Button } from "~/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "~/components/ui/dropdown-menu";
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "~/components/ui/popover";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "~/components/ui/select";
import {
  Sheet,
  SheetClose,
  SheetContent,
  SheetTitle,
  SheetTrigger,
} from "~/components/ui/sheet";
import { CivicCrest } from "~/components/workspace/civic-crest";
import { cn } from "~/lib/utils";

export type SidebarGroupKey =
  | "ai_tro_ly"
  | "dieu_hanh"
  | "van_ban"
  | "tai_khoan_phan_quyen";

export interface NavItemConfig {
  id: string;
  label: string;
  pathname: string;
  tab?: string;
  icon: React.ComponentType<{ className?: string; "aria-hidden"?: boolean | "true" }>;
  group: SidebarGroupKey;
  adminOnly?: boolean;
}

export const SIDEBAR_GROUPS: readonly { key: SidebarGroupKey; title: string }[] = [
  { key: "ai_tro_ly", title: "AI TRỢ LÝ" },
  { key: "dieu_hanh", title: "ĐIỀU HÀNH" },
  { key: "van_ban", title: "VĂN BẢN" },
  { key: "tai_khoan_phan_quyen", title: "TÀI KHOẢN & PHÂN QUYỀN" },
];

export const NAV_ITEMS: readonly NavItemConfig[] = [
  // Group 1: AI TRỢ LÝ (5 items)
  { id: "ai-hoi-dap", label: "Trợ lý công vụ", pathname: "/ai/hoi-dap", icon: MessageSquareText, group: "ai_tro_ly" },
  { id: "ai-so-tay", label: "Sổ tay AI", pathname: "/ai/so-tay", icon: BookOpen, group: "ai_tro_ly" },
  { id: "vb-soan-thao", label: "Soạn thảo văn bản", pathname: "/van-ban/soan-thao", icon: FilePenLine, group: "ai_tro_ly" },
  { id: "kb-trung-tam", label: "Trung tâm dữ liệu", pathname: "/admin/ai/kho-du-lieu-noi-bo", icon: Database, group: "ai_tro_ly" },
  { id: "kb-ra-soat", label: "Rà soát dữ liệu", pathname: "/admin/ai/kho-du-lieu-noi-bo/cho-duyet", icon: FileCheck2, group: "ai_tro_ly" },
  // Group 2: ĐIỀU HÀNH (3 items)
  { id: "dh-kt-xh", label: "Chỉ tiêu kinh tế – xã hội", pathname: "/dashboard/kinh-te-xa-hoi", icon: BarChart3, group: "dieu_hanh" },
  { id: "dh-trung-tam", label: "Trung tâm điều hành", pathname: "/dieu-hanh", icon: Radar, group: "dieu_hanh" },
  { id: "dh-can-bo", label: "Theo dõi cán bộ", pathname: "/dieu-hanh/can-bo", icon: Users, group: "dieu_hanh" },
  // Group 3: VĂN BẢN (4 items)
  { id: "vb-cong-viec", label: "Công việc của tôi", pathname: "/van-ban/cong-viec", icon: CheckSquare, group: "van_ban" },
  { id: "vb-den", label: "Văn bản đến", pathname: "/van-ban/den", icon: FileInput, group: "van_ban" },
  { id: "vb-di", label: "Văn bản đi", pathname: "/van-ban/di", icon: FileOutput, group: "van_ban" },
  { id: "vb-den-tao", label: "Tạo văn bản đến", pathname: "/van-ban/den/tao", icon: FilePlus2, group: "van_ban" },
  // Group 4: TÀI KHOẢN & PHÂN QUYỀN (6 items: 5 standard + #18 SuperAdmin/WardAdmin Tích hợp)
  { id: "adm-can-bo", label: "Tài khoản", pathname: "/admin/can-bo", icon: UserCog, group: "tai_khoan_phan_quyen" },
  { id: "adm-to-chuc", label: "Quản lý địa phương", pathname: "/admin/to-chuc", icon: MapPin, group: "tai_khoan_phan_quyen" },
  { id: "adm-co-quan", label: "Quản lý cơ quan", pathname: "/admin/co-quan", icon: Building2, group: "tai_khoan_phan_quyen" },
  { id: "adm-phong-ban", label: "Quản lý phòng ban", pathname: "/admin/phong-ban", icon: Network, group: "tai_khoan_phan_quyen" },
  { id: "adm-linh-vuc", label: "Quản lý lĩnh vực", pathname: "/admin/linh-vuc", icon: Tags, group: "tai_khoan_phan_quyen" },
  { id: "adm-tich-hop", label: "Tích hợp & Hệ thống", pathname: "/admin/tich-hop", icon: Plug, group: "tai_khoan_phan_quyen", adminOnly: true },
];

export const ENABLED_SIDEBAR_HREFS = new Set<string>([
  "/ai/hoi-dap",
  "/ai/so-tay",
  "/van-ban/soan-thao",
  "/admin/ai/kho-du-lieu-noi-bo",
  "/admin/ai/kho-du-lieu-noi-bo/cho-duyet",
  "/dashboard/kinh-te-xa-hoi",
  "/dieu-hanh",
  "/dieu-hanh/can-bo",
  "/van-ban/cong-viec",
  "/van-ban/den",
  "/van-ban/di",
  "/van-ban/den/tao",
  "/admin/can-bo",
  "/admin/to-chuc",
  "/admin/co-quan",
  "/admin/phong-ban",
  "/admin/linh-vuc",
  "/admin/tich-hop",
]);

export function isFullViewportWorkspacePath(pathname: string): boolean {
  if (pathname === "/ai/hoi-dap") return true;
  if (pathname.startsWith("/ai/so-tay/") && pathname.length > "/ai/so-tay/".length) return true;
  if (
    pathname.startsWith("/van-ban/soan-thao/") &&
    pathname.length > "/van-ban/soan-thao/".length
  ) {
    return true;
  }
  return false;
}

const SIDEBAR_COLLAPSED_KEY = "ubnd_sidebar_collapsed";

export interface WorkspaceShellProps {
  communeName: string;
  activeTenantSlug: string;
  availableTenants: TenantSummary[];
  departments: Department[];
  users: RbacUser[];
  currentDeptId: DepartmentId;
  resolvedActorEmail: string;
}

export function WorkspaceShell({
  communeName,
  activeTenantSlug,
  availableTenants,
  departments,
  users,
  currentDeptId,
  resolvedActorEmail,
}: WorkspaceShellProps) {
  const location = useLocation();
  const navigate = useNavigate();
  const navigation = useNavigation();
  const revalidator = useRevalidator();
  const [searchParams] = useSearchParams();
  const [actorEmail, setActorEmailState] = useState(resolvedActorEmail);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [liveToast, setLiveToast] = useState<NotificationItem | null>(null);
  const [launcherMode, setLauncherMode] = useState(false);

  const isRoutePending =
    navigation.state !== "idle" || revalidator.state !== "idle";

  useEffect(() => {
    try {
      const saved = window.localStorage.getItem(SIDEBAR_COLLAPSED_KEY);
      if (saved === "1") setCollapsed(true);
    } catch {
      // ignore storage errors
    }
  }, []);

  useEffect(() => {
    const synced = ensureBrowserIdentityCookies();
    if (synced.actorEmail.toLowerCase() !== resolvedActorEmail.toLowerCase()) {
      setActiveActorEmail(resolvedActorEmail);
    }
    if (synced.tenantSlug !== activeTenantSlug) {
      setActiveTenantSlug(activeTenantSlug);
    }
    setActorEmailState(resolvedActorEmail);

    const onActorChanged = (ev: Event) => {
      const next = (ev as CustomEvent<string>).detail;
      if (next) {
        setActorEmailState(next);
      }
    };
    window.addEventListener("ubnd-actor-changed", onActorChanged);
    return () => window.removeEventListener("ubnd-actor-changed", onActorChanged);
  }, [activeTenantSlug, resolvedActorEmail]);

  const currentUser =
    users.find((u) => u.email.toLowerCase() === actorEmail.toLowerCase()) ??
    users[0] ?? {
      id: 0,
      email: actorEmail,
      full_name: "Chủ sở hữu hệ thống",
      position: "Quản trị viên",
      role: "owner" as const,
      department_id: currentDeptId,
      private_repo_access: true,
      active: true,
      created_at: "",
    };

  useEffect(() => {
    setLauncherMode(Boolean(currentUser.home_launcher_mode));
    let cancelled = false;
    void apiRequest<{ notifications: NotificationItem[]; unread_count: number }>(
      "/api/me/notifications",
    )
      .then((res) => {
        if (!cancelled) {
          setNotifications(res.notifications.slice(0, 6));
          setUnreadCount(res.unread_count);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setNotifications([]);
          setUnreadCount(0);
        }
      });

    let es: EventSource | null = null;
    let retryTimer: ReturnType<typeof setTimeout> | null = null;
    let retryDelayMs = 2000;
    let lastEventId = 0;

    function connectNotificationStream() {
      if (cancelled || !(typeof window !== "undefined" && "EventSource" in window)) {
        return;
      }
      try {
        const base = resolveClientApiBase();
        const streamUrl =
          lastEventId > 0
            ? `${base}/api/me/notifications/stream?since_id=${lastEventId}`
            : `${base}/api/me/notifications/stream`;
        es = new EventSource(streamUrl, { withCredentials: true });
        es.addEventListener("ready", (ev) => {
          retryDelayMs = 2000;
          try {
            const payload = JSON.parse((ev as MessageEvent).data) as {
              unread_count?: number;
              latest_id?: number;
            };
            if (typeof payload.latest_id === "number" && payload.latest_id > lastEventId) {
              lastEventId = payload.latest_id;
            }
            if (!cancelled && typeof payload.unread_count === "number") {
              setUnreadCount(payload.unread_count);
            }
          } catch {
            // ignore malformed frame
          }
        });
        es.addEventListener("notification", (ev) => {
          retryDelayMs = 2000;
          try {
            const payload = JSON.parse((ev as MessageEvent).data) as {
              notification?: NotificationItem;
              unread_count?: number;
            };
            if (!cancelled && payload.notification) {
              const incoming = payload.notification;
              if (incoming.id > lastEventId) {
                lastEventId = incoming.id;
              }
              setNotifications((prev) =>
                prev.some((n) => n.id === incoming.id) ? prev : [incoming, ...prev].slice(0, 6),
              );
              setLiveToast(incoming);
            }
            if (!cancelled && typeof payload.unread_count === "number") {
              setUnreadCount(payload.unread_count);
            }
          } catch {
            // ignore malformed frame
          }
        });
        es.onerror = () => {
          es?.close();
          es = null;
          if (!cancelled) {
            retryTimer = setTimeout(() => {
              retryDelayMs = Math.min(retryDelayMs * 2, 30000);
              connectNotificationStream();
            }, retryDelayMs);
          }
        };
      } catch {
        // ignore SSE fallback failure
      }
    }

    connectNotificationStream();

    return () => {
      cancelled = true;
      es?.close();
      if (retryTimer) clearTimeout(retryTimer);
    };
  }, [actorEmail, activeTenantSlug, currentUser.home_launcher_mode]);

  useEffect(() => {
    if (!liveToast) return;
    const t = setTimeout(() => setLiveToast(null), 12000);
    return () => clearTimeout(t);
  }, [liveToast]);

  const optimisticDeptParam = navigation.location
    ? new URLSearchParams(navigation.location.search).get("dept")
    : null;
  const effectiveDeptId = resolveEffectiveDepartmentForUser(
    optimisticDeptParam
      ? normalizeDepartmentId(optimisticDeptParam)
      : currentDeptId,
    currentUser as RbacUser & { department_id: DepartmentId },
  );
  const deptLocked = isDepartmentLockedForUser(currentUser);
  const showAdminItems =
    canAccessM07Admin(currentUser.role) ||
    currentUser.rbac_role === "super_admin" ||
    currentUser.rbac_role === "ward_admin";
  const canSwitchTenants =
    currentUser.role === "owner" || currentUser.rbac_role === "super_admin";
  const isClonedTenant = activeTenantSlug !== "default";

  const currentDept =
    departments.find((d) => d.id === effectiveDeptId) ??
    departments[0] ?? {
      id: "VP" as DepartmentId,
      code: "VP",
      name: "Văn phòng HĐND & UBND",
      scope_summary:
        "Tổng hợp, văn thư, tư pháp - hộ tịch, tiếp công dân và kiểm soát TTHC",
      instruction: "",
      updated_at: "",
    };

  const activeTabParam = searchParams.get("tab") ?? "";
  const normalizedLegacyAdminTab = normalizeAdminTab(activeTabParam);
  const normalizedLegacyM04Tab = normalizeM04Tab(activeTabParam);

  function toggleSidebarCollapsed() {
    setCollapsed((prev) => {
      const next = !prev;
      try {
        window.localStorage.setItem(SIDEBAR_COLLAPSED_KEY, next ? "1" : "0");
      } catch {
        // ignore
      }
      return next;
    });
  }

  function buildHref(pathname: string, tab?: string, deptOverride?: DepartmentId) {
    const params = new URLSearchParams();
    params.set("dept", deptOverride ?? effectiveDeptId);
    if (tab) {
      params.set("tab", tab);
    }
    return `${pathname}?${params.toString()}`;
  }

  function isItemActive(item: NavItemConfig): boolean {
    if (location.pathname === "/quan-tri-he-thong") {
      if (item.pathname === "/admin/tich-hop") {
        return normalizedLegacyAdminTab === "api" || normalizedLegacyAdminTab === "nhat-ky";
      }
      return false;
    }
    if (location.pathname === "/nguon-van-ban" && item.pathname === "/admin/ai/kho-du-lieu-noi-bo") {
      return normalizedLegacyM04Tab !== "de_nghi";
    }
    if (item.pathname === "/admin/ai/kho-du-lieu-noi-bo") {
      return location.pathname === "/admin/ai/kho-du-lieu-noi-bo";
    }
    return (
      location.pathname === item.pathname ||
      location.pathname.startsWith(`${item.pathname}/`)
    );
  }

  function handleDepartmentChange(nextDept: string) {
    if (deptLocked) return;
    const dept = nextDept as DepartmentId;
    const nextParams = new URLSearchParams(searchParams);
    nextParams.set("dept", dept);
    navigate(`${location.pathname}?${nextParams.toString()}`);
  }

  async function handleToggleLauncherMode() {
    const nextVal = !launcherMode;
    setLauncherMode(nextVal);
    try {
      await apiRequest("/api/me/profile", {
        method: "PATCH",
        body: { home_launcher_mode: nextVal },
      });
    } catch {
      // best effort
    }
    navigate(nextVal ? "/?grid=1" : "/ai/hoi-dap");
  }

  async function handleLogout() {
    setMobileOpen(false);
    await logoutSession();
    navigate("/dang-nhap", { replace: true });
  }

  function switchTenant(nextSlug: string, preferredAdminEmail?: string) {
    const cleanSlug = (nextSlug || "default").trim().toLowerCase();
    setActiveTenantSlug(cleanSlug);
    const nextEmail =
      cleanSlug === "default"
        ? DEFAULT_ACTOR_EMAIL
        : preferredAdminEmail?.trim().toLowerCase() || actorEmail || DEFAULT_ACTOR_EMAIL;
    setActiveActorEmail(nextEmail);
    setActorEmailState(nextEmail);
    revalidator.revalidate();
  }

  const outletContext: WorkspaceOutletContext = {
    communeName,
    activeTenantSlug,
    availableTenants,
    departments,
    currentUser,
    switchTenant,
  };

  function renderNavLink(item: NavItemConfig, variant: "desktop" | "mobile") {
    const Icon = item.icon;
    const active = isItemActive(item);
    const compact = variant === "desktop" && collapsed;
    return (
      <Link
        key={item.id}
        to={buildHref(item.pathname, item.tab)}
        title={compact ? item.label : undefined}
        aria-current={active ? "page" : undefined}
        onClick={() => setMobileOpen(false)}
        className={cn(
          "relative flex min-h-11 items-center gap-2.5 rounded-lg px-3 py-2 text-[14px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#004B8F]/40",
          compact && "justify-center px-2",
          active
            ? "bg-[#004B8F] text-white shadow-2xs"
            : "text-[#111827] hover:bg-[#F3F4F6] hover:text-[#004B8F]",
        )}
      >
        {active && variant === "desktop" && !compact && (
          <span
            aria-hidden="true"
            className="absolute left-0 inset-y-2 w-1 rounded-r-full bg-[#FFCD00]"
          />
        )}
        <Icon aria-hidden="true" className="relative z-10 h-4 w-4 shrink-0" />
        {!compact && <span className="relative z-10 flex-1 truncate">{item.label}</span>}
      </Link>
    );
  }

  function renderSidebar(variant: "desktop" | "mobile") {
    const compact = variant === "desktop" && collapsed;
    return (
      <div
        className={cn(
          "flex h-full flex-col bg-white border-r border-[#E5E7EB] text-[#111827] select-none",
          compact ? "w-16" : "w-64",
        )}
      >
        {/* Brand Header */}
        <div className="flex h-16 items-center gap-2.5 border-b border-[#E5E7EB] px-3.5 shrink-0">
          <CivicCrest className="h-8 w-8 shrink-0" />
          {!compact && (
            <div className="min-w-0 flex-1">
              <p className="text-[13px] font-bold tracking-tight text-[#001E3A] truncate">
                Chính quyền số
              </p>
              <p className="text-[11.5px] font-medium text-[#4B5563] truncate" title={communeName}>
                {communeName}
              </p>
            </div>
          )}
          {variant === "mobile" && (
            <SheetClose asChild>
              <Button
                type="button"
                variant="ghost"
                size="icon"
                aria-label="Đóng trình đơn điều hướng"
                className="h-11 w-11 shrink-0 text-[#4B5563] hover:bg-[#F3F4F6] hover:text-[#111827]"
              >
                <X aria-hidden="true" className="h-4 w-4" />
              </Button>
            </SheetClose>
          )}
        </div>

        {/* Compact Department & Tenant Context (Expanded Mode) */}
        {!compact && (
          <div className="border-b border-[#E5E7EB] bg-[#F9FAFB] px-3 py-2.5 space-y-2">
            <div className="flex items-center justify-between gap-1">
              <span className="text-[11px] font-semibold uppercase tracking-wide text-[#6B7280]">
                Không gian phòng
              </span>
              {deptLocked && (
                <span className="inline-flex items-center gap-1 text-[10.5px] font-medium text-[#A16207]">
                  <Lock aria-hidden="true" className="h-2.5 w-2.5" />
                  Cố định
                </span>
              )}
            </div>
            <Select
              value={currentDept.id}
              onValueChange={handleDepartmentChange}
              disabled={deptLocked}
            >
              <SelectTrigger
                aria-label="Chọn không gian phòng chuyên môn"
                className="h-8 w-full border-[#E5E7EB] bg-white text-xs font-medium text-[#111827]"
              >
                <SelectValue placeholder="Chọn phòng ban…">
                  {currentDept.name}
                </SelectValue>
              </SelectTrigger>
              <SelectContent>
                {departments.map((d) => (
                  <SelectItem key={d.id} value={d.id} className="text-xs">
                    {d.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>

            {showAdminItems && availableTenants.length > 1 && (
              <Select
                value={activeTenantSlug}
                onValueChange={(slug) => switchTenant(slug)}
              >
                <SelectTrigger
                  aria-label="Chuyển đổi đơn vị hành chính vận hành"
                  size="sm"
                  className="h-8 w-full border-[#E5E7EB] bg-white text-xs text-[#111827]"
                >
                  <SelectValue placeholder="Chọn đơn vị xã, phường…" />
                </SelectTrigger>
                <SelectContent>
                  {availableTenants.map((t) => (
                    <SelectItem key={t.slug} value={t.slug} className="text-xs">
                      {t.commune_name} ({t.slug})
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            )}
          </div>
        )}

        {/* 4-Group Navigation */}
        <nav
          aria-label="Điều hướng workspace"
          className="flex-1 overflow-y-auto px-2.5 py-3 space-y-4"
        >
          {SIDEBAR_GROUPS.map((grp) => {
            const visibleItems = NAV_ITEMS.filter(
              (item) =>
                item.group === grp.key &&
                ENABLED_SIDEBAR_HREFS.has(item.pathname) &&
                (!item.adminOnly || showAdminItems),
            );
            if (visibleItems.length === 0) return null;
            return (
              <div key={grp.key} className="space-y-1">
                {!compact && (
                  <p className="px-2.5 pb-1 text-[11px] font-semibold uppercase tracking-wider text-[#6B7280]">
                    {grp.title}
                  </p>
                )}
                {visibleItems.map((item) => renderNavLink(item, variant))}
              </div>
            );
          })}
        </nav>

        {/* Bottom Collapse Toggle (Desktop) */}
        {variant === "desktop" && (
          <div className="border-t border-[#E5E7EB] p-2 shrink-0">
            <button
              type="button"
              onClick={toggleSidebarCollapsed}
              aria-label={collapsed ? "Mở rộng sidebar" : "Thu gọn sidebar"}
              className={cn(
                "flex min-h-10 w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs font-medium text-[#4B5563] hover:bg-[#F3F4F6] hover:text-[#111827] transition-colors",
                compact && "justify-center px-0",
              )}
            >
              {collapsed ? (
                <ChevronRight aria-hidden="true" className="h-4 w-4 shrink-0" />
              ) : (
                <>
                  <ChevronLeft aria-hidden="true" className="h-4 w-4 shrink-0" />
                  <span className="truncate">Thu gọn sidebar</span>
                </>
              )}
            </button>
          </div>
        )}
      </div>
    );
  }

  const fullBleed = isFullViewportWorkspacePath(location.pathname);
  const agencyBadgeText = currentUser.agency_name || (currentUser.agency_id === "DU" ? "Đảng uỷ" : currentUser.agency_id === "UBMTTQ" ? "Uỷ ban MTTQ" : "Uỷ ban nhân dân");

  return (
    <div className="flex h-dvh w-full overflow-hidden bg-[#F9FAFB] text-[#111827]">
      {/* Keyboard Skip Link */}
      <a
        href="#main-workspace"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:rounded-lg focus:bg-[#004B8F] focus:px-4 focus:py-2.5 focus:text-xs focus:font-semibold focus:text-white focus:shadow-lg focus:ring-2 focus:ring-[#FFCD00]"
      >
        Bỏ qua đến nội dung chính
      </a>

      {/* Desktop Sticky Sidebar */}
      <aside
        style={{ viewTransitionName: "persistent-nav" }}
        className={cn(
          "hidden lg:block shrink-0 h-full",
          collapsed ? "w-16" : "w-64",
        )}
      >
        {renderSidebar("desktop")}
      </aside>

      {/* Main Content Column */}
      <div className="flex min-w-0 flex-1 flex-col h-full overflow-hidden">
        {/* Sticky 64px Header */}
        <header className="relative z-20 flex h-16 shrink-0 items-center justify-between gap-3 border-b border-[#E5E7EB] bg-white px-4 lg:px-6 shadow-2xs">
          {isRoutePending ? (
            <div
              aria-hidden="true"
              className="civic-nav-progress pointer-events-none absolute inset-x-0 top-0 h-[2.5px] overflow-hidden bg-[#EBF4FC]"
            />
          ) : null}

          <div className="flex items-center gap-3 min-w-0">
            <Sheet open={mobileOpen} onOpenChange={setMobileOpen}>
              <SheetTrigger asChild>
                <Button
                  type="button"
                  variant="outline"
                  size="icon"
                  aria-label="Mở trình đơn điều hướng"
                  className="lg:hidden h-10 w-10 shrink-0 border-[#E5E7EB]"
                >
                  <Menu aria-hidden="true" className="h-4 w-4" />
                </Button>
              </SheetTrigger>
              <SheetContent
                side="left"
                showCloseButton={false}
                className="p-0 w-64 border-r-0 overscroll-contain"
              >
                <SheetTitle className="sr-only">
                  Trình đơn điều hướng Nền tảng Chính quyền số
                </SheetTitle>
                {renderSidebar("mobile")}
              </SheetContent>
            </Sheet>

            <Link
              to={buildHref("/ai/hoi-dap")}
              className="text-sm sm:text-base font-bold tracking-tight text-[#111827] hover:text-[#004B8F] truncate focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#004B8F]/40 rounded"
            >
              Nền tảng Chính quyền số {communeName}
            </Link>

            {isClonedTenant && canSwitchTenants && (
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => switchTenant("default")}
                className="hidden xl:inline-flex h-7 gap-1 border-amber-300 bg-amber-50 text-amber-900 hover:bg-amber-100 text-xs"
              >
                <RotateCcw aria-hidden="true" className="h-3 w-3" />
                Đơn vị gốc
              </Button>
            )}
          </div>

          <div className="flex items-center gap-2 sm:gap-3 shrink-0">
            <span className="hidden md:inline-flex items-center rounded-full border border-[#E5E7EB] bg-[#F9FAFB] px-3 py-1 text-xs font-medium text-[#4B5563]">
              {currentUser.position} · {agencyBadgeText}
            </span>

            {/* Notifications Bell Popover */}
            <Popover>
              <PopoverTrigger asChild>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  aria-label="Thông báo"
                  className="relative h-9 w-9 rounded-lg text-[#4B5563] hover:bg-[#F3F4F6] hover:text-[#111827]"
                >
                  <Bell aria-hidden="true" className="h-4 w-4" />
                  {unreadCount > 0 && (
                    <span className="absolute -top-0.5 -right-0.5 inline-flex h-4 min-w-4 items-center justify-center rounded-full bg-[#DA251D] px-1 text-[10px] font-bold text-white tabular-nums">
                      {unreadCount}
                    </span>
                  )}
                </Button>
              </PopoverTrigger>
              <PopoverContent align="end" className="w-80 p-0 border-[#E5E7EB] bg-white">
                <div className="flex items-center justify-between border-b border-[#E5E7EB] px-4 py-3">
                  <p className="text-sm font-semibold text-[#111827]">Thông báo</p>
                  <Link
                    to="/van-ban/thong-bao"
                    className="text-xs font-medium text-[#004B8F] hover:underline"
                  >
                    Xem tất cả
                  </Link>
                </div>
                <div className="max-h-72 overflow-y-auto divide-y divide-[#E5E7EB]">
                  {notifications.length === 0 ? (
                    <p className="px-4 py-6 text-center text-xs text-[#6B7280]">
                      Chưa có thông báo nào
                    </p>
                  ) : (
                    notifications.map((n) => (
                      <Link
                        key={n.id}
                        to={n.link_href || "/van-ban/thong-bao"}
                        className="block px-4 py-2.5 hover:bg-[#F9FAFB] transition-colors"
                      >
                        <p className={cn("text-xs text-[#111827]", !n.is_read && "font-semibold")}>
                          {n.title}
                        </p>
                        {n.body && (
                          <p className="mt-0.5 text-[11px] text-[#6B7280] line-clamp-2">
                            {n.body}
                          </p>
                        )}
                      </Link>
                    ))
                  )}
                </div>
              </PopoverContent>
            </Popover>

            {/* Personal Account Dropdown */}
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  aria-label={`Tài khoản: ${currentUser.full_name}`}
                  className="h-9 gap-2 rounded-lg border-[#E5E7EB] bg-white px-2.5 text-xs font-medium text-[#111827] hover:bg-[#F3F4F6]"
                >
                  <span
                    aria-hidden="true"
                    className="flex h-6 w-6 items-center justify-center rounded-full bg-[#004B8F] text-[11px] font-bold text-white"
                  >
                    {(currentUser.full_name || currentUser.email).slice(0, 1).toUpperCase()}
                  </span>
                  <span className="hidden sm:inline max-w-[140px] truncate">
                    {currentUser.full_name}
                  </span>
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="w-60 border-[#E5E7EB] bg-white">
                <div className="px-2.5 py-2 border-b border-[#E5E7EB]">
                  <p className="text-xs font-semibold text-[#111827] truncate">
                    {currentUser.full_name}
                  </p>
                  <p className="text-[11px] text-[#6B7280] truncate" translate="no">
                    {currentUser.email}
                  </p>
                </div>
                <DropdownMenuItem asChild>
                  <Link to="/trang-ca-nhan" className="flex items-center gap-2 text-xs cursor-pointer">
                    <User aria-hidden="true" className="h-3.5 w-3.5" />
                    Trang cá nhân
                  </Link>
                </DropdownMenuItem>
                <DropdownMenuItem asChild>
                  <Link to="/cai-dat" className="flex items-center gap-2 text-xs cursor-pointer">
                    <Settings aria-hidden="true" className="h-3.5 w-3.5" />
                    Cài đặt
                  </Link>
                </DropdownMenuItem>
                <DropdownMenuItem
                  onClick={() => void handleToggleLauncherMode()}
                  className="flex items-center justify-between gap-2 text-xs cursor-pointer"
                >
                  <span className="flex items-center gap-2">
                    <LayoutGrid aria-hidden="true" className="h-3.5 w-3.5" />
                    Dùng giao diện trang chủ dạng ô
                  </span>
                  {launcherMode && (
                    <Badge className="bg-[#004B8F] text-white text-[10px] px-1.5 py-0">
                      Bật
                    </Badge>
                  )}
                </DropdownMenuItem>
                <DropdownMenuSeparator />
                <DropdownMenuItem
                  onClick={() => void handleLogout()}
                  className="flex items-center gap-2 text-xs text-[#B91C1C] cursor-pointer"
                >
                  <LogOut aria-hidden="true" className="h-3.5 w-3.5" />
                  Đăng xuất
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </div>
        </header>

        {/* Main Workspace Canvas (Full-Bleed for Chat/Editor vs Standard Scrollable) */}
        <main
          id="main-workspace"
          tabIndex={-1}
          className={cn(
            "flex-1 min-w-0 focus:outline-none",
            fullBleed
              ? "overflow-hidden"
              : "overflow-y-auto [scrollbar-gutter:stable] p-4 lg:p-6",
          )}
        >
          <Outlet context={outletContext} />
        </main>

        {!fullBleed && (
          <footer className="shrink-0 border-t border-[#E5E7EB] bg-white px-4 lg:px-6 py-2 text-center text-xs text-[#4B5563]">
            <span className="font-semibold text-[#111827]">Nguyên tắc sử dụng: </span>
            {LEGAL_DISCLAIMER_TEXT}
          </footer>
        )}

        {liveToast && (
          <div
            role="status"
            aria-live="polite"
            className="fixed bottom-4 right-4 z-50 w-80 rounded-xl border border-[#CFE3F7] bg-white p-3.5 shadow-lg text-xs space-y-1.5"
          >
            <div className="flex items-start justify-between gap-2">
              <div className="flex items-center gap-1.5 font-bold text-[#004B8F]">
                <Bell aria-hidden="true" className="h-3.5 w-3.5 shrink-0" />
                <span className="line-clamp-1">{liveToast.title}</span>
              </div>
              <button
                type="button"
                aria-label="Đóng thông báo nhanh"
                onClick={() => setLiveToast(null)}
                className="inline-flex h-5 w-5 items-center justify-center rounded text-[#6B7280] hover:bg-[#F3F4F6] hover:text-[#111827]"
              >
                <X aria-hidden="true" className="h-3.5 w-3.5" />
              </button>
            </div>
            {liveToast.body && (
              <p className="text-[#4B5563] line-clamp-2">{liveToast.body}</p>
            )}
            <Link
              to={liveToast.link_href || "/van-ban/thong-bao"}
              onClick={() => setLiveToast(null)}
              className="inline-block font-semibold text-[#004B8F] hover:underline"
            >
              Mở chi tiết →
            </Link>
          </div>
        )}
      </div>
    </div>
  );
}
