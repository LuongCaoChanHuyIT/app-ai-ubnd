# Public Administration Domain & Clerical Workflow Hardening Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Close all 6 real-world Vietnamese ward/commune public-administration domain gaps across multi-agency document standards (`Nghị định 30/2020/NĐ-CP` & `Quy định 66-QĐ/TW`), specialized administrative templates (`Giấy mời`, `Biên bản`, `Giấy giới thiệu`, `Công điện`), end-to-end clerical lifecycle sync (`Văn bản đến` ↔ `Công việc` ↔ `Soạn thảo` ↔ `Sổ cấp số Văn bản đi`), RAG supersession governance, and SLA task routing for citizen field feedbacks.

**Architecture:** Extend SQLite tables idempotently via `_ensure_column` (`outgoing_documents.incoming_doc_id`, `citizen_feedbacks.task_id`, `doc_update_requests.agency_id` & `replaces_doc_number`), upgrade `nd30_engine.py` so both generation (`build_nd30_draft`) and 5-criteria auditing (`audit_nd30_draft`) honor agency-specific clerical rules (`UBND`, `DU` Đảng ủy, `UBMTTQ`) and specialized document layouts, and wire automatic state propagation across dispatches, tasks, outgoing numbering, RAG validity, and binary Copilot reference extraction.

**Tech Stack:** Python 3.12+, FastAPI, SQLite (WAL), React 19.3, React Router v8.5 SSR, Tailwind CSS v4, TypeScript.

**Spec:** `docs/superpowers/specs/2026-11-28-public-admin-domain-hardening-design.md`

## Global Constraints

- Preserve 100% backward compatibility with existing `180` Backend unit tests and `79` Frontend tests (`agency_id` defaults to `"UBND"` whenever omitted).
- Format administrative datelines per Phụ lục I Nghị định `30/2020/NĐ-CP`: zero-pad days `01..09` and months `01, 02` only; months `3..9` and `10..12` use unpadded `3..9` / `10..12` (e.g. `ngày 05 tháng 02 năm 2026`, `ngày 08 tháng 4 năm 2026`).
- Enforce bounded upload stream reading (`read_upload_bounded`) on any new file-extraction endpoint (`25 MB` default via `get_max_upload_bytes()`).
- Enforce zero `transition-all`, zero ASCII `...` in UI string literals, explicit `<button type>`, accessible labels on all `<Input>`/`<Textarea>`, `tabular-nums` on clerical counters, and clean standalone repo sync (`ubnd-ai-backend` & `ubnd-ai-frontend`).

## Review Focus

- **Valid Party (`DU`) or Fatherland Front (`UBMTTQ`) drafts penalized by `audit_nd30_draft`:** A freshly generated `DU` `Công văn` (`ĐẢNG CỘNG SẢN VIỆT NAM`, `Số: ...-CV/ĐU`, `TM. BAN THƯỜNG VỤ ĐẢNG ỦY / BÍ THƯ`) or `UBMTTQ` `Thông báo` (`.../TB-MTTQ`, `TM. BAN THƯỜNG TRỰC / CHỦ TỊCH`) must score `>= 90/100` (`status == "dat"`) without false-positive `"Thiếu Quốc hiệu"` or `"Sai ký hiệu .../UBND"` errors. (Tested in Task 1)
- **`Biên bản` or `Giấy giới thiệu` rendered with wrong `Kính gửi` / `Nơi nhận` structure:** `Biên bản` must omit `Nơi nhận:` and render two-column `THƯ KÝ` / `NGƯỜI CHỦ TRÌ` signatures while passing `audit_nd30_draft`; `Giấy giới thiệu` must include `Giấy này có giá trị đến hết ngày`. (Tested in Task 1)
- **Duplicate outgoing `issue_number` issued in the same `(agency_id, year)` or stale `Số: .../` placeholder left in published content:** Issuing `418/UBND-VP` twice in the same year and agency must return HTTP `409`, and issuing a valid number must replace `Số: .../` inside `outgoing_documents.content` and mark any linked `incoming_documents` as `da_xu_ly`. (Tested in Task 2)
- **Binary `.docx` / `.pdf` / `.xlsx` attached to AI Copilot corrupting prompt with raw bytes:** Uploading a `.docx` reference file in `/van-ban/soan-thao/:docSlug` must extract clean UTF-8 text via `POST /api/soan-thao/extract-reference` (`read_upload_bounded` + `parse_document_full`) rather than `FileReader.readAsText`. (Tested in Task 3)
- **`DU_VP` / `TTPVHCC` doc-update proposal coerced to `VP` (`UBND`) or approved replacement leaving superseded law active in RAG:** Submitting and approving a proposal with `replaces_doc_number` must preserve the proposer's real `department_id` & `agency_id` and automatically flip the replaced document in the same agency/public tier to `validity_status = 'het_hieu_luc'` so `search_official_docs_smart` excludes it. (Tested in Task 4)

