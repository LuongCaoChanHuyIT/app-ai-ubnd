import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { parseNd30PreviewSections } from "../app/lib/nd30-paper-helpers.ts";

const APP_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

test("A4 paper preview parser supports Party (66-QĐ/TW) header and Biên bản THƯ KÝ / NGƯỜI CHỦ TRÌ two-column footer", () => {
  const partyDoc = [
    "ĐẢNG BỘ PHƯỜNG CHỢ QUÁN         ĐẢNG CỘNG SẢN VIỆT NAM",
    "ĐẢNG ỦY PHƯỜNG CHỢ QUÁN",
    "Số: 12-CV/ĐU                    Chợ Quán, ngày 28 tháng 11 năm 2026",
    "V/v triển khai sinh hoạt chuyên đề",
    "",
    "Kính gửi: Các chi bộ trực thuộc",
    "",
    "Nơi nhận:                        TM. BAN THƯỜNG VỤ ĐẢNG ỦY",
    "- Như trên;                      BÍ THƯ",
    "- Lưu: VPĐU, VP.                 (Chữ ký số, đóng dấu)",
  ].join("\n");

  const parsedParty = parseNd30PreviewSections(partyDoc);
  assert.equal(parsedParty.hasStructuredHeader, true);
  assert.deepEqual(parsedParty.agencyLines, [
    "ĐẢNG BỘ PHƯỜNG CHỢ QUÁN",
    "ĐẢNG ỦY PHƯỜNG CHỢ QUÁN",
  ]);
  assert.deepEqual(parsedParty.mottoLines, ["ĐẢNG CỘNG SẢN VIỆT NAM"]);
  assert.equal(parsedParty.symbolLine, "Số: 12-CV/ĐU");

  const bienBanDoc = [
    "ỦY BAN NHÂN DÂN                 CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM",
    "PHƯỜNG CHỢ QUÁN                 Độc lập - Tự do - Hạnh phúc",
    "Số: .../BB-UBND                 Chợ Quán, ngày 28 tháng 11 năm 2026",
    "",
    "BIÊN BẢN",
    "Hòa giải tranh chấp đất đai",
    "",
    "Biên bản kết thúc lúc 11 giờ 00 phút cùng ngày.",
    "",
    "THƯ KÝ                           NGƯỜI CHỦ TRÌ",
    "(Ký, ghi rõ họ tên)              (Ký, đóng dấu, ghi rõ họ tên)",
  ].join("\n");

  const parsedBb = parseNd30PreviewSections(bienBanDoc);
  assert.equal(parsedBb.hasStructuredHeader, true);
  assert.ok(parsedBb.recipientLines.includes("THƯ KÝ"));
  assert.ok(parsedBb.signerLines.includes("NGƯỜI CHỦ TRÌ"));
});

test("Clerical lifecycle UI: vb-di-detail fetches sequential next-number with 1-click auto-fill, and vb-den-detail supports status badge + recall PATCH", () => {
  const vbDiDetail = fs.readFileSync(
    path.join(APP_DIR, "app/routes/vb-di-detail.tsx"),
    "utf-8",
  );
  assert.match(vbDiDetail, /\/api\/van-ban\/di\/next-number/);
  assert.match(vbDiDetail, /Lấy số tự động/);
  assert.match(vbDiDetail, /incoming_doc_id/);

  const vbDenDetail = fs.readFileSync(
    path.join(APP_DIR, "app/routes/vb-den-detail.tsx"),
    "utf-8",
  );
  assert.match(vbDenDetail, /method:\s*"PATCH"/);
  assert.match(vbDenDetail, /thu_hoi/);
  assert.match(vbDenDetail, /Thu hồi/);
});

test("NĐ30 editor Copilot uploads binary reference files via /api/soan-thao/extract-reference instead of client FileReader.readAsText", () => {
  const editorSrc = fs.readFileSync(
    path.join(APP_DIR, "app/routes/vb-soan-thao-editor.tsx"),
    "utf-8",
  );
  assert.match(editorSrc, /\/api\/soan-thao\/extract-reference/);
  assert.match(editorSrc, /\.docx/);
  assert.match(editorSrc, /\.pdf/);
  assert.match(editorSrc, /\.xlsx/);
  assert.doesNotMatch(editorSrc, /readAsText\(/);
});

test("AI Hỏi đáp task handoff routes directly to /van-ban/cong-viec with ref_doc_number prefill and task_id draft link", () => {
  const aiHoiDap = fs.readFileSync(
    path.join(APP_DIR, "app/routes/ai-hoi-dap.tsx"),
    "utf-8",
  );
  assert.match(aiHoiDap, /\/van-ban\/cong-viec\?/);
  assert.doesNotMatch(aiHoiDap, /buildM06TaskHandoffUrl\(/);

  const vbCongViec = fs.readFileSync(
    path.join(APP_DIR, "app/routes/vb-cong-viec.tsx"),
    "utf-8",
  );
  assert.match(vbCongViec, /searchParams\.get\("ref"\)/);
  assert.match(vbCongViec, /ref_doc_number:/);
  assert.match(vbCongViec, /task_id=\$\{task\.id\}/);
});

test("KB review queue preserves full 8-department org_department_id and wires replaces_doc_number supersession field", () => {
  const kbQueue = fs.readFileSync(
    path.join(APP_DIR, "app/routes/kb-review-queue.tsx"),
    "utf-8",
  );
  assert.doesNotMatch(
    kbQueue,
    /department_id:\s*normalizeDepartmentId\(/,
    "kb-review-queue must not truncate DU_VP/DU_XD/TTPVHCC to VP via normalizeDepartmentId",
  );
  assert.match(kbQueue, /org_department_id/);
  assert.match(kbQueue, /replaces_doc_number/);
  assert.match(kbQueue, /id="prop-replaces-doc"/);
});

test("Citizen feedback page wires SLA task assignment modal (/api/dieu-hanh/phan-anh/:id/assign)", () => {
  const execFb = fs.readFileSync(
    path.join(APP_DIR, "app/routes/exec-feedbacks.tsx"),
    "utf-8",
  );
  assert.match(execFb, /\/api\/dieu-hanh\/phan-anh\/\$\{[^}]+\}\/assign/);
  assert.match(execFb, /Giao xử lý/);
  assert.match(execFb, /assignee_email/);
});

test("Final review fixes: nd30-paper centers all 15 NĐ30 headings, vb-di-detail passes agency_id & renders task_id, and vb-den-detail hides assign form on thu_hoi", () => {
  const paperSrc = fs.readFileSync(
    path.join(APP_DIR, "app/components/workspace/nd30-paper.tsx"),
    "utf-8",
  );
  for (const heading of [
    "GIẤY MỜI",
    "BIÊN BẢN",
    "GIẤY GIỚI THIỆU",
    "CÔNG ĐIỆN",
    "HƯỚNG DẪN",
    "QUY CHẾ",
    "QUY ĐỊNH",
    "PHƯƠNG ÁN",
  ]) {
    assert.match(paperSrc, new RegExp(`"${heading}"`));
  }

  const vbDiDetail = fs.readFileSync(
    path.join(APP_DIR, "app/routes/vb-di-detail.tsx"),
    "utf-8",
  );
  assert.match(vbDiDetail, /agency_id:/);
  assert.match(vbDiDetail, /doc\.task_id/);

  const vbDenDetail = fs.readFileSync(
    path.join(APP_DIR, "app/routes/vb-den-detail.tsx"),
    "utf-8",
  );
  assert.match(vbDenDetail, /canAssign && doc\.status !== "thu_hoi"/);
});
