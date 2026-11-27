import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import http from "node:http";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { proxyApiRequest } from "../app/routes/api-proxy.ts";
import {
  shouldRevalidateM04,
  shouldRevalidateM07,
  shouldRevalidateWorkspaceLayout,
} from "../app/lib/route-revalidation.ts";

function startServer(
  handler: http.RequestListener,
): Promise<{ server: http.Server; baseUrl: string }> {
  return new Promise((resolve) => {
    const server = http.createServer(handler);
    server.listen(0, "127.0.0.1", () => {
      const addr = server.address() as { port: number };
      resolve({ server, baseUrl: `http://127.0.0.1:${addr.port}` });
    });
  });
}

function closeServer(server: http.Server): Promise<void> {
  return new Promise((resolve) => server.close(() => resolve()));
}

test("shouldRevalidate contracts across workspace-layout, m04-official-docs, and m07-admin handle missing ?dept=VP, tabs, and explicit revalidate", () => {
  const mkArgs = (
    currentHref: string,
    nextHref: string,
    formMethod?: string,
    defaultVal = true,
  ) =>
    ({
      currentUrl: new URL(currentHref),
      nextUrl: new URL(nextHref),
      formMethod,
      defaultShouldRevalidate: defaultVal,
    }) as any;

  // 1. Identical href (explicit revalidator.revalidate()) -> true
  for (const fn of [
    shouldRevalidateWorkspaceLayout,
    shouldRevalidateM04,
    shouldRevalidateM07,
  ]) {
    assert.equal(
      fn(
        mkArgs(
          "http://127.0.0.1:3000/nguon-van-ban?dept=VP",
          "http://127.0.0.1:3000/nguon-van-ban?dept=VP",
          undefined,
          false,
        ),
      ),
      true,
    );
  }

  // 2. Pure ?tab= change when explicit ?dept=VP is preserved on both URLs -> false
  assert.equal(
    shouldRevalidateWorkspaceLayout(
      mkArgs(
        "http://127.0.0.1:3000/quan-tri-he-thong?dept=VP&tab=users",
        "http://127.0.0.1:3000/quan-tri-he-thong?dept=VP&tab=connectors",
      ),
    ),
    false,
  );
  assert.equal(
    shouldRevalidateM04(
      mkArgs(
        "http://127.0.0.1:3000/nguon-van-ban?dept=VP&tab=docs",
        "http://127.0.0.1:3000/nguon-van-ban?dept=VP&tab=requests",
      ),
    ),
    false,
  );
  assert.equal(
    shouldRevalidateM07(
      mkArgs(
        "http://127.0.0.1:3000/quan-tri-he-thong?dept=VP&tab=users",
        "http://127.0.0.1:3000/quan-tri-he-thong?dept=VP&tab=tenants",
      ),
    ),
    false,
  );

  // 3. Dropping ?dept=VP (/nguon-van-ban?dept=VP -> /nguon-van-ban?tab=requests) MUST revalidate (true)
  for (const fn of [
    shouldRevalidateWorkspaceLayout,
    shouldRevalidateM04,
    shouldRevalidateM07,
  ]) {
    assert.equal(
      fn(
        mkArgs(
          "http://127.0.0.1:3000/nguon-van-ban?dept=VP",
          "http://127.0.0.1:3000/nguon-van-ban?tab=requests",
        ),
      ),
      true,
    );
    // Changing ?dept=VP -> ?dept=KT -> true
    assert.equal(
      fn(
        mkArgs(
          "http://127.0.0.1:3000/nguon-van-ban?dept=VP",
          "http://127.0.0.1:3000/nguon-van-ban?dept=KT",
        ),
      ),
      true,
    );
  }

  // 4. ?q= or ?tier= change on m04-official-docs -> true
  assert.equal(
    shouldRevalidateM04(
      mkArgs(
        "http://127.0.0.1:3000/nguon-van-ban?dept=VP&q=",
        "http://127.0.0.1:3000/nguon-van-ban?dept=VP&q=nghi+dinh+30",
      ),
    ),
    true,
  );
  assert.equal(
    shouldRevalidateM04(
      mkArgs(
        "http://127.0.0.1:3000/nguon-van-ban?dept=VP",
        "http://127.0.0.1:3000/nguon-van-ban?dept=VP&tier=kho_rieng",
      ),
    ),
    true,
  );

  // 5. Non-GET formMethod -> delegates to defaultShouldRevalidate
  assert.equal(
    shouldRevalidateWorkspaceLayout(
      mkArgs(
        "http://127.0.0.1:3000/?dept=VP",
        "http://127.0.0.1:3000/?dept=VP",
        "POST",
        false,
      ),
    ),
    false,
  );
});

