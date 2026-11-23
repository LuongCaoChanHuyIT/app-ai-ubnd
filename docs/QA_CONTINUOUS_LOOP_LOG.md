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


## Wave 2 — 72-Matrix ND30, Gemini 4 Cascade & Dossier Diff Fuzz
- **Timestamp:** `2026-11-23 09:47:44 UTC` | **Status:** **FAIL** | **Total Duration:** `20.52s`

| Gate Step | Status | Duration | Summary |
| :--- | :---: | :---: | :--- |
| Backend Strict Unittest (-W error::ResourceWarning) | `FAIL` | `10.35s` | FAILED (failures=1) |
| Frontend Node Tests (npm test) | `PASS` | `4.40s` | pass 53 / fail 0 |
| Frontend Typecheck (react-router typegen && tsc) | `PASS` | `5.77s` | > react-router typegen && tsc |

**Wave Notes:**
- Fixed multiline Kính gửi recipient leakage & markdown link deletion in sanitize_llm_nd30_body; fixed Vietnamese thousand-separator area parsing (1.250 m2 / 1.250,5 m2) in dossier_diff.py


## Wave 2 — 72-Matrix ND30, Gemini 4 Cascade & Dossier Diff Fuzz (GREEN)
- **Timestamp:** `2026-11-23 09:49:18 UTC` | **Status:** **PASS** | **Total Duration:** `30.42s`

| Gate Step | Status | Duration | Summary |
| :--- | :---: | :---: | :--- |
| Backend Strict Unittest (-W error::ResourceWarning) | `PASS` | `17.31s` | Ran 104 tests in 15.491s — OK (0 ResourceWarning) |
| Frontend Node Tests (npm test) | `PASS` | `4.75s` | pass 53 / fail 0 |
| Frontend Typecheck (react-router typegen && tsc) | `PASS` | `8.36s` | > react-router typegen && tsc |

**Wave Notes:**
- Fixed m2 unit '2' digit bleed in _normalize_field_value('dien_tich'), thousand-separator area parsing, and multiline Kính gửi / markdown link sanitizer


## Wave 3 — SSR Loaders, shouldRevalidate & Multi-Set-Cookie Proxy Contracts
- **Timestamp:** `2026-11-23 09:51:56 UTC` | **Status:** **PASS** | **Total Duration:** `25.14s`

| Gate Step | Status | Duration | Summary |
| :--- | :---: | :---: | :--- |
| Backend Strict Unittest (-W error::ResourceWarning) | `PASS` | `11.22s` | Ran 104 tests in 10.225s — OK (0 ResourceWarning) |
| Frontend Node Tests (npm test) | `PASS` | `4.52s` | pass 56 / fail 0 |
| Frontend Typecheck (react-router typegen && tsc) | `PASS` | `5.97s` | > react-router typegen && tsc |
| Frontend Production SSR Build (npm run build) | `PASS` | `3.13s` | ✓ built in 632ms |
| Vercel Node SSR Entrypoint Smoke (api/ssr.js) | `PASS` | `0.30s` | SSR /hello-check HTTP 200 OK |

**Wave Notes:**
- Fixed missing ?dept=VP masking in shouldRevalidate across layout/M04/M07; preserved multiple Set-Cookie headers via getSetCookie() in api-proxy.ts; verified SSR fail-closed auth & dept lock over HTTP


## Wave 4 — Full-Story Browser E2E, Accessibility Audit & Live Production Verify
- **Timestamp:** `2026-11-23 10:03:10 UTC` | **Status:** **PASS** | **Total Duration:** `60.51s`

| Gate Step | Status | Duration | Summary |
| :--- | :---: | :---: | :--- |
| Backend Strict Unittest (-W error::ResourceWarning) | `PASS` | `10.82s` | Ran 104 tests in 10.083s — OK (0 ResourceWarning) |
| Frontend Node Tests (npm test) | `PASS` | `4.44s` | pass 56 / fail 0 |
| Frontend Typecheck (react-router typegen && tsc) | `PASS` | `5.56s` | > react-router typegen && tsc |
| Frontend Production SSR Build (npm run build) | `PASS` | `3.01s` | ✓ built in 552ms |
| Vercel Node SSR Entrypoint Smoke (api/ssr.js) | `PASS` | `0.29s` | SSR /hello-check HTTP 200 OK |
| Live Vercel + Render E2E Verification (--ipv4) | `PASS` | `36.39s` | } |

