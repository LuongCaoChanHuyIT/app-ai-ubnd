# Continuous Full-Stack Skill-Driven Test Loop Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a zero-warning full-stack verification gate, close uncovered security/Unicode/NĐ30/SSR/browser test gaps using the project's testing skills, and execute an unbounded multi-wave adversarial test-and-fix loop (`Wave 1 … Wave ∞`) until the session token budget is exhausted.

**Architecture:** First, eliminate leaked SQLite file handles and create `deploy/scripts/continuous_test_loop.py` to run strict Backend (`-W error::ResourceWarning`), Frontend (`node:test` + `typecheck` + `build` + SSR HTTP smoke), and IPv4-resilient live deployment checks with structured Markdown wave telemetry (`docs/QA_CONTINUOUS_LOOP_LOG.md`). Next, add targeted adversarial suites for cross-tenant auth/attachment streaming, `NFC`/`NFD` Vietnamese Unicode search, `72`-permutation NĐ30 + Gemini 4 sanitization, Frontend SSR `loader`/`shouldRevalidate` contracts, and live Chrome DevTools + Accessibility E2E verification, then iterate continuously through numbered deep-testing waves with strict TDD (`RED → GREEN → COMMIT`) until tokens run out.

**Tech Stack:** Python `3.12+` (`unittest`, `FastAPI`, `sqlite3`, `google-genai >= 3.2.0`), TypeScript / Node.js `22+` (`node:test`, React 19, React Router `v8.5` SSR, Tailwind CSS `v4`), Chrome DevTools MCP / Browser Subagent (`chrome-devtools`, `a11y-debugging`, `verification`, `web-design-guidelines`).

**Spec:** `docs/superpowers/specs/2026-11-23-continuous-full-test-loop-design.md`

## Global Constraints

- Python Backend suite MUST pass under `.venv/bin/python -W error::ResourceWarning -m unittest discover -s backend/tests -p "test_*.py"` with zero unclosed SQLite connections or warnings.
- Frontend suite MUST pass `npm test`, `npm run typecheck`, and `npm run build` in `app/` with zero errors.
- Every bug discovered during any task or wave MUST follow `superpowers:test-driven-development` + `superpowers:systematic-debugging`: write a failing test (`RED`), watch it fail for the expected reason, implement the minimal fix (`GREEN`), re-run the full Backend + Frontend gate, and commit.
- Every `client.interactions.create(...)` call MUST enforce `store=False`, and `scrub_secrets` MUST redact `AIza...` and `sk-...` tokens across all responses, probes, and `audit_logs`.
- Do NOT modify `.github/workflows/ci-deploy.yml` or push to `LuongCaoChanHuyIT/app-ai-ubnd`.
- In Task 6, NEVER repeat an identical no-op command loop; every wave `Wave k` MUST execute a distinct adversarial test hypothesis, record concrete metrics to `docs/QA_CONTINUOUS_LOOP_LOG.md`, and immediately advance to `Wave k + 1` without pausing for user prompts until tokens run out.

## Review Focus

- **Unclosed SQLite `Connection` handles (`ResourceWarning` under Python `3.12+`):** `with sqlite3.connect(...) as conn:` only manages transactions and leaves file descriptors open on exit; all raw `sqlite3.connect` usages in tests and backup scripts must be wrapped in `contextlib.closing(...)` and pinned under `-W error::ResourceWarning`.
- **macOS/iOS `NFD` decomposed Vietnamese Unicode queries (`"Nghi\u0323 \u0111i\u0323nh 30"`, `"h\u00f4\u0323 ti\u0323ch"`):** Copying text from PDFs or Apple keyboards sends combining diacritics (`NFD`) that can bypass naive `NFC`-only tokenizers or `đ/Đ` folding in `backend/services/legal_kb.py` and `app/app/lib/vietnamese-search.ts`.
- **Cross-tenant token replay & mid-session RBAC revocation on binary M04 attachments (`/api/m04/documents/{doc_id}/file`):** A valid HMAC token for `default` replayed against `X-Tenant-Slug: ubnd-phuong-da-kao` or used after `private_repo_access` / `active` is revoked in M07 must return `401`/`403` and never stream `attachment_blob` bytes.
- **Open-redirect via `?next=` on `/dang-nhap` and missing-`?dept=` skip in `shouldRevalidate` (`workspace-layout.tsx`, `m04-official-docs.tsx`, `m07-admin.tsx`):** Protocol-relative `next=//evil.example` or backslash `next=/\evil.example` must fall back to `/?dept=<user.department_id>`, and dropping `?dept=VP` -> `?tab=requests` (where `searchParams.get("dept") ?? "VP"` masks a missing `dept` param) must still trigger `shouldRevalidate` so `loader` enforces canonical `?dept=VP` URLs.
- **IPv6 blackhole timeouts in `deploy/scripts/verify-live-deployment.py`:** Hosts where IPv6 routes hang cause `urllib.request.urlopen` to time out before trying IPv4; the live verifier must support IPv4 fallback/forcing so production health checks against Vercel + Render pass reliably.

