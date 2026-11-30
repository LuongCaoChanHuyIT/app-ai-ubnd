# AI Workspace 3-Pane Parity (`/ai/hoi-dap`) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Upgrade `/ai/hoi-dap` to full functional, business-logic, and UI parity with `phuongchoquan.ivier.vn` — delivering 11 role-adaptive dynamic work cards across 5 administrative personas, confidential `MẬT` attachment quarantine (`HELD`) with explicit confirmation, SSE streaming with mid-run cancellation, `cach-tinh` calculation blocks, 6-tag structured feedback dialogs, 5-bucket conversation history with Markdown export, and adaptive right-hand `ArtifactPanel` (A4 `794px`) and `WorkContextPanel` (`Bảng việc`) drawers.

**Architecture:** Extend SQLite conversation tables idempotently via `_ensure_column` (`conversation_files.hold_status` & `char_count`, `conversation_messages.reasoning_text`, `reasoning_ms`, `artifacts_json`, `work_refs_json`, `message_feedback.tags_json`) plus a dedicated `chat_artifacts` table, add SSE streaming (`/messages/stream` + `/run/cancel`) alongside the existing JSON `POST /messages` endpoint for backward compatibility, and refactor `app/app/routes/ai-hoi-dap.tsx` into a clean 3-pane workspace with modular right-hand panels.

**Tech Stack:** Python 3.12+, FastAPI (`StreamingResponse`), SQLite (WAL), React 19.3, React Router v8.5 SSR, Tailwind CSS v4, TypeScript.

**Spec:** `docs/superpowers/specs/2026-11-30-phuongchoquan-full-analysis-and-parity-design.md`

## Global Constraints

- Preserve 100% backward compatibility with all existing Backend (`unittest`) and Frontend (`node:test` + `tsc`) test suites; existing synchronous `POST /api/ai/conversations/{conv_id}/messages` must remain functional alongside SSE `/messages/stream`.
- Enforce mandatory dual legal disclaimers verbatim on `/ai/hoi-dap`: `"Trợ lý AI dùng cho mục đích tham khảo. Vui lòng kiểm tra với văn bản gốc trước khi sử dụng."` on the welcome screen and `"Trợ lý AI có thể mắc lỗi. Vui lòng kiểm tra thông tin quan trọng trước khi sử dụng."` below the composer (`"Trợ lý AI có thể mắc lỗi — kiểm tra thông tin quan trọng."` on `< 640px`).
- Quarantine any uploaded conversation file detected as `MẬT` / `TỐI MẬT` (`hold_status = 'held'`) so its `extracted_text` and `tables` are **never** injected into LLM or deterministic synthesis prompts until the actor explicitly calls `POST /api/ai/conversations/{conv_id}/files/{file_id}/approve-held` (logged in `audit_logs`).
- Enforce bounded upload reading (`read_upload_bounded`), max `20` files per conversation, zero `transition-all`, zero ASCII `...` in UI literals (use `…`), explicit `type="button"` / `type="submit"`, `aria-label` on all icon-only buttons, and `tabular-nums` on badges and counters.

## Review Focus

- **Quarantined `MẬT` file leaked into AI prompt before approval:** Uploading a file stamped `MẬT` (`security_level="mat"` or header `"MẬT"` in first 600 chars) and immediately sending `"Tóm tắt tài liệu đính kèm"` must **not** expose any text or numbers from the held file until `approve-held` is called. (Tested in Task 2)
- **Cross-conversation or cross-actor `ArtifactPanel` / `approve-held` IDOR:** Calling `GET/PATCH /api/ai/artifacts/{artifact_id}` or `POST /approve-held` from another officer's account or another agency (`DU` vs `UBND`) must return HTTP `404` / `403`. (Tested in Tasks 2 & 4)
- **Unclosed ```` ```cach-tinh ```` fence mid-stream swallowing the rest of the answer:** While streaming an unfinished ```` ```cach-tinh ```` block (`isStreaming = true`), `splitCalcNotes` must keep already-streamed body text intact and surface the partial calculation note without crashing or blanking the message. (Tested in Task 3)
- **Dynamic work-card promotion leaking `cho_giao_tiep` to non-department-head roles:** A `specialist` (`staff`) or `clerk` must never be promoted `cho_giao_tiep` (*Việc chờ phân công*), while a `clerk` with `duyet_gia_han > 0` or `leader` with `can_han > 0` must have that non-zero card replace the last `count === 0` card slot. (Tested in Task 1)
- **Simultaneous `ArtifactPanel` and `WorkContextPanel` overflowing `1280px` desktop viewport:** Opening `ArtifactPanel` must automatically collapse `WorkContextPanel` (and vice versa) while preserving the pinned `Đang nói về:` context chip above the composer. (Tested in Task 5)

