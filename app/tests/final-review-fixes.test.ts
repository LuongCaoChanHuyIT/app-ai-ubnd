import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import * as m06Helpers from "../app/lib/m06-m07-helpers.ts";

const APP_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

test("Final Review Fix #4 & #14: vb-soan-thao-editor redirects unknown :docSlug (302 via SSR loader) and flushes dirty edits before export/publish + debounced autosave", async () => {
  const editorSrc = fs.readFileSync(
    path.join(APP_DIR, "app/routes/vb-soan-thao-editor.tsx"),
    "utf-8",
  );
  // 1. Must export an SSR loader that redirects unknown :docSlug to /van-ban/soan-thao (302)
  assert.match(editorSrc, /export async function loader\(/);
  assert.match(editorSrc, /redirect\("\/van-ban\/soan-thao",\s*302\)/);

  // 2. Must mark unsaved/dirty on DocumentPaperSheet change + debounce autosave + await persistChanges before export-docx and publish-outgoing
  assert.match(editorSrc, /setSaveStatus\("unsaved"\)/);
  assert.match(editorSrc, /setTimeout\(\(\)\s*=>\s*\{\s*void persistChanges/);
  assert.match(
    editorSrc,
    /async function handleExportDocx[\s\S]*?await persistChanges\(title,\s*content\)[\s\S]*?export-docx/,
  );
  assert.match(
    editorSrc,
    /async function handlePublishOutgoing[\s\S]*?await persistChanges\(title,\s*content\)[\s\S]*?publish-outgoing/,
  );

  // 3. Also verify live SSR HTTP 302 redirect on unknown :docSlug when authenticated
  const serverBuildUrl = new URL("../build/server/index.js", import.meta.url);
  if (!fs.existsSync(serverBuildUrl)) {
    execFileSync("npm", ["run", "build"], { cwd: APP_DIR, stdio: "inherit" });
  }
  const prevBase = process.env.API_BASE_URL;
  let mockBe: http.Server | null = null;
  let ssrSrv: http.Server | null = null;
  try {
    mockBe = http.createServer((req, res) => {
      const u = req.url ?? "/";
      res.writeHead(200, { "Content-Type": "application/json" });
      if (u.startsWith("/api/auth/me")) {
        res.end(
          JSON.stringify({
            user: {
              id: 1,
              email: "tsh.co@tshorg.vn",
              full_name: "Admin",
              position: "Chủ sở hữu",
              role: "owner",
              rbac_role: "super_admin",
              agency_id: "UBND",
              department_id: "VP",
              private_repo_access: true,
              can_manage_docs: true,
              can_approve_doc_requests: true,
              can_manage_tasks: true,
              active: true,
              created_at: "",
            },
            tenant_slug: "default",
            commune_name: "Phường Chợ Quán",
          }),
        );
        return;
      }
      res.end(
        JSON.stringify({
          commune_name: "Phường Chợ Quán",
          active_tenant_slug: "default",
          available_tenants: [{ slug: "default", commune_name: "Phường Chợ Quán" }],
          departments: [],
          demo_accounts: [],
          notifications: [],
          unread_count: 0,
        }),
      );
    });
    await new Promise<void>((r) => mockBe!.listen(0, "127.0.0.1", () => r()));
    const bePort = (mockBe.address() as { port: number }).port;
    process.env.API_BASE_URL = `http://127.0.0.1:${bePort}`;
    // @ts-expect-error untyped ESM SSR handler
    const { default: ssrHandler } = await import("../api/ssr.js");
    ssrSrv = http.createServer(ssrHandler);
    await new Promise<void>((r) => ssrSrv!.listen(0, "127.0.0.1", () => r()));
    const ssrPort = (ssrSrv.address() as { port: number }).port;

    const badSlugRes = await fetch(
      `http://127.0.0.1:${ssrPort}/van-ban/soan-thao/khong-ton-tai`,
      {
        redirect: "manual",
        headers: { Cookie: "ubnd_auth_token=valid.tok" },
      },
    );
    assert.equal(badSlugRes.status, 302);
    assert.equal(badSlugRes.headers.get("location"), "/van-ban/soan-thao");
  } finally {
    if (prevBase === undefined) delete process.env.API_BASE_URL;
    else process.env.API_BASE_URL = prevBase;
    if (ssrSrv) await new Promise<void>((r) => ssrSrv!.close(() => r()));
    if (mockBe) await new Promise<void>((r) => mockBe!.close(() => r()));
  }
});

test("Final Review Fix #8 & #12: ward_admin / agency_leader are not department-locked, 8 ward departments stay intact, and tenant switching is restricted to super_admin", () => {
  const isLocked = (m06Helpers as any).isDepartmentLockedForUser;
  assert.equal(typeof isLocked, "function", "isDepartmentLockedForUser must be exported");
  assert.equal(isLocked({ role: "officer", rbac_role: "ward_admin" }), false);
  assert.equal(isLocked({ role: "officer", rbac_role: "agency_leader" }), false);
  assert.equal(isLocked({ role: "officer", rbac_role: "specialist" }), true);
  assert.equal(
    m06Helpers.resolveEffectiveDepartmentForUser("KT", {
      role: "officer",
      rbac_role: "ward_admin",
      department_id: "VP",
    } as any),
    "KT",
  );

  const layoutSrc = fs.readFileSync(
    path.join(APP_DIR, "app/routes/workspace-layout.tsx"),
    "utf-8",
  );
  assert.match(layoutSrc, /isDepartmentLockedForUser\(verifiedUser\)/);

  const shellSrc = fs.readFileSync(
    path.join(APP_DIR, "app/components/layout/workspace-shell.tsx"),
    "utf-8",
  );
  assert.match(shellSrc, /canSwitchTenants/);
  assert.doesNotMatch(shellSrc, /isClonedTenant && showAdminItems/);

  const adminWardSrc = fs.readFileSync(
    path.join(APP_DIR, "app/routes/admin-ward.tsx"),
    "utf-8",
  );
  assert.match(adminWardSrc, /canSwitchTenants/);
  assert.match(adminWardSrc, /w\.officer_count/);

  const adminOfficersSrc = fs.readFileSync(
    path.join(APP_DIR, "app/routes/admin-officers.tsx"),
    "utf-8",
  );
  assert.match(adminOfficersSrc, /id="off-new-password"/);
  assert.match(adminOfficersSrc, /Chọn trạng thái tài khoản/);
});