---

## File Structure

- Modify: `backend/tests/test_gemini_llm_gateway.py` — Wrap raw `sqlite3.connect` in `contextlib.closing` so `-W error::ResourceWarning` passes cleanly.
- Modify: `deploy/scripts/backup-sqlite.sh` — Wrap `sqlite3.connect` source/destination handles in `contextlib.closing`.
- Modify: `deploy/scripts/verify-live-deployment.py` & `backend/tests/test_live_verify.py` — Add `--ipv4` / automatic IPv4 fallback retry on socket timeout so live Vercel + Render verification works on IPv6-blackholed hosts.
- Create: `deploy/scripts/continuous_test_loop.py` — Stdlib CLI orchestrator running strict Backend (`-W error::ResourceWarning`), Frontend (`npm test`, `typecheck`, `build`, `api/ssr.js` HTTP smoke), and optional live verification, appending Markdown wave summaries to `docs/QA_CONTINUOUS_LOOP_LOG.md`.
- Create: `backend/tests/test_continuous_loop_harness.py` — Unit tests for `continuous_test_loop.py` gate execution, failure surfacing, and Markdown wave log formatting.
- Create: `backend/tests/test_adversarial_security_and_unicode.py` (+ minimal fixes in `backend/services/legal_kb.py` / `backend/auth.py` / `backend/routers/docs_and_files.py` if any test fails `RED`) — Cross-tenant token replay, M04 binary attachment RBAC revocation, `NFD` vs `NFC` Vietnamese search, and malformed/oversized/zip-slip upload defenses.
- Modify: `app/tests/auth-rbac-and-vnsearch.test.ts` (+ minimal fix in `app/app/lib/vietnamese-search.ts` / `app/app/routes/login.tsx` if needed) — `NFD` decomposed Vietnamese folding and `resolveDestination` open-redirect (`//evil`, `/\evil`, `javascript:`) tests.
- Create: `backend/tests/test_exhaustive_nd30_and_llm_fuzz.py` (+ minimal fixes in `backend/services/nd30_engine.py` / `backend/services/ai_engine.py` / `backend/services/llm_gateway.py` if needed) — Full `6 × 3 × 4` NĐ30 matrix, noisy LLM header/footer/markdown-fence sanitization, 4-tier Gemini cascade edge cases, and 8-field `dossier_diff.py` conflict edge cases.
- Create: `app/tests/ssr-loaders-and-revalidation.test.ts` (+ minimal fixes in `app/app/routes/workspace-layout.tsx` / `app/app/routes/m04-official-docs.tsx` / `app/app/routes/login.tsx` if needed) — Direct runtime tests of `loader()` and `shouldRevalidate()` across auth failure modes, officer department locking, query-param transitions, and `/api/*` SSR proxy binary/hop handling.
- Create: `docs/QA_CONTINUOUS_LOOP_LOG.md` — Persistent append-only ledger recording baseline results and every executed wave (`Wave 1 … Wave N`), test counts, browser/a11y evidence, defects caught, and commit SHAs.

---

### Task 1: Zero-Warning Resource Hygiene, IPv4 Live Verifier & Continuous Loop Harness

**Files:**
- Modify: `backend/tests/test_gemini_llm_gateway.py:95-106`
- Modify: `deploy/scripts/backup-sqlite.sh:18-28`
- Modify: `deploy/scripts/verify-live-deployment.py:23-75,263-295`
- Modify: `backend/tests/test_live_verify.py`
- Create: `deploy/scripts/continuous_test_loop.py`
- Create: `backend/tests/test_continuous_loop_harness.py`

**Interfaces:**
- Produces:
  - `deploy/scripts/continuous_test_loop.py`:
    - `GateStepResult(name: str, passed: bool, duration_sec: float, exit_code: int, summary: str)`
    - `run_gate_suite(*, repo_root: Path, include_build: bool = True, include_live: bool = False) -> list[GateStepResult]`
    - `format_wave_markdown(wave_num: int, label: str, results: list[GateStepResult], notes: list[str] | None = None) -> str`
    - `append_wave_log(log_path: Path, markdown_block: str) -> None`
  - `deploy/scripts/verify-live-deployment.py`:
    - CLI flag `--ipv4` (and automatic IPv4 `AF_INET` retry when default resolution times out).

- [ ] **Step 1: Verify existing `ResourceWarning` failure (`RED`) and write failing harness + IPv4 fallback tests**

