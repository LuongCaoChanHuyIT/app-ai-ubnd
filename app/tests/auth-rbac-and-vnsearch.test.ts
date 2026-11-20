import assert from "node:assert/strict";
import test from "node:test";

import {
  canApproveDocRequests,
  canManageDepartmentTasks,
  canManageOfficialDocs,
} from "../app/lib/m06-m07-helpers.ts";
import {
  clearAuthSession,
  getActiveAuthToken,
  parseServerCookies,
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

test("isSafeHttpUrl allows http/https and rejects javascript/data schemes", () => {
  assert.equal(isSafeHttpUrl("https://vbpl.vn/tw/Pages/home.aspx"), true);
  assert.equal(isSafeHttpUrl("http://chinhphu.vn/van-ban"), true);
  assert.equal(isSafeHttpUrl(""), false);
  assert.equal(isSafeHttpUrl("javascript:alert(1)"), false);
  assert.equal(isSafeHttpUrl("data:text/html,<script>alert(1)</script>"), false);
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
