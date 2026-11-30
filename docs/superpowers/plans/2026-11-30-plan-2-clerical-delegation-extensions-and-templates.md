# Clerical Delegation, Deadline Extensions, Outgoing AI Briefs & Complaint Templates Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Bring document-and-task governance, outgoing signing workflows, legal templates, and real-time notifications to full parity with `phuongchoquan.ivier.vn` — adding intra-department delegation (`Hạn nội bộ <= Hạn gốc` + AI specialist suggestions), deadline extension requests (`Xin gia hạn`), task return/redo loops, outgoing `AI Tóm tắt chờ ký` with approve/return/archive/recall actions, document comments & audit timelines, Nghị định `124/2020/NĐ-CP` complaint templates, and SSE notification streaming.

**Architecture:** Add additive SQLite tables (`task_extension_requests`, `document_comments`, `document_history`) and task delegation columns idempotently in `backend/db.py`, expose role-guarded workflow endpoints in `backend/routers/dispatches_and_tasks.py` and `backend/routers/org_and_profile.py`, extend `nd30_engine.py` with 7 statutory complaint-resolution templates, and wire intuitive dialogs, comment/history tabs, and SSE toast notifications across the React Router v8.5 workspace routes.

**Tech Stack:** Python 3.12+, FastAPI (`StreamingResponse` SSE), SQLite (WAL), React 19.3, React Router v8.5 SSR, Tailwind CSS v4, TypeScript.

**Spec:** `docs/superpowers/specs/2026-11-30-phuongchoquan-full-analysis-and-parity-design.md`

## Global Constraints

- Preserve 100% backward compatibility with all existing Backend (`unittest`) and Frontend (`node:test` + `tsc`) tests and multi-agency (`UBND`, `DU`, `UBMTTQ`) access controls.
- Enforce statutory deadline invariant: `internal_due_date` (`Hạn nội bộ`) when a department head delegates a task **must never exceed** the parent task/incoming document's `due_date` (`Hạn được giao`) — reject violations with HTTP `400` and exact message `"Hạn nội bộ không được muộn hơn hạn được giao."`.
- Enforce agency & security-level Zero-Trust checks (`assert_agency_and_security_access`) on every comment, history timeline, AI pending-signature summary, and SSE notification stream endpoint.
- Enforce zero `transition-all`, zero ASCII `...` in UI string literals (use `…`), explicit button `type`, accessible form labels, and `tabular-nums` on all date/deadline counters.

## Review Focus

- **Department head delegating task with `internal_due_date` later than statutory `due_date`:** Submitting `internal_due_date = "2026-12-15"` on a task whose `due_date = "2026-12-10"` must return HTTP `400` without mutating the task. (Tested in Task 1)
- **Rejected deadline extension accidentally overwriting original `due_date`:** When a leader rejects (`approved=False`) an extension request from `2026-12-05` to `2026-12-12`, `tasks.due_date` must remain `"2026-12-05"` and the rejection reason must be recorded. (Tested in Task 1)
- **Cross-agency or unauthorized specialist reading `MẬT` incoming/outgoing comments, history, or `ai-summary`:** An officer outside the assigned list or in another agency (`DU` vs `UBND`) calling `/comments`, `/history`, or `/di/{id}/ai-summary` on a `mat` document must receive HTTP `403`. (Tested in Task 2)
- **Non-author editing or deleting another officer's document comment:** Calling `PATCH` or `DELETE` on `/api/van-ban/den/{doc_id}/comments/{comment_id}` by a different specialist must return HTTP `403`. (Tested in Task 2)
- **Complaint templates (`Nghị định 124/2020/NĐ-CP`) failing `audit_nd30_draft` due to specialized headings:** Generating any of the 7 complaint templates (e.g. `kn-bb-doi-thoai` Mẫu 14 with dialogue participants/signatures or `kn-qd-giai-quyet-lan-dau` Mẫu 15) must score `>= 90/100` in `audit_nd30_draft` and export valid `.docx` bytes. (Tested in Task 3)

---

## File Structure

