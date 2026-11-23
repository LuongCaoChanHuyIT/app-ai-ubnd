# Nhật Ký Vòng Lặp Kiểm Thử Toàn Diện Liên Tục (Continuous QA Loop Ledger)

Tệp này ghi nhận tự động kết quả kiểm chứng thực tế qua từng Wave kiểm thử đối kháng.

---

## Wave 0 — Baseline Hygiene & Gate Bootstrap
- **Timestamp:** `2026-11-23 09:37:20 UTC` | **Status:** **PASS** | **Total Duration:** `21.95s`

| Gate Step | Status | Duration | Summary |
| :--- | :---: | :---: | :--- |
| Backend Strict Unittest (-W error::ResourceWarning) | `PASS` | `10.05s` | Ran 96 tests in 9.246s — OK (0 ResourceWarning) |
| Frontend Node Tests (npm test) | `PASS` | `4.43s` | pass 52 / fail 0 |
| Frontend Typecheck (react-router typegen && tsc) | `PASS` | `4.82s` | > react-router typegen && tsc |
| Frontend Production SSR Build (npm run build) | `PASS` | `2.39s` | ✓ built in 316ms |
| Vercel Node SSR Entrypoint Smoke (api/ssr.js) | `PASS` | `0.26s` | SSR /hello-check HTTP 200 OK |

**Wave Notes:**
- Closed raw sqlite3 connections with contextlib.closing; added IPv4 fallback to verify-live-deployment.py


## Wave 1 — Security, Cross-Tenant Replay, Binary RBAC & NFD Unicode
- **Timestamp:** `2026-11-23 09:41:53 UTC` | **Status:** **FAIL** | **Total Duration:** `21.66s`

| Gate Step | Status | Duration | Summary |
| :--- | :---: | :---: | :--- |
| Backend Strict Unittest (-W error::ResourceWarning) | `FAIL` | `11.78s` | FAILED (failures=2) |
| Frontend Node Tests (npm test) | `PASS` | `4.50s` | pass 53 / fail 0 |
| Frontend Typecheck (react-router typegen && tsc) | `PASS` | `5.38s` | > react-router typegen && tsc |

**Wave Notes:**
- Fixed NFD Vietnamese query tokenization bug in legal_kb.py; blocked null/control-char filenames (CWE-158) + pre-parse RBAC check on M04 attachments; hardened login SSR & client ?next= open-redirect guard


## Wave 1 — Security, Cross-Tenant Replay, Binary RBAC & NFD Unicode (Verified GREEN)
- **Timestamp:** `2026-11-23 09:43:54 UTC` | **Status:** **FAIL** | **Total Duration:** `16.45s`

| Gate Step | Status | Duration | Summary |
| :--- | :---: | :---: | :--- |
| Backend Strict Unittest (-W error::ResourceWarning) | `FAIL` | `7.60s` | FAILED (errors=13) |
| Frontend Node Tests (npm test) | `PASS` | `4.38s` | pass 53 / fail 0 |
| Frontend Typecheck (react-router typegen && tsc) | `PASS` | `4.47s` | > react-router typegen && tsc |

**Wave Notes:**
- Blocked both raw and percent-encoded (%00..%1f) null/control-char filenames; verified NFD==NFC ranking parity & cross-tenant binary isolation


## Wave 1 — Security, Cross-Tenant Replay, Binary RBAC & NFD Unicode (GREEN)
- **Timestamp:** `2026-11-23 09:44:40 UTC` | **Status:** **PASS** | **Total Duration:** `16.62s`

| Gate Step | Status | Duration | Summary |
| :--- | :---: | :---: | :--- |
| Backend Strict Unittest (-W error::ResourceWarning) | `PASS` | `7.78s` | Ran 100 tests in 7.134s — OK (0 ResourceWarning) |
| Frontend Node Tests (npm test) | `PASS` | `4.37s` | pass 53 / fail 0 |
| Frontend Typecheck (react-router typegen && tsc) | `PASS` | `4.47s` | > react-router typegen && tsc |

