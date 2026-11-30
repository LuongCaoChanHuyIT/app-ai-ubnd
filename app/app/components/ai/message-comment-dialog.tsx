import { useEffect, useState } from "react";
import { MessageSquareText, ThumbsDown, ThumbsUp } from "lucide-react";
import { Button } from "~/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "~/components/ui/dialog";
import { Textarea } from "~/components/ui/textarea";
import type { AiFeedbackEntry } from "~/lib/ai-workspace-helpers";
import { cn } from "~/lib/utils";

export const QA_COMMENT_TAGS = [
  "Không chính xác",
  "Thiếu thông tin",
  "Không đúng câu hỏi",
  "Trích dẫn/nguồn chưa đúng",
  "Số liệu sai",
  "Khó hiểu, dài dòng",
] as const;

export const DRAFT_COMMENT_TAGS = [
  "Sai thể thức",
  "Căn cứ chưa đúng",
  "Thiếu nội dung",
  "Số liệu sai",
  "Văn phong chưa phù hợp",
  "Không đúng yêu cầu",
] as const;

export function MessageCommentDialog({
  open,
  onOpenChange,
  initialRating,
  initialTags = [],
  initialNote = "",
  tags = QA_COMMENT_TAGS,
  onSubmit,
}: {
  open: boolean;
  onOpenChange: (next: boolean) => void;
  initialRating: "helpful" | "unhelpful" | null;
  initialTags?: string[];
  initialNote?: string;
  tags?: readonly string[];
  onSubmit: (rating: "helpful" | "unhelpful", selectedTags: string[], note: string) => void;
}) {
  const [rating, setRating] = useState<"helpful" | "unhelpful" | null>(initialRating);
  const [selectedTags, setSelectedTags] = useState<string[]>(initialTags);
  const [note, setNote] = useState(initialNote);

  useEffect(() => {
    if (open) {
      setRating(initialRating ?? "unhelpful");
      setSelectedTags(initialTags);
      setNote(initialNote);
    }
  }, [open, initialRating, initialNote, initialTags]);

  const trimmedNote = note.trim();
  const canSubmit = rating !== null && (selectedTags.length > 0 || trimmedNote.length > 0);

  function handleConfirm() {
    if (!canSubmit || !rating) return;
    onSubmit(rating, selectedTags, trimmedNote.slice(0, 1000));
    onOpenChange(false);
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-md bg-white border-[#E5E7EB]">
        <DialogHeader>
          <DialogTitle className="text-base font-bold text-[#111827]">
            Nhận xét câu trả lời
          </DialogTitle>
          <DialogDescription className="text-xs text-[#4B5563]">
            Góp ý của bạn giúp trợ lý trả lời và soạn thảo chính xác hơn.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          <div className="flex gap-2" role="radiogroup" aria-label="Đánh giá chung">
            <button
              type="button"
              role="radio"
              aria-checked={rating === "helpful"}
              onClick={() => setRating("helpful")}
              className={cn(
                "inline-flex flex-1 items-center justify-center gap-1.5 rounded-md border px-3 py-2 text-xs font-medium transition-colors",
                rating === "helpful"
                  ? "border-emerald-500 bg-emerald-50 text-emerald-700"
                  : "border-[#E5E7EB] text-[#4B5563] hover:bg-[#F3F4F6]",
              )}
            >
              <ThumbsUp aria-hidden="true" className="h-3.5 w-3.5" />
              Hữu ích
            </button>
            <button
              type="button"
              role="radio"
              aria-checked={rating === "unhelpful"}
              onClick={() => setRating("unhelpful")}
              className={cn(
                "inline-flex flex-1 items-center justify-center gap-1.5 rounded-md border px-3 py-2 text-xs font-medium transition-colors",
                rating === "unhelpful"
                  ? "border-red-500 bg-red-50 text-red-700"
                  : "border-[#E5E7EB] text-[#4B5563] hover:bg-[#F3F4F6]",
              )}
            >
              <ThumbsDown aria-hidden="true" className="h-3.5 w-3.5" />
              Chưa tốt
            </button>
          </div>

          {rating === "unhelpful" && (
            <div className="flex flex-wrap gap-1.5" aria-label="Vấn đề gặp phải">
              {tags.map((tag) => {
                const active = selectedTags.includes(tag);
                return (
                  <button
                    key={tag}
                    type="button"
                    aria-pressed={active}
                    onClick={() =>
                      setSelectedTags((prev) =>
                        prev.includes(tag) ? prev.filter((item) => item !== tag) : [...prev, tag],
                      )
                    }
                    className={cn(
                      "rounded-full border px-2.5 py-1 text-xs transition-colors",
                      active
                        ? "border-[#004B8F] bg-[#EBF4FC] text-[#004B8F] font-medium"
                        : "border-[#E5E7EB] text-[#4B5563] hover:bg-[#F3F4F6]",
                    )}
                  >
                    {tag}
                  </button>
                );
              })}
            </div>
          )}

          <Textarea
            value={note}
            onChange={(e) => setNote(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) {
                handleConfirm();
              }
            }}
            rows={4}
            maxLength={1000}
            aria-label="Nội dung nhận xét"
            placeholder={
              rating === "helpful"
                ? "Điểm nào hữu ích? (vd: đúng căn cứ, trình bày rõ)"
                : "Chưa tốt ở đâu, nên sửa thế nào?"
            }
            className="text-xs bg-white border-[#E5E7EB]"
          />

          <div className="flex justify-end gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => onOpenChange(false)}
            >
              Hủy
            </Button>
            <Button
              type="button"
              size="sm"
              disabled={!canSubmit}
              onClick={handleConfirm}
              className="bg-[#004B8F] text-white hover:bg-[#003C73]"
            >
              Gửi nhận xét
            </Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}

export function FeedbackSummaryBanner({ feedback }: { feedback?: AiFeedbackEntry[] }) {
  const latest = feedback?.[0];
  if (!latest) return null;
  const isDown = latest.rating === "unhelpful";
  const isUp = latest.rating === "helpful";
  const ratingLabel = isUp ? "Hữu ích" : isDown ? "Chưa tốt" : null;
  const details = [...(latest.tags || []), latest.comment?.trim() || ""]
    .filter(Boolean)
    .join(" — ");

  return (
    <div
      data-feedback={latest.rating}
      className={cn(
        "mt-2 flex items-start gap-2 rounded-md border px-2.5 py-2 text-xs",
        isDown
          ? "border-red-200 bg-red-50 text-red-900"
          : isUp
            ? "border-emerald-200 bg-emerald-50 text-emerald-900"
            : "border-[#E5E7EB] bg-[#F9FAFB] text-[#4B5563]",
      )}
    >
      {isDown ? (
        <ThumbsDown aria-hidden="true" className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#B91C1C]" />
      ) : isUp ? (
        <ThumbsUp aria-hidden="true" className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#15803D]" />
      ) : (
        <MessageSquareText aria-hidden="true" className="mt-0.5 h-3.5 w-3.5 shrink-0" />
      )}
      <span className="min-w-0">
        <span className="font-semibold">
          Cán bộ đánh giá{ratingLabel ? `: ${ratingLabel}` : ""}
          {details ? " — " : ""}
        </span>
        {details && <span className="whitespace-pre-wrap break-words">{details}</span>}
      </span>
    </div>
  );
}
