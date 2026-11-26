import { useState } from "react";
import { Maximize2, MapPin } from "lucide-react";
import type { CitizenFeedbackItem } from "~/lib/api";
import { Badge } from "~/components/ui/badge";
import { Button } from "~/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "~/components/ui/dialog";

const SEVERITY_COLORS: Record<
  CitizenFeedbackItem["severity"],
  { fill: string; label: string; badgeCls: string }
> = {
  khan: {
    fill: "#B91C1C",
    label: "Khẩn",
    badgeCls: "bg-red-100 text-[#B91C1C] border border-red-300",
  },
  cao: {
    fill: "#D97706",
    label: "Cao",
    badgeCls: "bg-amber-100 text-[#A16207] border border-amber-300",
  },
  trung_binh: {
    fill: "#004B8F",
    label: "Trung bình",
    badgeCls: "bg-[#EBF4FC] text-[#004B8F] border border-[#004B8F]/25",
  },
  thap: {
    fill: "#15803D",
    label: "Thấp",
    badgeCls: "bg-emerald-50 text-[#15803D] border border-emerald-200",
  },
};

const NEIGHBORHOOD_BLOCKS = [
  { id: "kp1", label: "KP 1", d: "M 6 10 L 42 10 L 40 46 L 8 44 Z", cx: 24, cy: 28 },
  { id: "kp2", label: "KP 2", d: "M 42 10 L 70 12 L 66 48 L 40 46 Z", cx: 54, cy: 30 },
  { id: "kp3", label: "KP 3", d: "M 70 12 L 94 14 L 92 46 L 66 48 Z", cx: 80, cy: 29 },
  { id: "kp4", label: "KP 4", d: "M 8 46 L 44 48 L 46 88 L 10 86 Z", cx: 26, cy: 68 },
  { id: "kp5", label: "KP 5", d: "M 44 48 L 74 50 L 76 88 L 46 88 Z", cx: 60, cy: 70 },
  { id: "kp6", label: "KP 6", d: "M 74 50 L 92 48 L 94 88 L 76 88 Z", cx: 84, cy: 68 },
] as const;

export function WardHotspotMap({
  hotspots,
  communeName,
}: {
  hotspots: CitizenFeedbackItem[];
  communeName: string;
}) {
  const [sevFilter, setSevFilter] = useState<"all" | CitizenFeedbackItem["severity"]>("all");
  const [selectedPin, setSelectedPin] = useState<CitizenFeedbackItem | null>(
    hotspots[0] ?? null,
  );
  const [fullscreen, setFullscreen] = useState(false);

  const visiblePins = hotspots.filter(
    (h) => sevFilter === "all" || h.severity === sevFilter,
  );

  function renderSvgCanvas(tall = false) {
    return (
      <svg
        viewBox="0 0 100 100"
        role="img"
        aria-label={`Bản đồ điểm nóng địa bàn ${communeName}`}
        className={`w-full rounded-xl border border-[#E5E7EB] bg-[#F0F6FC] ${
          tall ? "h-[60vh]" : "h-64"
        }`}
      >
        {NEIGHBORHOOD_BLOCKS.map((blk) => (
          <g key={blk.id}>
            <path
              d={blk.d}
              fill="#FFFFFF"
              stroke="#93C5FD"
              strokeWidth="0.7"
            />
            <text
              x={blk.cx}
              y={blk.cy}
              textAnchor="middle"
              fontSize="3.3"
              fontWeight="700"
              fill="#64748B"
            >
              {blk.label}
            </text>
          </g>
        ))}

        {/* Arterial Roads */}
        <line x1="6" y1="47" x2="94" y2="47" stroke="#CBD5E1" strokeWidth="1.6" />
        <line x1="42" y1="10" x2="45" y2="88" stroke="#CBD5E1" strokeWidth="1.4" />
        <line x1="69" y1="12" x2="75" y2="88" stroke="#E2E8F0" strokeWidth="1.1" />

        {visiblePins.map((pin) => {
          const meta = SEVERITY_COLORS[pin.severity] || SEVERITY_COLORS.trung_binh;
          const isSelected = selectedPin?.id === pin.id;
          return (
            <g
              key={pin.id}
              onClick={() => setSelectedPin(pin)}
              className="cursor-pointer"
            >
              {pin.severity === "khan" && (
                <circle
                  cx={pin.svg_x}
                  cy={pin.svg_y}
                  r="4.8"
                  fill={meta.fill}
                  opacity="0.22"
                />
              )}
              <circle
                cx={pin.svg_x}
                cy={pin.svg_y}
                r={isSelected ? "3.2" : "2.4"}
                fill={meta.fill}
                stroke="#FFFFFF"
                strokeWidth="0.8"
              />
            </g>
          );
        })}
      </svg>
    );
  }

  return (
    <div className="rounded-xl border border-[#E5E7EB] bg-white p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1.5">
          <MapPin aria-hidden="true" className="h-4 w-4 text-[#DA251D]" />
          <h3 className="text-xs font-bold uppercase tracking-wider text-[#111827]">
            Bản đồ điểm nóng địa bàn ({visiblePins.length})
          </h3>
        </div>
        <Button
          type="button"
          size="sm"
          variant="outline"
          onClick={() => setFullscreen(true)}
          className="h-7 text-[11px] border-[#E5E7EB]"
        >
          <Maximize2 aria-hidden="true" className="h-3 w-3 mr-1" />
          Mở toàn màn hình
        </Button>
      </div>

      <div className="flex flex-wrap gap-1.5" role="group" aria-label="Lọc mức độ điểm nóng">
        {(
          [
            ["all", "Tất cả"],
            ["khan", "Khẩn"],
            ["cao", "Cao"],
            ["trung_binh", "Trung bình"],
            ["thap", "Thấp"],
          ] as const
        ).map(([val, label]) => (
          <button
            key={val}
            type="button"
            onClick={() => setSevFilter(val)}
            className={`px-2.5 py-1 rounded-md text-[11px] font-semibold border ${
              sevFilter === val
                ? "bg-[#EBF4FC] text-[#004B8F] border-[#004B8F]/30"
                : "bg-[#F9FAFB] text-[#4B5563] border-[#E5E7EB]"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {renderSvgCanvas(false)}

      {selectedPin && (
        <div className="rounded-lg border border-[#E5E7EB] bg-[#F9FAFB] p-2.5 text-xs flex items-start justify-between gap-2">
          <div className="space-y-0.5 min-w-0">
            <p className="font-mono text-[11px] font-bold text-[#004B8F]">
              {selectedPin.code} · {selectedPin.neighborhood}
            </p>
            <p className="font-semibold text-[#111827] truncate">
              {selectedPin.title}
            </p>
          </div>
          <Badge className={`shrink-0 text-[10px] ${SEVERITY_COLORS[selectedPin.severity].badgeCls}`}>
            {SEVERITY_COLORS[selectedPin.severity].label}
          </Badge>
        </div>
      )}

      <Dialog open={fullscreen} onOpenChange={setFullscreen}>
        <DialogContent className="sm:max-w-4xl bg-white border-[#E5E7EB]">
          <DialogHeader>
            <DialogTitle className="text-base font-bold text-[#111827]">
              Bản đồ điều hành điểm nóng địa bàn {communeName}
            </DialogTitle>
          </DialogHeader>
          {renderSvgCanvas(true)}
        </DialogContent>
      </Dialog>
    </div>
  );
}
