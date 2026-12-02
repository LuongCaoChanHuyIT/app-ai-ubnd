export interface AiToolStep {
  step_title: string;
  command_preview: string;
  output_summary: string;
  exit_code: number;
  duration_ms: number;
}

export interface AiDocProfile {
  doc_type?: string;
  doc_number?: string;
  issuer?: string;
  issued_date?: string;
  summary?: string;
  entities?: string[];
}

export interface AiTocSegment {
  id: string;
  title: string;
  char_count: number;
  row_count?: number;
  is_hidden_sheet?: boolean;
}

export interface AiFileAttentionWarning {
  short: string;
  full: string;
}

export interface AiFileEntry {
  id: number;
  file_code: string;
  source_code?: string;
  filename: string;
  mime_type?: string;
  size_bytes: number;
  security_level?: string;
  hold_status?: "held" | "ready";
  char_count?: number;
  attention_warning?: AiFileAttentionWarning | null;
  status?: string;
  segment_count: number;
  table_count?: number;
  doc_profile: AiDocProfile;
  toc_segments: AiTocSegment[];
  warnings: string[];
  created_at?: string;
}

export interface ChatArtifactMeta {
  artifact_id: string;
  doc_type: string;
  title: string;
  content: string;
  html_preview: string;
  sources?: Array<{ label: string; filename: string }>;
  version_no: number;
  updated_at?: string;
}

export interface WorkRefItem {
  incoming_doc_id: number | null;
  task_id: number | null;
  code: string;
  title: string;
  due_date: string;
  status_label: string;
}

export interface AiFeedbackEntry {
  rating: string;
  tags?: string[];
  comment: string;
  created_at: string;
}

export interface AiMessageEntry {
  id: number;
  role: "user" | "assistant";
  content: string;
  mode?: string;
  model_used?: string;
  reasoning_text?: string;
  reasoning_ms?: number;
  citations?: Array<{
    id?: number | null;
    doc_number?: string;
    title?: string;
    source_code?: string;
    filename?: string;
  }>;
  tool_steps?: AiToolStep[];
  artifacts?: ChatArtifactMeta[];
  work_refs?: WorkRefItem[];
  attachment_ids?: number[];
  feedback?: AiFeedbackEntry[];
  created_at: string;
}

export interface AiConversationMeta {
  public_id: string;
  title: string;
  mode?: string;
  is_sensitive?: boolean;
  created_at?: string;
  updated_at: string;
}

export interface LiveTaskCard {
  key: string;
  title: string;
  description: string;
  count: number;
  urgent?: boolean;
  href: string;
  prompt: string;
}

export interface CalcNoteBlock {
  title: string | null;
  text: string;
}

export type InlineCitationPart =
  | { type: "text"; value: string }
  | { type: "citation"; code: string; raw: string };

const DOC_CIT_RE = /`?\[doc:([^\]]+)\]`?/g;

export function splitInlineDocCitations(text: string): InlineCitationPart[] {
  const parts: InlineCitationPart[] = [];
  let lastIdx = 0;
  for (const match of text.matchAll(DOC_CIT_RE)) {
    const idx = match.index ?? 0;
    if (idx > lastIdx) {
      parts.push({ type: "text", value: text.slice(lastIdx, idx) });
    }
    parts.push({
      type: "citation",
      code: match[1].trim(),
      raw: match[0],
    });
    lastIdx = idx + match[0].length;
  }
  if (lastIdx < text.length) {
    parts.push({ type: "text", value: text.slice(lastIdx) });
  }
  return parts.length > 0 ? parts : [{ type: "text", value: text }];
}

const CALC_OPEN_RE = /^[ \t]*```cach-tinh\b[ \t]*([^\r\n]*)$/;
const FENCE_CLOSE_RE = /^[ \t]*```[ \t]*$/;

export function splitCalcNotes(
  markdown: string,
  _isStreaming = false,
): { body: string; notes: CalcNoteBlock[] } {
  if (!markdown || !markdown.includes("```cach-tinh")) {
    return { body: markdown || "", notes: [] };
  }
  const lines = markdown.split("\n");
  const bodyLines: string[] = [];
  const notes: CalcNoteBlock[] = [];
  let active: { title: string | null; lines: string[] } | null = null;

  const pushActive = (block: { title: string | null; lines: string[] }) => {
    const cleaned = block.lines.join("\n").trim();
    if (cleaned.length > 0) {
      notes.push({ title: block.title, text: cleaned });
    }
  };

  for (const line of lines) {
    if (active) {
      if (FENCE_CLOSE_RE.test(line)) {
        pushActive(active);
        active = null;
      } else {
        active.lines.push(line);
      }
      continue;
    }
    const openMatch = CALC_OPEN_RE.exec(line);
    if (openMatch) {
      const rawTitle = (openMatch[1] ?? "").trim();
      active = { title: rawTitle.length > 0 ? rawTitle : null, lines: [] };
    } else {
      bodyLines.push(line);
    }
  }

  if (active) {
    pushActive(active);
  }

  return {
    body: bodyLines.join("\n").replace(/\n{3,}/g, "\n\n").trimEnd(),
    notes,
  };
}

export function groupConversationsByTime<
  T extends { created_at?: string; updated_at: string; public_id: string; title: string },
