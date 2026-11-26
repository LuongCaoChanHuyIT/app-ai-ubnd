import { useEffect, useState, ViewTransition } from "react";
import { Link, useOutletContext } from "react-router";
import { ArrowLeft, CheckCircle2, Plus } from "lucide-react";
import {
  apiRequest,
  type CitizenFeedbackItem,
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
  return [{ title: "Phản ánh hiện trường | Workspace - Trợ lý cơ sở" }];
}

export default function ExecFeedbacksPage() {
  const ctx = useOutletContext<WorkspaceOutletContext>();
  const [items, setItems] = useState<CitizenFeedbackItem[]>([]);
  const [createOpen, setCreateOpen] = useState(false);
  const [title, setTitle] = useState("");
  const [neighborhood, setNeighborhood] = useState("Khu phố 1");
  const [severity, setSeverity] =
    useState<CitizenFeedbackItem["severity"]>("cao");
  const [errorMsg, setErrorMsg] = useState("");

  async function loadAll() {
    try {
      const res = await apiRequest<{ feedbacks: CitizenFeedbackItem[] }>(
        "/api/dieu-hanh/phan-anh",
      );
      setItems(res.feedbacks || []);
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Không thể tải danh sách phản ánh.",
      );
    }
  }

  useEffect(() => {
    void loadAll();
  }, [ctx.currentUser?.email, ctx.activeTenantSlug]);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    if (!title.trim()) return;
    try {
      await apiRequest("/api/dieu-hanh/phan-anh", {
        method: "POST",
        body: { title: title.trim(), neighborhood, severity },
      });
      setTitle("");
      setCreateOpen(false);
      await loadAll();
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Không thể ghi nhận phản ánh.",
      );
    }
  }

  async function markResolved(id: number) {
    await apiRequest(`/api/dieu-hanh/phan-anh/${id}`, {
      method: "PATCH",
      body: { status: "da_xu_ly", satisfaction_score: 97 },
    });
    await loadAll();
  }

  return (
    <ViewTransition>
      <div className="space-y-5">
        <ModuleHeader.Root>
          <ModuleHeader.Content>
            <ModuleHeader.Eyebrow>
              ĐIỀU HÀNH · TIẾP NHẬN & XỬ LÝ PHẢN ÁNH HIỆN TRƯỜNG
            </ModuleHeader.Eyebrow>
            <ModuleHeader.Title>Phản ánh dân sinh ({items.length})</ModuleHeader.Title>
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
              <Plus aria-hidden="true" className="h-4 w-4 mr-1" />
              Ghi nhận phản ánh
            </Button>
          </ModuleHeader.Actions>
        </ModuleHeader.Root>

        {errorMsg && (
          <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-[#B91C1C]">
            {errorMsg}
          </div>
        )}

        <div className="divide-y divide-[#E5E7EB] rounded-xl border border-[#E5E7EB] bg-white">
          {items.map((fb) => (
            <div
              key={fb.id}
              className="p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs"
            >
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <span className="font-mono font-bold text-[#004B8F]">
                    {fb.code}
                  </span>
                  <Badge variant="outline">{fb.neighborhood}</Badge>
                  <Badge variant="outline">{fb.severity.toUpperCase()}</Badge>
                </div>
                <p className="text-sm font-semibold text-[#111827]">{fb.title}</p>
              </div>
              {fb.status !== "da_xu_ly" ? (
                <Button
                  type="button"
                  size="sm"
                  onClick={() => void markResolved(fb.id)}
                  className="bg-[#15803D] text-white text-xs"
                >
                  <CheckCircle2 aria-hidden="true" className="h-3.5 w-3.5 mr-1" />
                  Đánh dấu đã xử lý
                </Button>
              ) : (
                <Badge className="bg-emerald-50 text-[#15803D] border border-emerald-200">
                  Đã xử lý
                </Badge>
              )}
            </div>
          ))}
        </div>

        <Dialog open={createOpen} onOpenChange={setCreateOpen}>
          <DialogContent className="sm:max-w-md bg-white border-[#E5E7EB]">
            <DialogHeader>
              <DialogTitle className="text-base font-bold">
                Ghi nhận phản ánh hiện trường mới
              </DialogTitle>
            </DialogHeader>
            <form onSubmit={(e) => void handleCreate(e)} className="space-y-3 text-xs">
              <div className="space-y-1">
                <label htmlFor="fb-title-inp" className="font-semibold">
                  Nội dung phản ánh
                </label>
                <Input
                  id="fb-title-inp"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  required
                />
              </div>
              <div className="grid grid-cols-2 gap-2.5">
                <div className="space-y-1">
                  <label htmlFor="fb-kp-inp" className="font-semibold">
                    Địa bàn khu phố
                  </label>
                  <Input
                    id="fb-kp-inp"
                    value={neighborhood}
                    onChange={(e) => setNeighborhood(e.target.value)}
                  />
                </div>
                <div className="space-y-1">
                  <label htmlFor="fb-sev-sel" className="font-semibold">
                    Mức độ
                  </label>
                  <select
                    id="fb-sev-sel"
                    value={severity}
                    onChange={(e) =>
                      setSeverity(
                        e.target.value as CitizenFeedbackItem["severity"],
                      )
                    }
                    className="h-9 w-full rounded-md border border-[#E5E7EB] bg-white px-2.5"
                  >
                    <option value="khan">Khẩn</option>
                    <option value="cao">Cao</option>
                    <option value="trung_binh">Trung bình</option>
                    <option value="thap">Thấp</option>
                  </select>
                </div>
              </div>
              <DialogFooter>
                <Button type="submit" className="bg-[#004B8F] text-white">
                  Lưu phản ánh
                </Button>
              </DialogFooter>
            </form>
          </DialogContent>
        </Dialog>
      </div>
    </ViewTransition>
  );
}
