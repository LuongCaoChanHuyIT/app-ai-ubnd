# Digital Ward Workspace (Plan 1: Foundation, Light `#004B8F` App Shell & Organization/RBAC) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the additive multi-tenant SQLite schema, 6-role RBAC + Agency/Confidentiality ACL foundation, multi-sheet `.xlsx` & metadata parser, `#004B8F` Light Digital Government `WorkspaceShell` (with legacy URL redirects and App Launcher Grid), and the complete Organization/RBAC/Profile/Notifications vertical slice.

**Architecture:** Extend `backend/db.py` (`init_db`) idempotently so both the root ward database and every cloned ward tenant receive the new organization, conversation, notebook, document-workflow, and dashboard tables while preserving existing `VP/KT/VHXH/NNMT` departments and `owner`/`officer` auth compatibility. Upgrade `doc_parser.py` with stdlib zipfile XML `.xlsx` parsing (detecting hidden sheets and cumulative-row double-counting risks), replace the dark sidebar in `WorkspaceShell` with the `#004B8F` light collapsible workspace shell, mount existing working modules at their new canonical URLs, and ship full backend + frontend CRUD for `/admin/*`, `/trang-ca-nhan`, `/cai-dat`, and `/van-ban/thong-bao`.

**Tech Stack:** Python 3.12+, FastAPI, SQLite (WAL), React 19.3, React Router v8.5 SSR, Tailwind CSS v4, `shadcn/ui`, `lucide-react`, TypeScript.

**Spec:** `docs/superpowers/specs/2026-11-26-digital-ward-workspace-18-routes-design.md`

## Global Constraints

- Dual AI legal disclaimers must remain available in shared constants (`EMPTY_STATE_DISCLAIMER` and `COMPOSER_DISCLAIMER`) alongside `LEGAL_DISCLAIMER_TEXT`.
- Backend runs single-worker Uvicorn (`--workers 1`) with SQLite `PRAGMA journal_mode=WAL; PRAGMA foreign_keys=ON;`.
- Upload limit defaults to `25 MB/file` (`UBND_MAX_UPLOAD_MB` env-configurable up to `50 MB`), with a strict `50 MB` unpacked XML ceiling to block zip-bombs.
- Legacy 7-module URLs (`/kien-thuc-mo-rong`, `/soan-thao-kiem-tra`, `/nguon-van-ban`, `/xu-ly-tai-lieu`, `/dieu-hanh-cong-viec`, `/quan-tri-he-thong`) MUST return HTTP `302` redirects to their canonical new routes, preserving `?dept=` where applicable.
- Legacy `users_rbac.role = 'owner'` maps automatically to `rbac_role = 'super_admin'` and `role = 'officer'` maps to `rbac_role = 'specialist'` without invalidating existing HMAC auth cookies.
- Hard agency isolation (`agency_id` in `{'UBND', 'DU', 'UBMTTQ'}`) and confidentiality isolation (`security_level` in `{'thuong', 'mat', 'toi_mat'}`) MUST be enforced in reusable backend authorization helpers.
- Sidebar progressively enables only routes backed by live functionality at each plan milestone (zero 404 or "Coming Soon" screens), while preserving WCAG AA contrast (`#004B8F` on `#FFFFFF`), explicit `button type`, labeled inputs, typographic `…`, no `transition-all`, and no `autoFocus`.

## Review Focus

- **Zip-bomb or malformed `.xlsx` archive uploaded to `doc_parser.py`:** Unpacked `xl/sharedStrings.xml` or `xl/worksheets/sheet*.xml` exceeding `50 MB` must raise `FileTooLargeError` (HTTP `413`) before memory exhaustion, and corrupt zip archives must degrade gracefully without HTTP `500`. (Tested in Task 2)
- **Hidden Excel sheets (`state="hidden"` / `state="veryHidden"`) silently omitted or miscounted:** `.xlsx` parser must flag hidden sheets explicitly in `warnings` and `toc_segments` (`is_hidden_sheet: True`) so officers are alerted during TTHC/report audits. (Tested in Task 2)
- **Cross-agency privilege leak (`UBND` user reading `DU` Đảng ủy records or `mat`/`toi_mat` documents):** `assert_agency_and_security_access` must reject `403` whenever an actor from `UBND` queries a `DU` resource (unless cross-assigned or `ward_admin`/`super_admin`) or when an unassigned `specialist` accesses a `mat` record. (Tested in Task 1)
- **Legacy `owner`/`officer` accounts losing access after 6-role RBAC migration:** Existing seeded/test accounts created with `role='owner'` or `role='officer'` and no explicit `rbac_role` must resolve deterministic `rbac_role`, `agency_id='UBND'`, and full backward-compatible permissions. (Tested in Task 1)
- **Sidebar dead links or broken legacy bookmarks after route-tree replacement:** Every link rendered in `WorkspaceShell` at Plan 1 completion must resolve `200`, and all 6 legacy paths must return `302` to canonical targets. (Tested in Task 4 & Task 5)