---

## File Structure

- Modify: `backend/db.py` — Add `_ensure_column` migrations on `conversation_files` (`hold_status`, `char_count`), `conversation_messages` (`reasoning_text`, `reasoning_ms`, `artifacts_json`, `work_refs_json`), `message_feedback` (`tags_json`), and create `chat_artifacts` table in `SCHEMA_SQL`.
- Modify: `backend/schemas.py` — Add `work_context` on `ConversationMessageSendRequest`, `tags: list[str] = []` on `MessageFeedbackRequest`, and `ChatArtifactPatchRequest`.
- Modify: `backend/services/tool_trace.py` — Add `resolve_work_card_role_profile`, `compute_actor_work_card_buckets`, and `select_dynamic_work_cards` covering all 11 cards & 5 role profiles.
- Modify: `backend/routers/ai_conversations.py` — Wire 5-role dynamic `/live-task-cards`, `MẬT` quarantine detection + `/approve-held` endpoint, `/messages/stream` SSE + `/run/cancel`, `chat_artifacts` CRUD + `.docx` download, and `work_refs` emission.
- Modify: `app/app/lib/ai-workspace-helpers.ts` — Update types (`AiFileEntry`, `AiMessageEntry`, `LiveTaskCard`, `ChatArtifactItem`, `WorkRefItem`), 5-bucket `groupConversationsByTime`, `splitCalcNotes`, and `exportConversationMarkdown`.
- Create: `app/app/components/ai/message-comment-dialog.tsx` — Accessible `MessageCommentDialog` with `QA_COMMENT_TAGS`, `DRAFT_COMMENT_TAGS`, and `FeedbackSummaryBanner`.
- Create: `app/app/components/ai/chat-artifact-panel.tsx` — Right-hand `794px` scaled A4 preview/editor pane with `Sửa`, `Lưu`, `Tải DOCX`, and full-screen toggle.
- Create: `app/app/components/ai/work-context-panel.tsx` — Right-hand `Bảng việc` drawer + `ActiveWorkContextBar` (`Đang nói về:`).
- Modify: `app/app/routes/ai-hoi-dap.tsx` — Integrate 3-pane layout, inline sidebar rename, sub-header Markdown export, `HELD` attachment confirmation dialog, clipboard file paste, SSE streaming + stop button, `MessageCommentDialog`, `ChatArtifactPanel`, and `WorkContextPanel`.
- Create: `backend/tests/test_ai_3pane_parity.py` & `app/tests/ai-3pane-parity.test.ts`.

---

### Task 1: Role-Adaptive 11 Work Cards & Dynamic Slot Promotion (`backend/services/tool_trace.py`, `backend/routers/ai_conversations.py`)

**Files:**
- Modify: `backend/services/tool_trace.py`
- Modify: `backend/routers/ai_conversations.py:115-155`
- Create: `backend/tests/test_ai_3pane_parity.py`

