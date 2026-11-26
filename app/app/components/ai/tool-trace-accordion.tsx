import { useState } from "react";
import { CheckCircle2, ChevronDown, ChevronRight, Terminal } from "lucide-react";
import type { AiToolStep } from "~/lib/ai-workspace-helpers";

export function ToolTraceAccordion({ steps }: { steps?: AiToolStep[] }) {
  const [open, setOpen] = useState(false);
  const [expandedIdx, setExpandedIdx] = useState<number | null>(null);

  if (!steps || steps.length === 0) return null;

  return (
    <div className="mb-3 rounded-xl border border-[#E5E7EB] bg-[#F9FAFB] overflow-hidden text-xs">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="flex min-h-11 w-full items-center justify-between gap-2 px-3.5 py-2 text-left font-medium text-[#4B5563] hover:bg-[#F3F4F6] transition-colors"
      >
        <span className="inline-flex items-center gap-2">
          <Terminal aria-hidden="true" className="h-3.5 w-3.5 text-[#004B8F]" />
          <span className="text-[#111827] font-semibold">
            Đã làm việc trên tệp · {steps.length} bước
          </span>
        </span>
        {open ? (
          <ChevronDown aria-hidden="true" className="h-4 w-4 text-[#6B7280]" />
        ) : (
          <ChevronRight aria-hidden="true" className="h-4 w-4 text-[#6B7280]" />
        )}
      </button>

      {open && (
        <div className="border-t border-[#E5E7EB] bg-white divide-y divide-[#E5E7EB]">
          {steps.map((st, idx) => {
            const detailOpen = expandedIdx === idx;
            const secLabel = `${Math.max(0.1, st.duration_ms / 1000).toFixed(1)} s`;
            return (
              <div key={idx} className="px-3.5 py-2.5 space-y-2">
                <button
                  type="button"
                  onClick={() => setExpandedIdx(detailOpen ? null : idx)}
                  className="flex w-full items-center justify-between gap-3 text-left"
                >
                  <span className="inline-flex items-center gap-2 min-w-0">
                    <CheckCircle2 aria-hidden="true" className="h-3.5 w-3.5 shrink-0 text-[#15803D]" />
                    <span className="font-medium text-[#111827] truncate">{st.step_title}</span>
                  </span>
                  <span className="shrink-0 font-mono text-[11px] text-[#15803D] tabular-nums">
                    Xong · {secLabel}
                  </span>
                </button>

                {detailOpen && (
                  <div className="rounded-lg border border-[#E5E7EB] bg-[#F9FAFB] p-2.5 space-y-2 font-mono text-[11px]">
                    <div>
                      <p className="font-semibold text-[#6B7280] uppercase">LỆNH</p>
                      <p className="mt-0.5 text-[#001E3A] break-all">{st.command_preview}</p>
                    </div>
                    <div>
                      <p className="font-semibold text-[#15803D] uppercase">
                        KẾT QUẢ · MÃ THOÁT {st.exit_code}
                      </p>
                      <p className="mt-0.5 text-[#111827] whitespace-pre-wrap break-words">
                        {st.output_summary}
                      </p>
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
