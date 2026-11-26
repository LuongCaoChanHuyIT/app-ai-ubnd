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
    "/admin/ai/kho-du-lieu-noi-bo?dept=VHXH&tab=de-nghi",
  );
  assert.equal(
    resolveLegacyRedirectTarget("/xu-ly-tai-lieu", "?dept=NNMT"),
    "/ai/hoi-dap?dept=NNMT",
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
