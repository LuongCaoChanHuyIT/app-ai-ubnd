# Digital Ward Workspace (Plan 3: Document Registries, 5-Tab Tasks & 15-Template NĐ30 Split-Pane Authoring) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement the complete `VĂN BẢN` operational workflow (`/van-ban/cong-viec`, `/van-ban/den`, `/van-ban/den/:docId`, `/van-ban/den/tao`, `/van-ban/di`, `/van-ban/di/:docId`) and upgrade `/van-ban/soan-thao` + `/van-ban/soan-thao/:docSlug` to the 15-template Nghị định `30/2020/NĐ-CP` split-pane editor with right-rail AI Copilot, `.docx`/A4 export, and 1-click `"Lưu vào văn bản đi"`.

**Architecture:** Connect incoming dispatch OCR/AI extraction (`POST /api/van-ban/den/extract`), task routing (`tasks` 5 tabs × 7 filter dimensions), ND30 drafting (`draft_documents` autosave across 15 canonical slugs), and outgoing dispatch issuance (`outgoing_documents`) into one unbroken clerical pipeline enforced by `assert_agency_and_security_access` (`UBND`/`DU`/`UBMTTQ` + `thuong`/`mat`/`toi_mat`). Every task assignment or submission automatically emits a `notifications` record and updates the 4 live task cards on `/ai/hoi-dap`.

**Tech Stack:** Python 3.12+, FastAPI, SQLite, `python-docx>=1.1.0` (for `.docx` export), React 19.3, React Router v8.5 SSR, Tailwind CSS v4, TypeScript.

**Spec:** `docs/superpowers/specs/2026-11-26-digital-ward-workspace-18-routes-design.md`

## Global Constraints

- Exact 15 `:docSlug` values on `/van-ban/soan-thao/:docSlug`: `cong-van`, `quyet-dinh`, `thong-bao`, `to-trinh`, `bao-cao`, `giay-moi`, `ke-hoach`, `bien-ban`, `chuong-trinh`, `cong-dien`, `huong-dan`, `quy-che`, `quy-dinh`, `phuong-an`, `giay-gioi-thieu`.
- Incoming dispatches (`/van-ban/den/tao` & `/van-ban/den`) MUST store all 13 clerical fields (`arrival_number`, `doc_number`, `issued_date`, `received_date`, `doc_type`, `issuer`, `field_code`, `title`, `urgency`, `security_level`, `signer`, `due_date`, `assigned_to`) and 6 statuses (`tiep_nhan`, `cho_phan_cong`, `da_phan_cong`, `dang_xu_ly`, `da_xu_ly`, `thu_hoi`).
- `/van-ban/den/tao` requires `clerk`, `dept_head`, `agency_leader`, `ward_admin`, or `super_admin` (`specialist` receives `403`).
- `specialist` and `dept_head` listing `/van-ban/den` or `/van-ban/di` MUST only see dispatches within their `agency_id` that are either assigned to them/their department OR non-confidential (`security_level == 'thuong'`) general dispatches; `security_level in {'mat', 'toi_mat'}` is strictly hidden from unassigned officers.
- `/van-ban/cong-viec` 5 tabs (`can_lam`, `cho_duyet`, `theo_doi`, `da_xong`, `tat_ca`) and 4 `/ai/hoi-dap` live cards MUST compute counts from the exact same `tasks` predicates so numbers never disagree.

## Review Focus

