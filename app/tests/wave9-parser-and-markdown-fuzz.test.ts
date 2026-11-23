import assert from "node:assert/strict";
import test from "node:test";
import {
  parseInlineSpans,
  parseMarkdownBlocks,
} from "../app/lib/markdown-helpers.ts";
import { parseNd30PreviewSections } from "../app/lib/nd30-paper-helpers.ts";

function mulberry32(seed: number) {
  let a = seed >>> 0;
  return function () {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

test("parseNd30PreviewSections splits long Số: symbol line from place/date even when separated by only 1-2 spaces or unnumbered dots", () => {
  const longSymbolDoc = [
    "ỦY BAN NHÂN DÂN                 CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM",
    "PHƯỜNG NGUYỄN THÁI BÌNH TRUNG TÂM Độc lập - Tự do - Hạnh phúc",
    "Số: 1285/2026/UBND-VHXH Nguyễn Thái Bình, ngày 23 tháng 11 năm 2026",
    "",
    "CÔNG VĂN",
    "V/v rà soát chế độ chính sách cuối năm",
    "",
    "1. Đề nghị các tổ dân phố lập danh sách đúng hạn.",
  ].join("\n");

  const parsed = parseNd30PreviewSections(longSymbolDoc);
  assert.equal(parsed.hasStructuredHeader, true);
  assert.equal(parsed.symbolLine, "Số: 1285/2026/UBND-VHXH");
  assert.equal(
    parsed.datePlaceLine,
    "Nguyễn Thái Bình, ngày 23 tháng 11 năm 2026",
  );

  // Also handle placeholder dots in date ("ngày ... tháng 11 năm 2026")
  const dottedDateDoc = [
    "ỦY BAN NHÂN DÂN                 CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM",
    "PHƯỜNG HÒA XUÂN                 Độc lập - Tự do - Hạnh phúc",
    "Số: .../QĐ-UBND Hòa Xuân, ngày ... tháng 11 năm 2026",
    "",
    "QUYẾT ĐỊNH",
  ].join("\n");
  const parsedDotted = parseNd30PreviewSections(dottedDateDoc);
  assert.equal(parsedDotted.symbolLine, "Số: .../QĐ-UBND");
  assert.equal(parsedDotted.datePlaceLine, "Hòa Xuân, ngày ... tháng 11 năm 2026");
});

test("Seeded property fuzzing (seed=20261132) on parseMarkdownBlocks & parseInlineSpans: zero ReDoS, unclosed fences safe, and raw HTML/script stays literal text", () => {
  // 1. Adversarial XSS / HTML / unclosed markdown payloads stay inert plain text in spans
  const xssPayloads = [
    "<script>alert('xss')</script>",
    "**<img src=x onerror=alert(1)>**",
    "```js\nunclosed code fence without closing backticks\n<svg onload=alert(1)>",
    "| Cột 1 | Cột 2 |\n| --- | --- |\n| `<script>` | **Đậm *nghiêng* lồng** |",
    "*".repeat(4000) + " văn bản dài " + "`".repeat(2000),
  ];

  for (const payload of xssPayloads) {
    const t0 = performance.now();
    const blocks = parseMarkdownBlocks(payload);
    const dt = performance.now() - t0;
    assert.ok(dt < 250, `Markdown parser took ${dt.toFixed(1)}ms on adversarial input`);
    assert.ok(Array.isArray(blocks) && blocks.length >= 1);
  }

  // Verify raw <script> text is preserved verbatim in span.text (for safe React text-node escaping, never parsed as HTML)
  const scriptBlocks = parseMarkdownBlocks("<script>alert('xss')</script>");
  assert.equal(scriptBlocks[0]?.type, "paragraph");
  assert.equal(scriptBlocks[0]?.spans[0]?.text, "<script>alert('xss')</script>");

  // 2. Deterministic PRNG fuzzing (100 random multi-line documents)
  const rand = mulberry32(20261132);
  const tokens = [
    "# ",
    "### ",
    "- ",
    "1. ",
    "1.2) ",
    "> ",
    "---\n",
    "```sql\n",
    "\n```\n",
    "| A | B |\n|---|---|\n",
    "**in đậm** ",
    "*in nghiêng* ",
    "`mã_lệnh` ",
    "Nghị định 30/2020/NĐ-CP ",
    "\n",
  ];

  for (let iter = 0; iter < 100; iter++) {
    let doc = "";
    const parts = 5 + Math.floor(rand() * 30);
    for (let j = 0; j < parts; j++) {
      doc += tokens[Math.floor(rand() * tokens.length)];
    }
    const blocks = parseMarkdownBlocks(doc);
    assert.ok(Array.isArray(blocks));
    const parsedNd30 = parseNd30PreviewSections(doc);
    assert.equal(typeof parsedNd30.hasStructuredHeader, "boolean");
    const spans = parseInlineSpans(doc.split("\n")[0] ?? "");
    assert.ok(spans.length >= 1);
  }
});
