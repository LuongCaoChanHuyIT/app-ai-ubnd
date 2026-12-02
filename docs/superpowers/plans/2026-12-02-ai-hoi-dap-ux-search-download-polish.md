# AI Hỏi Đáp (`/ai/hoi-dap`) UX, Search & Attachment Download Polish Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Close the 4 remaining parity, UX, and accessibility gaps identified by live-auditing `https://phuongchoquan.ivier.vn/ai/hoi-dap` against `UBND-AI-Support` — adding Vietnamese diacritic-insensitive history search with pagination, original attachment download from the conversation file tray, flicker-free thread switching with sub-header metadata, and responsive 3-pane auto-collapse with readable Markdown tables and quick-action prompt starters.

**Architecture:** Extend `GET /api/ai/conversations` with `fold_vietnamese` filtering and `limit`/`offset` pagination, populate the existing `conversation_files.file_blob` column on upload to serve authenticated downloads via `GET /api/ai/conversations/{conv_id}/files/{file_id}/download`, and refine `app/app/routes/ai-hoi-dap.tsx`, `app/app/lib/ai-workspace-helpers.ts`, and `app/app/components/ui/formatted-markdown.tsx` with pure testable helpers and accessible form/drawer semantics.

**Tech Stack:** Python 3.12+, FastAPI, SQLite (WAL), React 19.3, React Router v8.5 SSR, Tailwind CSS v4, TypeScript (`node:test` + `tsx`).

**Spec:** `docs/superpowers/specs/2026-12-02-ai-hoi-dap-live-audit-and-ux-upgrade-design.md`

## Global Constraints

- Preserve 100% backward compatibility with all existing Backend (`unittest`) and Frontend (`node:test`, `tsc`, `npm run build`) test suites; `GET /api/ai/conversations` must keep returning `{"conversations": [...]}` while adding `has_more` and `total`.
- Keep both `EMPTY_STATE_DISCLAIMER` and `COMPOSER_DISCLAIMER` referenced and rendered in `app/app/routes/ai-hoi-dap.tsx` (show `EMPTY_STATE_DISCLAIMER` on the empty welcome screen and `COMPOSER_DISCLAIMER` once messages exist, preventing stacked duplicate disclaimers).
- Never include raw `file_blob` bytes in any JSON payload returned by `/api/ai/conversations/{conv_id}` or `/api/ai/conversations/{conv_id}/files`; enforce strict `owner_email` + `agency_id` isolation (`404` on cross-actor or cross-agency access) on `/files/{file_id}/download`.
- Zero `transition-all`, zero ASCII `...` in UI literals (use `…`), explicit `type="button"` / `type="submit"`, `aria-label` on all icon-only buttons, `tabular-nums` on counters, and explicit `id` + `name` on all form controls in `/ai/hoi-dap` (resolving Chrome DevTools form-field a11y issue `msgid=51`).

## Review Focus

- **Cross-actor / cross-agency IDOR on conversation file download:** Officer B or an officer from agency `DU` calling `GET /api/ai/conversations/{conv_id}/files/{file_id}/download` for Officer A's SQLite or `ephem_` file must receive HTTP `404` and never receive file bytes. (Tested in Task 2)
- **Legacy `conversation_files` rows with `file_blob IS NULL`:** Downloading a pre-migration attachment whose `file_blob` is `NULL` must fall back cleanly to UTF-8 `extracted_text` (`text/plain; charset=utf-8`) instead of raising a `500` `TypeError`. (Tested in Task 2)
- **Vietnamese `đ`/`Đ` and combined NFD diacritic search mismatches:** Searching `"van ban den"` or `"don khieu nai"` must match `"Văn bản đến"` and `"Đơn khiếu nại"` identically in both client instant filter and server `GET /api/ai/conversations?q=...`. (Tested in Task 1)
- **Stale thread response overwriting a newly clicked conversation:** Rapidly clicking Thread A then Thread B must ignore Thread A's late response (`cancelled` flag) and show the loading skeleton without flashing the `Xin chào,` welcome screen. (Tested in Task 3)
- **Responsive sidebar trapping focus or leaving `< 420px` chat width on `1280px` laptops when Pane 3 opens:** Opening `ChatArtifactPanel` or `WorkContextPanel` at viewport width `< 1440px` must auto-collapse `ChatSidebar` so the middle chat column keeps readable width for Markdown tables. (Tested in Task 4)

