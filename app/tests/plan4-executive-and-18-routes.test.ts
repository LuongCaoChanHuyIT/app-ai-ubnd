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
