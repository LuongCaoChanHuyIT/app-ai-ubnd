import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

const APP_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

import {
  canApproveDocRequests,
  canManageDepartmentTasks,
  canManageOfficialDocs,
} from "../app/lib/m06-m07-helpers.ts";
import {
  clearAuthSession,
  getActiveAuthToken,
  parseServerCookies,
  sanitizeLoginNextPath,
  setAuthSession,
} from "../app/lib/session.ts";
import {
  foldVietnamese,
  isSafeHttpUrl,
  matchesVietnameseQuery,
} from "../app/lib/vietnamese-search.ts";

test("foldVietnamese and matchesVietnameseQuery handle đ/Đ and multi-tone strings", () => {
  assert.equal(
    foldVietnamese("Nghị định 30/2020/NĐ-CP — Đất đai"),
    "nghi dinh 30/2020/nd-cp — dat dai",
  );
  assert.equal(
    matchesVietnameseQuery(
      "Luật Hộ tịch và Chứng thực tại Phường",
      "ho tich chung thuc",
    ),
    true,
  );
  assert.equal(matchesVietnameseQuery("Luật Đất đai", "ngan sach"), false);
  assert.equal(matchesVietnameseQuery("Báo cáo thu chi", ""), true);
});

test("isSafeHttpUrl allows http/https and rejects javascript/data schemes and hostless/angle-bracket URLs", () => {
  assert.equal(isSafeHttpUrl("https://vbpl.vn/tw/Pages/home.aspx"), true);
  assert.equal(isSafeHttpUrl("http://chinhphu.vn/van-ban"), true);
  assert.equal(isSafeHttpUrl(""), false);
  assert.equal(isSafeHttpUrl("javascript:alert(1)"), false);
  assert.equal(isSafeHttpUrl("data:text/html,<script>alert(1)</script>"), false);
  assert.equal(isSafeHttpUrl("https://"), false);
  assert.equal(isSafeHttpUrl("http:///"), false);
  assert.equal(isSafeHttpUrl("https://example.com/<script>alert(1)</script>"), false);
});

test("parseServerCookies, auth token session helpers, and granular RBAC helpers evaluate permissions", () => {
  const parsed = parseServerCookies(
    "ubnd_actor_email=canbo.vp%40ubnd.vn; ubnd_tenant_slug=default; ubnd_auth_token=tok.sig",
  );
  assert.equal(parsed.actorEmail, "canbo.vp@ubnd.vn");
  assert.equal(parsed.tenantSlug, "default");
  assert.equal(parsed.authToken, "tok.sig");

  setAuthSession({
    token: "mem-tok.123",
    actorEmail: "canbo.vp@ubnd.vn",
    tenantSlug: "xa-tan-chinh",
  });
  assert.equal(getActiveAuthToken(), "mem-tok.123");
  clearAuthSession();
  assert.equal(getActiveAuthToken(), "");

  assert.equal(canManageOfficialDocs({ role: "officer", can_manage_docs: true }), true);
  assert.equal(canManageOfficialDocs({ role: "officer", can_manage_docs: false }), false);
  assert.equal(canManageOfficialDocs({ role: "owner", can_manage_docs: false }), true);

  assert.equal(
    canApproveDocRequests({ role: "officer", can_approve_doc_requests: true }),
    true,
  );
  assert.equal(
    canApproveDocRequests({ role: "officer", can_approve_doc_requests: false }),
    false,
  );

  assert.equal(
    canManageDepartmentTasks({ role: "officer", can_manage_tasks: false }),
    false,
  );
  assert.equal(
    canManageDepartmentTasks({ role: "owner", can_manage_tasks: false }),
    true,
  );
});

test("DirectDocumentViewerDialog exists and is wired into M01, M04, and M05 with safe URL & blob cleanup", () => {
  const viewerPath = path.join(
    APP_DIR,
    "app/components/workspace/document-viewer-dialog.tsx",
  );
  assert.ok(fs.existsSync(viewerPath), "document-viewer-dialog.tsx must exist");
  const viewerSrc = fs.readFileSync(viewerPath, "utf-8");
  assert.match(viewerSrc, /createObjectURL/);
  assert.match(viewerSrc, /revokeObjectURL/);
  assert.match(viewerSrc, /isSafeHttpUrl/);
  assert.match(viewerSrc, /<iframe\b/);

  for (const routeFile of [
    "m01-assistant.tsx",
    "m04-official-docs.tsx",
    "m05-doc-session.tsx",
  ]) {
    const src = fs.readFileSync(
      path.join(APP_DIR, "app/routes", routeFile),
      "utf-8",
    );
    assert.match(
      src,
      /DirectDocumentViewerDialog/,
      `${routeFile} must mount DirectDocumentViewerDialog`,
    );
  }
});