---

## File Structure

- Modify: `backend/db.py` — Additive schema tables (`ward_profile`, `agencies`, `admin_fields`, `notifications`, `conversations`, `conversation_files`, `conversation_messages`, `message_feedback`, `ai_notebooks`, `notebook_sources`, `notebook_messages`, `kb_folders`, `extracted_tables`, `incoming_documents`, `outgoing_documents`, `draft_documents`, `socio_economic_indicators`, `citizen_feedbacks`, `ward_meetings`), `_ensure_column` migrations on existing tables, and realistic default ward seeds.
- Modify: `backend/auth.py` — Extend `ActorContext` with `rbac_role: str` and `agency_id: str`; add `CANONICAL_RBAC_ROLES`, `resolve_canonical_rbac_role`, `require_ward_admin_actor`, and `assert_agency_and_security_access`.
- Create: `backend/services/table_inspector.py` — SpreadsheetML `.xlsx` / `.csv` structured parser, hidden-sheet detector, cumulative-vs-monthly row hazard detector, and administrative `doc_profile` + `toc_segments` builder.
- Modify: `backend/services/doc_parser.py` — Raise default limit to `25 MB` (`UBND_MAX_UPLOAD_MB`), add `.xlsx`, `.jpg`, `.jpeg`, `.png` support, and expose `parse_document_full(filename: str, content: bytes) -> dict[str, Any]`.
- Create: `backend/routers/org_and_profile.py` — Endpoints under `/api/org/*` and `/api/me/*` for ward profile (+ tenant clone wrapper), agencies, departments (+ leader assignment & AI instruction), 15 admin fields, officer directory/RBAC management, personal profile/password/2FA/Telegram settings, notifications, and `/admin/tich-hop` overview.
- Modify: `backend/schemas.py` & `backend/main.py` — Pydantic request models and router registration (including `no-store` cache header on `/api/org` and `/api/me`).
- Modify: `app/app/app.css` & `app/app/root.tsx` — Add `#004B8F` Digital Government light design tokens (`--color-primary-600`, `--font-mono: "JetBrains Mono"`, `#F9FAFB` canvas) while preserving `.nd30-paper-sheet`, View Transition recipes, and `prefers-reduced-motion`.
- Modify: `app/app/lib/api.ts` — Add `EMPTY_STATE_DISCLAIMER`, `COMPOSER_DISCLAIMER`, 6-role RBAC/Org/Notification/Profile types, and API helpers.
- Modify: `app/app/components/layout/workspace-shell.tsx` — Light `#FFFFFF` collapsible sidebar (`256px` ↔ `64px`), `#004B8F` active state, 4 sidebar groups with `PLAN_STAGE_ENABLED_ROUTES`, sticky `64px` header with Notification Popover, Account Menu (Profile, Settings, Launcher Grid toggle, Logout), and full-bleed viewport mode for `/ai/hoi-dap`, `/ai/so-tay/*`, `/van-ban/soan-thao/*`.
- Create: `app/app/routes/launcher-home.tsx` & `app/app/routes/legacy-redirect.tsx` — Root `/` handler (`302` to `/ai/hoi-dap` unless `home_launcher_mode` cookie/user pref active, in which case renders App Launcher Grid) and `302` redirect loaders for the 6 legacy URLs.
- Create: `app/app/routes/admin-officers.tsx`, `app/app/routes/admin-ward.tsx`, `app/app/routes/admin-agencies.tsx`, `app/app/routes/admin-departments.tsx`, `app/app/routes/admin-fields.tsx`, `app/app/routes/admin-integrations.tsx`, `app/app/routes/profile-settings.tsx`, `app/app/routes/notifications-page.tsx`.
- Modify: `app/app/routes.ts` — Canonical Phường Chợ Quán route map + legacy redirect routes.
- Create: `backend/tests/test_plan1_schema_rbac_and_xlsx.py`, `backend/tests/test_plan1_org_and_profile_api.py`, `app/tests/plan1-shell-and-org.test.ts` & Modify: `app/tests/ui-design-a11y.test.ts`.

---

### Task 1: Additive Multi-Tenant SQLite Schema, Ward Seeds & 6-Role Agency/Confidentiality ACL (`backend/db.py`, `backend/auth.py`)

**Files:**
- Modify: `backend/db.py`
- Modify: `backend/auth.py`
- Create: `backend/tests/test_plan1_schema_rbac_and_xlsx.py`

