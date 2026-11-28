import { useDeferredValue, useEffect, useState } from "react";
import { Plus, RefreshCw, Search, UserCog } from "lucide-react";
import { useOutletContext } from "react-router";
import {
  apiRequest,
  type CanonicalRbacRole,
  type RbacUser,
  type WorkspaceOutletContext,
} from "~/lib/api";
import { ModuleHeader } from "~/components/workspace/module-surface";
import { Badge } from "~/components/ui/badge";
import { Button } from "~/components/ui/button";
import { Card } from "~/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "~/components/ui/dialog";
import { Input } from "~/components/ui/input";
import { Label } from "~/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "~/components/ui/select";

const ROLE_LABELS: Record<CanonicalRbacRole, string> = {
  super_admin: "Quản trị hệ thống",
  ward_admin: "Quản trị địa phương",
  agency_leader: "Lãnh đạo cơ quan",
  dept_head: "Trưởng phòng",
  clerk: "Văn thư",
  specialist: "Chuyên viên",
};

export default function AdminOfficersRoute() {
  const outlet = useOutletContext<WorkspaceOutletContext | undefined>();
  const isAdmin =
    outlet?.currentUser?.role === "owner" ||
    outlet?.currentUser?.rbac_role === "super_admin" ||
    outlet?.currentUser?.rbac_role === "ward_admin";

  const [officers, setOfficers] = useState<RbacUser[]>([]);
  const [agencies, setAgencies] = useState<Array<{ code: string; name: string }>>([]);
  const [depts, setDepts] = useState<Array<{ id: string; name: string }>>([]);
  const [query, setQuery] = useState("");
  const deferredQuery = useDeferredValue(query);
  const [statusFilter, setStatusFilter] = useState("all");
  const [dialogOpen, setDialogOpen] = useState(false);
  const [editingUser, setEditingUser] = useState<RbacUser | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [position, setPosition] = useState("Chuyên viên");
  const [rbacRole, setRbacRole] = useState<CanonicalRbacRole>("specialist");
  const [agencyId, setAgencyId] = useState("UBND");
  const [deptId, setDeptId] = useState("VP");
  const [staffCode, setStaffCode] = useState("");
  const [activeFlag, setActiveFlag] = useState(true);
  const [newPassword, setNewPassword] = useState("");

  async function loadAll() {
    const [offRes, agRes, dpRes] = await Promise.all([
      apiRequest<{ officers: RbacUser[] }>(
        `/api/org/officers?active=${encodeURIComponent(statusFilter)}`,
      ),
      apiRequest<{ agencies: Array<{ code: string; name: string }> }>("/api/org/agencies"),
      apiRequest<{ departments: Array<{ id: string; name: string }> }>("/api/org/departments"),
    ]);
    setOfficers(offRes.officers);
    setAgencies(agRes.agencies);
    setDepts(dpRes.departments);
  }

  useEffect(() => {
    void loadAll().catch(() => {});
  }, [statusFilter]);

  function openCreateDialog() {
    setEditingUser(null);
    setEmail("");
    setFullName("");
    setPosition("Chuyên viên");
    setRbacRole("specialist");
    setAgencyId("UBND");
    setDeptId("VP");
    setStaffCode("");
    setActiveFlag(true);
    setNewPassword("");
    setDialogOpen(true);
  }

  function openEditDialog(u: RbacUser) {
    setEditingUser(u);
    setEmail(u.email);
    setFullName(u.full_name);
    setPosition(u.position);
    setRbacRole(u.rbac_role ?? (u.role === "owner" ? "super_admin" : "specialist"));
    setAgencyId(u.agency_id ?? "UBND");
    setDeptId(String(u.department_id));
    setStaffCode(u.staff_code ?? "");
    setActiveFlag(u.active);
    setNewPassword("");
    setDialogOpen(true);
  }

  async function handleSaveOfficer(ev: React.FormEvent) {
    ev.preventDefault();
    setStatusMsg(null);
    try {
      if (editingUser) {
        await apiRequest(`/api/org/officers/${editingUser.id}`, {
          method: "PATCH",
          body: {
            full_name: fullName,
            position,
            rbac_role: rbacRole,
            agency_id: agencyId,
            department_id: deptId,
            staff_code: staffCode,
            active: activeFlag,
            ...(newPassword.trim() ? { new_password: newPassword.trim() } : {}),
          },
        });
        setStatusMsg(`Đã cập nhật tài khoản ${editingUser.email}.`);
      } else {
        await apiRequest("/api/org/officers", {
          method: "POST",
          body: {
            email,
            full_name: fullName,
            position,
            rbac_role: rbacRole,
            agency_id: agencyId,
            department_id: deptId,
            staff_code: staffCode,
          },
        });
        setStatusMsg(`Đã tạo tài khoản cán bộ ${email}.`);
      }
      setDialogOpen(false);
      await loadAll();
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Không thể lưu tài khoản.");
    }
  }

  const filtered = officers.filter((u) => {
    const kw = deferredQuery.trim().toLowerCase();
    if (!kw) return true;
    return `${u.full_name} ${u.email} ${u.position} ${u.staff_code ?? ""}`
      .toLowerCase()
      .includes(kw);
  });

  return (
    <div className="mx-auto max-w-7xl space-y-5">
      <ModuleHeader.Root>
        <ModuleHeader.Content>
          <ModuleHeader.Eyebrow>Tài khoản & Phân quyền</ModuleHeader.Eyebrow>
          <ModuleHeader.Title>Quản lý cán bộ</ModuleHeader.Title>
          <ModuleHeader.Description>
            Danh sách tài khoản cán bộ trong hệ thống ({filtered.length} tài khoản)
          </ModuleHeader.Description>
        </ModuleHeader.Content>
        <ModuleHeader.Actions>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => void loadAll()}
            className="gap-1.5 text-xs border-[#E5E7EB] bg-white"
          >
            <RefreshCw aria-hidden="true" className="h-3.5 w-3.5" />
            Làm mới
          </Button>
          {isAdmin && (
            <Button
              type="button"
              size="sm"
              onClick={openCreateDialog}
              className="gap-1.5 text-xs bg-[#004B8F] hover:bg-[#003C73] text-white"
            >
              <Plus aria-hidden="true" className="h-3.5 w-3.5" />
              Tạo tài khoản
            </Button>
          )}
        </ModuleHeader.Actions>
      </ModuleHeader.Root>

      {statusMsg && (
        <div role="status" aria-live="polite" className="rounded-lg border border-[#CFE3F7] bg-[#EBF4FC] px-4 py-2.5 text-xs font-medium text-[#001E3A]">
          {statusMsg}
        </div>
      )}

      <Card className="border-[#E5E7EB] bg-white p-4 space-y-4 rounded-xl shadow-2xs">
        <div className="flex flex-wrap items-center gap-3">
          <div className="relative flex-1 min-w-[240px]">
            <Search aria-hidden="true" className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-[#6B7280]" />
            <Input
              aria-label="Tìm tên, email, mã cán bộ"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Tìm tên, email, mã cán bộ…"
              className="h-9 pl-9 text-xs border-[#E5E7EB]"
            />
          </div>
          <Select value={statusFilter} onValueChange={setStatusFilter}>
            <SelectTrigger aria-label="Lọc trạng thái tài khoản" className="h-9 w-48 text-xs border-[#E5E7EB]">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all" className="text-xs">Tất cả trạng thái</SelectItem>
              <SelectItem value="active" className="text-xs">Đang hoạt động</SelectItem>
              <SelectItem value="inactive" className="text-xs">Ngừng hoạt động</SelectItem>
            </SelectContent>
          </Select>
        </div>

        <div className="overflow-x-auto rounded-lg border border-[#E5E7EB]">
          <table className="w-full text-left border-collapse text-xs">
            <thead className="bg-[#F9FAFB] border-b border-[#E5E7EB] text-[12px] font-semibold uppercase text-[#4B5563]">
              <tr>
                <th className="px-3.5 py-2.5 border-r border-[#E5E7EB]">HỌ TÊN</th>
                <th className="px-3.5 py-2.5 border-r border-[#E5E7EB]">EMAIL</th>
                <th className="px-3.5 py-2.5 border-r border-[#E5E7EB]">CƠ QUAN</th>
                <th className="px-3.5 py-2.5 border-r border-[#E5E7EB]">PHÒNG BAN</th>
                <th className="px-3.5 py-2.5 border-r border-[#E5E7EB]">PHÂN QUYỀN</th>
                <th className="px-3.5 py-2.5 border-r border-[#E5E7EB]">ĐĂNG NHẬP CUỐI</th>
                <th className="px-3.5 py-2.5 border-r border-[#E5E7EB]">TRẠNG THÁI</th>
                <th className="px-3.5 py-2.5 text-right">THAO TÁC</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E5E7EB]">
              {filtered.map((u) => {
                const roleKey = u.rbac_role ?? (u.role === "owner" ? "super_admin" : "specialist");
                return (
                  <tr key={u.id} className="hover:bg-[#F9FAFB]">
                    <td className="px-3.5 py-3 border-r border-[#E5E7EB]">
                      <p className="font-semibold text-[#111827]">{u.full_name}</p>
                      <p className="text-[11px] text-[#6B7280]">{u.position}</p>
                    </td>
                    <td className="px-3.5 py-3 border-r border-[#E5E7EB] font-mono text-[11.5px]" translate="no">
                      {u.email}
                    </td>
                    <td className="px-3.5 py-3 border-r border-[#E5E7EB]">
                      {u.agency_name || u.agency_id || "UBND"}
                    </td>
                    <td className="px-3.5 py-3 border-r border-[#E5E7EB]">
                      {u.department_name || u.department_id}
                    </td>
                    <td className="px-3.5 py-3 border-r border-[#E5E7EB]">
                      <Badge variant="outline" className="border-[#004B8F]/30 bg-[#EBF4FC] text-[#004B8F] text-[11px]">
                        {ROLE_LABELS[roleKey] ?? roleKey}
                      </Badge>
                    </td>
                    <td className="px-3.5 py-3 border-r border-[#E5E7EB] tabular-nums text-[#4B5563]">
                      {u.last_login_at ? u.last_login_at.slice(0, 10) : "Chưa đăng nhập"}
                    </td>
                    <td className="px-3.5 py-3 border-r border-[#E5E7EB]">
                      <Badge
                        className={
                          u.active
                            ? "bg-emerald-50 text-[#15803D] border border-emerald-200 text-[11px]"
                            : "bg-slate-100 text-[#6B7280] border border-slate-200 text-[11px]"
                        }
                      >
                        {u.active ? "Đang hoạt động" : "Ngừng hoạt động"}
                      </Badge>
                    </td>
                    <td className="px-3.5 py-3 text-right">
                      {isAdmin && (
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          onClick={() => openEditDialog(u)}
                          className="h-7 px-2.5 text-xs border-[#E5E7EB]"
                        >
                          Sửa
                        </Button>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Card>

      <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
        <DialogContent className="sm:max-w-lg bg-white border-[#E5E7EB]">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2 text-base">
              <UserCog aria-hidden="true" className="h-4 w-4 text-[#004B8F]" />
              {editingUser ? "Cập nhật tài khoản cán bộ" : "Tạo tài khoản cán bộ mới"}
            </DialogTitle>
          </DialogHeader>
          <form onSubmit={handleSaveOfficer} className="space-y-3.5 text-xs">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="space-y-1">
                <Label htmlFor="off-email">Email công vụ *</Label>
                <Input
                  id="off-email"
                  type="email"
                  spellCheck={false}
                  disabled={Boolean(editingUser)}
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="off-code">Mã cán bộ</Label>
                <Input
                  id="off-code"
                  spellCheck={false}
                  value={staffCode}
                  onChange={(e) => setStaffCode(e.target.value)}
                  placeholder="CB-0025"
                />
              </div>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="space-y-1">
                <Label htmlFor="off-name">Họ và tên *</Label>
                <Input
                  id="off-name"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  required
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="off-pos">Chức vụ</Label>
                <Input
                  id="off-pos"
                  value={position}
                  onChange={(e) => setPosition(e.target.value)}
                />
              </div>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div className="space-y-1">
                <Label>Vai trò phân quyền</Label>
                <Select value={rbacRole} onValueChange={(v) => setRbacRole(v as CanonicalRbacRole)}>
                  <SelectTrigger aria-label="Chọn vai trò phân quyền" className="h-9 text-xs">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {Object.entries(ROLE_LABELS).map(([k, lbl]) => (
                      <SelectItem key={k} value={k} className="text-xs">
                        {lbl}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-1">
                <Label>Cơ quan</Label>
                <Select value={agencyId} onValueChange={setAgencyId}>
                  <SelectTrigger aria-label="Chọn cơ quan" className="h-9 text-xs">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {agencies.map((a) => (
                      <SelectItem key={a.code} value={a.code} className="text-xs">
                        {a.name}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-1">
                <Label>Phòng ban</Label>
                <Select value={deptId} onValueChange={setDeptId}>
                  <SelectTrigger aria-label="Chọn phòng ban" className="h-9 text-xs">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {depts.map((d) => (
                      <SelectItem key={d.id} value={d.id} className="text-xs">
                        {d.name}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            </div>
            {editingUser && (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
                <div className="space-y-1">
                  <Label>Trạng thái tài khoản</Label>
                  <Select
                    value={activeFlag ? "active" : "inactive"}
                    onValueChange={(v) => setActiveFlag(v === "active")}
                  >
                    <SelectTrigger aria-label="Chọn trạng thái tài khoản" className="h-9 text-xs">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="active" className="text-xs">
                        Đang hoạt động
                      </SelectItem>
                      <SelectItem value="inactive" className="text-xs">
                        Ngừng hoạt động (Khóa phiên)
                      </SelectItem>
                    </SelectContent>
                  </Select>
                </div>
                <div className="space-y-1">
                  <Label htmlFor="off-new-password">Đặt lại mật khẩu mới (tùy chọn)</Label>
                  <Input
                    id="off-new-password"
                    type="password"
                    spellCheck={false}
                    autoComplete="new-password"
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    placeholder="Để trống nếu giữ nguyên…"
                  />
                </div>
              </div>
            )}
            <div className="flex justify-end gap-2 pt-2">
              <Button type="button" variant="outline" size="sm" onClick={() => setDialogOpen(false)}>
                Hủy
              </Button>
              <Button type="submit" size="sm" className="bg-[#004B8F] hover:bg-[#003C73] text-white">
                Lưu tài khoản
              </Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
