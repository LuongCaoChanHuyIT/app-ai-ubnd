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

export interface AiFileEntry {
  id: number;
  file_code: string;
  source_code?: string;
  filename: string;
  mime_type?: string;
  size_bytes: number;
  security_level?: string;
  status?: string;
  segment_count: number;
  table_count?: number;
  doc_profile: AiDocProfile;
  toc_segments: AiTocSegment[];
  warnings: string[];
  created_at?: string;
}

export interface AiMessageEntry {
  id: number;
  role: "user" | "assistant";
  content: string;
  mode?: string;
  model_used?: string;
  citations?: Array<{
    id?: number | null;
    doc_number?: string;
    title?: string;
    source_code?: string;
    filename?: string;
  }>;
  tool_steps?: AiToolStep[];
  attachment_ids?: number[];
  feedback?: Array<{ rating: string; comment: string; created_at: string }>;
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
  href: string;
  prompt: string;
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

export function groupConversationsByTime<
  T extends { updated_at: string; public_id: string; title: string },
>(items: T[], now: Date = new Date()): Array<{ label: string; items: T[] }> {
  const startOfToday = new Date(
    Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate()),
  ).getTime();
  const sevenDaysAgo = startOfToday - 6 * 86_400_000;

  const today: T[] = [];
  const week: T[] = [];
  const older: T[] = [];

  for (const item of items) {
    const ts = Date.parse(item.updated_at || "");
    if (!Number.isNaN(ts) && ts >= startOfToday) {
      today.push(item);
    } else if (!Number.isNaN(ts) && ts >= sevenDaysAgo) {
      week.push(item);
    } else {
      older.push(item);
    }
  }

  const groups: Array<{ label: string; items: T[] }> = [];
  if (today.length > 0) groups.push({ label: "HÔM NAY", items: today });
  if (week.length > 0) groups.push({ label: "7 NGÀY QUA", items: week });
  if (older.length > 0) groups.push({ label: "CŨ HƠN", items: older });
  return groups;
}
