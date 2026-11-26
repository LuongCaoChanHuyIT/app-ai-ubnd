# Digital Ward Workspace (Plan 2: Flagship AI Assistant, AI Notebooks & Internal Data Center) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver the complete 5-module `AI TRỢ LÝ` suite matching `phuongchoquan.ivier.vn`: dual-pane full-viewport `/ai/hoi-dap` (Hybrid SQLite + Sensitive RAM + Air-Gapped Mật mode, 4 live task cards, multi-file TOC modal, Python tool-use trace accordion, `[doc:tệp#ID]` citations, message edit/regenerate/feedback), NotebookLM-style `/ai/so-tay` & `/ai/so-tay/:notebookId`, Folder/Table Data Center `/admin/ai/kho-du-lieu-noi-bo`, and 3-tab Governance Queue `/admin/ai/kho-du-lieu-noi-bo/cho-duyet`.

**Architecture:** Introduce `backend/services/tool_trace.py` to execute deterministic Python inspection steps over attached `.xlsx`/`.csv`/`.docx`/`.pdf` files and official KB documents before synthesis, returning real step timings, command previews, exit codes, and verified counts so AI answers never hallucinate numbers. Persist standard conversations in SQLite (`conversations`, `conversation_files`, `conversation_messages`, `message_feedback`) isolated by `(actor_email, agency_id)`, while routing `ephem_*` Sensitive sessions strictly through `EphemeralSessionStore` in RAM and honoring `air_gapped_secret=True` (or `mat`/`toi_mat` files) by blocking external cloud LLM calls.

**Tech Stack:** Python 3.12+, FastAPI, SQLite, Google Gemini 4 (`google-genai` `store=False`) + Deterministic Administrative Engine, React 19.3, React Router v8.5 SSR, Tailwind CSS v4, TypeScript.

**Spec:** `docs/superpowers/specs/2026-11-26-digital-ward-workspace-18-routes-design.md`

## Global Constraints

- Dual disclaimers MUST render on `/ai/hoi-dap`: `EMPTY_STATE_DISCLAIMER` below the 4 live task cards in empty state, and `COMPOSER_DISCLAIMER` pinned below the composer in every conversation.
- Maximum `20` files per `/ai/hoi-dap` conversation and `50` sources per `/ai/so-tay` notebook (`25 MB/file` default via `get_max_upload_bytes()`).
- Sensitive Mode (`is_sensitive=True`) MUST write zero rows to `conversations`, `conversation_files`, `conversation_messages`, or `message_feedback` in SQLite; Air-Gapped Secret Mode (`air_gapped=True` or any attached file flagged `security_level in {'mat', 'toi_mat'}`) MUST bypass `generate_llm_text` / external HTTP calls and run 100% locally.
- Grounded AI Notebooks (`/ai/so-tay/:notebookId`) MUST answer strictly from active `notebook_sources` in that notebook; if no source matches the query, return an explicit out-of-sources refusal without falling back to general knowledge.
- Agency isolation (`agency_id`) and `mat`/`toi_mat` exclusion apply to all internal KB searches, shared notebooks, and extracted tables.

## Review Focus

- **Sensitive session leaking messages or file text to SQLite:** Sending turns or uploading files when `is_sensitive=True` (`conv_id` prefixed `ephem_`) must leave `SELECT COUNT(*) FROM conversations` and `conversation_files` unchanged, and clicking `"Xóa sạch phiên nhạy cảm"` must purge `EphemeralSessionStore`. (Tested in Task 1)
- **Air-gapped secret mode (`air_gapped=True`) accidentally calling external Gemini/OpenAI API:** Even when an active Gemini API key is configured, `air_gapped=True` must never invoke `generate_llm_text` and must return `model_used="local-airgapped"`. (Tested in Task 1)
- **Hallucinated row/sheet counts on Excel attachments in `/ai/hoi-dap`:** Asking how many provincial TTHC rows or hidden sheets exist in an uploaded `.xlsx` must run `run_file_inspection_trace` first, emit non-empty `tool_steps` with `exit_code == 0`, and embed `[doc:tệp#<id>]` inline citations. (Tested in Task 1)
- **NotebookLM `/ai/so-tay/:notebookId` leaking knowledge outside its uploaded sources:** Querying a topic present in global `official_documents` but absent from `notebook_sources` of that notebook must state `"Không tìm thấy thông tin này trong các tài liệu nguồn của sổ tay"`. (Tested in Task 2)
- **Message `"Sửa & gửi lại"` leaving orphaned downstream assistant replies:** Editing turn `K` in a multi-turn conversation must prune turns `>= K` in that conversation before appending the edited user prompt and regenerated reply. (Tested in Task 1 & Task 3)