---

## File Structure

- Modify: `backend/db.py` — Ensure `conversation_files.file_blob` migration guard via `_ensure_column` for legacy SQLite DBs.
- Modify: `backend/routers/ai_conversations.py` — Add `fold_vietnamese` search + `limit`/`offset`/`has_more`/`total` pagination to `list_conversations`; persist `file_blob` on upload (SQLite + `ephem_`), strip `file_blob` in JSON serializers, and add `GET /api/ai/conversations/{conv_id}/files/{file_id}/download`.
- Modify: `app/app/lib/ai-workspace-helpers.ts` — Add `foldVietnameseText`, `filterConversationsByQuery`, `formatConversationStartLabel`, and `shouldAutoCollapseHistory(viewportWidth, rightPaneOpen)`.
- Modify: `app/app/components/ui/formatted-markdown.tsx` — Prevent character-by-character wrapping of short code/numeric cells inside Markdown tables (`min-w-[88px] break-normal` on short tokens).
- Modify: `app/app/routes/ai-hoi-dap.tsx` — Wire debounced server search + `Xem thêm` pagination, `id`/`name` form attributes, per-file `Tải tệp` download button, `loadingThread` skeleton loader, sub-header `Bắt đầu DD-MM HH:mm`, live streaming dot in sidebar, non-duplicated disclaimers, responsive mobile/tablet drawer + `<1440px` auto-collapse, and 3 quick-action starter chips (`So sánh 2 văn bản`, `Tra cứu TTHC`, `Soạn công văn`).
- Create: `backend/tests/test_ai_hoi_dap_polish.py` & `app/tests/ai-hoi-dap-polish.test.ts`.

---

### Task 1: Vietnamese Diacritic-Insensitive History Search, Pagination & Accessible Search Input

**Files:**
- Modify: `backend/routers/ai_conversations.py:765-814`
- Modify: `app/app/lib/ai-workspace-helpers.ts`
- Modify: `app/app/routes/ai-hoi-dap.tsx:244-255,714-769,895-903`
- Create: `backend/tests/test_ai_hoi_dap_polish.py`
- Create: `app/tests/ai-hoi-dap-polish.test.ts`

**Interfaces:**
- Produces on `GET /api/ai/conversations`:
  - Query params: `q: str = ""`, `limit: int = Query(default=50, ge=1, le=200)`, `offset: int = Query(default=0, ge=0)`
  - Response: `{"conversations": list[dict], "total": int, "has_more": bool}`
  - Filtering uses `fold_vietnamese` from `backend.services.legal_kb` across both `_SENSITIVE_CONVS` and SQLite rows before slicing `[offset : offset + limit]`.
- Produces in `app/app/lib/ai-workspace-helpers.ts`:
  - `foldVietnameseText(raw: string): string` — NFD-decomposes, strips combining marks, maps `đ`/`Đ` → `d`, lowercases and trims.
  - `filterConversationsByQuery<T extends { title: string }>(items: T[], query: string): T[]`

- [ ] **Step 1: Write failing Backend and Frontend tests for diacritic-insensitive search and pagination**

