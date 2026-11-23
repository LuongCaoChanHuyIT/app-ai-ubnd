import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import {
  ASSISTANT_MODES,
  DEPARTMENT_STARTERS,
  buildM03HandoffUrl,
} from "../app/lib/m01-m02-helpers.ts";

const APP_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

test("ASSISTANT_MODES defines all 3 TSH modes with Vietnamese badges", () => {
  assert.deepEqual(
    ASSISTANT_MODES.map((m) => m.id),
    ["soan_thao", "nghiep_vu", "tham_dinh"],
  );
  assert.deepEqual(
    ASSISTANT_MODES.map((m) => m.badge),
    ["SOẠN THẢO", "NGHIỆP VỤ", "THẨM ĐỊNH"],
  );
});

test("buildM03HandoffUrl encodes department, title, and option pros into M03 query string", () => {
  const href = buildM03HandoffUrl("NNMT", "Quản lý trật tự xây dựng", {
    code: "Phương án C",
    title: "Thí điểm theo cụm dân cư",
    summary: "Kiểm tra thực địa định kỳ",
    pros: ["Giảm vi phạm mới", "Rõ trách nhiệm"],
    cons: ["Cần nhân lực"],
    feasibility: "Khuyến nghị áp dụng",
  });
  assert.match(href, /^\/soan-thao-kiem-tra\?/);
  const params = new URLSearchParams(href.split("?")[1]);
  assert.equal(params.get("dept"), "NNMT");
  assert.equal(params.get("docType"), "Kế hoạch");
  assert.ok((params.get("title") ?? "").includes("Quản lý trật tự xây dựng"));
  assert.ok((params.get("points") ?? "").includes("Giảm vi phạm mới"));
});

test("Wave 27: DEPARTMENT_STARTERS and m06-tasks contain zero fictional 399/2026/NĐ-CP decree numbers", () => {
  for (const dept of ["VP", "KT", "VHXH", "NNMT"] as const) {
    assert.equal(DEPARTMENT_STARTERS[dept].length, 3);
    for (const starter of DEPARTMENT_STARTERS[dept]) {
      assert.doesNotMatch(
        starter.prompt,
        /399\/2026\/NĐ-CP/,
        `Fictional decree 399/2026/NĐ-CP found in ${dept} starter prompt`,
      );
    }
  }
  assert.match(DEPARTMENT_STARTERS.VP[0].prompt, /61\/2018\/NĐ-CP/);

  const m06Src = fs.readFileSync(
    path.join(APP_DIR, "app/routes/m06-tasks.tsx"),
    "utf-8",
  );
  assert.doesNotMatch(m06Src, /399\/2026\/NĐ-CP/);
});