**Wave Notes:**
- Headless Chrome CDP E2E + Accessibility.getFullAXTree passed 12/12 phases across 1440x900, 1280x850, 375x812 (0 console.error, 0 pageerror, 0 HTTP 5xx); verified live Vercel + Render over IPv4


## Wave 5 — Concurrent 16-Thread SQLite WAL & 4D Session Deep-Copy Isolation
- **Timestamp:** `2026-11-23 10:05:12 UTC` | **Status:** **FAIL** | **Total Duration:** `20.87s`

| Gate Step | Status | Duration | Summary |
| :--- | :---: | :---: | :--- |
| Backend Strict Unittest (-W error::ResourceWarning) | `FAIL` | `10.71s` | FAILED (errors=26) |
| Frontend Node Tests (npm test) | `PASS` | `4.45s` | pass 56 / fail 0 |
| Frontend Typecheck (react-router typegen && tsc) | `PASS` | `5.71s` | > react-router typegen && tsc |

**Wave Notes:**
- Enabled SQLite WAL + busy_timeout=15000; fixed shallow-copy dict/list mutation leak in EphemeralSessionStore; verified 16-thread multi-tenant stress


## Wave 5 — Concurrent 16-Thread SQLite WAL & 4D Session Deep-Copy Isolation (GREEN)
- **Timestamp:** `2026-11-23 10:06:01 UTC` | **Status:** **PASS** | **Total Duration:** `21.57s`

| Gate Step | Status | Duration | Summary |
| :--- | :---: | :---: | :--- |
| Backend Strict Unittest (-W error::ResourceWarning) | `PASS` | `11.42s` | Ran 107 tests in 10.652s — OK (0 ResourceWarning) |
| Frontend Node Tests (npm test) | `PASS` | `4.48s` | pass 56 / fail 0 |
| Frontend Typecheck (react-router typegen && tsc) | `PASS` | `5.67s` | > react-router typegen && tsc |

**Wave Notes:**
- Enabled SQLite WAL + busy_timeout=15000; deep-copied EphemeralSessionStore snapshots; passed 16-thread multi-tenant stress


## Wave 6 — End-to-End Cross-Module Stateful Chains & M04 kho_rieng IDOR Fix
- **Timestamp:** `2026-11-23 10:08:20 UTC` | **Status:** **PASS** | **Total Duration:** `22.62s`

| Gate Step | Status | Duration | Summary |
| :--- | :---: | :---: | :--- |
| Backend Strict Unittest (-W error::ResourceWarning) | `PASS` | `12.40s` | Ran 109 tests in 11.501s — OK (0 ResourceWarning) |
| Frontend Node Tests (npm test) | `PASS` | `4.48s` | pass 56 / fail 0 |
| Frontend Typecheck (react-router typegen && tsc) | `PASS` | `5.74s` | > react-router typegen && tsc |

**Wave Notes:**
- Fixed cross-department kho_rieng IDOR in GET /api/m04/update-requests and PATCH /api/m04/update-requests/{id}/review; verified full M05->M01->M02->M03->M06 and M04->M01->M07 chains


## Wave 7 — Deep WIG & WCAG 2.2 Label, rel=noopener, Button Type & AutoFocus Invariants
- **Timestamp:** `2026-11-23 10:10:21 UTC` | **Status:** **PASS** | **Total Duration:** `28.94s`

| Gate Step | Status | Duration | Summary |
| :--- | :---: | :---: | :--- |
| Backend Strict Unittest (-W error::ResourceWarning) | `PASS` | `12.72s` | Ran 109 tests in 11.857s — OK (0 ResourceWarning) |
| Frontend Node Tests (npm test) | `PASS` | `4.53s` | pass 57 / fail 0 |
| Frontend Typecheck (react-router typegen && tsc) | `PASS` | `8.42s` | > react-router typegen && tsc |
| Frontend Production SSR Build (npm run build) | `PASS` | `2.99s` | ✓ built in 557ms |
| Vercel Node SSR Entrypoint Smoke (api/ssr.js) | `PASS` | `0.28s` | SSR /hello-check HTTP 200 OK |