Create `backend/tests/test_ai_hoi_dap_polish.py` with `TestConversationSearchAndPagination`:
1. `test_diacritic_insensitive_search_matches_vietnamese_titles`: create conversations titled `"Văn bản đến khẩn cấp"` and `"Đơn khiếu nại đất đai"`; assert `GET /api/ai/conversations?q=van%20ban%20den` returns `"Văn bản đến khẩn cấp"` and `GET /api/ai/conversations?q=don%20khieu%20nai` returns `"Đơn khiếu nại đất đai"`.
2. `test_pagination_returns_total_and_has_more`: create 4 conversations; `GET /api/ai/conversations?limit=2&offset=0` returns `len(conversations) == 2`, `total == 4`, `has_more is True`; `offset=2` returns `len == 2`, `has_more is False`.

Create `app/tests/ai-hoi-dap-polish.test.ts` testing:
1. `foldVietnameseText("Đơn Khiếu Nại — Văn bản đến")` equals `"don khieu nai — van ban den"`.
2. `filterConversationsByQuery` matches `"Văn bản đến"` with `"van ban"` and `"Đơn khiếu nại"` with `"don khieu"`.

- [ ] **Step 2: Run Backend & Frontend tests to verify they fail**

Run: `.venv/bin/python -m unittest backend/tests/test_ai_hoi_dap_polish.py -v && cd app && node --import tsx --test tests/ai-hoi-dap-polish.test.ts`  
Expected: FAIL (`AssertionError` on diacritic query / missing `has_more` and missing export `foldVietnameseText`).

- [ ] **Step 3: Implement diacritic-insensitive search + pagination in `backend/routers/ai_conversations.py`, helpers in `app/app/lib/ai-workspace-helpers.ts`, and debounced search + `Xem thêm` + `id`/`name` attrs in `app/app/routes/ai-hoi-dap.tsx`**

Use `fold_vietnamese` in `list_conversations`, merge `_SENSITIVE_CONVS` and SQLite matches sorted by `updated_at DESC`, compute `total = len(all_items)` and `has_more = offset + limit < total`. In `ai-hoi-dap.tsx`, add `id="hoi-dap-history-search"` + `name="history_query"` on the search `<Input>`, `name="prompt"` on `<Textarea id="hoi-dap-composer">`, `300ms` debounced fetch of `/api/ai/conversations?q=...&limit=50&offset=0`, and a `Xem thêm` button when `hasMoreConversations` is true.

- [ ] **Step 4: Run Task 1 tests and existing AI tests to verify they pass**

Run: `.venv/bin/python -m unittest backend/tests/test_ai_hoi_dap_polish.py backend/tests/test_ai_3pane_parity.py -v && cd app && node --import tsx --test tests/ai-hoi-dap-polish.test.ts && npm run typecheck`  
Expected: PASS (`0` errors).

- [ ] **Step 5: Commit Task 1**

```bash
git add backend/routers/ai_conversations.py app/app/lib/ai-workspace-helpers.ts app/app/routes/ai-hoi-dap.tsx backend/tests/test_ai_hoi_dap_polish.py app/tests/ai-hoi-dap-polish.test.ts
git commit -m "feat(ai): add Vietnamese diacritic-insensitive history search, pagination, and form a11y ids"
```

---

### Task 2: Conversation Attachment Download Endpoint & File Tray Download Button

**Files:**
- Modify: `backend/db.py:1427-1439`
- Modify: `backend/routers/ai_conversations.py:350-375,892-925,1050-1128,1196-1218`
- Modify: `app/app/routes/ai-hoi-dap.tsx:647-655,1439-1463`
- Modify: `backend/tests/test_ai_hoi_dap_polish.py`