---

## File Structure

- Modify: `backend/db.py` — Additive `_ensure_column` migrations: `outgoing_documents.incoming_doc_id INTEGER`, `outgoing_documents.task_id INTEGER`, `citizen_feedbacks.task_id INTEGER`, `doc_update_requests.agency_id TEXT DEFAULT 'UBND'`, `doc_update_requests.replaces_doc_number TEXT DEFAULT ''`.
- Modify: `backend/services/nd30_engine.py` — Add `format_nd30_dateline(d: date | None = None) -> str`, agency-aware symbol builder `resolve_doc_symbol_and_kind(doc_type: str, dept_code: str, agency_id: str = "UBND") -> tuple[str, str]`, specialized builders for `Giấy mời`, `Biên bản`, `Giấy giới thiệu`, `Công điện`, and agency/doc-type-aware `audit_nd30_draft(..., agency_id: str = "UBND")`.
- Modify: `backend/schemas.py` — Add optional `incoming_doc_id` / `task_id` on `DraftV2CreateRequest` & `OutgoingDocCreateRequest`, `IncomingDocPatchRequest` (`status`, `due_date`, `note`), `CitizenFeedbackAssignRequest` (`assignee_email`, `department_id`, `due_date`, `note`), and `replaces_doc_number` on `DocUpdateRequestCreate` + widen `DocUpdateRequestCreate.department_id` beyond the 4 legacy codes.
- Modify: `backend/routers/dispatches_and_tasks.py` — Add `PATCH /api/van-ban/den/{doc_id}` (status/recall `thu_hoi`), auto-sync linked `incoming_documents.status` (`dang_xu_ly` / `da_xu_ly`) & `citizen_feedbacks.status` (`da_xu_ly`) inside `patch_task_v2`, add `GET /api/van-ban/di/next-number` (`?doc_type=&department_id=`), block duplicate `(agency_id, year, issue_number)` with `409`, inject issued number into `content`, and mark linked `incoming_documents` `da_xu_ly` upon issuance.
- Modify: `backend/routers/drafting_v2.py` — Pass `agency_id` to `audit_nd30_draft`, carry `incoming_doc_id` into `outgoing_documents` on `publish-outgoing`, and add `POST /api/soan-thao/extract-reference` (bounded `.docx`/`.pdf`/`.xlsx`/`.txt` parser for AI Copilot).
- Modify: `backend/routers/docs_and_files.py` & `backend/routers/executive_ops.py` — Preserve all 8 department codes & `agency_id` on `doc_update_requests`, enforce agency ACL + automatic `replaces_doc_number` supersession (`het_hieu_luc`) in `review_doc_update_request`, and add `POST /api/dieu-hanh/phan-anh/{fb_id}/assign` creating an SLA-tracked `tasks` row + notification.
- Modify: `app/app/lib/api.ts`, `app/app/routes/vb-den-detail.tsx`, `app/app/routes/vb-di-detail.tsx`, `app/app/routes/vb-cong-viec.tsx`, `app/app/routes/vb-soan-thao-editor.tsx`, `app/app/routes/ai-hoi-dap.tsx`, `app/app/routes/kb-review-queue.tsx`, `app/app/routes/exec-feedbacks.tsx` — Wire UI controls for all 6 domain workflows.
- Create: `backend/tests/test_domain_workflows_hardening.py` & `app/tests/domain-workflows-hardening.test.ts`.

---

### Task 1: Multi-Agency Clerical Standards (`UBND` / `DU` / `UBMTTQ`), Specialized NĐ30 Templates & Dateline Rules (`backend/services/nd30_engine.py`, `backend/routers/drafting_v2.py`)

**Files:**
- Modify: `backend/services/nd30_engine.py`
- Modify: `backend/routers/drafting_v2.py`
- Create: `backend/tests/test_domain_workflows_hardening.py`

