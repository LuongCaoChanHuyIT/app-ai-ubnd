import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import {
  filterConversationsByQuery,
  foldVietnameseText,
  formatConversationStartLabel,
} from "../app/lib/ai-workspace-helpers.ts";

test("foldVietnameseText strips diacritics and maps đ/Đ to d cleanly", () => {
  assert.equal(
    foldVietnameseText("Đơn Khiếu Nại — Văn bản đến"),
    "don khieu nai — van ban den",
  );
  assert.equal(foldVietnameseText("  Phường   Chợ Quán  "), "phuong cho quan");
});

test("filterConversationsByQuery matches Vietnamese titles diacritic-insensitively", () => {
  const items = [
    { public_id: "c1", title: "Văn bản đến khẩn cấp", updated_at: "2026-12-01T10:00:00Z" },
    { public_id: "c2", title: "Đơn khiếu nại đất đai", updated_at: "2026-12-01T09:00:00Z" },
    { public_id: "c3", title: "Báo cáo tổng kết", updated_at: "2026-12-01T08:00:00Z" },
  ];
  assert.deepEqual(
    filterConversationsByQuery(items, "van ban").map((x) => x.public_id),
    ["c1"],
  );
  assert.deepEqual(
    filterConversationsByQuery(items, "don khieu").map((x) => x.public_id),
    ["c2"],
  );
  assert.equal(filterConversationsByQuery(items, "   ").length, 3);
});

test("formatConversationStartLabel formats ISO timestamps deterministically into Vietnamese start label", () => {
  assert.equal(formatConversationStartLabel("2026-11-27T11:07:00Z"), "Bắt đầu 27-11 11:07");
  assert.equal(formatConversationStartLabel("2026-11-27T11:07:00+07:00"), "Bắt đầu 27-11 11:07");
  assert.equal(formatConversationStartLabel(""), "");
  assert.equal(formatConversationStartLabel("invalid-date"), "");
});

test("ai-hoi-dap route implements thread-loading skeleton, sub-header label, and single-context disclaimers", () => {
  const routePath = path.resolve(import.meta.dirname, "../app/routes/ai-hoi-dap.tsx");
  const src = fs.readFileSync(routePath, "utf8");
  assert.match(src, /loadingThread/);
  assert.match(src, /Đang tải cuộc trò chuyện…/);
  assert.match(src, /formatConversationStartLabel/);
  assert.match(src, /Đang tạo phản hồi/);
  assert.match(src, /EMPTY_STATE_DISCLAIMER/);
  assert.match(src, /COMPOSER_DISCLAIMER/);
});
