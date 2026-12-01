import { useEffect, useRef, useState } from "react";
import {
  Check,
  Download,
  FileText,
  Maximize2,
  Minimize2,
  Pencil,
  X,
} from "lucide-react";
import { apiRequest, resolveClientApiBase } from "~/lib/api";
import {
  getActiveActorEmail,
  getActiveAuthToken,
  getActiveTenantSlug,
} from "~/lib/session";
import type { ChatArtifactMeta } from "~/lib/ai-workspace-helpers";

interface ChatArtifactPanelProps {
  artifact: ChatArtifactMeta;
  isStreaming?: boolean;
  expanded: boolean;
  onExpandedChange: (next: boolean) => void;
  onSaved: (updated: ChatArtifactMeta) => void;
  onClose: () => void;
}

const A4_WIDTH_PX = 794;

export function ChatArtifactPanel({
  artifact,
  isStreaming = false,
  expanded,
  onExpandedChange,
  onSaved,
  onClose,
}: ChatArtifactPanelProps) {
  const viewportRef = useRef<HTMLDivElement | null>(null);
  const paperRef = useRef<HTMLDivElement | null>(null);
  const [scale, setScale] = useState(0.62);
  const [paperHeight, setPaperHeight] = useState(1123);
  const [editing, setEditing] = useState(false);
  const [draftTitle, setDraftTitle] = useState(artifact.title);
  const [draftContent, setDraftContent] = useState(artifact.content);
  const [saving, setSaving] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");

  useEffect(() => {
    setDraftTitle(artifact.title);
    setDraftContent(artifact.content);
    setEditing(false);
    setErrorMsg("");
  }, [artifact.artifact_id, artifact.version_no, artifact.title, artifact.content]);

  useEffect(() => {
    const el = viewportRef.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const updateScale = () => {
      const w = el.clientWidth;
      if (w > 0) {
        const computed = Math.max(0.25, Math.min(1, (w - 32) / A4_WIDTH_PX));
        setScale(Number(computed.toFixed(3)));
      }
    };
    updateScale();
    const observer = new ResizeObserver(updateScale);
    observer.observe(el);
    return () => observer.disconnect();
  }, [expanded, editing]);

  useEffect(() => {
    const paperEl = paperRef.current;
    if (!paperEl || typeof ResizeObserver === "undefined") return;
    const syncHeight = () => {
      if (paperEl.offsetHeight > 0) {
        setPaperHeight(paperEl.offsetHeight);
      }
    };
    syncHeight();
    const obs = new ResizeObserver(syncHeight);
    obs.observe(paperEl);
    return () => obs.disconnect();
  }, [artifact.html_preview, editing]);

  async function handleSave() {
    if (!draftContent.trim()) {
      setErrorMsg("Nội dung văn bản không được để trống.");
      return;
    }
    setSaving(true);
    setErrorMsg("");
    try {
      const data = await apiRequest<{ artifact: ChatArtifactMeta }>(
        `/api/ai/artifacts/${encodeURIComponent(artifact.artifact_id)}`,
        {
          method: "PATCH",
          body: {
            title: draftTitle.trim() || artifact.title,
            content: draftContent,
          },
        },
      );
      if (data.artifact) {
        onSaved(data.artifact);
      }
      setEditing(false);
    } catch (e: unknown) {
      setErrorMsg(e instanceof Error ? e.message : "Lỗi lưu bản thảo.");
    } finally {
      setSaving(false);
    }
  }

  async function handleDownloadDocx() {
    setDownloading(true);
    setErrorMsg("");
    try {
      const baseUrl = resolveClientApiBase().replace(/\/+$/, "");
      const headers: Record<string, string> = {
        "X-Actor-Email": getActiveActorEmail(),
        "X-Tenant-Slug": getActiveTenantSlug(),
      };
      const tok = getActiveAuthToken();
      if (tok) {
        headers.Authorization = `Bearer ${tok}`;
      }
      const res = await fetch(
        `${baseUrl}/api/ai/artifacts/${encodeURIComponent(artifact.artifact_id)}/docx`,
        { method: "GET", headers },
      );
      if (!res.ok) {
        throw new Error("Không tải được tệp DOCX.");
      }
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      const safeName = (artifact.title || "du-thao-van-ban")
        .replace(/[^\p{L}\p{N}_-]+/gu, "-")
        .replace(/^-+|-+$/g, "")
        .slice(0, 80);
      a.download = `${safeName || "du-thao-van-ban"}.docx`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (e: unknown) {
      setErrorMsg(e instanceof Error ? e.message : "Không tải được tệp DOCX.");
    } finally {
      setDownloading(false);
    }
  }

  return (
    <aside
      aria-label="Khung bản thảo văn bản hành chính"
      className="flex h-full flex-col border-l border-slate-200 bg-slate-100/90"
    >
      <header className="flex items-center justify-between gap-2 border-b border-slate-200 bg-white px-3.5 py-2.5">
        <div className="flex min-w-0 items-center gap-2">
          <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-blue-50 text-blue-700">
            <FileText aria-hidden="true" className="h-4 w-4" />
          </span>
          <div className="min-w-0">
            <div className="flex items-center gap-1.5">
              <p className="truncate text-xs font-semibold text-slate-900" title={artifact.title}>
                {artifact.title}
              </p>
              <span className="shrink-0 rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium text-slate-600 tabular-nums">
                v{artifact.version_no}
              </span>
            </div>
            <p className="text-[11px] text-slate-500">
              {isStreaming ? "Đang dựng thể thức NĐ 30/2020/NĐ-CP…" : `${artifact.doc_type} · Khổ A4 (794px)`}
            </p>
          </div>
        </div>

        <div className="flex shrink-0 items-center gap-1">
          {editing ? (
            <>
              <button
                type="button"
                onClick={() => {
                  setDraftTitle(artifact.title);
                  setDraftContent(artifact.content);
                  setEditing(false);
                  setErrorMsg("");
                }}
                disabled={saving}
                className="rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-50"
              >
                Huỷ
              </button>
              <button
                type="button"
                onClick={handleSave}
                disabled={saving}
                className="inline-flex items-center gap-1 rounded-md bg-blue-700 px-2.5 py-1 text-xs font-semibold text-white transition-colors hover:bg-blue-800 disabled:opacity-60"
              >
                <Check aria-hidden="true" className="h-3.5 w-3.5" />
                {saving ? "Đang lưu…" : "Lưu"}
              </button>
            </>
          ) : (
            <>
              <button
                type="button"
                onClick={() => setEditing(true)}
                disabled={isStreaming}
                className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-50 disabled:opacity-50"
              >
                <Pencil aria-hidden="true" className="h-3.5 w-3.5" />
                Sửa
              </button>
              <button
                type="button"
                onClick={handleDownloadDocx}
                disabled={downloading || isStreaming}
                className="inline-flex items-center gap-1 rounded-md bg-blue-700 px-2.5 py-1 text-xs font-semibold text-white transition-colors hover:bg-blue-800 disabled:opacity-50"
              >
                <Download aria-hidden="true" className="h-3.5 w-3.5" />
                {downloading ? "Đang xuất…" : "Tải DOCX"}
              </button>
            </>
          )}

          <button
            type="button"
            onClick={() => onExpandedChange(!expanded)}
            aria-label={expanded ? "Thu gọn khung văn bản" : "Mở rộng khung văn bản"}
            title={expanded ? "Thu gọn khung văn bản" : "Mở rộng khung văn bản"}
            className="rounded-md p-1.5 text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-800"
          >
            {expanded ? (
              <Minimize2 aria-hidden="true" className="h-4 w-4" />
            ) : (
              <Maximize2 aria-hidden="true" className="h-4 w-4" />
            )}
          </button>
          <button
            type="button"
            onClick={onClose}
            aria-label="Đóng bản thảo"
            title="Đóng bản thảo"
            className="rounded-md p-1.5 text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-800"
          >
            <X aria-hidden="true" className="h-4 w-4" />
          </button>
        </div>
      </header>

      {errorMsg && (
        <div className="border-b border-red-200 bg-red-50 px-3.5 py-2 text-xs text-red-700">
          {errorMsg}
        </div>
      )}

      <div ref={viewportRef} className="flex-1 overflow-y-auto p-4">
        {editing ? (
          <div className="mx-auto flex h-full max-w-3xl flex-col gap-2.5">
            <label className="block text-xs font-medium text-slate-700">
              Tiêu đề bản thảo
              <input
                type="text"
                value={draftTitle}
                onChange={(e) => setDraftTitle(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-900 focus:border-blue-600 focus:outline-none"
              />
            </label>
            <label className="flex flex-1 flex-col text-xs font-medium text-slate-700">
              Nội dung văn bản (chuẩn Nghị định 30/2020/NĐ-CP)
              <textarea
                value={draftContent}
                onChange={(e) => setDraftContent(e.target.value)}
                className="mt-1 min-h-[460px] flex-1 resize-none rounded-md border border-slate-300 bg-white p-4 font-serif text-[14px] leading-relaxed text-slate-900 focus:border-blue-600 focus:outline-none"
              />
            </label>
          </div>
        ) : (
          <div className="flex justify-center">
            <div
              style={{
                width: `${Math.round(A4_WIDTH_PX * scale)}px`,
                height: `${Math.ceil(paperHeight * scale)}px`,
              }}
              className="relative overflow-hidden"
            >
              <div
                ref={paperRef}
                style={{
                  width: `${A4_WIDTH_PX}px`,
                  transform: `scale(${scale})`,
                  transformOrigin: "top left",
                  fontFamily: '"Times New Roman", Times, serif',
                }}
                className="min-h-[1123px] rounded-sm border border-slate-300 bg-white px-[57px] py-[75px] text-slate-950 shadow-sm"
                dangerouslySetInnerHTML={{ __html: artifact.html_preview }}
              />
            </div>
          </div>
        )}
      </div>

      {artifact.sources && artifact.sources.length > 0 && (
        <footer className="flex flex-wrap items-center gap-1.5 border-t border-slate-200 bg-white px-3.5 py-2 text-[11px] text-slate-600">
          <span className="font-medium text-slate-700">Nguồn đối chiếu:</span>
          {artifact.sources.map((src) => (
            <span
              key={`${src.label}-${src.filename}`}
              className="rounded border border-slate-200 bg-slate-50 px-2 py-0.5 text-slate-700"
            >
              [{src.label}] {src.filename}
            </span>
          ))}
        </footer>
      )}
    </aside>
  );
}