- Modify: `backend/db.py` — Create `task_extension_requests`, `document_comments`, and `document_history` tables in `SCHEMA_SQL`, plus `_ensure_column` on `tasks` (`internal_due_date`, `delegated_by`, `return_reason`, `redo_note`, `reopen_count`) and `outgoing_documents` (`return_reason`, `recall_reason`).
- Modify: `backend/schemas.py` — Add Pydantic request models: `TaskDelegateRequest`, `TaskExtensionCreateRequest`, `TaskExtensionDecisionRequest`, `TaskReturnRequest`, `TaskRedoRequest`, `OutgoingActionReasonRequest`, `DocumentCommentCreateRequest`, `DocumentCommentPatchRequest`.
- Modify: `backend/routers/dispatches_and_tasks.py` — Implement delegation + AI specialist suggestions, extension request/decision endpoints, task return & redo endpoints, outgoing `ai-summary` + `leader-approve` / `return` / `archive` / `recall`, and shared `/comments` + `/history` endpoints for `den` and `di`.
- Modify: `backend/services/nd30_engine.py`, `backend/routers/drafting_v2.py`, `app/app/lib/nd30-paper-helpers.ts` — Add 7 statutory complaint-resolution templates per Nghị định `124/2020/NĐ-CP` (`Mẫu 03, 04, 05, 06, 13, 14, 15`).
- Modify: `backend/routers/org_and_profile.py` — Add `GET /api/me/notifications/stream` SSE endpoint.
- Create: `app/app/components/workspace/document-comments-history.tsx` — Reusable `DocumentCommentsAndHistory` tabs (`Bình luận` & `Lịch sử xử lý`) for incoming and outgoing detail pages.
- Modify: `app/app/routes/vb-cong-viec.tsx`, `app/app/routes/vb-den-detail.tsx`, `app/app/routes/vb-di-detail.tsx`, `app/app/routes/vb-soan-thao-hub.tsx`, `app/app/components/layout/workspace-shell.tsx` — Wire delegation form, extension request/approval banners, return/redo dialogs, outgoing `AI Tóm tắt chờ ký` card, comments/history tabs, complaint template category, and SSE notification bell + toasts.
- Create: `backend/tests/test_clerical_delegation_and_extensions.py` & `app/tests/clerical-workflows-parity.test.ts`.

---

### Task 1: Intra-Department Delegation (`Hạn nội bộ`), AI Officer Suggestion, Deadline Extensions & Return/Redo (`backend/db.py`, `backend/schemas.py`, `backend/routers/dispatches_and_tasks.py`)

**Files:**
- Modify: `backend/db.py`
- Modify: `backend/schemas.py`
- Modify: `backend/routers/dispatches_and_tasks.py`
- Create: `backend/tests/test_clerical_delegation_and_extensions.py`

**Interfaces:**
- Produces HTTP endpoints in `backend/routers/dispatches_and_tasks.py`:
  - `GET /api/van-ban/den/{doc_id}/delegate-suggestions` -> `{"due_date": str, "suggested_internal_due_date": str, "candidates": list[{"email": str, "full_name": str, "department_id": str, "matches_field": bool, "open_task_count": int}]}` sorted by `(not matches_field, open_task_count)`.
  - `POST /api/van-ban/cong-viec/{task_id}/delegate` (`TaskDelegateRequest`: `lead_email: str`, `coordinator_emails: list[str] = []`, `internal_due_date: str = ""`, `note: str = ""`) -> requires `dept_head` / `agency_leader` / `ward_admin` / `super_admin`, enforces `internal_due_date <= task.due_date` (`400` if violated), updates `assignee`, `coordinators_json`, `internal_due_date`, `delegated_by`, logs history & notifies assignees.
  - `POST /api/van-ban/cong-viec/{task_id}/extensions` (`TaskExtensionCreateRequest`: `new_due_date: str`, `reason: str`) -> creates `task_extension_requests` row (`status = 'cho_duyet'`).
  - `PATCH /api/van-ban/cong-viec/{task_id}/extensions/{ext_id}` (`TaskExtensionDecisionRequest`: `approved: bool`, `review_note: str = ""`) -> requires leader/dept_head/admin; when `approved` updates `tasks.due_date = new_due_date` (`status = 'da_duyet'`), else preserves `old_due_date` (`status = 'tu_choi'`).
  - `POST /api/van-ban/cong-viec/{task_id}/return` (`TaskReturnRequest`: `reason: str`) -> sets `workflow_stage = "tra_lai"`, `return_reason = reason`, notifies assigner.
  - `POST /api/van-ban/cong-viec/{task_id}/redo` (`TaskRedoRequest`: `points_to_fix: str`) -> requires leader/dept_head/admin on a `cho_duyet` task, increments `reopen_count`, sets `workflow_stage = "dang_xu_ly"`, `redo_note = points_to_fix`.

