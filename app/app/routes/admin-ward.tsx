import { useEffect, useState } from "react";
import { Copy, MapPin, RefreshCw } from "lucide-react";
import { useOutletContext } from "react-router";
import { apiRequest, type WorkspaceOutletContext } from "~/lib/api";
import { ModuleHeader } from "~/components/workspace/module-surface";
import { Badge } from "~/components/ui/badge";
import { Button } from "~/components/ui/button";
import { Card } from "~/components/ui/card";
import { Input } from "~/components/ui/input";
import { Label } from "~/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "~/components/ui/select";

interface WardRecord {
  code: string;
  name: string;
  unit_type: "Phường" | "Xã" | "Đặc khu";
  province_name: string;
  address: string;
  status: string;
  officer_count?: number;
}

interface WardTenantItem {
  slug: string;
  commune_name: string;
  unit_type: string;
  province_name: string;
  officer_count?: number;
  status: string;
}

export default function AdminWardRoute() {
  const outlet = useOutletContext<WorkspaceOutletContext | undefined>();
  const canSwitchTenants =
    outlet?.currentUser?.role === "owner" ||
    outlet?.currentUser?.rbac_role === "super_admin";
  const [ward, setWard] = useState<WardRecord | null>(null);
  const [wards, setWards] = useState<WardTenantItem[]>([]);
  const [name, setName] = useState("");
  const [code, setCode] = useState("");
  const [unitType, setUnitType] = useState<"Phường" | "Xã" | "Đặc khu">("Phường");
  const [province, setProvince] = useState("TP. Hồ Chí Minh");
  const [address, setAddress] = useState("");
  const [cloneName, setCloneName] = useState("");
  const [cloneEmail, setCloneEmail] = useState("");
  const [msg, setMsg] = useState<string | null>(null);

  async function loadWard() {
    const res = await apiRequest<{ ward: WardRecord; wards: WardTenantItem[] }>("/api/org/ward");
    setWard(res.ward);
    setWards(res.wards);
    setName(res.ward.name);
    setCode(res.ward.code);
    setUnitType(res.ward.unit_type || "Phường");
    setProvince(res.ward.province_name || "TP. Hồ Chí Minh");
    setAddress(res.ward.address || "");
  }

  useEffect(() => {
    void loadWard().catch(() => {});
  }, []);

  async function handleSaveWard(ev: React.FormEvent) {
    ev.preventDefault();
    try {
      await apiRequest("/api/org/ward", {
        method: "PATCH",
        body: { code, name, unit_type: unitType, province_name: province, address },
      });
      setMsg("Đã lưu thông tin đơn vị hành chính.");
      await loadWard();
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Không thể cập nhật địa phương.");
    }
  }

  async function handleCloneWard(ev: React.FormEvent) {
    ev.preventDefault();
    try {
      const created = await apiRequest<{ slug: string; commune_name: string }>(
        "/api/m07/clone-tenant",
        {
          method: "POST",
          body: { commune_name: cloneName, admin_email: cloneEmail },
        },
      );
      setMsg(`Đã nhân bản đơn vị mới: ${created.commune_name} (${created.slug}).`);
      setCloneName("");
      setCloneEmail("");
      await loadWard();
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Không thể nhân bản địa phương.");
    }
  }

  return (
    <div className="mx-auto max-w-7xl space-y-5">
      <ModuleHeader.Root>
        <ModuleHeader.Content>
          <ModuleHeader.Eyebrow>Tài khoản & Phân quyền</ModuleHeader.Eyebrow>
          <ModuleHeader.Title>Quản lý địa phương</ModuleHeader.Title>
          <ModuleHeader.Description>
            Cấu hình đơn vị hành chính (phường/xã/đặc khu) trên hệ thống ({wards.length} địa phương)
          </ModuleHeader.Description>
        </ModuleHeader.Content>
        <ModuleHeader.Actions>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => void loadWard()}
            className="gap-1.5 text-xs border-[#E5E7EB] bg-white"
          >
            <RefreshCw aria-hidden="true" className="h-3.5 w-3.5" />
            Làm mới
          </Button>
        </ModuleHeader.Actions>
      </ModuleHeader.Root>

      {msg && (
        <div role="status" aria-live="polite" className="rounded-lg border border-[#CFE3F7] bg-[#EBF4FC] px-4 py-2.5 text-xs font-medium text-[#001E3A]">
          {msg}
        </div>
      )}

      <Card className="border-[#E5E7EB] bg-white p-4 rounded-xl shadow-2xs">
        <div className="overflow-x-auto rounded-lg border border-[#E5E7EB]">
          <table className="w-full text-left border-collapse text-xs">
            <thead className="bg-[#F9FAFB] border-b border-[#E5E7EB] text-[12px] font-semibold uppercase text-[#4B5563]">
              <tr>
                <th className="px-3.5 py-2.5 border-r border-[#E5E7EB]">TÊN ĐỊA PHƯƠNG</th>
                <th className="px-3.5 py-2.5 border-r border-[#E5E7EB]">MÃ</th>
                <th className="px-3.5 py-2.5 border-r border-[#E5E7EB]">LOẠI</th>
                <th className="px-3.5 py-2.5 border-r border-[#E5E7EB]">TỈNH/TP</th>
                <th className="px-3.5 py-2.5 border-r border-[#E5E7EB]">CÁN BỘ</th>
                <th className="px-3.5 py-2.5 border-r border-[#E5E7EB]">TRẠNG THÁI</th>
                <th className="px-3.5 py-2.5 text-right">THAO TÁC</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E5E7EB]">
              {wards.map((w) => (
                <tr key={w.slug} className="hover:bg-[#F9FAFB]">
                  <td className="px-3.5 py-3 border-r border-[#E5E7EB]">
                    <p className="font-semibold text-[#111827] flex items-center gap-1.5">
                      <MapPin aria-hidden="true" className="h-3.5 w-3.5 text-[#004B8F]" />
                      {w.commune_name}
                    </p>
                    {w.slug === "default" && ward?.address && (
                      <p className="text-[11px] text-[#6B7280]">{ward.address}</p>
                    )}
                  </td>
                  <td className="px-3.5 py-3 border-r border-[#E5E7EB] font-mono">{w.slug === "default" ? (ward?.code ?? "phuongchoquan") : w.slug}</td>
                  <td className="px-3.5 py-3 border-r border-[#E5E7EB]">{w.unit_type}</td>
                  <td className="px-3.5 py-3 border-r border-[#E5E7EB]">{w.province_name}</td>
                  <td className="px-3.5 py-3 border-r border-[#E5E7EB] tabular-nums">{w.officer_count ?? ward?.officer_count ?? 1}</td>
                  <td className="px-3.5 py-3 border-r border-[#E5E7EB]">
                    <Badge className="bg-emerald-50 text-[#15803D] border border-emerald-200 text-[11px]">
                      Hoạt động
                    </Badge>
                  </td>
                  <td className="px-3.5 py-3 text-right">
                    {canSwitchTenants && outlet?.switchTenant && w.slug !== outlet.activeTenantSlug && (
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        onClick={() => outlet.switchTenant(w.slug)}
                        className="h-7 px-2.5 text-xs border-[#E5E7EB]"
                      >
                        Chuyển sang
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Card className="border-[#E5E7EB] bg-white p-4 rounded-xl space-y-3">
          <h2 className="text-sm font-bold text-[#111827]">Cập nhật hồ sơ địa phương hiện tại</h2>
          <form onSubmit={handleSaveWard} className="space-y-3 text-xs">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="space-y-1">
                <Label htmlFor="ward-name">Tên đơn vị hành chính</Label>
                <Input id="ward-name" value={name} onChange={(e) => setName(e.target.value)} required />
              </div>
              <div className="space-y-1">
                <Label htmlFor="ward-code">Mã định danh</Label>
                <Input id="ward-code" spellCheck={false} value={code} onChange={(e) => setCode(e.target.value)} required />
              </div>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="space-y-1">
                <Label>Loại đơn vị</Label>
                <Select value={unitType} onValueChange={(v) => setUnitType(v as "Phường" | "Xã" | "Đặc khu")}>
                  <SelectTrigger aria-label="Chọn loại đơn vị hành chính" className="h-9 text-xs">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="Phường" className="text-xs">Phường</SelectItem>
                    <SelectItem value="Xã" className="text-xs">Xã</SelectItem>
                    <SelectItem value="Đặc khu" className="text-xs">Đặc khu</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-1">
                <Label htmlFor="ward-province">Tỉnh / Thành phố</Label>
                <Input id="ward-province" value={province} onChange={(e) => setProvince(e.target.value)} />
              </div>
            </div>
            <div className="space-y-1">
              <Label htmlFor="ward-address">Địa chỉ trụ sở</Label>
              <Input id="ward-address" value={address} onChange={(e) => setAddress(e.target.value)} />
            </div>
            <Button type="submit" size="sm" className="bg-[#004B8F] hover:bg-[#003C73] text-white">
              Lưu cấu hình địa phương
            </Button>
          </form>
        </Card>

        <Card className="border-[#E5E7EB] bg-white p-4 rounded-xl space-y-3">
          <h2 className="text-sm font-bold text-[#111827] flex items-center gap-1.5">
            <Copy aria-hidden="true" className="h-4 w-4 text-[#004B8F]" />
            Nhân bản không gian số cho Phường / Xã mới
          </h2>
          <form onSubmit={handleCloneWard} className="space-y-3 text-xs">
            <div className="space-y-1">
              <Label htmlFor="clone-ward-name">Tên Phường / Xã mới *</Label>
              <Input
                id="clone-ward-name"
                value={cloneName}
                onChange={(e) => setCloneName(e.target.value)}
                placeholder="Ví dụ: UBND Phường Nguyễn Cư Trinh"
                required
              />
            </div>
            <div className="space-y-1">
              <Label htmlFor="clone-admin-email">Email Quản trị viên đơn vị mới *</Label>
              <Input
                id="clone-admin-email"
                type="email"
                spellCheck={false}
                value={cloneEmail}
                onChange={(e) => setCloneEmail(e.target.value)}
                placeholder="quantri@phuongmoi.gov.vn"
                required
              />
            </div>
            <Button type="submit" size="sm" className="bg-[#004B8F] hover:bg-[#003C73] text-white">
              Khởi tạo đơn vị độc lập
            </Button>
          </form>
        </Card>
      </div>
    </div>
  );
}
