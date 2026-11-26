import { useEffect, useState, ViewTransition } from "react";
import { Link, useOutletContext } from "react-router";
import { ArrowLeft, CalendarPlus } from "lucide-react";
import {
  apiRequest,
  type WardMeetingItem,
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

export function meta() {
  return [{ title: "Lịch họp công tác | Workspace - Trợ lý cơ sở" }];
}

export default function ExecMeetingsPage() {
  const ctx = useOutletContext<WorkspaceOutletContext>();
  const [meetings, setMeetings] = useState<WardMeetingItem[]>([]);
  const [createOpen, setCreateOpen] = useState(false);
  const [title, setTitle] = useState("");
  const [hostName, setHostName] = useState("Chủ tịch UBND Phường");
  const [roomName, setRoomName] = useState("Phòng họp A");
  const [startsAt, setStartsAt] = useState("2026-12-01T08:30");

  async function loadMeetings() {
    const res = await apiRequest<{ meetings: WardMeetingItem[] }>(
      "/api/dieu-hanh/lich-hop",
    );
    setMeetings(res.meetings || []);
  }

  useEffect(() => {
    void loadMeetings();
  }, [ctx.currentUser?.email, ctx.activeTenantSlug]);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    if (!title.trim()) return;
    await apiRequest("/api/dieu-hanh/lich-hop", {
      method: "POST",
      body: { title: title.trim(), host_name: hostName, room_name: roomName, starts_at: startsAt },
    });
    setTitle("");
    setCreateOpen(false);
    await loadMeetings();
  }

  return (
    <ViewTransition>
      <div className="space-y-5">
        <ModuleHeader.Root>
          <ModuleHeader.Content>
            <ModuleHeader.Eyebrow>
              ĐIỀU HÀNH · LỊCH CÔNG TÁC & HỘI HỌP ĐỊA PHƯƠNG
            </ModuleHeader.Eyebrow>
            <ModuleHeader.Title>Lịch họp ({meetings.length})</ModuleHeader.Title>
          </ModuleHeader.Content>
          <ModuleHeader.Actions>
            <Link
              to="/dieu-hanh"
              className="inline-flex items-center gap-1 rounded-lg border border-[#E5E7EB] bg-white px-3 py-2 text-xs font-semibold"
            >
              <ArrowLeft aria-hidden="true" className="h-4 w-4" />
              Trung tâm điều hành
            </Link>
            <Button
              type="button"
              onClick={() => setCreateOpen(true)}
              className="bg-[#004B8F] text-white text-xs font-semibold"
            >
              <CalendarPlus aria-hidden="true" className="h-4 w-4 mr-1" />
              Thêm lịch họp
            </Button>
          </ModuleHeader.Actions>
        </ModuleHeader.Root>

        <div className="divide-y divide-[#E5E7EB] rounded-xl border border-[#E5E7EB] bg-white">
          {meetings.map((m) => (
            <div key={m.id} className="p-4 flex items-center justify-between gap-3 text-xs">
              <div className="space-y-1">
                <p className="text-sm font-bold text-[#111827]">{m.title}</p>
                <p className="text-[#4B5563]">
                  Chủ trì: {m.host_name} · Địa điểm: {m.room_name}
                </p>
              </div>
              <Badge variant="outline" className="font-mono tabular-nums">
                {m.starts_at.replace("T", " ").slice(0, 16)}
              </Badge>
            </div>
          ))}
        </div>

        <Dialog open={createOpen} onOpenChange={setCreateOpen}>
          <DialogContent className="sm:max-w-md bg-white border-[#E5E7EB]">
            <DialogHeader>
              <DialogTitle className="text-base font-bold">
                Đăng ký phiên họp mới
              </DialogTitle>
            </DialogHeader>
            <form onSubmit={(e) => void handleCreate(e)} className="space-y-3 text-xs">
              <div className="space-y-1">
                <label htmlFor="mt-title-inp" className="font-semibold">
                  Chủ đề phiên họp
                </label>
                <Input
                  id="mt-title-inp"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  required
                />
              </div>
              <div className="grid grid-cols-2 gap-2.5">
                <div className="space-y-1">
                  <label htmlFor="mt-host-inp" className="font-semibold">
                    Người chủ trì
                  </label>
                  <Input
                    id="mt-host-inp"
                    value={hostName}
                    onChange={(e) => setHostName(e.target.value)}
                  />
                </div>
                <div className="space-y-1">
                  <label htmlFor="mt-room-inp" className="font-semibold">
                    Phòng họp
                  </label>
                  <Input
                    id="mt-room-inp"
                    value={roomName}
                    onChange={(e) => setRoomName(e.target.value)}
                  />
                </div>
              </div>
              <div className="space-y-1">
                <label htmlFor="mt-time-inp" className="font-semibold">
                  Thời gian bắt đầu
                </label>
                <Input
                  id="mt-time-inp"
                  type="datetime-local"
                  value={startsAt}
                  onChange={(e) => setStartsAt(e.target.value)}
                  required
                />
              </div>
              <DialogFooter>
                <Button type="submit" className="bg-[#004B8F] text-white">
                  Lưu lịch họp
                </Button>
              </DialogFooter>
            </form>
          </DialogContent>
        </Dialog>
      </div>
    </ViewTransition>
  );
}