Run `.venv/bin/python -W error::ResourceWarning -m unittest backend/tests/test_gemini_llm_gateway.py` to observe the existing `ResourceWarning: unclosed database` failure, then create `backend/tests/test_continuous_loop_harness.py` asserting:
1. `test_format_wave_markdown_renders_pass_fail_table_and_totals` checks `format_wave_markdown(1, "Baseline Gate", [...])` outputs wave header, step durations, and `PASS`/`FAIL` badges.
2. `test_append_wave_log_creates_and_appends_without_clobbering_prior_waves` verifies two consecutive `append_wave_log` calls preserve both `## Wave 1` and `## Wave 2` sections.
3. Add `test_ipv4_force_context_restricts_getaddrinfo_to_af_inet` in `backend/tests/test_live_verify.py` verifying `_force_ipv4_context()` filters `socket.getaddrinfo` results to `socket.AF_INET` and restores `socket.getaddrinfo` on exit.

- [ ] **Step 2: Run targeted tests to confirm `RED`**

Run:
```bash
.venv/bin/python -W error::ResourceWarning -m unittest backend/tests/test_gemini_llm_gateway.py backend/tests/test_continuous_loop_harness.py backend/tests/test_live_verify.py -v
```
Expected: FAIL (`ResourceWarning` in `test_gemini_llm_gateway.py`, `ModuleNotFoundError` for `continuous_test_loop`, missing `_force_ipv4_context`).

- [ ] **Step 3: Fix unclosed SQLite handles, add `_force_ipv4_context()` to `verify-live-deployment.py`, and implement `deploy/scripts/continuous_test_loop.py`**

1. In `backend/tests/test_gemini_llm_gateway.py:97` and `deploy/scripts/backup-sqlite.sh:22`, wrap `sqlite3.connect(...)` in `contextlib.closing(...)` while preserving `with conn:` transaction commit semantics.
2. In `deploy/scripts/verify-live-deployment.py`, implement `@contextlib.contextmanager def _force_ipv4_context() -> Iterator[None]:` filtering `socket.getaddrinfo` to `AF_INET`, wire `--ipv4` CLI flag, and automatically retry with `_force_ipv4_context()` when a `TimeoutError`/`URLError` occurs on attempt >= 2.
3. Implement `deploy/scripts/continuous_test_loop.py` executing:
   - Backend strict unittest (`PYTHONWARNINGS=error::ResourceWarning`)
   - Frontend unit/a11y suite (`npm test` in `app/`)
   - Frontend TypeScript & route typegen (`npm run typecheck` in `app/`)
   - Optional Production SSR build + `api/ssr.js` `/hello-check` HTTP 200 smoke check (`--skip-build` to omit on fast inner loops)
   - Optional live Vercel + Render check (`--live` invoking `verify-live-deployment.py --ipv4`)
   - CLI options: `--waves <int>`, `--wave-start <int>`, `--label <str>`, `--log-file docs/QA_CONTINUOUS_LOOP_LOG.md`.

- [ ] **Step 4: Run full strict gate via `continuous_test_loop.py` to confirm `GREEN`**

Run:
```bash
.venv/bin/python deploy/scripts/continuous_test_loop.py --waves 1 --wave-start 0 --label "Baseline Hygiene & Gate Bootstrap" --log-file docs/QA_CONTINUOUS_LOOP_LOG.md
```
Expected: Exit code `0`, `0` `ResourceWarning`s, Backend + Frontend + Typecheck + Build + `api/ssr.js` smoke all `PASS`, and `docs/QA_CONTINUOUS_LOOP_LOG.md` created with `## Wave 0`.

- [ ] **Step 5: Commit Task 1**

```bash
git add backend/tests/test_gemini_llm_gateway.py backend/tests/test_live_verify.py backend/tests/test_continuous_loop_harness.py deploy/scripts/backup-sqlite.sh deploy/scripts/verify-live-deployment.py deploy/scripts/continuous_test_loop.py docs/QA_CONTINUOUS_LOOP_LOG.md
git commit -m "test(harness): enforce zero ResourceWarning, add IPv4 live verify fallback, and build continuous loop runner"
```

---

### Task 2: Adversarial Auth, Cross-Tenant Token Replay, Binary Attachment RBAC & `NFC`/`NFD` Unicode Suite

**Files:**
- Create: `backend/tests/test_adversarial_security_and_unicode.py`
- Modify: `app/tests/auth-rbac-and-vnsearch.test.ts`
- Modify (only if `RED` exposes a gap): `backend/services/legal_kb.py`, `backend/auth.py`, `backend/routers/docs_and_files.py`, `app/app/lib/vietnamese-search.ts`, `app/app/routes/login.tsx`

**Interfaces:**
- Consumes: `create_auth_token` (`backend/auth.py`), `init_db` (`backend/db.py`), `foldVietnamese` / `matchesVietnameseQuery` (`app/app/lib/vietnamese-search.ts`).
- Produces:
  - `sanitizeLoginNextPath(rawNext: string | null | undefined, defaultDeptId: string): string` exported from `app/app/lib/session.ts` (or `login.tsx` helper) rejecting `//evil`, `/\evil`, `http://`, `javascript:`, and control chars.
  - `NFC`-normalized Vietnamese folding across both Backend `legal_kb.py` and Frontend `vietnamese-search.ts` for `NFD` inputs (`unicodedata.normalize("NFC", ...)` / `.normalize("NFD")` with `đ/Đ` + combining mark stripping).