**Wave Notes:**
- Fixed unlabeled sourceUrlDraft Input in DirectDocumentViewerDialog with explicit htmlFor/id; added rel=noopener noreferrer in welcome.tsx; locked static WIG/WCAG 2.2 scanner across all TSX files


## Wave 8 — Upstream Chaos, Whitespace Schema Hardening & Malformed Cookie Recovery
- **Timestamp:** `2026-11-23 10:16:50 UTC` | **Status:** **PASS** | **Total Duration:** `23.37s`

| Gate Step | Status | Duration | Summary |
| :--- | :---: | :---: | :--- |
| Backend Strict Unittest (-W error::ResourceWarning) | `PASS` | `13.36s` | Ran 112 tests in 12.383s — OK (0 ResourceWarning) |
| Frontend Node Tests (npm test) | `PASS` | `4.57s` | pass 58 / fail 0 |
| Frontend Typecheck (react-router typegen && tsc) | `PASS` | `5.44s` | > react-router typegen && tsc |

**Wave Notes:**
- Enforced ConfigDict(str_strip_whitespace=True) across all write/query Pydantic schemas blocking whitespace-only payloads (422); wrapped corrupt 200 HTML bodies into localized ApiError(502) and localized 429/502/503/504


## Wave 9 — Property Fuzzing (seed=20261132): ND30 Tight Symbol/Date Split, Markdown XSS/ReDoS & Email Guards
- **Timestamp:** `2026-11-23 10:20:51 UTC` | **Status:** **PASS** | **Total Duration:** `27.97s`

| Gate Step | Status | Duration | Summary |
| :--- | :---: | :---: | :--- |
| Backend Strict Unittest (-W error::ResourceWarning) | `PASS` | `18.22s` | Ran 114 tests in 17.484s — OK (0 ResourceWarning) |
| Frontend Node Tests (npm test) | `PASS` | `4.45s` | pass 60 / fail 0 |
| Frontend Typecheck (react-router typegen && tsc) | `PASS` | `5.30s` | > react-router typegen && tsc |

**Wave Notes:**
- Fixed tight <3-space Số:/date-place column split in parseNd30PreviewSections; added strict email format validator on UserCreateRequest & CloneTenantRequest; passed 160 seeded PRNG property checks


## Wave 10 — SSRF Cloud Metadata/Loopback Defense & DOCX Decompression Bomb Protection
- **Timestamp:** `2026-11-23 10:27:31 UTC` | **Status:** **FAIL** | **Total Duration:** `41.51s`

| Gate Step | Status | Duration | Summary |
| :--- | :---: | :---: | :--- |
| Backend Strict Unittest (-W error::ResourceWarning) | `FAIL` | `22.13s` | FAILED (failures=1) |
| Frontend Node Tests (npm test) | `PASS` | `4.57s` | pass 60 / fail 0 |
| Frontend Typecheck (react-router typegen && tsc) | `PASS` | `9.35s` | > react-router typegen && tsc |
| Frontend Production SSR Build (npm run build) | `PASS` | `5.01s` | ✓ built in 913ms |
| Vercel Node SSR Entrypoint Smoke (api/ssr.js) | `PASS` | `0.45s` | SSR /hello-check HTTP 200 OK |

**Wave Notes:**
- Blocked non-http(s), AWS/GCP/Alibaba cloud metadata IPs (169.254.169.254, ::ffff:169.254.169.254, metadata.google.internal) and prod loopback SSRF on M07 connectors; capped uncompressed DOCX XML at 15 MB returning HTTP 413


## Wave 10 — SSRF Cloud Metadata/Loopback Defense & DOCX Decompression Bomb Protection (GREEN)
- **Timestamp:** `2026-11-23 10:29:43 UTC` | **Status:** **PASS** | **Total Duration:** `29.53s`

| Gate Step | Status | Duration | Summary |
| :--- | :---: | :---: | :--- |
| Backend Strict Unittest (-W error::ResourceWarning) | `PASS` | `18.64s` | Ran 116 tests in 17.626s — OK (0 ResourceWarning) |
| Frontend Node Tests (npm test) | `PASS` | `4.47s` | pass 60 / fail 0 |
| Frontend Typecheck (react-router typegen && tsc) | `PASS` | `6.42s` | > react-router typegen && tsc |

