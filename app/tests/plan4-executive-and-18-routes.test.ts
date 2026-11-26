import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const APP_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

test("Plan 4 Task 2: /dashboard/kinh-te-xa-hoi 6 anchors & /dieu-hanh/can-bo Card/Table 8-column tracker", () => {
  const ktXhSrc = fs.readFileSync(
    path.join(APP_DIR, "app/routes/exec-kt-xh.tsx"),
    "utf-8",
  );
  for (const anchor of [
    "#kinh-te",
    "#van-hoa-xa-hoi",
    "#moi-truong-do-thi",
    "#cai-cach-hanh-chinh",
    "#quoc-phong-an-ninh",
    "#xay-dung-dang",
  ]) {
    assert.ok(ktXhSrc.includes(anchor), `exec-kt-xh.tsx missing anchor ${anchor}`);
  }
  for (const statusLabel of [
    "Vượt kế hoạch",
    "Đạt kế hoạch",
    "Đang thực hiện",
    "Chưa có số liệu",
  ]) {
    assert.ok(ktXhSrc.includes(statusLabel), `exec-kt-xh.tsx missing ${statusLabel}`);
  }
  assert.match(ktXhSrc, /So sánh với Thành phố/);
  assert.match(ktXhSrc, /Chỉ đạo, điều hành/);
  assert.match(ktXhSrc, /Progress/);
  assert.match(ktXhSrc, /tabular-nums/);
  assert.match(ktXhSrc, /ModuleHeader/);

  const wlSrc = fs.readFileSync(
    path.join(APP_DIR, "app/routes/exec-officer-workload.tsx"),
    "utf-8",
  );
  for (const kpi of [
    "TỔNG CÁN BỘ",
    "CÓ VIỆC QUÁ HẠN",
    "QUÁ TẢI (≥12 VIỆC)",
    "ĐÚNG HẠN TB (30D)",
  ]) {
    assert.ok(wlSrc.includes(kpi), `exec-officer-workload.tsx missing KPI ${kpi}`);
  }
  for (const col of [
    "CÁN BỘ",
    "PHÒNG",
    "CƠ QUAN",
    "ĐANG ÔM",
    "QUÁ HẠN",
    "SLA",
    "TUẦN",
    "TRẠNG THÁI",
  ]) {
    assert.ok(wlSrc.includes(col), `exec-officer-workload.tsx missing column ${col}`);
  }
  assert.match(wlSrc, /Thẻ/);
  assert.match(wlSrc, /Bảng/);
  assert.match(wlSrc, /useDeferredValue/);
  assert.match(wlSrc, /ModuleHeader/);

  const routesSrc = fs.readFileSync(path.join(APP_DIR, "app/routes.ts"), "utf-8");
  assert.ok(routesSrc.includes('"dashboard/kinh-te-xa-hoi"'));
  assert.ok(routesSrc.includes('"dieu-hanh/can-bo"'));
});

test("Plan 4 Task 3: /dieu-hanh Command Center, SSR-safe WardHotspotMap, /admin/phan-anh, /admin/lich-hop, and all 18 Sidebar items enabled", () => {
  const mapSrc = fs.readFileSync(
    path.join(APP_DIR, "app/components/executive/ward-hotspot-map.tsx"),
    "utf-8",
  );
  assert.doesNotMatch(mapSrc, /openstreetmap|mapbox|leaflet/i);
  assert.doesNotMatch(mapSrc, /https?:\/\//i);
  assert.match(mapSrc, /<svg/);
  assert.match(mapSrc, /Mở toàn màn hình/);

  const ccSrc = fs.readFileSync(
    path.join(APP_DIR, "app/routes/exec-command-center.tsx"),
    "utf-8",
  );
  for (const label of [
    "AI TÓM TẮT ĐIỀU HÀNH",
    "CẢNH BÁO TRỰC TIẾP",
    "Xu hướng tỷ lệ đúng hạn",
    "Funnel hồ sơ",
    "Khối lượng hồ sơ theo lĩnh vực",
    "Phân bố trạng thái hồ sơ",
    "So sánh cơ quan",
    "So sánh phòng ban",
    "Cán bộ tải nhiều việc",
    "Phản ánh nóng",
    "Phiên họp sắp tới",
  ]) {
    assert.ok(ccSrc.includes(label), `exec-command-center.tsx missing ${label}`);
  }

  const fbSrc = fs.readFileSync(
    path.join(APP_DIR, "app/routes/exec-feedbacks.tsx"),
    "utf-8",
  );
  assert.match(fbSrc, /ModuleHeader/);

  const mtSrc = fs.readFileSync(
    path.join(APP_DIR, "app/routes/exec-meetings.tsx"),
    "utf-8",
  );
  assert.match(mtSrc, /ModuleHeader/);

  const shellSrc = fs.readFileSync(
    path.join(APP_DIR, "app/components/layout/workspace-shell.tsx"),
    "utf-8",
  );
  const routesSrc = fs.readFileSync(path.join(APP_DIR, "app/routes.ts"), "utf-8");

  const enabledBlock = shellSrc.match(
    /ENABLED_SIDEBAR_HREFS\s*=\s*new Set<string>\(\[([\s\S]*?)\]\)/,
  );
  assert.ok(enabledBlock, "Missing ENABLED_SIDEBAR_HREFS");

  const all18Hrefs = [
    "/ai/hoi-dap",
    "/ai/so-tay",
    "/van-ban/soan-thao",
    "/admin/ai/kho-du-lieu-noi-bo",
    "/admin/ai/kho-du-lieu-noi-bo/cho-duyet",
    "/dashboard/kinh-te-xa-hoi",
    "/dieu-hanh",
    "/dieu-hanh/can-bo",
    "/van-ban/cong-viec",
    "/van-ban/den",
    "/van-ban/di",
    "/van-ban/den/tao",
    "/admin/can-bo",
    "/admin/to-chuc",
    "/admin/co-quan",
    "/admin/phong-ban",
    "/admin/linh-vuc",
    "/admin/tich-hop",
  ];
  assert.equal(all18Hrefs.length, 18);
  for (const href of all18Hrefs) {
    assert.ok(
      enabledBlock[1].includes(`"${href}"`),
      `ENABLED_SIDEBAR_HREFS missing ${href}`,
    );
    const routeNoSlash = href.slice(1);
    assert.ok(
      routesSrc.includes(`"${routeNoSlash}"`),
      `app/routes.ts missing route "${routeNoSlash}"`,
    );
  }
});
