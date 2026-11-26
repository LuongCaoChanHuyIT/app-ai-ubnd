import { useEffect, useState } from "react";
import { Plus, RefreshCw, Tags } from "lucide-react";
import { apiRequest } from "~/lib/api";
import { ModuleHeader } from "~/components/workspace/module-surface";
import { Badge } from "~/components/ui/badge";
import { Button } from "~/components/ui/button";
import { Card } from "~/components/ui/card";
import { Input } from "~/components/ui/input";
import { Label } from "~/components/ui/label";

interface AdminFieldRow {
  code: string;
  name: string;
  department_id: string;
  department_name: string;
  description: string;
  status: string;
}

export default function AdminFieldsRoute() {
  const [fields, setFields] = useState<AdminFieldRow[]>([]);
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [deptId, setDeptId] = useState("VP");
  const [desc, setDesc] = useState("");
  const [msg, setMsg] = useState<string | null>(null);

  async function loadFields() {
    const res = await apiRequest<{ fields: AdminFieldRow[] }>("/api/org/fields");
    setFields(res.fields);
  }

  useEffect(() => {
    void loadFields().catch(() => {});
  }, []);

  async function handleAdd(ev: React.FormEvent) {
    ev.preventDefault();
    try {
      await apiRequest("/api/org/fields", {
        method: "POST",
        body: { code, name, department_id: deptId, description: desc },
      });
      setCode("");
      setName("");
      setDesc("");
      setMsg("Đã thêm lĩnh vực hành chính mới.");
      await loadFields();
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Không thể thêm lĩnh vực.");
    }
  }

  async function handleDelete(fieldCode: string) {
    try {
      await apiRequest(`/api/org/fields/${encodeURIComponent(fieldCode)}`, {
        method: "DELETE",
      });
      setMsg(`Đã xóa lĩnh vực ${fieldCode}.`);
      await loadFields();
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Không thể xóa lĩnh vực.");
    }
  }

  return (
    <div className="mx-auto max-w-7xl space-y-5">
      <ModuleHeader.Root>
        <ModuleHeader.Content>
          <ModuleHeader.Eyebrow>Tài khoản & Phân quyền</ModuleHeader.Eyebrow>
          <ModuleHeader.Title>Quản lý lĩnh vực</ModuleHeader.Title>
          <ModuleHeader.Description>
            Danh mục lĩnh vực hành chính phục vụ phân loại văn bản và phản ánh ({fields.length} lĩnh vực)
          </ModuleHeader.Description>
        </ModuleHeader.Content>
        <ModuleHeader.Actions>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => void loadFields()}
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
        <form onSubmit={handleAdd} className="grid grid-cols-1 sm:grid-cols-5 gap-3 items-end text-xs">
          <div className="space-y-1">
            <Label htmlFor="fld-code">Mã *</Label>
            <Input id="fld-code" spellCheck={false} value={code} onChange={(e) => setCode(e.target.value)} placeholder="NVQS" required />
          </div>
          <div className="space-y-1">
            <Label htmlFor="fld-name">Tên lĩnh vực *</Label>
            <Input id="fld-name" value={name} onChange={(e) => setName(e.target.value)} placeholder="Quốc phòng - Quân sự" required />
          </div>
          <div className="space-y-1">
            <Label htmlFor="fld-dept">Mã phòng phụ trách</Label>
            <Input id="fld-dept" spellCheck={false} value={deptId} onChange={(e) => setDeptId(e.target.value)} />
          </div>
          <div className="space-y-1">
            <Label htmlFor="fld-desc">Mô tả</Label>
            <Input id="fld-desc" value={desc} onChange={(e) => setDesc(e.target.value)} placeholder="Mô tả phạm vi…" />
          </div>
          <Button type="submit" size="sm" className="h-9 gap-1.5 bg-[#004B8F] hover:bg-[#003C73] text-white">
            <Plus aria-hidden="true" className="h-3.5 w-3.5" />
            Thêm lĩnh vực
          </Button>
        </form>

        <div className="overflow-x-auto rounded-lg border border-[#E5E7EB]">
          <table className="w-full text-left border-collapse text-xs">
            <thead className="bg-[#F9FAFB] border-b border-[#E5E7EB] text-[12px] font-semibold uppercase text-[#4B5563]">
              <tr>
                <th className="px-3.5 py-2.5 border-r border-[#E5E7EB]">MÃ</th>
                <th className="px-3.5 py-2.5 border-r border-[#E5E7EB]">TÊN LĨNH VỰC</th>
                <th className="px-3.5 py-2.5 border-r border-[#E5E7EB]">PHÒNG BAN PHỤ TRÁCH</th>
                <th className="px-3.5 py-2.5 border-r border-[#E5E7EB]">MÔ TẢ</th>
                <th className="px-3.5 py-2.5 border-r border-[#E5E7EB]">TRẠNG THÁI</th>
                <th className="px-3.5 py-2.5 text-right">THAO TÁC</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E5E7EB]">
              {fields.map((f) => (
                <tr key={f.code} className="hover:bg-[#F9FAFB]">
                  <td className="px-3.5 py-3 border-r border-[#E5E7EB] font-mono font-semibold text-[#004B8F]">
                    {f.code}
                  </td>
                  <td className="px-3.5 py-3 border-r border-[#E5E7EB] font-semibold text-[#111827]">
                    <span className="inline-flex items-center gap-1.5">
                      <Tags aria-hidden="true" className="h-3.5 w-3.5 text-[#004B8F]" />
                      {f.name}
                    </span>
                  </td>
                  <td className="px-3.5 py-3 border-r border-[#E5E7EB]">{f.department_name}</td>
                  <td className="px-3.5 py-3 border-r border-[#E5E7EB] text-[#4B5563]">{f.description}</td>
                  <td className="px-3.5 py-3 border-r border-[#E5E7EB]">
                    <Badge className="bg-emerald-50 text-[#15803D] border border-emerald-200 text-[11px]">
                      Đang dùng
                    </Badge>
                  </td>
                  <td className="px-3.5 py-3 text-right">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => void handleDelete(f.code)}
                      className="h-7 px-2.5 text-xs text-[#B91C1C] border-rose-200"
                    >
                      Xoá
                    </Button>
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