**Wave Notes:**
- Blocked non-http(s), AWS/GCP/Alibaba cloud metadata IPs and prod loopback SSRF on M07 connectors + DB read path; capped uncompressed DOCX XML at 15 MB returning HTTP 413


## Wave 11 — Unaccented M01 Multi-Turn Grounding, 16-Mode Sample Dossier Matrix & DB SSRF Guard
- **Timestamp:** `2026-11-23 10:33:09 UTC` | **Status:** **FAIL** | **Total Duration:** `28.56s`

| Gate Step | Status | Duration | Summary |
| :--- | :---: | :---: | :--- |
| Backend Strict Unittest (-W error::ResourceWarning) | `FAIL` | `18.57s` | FAILED (errors=2) |
| Frontend Node Tests (npm test) | `PASS` | `4.46s` | pass 60 / fail 0 |
| Frontend Typecheck (react-router typegen && tsc) | `PASS` | `5.53s` | > react-router typegen && tsc |

**Wave Notes:**
- Fixed unaccented/NFD M01 follow-up turn grounding via folded_followup_markers; verified all 4 departments x 4 M05 process modes (16 runs) & DB-level SSRF fail-closed config


## Wave 11 — Unaccented M01 Multi-Turn Grounding, 16-Mode Sample Dossier Matrix & DB SSRF Guard (GREEN)
- **Timestamp:** `2026-11-23 10:35:38 UTC` | **Status:** **PASS** | **Total Duration:** `31.39s`

| Gate Step | Status | Duration | Summary |
| :--- | :---: | :---: | :--- |
| Backend Strict Unittest (-W error::ResourceWarning) | `PASS` | `19.49s` | Ran 119 tests in 18.674s — OK (0 ResourceWarning) |
| Frontend Node Tests (npm test) | `PASS` | `4.45s` | pass 60 / fail 0 |
| Frontend Typecheck (react-router typegen && tsc) | `PASS` | `7.45s` | > react-router typegen && tsc |

**Wave Notes:**
- Fixed unaccented/NFD M01 follow-up turn grounding via folded_followup_markers; verified all 4 departments x 4 M05 process modes (16 runs) & DB-level SSRF fail-closed config


## Wave 12 — Unaccented & NFD Parity Across M02 Theme Classifier, M01 Draft Genre & M03 ND30 Engine
- **Timestamp:** `2026-11-23 10:40:54 UTC` | **Status:** **PASS** | **Total Duration:** `38.95s`

| Gate Step | Status | Duration | Summary |
| :--- | :---: | :---: | :--- |
| Backend Strict Unittest (-W error::ResourceWarning) | `PASS` | `25.51s` | Ran 123 tests in 24.609s — OK (0 ResourceWarning) |
| Frontend Node Tests (npm test) | `PASS` | `4.46s` | pass 60 / fail 0 |
| Frontend Typecheck (react-router typegen && tsc) | `PASS` | `8.98s` | > react-router typegen && tsc |

**Wave Notes:**
- Fixed NFD/unaccented doc_type symbol corruption ('QuyếT ĐịNh' -> 'Quyết định' QĐ-UBND), unaccented Chairman personal authority triggers, unaccented M02 theme classification, and unaccented M01 soan_thao genre inference


## Wave 13 — M03 Authority Signer Toggle Idempotence, Full SSR Build & Expanded Chrome CDP E2E (M05/M06/M07)
- **Timestamp:** `2026-11-23 10:49:54 UTC` | **Status:** **FAIL** | **Total Duration:** `31.93s`

| Gate Step | Status | Duration | Summary |
| :--- | :---: | :---: | :--- |
| Backend Strict Unittest (-W error::ResourceWarning) | `FAIL` | `18.76s` | ResourceWarning detected in output (exit=1) |
| Frontend Node Tests (npm test) | `FAIL` | `4.47s` | pass 60 / fail 1 |
| Frontend Typecheck (react-router typegen && tsc) | `PASS` | `5.56s` | > react-router typegen && tsc |
| Frontend Production SSR Build (npm run build) | `PASS` | `2.84s` | ✓ built in 397ms |
| Vercel Node SSR Entrypoint Smoke (api/ssr.js) | `PASS` | `0.30s` | SSR /hello-check HTTP 200 OK |