test("SSR runtime (api/ssr.js): unauthenticated redirect, fail-closed /api/auth/me 401/404 cookie clear, officer ?dept= lock, and login ?next= open-redirect block", async () => {
  const prevApiBase = process.env.API_BASE_URL;
  let meMode: "ok_officer_vhxh" | "ok_owner" | "err_401" | "err_404" =
    "err_401";

  const mockBackend = await startServer((req, res) => {
    const url = req.url ?? "/";
    if (url.startsWith("/api/auth/me")) {
      if (meMode === "err_401") {
        res.writeHead(401, { "Content-Type": "application/json" });
        res.end(JSON.stringify({ detail: "Expired token" }));
        return;
      }
      if (meMode === "err_404") {
        res.writeHead(404, { "Content-Type": "application/json" });
        res.end(JSON.stringify({ detail: "Tenant missing" }));
        return;
      }
      const user =
        meMode === "ok_officer_vhxh"
          ? {
              id: 4,
              email: "canbo.vhxh@ubnd.vn",
              full_name: "Lê Hoàng Nam",
              position: "Công chức VHXH",
              role: "officer",
              department_id: "VHXH",
              private_repo_access: true,
              can_manage_docs: false,
              can_approve_doc_requests: false,
              can_manage_tasks: false,
              active: true,
              created_at: "",
            }
          : {
              id: 1,
              email: "tsh.co@tshorg.vn",
              full_name: "Quản trị viên",
              position: "Chủ sở hữu",
              role: "owner",
              department_id: "VP",
              private_repo_access: true,
              can_manage_docs: true,
              can_approve_doc_requests: true,
              can_manage_tasks: true,
              active: true,
              created_at: "",
            };
      res.writeHead(200, { "Content-Type": "application/json" });
      res.end(
        JSON.stringify({
          user,
          tenant_slug: "default",
          commune_name: "UBND Phường Trung Tâm",
        }),
      );
      return;
    }

    if (url.startsWith("/api/bootstrap")) {
      res.writeHead(200, { "Content-Type": "application/json" });
      res.end(
        JSON.stringify({
          commune_name: "UBND Phường Trung Tâm",
          active_tenant_slug: "default",
          available_tenants: [
            { slug: "default", commune_name: "UBND Phường Trung Tâm" },
          ],
          departments: [],
          demo_accounts: [],
        }),
      );
      return;
    }

    res.writeHead(200, { "Content-Type": "application/json" });
    res.end(JSON.stringify({ documents: [], requests: [] }));
  });

  let ssr: { server: http.Server; baseUrl: string } | null = null;
  try {
    process.env.API_BASE_URL = mockBackend.baseUrl;
    const serverBuildUrl = new URL("../build/server/index.js", import.meta.url);
    if (!fs.existsSync(serverBuildUrl)) {
      const appRoot = fileURLToPath(new URL("..", import.meta.url));
      execFileSync("npm", ["run", "build"], { cwd: appRoot, stdio: "inherit" });
    }
    // @ts-expect-error untyped ESM SSR handler
    const { default: ssrHandler } = await import("../api/ssr.js");
    ssr = await startServer(ssrHandler);

    // 1. Unauthenticated request -> 302 to /dang-nhap?next=...
    const unauthRes = await fetch(`${ssr.baseUrl}/soan-thao-kiem-tra?dept=KT`, {
      redirect: "manual",
    });
    assert.equal(unauthRes.status, 302);
    assert.equal(
      unauthRes.headers.get("location"),
      "/dang-nhap?next=%2Fsoan-thao-kiem-tra%3Fdept%3DKT",
    );

    // 2. Fail-closed on /api/auth/me 401 -> clears ubnd_auth_token cookie (and honors X-Forwarded-Proto: https)
    meMode = "err_401";
    const fail401 = await fetch(`${ssr.baseUrl}/?dept=VP`, {
      redirect: "manual",
      headers: {
        Cookie: "ubnd_auth_token=bad.tok; ubnd_tenant_slug=default",
        "X-Forwarded-Proto": "https",
      },
    });
    assert.equal(fail401.status, 302);
    assert.equal(fail401.headers.get("location"), "/dang-nhap?next=%2F%3Fdept%3DVP");
    const cookies401 = fail401.headers.getSetCookie().join(" | ");
    assert.match(cookies401, /ubnd_auth_token=;\s*Path=\/;\s*Max-Age=0/i);
    assert.match(cookies401, /;\s*Secure\b/);

    // 3. Fail-closed on /api/auth/me 404 (deleted/unknown tenant) -> also resets ubnd_tenant_slug=default
    meMode = "err_404";
    const fail404 = await fetch(`${ssr.baseUrl}/?dept=VP`, {
      redirect: "manual",
      headers: { Cookie: "ubnd_auth_token=tok.1; ubnd_tenant_slug=ghost-tenant" },
    });
    assert.equal(fail404.status, 302);
    const cookies404 = fail404.headers.getSetCookie().join(" | ");
    assert.match(cookies404, /ubnd_tenant_slug=default/i);

    // 4. Officer in VHXH tampering ?dept=KT&filterDept=VP -> locked to ?dept=VHXH without filterDept
    meMode = "ok_officer_vhxh";
    const lockRes = await fetch(
      `${ssr.baseUrl}/nguon-van-ban?dept=KT&filterDept=VP`,
      {
        redirect: "manual",
        headers: { Cookie: "ubnd_auth_token=valid.vhxh.tok" },
      },
    );
    assert.equal(lockRes.status, 302);
    assert.equal(lockRes.headers.get("location"), "/nguon-van-ban?dept=VHXH");

    // 5. Authenticated user hitting /dang-nhap?next=/\evil.com -> safe fallback /?dept=VP
    meMode = "ok_owner";
    const loginEvil = await fetch(
      `${ssr.baseUrl}/dang-nhap?next=${encodeURIComponent("/\\evil.com")}`,
      {
        redirect: "manual",
        headers: { Cookie: "ubnd_auth_token=valid.owner.tok" },
      },
    );
    assert.equal(loginEvil.status, 302);
    assert.equal(loginEvil.headers.get("location"), "/?dept=VP");
  } finally {
    if (prevApiBase === undefined) {
      delete process.env.API_BASE_URL;
    } else {
      process.env.API_BASE_URL = prevApiBase;
    }
    if (ssr) {
      await closeServer(ssr.server);
    }
    await closeServer(mockBackend.server);
  }
});