>(items: T[], now: Date = new Date()): Array<{ label: string; items: T[] }> {
  const nowMs = now.getTime();
  const dayMs = 86_400_000;
  const buckets: Record<string, T[]> = {
    "HÔM NAY": [],
    "HÔM QUA": [],
    "7 NGÀY QUA": [],
    "30 NGÀY QUA": [],
    "CŨ HƠN": [],
  };

  for (const item of items) {
    const ts = Date.parse(item.updated_at || item.created_at || "");
    const ageMs = Number.isNaN(ts) ? Number.POSITIVE_INFINITY : Math.max(0, nowMs - ts);
    if (ageMs < dayMs) {
      buckets["HÔM NAY"].push(item);
    } else if (ageMs < 2 * dayMs) {
      buckets["HÔM QUA"].push(item);
    } else if (ageMs < 7 * dayMs) {
      buckets["7 NGÀY QUA"].push(item);
    } else if (ageMs < 30 * dayMs) {
      buckets["30 NGÀY QUA"].push(item);
    } else {
      buckets["CŨ HƠN"].push(item);
    }
  }

  return Object.entries(buckets)
    .filter(([, groupItems]) => groupItems.length > 0)
    .map(([label, groupItems]) => ({ label, items: groupItems }));
}

export function exportConversationMarkdown(
  title: string,
  messages: AiMessageEntry[],
  exportedAt: Date = new Date(),
): string {
  const safeTitle = (title || "Cuộc trò chuyện").trim();
  const lines: string[] = [
    `# ${safeTitle}`,
    "",
    `_Xuất lúc ${exportedAt.toLocaleString("vi-VN")}_`,
    "",
    "---",
    "",
  ];
  for (const msg of messages) {
    const speaker = msg.role === "user" ? "**Bạn**" : "**Trợ lý AI**";
    lines.push(speaker, "", msg.content || "", "", "---", "");
  }
  return lines.join("\n");
}

export function foldVietnameseText(raw: string): string {
  if (!raw) return "";
  return raw
    .replace(/đ/g, "d")
    .replace(/Đ/g, "D")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .trim()
    .replace(/\s+/g, " ");
}

export function filterConversationsByQuery<T extends { title: string }>(
  items: T[],
  query: string,
): T[] {
  const folded = foldVietnameseText(query);
  if (!folded) return items;
  return items.filter((item) => foldVietnameseText(item.title).includes(folded));
}

export function formatConversationStartLabel(iso?: string): string {
  const raw = (iso || "").trim();
  if (!raw) return "";
  const match = /^(\d{4})-(\d{2})-(\d{2})[T\s](\d{2}):(\d{2})/.exec(raw);
  if (!match) return "";
  const [, , month, day, hour, minute] = match;
  return `Bắt đầu ${day}-${month} ${hour}:${minute}`;
}

export const QUICK_AI_STARTERS: ReadonlyArray<{
  key: string;
  label: string;
  prompt: string;
}> = [
  {
    key: "so_sanh",
    label: "So sánh 2 văn bản",
    prompt: "Hãy so sánh điểm khác biệt chính giữa các văn bản tôi đính kèm và đề xuất bản nên sử dụng.",
  },
  {
    key: "tra_cuu_tthc",
    label: "Tra cứu thủ tục hành chính",
    prompt: "Tra cứu danh mục thủ tục hành chính thuộc thẩm quyền giải quyết của UBND cấp phường và thời hạn xử lý.",
  },
  {
    key: "soan_cong_van",
    label: "Soạn công văn hành chính",
    prompt: "Soạn công văn báo cáo tình hình thực hiện nhiệm vụ tuần này theo đúng thể thức Nghị định 30/2020/NĐ-CP.",
  },
];

export function shouldAutoCollapseHistory(
  viewportWidth: number,
  rightPaneOpen: boolean,
): boolean {
  if (viewportWidth < 1024) return true;
  return rightPaneOpen && viewportWidth < 1440;
}

export function resolveDownloadFilename(
  contentDisposition: string | null,
  contentType: string | null,
  fallbackName: string,
): string {
  const cd = contentDisposition || "";
  const utf8Match = /filename\*\s*=\s*UTF-8''([^;\r\n]+)/i.exec(cd);
  if (utf8Match?.[1]) {
    try {
      const decoded = decodeURIComponent(utf8Match[1].trim().replace(/^["']|["']$/g, ""));
      if (decoded) return decoded;
    } catch {
      // fall through
    }
  }
  const plainMatch = /filename\s*=\s*"?([^";\r\n]+)"?/i.exec(cd);
  if (plainMatch?.[1]?.trim()) {
    return plainMatch[1].trim();
  }
  const cleanFallback = (fallbackName || "tai_lieu").trim();
  if ((contentType || "").toLowerCase().startsWith("text/plain") && !cleanFallback.toLowerCase().endsWith(".txt")) {
    const dotIdx = cleanFallback.lastIndexOf(".");
    const stem = dotIdx > 0 ? cleanFallback.slice(0, dotIdx) : cleanFallback;
    return `${stem}.txt`;
  }
  return cleanFallback;
}

export function resolveRightPaneMode(
  _openArtifact: boolean,
  _openWork: boolean,
  nextTrigger: "artifact" | "work" | "close",
): { artifactOpen: boolean; workOpen: boolean } {
  if (nextTrigger === "artifact") {
    return { artifactOpen: true, workOpen: false };
  }
  if (nextTrigger === "work") {
    return { artifactOpen: false, workOpen: true };
  }
  return { artifactOpen: false, workOpen: false };
}