**Wave Notes:**
- Fixed applyAuthoritySignerOverride newline-eating footer bug + Unicode lookahead for Công văn/Quyết định toggles; expanded e2e_cdp_audit.mjs across M05 sample dossier/viewer, M06 task creation/search, and M07 5-tab tenant clone/switch


## Wave 13 — M03 Authority Signer Toggle Idempotence, Full SSR Build & Expanded Chrome CDP E2E (GREEN)
- **Timestamp:** `2026-11-23 10:51:50 UTC` | **Status:** **PASS** | **Total Duration:** `39.82s`

| Gate Step | Status | Duration | Summary |
| :--- | :---: | :---: | :--- |
| Backend Strict Unittest (-W error::ResourceWarning) | `PASS` | `23.67s` | Ran 124 tests in 22.631s — OK (0 ResourceWarning) |
| Frontend Node Tests (npm test) | `PASS` | `4.69s` | pass 61 / fail 0 |
| Frontend Typecheck (react-router typegen && tsc) | `PASS` | `7.49s` | > react-router typegen && tsc |
| Frontend Production SSR Build (npm run build) | `PASS` | `3.63s` | ✓ built in 700ms |
| Vercel Node SSR Entrypoint Smoke (api/ssr.js) | `PASS` | `0.34s` | SSR /hello-check HTTP 200 OK |

**Wave Notes:**
- Fixed applyAuthoritySignerOverride newline-eating footer bug + blank-line guard + Unicode lookahead for Công văn/Quyết định toggles; expanded e2e_cdp_audit.mjs across M05 sample dossier/viewer, M06 task creation/search, and M07 5-tab tenant clone/switch


## Wave 14 — Audit Log Secret Redaction, Cross-Tenant Logout Guard & SQLite WAL Online Backup
- **Timestamp:** `2026-11-23 10:58:30 UTC` | **Status:** **PASS** | **Total Duration:** `30.27s`

| Gate Step | Status | Duration | Summary |
| :--- | :---: | :---: | :--- |
| Backend Strict Unittest (-W error::ResourceWarning) | `PASS` | `19.98s` | Ran 127 tests in 19.052s — OK (0 ResourceWarning) |
| Frontend Node Tests (npm test) | `PASS` | `4.48s` | pass 61 / fail 0 |
| Frontend Typecheck (react-router typegen && tsc) | `PASS` | `5.81s` | > react-router typegen && tsc |

**Wave Notes:**
- Centralized _redact_audit_detail in db.log_audit (AIza/sk-/Bearer/key=/password=/cookie), enforced token_tid check on POST /api/auth/logout, and verified online WAL multi-tenant backup + retention pruning


## Wave 15 — ND30 Clerical Fuzzing: Đặc khu (Luật 65/2025/QH15), Roman Wards, Duplicate Số Strip & NFD/Unaccented Expired Laws
- **Timestamp:** `2026-11-23 11:01:49 UTC` | **Status:** **PASS** | **Total Duration:** `34.67s`

| Gate Step | Status | Duration | Summary |
| :--- | :---: | :---: | :--- |
| Backend Strict Unittest (-W error::ResourceWarning) | `PASS` | `22.82s` | Ran 131 tests in 21.536s — OK (0 ResourceWarning) |
| Frontend Node Tests (npm test) | `PASS` | `4.64s` | pass 61 / fail 0 |
| Frontend Typecheck (react-router typegen && tsc) | `PASS` | `7.21s` | > react-router typegen && tsc |

**Wave Notes:**
- Fixed parse_commune_identity (NFD, Đặc khu, Roman-numeral wards), clean_subject_title (NFD & unaccented Ve viec/doc_type), format_legal_basis_line (duplicate số doc_num), and audit_nd30_draft NFD/unaccented expired laws


## Wave 16 — PDF FlateDecode Zlib-Bomb Guard (413), UTF-8 BOM JSON/CSV Support & PDF TJ Array Extraction
- **Timestamp:** `2026-11-23 11:05:11 UTC` | **Status:** **PASS** | **Total Duration:** `39.93s`

| Gate Step | Status | Duration | Summary |
| :--- | :---: | :---: | :--- |
| Backend Strict Unittest (-W error::ResourceWarning) | `PASS` | `21.08s` | Ran 134 tests in 20.013s — OK (0 ResourceWarning) |
| Frontend Node Tests (npm test) | `PASS` | `4.42s` | pass 61 / fail 0 |
| Frontend Typecheck (react-router typegen && tsc) | `PASS` | `9.08s` | > react-router typegen && tsc |
| Frontend Production SSR Build (npm run build) | `PASS` | `4.96s` | ✓ built in 989ms |
| Vercel Node SSR Entrypoint Smoke (api/ssr.js) | `PASS` | `0.39s` | SSR /hello-check HTTP 200 OK |