**Interfaces:**
- Produces in `backend/services/nd30_engine.py`:
  - `format_nd30_dateline(target_date: date | None = None) -> str` (e.g. `date(2026, 2, 5) -> "ngày 05 tháng 02 năm 2026"`, `date(2026, 4, 8) -> "ngày 08 tháng 4 năm 2026"`)
  - `resolve_doc_symbol_and_kind(doc_type: str, dept_code: str, agency_id: str = "UBND") -> tuple[str, str]` (`DU`: `CV/ĐU`, `QĐ/ĐU`, `KH/ĐU`, `BC/ĐU`, `TB/ĐU`, etc. formatted with `Số ...-CV/ĐU`; `UBMTTQ`: `MTTQ-BTT` / `TB-MTTQ`; `UBND`: unchanged `UBND-{dept_code}` / `QĐ-UBND`)
  - `build_nd30_draft(..., agency_id: str = "UBND", issued_date: date | None = None) -> dict[str, Any]` with dedicated structural templates for `Giấy mời`, `Biên bản`, `Giấy giới thiệu`, and `Công điện`
  - `audit_nd30_draft(department_id: str, doc_type: str, draft_text: str, db_path: Path | str | None = None, agency_id: str = "UBND") -> dict[str, Any]`

- [ ] **Step 1: Write failing tests for `DU`/`UBMTTQ` symbols & audit scores, `format_nd30_dateline`, and `Giấy mời`/`Biên bản`/`Giấy giới thiệu`/`Công điện` layouts**

