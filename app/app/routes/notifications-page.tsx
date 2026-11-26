import { useEffect, useState } from "react";
import { Link } from "react-router";
import { Bell, CheckCheck } from "lucide-react";
import { apiRequest, type NotificationItem } from "~/lib/api";
import { ModuleHeader } from "~/components/workspace/module-surface";
import { Badge } from "~/components/ui/badge";
import { Button } from "~/components/ui/button";
import { Card } from "~/components/ui/card";
import { cn } from "~/lib/utils";

export default function NotificationsPageRoute() {
  const [items, setItems] = useState<NotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);

  async function loadNotifications() {
    const res = await apiRequest<{
      notifications: NotificationItem[];
      unread_count: number;
    }>("/api/me/notifications");
    setItems(res.notifications);
    setUnreadCount(res.unread_count);
  }

  useEffect(() => {
    void loadNotifications().catch(() => {});
  }, []);

  async function handleReadOne(id: number) {
    await apiRequest(`/api/me/notifications/${id}/read`, { method: "POST" });
    await loadNotifications();
  }

  async function handleReadAll() {
    await apiRequest("/api/me/notifications/read-all", { method: "POST" });
    await loadNotifications();
  }

  return (
    <div className="mx-auto max-w-4xl space-y-5">
      <ModuleHeader.Root>
        <ModuleHeader.Content>
          <ModuleHeader.Eyebrow>Điều phối công việc</ModuleHeader.Eyebrow>
          <ModuleHeader.Title>Thông báo</ModuleHeader.Title>
          <ModuleHeader.Description>
            Theo dõi thông báo giao việc mới, hồ sơ trình duyệt và cảnh báo hạn xử lý ({unreadCount} chưa đọc).
          </ModuleHeader.Description>
        </ModuleHeader.Content>
        <ModuleHeader.Actions>
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={unreadCount === 0}
            onClick={() => void handleReadAll()}
            className="gap-1.5 text-xs border-[#E5E7EB] bg-white"
          >
            <CheckCheck aria-hidden="true" className="h-3.5 w-3.5" />
            Đánh dấu đã đọc tất cả
          </Button>
        </ModuleHeader.Actions>
      </ModuleHeader.Root>

      <Card className="border-[#E5E7EB] bg-white rounded-xl divide-y divide-[#E5E7EB]">
        {items.length === 0 ? (
          <div className="py-12 text-center space-y-2">
            <Bell aria-hidden="true" className="mx-auto h-8 w-8 text-[#6B7280]" />
            <p className="text-sm font-medium text-[#4B5563]">Chưa có thông báo nào</p>
          </div>
        ) : (
          items.map((n) => (
            <div
              key={n.id}
              className={cn(
                "flex items-start justify-between gap-4 p-4",
                !n.is_read && "bg-[#EBF4FC]/45",
              )}
            >
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <Link
                    to={n.link_href || "/van-ban/cong-viec"}
                    className="text-sm font-semibold text-[#111827] hover:text-[#004B8F]"
                  >
                    {n.title}
                  </Link>
                  {!n.is_read && (
                    <Badge className="bg-[#004B8F] text-white text-[10px] px-1.5 py-0">
                      Mới
                    </Badge>
                  )}
                </div>
                {n.body && <p className="text-xs text-[#4B5563]">{n.body}</p>}
                <p className="text-[11px] font-mono tabular-nums text-[#6B7280]">
                  {n.created_at.slice(0, 16).replace("T", " ")}
                </p>
              </div>
              {!n.is_read && (
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => void handleReadOne(n.id)}
                  className="h-7 px-2.5 text-xs border-[#E5E7EB]"
                >
                  Đã đọc
                </Button>
              )}
            </div>
          ))
        )}
      </Card>
    </div>
  );
}