**Interfaces:**
- Produces in `backend/services/tool_trace.py`:
  - `WORK_CARD_CATALOG: dict[str, dict[str, str]]` — 11 keys (`cho_trinh`, `cho_giao`, `duyet_ket_qua`, `duyet_gia_han`, `cho_giao_tiep`, `chua_bat_dau`, `dang_xu_ly`, `can_han`, `da_nop_cho_duyet`, `tinh_hinh`, `vb_den_gan_day`) with exact Vietnamese `title`, `description`, `prompt`, `href`.
  - `ROLE_DEFAULT_CARD_KEYS: dict[str, list[str]]` — `leader`, `office`, `department`, `clerk`, `staff`.
  - `resolve_work_card_role_profile(actor: ActorContext) -> str` — maps `agency_leader` + `VP` clerk capability -> `"office"`, `agency_leader` / `ward_admin` / `super_admin` -> `"leader"`, `dept_head` -> `"department"`, `clerk` -> `"clerk"`, `specialist` -> `"staff"`.
  - `compute_actor_work_card_buckets(conn: Any, actor: ActorContext) -> dict[str, dict[str, Any]]` — queries `incoming_documents` and `tasks` scoped to `actor` and returns `{key: {"count": int, "urgent": bool, "items": list[dict[str, Any]]}}`.
  - `select_dynamic_work_cards(role_profile: str, buckets: dict[str, dict[str, Any]]) -> list[dict[str, Any]]` — returns 4 card dicts `{key, title, description, prompt, href, count, urgent}`, promoting non-default priority keys with `count > 0` into trailing `count == 0` slots (`cho_giao_tiep` eligible only when `role_profile == "department"`).
- Produces on `GET /api/ai/live-task-cards`: `{"role_profile": str, "cards": list[dict[str, Any]]}`.

- [ ] **Step 1: Write failing Backend tests for 5 role profiles, dynamic promotion, and `urgent` overdue flag**