**Interfaces:**
- Consumes: `_load_sql_conversation_or_404`, `_ephem_key`, `_SENSITIVE_CONVS`, `_SENSITIVE_LOCK` in `backend/routers/ai_conversations.py`.
- Produces:
  - `GET /api/ai/conversations/{conv_id}/files/{file_id}/download` -> returns `Response` with original `file_blob` bytes (`media_type=mime_type`, `Content-Disposition: attachment; filename=...; filename*=UTF-8''...`). If `file_blob` is `None` (legacy row), falls back to `extracted_text.encode("utf-8")` with `text/plain; charset=utf-8` and `.txt` suffix.
  - `_serialize_conv_file` strips `file_blob` so binary bytes are never serialized into JSON responses.
  - `handleDownloadFile(file: AiFileEntry)` in `app/app/routes/ai-hoi-dap.tsx` wired to a `Tải tệp` button (`aria-label="Tải tệp ..."`) inside each row of `Tài liệu trong hội thoại`.

- [ ] **Step 1: Write failing Backend tests for file download, legacy `NULL` blob fallback, JSON non-leakage, and cross-actor `404` IDOR protection**

Extend `backend/tests/test_ai_hoi_dap_polish.py` with `TestConversationFileDownload`:
1. `test_upload_and_download_preserves_original_bytes_and_hides_blob_from_json`: upload `bao_cao_q4.txt` with content `b"Bao cao quy IV - 18362 ho so"`; assert `GET /conversations/{cid}` file JSON does **not** contain `"file_blob"`; assert `GET /conversations/{cid}/files/{fid}/download` returns HTTP `200`, `resp.content == b"Bao cao quy IV - 18362 ho so"`, and `attachment` in `Content-Disposition`.
2. `test_legacy_null_blob_falls_back_to_extracted_text`: set `UPDATE conversation_files SET file_blob = NULL WHERE id = ?` in SQLite; assert `GET .../download` returns HTTP `200` with `extracted_text` UTF-8 bytes and no `500`.
3. `test_cross_actor_download_returns_404`: second officer calling `GET .../files/{fid}/download` receives HTTP `404`.
4. `test_ephem_sensitive_file_download_works_for_owner_and_404_for_other`: upload file to `ephem_` conversation; owner downloads HTTP `200` matching bytes; second officer receives HTTP `404`.

- [ ] **Step 2: Run Backend tests to verify they fail**

Run: `.venv/bin/python -m unittest backend/tests/test_ai_hoi_dap_polish.py -v`  
Expected: FAIL (`404` on `/download`).

- [ ] **Step 3: Persist `file_blob` on upload, add `_ensure_column(..., "file_blob", "BLOB")` in `backend/db.py`, implement `GET /conversations/{conv_id}/files/{file_id}/download`, and wire `Tải tệp` button in `app/app/routes/ai-hoi-dap.tsx`**

Use RFC 5987 UTF-8 `filename*=UTF-8''...` encoding in `Content-Disposition` (same pattern as `export_chat_artifact_docx` at `ai_conversations.py:2094-2099`) and sanitize ASCII fallback filename.

- [ ] **Step 4: Run Backend tests & Frontend typecheck to verify they pass**

Run: `.venv/bin/python -m unittest backend/tests/test_ai_hoi_dap_polish.py backend/tests/test_ai_3pane_parity.py -v && cd app && npm run typecheck`  
Expected: PASS (`0` errors).

- [ ] **Step 5: Commit Task 2**

```bash
git add backend/db.py backend/routers/ai_conversations.py app/app/routes/ai-hoi-dap.tsx backend/tests/test_ai_hoi_dap_polish.py
git commit -m "feat(ai): add authenticated conversation attachment download endpoint and tray action"
```

---

### Task 3: Flicker-Free Thread Switching Skeleton, Sub-Header Metadata & Single-Context Disclaimers

**Files:**
- Modify: `app/app/lib/ai-workspace-helpers.ts`
- Modify: `app/app/routes/ai-hoi-dap.tsx:180-306,845-875,930-948,1050-1102,1548-1553`
- Modify: `app/tests/ai-hoi-dap-polish.test.ts`

**Interfaces:**
- Produces in `app/app/lib/ai-workspace-helpers.ts`:
  - `formatConversationStartLabel(iso?: string): string` — formats `"2026-11-27T11:07:00+07:00"` -> `"Bắt đầu 27-11 11:07"` (returns `""` if invalid/empty).
