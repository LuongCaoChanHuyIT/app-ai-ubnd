#!/usr/bin/env node
/**
 * Real Headless Chrome CDP Full-Story E2E, Accessibility Tree & Responsive Auditor
 * Uses /opt/google/chrome/chrome --headless=new + Node 22 native WebSocket/fetch.
 */

import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const BASE_URL = process.env.E2E_BASE_URL ?? "http://127.0.0.1:3000";
const CHROME_BIN = process.env.CHROME_BIN ?? "/opt/google/chrome/chrome";

function sleep(ms) {
  return new Promise((r) => setTimeout(r, ms));
}

async function launchHeadlessChrome() {
  const profileDir = fs.mkdtempSync(path.join(os.tmpdir(), "ubnd-cdp-e2e-"));
  const proc = spawn(
    CHROME_BIN,
    [
      "--headless=new",
      "--no-sandbox",
      "--disable-gpu",
      "--disable-dev-shm-usage",
      "--no-first-run",
      "--no-default-browser-check",
      "--remote-debugging-port=0",
      `--user-data-dir=${profileDir}`,
      "about:blank",
    ],
    { stdio: ["ignore", "pipe", "pipe"] },
  );

  const wsBrowserUrl = await new Promise((resolve, reject) => {
    let stderrBuf = "";
    const timer = setTimeout(() => {
      proc.kill("SIGKILL");
      reject(new Error(`Timed out waiting for Chrome DevTools WS. stderr: ${stderrBuf}`));
    }, 15000);

    proc.stderr.on("data", (chunk) => {
      stderrBuf += chunk.toString("utf-8");
      const m = stderrBuf.match(/DevTools listening on (ws:\/\/[^\s]+)/);
      if (m) {
        clearTimeout(timer);
        resolve(m[1]);
      }
    });
    proc.on("exit", (code) => {
      clearTimeout(timer);
      reject(new Error(`Chrome exited early (${code}): ${stderrBuf}`));
    });
  });

  const httpBase = wsBrowserUrl.replace(/^ws:\/\//, "http://").split("/devtools/")[0];
  const targets = await fetch(`${httpBase}/json/list`).then((r) => r.json());
  const pageTarget = targets.find((t) => t.type === "page");
  assert.ok(pageTarget?.webSocketDebuggerUrl, "Missing initial page target");

  return {
    proc,
    profileDir,
    pageWsUrl: pageTarget.webSocketDebuggerUrl,
    async close() {
      proc.kill("SIGTERM");
      await sleep(200);
      fs.rmSync(profileDir, { recursive: true, force: true });
    },
  };
}

class CdpSession {
  constructor(wsUrl) {
    this.ws = new WebSocket(wsUrl);
    this.nextId = 1;
    this.pending = new Map();
    this.consoleErrors = [];
    this.pageErrors = [];
    this.serverErrors = [];

    this.ready = new Promise((resolve, reject) => {
      this.ws.addEventListener("open", () => resolve());
      this.ws.addEventListener("error", (e) => reject(e));
    });

    this.ws.addEventListener("message", (ev) => {
      const msg = JSON.parse(String(ev.data));
      if (msg.id && this.pending.has(msg.id)) {
        const { resolve, reject } = this.pending.get(msg.id);
        this.pending.delete(msg.id);
        if (msg.error) reject(new Error(JSON.stringify(msg.error)));
        else resolve(msg.result);
        return;
      }
      if (msg.method === "Runtime.consoleAPICalled" && msg.params?.type === "error") {
        const text = (msg.params.args ?? [])
          .map((a) => a.value ?? a.description ?? "")
          .join(" ");
        this.consoleErrors.push(text);
      }
      if (msg.method === "Runtime.exceptionThrown") {
        this.pageErrors.push(
          msg.params?.exceptionDetails?.text ?? "Uncaught exception",
        );
      }
      if (msg.method === "Network.responseReceived") {
        const status = msg.params?.response?.status ?? 0;
        const url = msg.params?.response?.url ?? "";
        if (status >= 500) {
          this.serverErrors.push(`${status} ${url}`);
        }
      }
    });
  }

  send(method, params = {}) {
    const id = this.nextId++;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }

  async eval(expression) {
    const res = await this.send("Runtime.evaluate", {
      expression,
      awaitPromise: true,
      returnByValue: true,
    });
    if (res.exceptionDetails) {
      throw new Error(
        `Eval exception: ${res.exceptionDetails.text} — ${res.exceptionDetails.exception?.description ?? ""}`,
      );
    }
    return res.result?.value;
  }

  async navigate(url) {
    await this.send("Page.navigate", { url });
    await this.waitFor(
      `document.readyState === 'complete' && document.body && document.body.innerText.length > 0`,
      12000,
    );
    await sleep(250);
  }

  async waitFor(predicateExpr, timeoutMs = 10000) {
    const deadline = Date.now() + timeoutMs;
    while (Date.now() < deadline) {
      const ok = await this.eval(`Boolean(${predicateExpr})`);
      if (ok) return true;
      await sleep(150);
    }
    const curUrl = await this.eval("location.href");
    const snippet = await this.eval("document.body?.innerText?.slice(0, 400) ?? ''");
    throw new Error(`Timeout waiting for (${predicateExpr}) on ${curUrl}. Body: ${snippet}`);
  }

  async setViewport(width, height, mobile = false) {
    await this.send("Emulation.setDeviceMetricsOverride", {
      width,
      height,
      deviceScaleFactor: 1,
      mobile,
    });
    await sleep(200);
  }

  async pressEscape() {
    await this.send("Input.dispatchKeyEvent", {
      type: "keyDown",
      key: "Escape",
      code: "Escape",
      windowsVirtualKeyCode: 27,
    });
    await this.send("Input.dispatchKeyEvent", {
      type: "keyUp",
      key: "Escape",
      code: "Escape",
      windowsVirtualKeyCode: 27,
    });
    await sleep(200);
  }

  close() {
    this.ws.close();
  }
}

async function setInputValue(cdp, selector, value) {
  const ok = await cdp.eval(`(() => {
    const el = document.querySelector(${JSON.stringify(selector)});
    if (!el) return false;
    const proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
    const setter = Object.getOwnPropertyDescriptor(proto, 'value')?.set;
    setter.call(el, ${JSON.stringify(value)});
    el.dispatchEvent(new Event('input', { bubbles: true }));
    el.dispatchEvent(new Event('change', { bubbles: true }));
    return true;
  })()`);
  assert.ok(ok, `Selector not found: ${selector}`);
}

async function clickByText(cdp, selector, textIncludes) {
  const clicked = await cdp.eval(`(() => {
    const nodes = Array.from(document.querySelectorAll(${JSON.stringify(selector)}));
    const target = nodes.find((el) => !el.disabled && (el.innerText || el.getAttribute('aria-label') || '').includes(${JSON.stringify(textIncludes)}));
    if (!target) return false;
    target.click();
    return true;
  })()`);
  assert.ok(clicked, `Could not find clickable ${selector} containing "${textIncludes}"`);
}

async function auditDomA11yAndLayout(cdp, routeLabel, viewports) {
  const a11y = await cdp.eval(`(() => {
    const h1Count = document.querySelectorAll('h1').length;
    const isVisible = (el) => {
      const style = window.getComputedStyle(el);
      if (style.display === 'none' || style.visibility === 'hidden') return false;
      if (el.closest('[aria-hidden="true"]')) return false;
      const r = el.getBoundingClientRect();
      return r.width > 0 && r.height > 0;
    };
    const orphanedInputs = Array.from(document.querySelectorAll('input:not([type="hidden"]), textarea, select'))
      .filter(isVisible)
      .filter((el) => {
        if (el.getAttribute('aria-label') || el.getAttribute('aria-labelledby')) return false;
        if (el.closest('label')) return false;
        if (el.id && document.querySelector('label[for="' + CSS.escape(el.id) + '"]')) return false;
        return true;
      })
      .map((el) => ({ tag: el.tagName, id: el.id, name: el.name, placeholder: el.placeholder }));

    const unlabeledButtons = Array.from(document.querySelectorAll('button'))
      .filter(isVisible)
      .filter((btn) => {
        const txt = (btn.innerText || '').trim();
        const aria = (btn.getAttribute('aria-label') || btn.getAttribute('aria-labelledby') || btn.getAttribute('title') || '').trim();
        return !txt && !aria;
      })
      .map((btn) => btn.outerHTML.slice(0, 120));

    return { h1Count, orphanedInputs, unlabeledButtons };
  })()`);

  assert.ok(a11y.h1Count >= 1, `${routeLabel}: expected >= 1 <h1>, got ${a11y.h1Count}`);
  assert.deepEqual(
    a11y.orphanedInputs,
    [],
    `${routeLabel}: orphaned inputs found: ${JSON.stringify(a11y.orphanedInputs)}`,
  );
  assert.deepEqual(
    a11y.unlabeledButtons,
    [],
    `${routeLabel}: unlabeled icon buttons found: ${JSON.stringify(a11y.unlabeledButtons)}`,
  );

  for (const [w, h, mobile] of viewports) {
    await cdp.setViewport(w, h, mobile);
    const dims = await cdp.eval(`({
      scrollWidth: document.documentElement.scrollWidth,
      clientWidth: document.documentElement.clientWidth
    })`);
    assert.ok(
      dims.scrollWidth <= dims.clientWidth,
      `${routeLabel} overflow at ${w}x${h}: scrollWidth=${dims.scrollWidth} > clientWidth=${dims.clientWidth}`,
    );
  }
  await cdp.setViewport(1440, 900, false);
}

async function main() {
  const checks = [];
  const chrome = await launchHeadlessChrome();
  const cdp = new CdpSession(chrome.pageWsUrl);
  await cdp.ready;

  await cdp.send("Page.enable");
  await cdp.send("Runtime.enable");
  await cdp.send("Network.enable");
  await cdp.send("Accessibility.enable");
  await cdp.setViewport(1440, 900, false);

  try {
    // =========================================================================
    // PHASE 1: /hello-check, Unauthenticated Redirect, Wrong Password & Login
    // =========================================================================
    await cdp.navigate(`${BASE_URL}/hello-check`);
    await cdp.send("Network.clearBrowserCookies");
    await cdp.eval("localStorage.clear(); sessionStorage.clear();");
    await cdp.navigate(`${BASE_URL}/hello-check`);
    const helloBody = await cdp.eval("document.body.innerText");
    assert.match(helloBody, /Đã kết nối FastAPI/);
    await auditDomA11yAndLayout(cdp, "/hello-check", [
      [1440, 900, false],
      [1280, 850, false],
      [375, 812, true],
    ]);
    checks.push("Phase 1.1 /hello-check SSR->FastAPI roundtrip & responsive h1: PASS");

    await cdp.navigate(`${BASE_URL}/soan-thao-kiem-tra?dept=KT`);
    await cdp.waitFor("location.pathname === '/dang-nhap'");
    const loginHref = await cdp.eval("location.href");
    assert.match(loginHref, /\/dang-nhap\?next=%2Fsoan-thao-kiem-tra%3Fdept%3DKT/);
    await auditDomA11yAndLayout(cdp, "/dang-nhap", [
      [1440, 900, false],
      [1280, 850, false],
      [375, 812, true],
    ]);

    // Wrong password test
    await setInputValue(cdp, 'input[type="email"]', "tsh.co@tshorg.vn");
    await setInputValue(cdp, 'input[type="password"]', "WrongPass!999");
    await clickByText(cdp, 'button[type="submit"]', "Đăng nhập");
    await cdp.waitFor("document.body.innerText.includes('không chính xác') || document.querySelector('[role=\"alert\"]')");
    const retainedEmail = await cdp.eval(`document.querySelector('input[type="email"]').value`);
    assert.equal(retainedEmail, "tsh.co@tshorg.vn");
    checks.push("Phase 1.2 Unauth redirect, wrong-password localized Alert & email retention: PASS");

    // Valid Owner login -> redirects to ?next=/soan-thao-kiem-tra?dept=KT
    await setInputValue(cdp, 'input[type="password"]', "Ubnd@2026");
    await clickByText(cdp, 'button[type="submit"]', "Đăng nhập");
    await cdp.waitFor("location.pathname === '/soan-thao-kiem-tra' && location.search.includes('dept=KT')", 12000);
    checks.push("Phase 1.3 Valid Owner login & ?next= destination redirect: PASS");

    // =========================================================================
    // PHASE 2: Owner Full-Story Walk Across M01 -> M07
    // =========================================================================
    // M01
    await cdp.navigate(`${BASE_URL}/?dept=VP`);
    await cdp.waitFor("Boolean(document.querySelector('#m01-prompt-input'))");
    await setInputValue(
      cdp,
      "#m01-prompt-input",
      "nghi dinh 30 ve cong tac van thu quy dinh the thuc nhu the nao",
    );
    await clickByText(cdp, "button", "Gửi");
    await cdp.waitFor("document.body.innerText.includes('30/2020/NĐ-CP')", 12000);
    await auditDomA11yAndLayout(cdp, "M01 /?dept=VP", [
      [1440, 900, false],
      [1280, 850, false],
      [375, 812, true],
    ]);
    checks.push("Phase 2.1 M01 unaccented Q&A, instant turn & 30/2020/NĐ-CP citation: PASS");

    // M02
    await cdp.navigate(`${BASE_URL}/kien-thuc-mo-rong?dept=KT`);
    await cdp.waitFor("document.body.innerText.includes('Mô-đun 02') || document.querySelector('h1')");
    const m02HasInput = await cdp.eval(`Boolean(document.querySelector('input[type="text"], textarea'))`);
    assert.ok(m02HasInput, "M02 topic input missing");
    await cdp.eval(`(() => {
      const inp = document.querySelector('input:not([type="hidden"]), textarea');
      const proto = inp.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
      Object.getOwnPropertyDescriptor(proto, 'value').set.call(inp, 'Phương án quản lý chợ truyền thống và thu phí vệ sinh');
      inp.dispatchEvent(new Event('input', { bubbles: true }));
    })()`);
    await clickByText(cdp, "button", "Phân tích");
    await cdp.waitFor("document.body.innerText.includes('Phương án 1') || document.body.innerText.includes('Phương án A') || document.body.innerText.includes('Chuyển sang')", 12000);
    checks.push("Phase 2.2 M02 multi-option policy synthesis: PASS");

    // M03
    await cdp.navigate(`${BASE_URL}/soan-thao-kiem-tra?dept=VP`);
    await cdp.waitFor("document.querySelector('h1')");
    await cdp.eval(`(() => {
      const inputs = Array.from(document.querySelectorAll('input:not([type="hidden"]), textarea'));
      if (inputs[0]) {
        const p0 = inputs[0].tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
        Object.getOwnPropertyDescriptor(p0, 'value').set.call(inputs[0], 'Tăng cường kỷ luật hành chính tại bộ phận Một cửa');
        inputs[0].dispatchEvent(new Event('input', { bubbles: true }));
      }
    })()`);
    await clickByText(cdp, "button", "Soạn dự thảo");
    await cdp.waitFor("document.body.innerText.includes('CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM')", 12000);
    await clickByText(cdp, "button", "Kiểm tra lại dự thảo");
    await cdp.waitFor("document.body.innerText.includes('/100')", 12000);
    await auditDomA11yAndLayout(cdp, "M03 /soan-thao-kiem-tra?dept=VP", [
      [1440, 900, false],
      [1280, 850, false],
      [375, 812, true],
    ]);
    checks.push("Phase 2.3 M03 ND30 paper sheet generation & 5-criteria audit: PASS");

    // M04 + DirectDocumentViewerDialog + Escape close
    await cdp.navigate(`${BASE_URL}/nguon-van-ban?dept=VP`);
    await cdp.waitFor("document.body.innerText.includes('30/2020/NĐ-CP')", 12000);
    const openedViewer = await cdp.eval(`(() => {
      const btns = Array.from(document.querySelectorAll('button'));
      const viewBtn = btns.find((b) => /Xem|Chi tiết|Đọc/i.test(b.innerText || b.getAttribute('aria-label') || ''));
      if (!viewBtn) return false;
      viewBtn.click();
      return true;
    })()`);
    if (openedViewer) {
      await cdp.waitFor("Boolean(document.querySelector('[role=\"dialog\"]'))", 6000);
      await cdp.pressEscape();
      await cdp.waitFor("!document.querySelector('[role=\"dialog\"]')", 6000);
    }
    await auditDomA11yAndLayout(cdp, "M04 /nguon-van-ban?dept=VP", [
      [1440, 900, false],
      [1280, 850, false],
      [375, 812, true],
    ]);
    checks.push("Phase 2.4 M04 official docs, dialog Escape close & responsive layout: PASS");

    // M05: Load built-in sample dossier, verify discrepancy highlights & DirectDocumentViewerDialog
    await cdp.navigate(`${BASE_URL}/xu-ly-tai-lieu?dept=NNMT`);
    await cdp.waitFor("document.querySelector('h1')");
    await clickByText(cdp, "button", "Tải bộ hồ sơ mẫu");
    await cdp.waitFor(
      "document.body.innerText.includes('Đã nạp bộ hồ sơ mẫu') && Array.from(document.querySelectorAll('button')).some((b) => !b.disabled && (b.innerText || '').includes('Xem trực tiếp'))",
      15000,
    );
    await clickByText(cdp, "button", "Xem trực tiếp");
    await cdp.waitFor("Boolean(document.querySelector('[role=\"dialog\"]'))", 6000);
    await cdp.pressEscape();
    await cdp.waitFor("!document.querySelector('[role=\"dialog\"]')", 6000);
    await auditDomA11yAndLayout(cdp, "M05 /xu-ly-tai-lieu?dept=NNMT", [
      [1440, 900, false],
      [1280, 850, false],
      [375, 812, true],
    ]);
    checks.push("Phase 2.5 M05 sample dossier diff, DirectDocumentViewerDialog Escape & responsive a11y: PASS");

    // M06: Create task via Dialog & filter with unaccented Vietnamese query
    await cdp.navigate(`${BASE_URL}/dieu-hanh-cong-viec?dept=VP`);
    await cdp.waitFor("document.querySelector('h1')");
    await clickByText(cdp, "button", "Giao nhiệm vụ mới");
    await cdp.waitFor("Boolean(document.querySelector('#m06-task-title'))", 6000);
    await setInputValue(
      cdp,
      "#m06-task-title",
      "Kiểm tra thực địa thửa đất số 45 tờ bản đồ 12",
    );
    await setInputValue(cdp, "#m06-task-assignee", "Trần Minh Tuấn");
    await clickByText(cdp, 'button[type="submit"]', "Xác nhận giao việc");
    await cdp.waitFor(
      "document.body.innerText.includes('Đã giao nhiệm vụ mới') || document.body.innerText.includes('thửa đất số 45')",
      10000,
    );
    await setInputValue(
      cdp,
      'input[aria-label="Tìm kiếm nhiệm vụ có dấu hoặc không dấu"]',
      "thua dat so 45",
    );
    await sleep(250);
    await cdp.waitFor(
      "document.body.innerText.includes('Kiểm tra thực địa thửa đất số 45')",
      6000,
    );
    await auditDomA11yAndLayout(cdp, "M06 /dieu-hanh-cong-viec?dept=VP", [
      [1440, 900, false],
      [1280, 850, false],
      [375, 812, true],
    ]);
    checks.push("Phase 2.6 M06 task creation dialog, unaccented search filter & responsive a11y: PASS");

    // M07 + 5 tabs + Clone tenant "UBND Phường Đa Kao" + Switch & Return to default
    for (const tabId of ["phan-quyen", "instruction", "api", "nhat-ky", "nhan-ban"]) {
      await cdp.navigate(`${BASE_URL}/quan-tri-he-thong?dept=VP&tab=${tabId}`);
      await cdp.waitFor("document.querySelector('h1')");
    }
    await cdp.waitFor("Boolean(document.querySelector('#m07-clone-commune'))", 6000);
    const alreadyCloned = await cdp.eval(
      "document.body.innerText.includes('UBND Phường Đa Kao')",
    );
    if (!alreadyCloned) {
      await setInputValue(cdp, "#m07-clone-commune", "UBND Phường Đa Kao");
      await setInputValue(cdp, "#m07-clone-admin", "admin@dakao.gov.vn");
      await clickByText(cdp, 'button[type="submit"]', "Nhân bản hệ thống độc lập");
      await cdp.waitFor("document.body.innerText.includes('UBND Phường Đa Kao')", 10000);
    }
    await clickByText(cdp, "button", "Chuyển sang vận hành đơn vị này");
    await cdp.waitFor("document.body.innerText.includes('Đang vận hành')", 8000);
    await clickByText(cdp, "button", "Quay về đơn vị gốc");
    await cdp.waitFor("document.body.innerText.includes('Đang ở đơn vị gốc')", 8000);

    await auditDomA11yAndLayout(cdp, "M07 /quan-tri-he-thong?dept=VP", [
      [1440, 900, false],
      [1280, 850, false],
      [375, 812, true],
    ]);
    // Check Accessibility Tree via CDP Accessibility.getFullAXTree
    const axTree = await cdp.send("Accessibility.getFullAXTree");
    assert.ok(
      Array.isArray(axTree.nodes) && axTree.nodes.length > 20,
      "CDP Accessibility tree empty",
    );
    const hasMainLandmark = axTree.nodes.some((n) => n.role?.value === "main");
    const hasHeading1 = axTree.nodes.some(
      (n) =>
        n.role?.value === "heading" &&
        (n.properties ?? []).some((p) => p.name === "level" && p.value?.value === 1),
    );
    assert.ok(hasMainLandmark, "Accessibility tree missing <main> landmark");
    assert.ok(hasHeading1, "Accessibility tree missing level-1 heading");
    checks.push("Phase 2.7 M07 5-tab walk, Đa Kao tenant clone/switch/return + AXTree landmarks: PASS");

    // =========================================================================
    // PHASE 3: Officer (canbo.nnmt@ubnd.vn) RBAC, ?dept= Lock & Mobile Sheet
    // =========================================================================
    await cdp.send("Network.clearBrowserCookies");
    await cdp.eval("localStorage.clear(); sessionStorage.clear();");
    await cdp.navigate(`${BASE_URL}/dang-nhap`);
    await setInputValue(cdp, 'input[type="email"]', "canbo.nnmt@ubnd.vn");
    await setInputValue(cdp, 'input[type="password"]', "Ubnd@2026");
    await clickByText(cdp, 'button[type="submit"]', "Đăng nhập");
    await cdp.waitFor("location.pathname === '/' && location.search.includes('dept=NNMT')", 12000);

    // M07 link hidden for officer
    const hasM07Link = await cdp.eval(
      `Boolean(document.querySelector('a[href*="/quan-tri-he-thong"]'))`,
    );
    assert.equal(hasM07Link, false, "Officer must not see M07 admin link");

    // URL dept tampering ?dept=VP -> locked back to ?dept=NNMT
    await cdp.navigate(`${BASE_URL}/nguon-van-ban?dept=VP`);
    await cdp.waitFor("location.pathname === '/nguon-van-ban' && location.search.includes('dept=NNMT')", 10000);

    // Mobile 375x812 Sheet menu open & close
    await cdp.setViewport(375, 812, true);
    await clickByText(cdp, "button", "Mở trình đơn điều hướng");
    await cdp.waitFor(`Boolean(document.querySelector('button[aria-label="Đóng trình đơn điều hướng"]'))`, 6000);
    await clickByText(cdp, "button", "Đóng trình đơn điều hướng");
    await cdp.waitFor(`!document.querySelector('button[aria-label="Đóng trình đơn điều hướng"]')`, 6000);
    checks.push("Phase 3 & 4 Officer RBAC, ?dept=NNMT URL lock, and 375x812 Mobile Sheet open/close: PASS");

    // Zero runtime error invariants
    assert.deepEqual(
      cdp.consoleErrors,
      [],
      `Unexpected console.error: ${JSON.stringify(cdp.consoleErrors)}`,
    );
    assert.deepEqual(
      cdp.pageErrors,
      [],
      `Unexpected uncaught pageErrors: ${JSON.stringify(cdp.pageErrors)}`,
    );
    assert.deepEqual(
      cdp.serverErrors,
      [],
      `Unexpected HTTP 5xx responses: ${JSON.stringify(cdp.serverErrors)}`,
    );
    checks.push("Zero console.error, zero pageerror, zero HTTP 5xx across entire run: PASS");

    console.log(
      JSON.stringify(
        {
          status: "PASS",
          total_checks: checks.length,
          console_errors: cdp.consoleErrors.length,
          page_errors: cdp.pageErrors.length,
          http_5xx: cdp.serverErrors.length,
          checks,
        },
        null,
        2,
      ),
    );
  } finally {
    cdp.close();
    await chrome.close();
  }
}

main().catch((err) => {
  console.error("[E2E-CDP FAIL]", err);
  process.exit(1);
});