Create `backend/tests/test_domain_workflows_hardening.py` asserting:
1. `format_nd30_dateline(date(2026, 2, 5)) == "ngày 05 tháng 02 năm 2026"` and `format_nd30_dateline(date(2026, 4, 12)) == "ngày 12 tháng 4 năm 2026"`.
2. Creating `cong-van` and `bao-cao` via `POST /api/soan-thao/drafts` as a `DU` (`Đảng ủy`) actor yields `"-CV/ĐU"` / `"-BC/ĐU"`, `"ĐẢNG CỘNG SẢN VIỆT NAM"`, and `audit["score"] >= 90` (`audit["criteria"][0]["status"] == "dat"`); creating `thong-bao` as `UBMTTQ` yields `"/TB-MTTQ"` and `audit["score"] >= 90`.
3. Creating `giay-moi`, `bien-ban`, `giay-gioi-thieu`, and `cong-dien` drafts produces their respective mandatory clauses (`"Trân trọng kính mời"` + `"1. Thành phần"`, `"THƯ KÝ"` + `"NGƯỜI CHỦ TRÌ"` without `"Nơi nhận:"`, `"Giấy này có giá trị đến hết ngày"`, and `"ĐIỆN:"`), each scoring `>= 90` in `audit_nd30_draft`.

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m unittest backend/tests/test_domain_workflows_hardening.py -v`  
Expected: FAIL (`ImportError: cannot import name 'format_nd30_dateline'` / `DU` draft audit score `< 60`).

- [ ] **Step 3: Implement `format_nd30_dateline`, agency-aware symbols & auditing, and specialized 4 document templates in `nd30_engine.py` + wire `agency_id` in `drafting_v2.py`**

Keep default `agency_id="UBND"` on `resolve_doc_symbol_and_kind`, `build_nd30_draft`, and `audit_nd30_draft` (auto-detecting `DU` if `"ĐẢNG CỘNG SẢN VIỆT NAM"` is in `draft_text` or `agency_id == "DU"`, and `UBMTTQ` if `"ỦY BAN MTTQ"` is in `draft_text` or `agency_id == "UBMTTQ"`). For `Biên bản`, validate `THƯ KÝ` + `CHỦ TRÌ` instead of `Nơi nhận: / Lưu: VT`.

- [ ] **Step 4: Run Task 1 & legacy NĐ30 tests to verify they pass**

Run: `.venv/bin/python -m unittest backend/tests/test_domain_workflows_hardening.py backend/tests/test_ai_and_authoring.py backend/tests/test_plan3_dispatches_tasks_and_nd30.py -v`  
Expected: PASS (`0` failures).

- [ ] **Step 5: Commit Task 1**

```bash
git add backend/services/nd30_engine.py backend/routers/drafting_v2.py backend/tests/test_domain_workflows_hardening.py
git commit -m "feat(nd30): support Party 66-QD/TW and MTTQ standards, specialized templates, and ND30 dateline padding"
```

---

### Task 2: Closed-Loop Clerical Lifecycle (`Văn bản đến` ↔ `Công việc` ↔ `Dự thảo` ↔ `Sổ cấp số Văn bản đi`) & Binary Copilot Reference Parser

**Files:**
- Modify: `backend/db.py`
- Modify: `backend/schemas.py`
- Modify: `backend/routers/dispatches_and_tasks.py`
- Modify: `backend/routers/drafting_v2.py`
- Modify: `backend/tests/test_domain_workflows_hardening.py`

**Interfaces:**
- Produces HTTP endpoints:
  - `PATCH /api/van-ban/den/{doc_id}` (`IncomingDocPatchRequest`: `status`, `due_date`, `assigned_to`) — restricted to `_require_intake_actor` + `assert_agency_and_security_access`.
  - `GET /api/van-ban/di/next-number?doc_type=Công+văn&department_id=VP` -> `{"suggested_issue_number": "419/UBND-VP", "next_seq": 419, "year": 2026}`.
  - `PATCH /api/van-ban/di/{doc_id}` — rejects duplicate `(agency_id, year, lower(issue_number))` with HTTP `409`, replaces `Số: .../` or `Số ...-` placeholder in `content` with the issued number, and when `status == "hoan_thanh"` sets linked `incoming_documents.status = 'da_xu_ly'` (and linked `tasks.workflow_stage = 'da_xong'` if `task_id` present and caller is leader/head/admin, or keeps `incoming_documents` synced).
  - `PATCH /api/van-ban/cong-viec/{task_id}` — when `task.incoming_doc_id` is set: `dang_xu_ly` updates `incoming_documents.status` from `tiep_nhan`/`cho_phan_cong`/`da_phan_cong` to `dang_xu_ly`; `da_xong` updates `incoming_documents.status` to `da_xu_ly` once all tasks for that `incoming_doc_id` are `da_xong`.
  - `POST /api/soan-thao/extract-reference` (multipart `file: UploadFile`) -> `{"filename": str, "extracted_text": str, "warnings": list[str]}` using `read_upload_bounded` + `parse_document_full`.

- [ ] **Step 1: Write failing tests for incoming-task status sync, outgoing next-number & `409` duplicate guard, content number injection, and `.docx` Copilot reference extraction**

Extend `backend/tests/test_domain_workflows_hardening.py` testing:
1. Assigning incoming doc `#X` -> task `dang_xu_ly` flips incoming `#X` to `dang_xu_ly`; leader approving task `da_xong` flips incoming `#X` to `da_xu_ly`; clerk calling `PATCH /api/van-ban/den/{id}` with `{"status": "thu_hoi"}` updates status to `thu_hoi`.
2. Creating a reply draft with `incoming_doc_id` -> `POST /publish-outgoing` -> `GET /api/van-ban/di/next-number` returns valid sequential number -> `PATCH /api/van-ban/di/{out_id}` with that `issue_number` injects `Số: <issue_number>` into `content`, marks incoming `#X` `da_xu_ly`, and a second outgoing doc attempting the same `issue_number` in the same agency receives `409`.
3. Uploading a real `.docx` binary (built via `export_nd30_docx_bytes`) to `POST /api/soan-thao/extract-reference` returns clean UTF-8 `extracted_text` containing the Vietnamese body text.

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m unittest backend/tests/test_domain_workflows_hardening.py -v`  
Expected: FAIL (`405` on `PATCH /api/van-ban/den/{id}`, `404` on `/api/van-ban/di/next-number` and `/api/soan-thao/extract-reference`).

- [ ] **Step 3: Implement additive columns in `db.py`, schemas in `schemas.py`, lifecycle sync + numbering in `dispatches_and_tasks.py`, and `/extract-reference` + `incoming_doc_id` handoff in `drafting_v2.py`**

Ensure `/di/next-number` route is declared **before** `/di/{doc_id}` in `dispatches_and_tasks.py` so FastAPI does not parse `"next-number"` as `doc_id: int`.

- [ ] **Step 4: Run Backend tests to verify they pass**

Run: `.venv/bin/python -m unittest backend/tests/test_domain_workflows_hardening.py backend/tests/test_plan3_dispatches_tasks_and_nd30.py -v`  
Expected: PASS.

- [ ] **Step 5: Commit Task 2**

```bash
git add backend/db.py backend/schemas.py backend/routers/dispatches_and_tasks.py backend/routers/drafting_v2.py backend/tests/test_domain_workflows_hardening.py
git commit -m "feat(clerical): close incoming-task-outgoing lifecycle loop, sequential numbering guard, and binary copilot reference parser"
```

---

### Task 3: RAG Supersession Governance (`8` Departments + Auto-Expire Replaced Laws) & Citizen Feedback SLA Task Routing

**Files:**
- Modify: `backend/schemas.py`
- Modify: `backend/routers/docs_and_files.py`
- Modify: `backend/routers/executive_ops.py`
- Modify: `backend/routers/dispatches_and_tasks.py`
- Modify: `backend/tests/test_domain_workflows_hardening.py`

**Interfaces:**
- `POST /api/m04/update-requests`: accepts any valid ward department code (`VP`, `KT`, `VHXH`, `NNMT`, `TTPVHCC`, `DU_VP`, `DU_XD`, `DU_UBKT`, `MTTQ`) + optional `replaces_doc_number: str = ""`, storing `agency_id = actor.agency_id.upper()`.
- `PATCH /api/m04/update-requests/{request_id}/review`: verifies `assert_agency_and_security_access` on the request's `agency_id`/`department_id`; when `status == "da_duyet"`, inserts the new `official_documents` row with the request's `agency_id` and, if `replaces_doc_number` is non-empty, updates matching `official_documents` in that scope (`lower(doc_number) == lower(replaces_doc_number)`) to `validity_status = 'het_hieu_luc', status = 'het_hieu_luc', superseded_by = new_doc_number`.
- `POST /api/dieu-hanh/phan-anh/{fb_id}/assign` (`CitizenFeedbackAssignRequest`: `assignee_email`, `department_id`, `due_date`, `note`) -> requires leader/dept_head/ward_admin in same agency, creates a `tasks` row (`ref_doc_number = fb['code']`), sets `citizen_feedbacks.task_id = task_id` & `status = 'dang_xu_ly'`, emits a `notifications` row, and when that `task_id` reaches `da_xong` in `patch_task_v2`, automatically marks the linked `citizen_feedbacks` row `status = 'da_xu_ly'`.

- [ ] **Step 1: Write failing tests for `DU_VP` update-request agency preservation, auto-supersession out of RAG, and citizen feedback -> task -> auto-resolve loop**

Extend `backend/tests/test_domain_workflows_hardening.py` testing:
1. `du.spec@ubnd.vn` (`DU_XD`, `DU`) posts `POST /api/m04/update-requests` with `department_id="DU_XD"` and `replaces_doc_number="01-HD/ĐU"`; `UBND` approver gets `403`; `du.leader@ubnd.vn` approves (`da_duyet`) -> new `official_documents` has `agency_id == "DU"`, old `"01-HD/ĐU"` flips to `validity_status == "het_hieu_luc"`, and `search_official_docs_smart("01-HD/ĐU", "DU_XD", agency_id="DU")` excludes the expired document while returning the replacement!
2. Leader calls `POST /api/dieu-hanh/phan-anh/{fb_id}/assign` -> creates linked `tasks` row + notification for assignee; when leader approves `PATCH /api/van-ban/cong-viec/{task_id}` (`workflow_stage="da_xong"`), `GET /api/dieu-hanh/phan-anh` shows `fb.status == "da_xu_ly"`.

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m unittest backend/tests/test_domain_workflows_hardening.py -v`  
Expected: FAIL (`422` on `department_id="DU_XD"` in `DocUpdateRequestCreate` and `404` on `/phan-anh/{fb_id}/assign`).