- Updates in `app/app/routes/ai-hoi-dap.tsx`:
  - `loadingThread` boolean state set `true` immediately when `activeConvParam` changes (before `apiRequest` resolves) and `false` in `.finally()` (guarded by `if (!cancelled)`), rendering an accessible skeleton loader (`role="status" aria-label="Đang tải cuộc trò chuyện…"`) instead of flashing the `Xin chào,` welcome screen.
  - Sub-header shows `formatConversationStartLabel(activeConv.created_at || activeConv.updated_at)` under `activeConv.title`.
  - `ChatSidebar` shows a live pulsing emerald dot (`aria-label="Đang tạo phản hồi"`) on the conversation item matching `activeConv?.public_id` while `busy === true`.
  - Renders `EMPTY_STATE_DISCLAIMER` when `messages.length === 0 && !pendingUserMessage && !loadingThread`, and renders `COMPOSER_DISCLAIMER` below the composer only when `messages.length > 0 || Boolean(pendingUserMessage)` (eliminating double-disclaimer stacking while keeping both disclaimer constants active).

- [ ] **Step 1: Write failing Frontend tests for `formatConversationStartLabel` and thread-loading / disclaimer / sub-header invariants**

Extend `app/tests/ai-hoi-dap-polish.test.ts`:
1. `formatConversationStartLabel("2026-11-27T11:07:00Z")` returns `"Bắt đầu 27-11 11:07"`; `formatConversationStartLabel("")` returns `""`.
2. Static source check on `app/app/routes/ai-hoi-dap.tsx` verifying `loadingThread`, `Đang tải cuộc trò chuyện…`, `formatConversationStartLabel`, and both `EMPTY_STATE_DISCLAIMER` and `COMPOSER_DISCLAIMER` remain present.

- [ ] **Step 2: Run Frontend tests to verify they fail**

Run: `cd app && node --import tsx --test tests/ai-hoi-dap-polish.test.ts`  
Expected: FAIL (`formatConversationStartLabel` not exported / `loadingThread` missing).

- [ ] **Step 3: Implement `formatConversationStartLabel` in `app/app/lib/ai-workspace-helpers.ts` and update thread-switching, sub-header, running dot, and conditional disclaimers in `app/app/routes/ai-hoi-dap.tsx`**

Clear stale `messages` and set `loadingThread = true` when switching to a different `activeConvParam`, and guard state updates with `if (!cancelled)` so rapid thread switches never race.

- [ ] **Step 4: Run Frontend tests & typecheck to verify they pass**

Run: `cd app && node --import tsx --test tests/ai-hoi-dap-polish.test.ts tests/plan2-ai-workspace.test.ts && npm run typecheck`  
Expected: PASS (`0` errors).

- [ ] **Step 5: Commit Task 3**

```bash
git add app/app/lib/ai-workspace-helpers.ts app/app/routes/ai-hoi-dap.tsx app/tests/ai-hoi-dap-polish.test.ts
git commit -m "feat(ui): add thread-loading skeleton, sub-header timestamp, running indicator, and deduplicated disclaimers"
```

---

### Task 4: Responsive 3-Pane Auto-Collapse, Diverse Quick-Action Starters & Readable Markdown Tables

**Files:**
- Modify: `app/app/lib/ai-workspace-helpers.ts`
- Modify: `app/app/components/ui/formatted-markdown.tsx:134-170`
- Modify: `app/app/routes/ai-hoi-dap.tsx:181-183,314-332,745-755,1065-1098`
- Modify: `app/tests/ai-hoi-dap-polish.test.ts`

