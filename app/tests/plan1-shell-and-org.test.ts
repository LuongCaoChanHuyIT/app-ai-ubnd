import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { resolveLegacyRedirectTarget } from "../app/lib/legacy-redirect-helpers.ts";

const APP_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

test("resolveLegacyRedirectTarget maps all 6 legacy 7-module URLs cleanly with query preservation", () => {
  assert.equal(
    resolveLegacyRedirectTarget("/kien-thuc-mo-rong", "?dept=KT"),
    "/ai/hoi-dap?dept=KT&mode=tham_muu",
  );
  assert.equal(
    resolveLegacyRedirectTarget("/soan-thao-kiem-tra", "?dept=VP"),
    "/van-ban/soan-thao?dept=VP",
  );
  assert.equal(
    resolveLegacyRedirectTarget("/nguon-van-ban", "?dept=VHXH&tab=de-nghi"),
    "/admin/ai/kho-du-lieu-noi-bo/cho-duyet?dept=VHXH",
  );
  assert.equal(
    resolveLegacyRedirectTarget("/xu-ly-tai-lieu", "?dept=NNMT"),
    "/ai/so-tay?dept=NNMT",
  );
  assert.equal(
    resolveLegacyRedirectTarget("/dieu-hanh-cong-viec", "?dept=VP"),
    "/van-ban/cong-viec?dept=VP",
  );
  assert.equal(
    resolveLegacyRedirectTarget("/quan-tri-he-thong", "?tab=api"),
    "/admin/tich-hop",
  );
  assert.equal(
    resolveLegacyRedirectTarget("/quan-tri-he-thong", "?tab=nhan-ban"),
    "/admin/to-chuc",
  );
  assert.equal(
    resolveLegacyRedirectTarget("/quan-tri-he-thong", ""),
    "/admin/can-bo",
  );
});

test("app.css and api.ts expose #004B8F Digital Ward tokens and dual legal disclaimers", () => {
  const css = fs.readFileSync(path.join(APP_DIR, "app/app.css"), "utf-8");
  assert.match(css, /#004B8F/i);
  assert.match(css, /#F9FAFB/i);
  assert.match(css, /#F3F4F6/i);
  assert.match(css, /#E5E7EB/i);
  assert.match(css, /JetBrains Mono/);

  const apiSrc = fs.readFileSync(path.join(APP_DIR, "app/lib/api.ts"), "utf-8");
  assert.match(apiSrc, /EMPTY_STATE_DISCLAIMER/);
  assert.match(apiSrc, /COMPOSER_DISCLAIMER/);
});

test("WorkspaceShell implements collapsible #FFFFFF sidebar, 4 canonical groups, notifications bell, and account menu", () => {
  const shellSrc = fs.readFileSync(
    path.join(APP_DIR, "app/components/layout/workspace-shell.tsx"),
    "utf-8",
  );
  assert.match(shellSrc, /Thu gọn sidebar/);
  assert.match(shellSrc, /AI TRỢ LÝ/);
  assert.match(shellSrc, /TÀI KHOẢN & PHÂN QUYỀN/);
  assert.match(shellSrc, /Thông báo/);
  assert.match(shellSrc, /Trang cá nhân/);
  assert.match(shellSrc, /Dùng giao diện trang chủ dạng ô/);
  assert.match(shellSrc, /isFullViewportWorkspacePath/);
});

test("Plan 1 Task 5: all 8 Organization, RBAC, Integrations, Profile/Settings, and Notifications routes exist and register cleanly", () => {
  const expectedRoutes: Array<[string, RegExp[]]> = [
    ["admin-officers.tsx", [/Quản lý cán bộ/, /ĐĂNG NHẬP CUỐI/, /PHÂN QUYỀN/]],
    ["admin-ward.tsx", [/Quản lý địa phương/, /TỈNH\/TP/, /LOẠI/]],
    ["admin-agencies.tsx", [/Quản lý cơ quan/, /VIẾT TẮT/, /PHÒNG BAN/]],
    ["admin-departments.tsx", [/Quản lý phòng ban/, /Lãnh đạo phụ trách/]],
    ["admin-fields.tsx", [/Quản lý lĩnh vực/, /PHÒNG BAN PHỤ TRÁCH/]],
    ["admin-integrations.tsx", [/Tích hợp & Hệ thống/, /Telegram/]],
    ["profile-settings.tsx", [/Xác thực hai lớp chưa được hỗ trợ/, /Đổi mật khẩu/, /Trang cá nhân/]],
    ["notifications-page.tsx", [/Thông báo/, /Đánh dấu đã đọc tất cả/]],
  ];

  for (const [file, patterns] of expectedRoutes) {
    const full = path.join(APP_DIR, "app/routes", file);
    assert.ok(fs.existsSync(full), `Missing route module: ${file}`);
    const src = fs.readFileSync(full, "utf-8");
    assert.match(src, /ModuleHeader/, `${file} must use ModuleHeader`);
    for (const pat of patterns) {
      assert.match(src, pat, `${file} missing pattern ${pat}`);
    }
  }

  const routesCfg = fs.readFileSync(path.join(APP_DIR, "app/routes.ts"), "utf-8");
  for (const routePath of [
    "admin/can-bo",
    "admin/to-chuc",
    "admin/co-quan",
    "admin/phong-ban",
    "admin/linh-vuc",
    "admin/tich-hop",
    "trang-ca-nhan",
    "cai-dat",
    "van-ban/thong-bao",
  ]) {
    assert.ok(routesCfg.includes(`"${routePath}"`), `routes.ts missing ${routePath}`);
  }
});