- **Unassigned `specialist` viewing `mat`/`toi_mat` incoming or outgoing dispatches, or `UBND` clerk seeing `DU` dispatches:** Listing and detail endpoints (`/api/van-ban/den*`, `/api/van-ban/di*`) must filter out unauthorized secret and cross-agency rows and return `403` on direct ID probes. (Tested in Task 1)
- **`specialist` bypassing UI to `POST /api/van-ban/den`:** Only `clerk`, `dept_head`, `agency_leader`, `ward_admin`, and `super_admin` may register incoming dispatches; `specialist` must receive `403`. (Tested in Task 1)
- **Count mismatch between `/ai/hoi-dap` 4 live task cards and `/van-ban/cong-viec` tabs/filters:** Submitting a task for approval (`workflow_stage='cho_duyet'`) must simultaneously increment `Đã nộp, chờ duyệt` on `/ai/hoi-dap` and `Chờ duyệt` on `/van-ban/cong-viec`. (Tested in Task 1)
- **AI Copilot in `/van-ban/soan-thao/:docSlug` corrupting Nghị định 30/2020/NĐ-CP two-column header/signer structure:** Copilot rewrites must preserve `ỦY BAN NHÂN DÂN` / `ĐẢNG ỦY` + `CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM` header and `Nơi nhận` + signer footer so the 5-criteria NĐ30 audit still scores valid structure, and `.docx` export produces a valid Word document. (Tested in Task 2)
- **Invalid `:docSlug` URL on `/van-ban/soan-thao/:docSlug` crashing SSR:** Unknown `:docSlug` must return a clean `404` / redirect to `/van-ban/soan-thao` rather than an unhandled exception. (Tested in Task 2 & Task 4)

---

## File Structure

- Create: `backend/routers/dispatches_and_tasks.py` — `/api/van-ban/den/extract` (AI metadata extraction from uploaded PDF/DOCX/TXT), `/api/van-ban/den` (list/create/detail/assign-to-task), `/api/van-ban/di` (list/create/detail/issue-number), and `/api/van-ban/cong-viec` (5-tab + 7-filter list, create, workflow transitions `moi_giao -> dang_xu_ly -> cho_duyet -> da_xong`, notifications trigger).
- Modify: `backend/services/nd30_engine.py` & Create: `backend/routers/drafting_v2.py` — Add `ND30_FIFTEEN_DOC_TYPES` catalog (`15` slugs with agency-aware headers, templates, default structures), `.docx` binary generator `export_nd30_docx_bytes(draft_text: str, title: str) -> bytes`, autosaved `draft_documents` CRUD, contextual AI Copilot turn `POST /api/soan-thao/drafts/{draft_id}/copilot`, `.docx` download, and `POST /api/soan-thao/drafts/{draft_id}/publish-outgoing` (`"Lưu vào văn bản đi"`).
- Modify: `backend/routers/ai_conversations.py`, `backend/schemas.py`, `backend/main.py` — Share exact task-bucket predicate helper between `/api/ai/live-task-cards` and `/api/van-ban/cong-viec`.
- Create: `app/app/routes/vb-cong-viec.tsx`, `app/app/routes/vb-den-list.tsx`, `app/app/routes/vb-den-tao.tsx`, `app/app/routes/vb-den-detail.tsx`, `app/app/routes/vb-di-list.tsx`, `app/app/routes/vb-di-detail.tsx`.
- Create: `app/app/routes/vb-soan-thao-hub.tsx` & `app/app/routes/vb-soan-thao-editor.tsx` — 15-card NĐ30 catalog + draft history at `/van-ban/soan-thao` and split-pane A4 formatting editor + right-rail `<aside aria-label="Trợ lý AI soạn thảo văn bản">` at `/van-ban/soan-thao/:docSlug`.
- Modify: `app/app/lib/api.ts`, `app/app/components/layout/workspace-shell.tsx`, `app/app/routes.ts` — Enable all 4 `VĂN BẢN` items in `WorkspaceShell`.
- Create: `backend/tests/test_plan3_dispatches_tasks_and_nd30.py` & `app/tests/plan3-documents-and-editor.test.ts`.

---

### Task 1: Incoming/Outgoing Dispatches, AI Metadata Intake & 5-Tab / 7-Filter Tasks Sync API (`backend/routers/dispatches_and_tasks.py`)