- [ ] **Step 1: Write adversarial security, binary attachment RBAC, open-redirect, and `NFD` Unicode tests**

1. Create `backend/tests/test_adversarial_security_and_unicode.py` testing:
   - `test_cross_tenant_token_replay_blocked_on_all_modules_and_binary_attachment_stream`: clone tenant `UBND Phường Đa Kao`, mint token for `tsh.co@tshorg.vn` in `default`, replay against `X-Tenant-Slug: ubnd-phuong-da-kao` on `/api/auth/me`, `/api/m04/documents`, `/api/m04/documents/1/file`, and `/api/m07/users` -> assert `401`.
   - `test_mid_session_rbac_revocation_immediately_blocks_private_attachment_and_mutations`: upload a `kho_rieng` PDF attachment as `VP` officer, verify `GET /api/m04/documents/{id}/file` returns `200` PDF bytes; revoke `private_repo_access=False` via M07 -> assert immediate `403` on `/file`; revoke `active=False` -> assert immediate `403`/`401` even with valid unexpired Bearer token.
   - `test_nfd_decomposed_vietnamese_queries_match_identically_to_nfc_in_m04_and_m01`: convert `"Nghị định 30 công tác văn thư"`, `"Luật Đất đai hòa giải"`, and `"hộ tịch chứng thực"` via `unicodedata.normalize("NFD", q)` and assert M04 `/api/m04/documents` and M01 `/api/m01/chat` return the exact same legal citations as `NFC`.
   - `test_upload_rejects_null_bytes_path_traversal_filenames_and_corrupt_docx_zip`: send `../../etc/passwd.txt`, `bad\x00.pdf`, `.exe` disguised with `application/pdf`, and corrupt ZIP bytes `.docx` to `/api/session/upload` and `/api/m04/documents` -> assert clean `400`/`422` Vietnamese JSON errors (never `500`, never writes outside temp/DB).
2. Extend `app/tests/auth-rbac-and-vnsearch.test.ts` with:
   - `NFD` decomposed strings (`"Nghi\u0323 \u0111i\u0323nh 30/2020/N\u0110-CP".normalize("NFD")`) in `foldVietnamese` and `matchesVietnameseQuery`.
   - `sanitizeLoginNextPath` rejecting `"//evil.com"`, `"/\\evil.com"`, `"https://evil.com"`, `"javascript:alert(1)"`, `""`, while preserving `"/soan-thao-kiem-tra?dept=KT"`.

- [ ] **Step 2: Run new Backend & Frontend tests to verify `RED` (or identify exact failing assertions)**

Run:
```bash
.venv/bin/python -W error::ResourceWarning -m unittest backend/tests/test_adversarial_security_and_unicode.py -v ; (cd app && node --test tests/auth-rbac-and-vnsearch.test.ts)
```
Expected: FAIL on `sanitizeLoginNextPath` (not yet exported/wired for `/\evil.com`) and any `NFD` / attachment / corrupt-DOCX gap uncovered.

- [ ] **Step 3: Implement `sanitizeLoginNextPath` and fix any uncovered `NFD` / upload / RBAC edge cases**