**Interfaces:**
- Produces in `app/app/lib/ai-workspace-helpers.ts`:
  - `shouldAutoCollapseHistory(viewportWidth: number, rightPaneOpen: boolean): boolean` — returns `true` when `viewportWidth < 1024` or (`rightPaneOpen && viewportWidth < 1440`).
  - `QUICK_AI_STARTERS: ReadonlyArray<{ key: string; label: string; prompt: string }>` — 3 non-task capability chips:
    1. `so_sanh`: `"So sánh 2 văn bản"` → `"Hãy so sánh điểm khác biệt chính giữa các văn bản tôi đính kèm và đề xuất bản nên sử dụng."`
    2. `tra_cuu_tthc`: `"Tra cứu thủ tục hành chính"` → `"Tra cứu danh mục thủ tục hành chính thuộc thẩm quyền giải quyết của UBND cấp phường và thời hạn xử lý."`
    3. `soan_cong_van`: `"Soạn công văn hành chính"` → `"Soạn công văn báo cáo tình hình thực hiện nhiệm vụ tuần này theo đúng thể thức Nghị định 30/2020/NĐ-CP."`

- [ ] **Step 1: Write failing Frontend tests for `shouldAutoCollapseHistory`, `QUICK_AI_STARTERS`, and table cell wrapping**

Extend `app/tests/ai-hoi-dap-polish.test.ts`:
1. `shouldAutoCollapseHistory(900, false) === true`, `shouldAutoCollapseHistory(1280, false) === false`, `shouldAutoCollapseHistory(1280, true) === true`, `shouldAutoCollapseHistory(1440, true) === false`.
2. `QUICK_AI_STARTERS` has 3 entries covering `so_sanh`, `tra_cuu_tthc`, `soan_cong_van`.
3. `app/app/routes/ai-hoi-dap.tsx` contains zero `transition-all`, zero ASCII `...` in UI literals, uses `shouldAutoCollapseHistory`, and renders `QUICK_AI_STARTERS`.

- [ ] **Step 2: Run Frontend tests to verify they fail**

Run: `cd app && node --import tsx --test tests/ai-hoi-dap-polish.test.ts`  
Expected: FAIL (`shouldAutoCollapseHistory` / `QUICK_AI_STARTERS` not exported).

- [ ] **Step 3: Implement responsive auto-collapse + mobile drawer, quick-action starter chips, and readable table cell widths**

- In `ai-hoi-dap.tsx`: initialize `historyOpen` conservatively (`false` on `< 1024px` via `useEffect` after mount to avoid SSR hydration mismatch), render `ChatSidebar` as a `fixed inset-y-0 left-0 z-30 shadow-xl lg:static lg:z-auto lg:shadow-none` slide-over drawer with a backdrop on `< 1024px`, and call `if (typeof window !== "undefined" && shouldAutoCollapseHistory(window.innerWidth, true)) setHistoryOpen(false)` inside `openRightPane` when opening `"artifact"` or `"work"`.
- Render `QUICK_AI_STARTERS` as a subtle pill row below the 4 role-based `taskCards` on the welcome screen.
- In `app/app/components/ui/formatted-markdown.tsx`: give `<th>` `whitespace-nowrap` and `<td>` `min-w-[88px] break-words` (with `whitespace-nowrap` when the plain text length of a cell is `<= 16` chars, preventing codes like `1.010744` from wrapping onto 4 lines).

- [ ] **Step 4: Run full Backend + Frontend test suites, TypeScript check, and Production SSR Build**

Run: `.venv/bin/python -m unittest discover -s backend/tests -v && cd app && npm test && npm run typecheck && npm run build`  
Expected: 100% PASS across all Backend and Frontend tests, `0` TypeScript errors, clean SSR + client build.

- [ ] **Step 5: Commit Task 4**

```bash
git add app/app/lib/ai-workspace-helpers.ts app/app/components/ui/formatted-markdown.tsx app/app/routes/ai-hoi-dap.tsx app/tests/ai-hoi-dap-polish.test.ts
git commit -m "feat(ui): add responsive 3-pane auto-collapse, quick-action starters, and readable Markdown tables"
```