**Files:**
- Create: `backend/routers/dispatches_and_tasks.py`
- Modify: `backend/routers/ai_conversations.py`
- Modify: `backend/schemas.py`
- Modify: `backend/main.py`
- Create: `backend/tests/test_plan3_dispatches_tasks_and_nd30.py`

**Interfaces:**
- Consumes: `assert_agency_and_security_access`, `parse_document_full` from Plan 1.
- Produces HTTP endpoints:
  - `POST /api/van-ban/den/extract` (multipart `main_file`) -> prefilled 13 clerical fields (`doc_number`, `issued_date`, `doc_type`, `issuer`, `field_code`, `title`, `urgency`, `security_level`, `signer`, `suggested_due_date`, `extracted_summary`)
  - `GET /api/van-ban/den` (`?q=&status=&urgency=&from_date=&to_date=&page=1`), `POST /api/van-ban/den` (`clerk`+ role required), `GET /api/van-ban/den/{doc_id}`, `POST /api/van-ban/den/{doc_id}/assign` (creates linked `tasks` row + `notifications` row + sets `da_phan_cong`)
  - `GET /api/van-ban/di` (`?q=&status=&from_date=&to_date=`), `POST /api/van-ban/di`, `GET /api/van-ban/di/{doc_id}`, `PATCH /api/van-ban/di/{doc_id}` (supports issuing `issue_number` & marking `hoan_thanh`)
  - `GET /api/van-ban/cong-viec` (`?tab=can_lam|cho_duyet|theo_doi|da_xong|tat_ca&q=&due_filter=&my_role=&urgency=&priority=&agency_id=&from_date=&to_date=&needs_reply_doc=`), `POST /api/van-ban/cong-viec`, `PATCH /api/van-ban/cong-viec/{task_id}`

- [ ] **Step 1: Write failing tests for AI incoming-doc extraction, `clerk` role check, `mat` & cross-agency ACLs, and 5-tab ↔ 4-card task count parity**

