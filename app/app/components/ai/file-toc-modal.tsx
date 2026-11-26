import { AlertTriangle, FileSpreadsheet, ListTree } from "lucide-react";
import type { AiFileEntry } from "~/lib/ai-workspace-helpers";
import { Badge } from "~/components/ui/badge";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "~/components/ui/dialog";

export function FileTocModal({
  open,
  onOpenChange,
  file,
}: {
  open: boolean;
  onOpenChange: (next: boolean) => void;
  file: AiFileEntry | null;
}) {
  if (!file) return null;
  const profile = file.doc_profile || {};
  const segments = file.toc_segments || [];
  const warnings = file.warnings || [];
  const code = file.source_code || file.file_code;

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-2xl max-h-[85vh] overflow-y-auto bg-white border-[#E5E7EB]">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2 text-base font-bold text-[#111827]">
            <FileSpreadsheet aria-hidden="true" className="h-4 w-4 text-[#004B8F]" />
            <span className="truncate">{file.filename}</span>
            <Badge className="bg-[#EBF4FC] text-[#004B8F] border border-[#004B8F]/25 font-mono text-[11px]">
              {code}
            </Badge>
          </DialogTitle>
        </DialogHeader>

        {warnings.length > 0 && (
          <div className="rounded-lg border border-amber-300 bg-amber-50 p-3 space-y-1 text-xs text-amber-950">
            {warnings.map((w, idx) => (
              <p key={idx} className="flex items-start gap-1.5 font-medium">
                <AlertTriangle aria-hidden="true" className="h-3.5 w-3.5 shrink-0 mt-0.5 text-[#A16207]" />
                <span>{w}</span>
              </p>
            ))}
          </div>
        )}

        <div className="space-y-4 text-xs">
          <section className="space-y-2 rounded-xl border border-[#E5E7EB] bg-[#F9FAFB] p-3.5">
            <h3 className="text-[11px] font-bold uppercase tracking-wider text-[#4B5563]">
              HỒ SƠ TÀI LIỆU
            </h3>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              <div>
                <span className="text-[#6B7280]">Loại tài liệu: </span>
                <span className="font-semibold text-[#111827]">{profile.doc_type || "Tài liệu hành chính"}</span>
              </div>
              <div>
                <span className="text-[#6B7280]">Số ký hiệu: </span>
                <span className="font-semibold font-mono text-[#111827]">{profile.doc_number || "Chưa ghi số hiệu"}</span>
              </div>
              <div>
                <span className="text-[#6B7280]">Cơ quan: </span>
                <span className="font-semibold text-[#111827]">{profile.issuer || "UBND Phường, Xã"}</span>
              </div>
              <div>
                <span className="text-[#6B7280]">Ngày ban hành: </span>
                <span className="font-semibold tabular-nums text-[#111827]">{profile.issued_date || "Chưa xác định"}</span>
              </div>
            </div>
            {profile.summary && (
              <p className="pt-1 text-[#4B5563] leading-relaxed">
                <span className="font-semibold text-[#111827]">Trích yếu: </span>
                {profile.summary}
              </p>
            )}
            {profile.entities && profile.entities.length > 0 && (
              <div className="flex flex-wrap gap-1 pt-1">
                {profile.entities.map((ent) => (
                  <Badge key={ent} variant="outline" className="text-[10px] bg-white border-[#E5E7EB]">
                    {ent}
                  </Badge>
                ))}
              </div>
            )}
          </section>

          <section className="space-y-2">
            <h3 className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-[#4B5563]">
              <ListTree aria-hidden="true" className="h-3.5 w-3.5 text-[#004B8F]" />
              MỤC LỤC ({segments.length})
            </h3>
            <div className="divide-y divide-[#E5E7EB] rounded-xl border border-[#E5E7EB] bg-white">
              {segments.map((seg, idx) => (
                <div key={seg.id || idx} className="flex items-center justify-between gap-3 px-3.5 py-2.5">
                  <div className="min-w-0 flex items-center gap-2">
                    <span className="font-mono text-[11px] text-[#6B7280] tabular-nums">
                      #{idx + 1}
                    </span>
                    <span className="font-medium text-[#111827] truncate">{seg.title}</span>
                    {seg.is_hidden_sheet && (
                      <Badge className="bg-amber-100 text-[#A16207] border border-amber-300 text-[10px]">
                        Sheet ẩn
                      </Badge>
                    )}
                  </div>
                  <span className="shrink-0 font-mono text-[11px] text-[#6B7280] tabular-nums">
                    {seg.row_count ? `${seg.row_count} dòng · ` : ""}
                    {seg.char_count.toLocaleString("vi-VN")} ký tự
                  </span>
                </div>
              ))}
            </div>
          </section>
        </div>
      </DialogContent>
    </Dialog>
  );
}