**Interfaces:**
- Produces:
  - `backend/db.py`:
    - New tables created in `init_db`: `ward_profile`, `agencies`, `admin_fields`, `notifications`, `conversations`, `conversation_files`, `conversation_messages`, `message_feedback`, `ai_notebooks`, `notebook_sources`, `notebook_messages`, `kb_folders`, `extracted_tables`, `incoming_documents`, `outgoing_documents`, `draft_documents`, `socio_economic_indicators`, `citizen_feedbacks`, `ward_meetings`.
    - Additive columns via `_ensure_column`:
      - `departments`: `agency_id TEXT NOT NULL DEFAULT 'UBND'`, `short_code TEXT NOT NULL DEFAULT ''`, `leader_email TEXT NOT NULL DEFAULT ''`, `field_codes_json TEXT NOT NULL DEFAULT '[]'`, `active INTEGER NOT NULL DEFAULT 1`
      - `users_rbac`: `staff_code TEXT NOT NULL DEFAULT ''`, `agency_id TEXT NOT NULL DEFAULT 'UBND'`, `phone TEXT NOT NULL DEFAULT ''`, `rbac_role TEXT NOT NULL DEFAULT ''`, `two_fa_enabled INTEGER NOT NULL DEFAULT 0`, `telegram_linked INTEGER NOT NULL DEFAULT 0`, `telegram_handle TEXT NOT NULL DEFAULT ''`, `home_launcher_mode INTEGER NOT NULL DEFAULT 0`, `last_login_at TEXT NOT NULL DEFAULT ''`
      - `official_documents`: `agency_id TEXT NOT NULL DEFAULT 'UBND'`, `folder_id INTEGER`, `security_level TEXT NOT NULL DEFAULT 'thuong'`, `effective_date TEXT NOT NULL DEFAULT ''`, `expiry_date TEXT NOT NULL DEFAULT ''`, `superseded_by TEXT NOT NULL DEFAULT ''`, `validity_status TEXT NOT NULL DEFAULT 'con_hieu_luc'`
      - `tasks`: `agency_id TEXT NOT NULL DEFAULT 'UBND'`, `workflow_stage TEXT NOT NULL DEFAULT 'dang_xu_ly'`, `my_role TEXT NOT NULL DEFAULT 'chu_tri'`, `urgency TEXT NOT NULL DEFAULT 'thuong'`, `coordinators_json TEXT NOT NULL DEFAULT '[]'`, `needs_reply_doc INTEGER NOT NULL DEFAULT 0`, `incoming_doc_id INTEGER`
  - `backend/auth.py`:
    - `CANONICAL_RBAC_ROLES = ("super_admin", "ward_admin", "agency_leader", "dept_head", "clerk", "specialist")`
    - `resolve_canonical_rbac_role(legacy_role: str, explicit_rbac_role: str = "") -> str`
    - `ActorContext` includes `rbac_role: str` and `agency_id: str` (with defaults preserving positional/keyword callers)
    - `require_ward_admin_actor(actor: ActorContext = Depends(get_actor)) -> ActorContext`
    - `assert_agency_and_security_access(actor: ActorContext, *, resource_agency_id: str, security_level: str = "thuong", assigned_emails: list[str] | tuple[str, ...] = (), assigned_department_id: str = "") -> None`

- [ ] **Step 1: Write failing schema, seed, legacy-role mapping, and cross-agency/confidentiality ACL tests**

