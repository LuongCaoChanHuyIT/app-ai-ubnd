import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import {
  ND30_CLIENT_CATALOG,
  validateInternalDueDate,
} from "../app/lib/nd30-paper-helpers.ts";

const KN_SLUGS = [
  "kn-tb-thu-ly",
  "kn-tb-khong-thu-ly",
  "kn-qd-xac-minh",
  "kn-bb-lam-viec",
  "kn-bc-xac-minh",
  "kn-bb-doi-thoai",
  "kn-qd-giai-quyet-lan-dau",
] as const;

test("ND30_CLIENT_CATALOG includes all 7 statutory NĐ 124/2020/NĐ-CP complaint templates synchronized with backend", () => {
  const clientSlugs = new Set(ND30_CLIENT_CATALOG.map((item) => item.slug));
  for (const slug of KN_SLUGS) {
    assert.ok(clientSlugs.has(slug), `ND30_CLIENT_CATALOG missing ${slug}`);
  }
  assert.equal(ND30_CLIENT_CATALOG.length, 22);

  const backendEnginePath = path.resolve(
    import.meta.dirname,
    "../../backend/services/nd30_engine.py",
  );
  if (fs.existsSync(backendEnginePath)) {
    const backendEngine = fs.readFileSync(backendEnginePath, "utf8");
    for (const slug of KN_SLUGS) {
      assert.ok(backendEngine.includes(`"${slug}"`), `nd30_engine.py missing ${slug}`);
    }
  }
});

test("validateInternalDueDate enforces internal_due_date <= due_date client guard", () => {
  assert.equal(
    validateInternalDueDate("2026-12-08", "2026-12-05"),
    "Hạn nội bộ không được muộn hơn hạn được giao.",
  );
  assert.equal(validateInternalDueDate("2026-12-05", "2026-12-05"), null);
  assert.equal(validateInternalDueDate("2026-12-03", "2026-12-05"), null);
  assert.equal(validateInternalDueDate("", "2026-12-05"), null);
});

test("Clerical workflow routes, DocumentCommentsAndHistory, ND124 filters, and SSE bell satisfy parity & WIG invariants", () => {
  const appRoot = path.resolve(import.meta.dirname, "../app");
  const commentsPath = path.join(appRoot, "components/workspace/document-comments-history.tsx");
  assert.equal(fs.existsSync(commentsPath), true, "document-comments-history.tsx must exist");
  const commentsSrc = fs.readFileSync(commentsPath, "utf8");
  assert.match(commentsSrc, /DocumentCommentsAndHistory/);
  assert.match(commentsSrc, /Bình luận/);
  assert.match(commentsSrc, /Lịch sử xử lý/);
  assert.doesNotMatch(commentsSrc, /transition-all/);
  assert.doesNotMatch(commentsSrc, /\bautoFocus\b/);

  const denDetailSrc = fs.readFileSync(path.join(appRoot, "routes/vb-den-detail.tsx"), "utf8");
  assert.match(denDetailSrc, /DocumentCommentsAndHistory/);
  assert.match(denDetailSrc, /Giao tiếp trong phòng/);
  assert.match(denDetailSrc, /đúng lĩnh vực/);
  assert.doesNotMatch(denDetailSrc, /transition-all/);

  const diDetailSrc = fs.readFileSync(path.join(appRoot, "routes/vb-di-detail.tsx"), "utf8");
  assert.match(diDetailSrc, /DocumentCommentsAndHistory/);
  assert.match(diDetailSrc, /AI Tóm tắt chờ ký/);
  assert.match(diDetailSrc, /Lãnh đạo duyệt/);
  assert.match(diDetailSrc, /Trả lại/);
  assert.match(diDetailSrc, /Lưu trữ/);
  assert.match(diDetailSrc, /Thu hồi/);
  assert.doesNotMatch(diDetailSrc, /transition-all/);

  const tasksSrc = fs.readFileSync(path.join(appRoot, "routes/vb-cong-viec.tsx"), "utf8");
  assert.match(tasksSrc, /Giao tiếp trong phòng/);
  assert.match(tasksSrc, /Xin gia hạn/);
  assert.match(tasksSrc, /Yêu cầu làm lại/);
  assert.match(tasksSrc, /Hạn nội bộ/);
  assert.doesNotMatch(tasksSrc, /transition-all/);

  const hubSrc = fs.readFileSync(path.join(appRoot, "routes/vb-soan-thao-hub.tsx"), "utf8");
  assert.match(hubSrc, /Giải quyết khiếu nại NĐ 124\/2020/);
  assert.doesNotMatch(hubSrc, /transition-all/);

  const shellSrc = fs.readFileSync(path.join(appRoot, "components/layout/workspace-shell.tsx"), "utf8");
  assert.match(shellSrc, /EventSource/);
  assert.match(shellSrc, /\/api\/me\/notifications\/stream/);
  assert.match(shellSrc, /typeof window !== "undefined"/);
  assert.doesNotMatch(shellSrc, /transition-all/);
});
