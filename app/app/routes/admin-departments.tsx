import { useEffect, useState } from "react";
import { Link, useLocation } from "react-router";
import { Network, RefreshCw } from "lucide-react";
import { apiRequest } from "~/lib/api";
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
import { Textarea } from "~/components/ui/textarea";

interface OrgDeptRow {
  id: string;
  code: string;
  name: string;
  short_code: string;
  agency_id: string;
  agency_name: string;
  leader_email: string;
  field_codes: string[];
  officer_count: number;
  instruction: string;
  active: boolean;
}

export default function AdminDepartmentsRoute() {
  const location = useLocation();
  const isLeaderView = location.pathname.endsWith("/lanh-dao-phu-trach");
  const [depts, setDepts] = useState<OrgDeptRow[]>([]);
  const [agencyFilter, setAgencyFilter] = useState("ALL");
  const [editing, setEditing] = useState<OrgDeptRow | null>(null);
  const [leaderEmail, setLeaderEmail] = useState("");
  const [instruction, setInstruction] = useState("");
  const [msg, setMsg] = useState<string | null>(null);

  async function loadDepts() {
    const q = agencyFilter === "ALL" ? "" : `?agency_id=${encodeURIComponent(agencyFilter)}`;
    const res = await apiRequest<{ departments: OrgDeptRow[] }>(`/api/org/departments${q}`);
    setDepts(res.departments);
  }

  useEffect(() => {
    void loadDepts().catch(() => {});
  }, [agencyFilter]);

  function openEdit(d: OrgDeptRow) {
    setEditing(d);
    setLeaderEmail(d.leader_email || "");
    setInstruction(d.instruction || "");
  }

  async function handleSaveDept(ev: React.FormEvent) {
    ev.preventDefault();
    if (!editing) return;
    try {
      await apiRequest(`/api/org/departments/${encodeURIComponent(editing.id)}`, {
        method: "PATCH",
        body: { leader_email: leaderEmail, instruction },
      });
      setMsg(`Đã cập nhật phòng ban ${editing.name}.`);
      setEditing(null);
      await loadDepts();
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Không thể cập nhật phòng ban.");
    }
  }

  return (
    <div className="mx-auto max-w-7xl space-y-5">
      <ModuleHeader.Root>
        <ModuleHeader.Content>
          <ModuleHeader.Eyebrow>Tài khoản & Phân quyền</ModuleHeader.Eyebrow>
          <ModuleHeader.Title>
            {isLeaderView ? "Lãnh đạo phụ trách phòng ban" : "Quản lý phòng ban"}
          </ModuleHeader.Title>
          <ModuleHeader.Description>
            Danh sách phòng ban thuộc các cơ quan ({depts.length} phòng ban)
          </ModuleHeader.Description>
        </ModuleHeader.Content>
        <ModuleHeader.Actions>
          <Button asChild variant="outline" size="sm" className="text-xs border-[#E5E7EB] bg-white">
            <Link to={isLeaderView ? "/admin/phong-ban" : "/admin/phong-ban/lanh-dao-phu-trach"}>
              {isLeaderView ? "Danh sách phòng ban" : "Lãnh đạo phụ trách"}
            </Link>
          </Button>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => void loadDepts()}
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
        <div className="flex items-center gap-3">
          <Select value={agencyFilter} onValueChange={setAgencyFilter}>
            <SelectTrigger aria-label="Lọc theo cơ quan" className="h-9 w-56 text-xs border-[#E5E7EB]">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="ALL" className="text-xs">Tất cả cơ quan</SelectItem>
              <SelectItem value="UBND" className="text-xs">Uỷ ban nhân dân</SelectItem>
              <SelectItem value="DU" className="text-xs">Đảng uỷ</SelectItem>
              <SelectItem value="UBMTTQ" className="text-xs">Uỷ ban Mặt trận Tổ quốc</SelectItem>
            </SelectContent>
          </Select>
        </div>

        <div className="overflow-x-auto rounded-lg border border-[#E5E7EB]">
          <table className="w-full text-left border-collapse text-xs">
            <thead className="bg-[#F9FAFB] border-b border-[#E5E7EB] text-[12px] font-semibold uppercase text-[#4B5563]">
              <tr>
                <th className="px-3.5 py-2.5 border-r border-[#E5E7EB]">MÃ</th>
                <th className="px-3.5 py-2.5 border-r border-[#E5E7EB]">TÊN PHÒNG BAN</th>
                <th className="px-3.5 py-2.5 border-r border-[#E5E7EB]">VIẾT TẮT</th>
                <th className="px-3.5 py-2.5 border-r border-[#E5E7EB]">CƠ QUAN</th>
                <th className="px-3.5 py-2.5 border-r border-[#E5E7EB]">LĨNH VỰC</th>
                <th className="px-3.5 py-2.5 border-r border-[#E5E7EB]">SỐ CÁN BỘ</th>
                <th className="px-3.5 py-2.5 border-r border-[#E5E7EB]">TRẠNG THÁI</th>
                <th className="px-3.5 py-2.5 text-right">THAO TÁC</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E5E7EB]">
              {depts.map((d) => (
                <tr key={d.id} className="hover:bg-[#F9FAFB]">
                  <td className="px-3.5 py-3 border-r border-[#E5E7EB] font-mono">{d.code}</td>
                  <td className="px-3.5 py-3 border-r border-[#E5E7EB]">
                    <p className="font-semibold text-[#111827] flex items-center gap-1.5">
                      <Network aria-hidden="true" className="h-3.5 w-3.5 text-[#004B8F]" />
                      {d.name}
                    </p>
                    {d.leader_email && (
                      <p className="text-[11px] text-[#004B8F]">Phụ trách: {d.leader_email}</p>
                    )}
                  </td>
                  <td className="px-3.5 py-3 border-r border-[#E5E7EB]">{d.short_code || d.id}</td>
                  <td className="px-3.5 py-3 border-r border-[#E5E7EB]">{d.agency_name}</td>
                  <td className="px-3.5 py-3 border-r border-[#E5E7EB]">
                    <div className="flex flex-wrap gap-1">
                      {(d.field_codes || []).map((fc) => (
                        <Badge key={fc} variant="outline" className="text-[10px] border-[#E5E7EB]">
                          {fc}
                        </Badge>
                      ))}
                    </div>
                  </td>
                  <td className="px-3.5 py-3 border-r border-[#E5E7EB] tabular-nums">{d.officer_count}</td>
                  <td className="px-3.5 py-3 border-r border-[#E5E7EB]">
                    <Badge className="bg-emerald-50 text-[#15803D] border border-emerald-200 text-[11px]">
                      {d.active ? "Hoạt động" : "Ngừng"}
                    </Badge>
                  </td>
                  <td className="px-3.5 py-3 text-right">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => openEdit(d)}
                      className="h-7 px-2.5 text-xs border-[#E5E7EB]"
                    >
                      Sửa
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Dialog open={Boolean(editing)} onOpenChange={(o) => !o && setEditing(null)}>
        <DialogContent className="sm:max-w-lg bg-white border-[#E5E7EB]">
          <DialogHeader>
            <DialogTitle className="text-base">
              Phân công Lãnh đạo phụ trách & Chỉ dẫn AI — {editing?.name}
            </DialogTitle>
          </DialogHeader>
          <form onSubmit={handleSaveDept} className="space-y-3 text-xs">
            <div className="space-y-1">
              <Label htmlFor="dept-leader-email">Email Lãnh đạo phụ trách</Label>
              <Input
                id="dept-leader-email"
                type="email"
                spellCheck={false}
                value={leaderEmail}
                onChange={(e) => setLeaderEmail(e.target.value)}
                placeholder="pct.ubnd@phuong.gov.vn"
              />
            </div>
            <div className="space-y-1">
              <Label htmlFor="dept-ai-instruction">Chỉ dẫn nghiệp vụ AI riêng của phòng</Label>
              <Textarea
                id="dept-ai-instruction"
                rows={4}
                value={instruction}
                onChange={(e) => setInstruction(e.target.value)}
              />
            </div>
            <div className="flex justify-end gap-2">
              <Button type="button" variant="outline" size="sm" onClick={() => setEditing(null)}>
                Hủy
              </Button>
              <Button type="submit" size="sm" className="bg-[#004B8F] hover:bg-[#003C73] text-white">
                Lưu thay đổi
              </Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