Create `backend/tests/test_plan1_schema_rbac_and_xlsx.py` with `Plan1SchemaAndAclTests` testing:
1. `test_init_db_seeds_three_agencies_fifteen_fields_and_preserves_four_core_departments`: verifies `agencies` contains `UBND`, `DU`, `UBMTTQ`; `admin_fields` has exact 15 codes (`ANTT`, `CCHC`, `CNTT`, `DD`, `DT`, `GD`, `GT`, `HC`, `KHAC`, `KT`, `LDTBXH`, `MT`, `TP`, `VHXH`, `YT`); `departments` still includes `VP`, `KT`, `VHXH`, `NNMT` under `agency_id == "UBND"` plus Party/HCC departments (`DU_XD`, `DU_VP`, `DU_UBKT`, `TTPVHCC`).
2. `test_legacy_owner_and_officer_roles_map_cleanly_to_canonical_six_roles`: verifies `resolve_canonical_rbac_role("owner", "") == "super_admin"` and `resolve_canonical_rbac_role("officer", "") == "specialist"`, and `serialize_rbac_user` emits `rbac_role` and `agency_id`.
3. `test_assert_agency_and_security_access_blocks_cross_agency_and_unassigned_secret_docs`: verifies an `UBND` `specialist` receives `HTTPException(403)` on a `DU` resource unless their email is in `assigned_emails`, `ward_admin`/`super_admin` passes across agencies, and `security_level="mat"` blocks unassigned `specialist` with `403` while allowing `agency_leader` of the same agency or explicitly assigned officer.

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m unittest backend/tests/test_plan1_schema_rbac_and_xlsx.py -v`  
Expected: FAIL with `ImportError: cannot import name 'resolve_canonical_rbac_role' from 'backend.auth'`.

- [ ] **Step 3: Implement additive schema, ward seeds in `backend/db.py`, and ACL helpers in `backend/auth.py`**

1. In `backend/db.py`: add all new `CREATE TABLE IF NOT EXISTS` statements to `SCHEMA_SQL`, run `_ensure_column` migrations inside `init_db`, seed `ward_profile` (`code="phuongchoquan"`, `unit_type="Phường"`, `province_name="TP. Hồ Chí Minh"`), 3 `agencies` (`UBND`, `DU`, `UBMTTQ`), additional departments (`DU_XD`, `DU_VP`, `DU_UBKT`, `TTPVHCC`) via `INSERT OR IGNORE` without altering existing `VP/KT/VHXH/NNMT` queries, 15 `admin_fields`, default `kb_folders`, and update `serialize_rbac_user` to include `rbac_role`, `agency_id`, `staff_code`, `phone`, `two_fa_enabled`, `telegram_linked`, `telegram_handle`, `home_launcher_mode`, `last_login_at`. Note: keep `GET /api/departments` returning the 4 core `UBND` operational departments by default unless `?include_all=1` is passed so existing 31 backend tests expecting 4 departments remain 100% intact!
2. In `backend/auth.py`: implement `CANONICAL_RBAC_ROLES`, `resolve_canonical_rbac_role`, populate `rbac_role` & `agency_id` in `get_actor`, update `enforce_dept_scope` so `super_admin` and `ward_admin` have ward-wide scope, and implement `require_ward_admin_actor` + `assert_agency_and_security_access`.

- [ ] **Step 4: Run tests to verify GREEN**

Run: `.venv/bin/python -m unittest backend/tests/test_plan1_schema_rbac_and_xlsx.py -v && .venv/bin/python -m unittest discover -s backend/tests -p "test_*.py"`  
Expected: All tests PASS with 0 failures.

- [ ] **Step 5: Commit Task 1**

```bash
git add backend/db.py backend/auth.py backend/tests/test_plan1_schema_rbac_and_xlsx.py
git commit -m "feat(db,auth): add 18-module SQLite schema, 3-agency seeds, and 6-role confidentiality ACLs"
```

---

### Task 2: Multi-Sheet Excel (`.xlsx`), Hidden-Sheet Warning, Cumulative-Row Detector & Document Profile/TOC Parser (`backend/services/table_inspector.py`, `backend/services/doc_parser.py`)

**Files:**
- Create: `backend/services/table_inspector.py`
- Modify: `backend/services/doc_parser.py`
- Modify: `backend/tests/test_plan1_schema_rbac_and_xlsx.py`

**Interfaces:**
- Produces:
  - `backend/services/table_inspector.py`:
    - `extract_xlsx_structured(content: bytes, max_xml_bytes: int = 50 * 1024 * 1024) -> dict[str, Any]` returning `{"text": str, "sheets": list[dict[str, Any]], "toc_segments": list[dict[str, Any]], "warnings": list[str], "tables": list[dict[str, Any]]}`
    - `detect_cumulative_row_hazard(rows: list[list[str]]) -> tuple[bool, str]`
    - `build_document_profile_and_toc(filename: str, extracted_text: str, prebuilt_segments: list[dict[str, Any]] | None = None) -> tuple[dict[str, Any], list[dict[str, Any]]]`
  - `backend/services/doc_parser.py`:
    - `ALLOWED_EXTENSIONS` includes `".xlsx"`, `".png"`, `".jpg"`, `".jpeg"`
    - `get_max_upload_bytes() -> int` (reads `UBND_MAX_UPLOAD_MB`, default `25 * 1024 * 1024`, capped `1..50 MB`)
    - `parse_document_full(filename: str, content: bytes) -> dict[str, Any]` returning `{"extracted_text": str, "parse_note": str, "doc_profile": dict[str, Any], "toc_segments": list[dict[str, Any]], "warnings": list[str], "tables": list[dict[str, Any]]}` (while preserving `extract_text_from_upload(filename, content) -> tuple[str, str]` for existing callers!).

- [ ] **Step 1: Write failing `.xlsx` multi-sheet, hidden-sheet, cumulative-row hazard, and zip-bomb tests**

Add `Plan1XlsxAndMetadataParserTests` to `backend/tests/test_plan1_schema_rbac_and_xlsx.py` building real in-memory `.xlsx` zip archives (`xl/workbook.xml`, `xl/sharedStrings.xml`, `xl/worksheets/sheet1.xml`, `sheet2.xml`) testing:
1. `test_xlsx_parser_extracts_multiple_sheets_flags_hidden_sheet_and_counts_rows`: sheet 1 visible (`Danh mục TTHC`, 5 provincial rows), sheet 2 `state="hidden"` (`Sheet nháp ẩn`) -> `toc_segments` has 2 entries, `warnings` mentions hidden sheet `Sheet nháp ẩn`, and `doc_profile` extracts `doc_type`, `doc_number`, `issuer`.
2. `test_cumulative_row_detector_flags_mixed_monthly_and_six_month_cumulative_rows`: table containing both `"Tháng 6/2026"` and `"Lũy kế 6 tháng đầu năm"` returns `(True, ...)` warning against double-counting.
3. `test_xlsx_oversized_xml_stream_raises_file_too_large_error_before_unbounded_read`: `.xlsx` entry exceeding `max_xml_bytes` raises `FileTooLargeError`.

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m unittest backend/tests/test_plan1_schema_rbac_and_xlsx.py -v`  
Expected: FAIL with `ModuleNotFoundError: No module named 'backend.services.table_inspector'`.