- [ ] **Step 3: Implement 8-dept + `replaces_doc_number` governance in `schemas.py` & `docs_and_files.py`, and feedback task assignment + completion sync in `executive_ops.py` & `dispatches_and_tasks.py`**

Ensure `enforce_dept_scope` in `backend/auth.py` / `docs_and_files.py` allows officers in `DU_XD`, `TTPVHCC`, etc. to submit proposals for their own `actor.department_id`.

- [ ] **Step 4: Run full Backend test suite to verify zero regressions**

Run: `.venv/bin/python -m unittest discover -s backend/tests -p "test_*.py"`  
Expected: PASS (`185+` tests, `0` failures).

- [ ] **Step 5: Commit Task 3**

```bash
git add backend/schemas.py backend/auth.py backend/routers/docs_and_files.py backend/routers/executive_ops.py backend/routers/dispatches_and_tasks.py backend/tests/test_domain_workflows_hardening.py
git commit -m "feat(governance,ops): auto-expire superseded RAG docs on approval and wire citizen feedback SLA task routing"
```

---

### Task 4: Frontend Clerical & Operational UI Wiring Across `/van-ban/*`, `/ai/hoi-dap`, `/cho-duyet` & `/admin/phan-anh`

**Files:**
- Modify: `app/app/lib/api.ts`
- Modify: `app/app/routes/vb-den-detail.tsx`
- Modify: `app/app/routes/vb-di-detail.tsx`
- Modify: `app/app/routes/vb-cong-viec.tsx`
- Modify: `app/app/routes/vb-soan-thao-editor.tsx`
- Modify: `app/app/routes/ai-hoi-dap.tsx`
- Modify: `app/app/routes/kb-review-queue.tsx`
- Modify: `app/app/routes/exec-feedbacks.tsx`
- Create: `app/tests/domain-workflows-hardening.test.ts`