**Wave Notes:**
- Capped PDF zlib stream inflation at 15 MB (HTTP 413), decoded .txt/.md/.csv/.json via utf-8-sig to strip UTF-8 BOM, and added PDF TJ kerning array + escaped parenthesis extraction


## Wave 17 — Immediate Token Revocation on Password Reset (CWE-613), Stateful RBAC Fuzzing & Standalone Repo Export
- **Timestamp:** `2026-11-23 11:08:34 UTC` | **Status:** **PASS** | **Total Duration:** `31.14s`

| Gate Step | Status | Duration | Summary |
| :--- | :---: | :---: | :--- |
| Backend Strict Unittest (-W error::ResourceWarning) | `PASS` | `20.92s` | Ran 137 tests in 20.098s — OK (0 ResourceWarning) |
| Frontend Node Tests (npm test) | `PASS` | `4.46s` | pass 61 / fail 0 |
| Frontend Typecheck (react-router typegen && tsc) | `PASS` | `5.76s` | > react-router typegen && tsc |

**Wave Notes:**
- Bound password_hash fingerprint (pvh) into HMAC session tokens so admin password resets immediately revoke pre-existing tokens (401); verified 16-step seeded RBAC state machine & split-and-push-repos export


## Wave 18 — Dossier Diff 1000x Currency Thousand-Separator Fix, ASCII VND & NFC Parser Normalization
- **Timestamp:** `2026-11-23 11:12:10 UTC` | **Status:** **PASS** | **Total Duration:** `50.46s`

| Gate Step | Status | Duration | Summary |
| :--- | :---: | :---: | :--- |
| Backend Strict Unittest (-W error::ResourceWarning) | `PASS` | `35.92s` | Ran 139 tests in 34.326s — OK (0 ResourceWarning) |
| Frontend Node Tests (npm test) | `PASS` | `4.60s` | pass 61 / fail 0 |
| Frontend Typecheck (react-router typegen && tsc) | `PASS` | `9.94s` | > react-router typegen && tsc |

**Wave Notes:**
- Fixed _normalize_field_value('so_tien') treating '1.250 triệu đồng' (1.25B) as '1,25 triệu đồng' (1.25M), added ASCII VND currency extraction, and normalized all parsed uploads & dossier fields to NFC


## Wave 19 — GFM Pipeless/Escaped Table Parser, h5/h6 Clamping, M05 Pipe Escaping, Full SSR Build & Live Prod Verify
- **Timestamp:** `2026-11-23 11:15:07 UTC` | **Status:** **PASS** | **Total Duration:** `66.68s`

| Gate Step | Status | Duration | Summary |
| :--- | :---: | :---: | :--- |
| Backend Strict Unittest (-W error::ResourceWarning) | `PASS` | `20.29s` | Ran 140 tests in 19.340s — OK (0 ResourceWarning) |
| Frontend Node Tests (npm test) | `PASS` | `4.54s` | pass 62 / fail 0 |
| Frontend Typecheck (react-router typegen && tsc) | `PASS` | `7.84s` | > react-router typegen && tsc |
| Frontend Production SSR Build (npm run build) | `PASS` | `4.18s` | ✓ built in 945ms |
| Vercel Node SSR Entrypoint Smoke (api/ssr.js) | `PASS` | `0.38s` | SSR /hello-check HTTP 200 OK |
| Live Vercel + Render E2E Verification (--ipv4) | `PASS` | `29.45s` | } |

**Wave Notes:**
- Fixed splitRawTableCells in markdown-helpers.ts for outer-pipeless 2-col tables, \| escapes & inline-code pipes; clamped h5/h6 headings; escaped '|' in M05 Markdown tables; verified full SSR build & live Vercel<->Render


## Wave 20 — Inline Attachment Anti-XSS (nosniff + CSP + Safe MIME) & Strict Hostname source_url Validation
- **Timestamp:** `2026-11-23 11:18:18 UTC` | **Status:** **PASS** | **Total Duration:** `32.49s`