- [ ] **Step 3: Implement `table_inspector.py` and upgrade `doc_parser.py`**

1. Create `backend/services/table_inspector.py` using `zipfile` + `xml.etree.ElementTree` (with strict `info.file_size` and bounded `xf.read(max_xml_bytes + 1)` guards):
   - Parse `xl/_rels/workbook.xml.rels` + `xl/workbook.xml` to map each `<sheet name="..." state="..." r:id="..."/>` to its worksheet path and detect `state in {"hidden", "veryHidden"}`.
   - Parse `xl/sharedStrings.xml` and cell types (`t="s"`, `t="inlineStr"`, numeric/formula `<v>`) into clean row matrices, Markdown tables, `toc_segments` (`{"id", "title", "char_count", "row_count", "is_hidden_sheet"}`), and `tables` with `detect_cumulative_row_hazard`.
   - Implement `build_document_profile_and_toc` extracting Vietnamese administrative metadata (`doc_type`, `doc_number` matching `/QĐ-UBND|/BC-UBND|/CV-...`, `issuer`, `issued_date`, `summary`, `entities`).
2. Update `backend/services/doc_parser.py` to support `.xlsx` (and safe metadata receipt for `.png`/`.jpg`/`.jpeg`), honor `UBND_MAX_UPLOAD_MB` (default `25`), and expose `parse_document_full` while keeping `extract_text_from_upload` backward-compatible.

- [ ] **Step 4: Run tests to verify GREEN**

Run: `.venv/bin/python -m unittest backend/tests/test_plan1_schema_rbac_and_xlsx.py -v && .venv/bin/python -m unittest discover -s backend/tests -p "test_*.py"`  
Expected: All Backend tests PASS.

- [ ] **Step 5: Commit Task 2**

```bash
git add backend/services/table_inspector.py backend/services/doc_parser.py backend/tests/test_plan1_schema_rbac_and_xlsx.py
git commit -m "feat(parser): add multi-sheet xlsx parser, hidden-sheet alerts, cumulative-row detector, and doc TOC profile"
```

---

### Task 3: Organization, 6-Role Officer Admin, Personal Profile/Settings, Notifications & Integrations Backend API (`backend/routers/org_and_profile.py`)

**Files:**
- Create: `backend/routers/org_and_profile.py`
- Modify: `backend/schemas.py`
- Modify: `backend/routers/auth_router.py`
- Modify: `backend/routers/workspace.py`
- Modify: `backend/main.py`
- Create: `backend/tests/test_plan1_org_and_profile_api.py`

**Interfaces:**
- Consumes: `ActorContext`, `require_ward_admin_actor`, `CANONICAL_RBAC_ROLES` from Task 1.
- Produces HTTP endpoints:
  - `GET /api/org/ward`, `PATCH /api/org/ward` (`ward_admin`/`super_admin`)
  - `GET /api/org/agencies`, `POST /api/org/agencies`, `PATCH /api/org/agencies/{agency_id}`, `DELETE /api/org/agencies/{agency_id}`
  - `GET /api/org/departments` (returns all 7+ departments across `UBND`/`DU`/`UBMTTQ` with `agency_name`, `officer_count`, `leader_email`, `field_codes`), `POST /api/org/departments`, `PATCH /api/org/departments/{dept_id}` (supports `leader_email`, `instruction`, `field_codes`, `active`)
  - `GET /api/org/fields`, `POST /api/org/fields`, `PATCH /api/org/fields/{code}`, `DELETE /api/org/fields/{code}`
  - `GET /api/org/officers` (directory readable by authenticated users; supports `?q=&active=`), `POST /api/org/officers`, `PATCH /api/org/officers/{user_id}` (`ward_admin`/`super_admin`)
  - `GET /api/org/integrations` & `PATCH /api/org/integrations/bot` (`ward_admin`/`super_admin` — aggregates LLM connectors, Telegram/Zalo webhook config in `tenant_meta`, and recent `audit_logs`)
  - `GET /api/me/profile`, `PATCH /api/me/profile` (`full_name`, `phone`, `position`, `home_launcher_mode`), `POST /api/me/password`, `PATCH /api/me/security` (`two_fa_enabled`, `telegram_linked`, `telegram_handle`)
  - `GET /api/me/notifications`, `POST /api/me/notifications/{notif_id}/read`, `POST /api/me/notifications/read-all`

- [ ] **Step 1: Write failing API tests for Organization CRUD, RBAC enforcement, Profile/Password/Launcher toggle, and Notifications**