Create `backend/tests/test_ai_3pane_parity.py` with `TestDynamicWorkCards`:
1. `test_specialist_gets_staff_default_four_cards_and_urgent_overdue_flag`: specialist `canbo.vp@ubnd.vn` receives `["chua_bat_dau", "dang_xu_ly", "can_han", "da_nop_cho_duyet"]` with exact titles `"Việc mới được giao"`, `"Đang xử lý"`, `"Quá hạn, sắp đến hạn"`, `"Đã nộp, chờ duyệt"`; inserting an overdue task (`due_date < today`) sets `urgent is True` on `"can_han"`.
2. `test_clerk_and_leader_receive_distinct_role_cards`: `clerk` receives `["cho_trinh", "chua_bat_dau", "can_han", "vb_den_gan_day"]`; `agency_leader` receives `["cho_giao", "duyet_ket_qua", "duyet_gia_han", "tinh_hinh"]`.
3. `test_dynamic_promotion_replaces_zero_slot_without_leaking_dept_only_card`: `select_dynamic_work_cards("staff", ...)` with `cho_giao=2` and `cho_giao_tiep=3` promotes `"cho_giao"` into the last `count == 0` slot and never promotes `"cho_giao_tiep"` for `"staff"`.

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m unittest backend/tests/test_ai_3pane_parity.py -v`  
Expected: FAIL with `ImportError: cannot import name 'select_dynamic_work_cards' from 'backend.services.tool_trace'`.

- [ ] **Step 3: Implement `WORK_CARD_CATALOG`, `resolve_work_card_role_profile`, `compute_actor_work_card_buckets`, and `select_dynamic_work_cards` in `backend/services/tool_trace.py` and wire `GET /api/ai/live-task-cards` in `backend/routers/ai_conversations.py`**

Preserve `compute_actor_task_buckets` intact so existing callers and tests remain untouched; have `get_live_task_cards` call `compute_actor_work_card_buckets` + `select_dynamic_work_cards`.

- [ ] **Step 4: Run Task 1 and existing AI tests to verify they pass**

Run: `.venv/bin/python -m unittest backend/tests/test_ai_3pane_parity.py backend/tests/test_ai_and_authoring.py -v`  
Expected: PASS (`0` failures).

- [ ] **Step 5: Commit Task 1**

```bash
git add backend/services/tool_trace.py backend/routers/ai_conversations.py backend/tests/test_ai_3pane_parity.py
git commit -m "feat(ai): implement 11 role-adaptive work cards with dynamic slot promotion"
```

---

### Task 2: Confidential `MẬT` Attachment Quarantine (`HELD`) & OCR / Length Warnings (`backend/db.py`, `backend/routers/ai_conversations.py`)

**Files:**
- Modify: `backend/db.py`
- Modify: `backend/routers/ai_conversations.py`
- Modify: `backend/tests/test_ai_3pane_parity.py`

**Interfaces:**
- Produces in `backend/routers/ai_conversations.py`:
  - `HELD_ATTACHMENT_NOTICE = "Tệp có dấu MẬT — đang cách ly, AI chưa dùng tệp này"`
  - `detect_confidential_marker(filename: str, extracted_text: str, explicit_security_level: str = "thuong") -> bool`
  - `compute_file_attention_warning(char_count: int, hold_status: str) -> dict[str, str] | None` — returns `{"short": "không trích được chữ", "full": "Không trích được chữ từ tệp này (có thể là bản scan mờ hoặc tệp chỉ có hình) — AI không đọc được nội dung."}` when `char_count <= 0` and `{"short": "dài, AI chỉ đọc ~60 trang đầu", "full": ...}` when `char_count > 150_000`.
  - `_serialize_conv_file` includes `"hold_status": "held" | "ready"`, `"char_count": int`, `"attention_warning": dict[str, str] | None`.
  - `POST /api/ai/conversations/{conv_id}/files/{file_id}/approve-held` -> sets `hold_status = "ready"` (both SQLite and `ephem_` conversations), logs `APPROVE_HELD_FILE` to `audit_logs`, returns `{"file": dict, "files": list[dict]}`.
  - `send_conversation_message` (and Task 3's stream endpoint) filters `attached_files` to `[f for f in files_full if f.get("hold_status", "ready") != "held"]`.

- [ ] **Step 1: Write failing tests for `MẬT` quarantine isolation, `/approve-held` unlock, cross-user `404`, and `char_count` warnings**

Extend `backend/tests/test_ai_3pane_parity.py` with `TestConfidentialFileQuarantine`:
1. `test_mat_stamped_upload_is_quarantined_and_excluded_from_ai_until_approved`: upload `bao_cao_mat.txt` containing `"UBND PHƯỜNG\nMẬT\nSố liệu mật: 987654"` -> response file has `hold_status == "held"`; calling `POST /messages` asking `"Số liệu trong tệp đính kèm là bao nhiêu?"` does **not** contain `"987654"` in assistant reply; calling `POST /files/{file_id}/approve-held` flips `hold_status == "ready"`, writes an `APPROVE_HELD_FILE` audit log, and a subsequent `POST /messages` includes `"987654"`.
2. `test_cross_actor_cannot_approve_or_delete_other_officer_held_file`: second officer calling `POST /approve-held` on first officer's conversation receives `404`.
3. `test_zero_char_and_over_150k_char_attention_warnings`: `compute_file_attention_warning(0, "ready")["short"] == "không trích được chữ"` and `compute_file_attention_warning(160_000, "ready")["short"] == "dài, AI chỉ đọc ~60 trang đầu"`.

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m unittest backend/tests/test_ai_3pane_parity.py -v`  
Expected: FAIL (`KeyError: 'hold_status'` / `404` on `/approve-held`).

- [ ] **Step 3: Add `hold_status` & `char_count` columns in `backend/db.py` and implement quarantine detection, prompt filtering, and `/approve-held` in `backend/routers/ai_conversations.py`**