| Gate Step | Status | Duration | Summary |
| :--- | :---: | :---: | :--- |
| Backend Strict Unittest (-W error::ResourceWarning) | `PASS` | `22.39s` | Ran 142 tests in 21.407s — OK (0 ResourceWarning) |
| Frontend Node Tests (npm test) | `PASS` | `4.46s` | pass 62 / fail 0 |
| Frontend Typecheck (react-router typegen && tsc) | `PASS` | `5.64s` | > react-router typegen && tsc |

**Wave Notes:**
- Added X-Content-Type-Options: nosniff, Content-Security-Policy on non-PDF inline streams, neutralized text/html & image/svg MIME types, and enforced parsed hostname + safe-char checks in _validate_safe_source_url & isSafeHttpUrl


## Wave 21 — LLM Gateway Empty-Choices/Null-Content Crash Fix, Redirect Lock & Env SSRF Guard
- **Timestamp:** `2026-11-23 11:21:14 UTC` | **Status:** **PASS** | **Total Duration:** `34.46s`

| Gate Step | Status | Duration | Summary |
| :--- | :---: | :---: | :--- |
| Backend Strict Unittest (-W error::ResourceWarning) | `PASS` | `22.32s` | Ran 144 tests in 21.392s — OK (0 ResourceWarning) |
| Frontend Node Tests (npm test) | `PASS` | `4.55s` | pass 62 / fail 0 |
| Frontend Typecheck (react-router typegen && tsc) | `PASS` | `7.59s` | > react-router typegen && tsc |

**Wave Notes:**
- Fixed IndexError/AttributeError on OpenAI-compatible choices=[] or content=null responses, enforced follow_redirects=False, and validated GEMINI_BASE_URL/LLM_BASE_URL env vars against SSRF


## Wave 22 — Global Security Headers, Auth/Admin Cache-Control no-store, Proxy Header Forwarding & Full SSR Build
- **Timestamp:** `2026-11-23 11:23:39 UTC` | **Status:** **PASS** | **Total Duration:** `39.15s`

| Gate Step | Status | Duration | Summary |
| :--- | :---: | :---: | :--- |
| Backend Strict Unittest (-W error::ResourceWarning) | `PASS` | `22.31s` | Ran 145 tests in 21.279s — OK (0 ResourceWarning) |
| Frontend Node Tests (npm test) | `PASS` | `4.57s` | pass 62 / fail 0 |
| Frontend Typecheck (react-router typegen && tsc) | `PASS` | `8.06s` | > react-router typegen && tsc |
| Frontend Production SSR Build (npm run build) | `PASS` | `3.90s` | ✓ built in 794ms |
| Vercel Node SSR Entrypoint Smoke (api/ssr.js) | `PASS` | `0.31s` | SSR /hello-check HTTP 200 OK |

**Wave Notes:**
- Added FastAPI security-headers middleware (nosniff, SAMEORIGIN, strict-origin-when-cross-origin, Cache-Control: no-store on /api/auth & /api/m07) and preserved security headers across app/app/routes/api-proxy.ts


## Wave 23 — Reserved 'default' Tenant Slug Collision Guard (409) & Bidirectional M06 Progress/Status Sync
- **Timestamp:** `2026-11-23 11:26:03 UTC` | **Status:** **PASS** | **Total Duration:** `33.93s`

| Gate Step | Status | Duration | Summary |
| :--- | :---: | :---: | :--- |
| Backend Strict Unittest (-W error::ResourceWarning) | `PASS` | `21.34s` | Ran 147 tests in 20.321s — OK (0 ResourceWarning) |
| Frontend Node Tests (npm test) | `PASS` | `4.45s` | pass 62 / fail 0 |
| Frontend Typecheck (react-router typegen && tsc) | `PASS` | `8.14s` | > react-router typegen && tsc |

**Wave Notes:**
- Blocked cloning reserved 'default' tenant slug (409) that duplicated keys in available_tenants, and synchronized M06 status='hoan_thanh' <-> progress=100 bidirectionally


## Wave 24 — HTTPS Secure Cookie Attribute (CWE-614), Complete 3-Cookie Logout Cleanup & M07 Sidebar aria-current Sync
- **Timestamp:** `2026-11-23 11:30:31 UTC` | **Status:** **PASS** | **Total Duration:** `33.12s`

