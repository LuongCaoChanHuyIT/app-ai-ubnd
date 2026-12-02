import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import {
  QUICK_AI_STARTERS,
  filterConversationsByQuery,
  foldVietnameseText,
  formatConversationStartLabel,
  resolveDownloadFilename,
  shouldAutoCollapseHistory,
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

test("shouldAutoCollapseHistory and QUICK_AI_STARTERS support responsive 3-pane layout and diverse tasks", () => {
  assert.equal(shouldAutoCollapseHistory(900, false), true);
  assert.equal(shouldAutoCollapseHistory(1280, false), false);
  assert.equal(shouldAutoCollapseHistory(1280, true), true);
  assert.equal(shouldAutoCollapseHistory(1440, true), false);

  assert.deepEqual(
    QUICK_AI_STARTERS.map((s) => s.key),
    ["so_sanh", "tra_cuu_tthc", "soan_cong_van"],
  );

  const routePath = path.resolve(import.meta.dirname, "../app/routes/ai-hoi-dap.tsx");
  const routeSrc = fs.readFileSync(routePath, "utf8");
  const mdPath = path.resolve(import.meta.dirname, "../app/components/ui/formatted-markdown.tsx");
  const mdSrc = fs.readFileSync(mdPath, "utf8");

  assert.doesNotMatch(routeSrc, /transition-all/);
  assert.doesNotMatch(mdSrc, /transition-all/);
  assert.doesNotMatch(routeSrc, /"[^"\n]*\.\.\.[^"\n]*"/);
  assert.match(routeSrc, /shouldAutoCollapseHistory/);
  assert.match(routeSrc, /QUICK_AI_STARTERS/);
  assert.match(mdSrc, /whitespace-nowrap/);
});

test("resolveDownloadFilename honors Content-Disposition UTF-8 filename and text/plain legacy fallback", () => {
  assert.equal(
    resolveDownloadFilename(
      "attachment; filename=\"bao-cao.txt\"; filename*=UTF-8''b%C3%A1o%20c%C3%A1o.txt",
      "text/plain; charset=utf-8",
      "báo cáo.pdf",
    ),
    "báo cáo.txt",
  );
  assert.equal(
    resolveDownloadFilename(null, "text/plain; charset=utf-8", "tai_lieu_cu.docx"),
    "tai_lieu_cu.txt",
  );
  assert.equal(
    resolveDownloadFilename(
      null,
      "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
      "cong_van.docx",
    ),
    "cong_van.docx",
  );
});

test("ai-hoi-dap route isolates thread switching, initializes loadingThread from URL id, and guards mobile/resize drawer", () => {
  const routePath = path.resolve(import.meta.dirname, "../app/routes/ai-hoi-dap.tsx");
  const routeSrc = fs.readFileSync(routePath, "utf8");
  assert.match(routeSrc, /useState\(\(\) => Boolean\(activeConvParam\)\)/);
  assert.match(routeSrc, /resolveDownloadFilename/);
  assert.match(routeSrc, /activeConvParamRef/);
  assert.match(routeSrc, /e\.key === "Escape"/);
  assert.match(routeSrc, /window\.addEventListener\("resize"/);
});