Create `backend/tests/test_plan1_org_and_profile_api.py` testing:
1. `test_org_agencies_departments_fields_and_officers_crud_enforce_ward_admin`: `specialist` can `GET /api/org/officers` and `GET /api/org/departments` (seeing `UBND`, `DU`, `UBMTTQ` counts and 15 fields) but receives `403` on `POST /api/org/agencies` or `POST /api/org/officers`; `super_admin` creates/updates agencies, assigns department `leader_email`, and creates a `clerk` user in `UBND`.
2. `test_personal_profile_password_change_launcher_toggle_and_notifications`: authenticated officer updates `phone` + `home_launcher_mode=True` via `PATCH /api/me/profile`, changes password via `POST /api/me/password` (verifying old password check + `pvh` token rotation), and marks notifications read via `/api/me/notifications`.

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m unittest backend/tests/test_plan1_org_and_profile_api.py -v`  
Expected: FAIL (`404 Not Found` on `/api/org/agencies`).

- [ ] **Step 3: Implement `org_and_profile.py`, schemas, login `last_login_at` tracking, and bootstrap unread count**

1. Add Pydantic models in `backend/schemas.py` (`WardProfileUpdate`, `AgencyCreate`, `AgencyUpdate`, `DepartmentOrgCreate`, `DepartmentOrgPatch`, `AdminFieldCreate`, `AdminFieldUpdate`, `OfficerOrgCreate`, `OfficerOrgPatch`, `ProfileUpdateRequest`, `PasswordChangeRequest`, `SecuritySettingsPatch`, `BotIntegrationPatch`).
2. Create `backend/routers/org_and_profile.py` implementing all `/api/org/*` and `/api/me/*` routes with `log_audit` entries and strict role checks (`dept_head` may update their own department's `instruction`; `ward_admin`/`super_admin` manage org entities).
3. Update `backend/routers/auth_router.py` (`login_user` records `last_login_at = utc_now_iso()`) and `backend/routers/workspace.py` (`/api/bootstrap` includes `unread_notifications_count` and `agency_name`), and mount `org_and_profile_router` in `backend/main.py` with `Cache-Control: no-store` on `/api/org` and `/api/me`.

- [ ] **Step 4: Run tests to verify GREEN**

Run: `.venv/bin/python -m unittest backend/tests/test_plan1_org_and_profile_api.py -v && .venv/bin/python -m unittest discover -s backend/tests -p "test_*.py"`  
Expected: All Backend tests PASS.

- [ ] **Step 5: Commit Task 3**

```bash
git add backend/schemas.py backend/routers/org_and_profile.py backend/routers/auth_router.py backend/routers/workspace.py backend/main.py backend/tests/test_plan1_org_and_profile_api.py
git commit -m "feat(api): add organization hierarchy, 6-role officer admin, personal settings, and notifications APIs"
```

---

### Task 4: `#004B8F` Light Digital Government Design System, Collapsible `WorkspaceShell`, App Launcher Grid & Canonical Route Redirects

**Files:**
- Modify: `app/app/app.css`
- Modify: `app/app/root.tsx`
- Modify: `app/app/lib/api.ts`
- Modify: `app/app/components/layout/workspace-shell.tsx`
- Create: `app/app/routes/launcher-home.tsx`
- Create: `app/app/routes/legacy-redirect.tsx`
- Modify: `app/app/routes.ts`
- Create: `app/tests/plan1-shell-and-org.test.ts`

**Interfaces:**
- Produces:
  - `app/app/lib/api.ts`:
    - `EMPTY_STATE_DISCLAIMER = "Trợ lý AI dùng cho mục đích tham khảo. Vui lòng kiểm tra với văn bản gốc trước khi sử dụng."`
    - `COMPOSER_DISCLAIMER = "Trợ lý AI có thể mắc lỗi. Vui lòng kiểm tra thông tin quan trọng trước khi sử dụng."`
    - `CanonicalRbacRole = "super_admin" | "ward_admin" | "agency_leader" | "dept_head" | "clerk" | "specialist"`
  - `app/app/components/layout/workspace-shell.tsx`:
    - `SIDEBAR_GROUPS` defining all 4 canonical groups (`AI TRỢ LÝ`, `ĐIỀU HÀNH`, `VĂN BẢN`, `TÀI KHOẢN & PHÂN QUYỀN`) and `ENABLED_SIDEBAR_HREFS` gating only live routes in Plan 1 (`/ai/hoi-dap`, `/van-ban/soan-thao`, `/admin/ai/kho-du-lieu-noi-bo`, `/van-ban/cong-viec`, `/admin/can-bo`, `/admin/to-chuc`, `/admin/co-quan`, `/admin/phong-ban`, `/admin/linh-vuc`, plus `/admin/tich-hop` for `super_admin`/`ward_admin`).
    - `isFullViewportWorkspacePath(pathname: string): boolean` returning `true` for `/ai/hoi-dap`, `/ai/so-tay/` detail, and `/van-ban/soan-thao/` editor paths.
  - `app/app/routes/legacy-redirect.tsx`:
    - `resolveLegacyRedirectTarget(pathname: string, search: string): string` mapping all 6 legacy 7-module URLs to canonical routes with `302`.

- [ ] **Step 1: Write failing frontend tests for `#004B8F` tokens, collapsible shell, full-viewport detection, and legacy `302` redirects**

Create `app/tests/plan1-shell-and-org.test.ts` testing:
1. `resolveLegacyRedirectTarget` maps `/kien-thuc-mo-rong?dept=KT` -> `/ai/hoi-dap?dept=KT&mode=tham_muu`, `/soan-thao-kiem-tra?dept=VP` -> `/van-ban/soan-thao?dept=VP`, `/nguon-van-ban?tab=de-nghi` -> `/admin/ai/kho-du-lieu-noi-bo?tab=de-nghi` (until Plan 2 splits `/cho-duyet`), `/xu-ly-tai-lieu` -> `/ai/hoi-dap`, `/dieu-hanh-cong-viec` -> `/van-ban/cong-viec`, `/quan-tri-he-thong?tab=api` -> `/admin/tich-hop`, `/quan-tri-he-thong` -> `/admin/can-bo`.
2. `app.css` defines `--color-primary-600: #004B8F`, `#F9FAFB`, `#F3F4F6`, `#E5E7EB`, `"JetBrains Mono"`, and preserves `#0C1E35`, `.nd30-paper-sheet`, `.nav-active-pill`, and `prefers-reduced-motion`.
3. `WorkspaceShell` includes collapsible sidebar toggle (`Thu gọn sidebar` / `Mở rộng sidebar`), Header `Thông báo` popover trigger, Account menu with `Trang cá nhân`, `Cài đặt`, `Dùng giao diện trang chủ dạng ô`, and zero unbuilt 404 hrefs in `ENABLED_SIDEBAR_HREFS`.

- [ ] **Step 2: Run test to verify it fails**

Run: `npm --prefix app test`  
Expected: FAIL (`Cannot find module '../app/routes/legacy-redirect.tsx'`).

- [ ] **Step 3: Implement `#004B8F` CSS tokens, Light `WorkspaceShell`, `launcher-home.tsx`, and `legacy-redirect.tsx`**

1. Update `app/app/app.css` & `app/app/root.tsx` (`JetBrains Mono` Google font link + `#004B8F` tokens `--primary: #004B8F`, `--background: #F9FAFB`, `--sidebar: #FFFFFF`, `--border: #E5E7EB`, while keeping `--civic-navy: #0C1E35` & `--civic-cobalt: #1B4D89` variables defined so existing components/tests continue working cleanly).
2. Extend `app/app/lib/api.ts` with disclaimers, org/profile/notification interfaces, and helper calls; update internal links in `m01-m02-helpers.ts` / `m03-m05-helpers.ts` (`buildM03HandoffUrl` -> `/van-ban/soan-thao?...`, `buildM06TaskHandoffUrl` -> `/van-ban/cong-viec?...`) and update `app/tests/m01-m02.test.ts` & `app/tests/m03-m05.test.ts` if they assert the handoff path prefix.
3. Upgrade `app/app/components/layout/workspace-shell.tsx` to the `#FFFFFF` collapsible sidebar (`256px` ↔ `64px`) + `64px` sticky header (`Nền tảng Chính quyền số {communeName}`, `{position} · {agency}`, Bell Notification Popover, Account Dropdown).
4. Create `app/app/routes/launcher-home.tsx` (`/` redirects `302` to `/ai/hoi-dap` unless `?grid=1` or user `home_launcher_mode` is enabled, which renders the clean tile launcher) and `app/app/routes/legacy-redirect.tsx`.

- [ ] **Step 4: Wire canonical routes in `app/app/routes.ts` (temporarily mounting placeholder-free Plan 1 org routes in Task 5 or minimal stubs? Wait — implement Task 5 routes in Task 5, so wire Plan 1 shell routes cleanly now!)**

Wire `/`, `/ai/hoi-dap` (`m01-assistant.tsx`), `/van-ban/soan-thao` (`m03-drafting.tsx`), `/admin/ai/kho-du-lieu-noi-bo` (`m04-official-docs.tsx`), `/van-ban/cong-viec` (`m06-tasks.tsx`), plus legacy redirects in `app/app/routes.ts`, and run `npm --prefix app test`.
Run: `npm --prefix app test`  
Expected: `plan1-shell-and-org.test.ts` PASSES.

- [ ] **Step 5: Commit Task 4**

```bash
git add app/
git commit -m "feat(shell): adopt #004B8F light Digital Ward WorkspaceShell, launcher home, and legacy 302 redirects"
```

---

### Task 5: Organization, RBAC, Integrations, Profile/Settings & Notifications Frontend Routes (`/admin/*`, `/trang-ca-nhan`, `/cai-dat`, `/van-ban/thong-bao`)

**Files:**
- Create: `app/app/routes/admin-officers.tsx`
- Create: `app/app/routes/admin-ward.tsx`
- Create: `app/app/routes/admin-agencies.tsx`
- Create: `app/app/routes/admin-departments.tsx`
- Create: `app/app/routes/admin-fields.tsx`
- Create: `app/app/routes/admin-integrations.tsx`
- Create: `app/app/routes/profile-settings.tsx`
- Create: `app/app/routes/notifications-page.tsx`
- Modify: `app/app/routes.ts`
- Modify: `app/tests/plan1-shell-and-org.test.ts`
- Modify: `app/tests/ui-design-a11y.test.ts`

**Interfaces:**
- Consumes: `/api/org/*`, `/api/me/*`, `/api/m07/*` endpoints from Task 3 and `WorkspaceShell` from Task 4.
- Produces live SSR/CSR routes:
  - `/admin/can-bo` (8 columns: `HỌ TÊN` + chức vụ, `EMAIL`, `CƠ QUAN`, `PHÒNG BAN`, `PHÂN QUYỀN`, `ĐĂNG NHẬP CUỐI`, `TRẠNG THÁI`, `THAO TÁC` + modal Tạo/Sửa tài khoản)
  - `/admin/to-chuc` (6 columns: `TÊN ĐỊA PHƯƠNG`, `MÃ`, `LOẠI`, `TỈNH/TP`, `CÁN BỘ`, `TRẠNG THÁI` + sửa địa phương & Nhân bản đơn vị mới)
  - `/admin/co-quan` (7 columns: `TÊN CƠ QUAN`, `VIẾT TẮT`, `MÃ`, `PHÒNG BAN`, `CÁN BỘ`, `TRẠNG THÁI`, `THAO TÁC`)
  - `/admin/phong-ban` & `/admin/phong-ban/lanh-dao-phu-trach` (8 columns + lọc Cơ quan + phân công Lãnh đạo phụ trách + sửa Instruction AI của phòng)
  - `/admin/linh-vuc` (6 columns: 15 lĩnh vực chuẩn + Thêm/Sửa/Xóa)
  - `/admin/tich-hop` (Cổng LLM API Gemini 4 + Kiểm tra kết nối, Bot Telegram/Zalo, Nhật ký hệ thống)
  - `/trang-ca-nhan` & `/cai-dat` (2-tab Hồ sơ & Cài đặt: cập nhật thông tin, đổi mật khẩu, công tắc 2FA, liên kết Telegram/Zalo)
  - `/van-ban/thong-bao` (Danh sách thông báo giao việc/nhắc hạn + đánh dấu đã đọc)

- [ ] **Step 1: Write failing route & accessibility tests for all 9 new Organization / Profile / Notification routes**

Extend `app/tests/plan1-shell-and-org.test.ts` asserting that all new route modules exist, register in `app/app/routes.ts`, display the exact Vietnamese column headers from the spec (`ĐĂNG NHẬP CUỐI`, `TỈNH/TP`, `VIẾT TẮT`, `Lãnh đạo phụ trách`, `PHÒNG BAN PHỤ TRÁCH`, `Bật xác thực 2 lớp`), and pass every WIG/WCAG invariant (`ModuleHeader`, explicit `button type`, labeled `<Input>`/`<Textarea>`, `spellCheck={false}` on email/code/URL fields, typographic `…`, zero `autoFocus`, zero `transition-all`).

- [ ] **Step 2: Run test to verify it fails**

Run: `npm --prefix app test`  
Expected: FAIL (`ENOENT` on `admin-officers.tsx`).

- [ ] **Step 3: Implement all 8 new route modules, register in `app/app/routes.ts`, and update `ui-design-a11y.test.ts` route list**

Implement `admin-officers.tsx`, `admin-ward.tsx`, `admin-agencies.tsx`, `admin-departments.tsx`, `admin-fields.tsx`, `admin-integrations.tsx`, `profile-settings.tsx`, and `notifications-page.tsx` using `ModuleHeader`, bordered `#E5E7EB` tables, `tabular-nums`, and accessible dialogs/forms. Register all routes in `app/app/routes.ts` and include the new routes in `ui-design-a11y.test.ts`.

- [ ] **Step 4: Run full Backend + Frontend test suites, TypeScript typecheck, and SSR production build**

Run: `.venv/bin/python -m unittest discover -s backend/tests -p "test_*.py" && npm --prefix app test && npm --prefix app run typecheck && npm --prefix app run build`  
Expected: All Backend tests PASS, all Frontend tests PASS, `typecheck` exits `0`, and `react-router build` exits `0`.

- [ ] **Step 5: Commit Task 5**

```bash
git add app/
git commit -m "feat(org-ui): add 6 organization/RBAC admin modules, profile/2FA settings, and notifications page"
```