Detect confidential markers when `explicit_security_level in {"mat", "toi_mat"}`, filename contains standalone token `mat` / ` mật ` / `[mật]` / `tối mật` (`re.search(r"(?i)(?:^|[\s_\-\[\(])(tối\s*mật|tuyệt\s*mật|độ\s*mật|mật)(?:$|[\s_\-\]\).])", ...)`), or the first 600 chars of `extracted_text` contain an uppercase classification stamp line `MẬT` / `TỐI MẬT` / `TUYỆT MẬT`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/bin/python -m unittest backend/tests/test_ai_3pane_parity.py backend/tests/test_adversarial_security_and_unicode.py -v`  
Expected: PASS.

- [ ] **Step 5: Commit Task 2**

```bash
git add backend/db.py backend/routers/ai_conversations.py backend/tests/test_ai_3pane_parity.py
git commit -m "feat(security): quarantine MAT conversation attachments until explicit officer approval"
```

---

### Task 3: SSE Streaming + Cancel Run, Structured 6-Tag Feedback, `cach-tinh` Parser & 5-Bucket History (`backend/routers/ai_conversations.py`, `app/app/lib/ai-workspace-helpers.ts`, `app/app/components/ai/message-comment-dialog.tsx`)

**Files:**
- Modify: `backend/db.py`
- Modify: `backend/schemas.py`
- Modify: `backend/routers/ai_conversations.py`
- Modify: `app/app/lib/ai-workspace-helpers.ts`
- Create: `app/app/components/ai/message-comment-dialog.tsx`
- Modify: `backend/tests/test_ai_3pane_parity.py`
- Create: `app/tests/ai-3pane-parity.test.ts`

**Interfaces:**
- Backend endpoints & schemas:
  - `MessageFeedbackRequest`: `rating: Literal["helpful", "unhelpful"]`, `tags: list[str] = []`, `comment: str = ""` -> stores `tags_json` on `message_feedback` and returns `{"ok": True, "feedback": list[dict]}`.
  - `POST /api/ai/conversations/{conv_id}/messages/stream` (`ConversationMessageSendRequest`) -> `StreamingResponse` (`media_type="text/event-stream"`) emitting SSE frames (`event: run_started`, `event: reasoning`, `event: code_step`, `event: delta`, `event: artifact`, `event: work_refs`, `event: done`), tracking active `run_id` in `_ACTIVE_RUNS` so `POST /api/ai/conversations/{conv_id}/run/cancel` sets cancel flag, halts remaining chunks, and saves partial text or `"*Phản hồi bị gián đoạn.*"`.
- Frontend helpers in `app/app/lib/ai-workspace-helpers.ts`:
  - `splitCalcNotes(markdown: string, isStreaming?: boolean): { body: string; notes: Array<{ title: string | null; text: string }> }`
  - `groupConversationsByTime<T extends { created_at?: string; updated_at: string; public_id: string; title: string }>(items: T[], now?: Date): Array<{ label: string; items: T[] }>` producing exact labels `"Hôm nay"`, `"Hôm qua"`, `"7 ngày qua"`, `"30 ngày qua"`, `"Cũ hơn"`.
  - `exportConversationMarkdown(title: string, messages: AiMessageEntry[], exportedAt?: Date): string`
- Component in `app/app/components/ai/message-comment-dialog.tsx`:
  - Exports `QA_COMMENT_TAGS`, `DRAFT_COMMENT_TAGS`, `MessageCommentDialog`, and `FeedbackSummaryBanner` (`"Cán bộ đánh giá: Hữu ích | Chưa tốt — ..."`).

- [ ] **Step 1: Write failing Backend & Frontend unit tests for SSE streaming, run cancellation, 6-tag feedback persistence, `splitCalcNotes` (including unclosed stream fence), 5-bucket grouping, and `.md` export**

1. In `backend/tests/test_ai_3pane_parity.py` (`TestStreamingAndTaggedFeedback`): assert `POST /api/ai/conversations/{cid}/messages/stream` yields `event: reasoning`, `event: delta`, and `event: done` with persisted assistant message; assert `POST /api/ai/messages/{msg_id}/feedback` with `tags=["Số liệu sai", "Trích dẫn/nguồn chưa đúng"]` persists and returns `tags` on `GET /conversations/{cid}`; assert cancelling an active run ID persists `"*Phản hồi bị gián đoạn.*"` when cancelled before deltas complete.
2. Create `app/tests/ai-3pane-parity.test.ts` testing:
   - `splitCalcNotes` extracts multiple ```` ```cach-tinh ```` blocks cleanly and preserves partial body + partial note when `isStreaming=true` on an unclosed fence.
   - `groupConversationsByTime` buckets timestamps at `-2h`, `-30h`, `-4d`, `-15d`, `-45d` into `"Hôm nay"`, `"Hôm qua"`, `"7 ngày qua"`, `"30 ngày qua"`, `"Cũ hơn"`.
   - `exportConversationMarkdown` formats `# <title>`, `**Bạn**`, and `**Trợ lý AI**` sections cleanly.

