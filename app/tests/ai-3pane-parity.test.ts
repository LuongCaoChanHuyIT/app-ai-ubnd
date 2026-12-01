import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import {
  exportConversationMarkdown,
  groupConversationsByTime,
  splitCalcNotes,
} from "../app/lib/ai-workspace-helpers.ts";

test("splitCalcNotes extracts fenced cach-tinh blocks and handles unclosed streaming fences safely", () => {
  const md = [
    "Tổng kinh phí hỗ trợ là **15.000.000 đồng**.",
    "",
    "```cach-tinh Diễn giải dự toán",
    "10 hộ × 1.500.000 đ/hộ = 15.000.000 đ",
    "```",
    "",
    "Đề nghị trình UBND phường phê duyệt.",
  ].join("\n");

  const parsed = splitCalcNotes(md, false);
  assert.equal(parsed.notes.length, 1);
  assert.equal(parsed.notes[0].title, "Diễn giải dự toán");
  assert.match(parsed.notes[0].text, /15\.000\.000/);
  assert.doesNotMatch(parsed.body, /cach-tinh/);
  assert.match(parsed.body, /Đề nghị trình UBND phường phê duyệt/);

  const streamingMd = "Kết quả tạm tính:\n```cach-tinh Công thức đang chạy\n5 + 7 = 12";
  const partial = splitCalcNotes(streamingMd, true);
  assert.match(partial.body, /Kết quả tạm tính/);
  assert.equal(partial.notes.length, 1);
  assert.equal(partial.notes[0].title, "Công thức đang chạy");
  assert.match(partial.notes[0].text, /5 \+ 7 = 12/);
});

test("groupConversationsByTime buckets into all 5 Phuong Cho Quan recency groups", () => {
  const now = new Date("2026-11-30T10:00:00Z");
  const groups = groupConversationsByTime(
    [
      { public_id: "c1", title: "2 giờ trước", updated_at: "2026-11-30T08:00:00Z" },
      { public_id: "c2", title: "Hôm qua", updated_at: "2026-11-29T08:00:00Z" },
      { public_id: "c3", title: "4 ngày trước", updated_at: "2026-11-26T08:00:00Z" },
      { public_id: "c4", title: "15 ngày trước", updated_at: "2026-11-15T08:00:00Z" },
      { public_id: "c5", title: "45 ngày trước", updated_at: "2026-10-15T08:00:00Z" },
    ],
    now,
  );
  assert.deepEqual(
    groups.map((g) => g.label),
    ["HÔM NAY", "HÔM QUA", "7 NGÀY QUA", "30 NGÀY QUA", "CŨ HƠN"],
  );
});

test("exportConversationMarkdown formats conversation transcript with Vietnamese role headers", () => {
  const md = exportConversationMarkdown(
    "Tra cứu hộ tịch",
    [
      { id: 1, role: "user", content: "Thủ tục khai sinh cần giấy tờ gì?", created_at: "2026-11-30T08:00:00Z" },
      { id: 2, role: "assistant", content: "Cần tờ khai theo mẫu và giấy chứng sinh.", created_at: "2026-11-30T08:00:05Z" },
    ],
    new Date("2026-11-30T09:00:00Z"),
  );
  assert.match(md, /^# Tra cứu hộ tịch/m);
  assert.match(md, /\*\*Bạn\*\*/);
  assert.match(md, /\*\*Trợ lý AI\*\*/);
  assert.match(md, /giấy chứng sinh/);
});

test("ChatArtifactPanel implements 794px A4 preview scaling, inline editing, DOCX download, and WIG invariants", () => {
  const filePath = path.resolve(import.meta.dirname, "../app/components/ai/chat-artifact-panel.tsx");
  assert.equal(fs.existsSync(filePath), true, "chat-artifact-panel.tsx must exist");
  const src = fs.readFileSync(filePath, "utf8");
  assert.match(src, /794/);
  assert.match(src, /ResizeObserver/);
  assert.match(src, /Tải DOCX/);
  assert.match(src, /Sửa/);
  assert.match(src, /Lưu/);
  assert.doesNotMatch(src, /transition-all/);
});