test("proxyApiRequest preserves multiple upstream Set-Cookie headers containing Expires commas intact", async () => {
  const prevApiBase = process.env.API_BASE_URL;
  const upstream = await startServer((_req, res) => {
    res.writeHead(200, [
      ["Content-Type", "application/json"],
      [
        "Set-Cookie",
        "ubnd_auth_token=tok.abc; Path=/; Expires=Wed, 21 Oct 2026 07:28:00 GMT; HttpOnly",
      ],
      [
        "Set-Cookie",
        "ubnd_tenant_slug=default; Path=/; Expires=Wed, 21 Oct 2026 07:28:00 GMT; SameSite=Lax",
      ],
      ["X-Content-Type-Options", "nosniff"],
      ["Content-Security-Policy", "default-src 'none'"],
      ["Cache-Control", "no-store"],
      ["X-Frame-Options", "SAMEORIGIN"],
      ["Referrer-Policy", "strict-origin-when-cross-origin"],
    ]);
    res.end(JSON.stringify({ ok: true }));
  });

  process.env.API_BASE_URL = upstream.baseUrl;
  try {
    const res = await proxyApiRequest(
      new Request("http://localhost:3000/api/auth/login", { method: "POST" }),
    );
    assert.equal(res.status, 200);
    const cookies = res.headers.getSetCookie();
    assert.equal(cookies.length, 2);
    assert.match(cookies[0], /^ubnd_auth_token=tok\.abc/);
    assert.match(cookies[1], /^ubnd_tenant_slug=default/);
    assert.equal(res.headers.get("x-content-type-options"), "nosniff");
    assert.equal(res.headers.get("content-security-policy"), "default-src 'none'");
    assert.equal(res.headers.get("cache-control"), "no-store");
    assert.equal(res.headers.get("x-frame-options"), "SAMEORIGIN");
    assert.equal(
      res.headers.get("referrer-policy"),
      "strict-origin-when-cross-origin",
    );
  } finally {
    if (prevApiBase === undefined) {
      delete process.env.API_BASE_URL;
    } else {
      process.env.API_BASE_URL = prevApiBase;
    }
    await closeServer(upstream.server);
  }
});
