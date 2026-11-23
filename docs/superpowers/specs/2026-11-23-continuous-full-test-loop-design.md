# Continuous Full-Stack Skill-Driven Test & Hardening Loop — Design Spec

## 1. Intent & Why

Run a rigorous, skill-orchestrated full-stack re-verification of **Bộ Trợ lý AI UBND Xã, Phường** (`M01`–`M07`, `/dang-nhap`, `/hello-check`, FastAPI Backend, React Router v8.5 SSR Frontend, SQLite Multi-Tenant storage, Nghị định `30/2020/NĐ-CP` engine, and Google Gemini 4 Interactions API gateway), followed by a **continuous, non-stop adversarial test-fix-verify loop (`Wave 1 … Wave ∞`)** that keeps expanding test depth, catching regressions, and fixing defects via TDD until the session's token budget is exhausted.

Since the previous QA baseline (`docs/BAO_CAO_NGHIEM_THU_KIEM_DINH.md` on 2026-11-19 at 80 tests), four major architectural upgrades landed (`144` current tests: `92` Backend + `52` Frontend):
1. Password authentication (`/dang-nhap`), PBKDF2 + HMAC-SHA256 `ubnd_auth_token` cookies, fail-closed SSR layout loader, and granular RBAC flags (`can_manage_docs`, `can_approve_doc_requests`, `can_manage_tasks`, `private_repo_access`).
2. Direct binary attachment viewer (`DirectDocumentViewerDialog` + `GET /api/m04/documents/{doc_id}/file`) and Vietnamese accent-insensitive search (`legal_kb.py` + `vietnamese-search.ts`).
3. Google Gemini 4 Interactions API v1 gateway (`llm_gateway.py` with `store=False`, 4-tier cascade `gemini-4-carbon` → `gemini-4-argon` → `gemini-4-hydrogen` → `gemini-3.5-flash-lite`, M01 follow-up grounding, M02 structured output, M03 hybrid NĐ30 sanitizer, M05 executive report, M07 live probe & secret scrubbing).
4. SSR parallel loader (`Promise.allSettled`), route `shouldRevalidate` optimizations (`workspace-layout.tsx`, `m04-official-docs.tsx`, `m07-admin.tsx`), ViewTransition anti-jitter fixes, and pinned M01 scroll behavior.

Baseline reconnaissance already exposed a live SQLite connection leak (`ResourceWarning: unclosed database` in `backend/tests/test_gemini_llm_gateway.py:97` and `deploy/scripts/backup-sqlite.sh:22`) and zero direct unit coverage of the SSR `loader()` / `shouldRevalidate()` functions.

## 2. Orchestrated Skills

Every phase and wave applies the installed testing and debugging skills strictly:
- **`superpowers:test-driven-development` & `superpowers:systematic-debugging`:** Iron Law — every bug discovered in any wave gets a minimal reproducing test watched failing (`RED`) before any production fix (`GREEN`), followed by full-suite verification.
- **`superpowers:verification-before-completion`:** Zero unverified claims; every wave records exact command exit codes and test counts in `docs/QA_CONTINUOUS_LOOP_LOG.md`.
- **`verification` (Full-Story Verification):** Walks complete data boundaries (`Browser UI → Client fetch/cookie → React Router SSR / Proxy → FastAPI Router → SQLite / Session RAM / Gemini 4 Gateway → Rendered DOM`).
- **`chrome-devtools`, `a11y-debugging` & `web-design-guidelines`:** Drives headless/live Chrome against production SSR (`:3000` ↔ `:8000`) to audit Accessibility Trees (`take_snapshot`), console/network zero-error invariants, orphaned inputs, keyboard focus & modal focus traps, contrast/tap targets, and responsive viewports (`375x812`, `1280x850`, `1440x900`).

## 3. Goals, Non-Goals & Anti-Goals