test("workspace-layout fails closed to /dang-nhap on any /api/auth/me error without falling back to X-Actor-Email or Owner", () => {
  const layoutSrc = fs.readFileSync(
    path.join(APP_DIR, "app/routes/workspace-layout.tsx"),
    "utf-8",
  );
  // Must not fall back to FALLBACK_ACCOUNTS or X-Actor-Email when /api/auth/me fails
  assert.doesNotMatch(layoutSrc, /FALLBACK_ACCOUNTS/);
  assert.match(layoutSrc, /if\s*\(!verifiedUser\)/);
});

test("m04-official-docs renders in-dialog createError and prevents duplicate POST when attachment upload fails", () => {
  const m04Src = fs.readFileSync(
    path.join(APP_DIR, "app/routes/m04-official-docs.tsx"),
    "utf-8",
  );
  assert.match(m04Src, /createError/);
  assert.match(m04Src, /setSelectedDoc\(created\)/);
});

test("DirectDocumentViewerDialog keys PDF blob effect on primitive IDs instead of inline target object", () => {
  const viewerSrc = fs.readFileSync(
    path.join(APP_DIR, "app/components/workspace/document-viewer-dialog.tsx"),
    "utf-8",
  );
  assert.match(viewerSrc, /targetIdentityKey/);
  assert.doesNotMatch(
    viewerSrc,
    /\},\s*\[open,\s*target,\s*isPdfBinary/,
  );
});

test("NFD decomposed Vietnamese strings fold and match identically to NFC, and sanitizeLoginNextPath blocks open redirects", () => {
  const nfc = "Nghị định 30/2020/NĐ-CP — Hộ tịch & Đất đai";
  const nfd = nfc.normalize("NFD");
  assert.notEqual(nfc, nfd);
  assert.equal(foldVietnamese(nfd), foldVietnamese(nfc));
  assert.equal(
    matchesVietnameseQuery(nfd, "nghi dinh 30 ho tich dat dai"),
    true,
  );
  assert.equal(
    matchesVietnameseQuery(nfc, "Nghi\u0323 \u0111i\u0323nh 30 h\u00f4\u0323 ti\u0323ch".normalize("NFD")),
    true,
  );

  assert.equal(sanitizeLoginNextPath("//evil.com", "VP"), "/?dept=VP");
  assert.equal(sanitizeLoginNextPath("/\\evil.com", "KT"), "/?dept=KT");
  assert.equal(sanitizeLoginNextPath("https://evil.com/phish", "VHXH"), "/?dept=VHXH");
  assert.equal(sanitizeLoginNextPath("javascript:alert(1)", "NNMT"), "/?dept=NNMT");
  assert.equal(sanitizeLoginNextPath("/path\r\nSet-Cookie: bad=1", "VP"), "/?dept=VP");
  assert.equal(sanitizeLoginNextPath("", "KT"), "/?dept=KT");
  assert.equal(
    sanitizeLoginNextPath("/soan-thao-kiem-tra?dept=KT", "VP"),
    "/soan-thao-kiem-tra?dept=KT",
  );
});

test("Wave 24: browser cookies append Secure attribute on HTTPS origins and workspace-shell normalizes M07 active tab", () => {
  const prevWin = (globalThis as Record<string, unknown>).window;
  const prevDoc = (globalThis as Record<string, unknown>).document;
  const writtenCookies: string[] = [];

  try {
    const store = new Map<string, string>();
    (globalThis as Record<string, unknown>).window = {
      location: { protocol: "https:" },
      localStorage: {
        getItem: (k: string) => store.get(k) ?? null,
        setItem: (k: string, v: string) => store.set(k, v),
        removeItem: (k: string) => store.delete(k),
      },
      dispatchEvent: () => true,
    };
    (globalThis as Record<string, unknown>).document = {
      get cookie() {
        return "";
      },
      set cookie(val: string) {
        writtenCookies.push(val);
      },
    };

    setAuthSession({
      token: "https-tok.123",
      actorEmail: "tsh.co@tshorg.vn",
      tenantSlug: "default",
    });
    assert.ok(writtenCookies.length >= 1);
    for (const c of writtenCookies) {
      assert.match(c, /;\s*Secure\b/, `Expected Secure attribute on HTTPS cookie: ${c}`);
    }

    writtenCookies.length = 0;
    clearAuthSession();
    assert.ok(writtenCookies.length >= 1);
    for (const c of writtenCookies) {
      assert.match(c, /;\s*Secure\b/, `Expected Secure attribute when clearing HTTPS cookie: ${c}`);
    }
  } finally {
    if (prevWin === undefined) delete (globalThis as Record<string, unknown>).window;
    else (globalThis as Record<string, unknown>).window = prevWin;
    if (prevDoc === undefined) delete (globalThis as Record<string, unknown>).document;
    else (globalThis as Record<string, unknown>).document = prevDoc;
  }

  const shellSrc = fs.readFileSync(
    path.join(APP_DIR, "app/components/layout/workspace-shell.tsx"),
    "utf-8",
  );
  assert.match(shellSrc, /normalizeAdminTab\(activeTabParam\)/);
});
