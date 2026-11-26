import { useEffect, useState } from "react";
import { Building2, Plus, RefreshCw } from "lucide-react";
import { apiRequest } from "~/lib/api";
import { ModuleHeader } from "~/components/workspace/module-surface";
import { Badge } from "~/components/ui/badge";
import { Button } from "~/components/ui/button";
import { Card } from "~/components/ui/card";
import { Input } from "~/components/ui/input";
import { Label } from "~/components/ui/label";

interface AgencyRow {
  id: number;
  code: string;
  short_name: string;
  name: string;
  is_default: boolean;
  department_count: number;
  officer_count: number;
  status: string;
}

export default function AdminAgenciesRoute() {
  const [agencies, setAgencies] = useState<AgencyRow[]>([]);
  const [code, setCode] = useState("");
  const [shortName, setShortName] = useState("");
  const [name, setName] = useState("");
  const [msg, setMsg] = useState<string | null>(null);

  async function loadAgencies() {
    const res = await apiRequest<{ agencies: AgencyRow[] }>("/api/org/agencies");
    setAgencies(res.agencies);
  }

  useEffect(() => {
    void loadAgencies().catch(() => {});
  }, []);

  async function handleCreate(ev: React.FormEvent) {
    ev.preventDefault();
    try {
      await apiRequest("/api/org/agencies", {
        method: "POST",
        body: { code, short_name: shortName, name },
      });
      setCode("");
      setShortName("");
      setName("");
      setMsg("Đã thêm cơ quan mới.");
      await loadAgencies();
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Không thể thêm cơ quan.");
    }
  }

  async function handleDelete(id: number) {
    try {
      await apiRequest(`/api/org/agencies/${id}`, { method: "DELETE" });
      setMsg("Đã xóa cơ quan.");
      await loadAgencies();
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Không thể xóa cơ quan.");
    }
  }

  return (
    <div className="mx-auto max-w-7xl space-y-5">
      <ModuleHeader.Root>
        <ModuleHeader.Content>
          <ModuleHeader.Eyebrow>Tài khoản & Phân quyền</ModuleHeader.Eyebrow>
          <ModuleHeader.Title>Quản lý cơ quan</ModuleHeader.Title>
          <ModuleHeader.Description>
            Các cơ quan trong địa phương: Đảng uỷ, HĐND, UBND, UBMTTQ, Công an, Quân sự… ({agencies.length} cơ quan)
          </ModuleHeader.Description>
        </ModuleHeader.Content>
        <ModuleHeader.Actions>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => void loadAgencies()}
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

      <Card className="border-[#E5E7EB] bg-white p-4 space-y-4 rounded-xl shadow-2xs">
        <form onSubmit={handleCreate} className="grid grid-cols-1 sm:grid-cols-4 gap-3 items-end text-xs">
          <div className="space-y-1">
            <Label htmlFor="ag-name">Tên cơ quan *</Label>
            <Input id="ag-name" value={name} onChange={(e) => setName(e.target.value)} placeholder="Ban Chỉ huy Quân sự" required />
          </div>
          <div className="space-y-1">
            <Label htmlFor="ag-short">Viết tắt *</Label>
            <Input id="ag-short" spellCheck={false} value={shortName} onChange={(e) => setShortName(e.target.value)} placeholder="QS" required />
          </div>
          <div className="space-y-1">
            <Label htmlFor="ag-code">Mã cơ quan *</Label>
            <Input id="ag-code" spellCheck={false} value={code} onChange={(e) => setCode(e.target.value)} placeholder="BCHQS" required />
          </div>
          <Button type="submit" size="sm" className="h-9 gap-1.5 bg-[#004B8F] hover:bg-[#003C73] text-white">
            <Plus aria-hidden="true" className="h-3.5 w-3.5" />
            Thêm cơ quan
          </Button>
        </form>

        <div className="overflow-x-auto rounded-lg border border-[#E5E7EB]">
          <table className="w-full text-left border-collapse text-xs">
            <thead className="bg-[#F9FAFB] border-b border-[#E5E7EB] text-[12px] font-semibold uppercase text-[#4B5563]">
              <tr>
                <th className="px-3.5 py-2.5 border-r border-[#E5E7EB]">TÊN CƠ QUAN</th>
                <th className="px-3.5 py-2.5 border-r border-[#E5E7EB]">VIẾT TẮT</th>
                <th className="px-3.5 py-2.5 border-r border-[#E5E7EB]">MÃ</th>
                <th className="px-3.5 py-2.5 border-r border-[#E5E7EB]">PHÒNG BAN</th>
                <th className="px-3.5 py-2.5 border-r border-[#E5E7EB]">CÁN BỘ</th>
                <th className="px-3.5 py-2.5 border-r border-[#E5E7EB]">TRẠNG THÁI</th>
                <th className="px-3.5 py-2.5 text-right">THAO TÁC</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E5E7EB]">
              {agencies.map((a) => (
                <tr key={a.id} className="hover:bg-[#F9FAFB]">
                  <td className="px-3.5 py-3 border-r border-[#E5E7EB] font-semibold text-[#111827]">
                    <span className="inline-flex items-center gap-1.5">
                      <Building2 aria-hidden="true" className="h-3.5 w-3.5 text-[#004B8F]" />
                      {a.name}
                      {a.is_default && (
                        <Badge variant="outline" className="text-[10px] border-[#004B8F]/30 text-[#004B8F]">
                          Mặc định
                        </Badge>
                      )}
                    </span>
                  </td>
                  <td className="px-3.5 py-3 border-r border-[#E5E7EB]">{a.short_name}</td>
                  <td className="px-3.5 py-3 border-r border-[#E5E7EB] font-mono">{a.code}</td>
                  <td className="px-3.5 py-3 border-r border-[#E5E7EB] tabular-nums">{a.department_count}</td>
                  <td className="px-3.5 py-3 border-r border-[#E5E7EB] tabular-nums">{a.officer_count}</td>
                  <td className="px-3.5 py-3 border-r border-[#E5E7EB]">
                    <Badge className="bg-emerald-50 text-[#15803D] border border-emerald-200 text-[11px]">
                      Hoạt động
                    </Badge>
                  </td>
                  <td className="px-3.5 py-3 text-right">
                    {!a.is_default && !["UBND", "DU", "UBMTTQ"].includes(a.code) && (
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        onClick={() => void handleDelete(a.id)}
                        className="h-7 px-2.5 text-xs text-[#B91C1C] border-rose-200"
                      >
                        Xoá
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