1. Export `sanitizeLoginNextPath(rawNext: string | null | undefined, defaultDeptId: string): string` in `app/app/lib/session.ts` (rejecting empty strings, anything not starting with `/`, starting with `//` or `/\`, or containing control chars `\r`/`\n`/`\0`) and wire `resolveDestination` in `app/app/routes/login.tsx` to call it.
2. Fix any Backend `NFD` normalization (`unicodedata.normalize("NFC", ...)` before tokenization), corrupt `.docx` parser handling (`BadZipFile` / `KeyError` -> clean `ValueError` -> HTTP `400`), or attachment RBAC check uncovered in Step 2.

- [ ] **Step 4: Re-run full Backend & Frontend gate to verify `GREEN`**

Run:
```bash
.venv/bin/python deploy/scripts/continuous_test_loop.py --waves 1 --wave-start 1 --skip-build --label "Security, Cross-Tenant Replay, Binary RBAC & NFD Unicode"
```
Expected: All Backend & Frontend tests and `typecheck` `PASS` with `0` warnings.

- [ ] **Step 5: Commit Task 2**

```bash
git add backend/ app/ docs/QA_CONTINUOUS_LOOP_LOG.md
git commit -m "test(security,vn): harden cross-tenant token replay, attachment RBAC, NFD search, and login redirect guard"
```

---

### Task 3: Exhaustive `72`-Permutation NĐ30 Matrix, Gemini 4 Cascade & Dossier Diff Fuzzing

**Files:**
- Create: `backend/tests/test_exhaustive_nd30_and_llm_fuzz.py`
- Modify (only if `RED` exposes a gap): `backend/services/nd30_engine.py`, `backend/services/ai_engine.py`, `backend/services/llm_gateway.py`, `backend/services/dossier_diff.py`

**Interfaces:**
- Consumes: `build_nd30_draft`, `audit_nd30_draft`, `sanitize_llm_nd30_body` (`backend/services/nd30_engine.py`), `generate_llm_text`, `generate_llm_structured`, `scrub_secrets` (`backend/services/llm_gateway.py`), `compare_dossier_documents` (`backend/services/dossier_diff.py`).
- Produces: Verified `100/100` (`5/5` criteria) NĐ30 audit compliance across all `6 doc_types × 3 authority_modes × 4 departments = 72` combinations under both deterministic and noisy LLM body synthesis.

- [ ] **Step 1: Write exhaustive NĐ30 `72`-matrix, noisy Gemini sanitizer, cascade error, and 8-field dossier diff tests**

Create `backend/tests/test_exhaustive_nd30_and_llm_fuzz.py` testing:
1. `test_all_72_doc_type_authority_department_combinations_score_100_on_nd30_audit`: iterate all `6` `doc_type` values (`cong_van`, `quyet_dinh`, `to_trinh`, `bao_cao`, `thong_bao`, `ke_hoach`) × `3` `authority_mode` values (`auto`, `tm_ubnd`, `chu_tich`) × `4` `department_id` values (`VP`, `KT`, `VHXH`, `NNMT`) with Vietnamese topics including edge keywords (`"hộ nghèo"`, `"kỷ luật"`, `"đất đai"`, `"ngân sách"`), asserting every generated draft scores `score == 100` (`passed_count == 5`, `findings == []`) when passed into `audit_nd30_draft` (except when an explicit incompatible `authority_mode` override is intentionally flagged, if applicable — verify exact contract).
2. `test_sanitize_llm_nd30_body_strips_markdown_fences_duplicate_headers_recipient_and_signer_blocks`: feed adversarial Gemini outputs wrapped in ```` ```markdown ... ``` ````, containing duplicated `ỦY BAN NHÂN DÂN`, `CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM`, `Kính gửi:`, `Nơi nhận:`, `TM. ỦY BAN NHÂN DÂN`, `CHỦ TỊCH`, and `Điều 3. Quyết định này có hiệu lực...`, asserting `build_nd30_draft(..., custom_body_lines=sanitize_llm_nd30_body(raw))` still scores `100` on `audit_nd30_draft` with zero duplicate headers/signers.
3. `test_gemini_cascade_enforces_store_false_and_scrubs_keys_across_all_4_tiers_exhausted`: simulate `429`/`503` failures carrying embedded `AIzaSyTestLeak9876543210XYZ` across `gemini-4-carbon` → `gemini-4-argon` → `gemini-4-hydrogen` → `gemini-3.5-flash-lite`, asserting all 4 calls receive `store=False`, fallback to deterministic synthesis succeeds (`HTTP 200` on M01/M02/M03/M05), and `AIzaSyTestLeak9876543210XYZ` never appears in responses or `audit_logs`.
4. `test_dossier_diff_detects_all_8_field_mismatches_and_handles_thousand_separators_and_date_formats`: verify `120,5 m2` vs `120.5 m2` vs `148 m2`, `01/02/2026` vs `1/2/2026` vs `15/02/2026`, CCCD `12`-digit mismatches, parcel/map sheet numbers, and currency amounts (`15.000.000 đồng` vs `25.000.000 đồng`).

- [ ] **Step 2: Run `test_exhaustive_nd30_and_llm_fuzz.py` to observe any `RED` failures**

Run:
```bash
.venv/bin/python -W error::ResourceWarning -m unittest backend/tests/test_exhaustive_nd30_and_llm_fuzz.py -v
```
Expected: Either exposes edge-case failures in `sanitize_llm_nd30_body` (e.g., fenced ``` blocks) / `dossier_diff.py` (`RED`) or confirms exact behavior; if fenced markdown blocks are not stripped yet by `sanitize_llm_nd30_body`, watch that assertion fail `RED`.

- [ ] **Step 3: Fix any `RED` sanitizer / NĐ30 / dossier-diff edge cases with minimal production changes**