- [ ] **Step 1: Write failing tests for delegation deadline guard, specialist ranking, extension approve/reject, task return, and task redo**

Create `backend/tests/test_clerical_delegation_and_extensions.py` (`TestDelegationExtensionsAndRedo`):
1. `GET /api/van-ban/den/{doc_id}/delegate-suggestions` ranks specialist matching `field_code` and fewer open tasks first and computes `suggested_internal_due_date <= due_date`.
2. `POST /api/van-ban/cong-viec/{task_id}/delegate` with `internal_due_date > due_date` fails with `400` (`"Hạn nội bộ không được muộn hơn hạn được giao."`); valid `internal_due_date` succeeds and updates `assignee` + `coordinators`.
3. Specialist creates extension request (`old="2026-12-05"`, `new="2026-12-12"`); rejecting keeps `due_date == "2026-12-05"`; a second extension approved by leader updates `due_date == "2026-12-12"`.
4. Specialist submitting `cho_duyet` followed by leader calling `/redo` increments `reopen_count == 1` and returns task to `workflow_stage == "dang_xu_ly"` with `redo_note`; specialist calling `/return` sets `workflow_stage == "tra_lai"`.

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m unittest backend/tests/test_clerical_delegation_and_extensions.py -v`  
Expected: FAIL (`404` on `/delegate-suggestions`, `/delegate`, `/extensions`, `/redo`, `/return`).

- [ ] **Step 3: Add schema migrations in `backend/db.py`, request models in `backend/schemas.py`, and delegation/extension/return/redo endpoints in `backend/routers/dispatches_and_tasks.py`**

Include `pending_extensions: list[dict]` in `_serialize_task_v2` / `GET /api/van-ban/cong-viec` so both `/van-ban/cong-viec` and `/van-ban/den/:docId` can render pending extension banners without N+1 fetches.

- [ ] **Step 4: Run Task 1 and existing dispatch/task tests to verify they pass**

Run: `.venv/bin/python -m unittest backend/tests/test_clerical_delegation_and_extensions.py backend/tests/test_plan3_dispatches_tasks_and_nd30.py backend/tests/test_domain_workflows_hardening.py -v`  
Expected: PASS.

- [ ] **Step 5: Commit Task 1**

```bash
git add backend/db.py backend/schemas.py backend/routers/dispatches_and_tasks.py backend/tests/test_clerical_delegation_and_extensions.py
git commit -m "feat(tasks): add department delegation guard, AI assignee ranking, deadline extensions, and return/redo flows"
```

---

### Task 2: Outgoing `AI Tóm tắt chờ ký`, Lifecycle Actions (`Duyệt`/`Trả lại`/`Lưu trữ`/`Thu hồi`), Document Comments & History Timeline

**Files:**
- Modify: `backend/db.py`
- Modify: `backend/schemas.py`
- Modify: `backend/routers/dispatches_and_tasks.py`
- Modify: `backend/tests/test_clerical_delegation_and_extensions.py`

**Interfaces:**
- Produces HTTP endpoints in `backend/routers/dispatches_and_tasks.py`:
  - `GET /api/van-ban/di/{doc_id}/ai-summary` -> `{"doc_id": int, "headline": str, "purpose": str, "legal_bases": list[str], "key_points": list[str], "recipient_scope": str, "audit_score": int}`.
  - `POST /api/van-ban/di/{doc_id}/leader-approve` (`OutgoingActionReasonRequest`: `note: str = ""`) -> requires `agency_leader` / `ward_admin` / `super_admin` in same agency, sets `status = "cho_phat_hanh"` (or `"cho_ky"` approved state), records `LEADER_APPROVE` in `document_history`.
  - `POST /api/van-ban/di/{doc_id}/return` (`OutgoingActionReasonRequest`: `reason: str` required) -> sets `status = "tra_lai"`, `return_reason = reason`, records `RETURN_DRAFT` in `document_history`, notifies `created_by`.
  - `POST /api/van-ban/di/{doc_id}/archive` -> sets `status = "luu_tru"`, records `ARCHIVE` in `document_history`.
  - `POST /api/van-ban/di/{doc_id}/recall` (`OutgoingActionReasonRequest`: `reason: str` required) -> sets `status = "thu_hoi"`, `recall_reason = reason`, records `RECALL` in `document_history`.
  - `GET /api/van-ban/{doc_kind}/{doc_id}/comments`, `POST /api/van-ban/{doc_kind}/{doc_id}/comments`, `PATCH /api/van-ban/{doc_kind}/{doc_id}/comments/{comment_id}`, `DELETE /api/van-ban/{doc_kind}/{doc_id}/comments/{comment_id}` (`doc_kind in {"den", "di"}`).
  - `GET /api/van-ban/{doc_kind}/{doc_id}/history` (`doc_kind in {"den", "di"}`) -> chronological `list[DocumentHistoryItem]`.

- [ ] **Step 1: Write failing tests for outgoing `ai-summary`, approve/return/archive/recall transitions, comment author-only edit/delete, history recording, and `MẬT` cross-user `403`**

Extend `backend/tests/test_clerical_delegation_and_extensions.py` (`TestOutgoingWorkflowCommentsAndHistory`):
1. `GET /api/van-ban/di/{doc_id}/ai-summary` extracts legal `Căn cứ` lines, key points, recipient scope, and `audit_score`; unauthorized officer on a `mat` outgoing doc gets `403`.
2. Outgoing lifecycle: leader `/return` sets `status == "tra_lai"` + history entry; creator edits and leader calls `/leader-approve` -> clerk issues number -> `/archive` sets `status == "luu_tru"`; `/recall` with reason sets `status == "thu_hoi"` and `GET /api/van-ban/di/{doc_id}/history` lists all transitions in order.
3. Officer A posts comment on incoming doc -> Officer B attempting `PATCH` or `DELETE` on Officer A's comment gets `403`; Officer A `PATCH` and `DELETE` succeed.

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m unittest backend/tests/test_clerical_delegation_and_extensions.py -v`  
Expected: FAIL (`404` on `/ai-summary`, `/comments`, `/history`).

