import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const APP_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

test("Plan 3 Task 3: all 6 VĂN BẢN routes, 5 task tabs, 7 filter dimensions, 13 intake fields, and Group 3 sidebar links", () => {
  const tasksSrc = fs.readFileSync(
    path.join(APP_DIR, "app/routes/vb-cong-viec.tsx"),
    "utf-8",
  );
  for (const tabLabel of ["Cần làm", "Chờ duyệt", "Theo dõi", "Đã xong", "Tất cả"]) {
    assert.ok(tasksSrc.includes(tabLabel), `vb-cong-viec.tsx missing tab ${tabLabel}`);
  }
  for (const filterLabel of [
    "Hạn xử lý",
    "Vai trò của tôi",
    "Độ khẩn",
    "Ưu tiên",
    "Cơ quan ban hành",
    "Từ ngày",
    "Chỉ việc cần soạn văn bản trả lời",
  ]) {
    assert.ok(
      tasksSrc.includes(filterLabel),
      `vb-cong-viec.tsx missing filter ${filterLabel}`,
    );
  }
  assert.match(tasksSrc, /Soạn văn bản trả lời/);
  assert.match(tasksSrc, /ModuleHeader/);

  const taoSrc = fs.readFileSync(
    path.join(APP_DIR, "app/routes/vb-den-tao.tsx"),
    "utf-8",
  );
  assert.match(taoSrc, /Văn bản chính/);
  assert.match(taoSrc, /Tệp đính kèm \/ phụ lục/);
  assert.match(taoSrc, /Trích xuất bằng AI/);
  assert.match(taoSrc, /Lịch sử gần đây/);
  for (const fieldKey of [
    "arrival_number",
    "doc_number",
    "issued_date",
    "received_date",
    "doc_type",
    "issuer",
    "field_code",
    "title",
    "urgency",
    "security_level",
    "signer",
    "due_date",
    "assigned_to",
  ]) {
    assert.ok(taoSrc.includes(fieldKey), `vb-den-tao.tsx missing clerical field ${fieldKey}`);
  }

  const denListSrc = fs.readFileSync(
    path.join(APP_DIR, "app/routes/vb-den-list.tsx"),
    "utf-8",
  );
  for (const col of [
    "SỐ ĐẾN",
    "SỐ KÝ HIỆU",
    "TRÍCH YẾU",
    "CƠ QUAN BAN HÀNH",
    "NGÀY NHẬN",
    "HẠN XỬ LÝ",
    "TRẠNG THÁI",
  ]) {
    assert.ok(denListSrc.includes(col), `vb-den-list.tsx missing column ${col}`);
  }

  const denDetailSrc = fs.readFileSync(
    path.join(APP_DIR, "app/routes/vb-den-detail.tsx"),
    "utf-8",
  );
  assert.match(denDetailSrc, /Phân công xử lý/);

  const diListSrc = fs.readFileSync(
    path.join(APP_DIR, "app/routes/vb-di-list.tsx"),
    "utf-8",
  );
  for (const col of [
    "SỐ PHÁT HÀNH",
    "LOẠI VĂN BẢN",
    "TRÍCH YẾU",
    "NƠI NHẬN",
    "NGƯỜI KÝ",
    "NGÀY TẠO",
    "TRẠNG THÁI",
  ]) {
    assert.ok(diListSrc.includes(col), `vb-di-list.tsx missing column ${col}`);
  }

  const diDetailSrc = fs.readFileSync(
    path.join(APP_DIR, "app/routes/vb-di-detail.tsx"),
    "utf-8",
  );
  assert.match(diDetailSrc, /DocumentPaperSheet/);
  assert.match(diDetailSrc, /Cấp số phát hành/);

  const shellSrc = fs.readFileSync(
    path.join(APP_DIR, "app/components/layout/workspace-shell.tsx"),
    "utf-8",
  );
  const enabledBlock = shellSrc.match(/ENABLED_SIDEBAR_HREFS\s*=\s*new Set<string>\(\[([\s\S]*?)\]\)/);
  assert.ok(enabledBlock, "Missing ENABLED_SIDEBAR_HREFS");
  for (const href of [
    "/van-ban/cong-viec",
    "/van-ban/den",
    "/van-ban/di",
    "/van-ban/den/tao",
  ]) {
    assert.ok(
      enabledBlock[1].includes(`"${href}"`),
      `ENABLED_SIDEBAR_HREFS missing ${href}`,
    );
  }

  const routesSrc = fs.readFileSync(path.join(APP_DIR, "app/routes.ts"), "utf-8");
  for (const routePath of [
    "van-ban/cong-viec",
    "van-ban/den",
    "van-ban/den/tao",
    "van-ban/den/:docId",
    "van-ban/di",
    "van-ban/di/:docId",
    "_archive/m06",
  ]) {
    assert.ok(routesSrc.includes(`"${routePath}"`), `routes.ts missing ${routePath}`);
  }
});

test("Plan 3 Task 4: 15-card /van-ban/soan-thao catalog and split-pane /van-ban/soan-thao/:docSlug editor with AI Copilot", () => {
  const hubSrc = fs.readFileSync(
    path.join(APP_DIR, "app/routes/vb-soan-thao-hub.tsx"),
    "utf-8",
  );
  const fifteenSlugs = [
    "cong-van",
    "quyet-dinh",
    "thong-bao",
    "to-trinh",
    "bao-cao",
    "giay-moi",
    "ke-hoach",
    "bien-ban",
    "chuong-trinh",
    "cong-dien",
    "huong-dan",
    "quy-che",
    "quy-dinh",
    "phuong-an",
    "giay-gioi-thieu",
  ];
  for (const slug of fifteenSlugs) {
    assert.ok(hubSrc.includes(`"${slug}"`), `vb-soan-thao-hub.tsx missing slug ${slug}`);
  }
  assert.match(hubSrc, /Quản lý mẫu/);
  assert.match(hubSrc, /Lịch sử soạn thảo/);
  assert.match(hubSrc, /ModuleHeader/);

  const editorSrc = fs.readFileSync(
    path.join(APP_DIR, "app/routes/vb-soan-thao-editor.tsx"),
    "utf-8",
  );
  assert.match(editorSrc, /aria-label="Trợ lý AI soạn thảo văn bản"/);
  assert.match(editorSrc, /Xuất PDF/);
  assert.match(editorSrc, /Xuất DOCX/);
  assert.match(editorSrc, /Lưu vào văn bản đi/);
  assert.match(editorSrc, /Times New Roman/);
  assert.match(editorSrc, /14pt/);
  assert.match(editorSrc, /DocumentPaperSheet/);
  assert.match(editorSrc, /Progress/);
  assert.match(editorSrc, /Không tìm thấy mẫu văn bản/);

  const routesSrc = fs.readFileSync(path.join(APP_DIR, "app/routes.ts"), "utf-8");
  assert.ok(routesSrc.includes('"van-ban/soan-thao/:docSlug"'));
  assert.ok(routesSrc.includes('"_archive/m03"'));
});
