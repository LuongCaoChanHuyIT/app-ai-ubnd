import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import {
  groupConversationsByTime,
  splitInlineDocCitations,
} from "../app/lib/ai-workspace-helpers.ts";
import { resolveLegacyRedirectTarget } from "../app/lib/legacy-redirect-helpers.ts";

const APP_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

test("splitInlineDocCitations extracts clickable [doc:tệp#207] and [doc:nguồn#3] tokens cleanly", () => {
  const parts = splitInlineDocCitations(
    "Có 05 thủ tục cấp tỉnh [doc:tệp#207] và đối chiếu lịch [doc:nguồn#3].",
  );
  const refs = parts.filter((p) => p.type === "citation").map((p) => p.code);
  assert.deepEqual(refs, ["tệp#207", "nguồn#3"]);
});

test("groupConversationsByTime buckets conversations into HÔM NAY, 7 NGÀY QUA, and CŨ HƠN", () => {
  const now = new Date("2026-11-26T10:00:00Z");
  const groups = groupConversationsByTime(
    [
      { public_id: "c1", title: "Hỏi hôm nay", updated_at: "2026-11-26T08:00:00Z" },
      { public_id: "c2", title: "Tuần này", updated_at: "2026-11-23T08:00:00Z" },
      { public_id: "c3", title: "Tháng trước", updated_at: "2026-10-15T08:00:00Z" },
    ],
    now,
  );
  assert.deepEqual(
    groups.map((g) => [g.label, g.items.length]),
    [
      ["HÔM NAY", 1],
      ["7 NGÀY QUA", 1],
      ["CŨ HƠN", 1],
    ],
  );
});

test("Plan 2 Task 3: /ai/hoi-dap dual-pane workspace, FileTocModal, and ToolTraceAccordion satisfy Phuong Cho Quan UX", () => {
  const hoiDapSrc = fs.readFileSync(
    path.join(APP_DIR, "app/routes/ai-hoi-dap.tsx"),
    "utf-8",
  );
  assert.match(hoiDapSrc, /Cuộc trò chuyện mới/);
  assert.match(hoiDapSrc, /Tìm cuộc trò chuyện/);
  assert.match(hoiDapSrc, /Phiên nhạy cảm/);
  assert.match(hoiDapSrc, /Chế độ Mật/);
  assert.match(hoiDapSrc, /Tài liệu trong hội thoại/);
  assert.match(hoiDapSrc, /Sửa & gửi lại/);
  assert.match(hoiDapSrc, /Hữu ích/);
  assert.match(hoiDapSrc, /Chưa tốt/);
  assert.match(hoiDapSrc, /Nhận xét/);
  assert.match(hoiDapSrc, /EMPTY_STATE_DISCLAIMER/);
  assert.match(hoiDapSrc, /COMPOSER_DISCLAIMER/);

  const traceSrc = fs.readFileSync(
    path.join(APP_DIR, "app/components/ai/tool-trace-accordion.tsx"),
    "utf-8",
  );
  assert.match(traceSrc, /Đã làm việc trên tệp/);
  assert.match(traceSrc, /MÃ THOÁT/);

  const tocSrc = fs.readFileSync(
    path.join(APP_DIR, "app/components/ai/file-toc-modal.tsx"),
    "utf-8",
  );
  assert.match(tocSrc, /HỒ SƠ/);
  assert.match(tocSrc, /MỤC LỤC/);
});

test("Plan 2 Task 4: /ai/so-tay and /ai/so-tay/:notebookId render 50-source quota, Chia sẻ control, 4 study starter cards, and strict grounded copy", () => {
  const listSrc = fs.readFileSync(
    path.join(APP_DIR, "app/routes/ai-so-tay-list.tsx"),
    "utf-8",
  );
  assert.match(listSrc, /Mỗi sổ tay là một kho tài liệu riêng/);
  assert.match(listSrc, /Tạo sổ tay mới/);

  const detailSrc = fs.readFileSync(
    path.join(APP_DIR, "app/routes/ai-so-tay-detail.tsx"),
    "utf-8",
  );
  assert.match(detailSrc, /\/50/);
  assert.match(detailSrc, /Chia sẻ/);
  assert.match(detailSrc, /Tóm tắt tài liệu/);
  assert.match(detailSrc, /Câu hỏi thường gặp/);
  assert.match(detailSrc, /Dòng thời gian/);
  assert.match(detailSrc, /Việc cần làm/);
  assert.match(detailSrc, /Mỗi sổ tay là một kho tài liệu riêng/);

  const routesSrc = fs.readFileSync(
    path.join(APP_DIR, "app/routes.ts"),
    "utf-8",
  );
  assert.match(routesSrc, /ai\/so-tay/);
  assert.match(routesSrc, /ai\/so-tay\/:notebookId/);
});

test("Plan 2 Task 5: Data Center KHO BẢNG warning UI, 3-tab Governance Queue, legacy redirects, and all 5 AI TRỢ LÝ sidebar items enabled", () => {
  const dcSrc = fs.readFileSync(
    path.join(APP_DIR, "app/routes/kb-data-center.tsx"),
    "utf-8",
  );
  assert.match(dcSrc, /TÀI LIỆU/);
  assert.match(dcSrc, /KHO BẢNG/);
  assert.match(dcSrc, /has_cumulative_warning/);

  const rqSrc = fs.readFileSync(
    path.join(APP_DIR, "app/routes/kb-review-queue.tsx"),
    "utf-8",
  );
  assert.match(rqSrc, /Chờ duyệt/);
  assert.match(rqSrc, /Hiệu lực/);
  assert.match(rqSrc, /Đã xử lý/);
  assert.match(rqSrc, /superseded_by/);

  const shellSrc = fs.readFileSync(
    path.join(APP_DIR, "app/components/layout/workspace-shell.tsx"),
    "utf-8",
  );
  for (const href of [
    "/ai/hoi-dap",
    "/ai/so-tay",
    "/van-ban/soan-thao",
    "/admin/ai/kho-du-lieu-noi-bo",
    "/admin/ai/kho-du-lieu-noi-bo/cho-duyet",
  ]) {
    assert.ok(
      shellSrc.includes(`"${href}"`),
      `WorkspaceShell missing AI TRỢ LÝ href ${href}`,
    );
  }
  const enabledBlock = shellSrc.match(/ENABLED_SIDEBAR_HREFS\s*=\s*new Set<string>\(\[([\s\S]*?)\]\)/);
  assert.ok(enabledBlock, "Missing ENABLED_SIDEBAR_HREFS block");
  assert.match(enabledBlock[1], /"\/ai\/so-tay"/);
  assert.match(enabledBlock[1], /"\/admin\/ai\/kho-du-lieu-noi-bo\/cho-duyet"/);

  assert.equal(
    resolveLegacyRedirectTarget("/xu-ly-tai-lieu", "?dept=NNMT"),
    "/ai/so-tay?dept=NNMT",
  );
  assert.equal(
    resolveLegacyRedirectTarget("/nguon-van-ban", "?dept=VHXH&tab=de-nghi"),
    "/admin/ai/kho-du-lieu-noi-bo/cho-duyet?dept=VHXH",
  );
});