- **Goals:**
  1. Eliminate all `ResourceWarning` / unclosed SQLite handles and build a deterministic CLI test-gate runner (`deploy/scripts/continuous_test_loop.py`) that enforces `-W error::ResourceWarning` on Python `unittest`, Frontend `node:test`, `npm run typecheck`, `npm run build`, and `api/ssr.js` HTTP smoke tests.
  2. Close structural test gaps across Auth/RBAC cross-tenant token replay, binary M04 file streaming, `NFC` vs `NFD` decomposed Vietnamese Unicode search, `72`-combination NĐ30 + noisy Gemini 4 sanitization, and real runtime execution of Frontend SSR `loader()` / `shouldRevalidate()` / `/api/*` proxy boundaries.
  3. Execute full-story live browser + accessibility verification across all 5 demo accounts × 4 departments (`VP`, `KT`, `VHXH`, `NNMT`) × 7 modules (`M01`–`M07`) + cloned tenant (`Phường Đa Kao`) + live IPv4 production (`ubnd-ai-frontend.vercel.app` ↔ `ubnd-ai-backend.onrender.com`).
  4. Run an **unbounded iterative wave loop (`Wave 1, Wave 2, …`)** where each wave designs deeper adversarial/chaos/fuzz/UI tests, fixes any uncovered defect via TDD, commits cleanly, appends telemetry to `docs/QA_CONTINUOUS_LOOP_LOG.md`, and immediately starts the next wave without stopping until session tokens run out.
- **Non-Goals:**
  - Adding speculative product features unrelated to correctness, security, accessibility, NĐ30 compliance, or performance stability.
  - Modifying `.github/workflows/ci-deploy.yml` or pushing to the backup monorepo `LuongCaoChanHuyIT/app-ai-ubnd`.
- **Anti-Goals:**
  - Re-running the exact same static test command in a spin-loop without adding new adversarial coverage or browser/fuzz probes per wave (wastes tokens without finding bugs).
  - Fixing any discovered bug without first writing a failing regression test (`RED`).
  - Making live paid LLM calls without user-provided keys; offline deterministic + mocked Gemini Interactions API tests must remain 100% network-independent, while live production checks use stdlib HTTP with IPv4 fallback.

## 4. Constraints

- Python Backend tests MUST pass with `PYTHONWARNINGS="error::ResourceWarning"` (`.venv/bin/python -W error::ResourceWarning -m unittest discover -s backend/tests -p "test_*.py"`).
- Frontend verification MUST pass `npm test`, `npm run typecheck`, and `npm run build` inside `app/` with zero TypeScript or runtime errors.
- Every `client.interactions.create(...)` call in `backend/services/llm_gateway.py` MUST enforce `store=False`, and `scrub_secrets` MUST redact `AIza...` and `sk-...` tokens across all error paths.
- Browser E2E checks MUST verify `0 console.error`, `0 pageerror`, `0` HTTP `5xx` responses, and `document.documentElement.scrollWidth <= document.documentElement.clientWidth` at `375x812`, `1280x850`, and `1440x900`.
- `deploy/scripts/verify-live-deployment.py` MUST support IPv4-first resolution (or retry seamlessly when host IPv6 blackholes) so live Vercel + Render verification succeeds deterministically on IPv4-only networks.

## 5. Approaches Considered

1. **Shell `while true` spin-loop re-running existing unit tests (Rejected):** Burns tokens/CPU repeating identical assertions without expanding state-space coverage or exercising SSR/DOM/a11y boundaries.
2. **Browser-only manual clicking loop without unit test pinning (Rejected):** Slow per-turn token burn, non-reproducible findings, and violates TDD if fixes aren't locked into fast automated suites.
3. **Layered Baseline Hardening + Progressive Adversarial Wave Loop (Selected):** Tasks 1–5 lock down zero-warning harness automation, security/Unicode/NĐ30/SSR unit-integration gaps, and full-story browser + a11y baseline; Task 6 then runs numbered, non-repeating adversarial waves (concurrency stress, multi-module stateful chains, WCAG/WIG deep audit, fault injection, property-based API fuzzing) until token exhaustion, pinning every finding as a permanent automated test.