- [ ] **Step 3: Create `document_comments` & `document_history` tables in `backend/db.py` and implement outgoing actions, `ai-summary`, comments CRUD, and history logging in `backend/routers/dispatches_and_tasks.py`**

Also record history rows automatically on `create_incoming_dispatch`, `assign_incoming_dispatch`, `patch_incoming_dispatch`, `create_outgoing_dispatch`, and `patch_outgoing_dispatch` so every document has a complete timeline from creation.

- [ ] **Step 4: Run Backend tests to verify they pass**

Run: `.venv/bin/python -m unittest backend/tests/test_clerical_delegation_and_extensions.py backend/tests/test_adversarial_security_and_unicode.py -v`  
Expected: PASS.

- [ ] **Step 5: Commit Task 2**

```bash
git add backend/db.py backend/schemas.py backend/routers/dispatches_and_tasks.py backend/tests/test_clerical_delegation_and_extensions.py
git commit -m "feat(van-ban): add outgoing AI signing summary, return/archive/recall actions, comments, and history timeline"
```

---

### Task 3: Statutory Complaint-Resolution Templates (`Nghị định 124/2020/NĐ-CP`) & SSE Notification Stream (`backend/services/nd30_engine.py`, `backend/routers/org_and_profile.py`, `app/app/lib/nd30-paper-helpers.ts`)

**Files:**
- Modify: `backend/services/nd30_engine.py`
- Modify: `backend/routers/drafting_v2.py`
- Modify: `backend/routers/org_and_profile.py`
- Modify: `app/app/lib/nd30-paper-helpers.ts`
- Modify: `backend/tests/test_clerical_delegation_and_extensions.py`
- Create: `app/tests/clerical-workflows-parity.test.ts`