---

## File Structure

- Create: `backend/services/tool_trace.py` — `ToolStepTrace` (`step_title`, `command_preview`, `output_summary`, `exit_code`, `duration_ms`) and `run_file_inspection_trace(query: str, files: list[dict[str, Any]], matched_docs: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], str]` computing exact row/sheet counts, column matches, and cross-document numerical diffs.
- Create: `backend/routers/ai_conversations.py` — Hybrid `/api/ai/conversations*` CRUD (list grouped/searchable, create, rename, delete, upload/remove up to 20 files, inspect `tệp#ID` profile & TOC, send message, edit-and-resend, regenerate last reply, submit message feedback, wipe sensitive RAM session, and `GET /api/ai/live-task-cards`).
- Create: `backend/routers/notebooks_and_kb.py` — `/api/ai/notebooks*` (CRUD, share toggle, up to 50 sources upload/KB-import/remove, grounded chat + 4 quick study prompts) and `/api/kb/*` (folder tree CRUD, semantic/shorthand document search with `agency_id` isolation, `extracted_tables` list with cumulative-row warnings, and 3-tab governance queue `/api/kb/review-queue` covering `cho_duyet`, `hieu_luc`, `da_xu_ly`).
- Modify: `backend/services/ai_engine.py`, `backend/schemas.py`, `backend/main.py` — Support `air_gapped: bool = False`, inline `[doc:tệp#<id>]` citation formatting, and router registration.
- Create: `app/app/components/ai/file-toc-modal.tsx` & `app/app/components/ai/tool-trace-accordion.tsx` — Reusable `Hồ sơ & Mục lục` dialog and `Đã làm việc trên tệp · N bước` expandable trace component.
- Create: `app/app/routes/ai-hoi-dap.tsx` — Dual-pane full-viewport `/ai/hoi-dap` replacing legacy `m01-assistant.tsx` at `/ai/hoi-dap`.
- Create: `app/app/routes/ai-so-tay-list.tsx` & `app/app/routes/ai-so-tay-detail.tsx` — `/ai/so-tay` & `/ai/so-tay/:notebookId`.
- Create: `app/app/routes/kb-data-center.tsx` & `app/app/routes/kb-review-queue.tsx` — `/admin/ai/kho-du-lieu-noi-bo` & `/admin/ai/kho-du-lieu-noi-bo/cho-duyet`.
- Modify: `app/app/lib/api.ts`, `app/app/components/layout/workspace-shell.tsx`, `app/app/routes/legacy-redirect.tsx`, `app/app/routes.ts` — Enable all 5 `AI TRỢ LÝ` sidebar items and point `/xu-ly-tai-lieu` -> `/ai/so-tay` and `/nguon-van-ban?tab=de-nghi` -> `/admin/ai/kho-du-lieu-noi-bo/cho-duyet`.
- Create: `backend/tests/test_plan2_conversations_and_trace.py`, `backend/tests/test_plan2_notebooks_and_datacenter.py`, `app/tests/plan2-ai-workspace.test.ts`.

---

### Task 1: Hybrid Conversations, Agentic File Inspection Trace (`tool_steps`), Sensitive/Air-Gapped Modes & Live Task Cards API

**Files:**
- Create: `backend/services/tool_trace.py`
- Create: `backend/routers/ai_conversations.py`
- Modify: `backend/services/ai_engine.py`
- Modify: `backend/schemas.py`
- Modify: `backend/main.py`
- Create: `backend/tests/test_plan2_conversations_and_trace.py`