- [ ] **Step 2: Run Backend & Frontend tests to verify they fail**

Run: `.venv/bin/python -m unittest backend/tests/test_ai_3pane_parity.py -v && cd app && node --import tsx --test tests/ai-3pane-parity.test.ts`  
Expected: FAIL (`404` on `/messages/stream` and missing exports `splitCalcNotes` / `exportConversationMarkdown`).

- [ ] **Step 3: Implement SSE `/messages/stream` + `/run/cancel` + `tags_json` feedback in Backend, and `splitCalcNotes`, 5-bucket `groupConversationsByTime`, `exportConversationMarkdown`, and `MessageCommentDialog` in Frontend**

Ensure SSE headers include `Cache-Control: no-cache` and `X-Accel-Buffering: no`.

- [ ] **Step 4: Run Backend & Frontend tests + typecheck to verify they pass**

Run: `.venv/bin/python -m unittest backend/tests/test_ai_3pane_parity.py -v && cd app && node --import tsx --test tests/ai-3pane-parity.test.ts && npm run typecheck`  
Expected: PASS (`0` errors).

- [ ] **Step 5: Commit Task 3**

```bash
git add backend/db.py backend/schemas.py backend/routers/ai_conversations.py app/app/lib/ai-workspace-helpers.ts app/app/components/ai/message-comment-dialog.tsx backend/tests/test_ai_3pane_parity.py app/tests/ai-3pane-parity.test.ts
git commit -m "feat(ai): add SSE chat streaming with cancel, 6-tag feedback dialog, cach-tinh parser, and 5-bucket history"
```

---

### Task 4: Chat Document `ArtifactPanel` (`chat_artifacts` CRUD, `.docx` Export & `794px` A4 Component)

**Files:**
- Modify: `backend/db.py`
- Modify: `backend/schemas.py`
- Modify: `backend/routers/ai_conversations.py`
- Create: `app/app/components/ai/chat-artifact-panel.tsx`
- Modify: `backend/tests/test_ai_3pane_parity.py`
- Modify: `app/tests/ai-3pane-parity.test.ts`

**Interfaces:**
- Produces SQLite table `chat_artifacts` and Backend endpoints in `backend/routers/ai_conversations.py`:
  - `render_official_artifact_html(content: str, doc_type: str, agency_id: str = "UBND") -> str` — HTML-escaped, sanitized A4 layout markup (`class="official-document"`) for `794px` preview.
  - Auto-creates a `chat_artifacts` row when `synthesize_hybrid_conversation_turn` runs in `soan_thao` mode or prompt matches drafting verbs (`soạn công văn`, `dự thảo tờ trình`, `lập báo cáo`, `soạn thông báo`, `soạn quyết định`, `soạn giấy mời`), attaching `artifacts: [ChatArtifactMeta]` to the assistant message.
  - `GET /api/ai/artifacts/{artifact_id}` -> `{"artifact": ChatArtifactDetail}` (enforces `owner_email == actor.email` and `agency_id == actor.agency_id`, else `404`).
  - `PATCH /api/ai/artifacts/{artifact_id}` (`ChatArtifactPatchRequest`: `title: str | None = None`, `content: str`) -> increments `version_no`, updates `html_preview`, returns `{"artifact": ChatArtifactDetail}`.
  - `GET /api/ai/artifacts/{artifact_id}/docx` -> returns `application/vnd.openxmlformats-officedocument.wordprocessingml.document` bytes built via `export_nd30_docx_bytes`.