**Interfaces:**
- Produces 7 statutory complaint template slugs in `ND30_DOC_TYPE_CATALOG` & `ND30_SLUG_MAP` (Backend) & `ND30_CLIENT_CATALOG` (Frontend) under category `"Giải quyết khiếu nại (NĐ 124/2020)"`:
  - `kn-tb-thu-ly`: `"Thông báo thụ lý giải quyết khiếu nại (Mẫu 03)"`
  - `kn-tb-khong-thu-ly`: `"Thông báo không thụ lý giải quyết khiếu nại (Mẫu 04)"`
  - `kn-qd-xac-minh`: `"Quyết định xác minh nội dung khiếu nại (Mẫu 05)"`
  - `kn-bb-lam-viec`: `"Biên bản làm việc xác minh khiếu nại (Mẫu 06)"`
  - `kn-bc-xac-minh`: `"Báo cáo kết quả xác minh nội dung khiếu nại (Mẫu 13)"`
  - `kn-bb-doi-thoai`: `"Biên bản đối thoại giải quyết khiếu nại (Mẫu 14)"`
  - `kn-qd-giai-quyet-lan-dau`: `"Quyết định giải quyết khiếu nại lần đầu (Mẫu 15)"`
- Produces SSE endpoint in `backend/routers/org_and_profile.py`:
  - `GET /api/me/notifications/stream?once=false` -> `StreamingResponse` (`text/event-stream`) emitting `event: ready\ndata: {"unread_count": N}\n\n` and `event: notification\ndata: {...}\n\n` on new rows (supporting `once=true` deterministic single-frame mode for fast unit testing without hanging connections).

- [ ] **Step 1: Write failing Backend & Frontend tests for all 7 complaint templates (`score >= 90` + `.docx` export) and `GET /api/me/notifications/stream`**

