import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { ND30_CLIENT_CATALOG } from "../app/lib/nd30-paper-helpers.ts";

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

  const backendEngine = fs.readFileSync(
    path.resolve(import.meta.dirname, "../../backend/services/nd30_engine.py"),
    "utf8",
  );
  for (const slug of KN_SLUGS) {
    assert.ok(backendEngine.includes(`"${slug}"`), `nd30_engine.py missing ${slug}`);
  }
});
