import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const APP_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

test("app.css defines Vietnamese civic tokens, View Transition recipes, reduced-motion guard, and drops unused Geist CSS", () => {
  const css = fs.readFileSync(path.join(APP_DIR, "app/app.css"), "utf-8");
  assert.doesNotMatch(css, /@fontsource-variable\/geist/);
  assert.doesNotMatch(css, /transition\s*:\s*all/);
  assert.match(css, /#0C1E35/i);
  assert.match(css, /#1B4D89/i);
  assert.match(css, /#B45309/i);
  assert.match(css, /#FCFBF7/i);
  assert.match(css, /--font-serif/);
  assert.match(css, /\.nav-active-pill/);
  assert.match(css, /prefers-reduced-motion:\s*reduce/);
});

test("root.tsx loads Be Vietnam Pro + Noto Serif with display=swap, sets theme-color, and localizes ErrorBoundary", () => {
  const rootSrc = fs.readFileSync(path.join(APP_DIR, "app/root.tsx"), "utf-8");
  assert.match(rootSrc, /Be\+Vietnam\+Pro/);
  assert.match(rootSrc, /Noto\+Serif/);
  assert.match(rootSrc, /display=swap/);
  assert.match(rootSrc, /name="theme-color"\s+content="#0C1E35"/);
  assert.doesNotMatch(rootSrc, /Oops!|An unexpected error occurred\./);
  assert.match(rootSrc, /Quay về trang làm việc chính/);
});