Create `backend/tests/test_plan3_dispatches_tasks_and_nd30.py` testing:
1. `test_ai_incoming_extract_and_clerk_registration_with_secret_and_agency_isolation`: `clerk` uploads a sample dispatch `"Số: 1729/STP-PBGDPL ngày 15/11/2026 của Sở Tư pháp về tuyên truyền pháp luật"` to `/api/van-ban/den/extract`, receives parsed `doc_number="1729/STP-PBGDPL"`, registers both a `thuong` dispatch and a `mat` dispatch; verifies `specialist` cannot `POST /api/van-ban/den` (`403`), unassigned `specialist` cannot see the `mat` dispatch in list or `GET /api/van-ban/den/{id}` (`403`), and `DU` officer cannot see `UBND` dispatches.
2. `test_assigning_incoming_doc_creates_task_notification_and_syncs_five_tabs_with_hoi_dap_cards`: assigning a dispatch creates a `moi_giao` task + notification for the assignee; transitioning `moi_giao -> dang_xu_ly -> cho_duyet -> da_xong` keeps `/api/van-ban/cong-viec` tab counts and `/api/ai/live-task-cards` counts in exact lockstep, and all 7 filter query params filter accurately.

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m unittest backend/tests/test_plan3_dispatches_tasks_and_nd30.py -v`  
Expected: FAIL (`404 Not Found` on `/api/van-ban/den/extract`).

- [ ] **Step 3: Implement `dispatches_and_tasks.py`, shared task-bucket counters, and seed realistic incoming/outgoing dispatches in `db.py`**

Implement `dispatches_and_tasks.py` with full 13-field validation, AI/deterministic metadata extraction, `agency_id` + `security_level` SQL filtering, notification creation on task assignment/submission, and shared task-card counter helpers imported by `ai_conversations.py`. Seed realistic `incoming_documents` and `outgoing_documents` in `init_db` so registries are populated out-of-the-box.

- [ ] **Step 4: Run tests to verify GREEN**

Run: `.venv/bin/python -m unittest backend/tests/test_plan3_dispatches_tasks_and_nd30.py -v && .venv/bin/python -m unittest discover -s backend/tests -p "test_*.py"`  
Expected: All Backend tests PASS.

- [ ] **Step 5: Commit Task 1**

```bash
git add backend/db.py backend/schemas.py backend/routers/dispatches_and_tasks.py backend/routers/ai_conversations.py backend/main.py backend/tests/test_plan3_dispatches_tasks_and_nd30.py
git commit -m "feat(van-ban-api): add AI incoming dispatch intake, outgoing registry, secret/agency ACLs, and 5-tab task workflow"
```

---

### Task 2: 15-Slug Nghị định 30/2020/NĐ-CP Catalog, Autosave Drafts, AI Copilot, `.docx` Export & Publish-to-Outgoing API

**Files:**
- Modify: `backend/services/nd30_engine.py`
- Create: `backend/routers/drafting_v2.py`
- Modify: `backend/schemas.py`
- Modify: `backend/main.py`
- Modify: `backend/tests/test_plan3_dispatches_tasks_and_nd30.py`

**Interfaces:**
- Consumes: `build_nd30_draft`, `audit_nd30_draft`, `sanitize_llm_nd30_body`, `outgoing_documents`.
- Produces:
  - `ND30_DOC_TYPE_CATALOG`: exact 15 entries keyed by `slug` (`cong-van` .. `giay-gioi-thieu`)
  - `export_nd30_docx_bytes(draft_text: str, title: str) -> bytes`
  - HTTP Endpoints under `/api/soan-thao`:
    - `GET /api/soan-thao/catalog` -> 15 NĐ30 types + custom templates + recent `draft_documents` for the actor
    - `POST /api/soan-thao/drafts` (`{doc_slug, title?, incoming_doc_id?}` -> `404` if `doc_slug` not in 15 slugs), `GET /api/soan-thao/drafts/{draft_id}`, `PATCH /api/soan-thao/drafts/{draft_id}`, `DELETE /api/soan-thao/drafts/{draft_id}`
    - `POST /api/soan-thao/drafts/{draft_id}/copilot` (`{instruction, reference_file_text?}`) -> updates `content` while preserving NĐ30 header/footer + returns 5-criteria `audit`
    - `GET /api/soan-thao/drafts/{draft_id}/export-docx` -> `application/vnd.openxmlformats-officedocument.wordprocessingml.document`
    - `POST /api/soan-thao/drafts/{draft_id}/publish-outgoing` -> creates/updates `outgoing_documents` row (`status="du_thao"`) and links `outgoing_doc_id`

- [ ] **Step 1: Write failing tests for all 15 NĐ30 slugs, invalid slug `404`, AI Copilot NĐ30 header preservation, `.docx` export, and `"Lưu vào văn bản đi"`**

Add tests to `backend/tests/test_plan3_dispatches_tasks_and_nd30.py` verifying:
1. `test_all_fifteen_nd30_slugs_create_valid_drafts_and_unknown_slug_returns_404`: loops over all 15 slugs (`cong-van` .. `giay-gioi-thieu`), verifies each initializes a valid NĐ30 header/footer draft, and `POST` with `doc_slug="khong-ton-tai"` returns `404`.
2. `test_draft_copilot_docx_export_and_publish_to_outgoing_registry`: runs `/copilot` rewrite, verifies 5-criteria NĐ30 audit passes structure, downloads `/export-docx` and confirms `python-docx` reads back `"CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM"`, and calls `/publish-outgoing` verifying the draft appears in `GET /api/van-ban/di`.

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m unittest backend/tests/test_plan3_dispatches_tasks_and_nd30.py -v`  
Expected: FAIL (`404 Not Found` on `/api/soan-thao/catalog`).

- [ ] **Step 3: Implement 15-slug catalog & `.docx` exporter in `nd30_engine.py` and `drafting_v2.py`**