| Gate Step | Status | Duration | Summary |
| :--- | :---: | :---: | :--- |
| Backend Strict Unittest (-W error::ResourceWarning) | `PASS` | `21.21s` | Ran 148 tests in 20.312s — OK (0 ResourceWarning) |
| Frontend Node Tests (npm test) | `PASS` | `4.49s` | pass 63 / fail 0 |
| Frontend Typecheck (react-router typegen && tsc) | `PASS` | `7.42s` | > react-router typegen && tsc |

**Wave Notes:**
- Appended '; Secure' to browser cookies on https: origins, cleared all 3 session cookies (ubnd_auth_token/ubnd_actor_email/ubnd_tenant_slug) with production Secure flag on /api/auth/logout, and normalized M07 tab in workspace-shell


## Wave 25 — Public /api/bootstrap Enumeration Guard (CWE-200), SSR HTTPS Cookie Clear, Full Build & Chrome CDP E2E
- **Timestamp:** `2026-11-23 11:34:42 UTC` | **Status:** **PASS** | **Total Duration:** `35.25s`

| Gate Step | Status | Duration | Summary |
| :--- | :---: | :---: | :--- |
| Backend Strict Unittest (-W error::ResourceWarning) | `PASS` | `21.98s` | Ran 149 tests in 20.814s — OK (0 ResourceWarning) |
| Frontend Node Tests (npm test) | `PASS` | `4.45s` | pass 63 / fail 0 |
| Frontend Typecheck (react-router typegen && tsc) | `PASS` | `5.66s` | > react-router typegen && tsc |
| Frontend Production SSR Build (npm run build) | `PASS` | `2.86s` | ✓ built in 532ms |
| Vercel Node SSR Entrypoint Smoke (api/ssr.js) | `PASS` | `0.30s` | SSR /hello-check HTTP 200 OK |

**Wave Notes:**
- Enforced UBND_SHOW_DEMO_ACCOUNTS on /api/bootstrap to block public RBAC user enumeration, added X-Forwarded-Proto HTTPS Secure flag to SSR fail-closed Set-Cookie, and re-verified 12/12 Chrome CDP E2E


## Wave 26 — Shorthand Legal Citation Search ('Nghị định 101', 'Luật 65', 'Thông tư 85', 'Quyết định 24', '101')
- **Timestamp:** `2026-11-23 11:38:13 UTC` | **Status:** **PASS** | **Total Duration:** `31.34s`

| Gate Step | Status | Duration | Summary |
| :--- | :---: | :---: | :--- |
| Backend Strict Unittest (-W error::ResourceWarning) | `PASS` | `21.06s` | Ran 150 tests in 20.284s — OK (0 ResourceWarning) |
| Frontend Node Tests (npm test) | `PASS` | `4.50s` | pass 63 / fail 0 |
| Frontend Typecheck (react-router typegen && tsc) | `PASS` | `5.78s` | > react-router typegen && tsc |

**Wave Notes:**
- Added _score_shorthand_doc_number in legal_kb.py resolving accented & unaccented '<doc_kind> [số] <number>' and pure numeric doc_number prefix lookups across M04 & M01 without weakening off-topic guardrails


## Wave 27 — Eliminate Fictional Decree 399/2026/NĐ-CP & Lock 12 M01 Starters + 4 M02 Sample Topics Grounding
- **Timestamp:** `2026-11-23 11:41:38 UTC` | **Status:** **PASS** | **Total Duration:** `36.46s`

| Gate Step | Status | Duration | Summary |
| :--- | :---: | :---: | :--- |
| Backend Strict Unittest (-W error::ResourceWarning) | `PASS` | `25.59s` | Ran 151 tests in 24.383s — OK (0 ResourceWarning) |
| Frontend Node Tests (npm test) | `PASS` | `4.61s` | pass 64 / fail 0 |
| Frontend Typecheck (react-router typegen && tsc) | `PASS` | `6.26s` | > react-router typegen && tsc |

**Wave Notes:**
- Replaced leftover fictional 399/2026/NĐ-CP in VP starter chip and M06 refDoc defaults with real Decree 61/2018/NĐ-CP & 107/2021/NĐ-CP; verified all 12 M01 starters and 4 M02 sample topics return grounded citations