Update `sanitize_llm_nd30_body` in `backend/services/nd30_engine.py` (strip leading/trailing ```` ```... ```` fences and duplicated `Kính gửi:` / `Nơi nhận:` blocks if leaked by LLM) and any `dossier_diff.py` normalization uncovered in Step 2.

- [ ] **Step 4: Run full gate via `continuous_test_loop.py` to confirm `GREEN`**

Run:
```bash
.venv/bin/python deploy/scripts/continuous_test_loop.py --waves 1 --wave-start 2 --skip-build --label "72-Matrix ND30, Gemini 4 Cascade & Dossier Diff Fuzz"
```
Expected: All Backend & Frontend suites `PASS` with `0` warnings.

- [ ] **Step 5: Commit Task 3**

```bash
git add backend/ docs/QA_CONTINUOUS_LOOP_LOG.md
git commit -m "test(nd30,llm): add 72-permutation ND30 matrix, markdown-fence sanitizer, and cascade/dossier fuzz tests"
```

---

### Task 4: Frontend SSR Loaders, `shouldRevalidate` Query Transitions & `/api/*` Proxy Suite

**Files:**
- Create: `app/tests/ssr-loaders-and-revalidation.test.ts`
- Modify (only if `RED` exposes a gap): `app/app/routes/workspace-layout.tsx`, `app/app/routes/m04-official-docs.tsx`, `app/app/routes/m07-admin.tsx`, `app/app/routes/api-proxy.ts`

**Interfaces:**
- Consumes: `loader` & `shouldRevalidate` from `app/app/routes/workspace-layout.tsx`, `shouldRevalidate` from `app/app/routes/m04-official-docs.tsx` and `app/app/routes/m07-admin.tsx`, `proxyApiRequest` from `app/app/routes/api-proxy.ts`.
- Produces: Direct behavioral unit tests for SSR auth redirects, fail-closed cookie clearing, officer `?dept=` URL locking, and `shouldRevalidate` query-parameter contracts.

- [ ] **Step 1: Write runtime SSR `loader` and `shouldRevalidate` tests in `app/tests/ssr-loaders-and-revalidation.test.ts`**

Create `app/tests/ssr-loaders-and-revalidation.test.ts` testing:
1. `workspace-layout loader redirects unauthenticated requests to /dang-nhap with encoded ?next=`: `GET http://127.0.0.1:3000/soan-thao-kiem-tra?dept=KT` without `ubnd_auth_token` returns `302` with `Location: /dang-nhap?next=%2Fsoan-thao-kiem-tra%3Fdept%3DKT`.
2. `workspace-layout loader fails closed on /api/auth/me 401 and 502, clearing ubnd_auth_token cookie`: spin up an ephemeral `node:http` mock backend returning `401` (and `404` tenant missing), invoke `loader({ request, params: {}, context: {} } as any)`, assert `302` redirect to `/dang-nhap` with `Max-Age=0` on `ubnd_auth_token` (and `ubnd_tenant_slug=default` reset on `404`).
3. `workspace-layout loader locks officer ?dept= escalation to assigned department and strips ?filterDept=`: mock `/api/auth/me` returning `officer` in `VHXH`, request `/nguon-van-ban?dept=KT&filterDept=VP` -> assert `302` redirect to `/nguon-van-ban?dept=VHXH`.
4. `shouldRevalidate contracts across workspace-layout, m04-official-docs, and m07-admin`:
   - Identical `currentUrl.href === nextUrl.href` (`revalidator.revalidate()`) -> returns `true`.
   - Pure `?tab=` change when explicit `?dept=VP` is preserved on both URLs -> returns `false` (zero CLS tab switch).
   - Dropping `?dept=VP` (`/nguon-van-ban?dept=VP` -> `/nguon-van-ban?tab=requests`) or changing `?dept=VP` -> `?dept=KT` -> returns `true` on all three routes (comparing raw `searchParams.get("dept") ?? ""` rather than masking missing `dept` with `"VP"`).
   - `?q=` or `?tier=` change on `m04-official-docs` -> returns `true`.
   - Non-GET `formMethod: "POST"` -> delegates to `defaultShouldRevalidate`.

- [ ] **Step 2: Run `ssr-loaders-and-revalidation.test.ts` to verify behavior / catch any `RED` defect**

Run:
```bash
cd app && node --test tests/ssr-loaders-and-revalidation.test.ts
```
Expected: Executes real TypeScript route `loader` & `shouldRevalidate` functions; if Node's native TS strip encounters `~/...` path aliases in route imports, configure a lightweight `--import` resolve hook in `app/tests/helpers/ts-alias-loader.mjs` (or fix any uncovered `shouldRevalidate`/`loader` defect via TDD).

- [ ] **Step 3: Resolve module alias hook (if needed) and fix any uncovered SSR `loader` / `shouldRevalidate` issue**

Add `app/tests/helpers/ts-alias-loader.mjs` resolving `~/*` -> `app/app/*` for `node:test` route tests if required, and apply minimal fixes to any route `loader`/`shouldRevalidate` defect exposed by Step 2.

- [ ] **Step 4: Run full gate including production SSR build & `api/ssr.js` smoke check**

Run:
```bash
.venv/bin/python deploy/scripts/continuous_test_loop.py --waves 1 --wave-start 3 --label "SSR Loaders, shouldRevalidate & Proxy Contracts"
```
Expected: Full Backend + Frontend + `typecheck` + `npm run build` + `api/ssr.js` smoke all `PASS`.

- [ ] **Step 5: Commit Task 4**

```bash
git add app/ docs/QA_CONTINUOUS_LOOP_LOG.md
git commit -m "test(ssr): add runtime tests for workspace-layout loader, fail-closed auth, dept lock, and shouldRevalidate"
```

---

### Task 5: Full-Story Live Browser, Accessibility (`a11y-debugging`) & Live Production Verification

**Files:**
- Modify (only if browser/a11y audit finds a defect): affected files under `app/app/` or `backend/` (+ corresponding regression test in `app/tests/` or `backend/tests/`)
- Modify: `docs/QA_CONTINUOUS_LOOP_LOG.md`

**Interfaces:**
- Consumes: Production build `app/build/server/index.js` (`PORT=3000`, `NODE_ENV=production`, `API_BASE_URL=http://127.0.0.1:8000`) + FastAPI Backend (`127.0.0.1:8000`, `UBND_ENV=production`, `UBND_REQUIRE_AUTH_TOKEN=1`), plus `browser` subagent (`chrome-devtools` + `a11y-debugging` + `verification` skills) and `deploy/scripts/verify-live-deployment.py --ipv4`.
- Produces: End-to-end DOM, Accessibility Tree, responsive viewport (`375x812`, `1280x850`, `1440x900`), and live Vercel + Render verification report in `docs/QA_CONTINUOUS_LOOP_LOG.md`.

- [ ] **Step 1: Start isolated local production Backend (`:8000`) & SSR Frontend (`:3000`) on a temporary SQLite DB**

Start FastAPI (`UBND_ENV=production`, `UBND_REQUIRE_AUTH_TOKEN=1`, temp `UBND_DB_PATH`) on `127.0.0.1:8000` and `npm start` (`PORT=3000`, `API_BASE_URL=http://127.0.0.1:8000`) in `app/` as background daemons (`IsDaemon: true`).

- [ ] **Step 2: Dispatch `browser` subagent applying `verification` + `chrome-devtools` + `a11y-debugging` across all routes & roles**

Verify in real Chrome on `http://127.0.0.1:3000`:
1. Unauthenticated `/` redirects to `/dang-nhap`; wrong password displays localized `Alert` without clearing email; demo quick-fill logs in cleanly without button flicker.
2. Owner (`tsh.co@tshorg.vn`) full-story walk across `M01` (send prompt + verify instant user bubble + citation card click -> `M04`), `M02` (3-option analysis -> send to `M03`), `M03` (generate NĐ30 draft, switch Paper/Edit tabs, run `5/5` audit), `M04` (unaccented search, `DirectDocumentViewerDialog` open + `Escape` close focus restoration, approve update request), `M05` (upload sample dossier, run diff report, open viewer), `M06` (create task, filter, verify `MetricStrip` KPI math), `M07` (5 tabs without page reload, toggle officer permission, probe Gemini connector UI state, clone tenant `UBND Phường Đa Kao` & switch tenant).
3. Officer (`canbo.nnmt@ubnd.vn` with `private_repo_access=False`) login -> verify `M07` nav hidden & `/quan-tri-he-thong` blocked, `?dept=VP` URL tampering redirected back to `?dept=NNMT`, and `kho_rieng` documents hidden in `M04`/`M01`.
4. Accessibility & responsive checks (`a11y-debugging`): inspect Accessibility Tree (`take_snapshot`), verify `h1` hierarchy on every route including `/hello-check` and `/dang-nhap`, zero orphaned inputs, `scrollWidth <= clientWidth` at `375x812` (mobile Sheet menu open/close), `1280x850`, and `1440x900`, `0 console.error`, `0 pageerror`, and `0` HTTP `5xx`.

- [ ] **Step 3: Fix any browser/a11y/UX defect discovered via strict TDD (`RED → GREEN`)**

If Step 2 reports any console error, focus-trap issue, contrast/label gap, overflow, or broken flow: write a failing regression test in `app/tests/` or `backend/tests/`, watch it fail, implement the minimal fix, rebuild SSR, and re-verify in Chrome. Stop local daemon processes once clean.

- [ ] **Step 4: Run live production verification (`Vercel` ↔ `Render`) and full local gate**

Run:
```bash
.venv/bin/python deploy/scripts/continuous_test_loop.py --waves 1 --wave-start 4 --live --label "Full-Story Browser E2E, Accessibility Audit & Live Production Verify"
```
Expected: All local suites + build + live `https://ubnd-ai-frontend.vercel.app` ↔ `https://ubnd-ai-backend.onrender.com` (`10/10` live assertions) `PASS`.

- [ ] **Step 5: Commit Task 5**

```bash
git add -A && git status -sb
git commit -m "test(e2e,a11y): complete full-story browser, accessibility, and live production verification" || true
```

---

### Task 6: Unbounded Continuous Adversarial Wave Loop Until Token Exhaustion (`Wave 5 … Wave ∞`)

**Files:**
- Create/Modify per wave: targeted adversarial/property/stress test files in `backend/tests/` and `app/tests/`, minimal TDD fixes in `backend/` and `app/`, and append-only wave records in `docs/QA_CONTINUOUS_LOOP_LOG.md`.

**Interfaces:**
- Consumes: `deploy/scripts/continuous_test_loop.py` (Task 1) and all suites from Tasks 1–5.
- Produces: Continuous, monotonically growing regression & adversarial test coverage and bug fixes committed wave-by-wave until the conversation's token/context limit ends the run.

- [ ] **Step 1: Execute `Wave 5` — Concurrent Multi-Writer SQLite & 4D RAM Session Isolation Stress Test**

Create `backend/tests/test_concurrency_and_session_stress.py` spawning `16` concurrent threads performing simultaneous logins, M01 turns, M05 uploads, session `WIPE` calls, M04 document writes, M06 task updates, and M07 tenant clones across `default` + `ubnd-phuong-da-kao` + 4 departments. Verify `0` `sqlite3.OperationalError: database is locked`, `0` cross-session/cross-tenant memory leaks, and `0` `ResourceWarning`s. Fix any race/lock bug via TDD, run `continuous_test_loop.py --waves 1 --wave-start 5`, and commit.

- [ ] **Step 2: Execute `Wave 6` — End-to-End Cross-Module Stateful Workflow Chains**

Create `backend/tests/test_cross_module_stateful_chains.py` exercising full commune lifecycle chains:
- Chain A: Citizen dossier upload in `M05` -> context carryover into `M01` multi-turn legal Q&A -> `M02` 3-option policy comparison -> `M03` NĐ30 `Tờ trình` & `Quyết định` drafting + `100/100` audit -> `M06` task assignment & deadline state machine (`chua_xu_ly` → `dang_xu_ly` → `hoan_thanh`) + KPI verification.
- Chain B: Officer submits `M04` `DocUpdateRequest` -> verified absent from `M01` RAG while `cho_duyet` -> second approver approves -> verified immediately retrievable by unaccented/`NFD` query in `M01` -> audit trail verified in `M07`.
Fix any state-sync defect via TDD, run `continuous_test_loop.py --waves 1 --wave-start 6`, and commit.

- [ ] **Step 3: Execute `Wave 7` — Deep WIG / WCAG 2.2 Static + Runtime Accessibility & Performance Invariants**

Extend `app/tests/ui-design-a11y.test.ts` (and verify via `browser` subagent + `a11y-debugging` snippets) checking: every `<input>`/`<textarea>`/`<select>` has an explicit `<label htmlFor>` or `aria-label`, icon-only buttons have Vietnamese `aria-label`, external links (`target="_blank"`) include `rel="noopener noreferrer"`, zero raw hex low-contrast muted text on `#0C1E35` / `#FCFBF7`, tap targets >= `36px`/`44px` on mobile controls, and `prefers-reduced-motion` compliance. Fix any violation via TDD, run `continuous_test_loop.py --waves 1 --wave-start 7`, and commit.

- [ ] **Step 4: Execute `Wave 8` — Upstream Chaos, Fault Injection & Error Boundary Recovery**

Add chaos/fault-injection tests across `backend/tests/` and `app/tests/`: simulated SQLite read/write failures, upstream backend `500`/`502`/`503`/`504`/`413`/`429` JSON & non-JSON HTML error bodies through `apiRequest` + `/api/*` SSR proxy, truncated multipart uploads, malformed cookies (`ubnd_auth_token=%E0%A4%A` invalid UTF-8 percent-encoding!), and expired token mid-session recovery in the browser. Fix any unhandled exception (`500` instead of `400`/`401`) via TDD, run `continuous_test_loop.py --waves 1 --wave-start 8`, and commit.

- [ ] **Step 5: Execute `Wave 9 … Wave ∞` — Continuous Randomized Property Fuzzing & Deep Browser Regression Loop Until Token Exhaustion**

Repeat continuously (`k = 9, 10, 11, …`) without stopping or asking permission between waves until the token window is exhausted:
1. Pick the next untested boundary or randomized seed `seed = 20261123 + k` (fuzzing all 28 FastAPI endpoints with boundary Unicode, extreme lengths `0..100_000` chars, negative/float IDs, header/cookie permutations, NĐ30 parser fuzzing on `parseNd30PreviewSections` with arbitrary whitespace/multi-line titles/long signer titles, markdown renderer XSS/HTML injection vectors in `app/app/lib/markdown-helpers.ts`, and targeted browser visual/interaction checks).
2. Write permanent deterministic tests for the interesting edge cases generated by `seed`; if any bug triggers, follow `RED → GREEN` TDD to fix it.
3. Run `.venv/bin/python deploy/scripts/continuous_test_loop.py --waves 1 --wave-start <k> --label "Adversarial Fuzz & Regression Wave <k>"` (running full build every 3rd wave and `--skip-build` on intermediate waves for maximum test throughput per token).
4. Commit clean green state (`test(wave-<k>): ...` or `fix(...): ...`) and **immediately proceed to `Wave k + 1`**.