**Interfaces:**
- Consumes: `parse_document_full`, `EphemeralSessionStore`, `assert_agency_and_security_access` from Plan 1.
- Produces:
  - `backend/services/tool_trace.py`: `run_file_inspection_trace(query: str, files: list[dict[str, Any]], matched_docs: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], str]`
  - HTTP Endpoints under `/api/ai`:
    - `GET /api/ai/live-task-cards` -> `{"cards": [{"key": "moi_giao"|"dang_xu_ly"|"qua_han_sap_han"|"cho_duyet", "title": str, "description": str, "count": int, "prompt": str}]}`
    - `GET /api/ai/conversations?q=` -> `{"conversations": list[dict]}`
    - `POST /api/ai/conversations` (`{title?, mode?, is_sensitive?: bool}`) -> conversation object (`public_id` starts with `ephem_` when `is_sensitive=True`)
    - `GET /api/ai/conversations/{conv_id}`, `PATCH /api/ai/conversations/{conv_id}` (`{title}`), `DELETE /api/ai/conversations/{conv_id}`
    - `POST /api/ai/conversations/{conv_id}/files` (multipart, max 20 files) & `DELETE /api/ai/conversations/{conv_id}/files/{file_id}`
    - `POST /api/ai/conversations/{conv_id}/messages` (`{message, mode?, air_gapped?: bool, edit_message_id?: int, regenerate_last?: bool}`) -> `{"conversation": dict, "messages": list[dict], "files": list[dict]}`
    - `POST /api/ai/messages/{message_id}/feedback` (`{rating: "helpful"|"unhelpful", comment?: str}`)

- [ ] **Step 1: Write failing backend tests for Hybrid SQLite vs Sensitive RAM isolation, Air-Gapped LLM block, `.xlsx` tool trace, and edit-and-resend pruning**