Extend `backend/services/nd30_engine.py` with all 15 NĐ30 document forms + `export_nd30_docx_bytes` (`Times New Roman` `13pt–14pt` via `python-docx`), implement `backend/routers/drafting_v2.py` with agency-isolated draft autosave, Copilot rewrite, `.docx` streaming, and outgoing-registry publishing, and register in `backend/main.py`.

- [ ] **Step 4: Run tests to verify GREEN**

Run: `.venv/bin/python -m unittest backend/tests/test_plan3_dispatches_tasks_and_nd30.py -v && .venv/bin/python -m unittest discover -s backend/tests -p "test_*.py"`  
Expected: All Backend tests PASS.

- [ ] **Step 5: Commit Task 2**

```bash
git add backend/services/nd30_engine.py backend/routers/drafting_v2.py backend/schemas.py backend/main.py backend/tests/test_plan3_dispatches_tasks_and_nd30.py
git commit -m "feat(nd30-v2): add 15 ND30 document slugs, autosave drafts, copilot rewrite, docx export, and outgoing publish"
```

---

### Task 3: `VĂN BẢN` Frontend Suite (`/van-ban/cong-viec`, `/van-ban/den`, `/van-ban/den/tao`, `/van-ban/den/:docId`, `/van-ban/di`, `/van-ban/di/:docId`) + Enable Sidebar Group 3

**Files:**
- Create: `app/app/routes/vb-cong-viec.tsx`
- Create: `app/app/routes/vb-den-list.tsx`
- Create: `app/app/routes/vb-den-tao.tsx`
- Create: `app/app/routes/vb-den-detail.tsx`
- Create: `app/app/routes/vb-di-list.tsx`
- Create: `app/app/routes/vb-di-detail.tsx`
- Modify: `app/app/lib/api.ts`
- Modify: `app/app/components/layout/workspace-shell.tsx`
- Modify: `app/app/routes.ts`
- Create: `app/tests/plan3-documents-and-editor.test.ts`

**Interfaces:**
- Consumes: `/api/van-ban/*` endpoints from Task 1.
- Produces:
  - `/van-ban/cong-viec`: 5 segmented tabs (`Cần làm`, `Chờ duyệt`, `Theo dõi`, `Đã xong`, `Tất cả`) + 7-dimension `Bộ lọc` popover (`Hạn xử lý`, `Vai trò của tôi`, `Độ khẩn`, `Ưu tiên`, `Cơ quan ban hành`, `Từ ngày – Đến ngày`, `Chỉ việc cần soạn văn bản trả lời`) + Giao việc / Nộp duyệt / Duyệt kết quả actions + 1-click `"Soạn văn bản trả lời"` handoff to `/van-ban/soan-thao/cong-van`.
  - `/van-ban/den` (7 exact columns + pagination + status/urgency filters) & `/van-ban/den/:docId` (view + phân công xử lý).
  - `/van-ban/den/tao` (2-column AI-First Intake: `Văn bản chính *` dropzone + `Tệp đính kèm / phụ lục` + `Trích xuất bằng AI` -> 13-field clerical form + right-column `Lịch sử gần đây`).
  - `/van-ban/di` (7 exact columns) & `/van-ban/di/:docId` (preview NĐ30 sheet + cấp số phát hành).

- [ ] **Step 1: Write failing tests for all 6 `VĂN BẢN` routes, 5 task tabs, 7 filter controls, and 13 clerical intake fields**

Create `app/tests/plan3-documents-and-editor.test.ts` testing route registration, 5 task tabs, 7 filter labels, `Trích xuất bằng AI` workflow on `/van-ban/den/tao`, 7 table columns on `/van-ban/den` & `/van-ban/di`, and enablement of all 4 `VĂN BẢN` sidebar links in `WorkspaceShell`.

- [ ] **Step 2: Run test to verify it fails**

Run: `npm --prefix app test`  
Expected: FAIL (`ENOENT` on `vb-cong-viec.tsx`).

- [ ] **Step 3: Implement the 6 `VĂN BẢN` route files, enable Group 3 in `WorkspaceShell`, and register in `app/app/routes.ts`**