**Interfaces:**
- `vb-di-detail.tsx`: Fetches `GET /api/van-ban/di/next-number` when `issue_number` is empty, offers 1-click **"Lấy số tự động"** button, and displays linked incoming dispatch badge when `incoming_doc_id` is set.
- `vb-den-detail.tsx`: Displays current status badge (`Tiếp nhận` / `Đã phân công` / `Đang xử lý` / `Đã xử lý` / `Thu hồi`) and allows intake actors to mark `Đã xử lý` or `Thu hồi` (`PATCH /api/van-ban/den/{docId}`).
- `vb-soan-thao-editor.tsx`: `handleAttachRefFile` uploads `.docx`/`.pdf`/`.xlsx`/`.csv`/`.txt`/`.md` via `POST /api/soan-thao/extract-reference` (`FormData`) instead of `FileReader.readAsText`, and widens file input `accept` to `.txt,.md,.csv,.docx,.pdf,.xlsx`.
- `ai-hoi-dap.tsx` & `vb-cong-viec.tsx`: `Giao việc` navigates directly to `/van-ban/cong-viec?newTask=1&title=...&desc=...&ref=...`, and `vb-cong-viec.tsx` initializes `newRefDoc` (`ref_doc_number`) from `searchParams.get("ref")` + passes `&task_id=${task.id}` on `Soạn văn bản trả lời`.
- `kb-review-queue.tsx`: Preserves raw `ctx.currentUser?.department_id || "VP"` (no 4-dept truncation!) and adds optional `Thay thế văn bản số hiệu (nếu có)` input (`replaces_doc_number`) in the proposal dialog.
- `exec-feedbacks.tsx`: Adds **"Giao xử lý"** dialog calling `POST /api/dieu-hanh/phan-anh/{id}/assign` alongside status resolution.

- [ ] **Step 1: Write failing Frontend tests in `app/tests/domain-workflows-hardening.test.ts`**

Assert all 6 UI workflow integrations (`next-number` fetch in `vb-di-detail.tsx`, `/api/soan-thao/extract-reference` + `.docx,.pdf,.xlsx` accept in `vb-soan-thao-editor.tsx`, direct `/van-ban/cong-viec?newTask=1` + `ref_doc_number` prefill in `ai-hoi-dap.tsx` & `vb-cong-viec.tsx`, non-truncated `department_id` + `replaces_doc_number` in `kb-review-queue.tsx`, and `/phan-anh/${assignTarget.id}/assign` in `exec-feedbacks.tsx`), plus WIG/WCAG compliance.

- [ ] **Step 2: Run Frontend test to verify it fails**

Run: `(cd app && node --test tests/domain-workflows-hardening.test.ts)`  
Expected: FAIL on missing `/api/van-ban/di/next-number` and `/api/soan-thao/extract-reference`.

- [ ] **Step 3: Implement all 6 UI workflow integrations cleanly across the 8 Frontend files**

Maintain all WIG/WCAG 2.2 rules: explicit `type="button"` / `type="submit"`, `id` + `<label htmlFor>` or `aria-label` on every `<Input>`/`<Textarea>`, typographic `…`, `tabular-nums`, and zero `transition-all`.

- [ ] **Step 4: Run full Frontend + Backend test suites, TypeScript `typecheck`, SSR `build`, and standalone repo export check**

Run: `bash deploy/scripts/split-and-push-repos.sh --export-only /home/fedora/Documents/UBND-AI-Support && .venv/bin/python -m unittest discover -s backend/tests -p "test_*.py" && npm --prefix app run build && npm --prefix app test && npm --prefix app run typecheck`  
Expected: 100% PASS across all Backend tests, Frontend tests (including `ui-design-a11y.test.ts`), `typecheck`, and `build`.

- [ ] **Step 5: Commit Task 4**

```bash
git add app/
git commit -m "feat(ui): wire clerical auto-numbering, binary copilot references, RAG supersession, and feedback task assignment"
```