Create `backend/tests/test_plan2_conversations_and_trace.py` testing:
1. `test_persistent_conversation_uploads_xlsx_emits_verified_tool_steps_and_file_citations`: uploads a 2-sheet `.xlsx` (with 5 `"Cấp tỉnh"` rows), asks `"Có bao nhiêu thủ tục cấp tỉnh trong tệp đính kèm?"`, asserts `tool_steps` has `>= 2` steps with `exit_code == 0`, reply mentions `05` / `5` and `[doc:tệp#`, and `POST /api/ai/messages/{id}/feedback` persists rating + comment.
2. `test_sensitive_session_writes_zero_sqlite_rows_and_air_gapped_mode_blocks_cloud_llm`: with mocked `generate_llm_text`, verifies `is_sensitive=True` (`ephem_*`) writes zero rows to `conversations`/`conversation_files`/`conversation_messages`, `DELETE` wipes RAM cleanly, and `air_gapped=True` never calls `generate_llm_text` (`model_used == "local-airgapped"`).
3. `test_edit_and_resend_prunes_subsequent_messages_and_live_task_cards_reflect_actor_tasks`: sends 2 turns, edits turn 1 via `edit_message_id`, verifies old turn 2 is replaced cleanly, and checks `/api/ai/live-task-cards` returns exact 4 cards.

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m unittest backend/tests/test_plan2_conversations_and_trace.py -v`  
Expected: FAIL (`ModuleNotFoundError: No module named 'backend.services.tool_trace'`).

- [ ] **Step 3: Implement `tool_trace.py`, `air_gapped` routing in `ai_engine.py`, and `ai_conversations.py`**

1. Create `backend/services/tool_trace.py` running real timed Python inspection passes over `files` (`ubnd_ai.kiem_tra_sheet`, `ubnd_ai.dem_dong_theo_dieu_kien`, `ubnd_ai.doi_chieu_so_lieu`) and returning structured `tool_steps` + an authoritative `verified_facts_context` string injected into `ai_engine.py`.
2. Update `backend/services/ai_engine.py` to accept `air_gapped: bool = False`, `verified_facts_context: str = ""`, and format `[doc:tệp#<id>]` inline citations; when `air_gapped=True`, skip `generate_llm_text` and set `model_used = "local-airgapped"`.
3. Create `backend/routers/ai_conversations.py` supporting both SQLite-backed conversations and `ephem_*` RAM-only conversations, 20-file cap, edit/regenerate pruning, feedback storage, and 4 live task cards computed from `tasks` scoped to the actor's `agency_id` and `department_id`. Mount in `backend/main.py`.

- [ ] **Step 4: Run tests to verify GREEN**

Run: `.venv/bin/python -m unittest backend/tests/test_plan2_conversations_and_trace.py -v && .venv/bin/python -m unittest discover -s backend/tests -p "test_*.py"`  
Expected: All Backend tests PASS.

- [ ] **Step 5: Commit Task 1**

```bash
git add backend/services/tool_trace.py backend/services/ai_engine.py backend/routers/ai_conversations.py backend/schemas.py backend/main.py backend/tests/test_plan2_conversations_and_trace.py
git commit -m "feat(ai-chat): add hybrid SQLite/RAM conversations, python file tool-trace, air-gap mode, and live task cards"
```

---

### Task 2: Grounded AI Notebooks (`/api/ai/notebooks*`) & Data Center Folders / Tables / Validity Queue API (`/api/kb/*`)

**Files:**
- Create: `backend/routers/notebooks_and_kb.py`
- Modify: `backend/schemas.py`
- Modify: `backend/main.py`
- Create: `backend/tests/test_plan2_notebooks_and_datacenter.py`

**Interfaces:**
- Consumes: `parse_document_full`, `detect_cumulative_row_hazard`, `run_file_inspection_trace`, `assert_agency_and_security_access`.
- Produces HTTP endpoints:
  - `GET /api/ai/notebooks`, `POST /api/ai/notebooks`, `GET /api/ai/notebooks/{nb_id}`, `PATCH /api/ai/notebooks/{nb_id}` (`{title?, description?, is_shared?: bool}`), `DELETE /api/ai/notebooks/{nb_id}`
  - `POST /api/ai/notebooks/{nb_id}/sources` (multipart upload or `{official_doc_id}` import, max 50 sources) & `DELETE /api/ai/notebooks/{nb_id}/sources/{src_id}`
  - `POST /api/ai/notebooks/{nb_id}/ask` (`{question, quick_action?: "tom_tat"|"cau_hoi_thuong_gap"|"dong_thoi_gian"|"viec_can_lam"}`) -> strictly grounded answer with `[doc:nguồn#<id>]` citations
  - `GET /api/kb/folders`, `POST /api/kb/folders`
  - `GET /api/kb/documents` (supports `?folder_id=&q=&tier=`), `POST /api/kb/documents/upload` (parses file + populates `extracted_tables` automatically!)
  - `GET /api/kb/tables` -> extracted spreadsheet/report tables with `has_cumulative_warning` and `warning_detail`
  - `GET /api/kb/review-queue?tab=cho_duyet|hieu_luc|da_xu_ly` & `PATCH /api/kb/documents/{doc_id}/validity` (`{validity_status, superseded_by?}`)

- [ ] **Step 1: Write failing tests for strict NotebookLM source grounding, cross-agency notebook isolation, cumulative table extraction, and 3-tab validity governance**

Create `backend/tests/test_plan2_notebooks_and_datacenter.py` testing:
1. `test_notebook_answers_strictly_from_its_sources_and_refuses_ungrounded_queries`: creates a notebook with 1 source about `"Lịch tiếp công dân thứ Năm hằng tuần"`, verifies asking about Thursday schedule returns `[doc:nguồn#`, while asking `"Thủ tục cấp giấy phép xây dựng nhà ở"` (present in global KB, absent from notebook) returns `"Không tìm thấy thông tin này trong các tài liệu nguồn của sổ tay"`.
2. `test_shared_notebook_and_kb_tables_enforce_agency_isolation_and_flag_cumulative_rows`: uploads an `.xlsx` with monthly + 6-month cumulative budget rows to `/api/kb/documents/upload` under `UBND`, verifies `/api/kb/tables` exposes `has_cumulative_warning == True`, `DU` officer cannot see `UBND` private KB or shared notebooks (`403`/filtered), and `/api/kb/review-queue?tab=hieu_luc` lists expired/superseded documents.

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m unittest backend/tests/test_plan2_notebooks_and_datacenter.py -v`  
Expected: FAIL (`404 Not Found` on `/api/ai/notebooks`).

- [ ] **Step 3: Implement `notebooks_and_kb.py` and register in `backend/main.py`**

Implement strict source-only retrieval for `/api/ai/notebooks/{nb_id}/ask` (plus deterministic structured generators for the 4 quick study actions `tom_tat`, `cau_hoi_thuong_gap`, `dong_thoi_gian`, `viec_can_lam`), folder tree + table auto-extraction in `/api/kb/*`, and the 3-tab governance/validity queue (`cho_duyet`, `hieu_luc`, `da_xu_ly`). Ensure documents marked `validity_status == "het_hieu_luc"` are excluded from default RAG retrieval unless explicitly queried by number with an expiry warning!

- [ ] **Step 4: Run tests to verify GREEN**

Run: `.venv/bin/python -m unittest backend/tests/test_plan2_notebooks_and_datacenter.py -v && .venv/bin/python -m unittest discover -s backend/tests -p "test_*.py"`  
Expected: All Backend tests PASS.

- [ ] **Step 5: Commit Task 2**

```bash
git add backend/routers/notebooks_and_kb.py backend/schemas.py backend/main.py backend/services/legal_kb.py backend/tests/test_plan2_notebooks_and_datacenter.py
git commit -m "feat(notebooks,kb): add grounded AI notebooks, KB folder/table center, and 3-tab validity review queue"
```

---

### Task 3: Dual-Pane `/ai/hoi-dap` Frontend Workspace (`ai-hoi-dap.tsx`, `file-toc-modal.tsx`, `tool-trace-accordion.tsx`)

**Files:**
- Create: `app/app/components/ai/file-toc-modal.tsx`
- Create: `app/app/components/ai/tool-trace-accordion.tsx`
- Create: `app/app/routes/ai-hoi-dap.tsx`
- Modify: `app/app/lib/api.ts`
- Modify: `app/app/routes.ts`
- Create: `app/tests/plan2-ai-workspace.test.ts`

**Interfaces:**
- Consumes: `/api/ai/*` endpoints from Task 1, `EMPTY_STATE_DISCLAIMER` & `COMPOSER_DISCLAIMER` from Plan 1.
- Produces:
  - `FileTocModal` (`open`, `onOpenChange`, `file`: renders `HỒ SƠ` metadata + `MỤC LỤC (N)` segments + hidden-sheet warning badge)
  - `ToolTraceAccordion` (`steps`: renders `Đã làm việc trên tệp · {N} bước` collapsible -> per-step duration + `LỆNH` + `KẾT QUẢ · MÃ THOÁT 0`)
  - `/ai/hoi-dap` (`?id=<convId>`): Dual-pane full-viewport workspace (`288px` collapsible history drawer with search, time groups `HÔM NAY` / `7 NGÀY QUA` / `CŨ HƠN`, rename/delete, `Phiên nhạy cảm` + `Chế độ Mật (Nội bộ)` switches; center `Xin chào,` hero + 2×2 Live Task Prompt Cards + collapsible `Tài liệu trong hội thoại (N/20)` strip + drag-drop/paste floating composer + `#004B8F` user bubble with `Sao chép` / `Sửa & gửi lại` + bordered-table AI markdown with clickable `[doc:tệp#ID]` badges + `Sao chép / Tạo lại / Hữu ích / Chưa tốt / Nhận xét / Giao việc` bar + floating `Về cuối` button).

- [ ] **Step 1: Write failing frontend tests for `/ai/hoi-dap` dual-pane UX, disclaimers, inline `[doc:tệp#ID]` parser, trace accordion, and TOC modal**

Create `app/tests/plan2-ai-workspace.test.ts` testing inline citation tokenization (`[doc:tệp#207]` -> interactive badge), conversation time-grouping helper (`HÔM NAY`, `7 NGÀY QUA`, `CŨ HƠN`), presence of both legal disclaimers, `Đã làm việc trên tệp`, `Sửa & gửi lại`, `Nhận xét`, `Phiên nhạy cảm`, `Chế độ Mật`, and WCAG/WIG rules.

- [ ] **Step 2: Run test to verify it fails**

Run: `npm --prefix app test`  
Expected: FAIL (`Cannot find module '../app/routes/ai-hoi-dap.tsx'`).

- [ ] **Step 3: Implement `file-toc-modal.tsx`, `tool-trace-accordion.tsx`, `ai-hoi-dap.tsx`, and mount at `/ai/hoi-dap`**

Implement the components and route with `15px` `leading-[1.7]` chat typography, bordered administrative tables inside `FormattedMarkdown`, drag-and-drop + clipboard paste upload (`accept=".pdf,.png,.jpg,.jpeg,.docx,.xlsx,.csv,.txt,.md,.json"`), `startTransition` + `<ViewTransition default="none">`, and `scrollTo` (no `scrollIntoView`). Mount `routes/ai-hoi-dap.tsx` at `/ai/hoi-dap` in `app/app/routes.ts`.

- [ ] **Step 4: Run Frontend tests & typecheck**

Run: `npm --prefix app test && npm --prefix app run typecheck`  
Expected: PASS with 0 errors.

- [ ] **Step 5: Commit Task 3**

```bash
git add app/
git commit -m "feat(hoi-dap-ui): build dual-pane /ai/hoi-dap workspace with history, live task cards, file TOC modal, and tool trace"
```

---

### Task 4: Grounded AI Notebooks UI (`/ai/so-tay` & `/ai/so-tay/:notebookId`)

**Files:**
- Create: `app/app/routes/ai-so-tay-list.tsx`
- Create: `app/app/routes/ai-so-tay-detail.tsx`
- Modify: `app/app/lib/api.ts`
- Modify: `app/app/routes.ts`
- Modify: `app/tests/plan2-ai-workspace.test.ts`

**Interfaces:**
- Consumes: `/api/ai/notebooks*` from Task 2, `FileTocModal` & `ToolTraceAccordion` from Task 3.
- Produces:
  - `/ai/so-tay`: Notebook cards grid (own + shared within agency/dept), create notebook dialog, source/table counter badges.
  - `/ai/so-tay/:notebookId`: Full-viewport 2-pane NotebookLM workspace — left rail `Nguồn (N/50)` (upload file or attach from Internal KB, view `Hồ sơ & Mục lục`, remove source), top `Chia sẻ` toggle, center grounded chat with 4 study starter cards (*Tóm tắt tài liệu*, *Câu hỏi thường gặp*, *Dòng thời gian*, *Việc cần làm*) and clickable `[doc:nguồn#ID]` citations.

- [ ] **Step 1: Write failing tests for `/ai/so-tay` & `/ai/so-tay/:notebookId` routes and 4 study starter cards**

Extend `app/tests/plan2-ai-workspace.test.ts` verifying `ai-so-tay-list.tsx` and `ai-so-tay-detail.tsx` render the `50`-source quota indicator, `Chia sẻ` control, all 4 study starter cards, and strict grounded guidance copy (`"Mỗi sổ tay là một kho tài liệu riêng"`).

- [ ] **Step 2: Run test to verify it fails**

Run: `npm --prefix app test`  
Expected: FAIL (`ENOENT` on `ai-so-tay-list.tsx`).

- [ ] **Step 3: Implement `ai-so-tay-list.tsx` and `ai-so-tay-detail.tsx` and register in `app/app/routes.ts`**

Build both routes following all accessibility and View Transition conventions, reusing `FileTocModal` for `nguồn#ID` inspection.

- [ ] **Step 4: Run Frontend tests & typecheck**

Run: `npm --prefix app test && npm --prefix app run typecheck`  
Expected: PASS.

- [ ] **Step 5: Commit Task 4**

```bash
git add app/
git commit -m "feat(so-tay-ui): add NotebookLM-style /ai/so-tay and /ai/so-tay/:notebookId grounded workspace"
```

---

### Task 5: Data Center (`/admin/ai/kho-du-lieu-noi-bo`) & 3-Tab Governance Queue (`/admin/ai/kho-du-lieu-noi-bo/cho-duyet`) + Enable All 5 `AI TRỢ LÝ` Sidebar Links

**Files:**
- Create: `app/app/routes/kb-data-center.tsx`
- Create: `app/app/routes/kb-review-queue.tsx`
- Modify: `app/app/components/layout/workspace-shell.tsx`
- Modify: `app/app/routes/legacy-redirect.tsx`
- Modify: `app/app/routes.ts`
- Modify: `app/tests/plan2-ai-workspace.test.ts`
- Modify: `app/tests/ui-design-a11y.test.ts`

**Interfaces:**
- Consumes: `/api/kb/*` & `/api/m04/*` endpoints.
- Produces:
  - `/admin/ai/kho-du-lieu-noi-bo`: Left folder tree (`kb_folders`) + tabs `TÀI LIỆU` (semantic/Vietnamese-folded search, upload `.xlsx`/`.docx`/`.pdf`, direct viewer) & `KHO BẢNG` (structured preview of extracted tables + prominent amber/red warning badge when `has_cumulative_warning` is true).
  - `/admin/ai/kho-du-lieu-noi-bo/cho-duyet`: 3 tabs `Chờ duyệt`, `Hiệu lực` (flagging `sap_het_hieu_luc` / `het_hieu_luc` & `superseded_by` replacement action), and `Đã xử lý`.
  - Enables `/ai/so-tay` and `/admin/ai/kho-du-lieu-noi-bo/cho-duyet` in `WorkspaceShell` (`ENABLED_SIDEBAR_HREFS`).

- [ ] **Step 1: Write failing tests for Data Center `KHO BẢNG` warning UI, 3-tab Governance Queue, and 5/5 active `AI TRỢ LÝ` sidebar items**

Extend `app/tests/plan2-ai-workspace.test.ts` verifying `kb-data-center.tsx`, `kb-review-queue.tsx`, `/xu-ly-tai-lieu` -> `/ai/so-tay` redirect, `/nguon-van-ban?tab=de-nghi` -> `/admin/ai/kho-du-lieu-noi-bo/cho-duyet` redirect, and all 5 `AI TRỢ LÝ` links enabled in `WorkspaceShell`.

- [ ] **Step 2: Run test to verify it fails**

Run: `npm --prefix app test`  
Expected: FAIL (`ENOENT` on `kb-data-center.tsx`).

- [ ] **Step 3: Implement `kb-data-center.tsx` & `kb-review-queue.tsx`, update `WorkspaceShell`, `legacy-redirect.tsx`, `routes.ts`, and `ui-design-a11y.test.ts`**

Build both routes, wire `/admin/ai/kho-du-lieu-noi-bo` and `/admin/ai/kho-du-lieu-noi-bo/cho-duyet` in `routes.ts`, enable items #2 and #5 in `WorkspaceShell`, and keep `ui-design-a11y.test.ts` covering the active route files.

- [ ] **Step 4: Run full Backend + Frontend test suites, typecheck, and production build**

Run: `.venv/bin/python -m unittest discover -s backend/tests -p "test_*.py" && npm --prefix app test && npm --prefix app run typecheck && npm --prefix app run build`  
Expected: All Backend & Frontend tests PASS, `typecheck` and `build` exit `0`.

- [ ] **Step 5: Commit Task 5**

```bash
git add app/
git commit -m "feat(kb-ui): add folder/table Data Center, 3-tab validity review queue, and complete AI Tro Ly suite"
```
