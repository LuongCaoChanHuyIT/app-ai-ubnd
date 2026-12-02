import test from "node:test";
import assert from "node:assert/strict";
import {
  filterConversationsByQuery,
  foldVietnameseText,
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