Build `vb-cong-viec.tsx`, `vb-den-list.tsx`, `vb-den-tao.tsx`, `vb-den-detail.tsx`, `vb-di-list.tsx`, and `vb-di-detail.tsx` adhering strictly to `#004B8F` tokens and WIG/WCAG rules.

- [ ] **Step 4: Run Frontend tests & typecheck**

Run: `npm --prefix app test && npm --prefix app run typecheck`  
Expected: PASS.

- [ ] **Step 5: Commit Task 3**

```bash
git add app/
git commit -m "feat(van-ban-ui): add 5-tab tasks with 7 filters, AI-first incoming intake, and incoming/outgoing registries"
```

---

### Task 4: 15-Template `/van-ban/soan-thao` Hub & Split-Pane NĐ30 Editor + Right-Rail AI Copilot (`/van-ban/soan-thao/:docSlug`)

**Files:**
- Create: `app/app/routes/vb-soan-thao-hub.tsx`
- Create: `app/app/routes/vb-soan-thao-editor.tsx`
- Modify: `app/app/lib/api.ts`
- Modify: `app/app/routes.ts`
- Modify: `app/tests/plan3-documents-and-editor.test.ts`
- Modify: `app/tests/ui-design-a11y.test.ts`

**Interfaces:**
- Consumes: `/api/soan-thao/*` endpoints from Task 2 and `DocumentPaperSheet` (`nd30-paper.tsx`).
- Produces:
  - `/van-ban/soan-thao`: 15-card NĐ30 document-type grid + `Quản lý mẫu` dialog + `Lịch sử soạn thảo` autosave list (`Đã lưu`, open/delete draft).
  - `/van-ban/soan-thao/:docSlug`: Top action bar (`Quay lại`, badge, editable title, autosave indicator, `Xuất PDF`, `Xuất DOCX`, `Lưu vào văn bản đi`, `AI` toggle) + left A4 formatting toolbar (`Times New Roman`, `14pt`, bold/italic/underline/align/list/table + 2-column NĐ30 paper preview & 5-criteria audit drawer) + right `<aside aria-label="Trợ lý AI soạn thảo văn bản">` with reference-file attachment and live Copilot chat.

- [ ] **Step 1: Write failing tests for the 15-card `/van-ban/soan-thao` catalog and split-pane `/van-ban/soan-thao/:docSlug` editor**

Extend `app/tests/plan3-documents-and-editor.test.ts` asserting all 15 slugs appear in the catalog, `<aside aria-label="Trợ lý AI soạn thảo văn bản">` exists in `vb-soan-thao-editor.tsx`, `Xuất PDF` / `Xuất DOCX` / `Lưu vào văn bản đi` actions are wired, and invalid `:docSlug` redirects/renders clean 404 state.

- [ ] **Step 2: Run test to verify it fails**

Run: `npm --prefix app test`  
Expected: FAIL (`ENOENT` on `vb-soan-thao-hub.tsx`).

- [ ] **Step 3: Implement `vb-soan-thao-hub.tsx` and `vb-soan-thao-editor.tsx`, wire in `routes.ts`, and update `ui-design-a11y.test.ts`**

Implement both routes cleanly, preserving `DocumentPaperSheet` two-column NĐ30 preview + 5-criteria audit badge (`tabular-nums` + `<Progress aria-label=...>`).

- [ ] **Step 4: Run full Backend + Frontend test suites, typecheck, and production build**

Run: `.venv/bin/python -m unittest discover -s backend/tests -p "test_*.py" && npm --prefix app test && npm --prefix app run typecheck && npm --prefix app run build`  
Expected: All Backend & Frontend tests PASS, `typecheck` and `build` exit `0`.

- [ ] **Step 5: Commit Task 4**

```bash
git add app/
git commit -m "feat(soan-thao-ui): build 15-template ND30 catalog and split-pane A4 editor with AI Copilot"
```