- Produces Frontend component `ChatArtifactPanel` (`app/app/components/ai/chat-artifact-panel.tsx`):
  - Props: `{ artifact: ChatArtifactDetail; isStreaming?: boolean; expanded: boolean; onExpandedChange: (next: boolean) => void; onSaved: (updated: ChatArtifactDetail) => void; onClose: () => void }`.

- [ ] **Step 1: Write failing tests for `chat_artifacts` auto-emission, edit/version increment, `.docx` binary download, and cross-user `404` isolation**

Extend `backend/tests/test_ai_3pane_parity.py` with `TestChatArtifacts`:
1. Sending `"Soạn công văn đôn đốc vệ sinh môi trường khu phố 3"` in `/api/ai/conversations/{cid}/messages` emits `messages[-1]["artifacts"][0]["artifact_id"]` with `version_no == 1` and non-empty `html_preview`.
2. `PATCH /api/ai/artifacts/{artifact_id}` updates `content`, increments `version_no == 2`, and `GET /api/ai/artifacts/{artifact_id}/docx` returns valid PK zip `.docx` bytes (`resp.content[:2] == b"PK"`).
3. Another user calling `GET /api/ai/artifacts/{artifact_id}` receives `404`.

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m unittest backend/tests/test_ai_3pane_parity.py -v`  
Expected: FAIL (`KeyError: 'artifacts'` / `404` on `/api/ai/artifacts/...`).

- [ ] **Step 3: Create `chat_artifacts` table in `backend/db.py`, implement artifact generation, CRUD & DOCX export in `backend/routers/ai_conversations.py`, and build `ChatArtifactPanel` in `app/app/components/ai/chat-artifact-panel.tsx`**

Escape all raw text inside `render_official_artifact_html` via `html.escape` before wrapping paragraphs/headers so user-edited text can never inject `<script>` tags. Use `ResizeObserver` in `ChatArtifactPanel` to compute `scale = Math.max(0.25, Math.min(1, (containerWidth - 32) / 794))`.

- [ ] **Step 4: Run Backend tests & Frontend typecheck to verify they pass**

Run: `.venv/bin/python -m unittest backend/tests/test_ai_3pane_parity.py -v && cd app && npm run typecheck`  
Expected: PASS.

- [ ] **Step 5: Commit Task 4**

```bash
git add backend/db.py backend/schemas.py backend/routers/ai_conversations.py app/app/lib/ai-workspace-helpers.ts app/app/components/ai/chat-artifact-panel.tsx backend/tests/test_ai_3pane_parity.py
git commit -m "feat(ai): add inline A4 794px ChatArtifactPanel with editing and DOCX export"
```

---

### Task 5: Inline `WorkContextPanel` (`Bảng việc` + `Đang nói về:` Bar) & Full 3-Pane Integration in `ai-hoi-dap.tsx`

**Files:**
- Modify: `backend/schemas.py`
- Modify: `backend/routers/ai_conversations.py`
- Create: `app/app/components/ai/work-context-panel.tsx`
- Modify: `app/app/routes/ai-hoi-dap.tsx`
- Modify: `backend/tests/test_ai_3pane_parity.py`
- Modify: `app/tests/ai-3pane-parity.test.ts`

**Interfaces:**
- Consumes: Tasks 1–4 endpoints, `ChatArtifactPanel`, `MessageCommentDialog`, `splitCalcNotes`, `groupConversationsByTime`, `exportConversationMarkdown`.
- Produces:
  - `work_refs: list[WorkRefItem]` attached to assistant messages whenever task/incoming-document queries run in `ai_conversations.py`, plus `work_context: dict[str, Any] | None = None` on `ConversationMessageSendRequest` injecting the pinned task/incoming document details into synthesis context.
  - `ActiveWorkContextBar` & `WorkContextPanel` in `app/app/components/ai/work-context-panel.tsx`: displays `Đang nói về: [code — title]`, button `Bảng việc`, `Bỏ việc đang nói về`, and right-pane sections `Việc của tôi` (`Bắt đầu`, `Nộp kết quả`, `Duyệt kết quả`), `Văn bản trả lời`, `Các việc của văn bản`.
  - `resolveRightPaneMode(openArtifact: boolean, openWork: boolean, nextTrigger: "artifact" | "work" | "close"): { artifactOpen: boolean; workOpen: boolean }` helper guaranteeing mutual exclusion between the two right-hand panels while keeping `activeWork` pinned in `ActiveWorkContextBar`.

- [ ] **Step 1: Write failing tests for `work_refs` emission, `work_context` prompt scoping, and 3-pane mutual exclusion + UI invariants**

1. Extend `backend/tests/test_ai_3pane_parity.py`: sending `"Liệt kê các việc được giao cho tôi mà tôi chưa bắt đầu xử lý."` returns non-empty `messages[-1]["work_refs"]` when open tasks exist; sending a follow-up with `work_context={"task_id": tid, "code": ..., "title": ...}` grounds the assistant reply on that specific task.
2. Extend `app/tests/ai-3pane-parity.test.ts`: test `resolveRightPaneMode` mutual exclusion (`artifact` closes `work` without clearing `activeWork`; `work` closes `artifact`), and verify `app/app/routes/ai-hoi-dap.tsx` + new AI components contain zero `transition-all`, zero ASCII `...` in UI literals, and include `"Đang nói về:"`, `"Tải Markdown"`, `"Dừng tạo phản hồi"`, and `"Sử dụng tệp có dấu MẬT?"`.

- [ ] **Step 2: Run Backend & Frontend tests to verify they fail**

Run: `.venv/bin/python -m unittest backend/tests/test_ai_3pane_parity.py -v && cd app && node --import tsx --test tests/ai-3pane-parity.test.ts`  
Expected: FAIL (`work_refs` missing / `resolveRightPaneMode` not defined).

- [ ] **Step 3: Implement `work_refs` + `work_context` in `ai_conversations.py`, build `WorkContextPanel` (`work-context-panel.tsx`), and wire full 3-pane UX in `app/app/routes/ai-hoi-dap.tsx`**

Wire inline conversation rename in `ChatSidebar`, sub-header `Tùy chọn` (`Tải Markdown`, `Đổi tên cuộc trò chuyện`, `Xóa cuộc trò chuyện`) + `Mở bản thảo` button, `AlertDialog` confirmation for `HELD` confidential files (`Vẫn sử dụng` / `Bỏ tệp`), `onPaste` clipboard attachment upload, `Dừng tạo phản hồi` button during SSE stream, `Quá trình suy luận` collapsible box, `cach-tinh` calculation callouts, `MessageCommentDialog`, `ChatArtifactPanel`, and `WorkContextPanel`.

- [ ] **Step 4: Run full Backend test suite, Frontend test suite, TypeScript check, and Production SSR Build**

Run: `.venv/bin/python -m unittest discover -s backend/tests -v && cd app && npm test && npm run typecheck && npm run build`  
Expected: 100% PASS across all Backend and Frontend tests, `0` TypeScript errors, clean SSR + client build.

- [ ] **Step 5: Commit Task 5**

```bash
git add backend/schemas.py backend/routers/ai_conversations.py app/app/lib/ai-workspace-helpers.ts app/app/components/ai/work-context-panel.tsx app/app/routes/ai-hoi-dap.tsx backend/tests/test_ai_3pane_parity.py app/tests/ai-3pane-parity.test.ts
git commit -m "feat(ui): complete 3-pane /ai/hoi-dap workspace with WorkContextPanel, streaming, and held-file guard"
```