1. Extend `backend/tests/test_clerical_delegation_and_extensions.py`: iterate over all 7 `kn-*` slugs via `POST /api/soan-thao/drafts`, asserting `201`, mandatory Nghị định `124/2020/NĐ-CP` statutory citations/sections, `audit["score"] >= 90`, and valid `.docx` export; test `GET /api/me/notifications/stream?once=true` returns `text/event-stream` containing `event: ready` and `unread_count` (`401` when unauthenticated).
2. Create `app/tests/clerical-workflows-parity.test.ts` verifying all 7 `kn-*` slugs exist in `ND30_CLIENT_CATALOG` and synchronize 1:1 with Backend catalog slugs.

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/python -m unittest backend/tests/test_clerical_delegation_and_extensions.py -v && cd app && node --import tsx --test tests/clerical-workflows-parity.test.ts`  
Expected: FAIL (`400` unknown template slug `kn-tb-thu-ly` and `404` on `/api/me/notifications/stream`).

- [ ] **Step 3: Implement the 7 Nghị định `124/2020/NĐ-CP` templates in `nd30_engine.py`, `drafting_v2.py`, and `nd30-paper-helpers.ts`, plus `GET /api/me/notifications/stream` in `org_and_profile.py`**

Ensure `kn-bb-lam-viec` and `kn-bb-doi-thoai` follow the two-column minutes (`Biên bản`) signature validation rule in `audit_nd30_draft`, and `kn-qd-giai-quyet-lan-dau` includes statutory `Điều 1`..`Điều 3` + right to second complaint / administrative lawsuit notice per Nghị định `124/2020/NĐ-CP`.

- [ ] **Step 4: Run Backend & Frontend tests + typecheck to verify they pass**

Run: `.venv/bin/python -m unittest backend/tests/test_clerical_delegation_and_extensions.py backend/tests/test_domain_workflows_hardening.py -v && cd app && node --import tsx --test tests/clerical-workflows-parity.test.ts && npm run typecheck`  
Expected: PASS.

- [ ] **Step 5: Commit Task 3**

```bash
git add backend/services/nd30_engine.py backend/routers/drafting_v2.py backend/routers/org_and_profile.py app/app/lib/nd30-paper-helpers.ts backend/tests/test_clerical_delegation_and_extensions.py app/tests/clerical-workflows-parity.test.ts
git commit -m "feat(nd124,sse): add 7 statutory complaint-resolution templates and SSE notification stream"
```

---

### Task 4: Frontend UI Wiring for Delegation, Extensions, Outgoing `AI Tóm tắt chờ ký`, Comments/History & SSE Notification Bell

**Files:**
- Create: `app/app/components/workspace/document-comments-history.tsx`
- Modify: `app/app/lib/api.ts`
- Modify: `app/app/routes/vb-cong-viec.tsx`
- Modify: `app/app/routes/vb-den-detail.tsx`
- Modify: `app/app/routes/vb-di-detail.tsx`
- Modify: `app/app/routes/vb-soan-thao-hub.tsx`
- Modify: `app/app/components/layout/workspace-shell.tsx`
- Modify: `app/tests/clerical-workflows-parity.test.ts`

**Interfaces:**
- Consumes: Tasks 1–3 Backend APIs.
- Produces:
  - `DocumentCommentsAndHistory` (`app/app/components/workspace/document-comments-history.tsx`): `{ docKind: "den" | "di"; docId: number; currentUserEmail: string }` rendering accessible `Bình luận` (create/edit/delete) and `Lịch sử xử lý` timeline tabs.
  - Updated `vb-cong-viec.tsx` & `vb-den-detail.tsx`: `Giao tiếp trong phòng` form with AI specialist suggestion hint (`· đúng lĩnh vực · N việc đang mở`) & `Hạn nội bộ` validation, `Xin gia hạn` form + `Đồng ý` / `Từ chối` extension banner, `Trả lại` dialog, and `Yêu cầu làm lại` dialog.
  - Updated `vb-di-detail.tsx`: `AI Tóm tắt chờ ký` collapsible executive brief card, `Lãnh đạo duyệt` / `Trả lại` / `Lưu trữ` / `Thu hồi` action buttons, and `DocumentCommentsAndHistory`.
  - Updated `vb-soan-thao-hub.tsx`: category filter pills (`Tất cả`, `Hành chính NĐ 30/2020`, `Giải quyết khiếu nại NĐ 124/2020`) surfacing all 22 templates cleanly.
  - Updated `workspace-shell.tsx`: `EventSource` connection to `/api/me/notifications/stream` with exponential backoff fallback and non-blocking toast banner on newly arrived unread notifications.

- [ ] **Step 1: Write failing Frontend source & helper tests for workflow grouping, internal-deadline client guard, and WIG/WCAG compliance**

Extend `app/tests/clerical-workflows-parity.test.ts` asserting:
1. `validateInternalDueDate(internalDue, parentDue)` rejects `internalDue > parentDue` with `"Hạn nội bộ không được muộn hơn hạn được giao."` and accepts `internalDue <= parentDue`.
2. `vb-den-detail.tsx` and `vb-di-detail.tsx` both mount `DocumentCommentsAndHistory`, `vb-di-detail.tsx` renders `"AI Tóm tắt chờ ký"`, `vb-cong-viec.tsx` renders `"Xin gia hạn"` and `"Yêu cầu làm lại"`, and all modified `.tsx` files contain zero `transition-all` and zero ASCII `...` in UI literals.

- [ ] **Step 2: Run Frontend test to verify it fails**

Run: `cd app && node --import tsx --test tests/clerical-workflows-parity.test.ts`  
Expected: FAIL (`validateInternalDueDate` missing and `DocumentCommentsAndHistory` not mounted).

- [ ] **Step 3: Implement `DocumentCommentsAndHistory` and wire all UI workflows across `vb-cong-viec.tsx`, `vb-den-detail.tsx`, `vb-di-detail.tsx`, `vb-soan-thao-hub.tsx`, and `workspace-shell.tsx`**

Guard `EventSource` behind `typeof window !== "undefined" && "EventSource" in window` so SSR rendering in React Router v8.5 never touches browser-only globals.

- [ ] **Step 4: Run full Backend & Frontend test suites, TypeScript check, and Production Build**

Run: `.venv/bin/python -m unittest discover -s backend/tests -v && cd app && npm test && npm run typecheck && npm run build`  
Expected: 100% PASS across all Backend and Frontend tests, `0` TypeScript errors, clean SSR + client build.

- [ ] **Step 5: Commit Task 4**

```bash
git add app/app/lib/api.ts app/app/components/workspace/document-comments-history.tsx app/app/routes/vb-cong-viec.tsx app/app/routes/vb-den-detail.tsx app/app/routes/vb-di-detail.tsx app/app/routes/vb-soan-thao-hub.tsx app/app/components/layout/workspace-shell.tsx app/tests/clerical-workflows-parity.test.ts
git commit -m "feat(ui): wire department delegation, extensions, outgoing AI summary, comments/history, ND124 templates, and SSE bell"
```
