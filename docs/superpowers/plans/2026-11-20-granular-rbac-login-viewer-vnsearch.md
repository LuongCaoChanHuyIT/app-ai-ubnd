# Granular RBAC, Login Auth, Direct Document Viewer & Unaccented Vietnamese Search Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add password-based login with HMAC-signed session tokens, granular per-feature RBAC permissions (`can_manage_docs`, `can_approve_doc_requests`, `can_manage_tasks`, `private_repo_access`), in-browser direct viewing of uploaded session files and official source documents, and accent-insensitive Vietnamese search across Backend and Frontend.

**Architecture:** Extend SQLite schema idempotently in `backend/db.py` (`init_db`) so existing and cloned commune databases auto-migrate password hashes, granular permission flags, and official document source URLs/attachments. Layer HMAC-SHA256 token auth (`/api/auth/*`) into `backend/auth.py` while keeping legacy header compatibility for existing test harnesses, add dual accented/folded scoring in `backend/services/legal_kb.py` plus authenticated binary streaming endpoints in `docs_and_files.py`, and wire `/dang-nhap`, `<DirectDocumentViewerDialog>`, and granular permission controls into React Router v7 SSR (`app/`).

**Tech Stack:** Python 3.12, FastAPI, SQLite3, `hashlib`/`hmac`/`unicodedata` (stdlib), React 19, React Router v7 SSR, TypeScript, Tailwind CSS v4, shadcn/ui.

**Spec:** `docs/superpowers/specs/2026-11-20-granular-rbac-login-viewer-vnsearch-design.md`

## Global Constraints

- Zero new third-party Python or npm runtime dependencies; use Python stdlib (`hashlib.pbkdf2_hmac`, `hmac`, `secrets`, `unicodedata`, `mimetypes`) and browser Web APIs (`Blob`, `URL.createObjectURL`).
- Default demo password when `UBND_DEMO_PASSWORD` is unset MUST be `"Ubnd@2026"`; `password_hash` and `attachment_blob` MUST NEVER appear in any JSON API response.
- `/dang-nhap` SSR HTML MUST preserve Civic Executive markers (`"#0C1E35"`, `"Be+Vietnam+Pro"`, `"Trợ lý AI Hành chính"`) so unauthenticated redirects from `/` still satisfy `deploy/scripts/verify-live-deployment.py`.
- All 70 existing Backend unit tests and 40 existing Frontend unit tests MUST remain green without weakening Zero-Trust department or session isolation.
- Do NOT modify `.github/workflows/ci-deploy.yml` in `backend/` or `app/` so `deploy/scripts/split-and-push-repos.sh` triggers GitHub Actions deployments cleanly.

## Review Focus

- **Ambiguous unaccented syllable collision (`"cach nau pho bo ngon"`, `"ket qua bong da"`):** Unaccented `"pho"`/`"bo"`/`"ban"` must NOT match `"thành phố"`/`"cán bộ"`/`"văn bản"` on their own; off-topic unaccented queries must return `[]` while `"nghi dinh 30"`, `"dat dai"`, `"ho tich"`, and `"phan loai rac thai"` return matching legal documents.
- **Tampered, expired, or locked-account auth token (`ubnd_auth_token` / `Authorization: Bearer`):** Any modified signature, expired `exp`, or token belonging to a user later set `active=False` in M07 must fail with `401`/`403` immediately and NEVER fall back to `X-Actor-Email`.
- **Cross-department & private-repo binary file bypass (`/api/m05/sessions/{sid}/files/{fid}/raw` and `/api/m04/documents/{id}/file`):** Direct binary download/preview of a `kho_rieng` attachment without `private_repo_access` (or across departments) or another user's session file must return `403`/`404`, and `DELETE /api/sessions/{sid}` must wipe binary bytes from RAM.
- **Unsafe `source_url` scheme injection (`javascript:alert(1)`, `data:text/html,...`):** Creating or updating an M04 document with a non-empty `source_url` not starting with `http://` or `https://` must be rejected with `422`/`400` on Backend and suppressed on Frontend.
- **Owner self-lockout / last-owner demotion in M07 (`PATCH /api/m07/users/{id}`):** An Owner setting `active=False` or `role="officer"` on their own active account (or the last active Owner in the tenant) must fail with `400` so a commune tenant cannot lock itself out of M07.

---

## File Structure

### Backend (`backend/`)
- Modify: `backend/db.py` — Add `_ensure_column`, migrate `users_rbac` (`password_hash`, `can_manage_docs`, `can_approve_doc_requests`, `can_manage_tasks`) and `official_documents` (`source_url`, `attachment_filename`, `attachment_mime`, `attachment_size`, `attachment_blob`), seed default `source_url` & passwords, extend `EphemeralSessionStore` with RAM binary blob storage (`add_file`, `get_file_blob`, `wipe`), add `serialize_rbac_user` & `serialize_official_doc`.
- Modify: `backend/auth.py` — Add `hash_password`, `verify_password`, `create_auth_token`, `verify_auth_token`, extend `ActorContext` with `can_manage_docs`, `can_approve_doc_requests`, `can_manage_tasks`, `private_repo_access`, update `get_actor` token verification priority, add `require_doc_manager_actor` & `require_doc_approver_actor`.
- Modify: `backend/schemas.py` — Add `LoginRequest`, `PatchDocRequest`, update `CreateDocRequest` (`source_url`), `DocUpdateReviewRequest` (`source_url`), `UserCreateRequest` & `UserPatchRequest` (granular flags, `role`, `active`, `password`).
- Create: `backend/routers/auth_router.py` — Endpoints `GET /api/auth/accounts`, `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me`.
- Modify: `backend/main.py` — Mount `auth_router`.
- Modify: `backend/routers/workspace.py` — Include granular flags in `/api/bootstrap` `demo_accounts`; enrich M01 citation payloads in `backend/services/ai_engine.py` (`id`, `source_url`, `has_attachment`).
- Modify: `backend/routers/docs_and_files.py` — Enforce `actor.can_manage_docs` and `actor.can_approve_doc_requests`; add `GET /api/m04/documents/{doc_id}`, `PATCH /api/m04/documents/{doc_id}`, `DELETE /api/m04/documents/{doc_id}`, `POST /api/m04/documents/{doc_id}/attachment`, `GET /api/m04/documents/{doc_id}/file`, and `GET /api/m05/sessions/{session_id}/files/{file_id}/raw`.
- Modify: `backend/routers/ops_and_admin.py` — Enforce `actor.can_manage_tasks` on `POST /api/m06/tasks` and `remind=True` in `PATCH /api/m06/tasks/{id}`; support granular flags, password hashing, `active`/`role` updates, and self-lockout protection in `/api/m07/users`.
- Modify: `backend/services/legal_kb.py` — Add `fold_vietnamese`, `has_vietnamese_diacritics`, `FOLDED_AMBIGUOUS_SYLLABLES`, and dual accented + unaccented scoring in `search_official_docs_smart`.
- Create: `backend/tests/test_auth_and_granular_rbac.py` — Unit/API tests for password login, HMAC token tamper/expiry/deactivation, granular RBAC across M04/M06/M07, and self-lockout guard.
- Create: `backend/tests/test_vn_search_and_doc_viewer.py` — Unit/API tests for unaccented Vietnamese search (including `"cach nau pho bo ngon"` collision guard), M04 source URL validation & binary attachment RBAC, and M05 session raw file streaming + RAM wipe.

### Frontend (`app/`) & Verification (`deploy/`)
- Create: `app/app/lib/vietnamese-search.ts` — Pure helpers `foldVietnamese`, `matchesVietnameseQuery`, and `isSafeHttpUrl`.
- Modify: `app/app/lib/session.ts` — Add `AUTH_TOKEN_COOKIE_NAME = "ubnd_auth_token"`, `getActiveAuthToken`, `setAuthSession`, `clearAuthSession`, and extend `parseServerCookies` with `authToken`.
- Modify: `app/app/lib/api.ts` — Update `RbacUser`, `DemoAccount`, `OfficialDoc`, `CitationItem`, `SessionFileItem`; pass `Authorization: Bearer <token>` in `apiRequest`, `extractServerAuthHeaders`, and `uploadSessionFile`; add `loginWithPassword`, `logoutSession`, `uploadOfficialDocAttachment`, and `fetchBinaryBlob`.
- Modify: `app/app/lib/m06-m07-helpers.ts` — Add pure permission helpers `canManageOfficialDocs`, `canApproveDocRequests`, `canManageDepartmentTasks`.
- Create: `app/app/routes/login.tsx` & Modify `app/app/routes.ts` — `/dang-nhap` route in Civic Executive theme with password login form, commune selector, and one-click demo persona cards.
- Modify: `app/app/routes/workspace-layout.tsx` & `app/app/components/layout/workspace-shell.tsx` — Redirect unauthenticated requests lacking `authToken` to `/dang-nhap`; show active user permissions badges and **Đăng xuất** action in `WorkspaceShell`.
- Create: `app/app/components/workspace/document-viewer-dialog.tsx` — Reusable direct viewer modal supporting inline PDF `Blob` `<iframe>`, formatted text/Markdown/DOCX/CSV/JSON preview, safe external `source_url` button, and original file download.
- Modify: `app/app/routes/m01-assistant.tsx`, `app/app/routes/m04-official-docs.tsx`, `app/app/routes/m05-doc-session.tsx`, `app/app/routes/m06-tasks.tsx`, `app/app/routes/m07-admin.tsx` — Wire direct viewer modal, M04 attachment upload & `source_url` management gated by `can_manage_docs`/`can_approve_doc_requests`, M06 task-creation gate (`can_manage_tasks`) + unaccented filter, and M07 granular permission switches + password reset + unaccented filter.
- Create: `app/tests/auth-rbac-and-vnsearch.test.ts` — Frontend unit tests for `foldVietnamese`, `matchesVietnameseQuery`, `isSafeHttpUrl`, `session.ts` auth token lifecycle, and granular RBAC helpers.
- Modify: `deploy/scripts/verify-live-deployment.py` & `backend/tests/test_live_verify.py` — Add live `POST /api/auth/login` + unaccented `/api/m04/documents?q=nghi+dinh+30` verification.

---

### Task 1: Password Authentication (`/api/auth/*`) & Granular Functional RBAC Backend

**Files:**
- Modify: `backend/db.py`
- Modify: `backend/auth.py`
- Modify: `backend/schemas.py`
- Create: `backend/routers/auth_router.py`
- Modify: `backend/main.py`
- Modify: `backend/routers/workspace.py`
- Modify: `backend/routers/docs_and_files.py`
- Modify: `backend/routers/ops_and_admin.py`
- Create: `backend/tests/test_auth_and_granular_rbac.py`

**Interfaces:**
- Produces:
  - `backend/auth.py`:
    - `DEFAULT_DEMO_PASSWORD: str` (`"Ubnd@2026"` unless `UBND_DEMO_PASSWORD` set)
    - `hash_password(plain: str) -> str` and `verify_password(plain: str, stored_hash: str) -> bool`
    - `create_auth_token(email: str, ttl_seconds: int = 604800) -> str` and `verify_auth_token(token: str) -> str` (returns normalized `email` or raises `HTTPException(401)`)
    - `ActorContext` fields: `email`, `role`, `department_id`, `tenant_slug`, `db_path`, `private_repo_access: bool`, `can_manage_docs: bool`, `can_approve_doc_requests: bool`, `can_manage_tasks: bool`
  - `backend/db.py`:
    - `serialize_rbac_user(row: Mapping[str, Any]) -> dict[str, Any]` (strips `password_hash`, resolves effective booleans where `role == "owner"` forces all 4 permission flags to `True`)
  - HTTP Endpoints:
    - `GET /api/auth/accounts?tenant_slug=default` -> `{"commune_name": str, "active_tenant_slug": str, "available_tenants": list, "demo_accounts": list}`
    - `POST /api/auth/login` (`{"email": str, "password": str, "tenant_slug": str}`) -> `{"token": str, "tenant_slug": str, "commune_name": str, "user": dict}` + sets cookies `ubnd_auth_token`, `ubnd_actor_email`, `ubnd_tenant_slug`
    - `POST /api/auth/logout` -> `{"logged_out": True}` + clears `ubnd_auth_token`
    - `GET /api/auth/me` -> `{"user": dict, "tenant_slug": str, "commune_name": str}`

- [ ] **Step 1: Cut feature branch `feat/rbac-login-viewer-vnsearch` from `HEAD` and write failing Backend auth & granular RBAC tests**

Run `git checkout -B feat/ubnd-ai-7-modules HEAD && git checkout -b feat/rbac-login-viewer-vnsearch`, then create `backend/tests/test_auth_and_granular_rbac.py` testing:
```python
def test_login_success_wrong_password_and_never_leaks_password_hash(self) -> None:
    res = self.client.post("/api/auth/login", json={"email": "canbo.vp@ubnd.vn", "password": "Ubnd@2026"})
    self.assertEqual(res.status_code, 200)
    body = res.json()
    self.assertTrue(body["token"])
    self.assertNotIn("password_hash", body["user"])
    self.assertTrue(body["user"]["can_manage_docs"])
    self.assertEqual(
        self.client.post("/api/auth/login", json={"email": "canbo.vp@ubnd.vn", "password": "wrong"}).status_code,
        401,
    )

def test_tampered_expired_or_deactivated_token_never_falls_back_to_actor_header(self) -> None:
    tok = create_auth_token("canbo.kt@ubnd.vn", ttl_seconds=600)
    tampered = tok[:-2] + ("AA" if not tok.endswith("AA") else "BB")
    self.assertEqual(
        self.client.get(
            "/api/m04/documents?department_id=KT",
            headers={"Authorization": f"Bearer {tampered}", "X-Actor-Email": "canbo.kt@ubnd.vn"},
        ).status_code,
        401,
    )
    expired = create_auth_token("canbo.kt@ubnd.vn", ttl_seconds=-10)
    self.assertEqual(
        self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired}"}).status_code,
        401,
    )
    # Lock user via M07 -> existing valid token immediately rejected
    users = self.client.get("/api/m07/users", headers=self.owner).json()["users"]
    kt_id = next(u["id"] for u in users if u["email"] == "canbo.kt@ubnd.vn")
    self.client.patch(f"/api/m07/users/{kt_id}", headers=self.owner, json={"active": False})
    self.assertIn(
        self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {tok}"}).status_code,
        (401, 403),
    )

def test_granular_permissions_for_doc_management_approvals_and_task_assignment(self) -> None:
    # Seeded VP officer has can_manage_docs=True & can_approve_doc_requests=True; KT officer does not
    doc_payload = {
        "doc_number": "99/2026/UBND-VP",
        "title": "Quy chế phối hợp văn thư lưu trữ điện tử",
        "doc_type": "Quyết định",
        "tier": "dia_phuong",
        "department_id": "ALL",
        "content": "Nội dung quy chế phối hợp văn thư lưu trữ cấp xã.",
    }
    self.assertEqual(self.client.post("/api/m04/documents", headers=self.kt_officer, json=doc_payload).status_code, 403)
    self.assertEqual(self.client.post("/api/m04/documents", headers=self.vp_officer, json=doc_payload).status_code, 200)

    # KT submits update request -> KT cannot review (403), delegated VP officer CAN review (200)
    req_id = self.client.post(
        "/api/m04/update-requests",
        headers=self.kt_officer,
        json={"doc_number": "102/2026/TT-BTC", "title": "Thông tư hướng dẫn kinh phí", "tier": "trung_uong", "department_id": "KT", "reason": "Bổ sung định mức mới"},
    ).json()["id"]
    self.assertEqual(
        self.client.patch(f"/api/m04/update-requests/{req_id}/review", headers=self.kt_officer, json={"status": "da_duyet"}).status_code,
        403,
    )
    self.assertEqual(
        self.client.patch(f"/api/m04/update-requests/{req_id}/review", headers=self.vp_officer, json={"status": "da_duyet"}).status_code,
        200,
    )

    # VHXH officer seeded with can_manage_tasks=False: blocked from creating task (403), allowed to update progress (200)
    self.assertEqual(
        self.client.post(
            "/api/m06/tasks",
            headers=self.vhxh_officer,
            json={"title": "Tự giao việc", "department_id": "VHXH", "assignee": "Lê Hoàng Nam", "due_date": "2026-12-01"},
        ).status_code,
        403,
    )
    vhxh_task = self.client.get("/api/m06/tasks?department_id=VHXH", headers=self.vhxh_officer).json()["tasks"][0]
    self.assertEqual(
        self.client.patch(f"/api/m06/tasks/{vhxh_task['id']}", headers=self.vhxh_officer, json={"progress": 80}).status_code,
        200,
    )

def test_owner_cannot_lock_or_demote_own_account_in_m07(self) -> None:
    users = self.client.get("/api/m07/users", headers=self.owner).json()["users"]
    self_user = next(u for u in users if u["email"] == "tsh.co@tshorg.vn")
    self.assertEqual(
        self.client.patch(f"/api/m07/users/{self_user['id']}", headers=self.owner, json={"active": False}).status_code,
        400,
    )
    self.assertEqual(
        self.client.patch(f"/api/m07/users/{self_user['id']}", headers=self.owner, json={"role": "officer"}).status_code,
        400,
    )
```

- [ ] **Step 2: Run the new test file to confirm failure**

Run: `python3 -m unittest backend/tests/test_auth_and_granular_rbac.py -v`  
Expected: FAIL with `ImportError: cannot import name 'create_auth_token' from 'backend.auth'`.

- [ ] **Step 3: Implement password hashing, HMAC tokens, schema migration, auth router, and granular RBAC guards**

1. In `backend/auth.py`:
   - Implement `hash_password`, `verify_password` (`PBKDF2-HMAC-SHA256`, 120,000 iterations), `create_auth_token`, `verify_auth_token` (URL-safe base64 JSON `{"sub": email, "exp": int}` + `.` + HMAC-SHA256 signature using `os.environ.get("UBND_AUTH_SECRET", "ubnd-civic-dev-hmac-secret-2026")`).
   - Add `private_repo_access`, `can_manage_docs`, `can_approve_doc_requests`, `can_manage_tasks` to `ActorContext`.
   - Update `get_actor`: check `CF-Access-Authenticated-User-Email` (when `UBND_TRUST_CF_ACCESS=1`), then `Authorization: Bearer` / `X-Auth-Token` / `ubnd_auth_token` cookie (strictly verified via `verify_auth_token` — never falling through on failure), then legacy `X-Actor-Email` / `ubnd_actor_email` when `UBND_REQUIRE_AUTH_TOKEN != "1"`.
2. In `backend/db.py`:
   - Add `_ensure_column(conn, table, column, ddl)` in `init_db()` for `users_rbac` (`password_hash`, `can_manage_docs`, `can_approve_doc_requests`, `can_manage_tasks`), backfill empty `password_hash` with `hash_password(DEFAULT_DEMO_PASSWORD)` (import or share stdlib helper without circular import), seed the 5 default personas per Spec §2.1, and add `serialize_rbac_user(row)`.
3. In `backend/schemas.py`, `backend/routers/auth_router.py`, `backend/main.py`, `backend/routers/workspace.py`, `backend/routers/docs_and_files.py`, and `backend/routers/ops_and_admin.py`:
   - Add `LoginRequest`, extend `UserCreateRequest` (`can_manage_docs`, `can_approve_doc_requests`, `can_manage_tasks`, `password: str = ""`) and `UserPatchRequest` (all optional fields: `private_repo_access`, `can_manage_docs`, `can_approve_doc_requests`, `can_manage_tasks`, `role`, `active`, `new_password`).
   - Mount `auth_router` in `backend/main.py`; strip `password_hash` everywhere via `serialize_rbac_user`; enforce `actor.can_manage_docs` / `actor.can_approve_doc_requests` in `docs_and_files.py`, `actor.can_manage_tasks` in `ops_and_admin.py` (`create_task` and `patch_task` when `req.remind` is true), and self-lockout/last-owner demotion protection (`400`) in `patch_rbac_user` & `delete_rbac_user`.

- [ ] **Step 4: Run full Backend test suite to verify new and existing RBAC tests pass**

Run: `python3 -m unittest discover -s backend/tests -p "test_*.py"`  
Expected: All existing 70 tests + new `test_auth_and_granular_rbac.py` PASS.

- [ ] **Step 5: Commit Task 1**

```bash
git add backend/
git commit -m "feat(backend): add PBKDF2/HMAC login auth and granular functional RBAC"
```

---

### Task 2: Unaccented Vietnamese Search (`legal_kb.py`) & Direct Document/File Streaming Endpoints

**Files:**
- Modify: `backend/services/legal_kb.py`
- Modify: `backend/db.py`
- Modify: `backend/schemas.py`
- Modify: `backend/services/ai_engine.py`
- Modify: `backend/routers/docs_and_files.py`
- Create: `backend/tests/test_vn_search_and_doc_viewer.py`

**Interfaces:**
- Consumes: `ActorContext`, `get_actor`, `enforce_dept_scope`, `can_manage_docs` from Task 1.
- Produces:
  - `backend/services/legal_kb.py`: `fold_vietnamese(text: str) -> str`, `has_vietnamese_diacritics(text: str) -> bool`
  - `backend/db.py`:
    - `serialize_official_doc(row: Mapping[str, Any]) -> dict[str, Any]` (excludes `attachment_blob`, includes `source_url`, `attachment_filename`, `attachment_mime`, `attachment_size`, `has_attachment: bool`)
    - `SESSION_STORE.add_file(..., raw_bytes: bytes = b"", mime_type: str = "application/octet-stream")` and `SESSION_STORE.get_file_blob(..., file_id: str) -> dict[str, Any] | None`
  - HTTP Endpoints in `backend/routers/docs_and_files.py`:
    - `GET /api/m04/documents/{doc_id}` -> serialized `OfficialDoc`
    - `PATCH /api/m04/documents/{doc_id}` (`PatchDocRequest { title?, summary?, content?, source_url?, status? }`) -> serialized `OfficialDoc`
    - `DELETE /api/m04/documents/{doc_id}` -> `{"deleted": True, "id": doc_id}`
    - `POST /api/m04/documents/{doc_id}/attachment` (multipart `file`) -> serialized `OfficialDoc`
    - `GET /api/m04/documents/{doc_id}/file` -> binary `Response` (`Content-Disposition: inline`)
    - `GET /api/m05/sessions/{session_id}/files/{file_id}/raw?department_id=...` -> binary `Response`

- [ ] **Step 1: Write failing tests for unaccented Vietnamese search, source URL validation, and binary file streaming**

Create `backend/tests/test_vn_search_and_doc_viewer.py` testing:
```python
def test_unaccented_vietnamese_queries_match_domains_without_off_topic_false_positives(self) -> None:
    nd30 = self.client.get("/api/m04/documents", params={"department_id": "VP", "q": "nghi dinh 30 van thu"}, headers=self.owner).json()["documents"]
    self.assertTrue(any("30/2020/NĐ-CP" in d["doc_number"] for d in nd30))

    land = self.client.get("/api/m04/documents", params={"department_id": "NNMT", "q": "luat dat dai hoa giai"}, headers=self.owner).json()["documents"]
    self.assertTrue(any("31/2024/QH15" in d["doc_number"] for d in land))

    waste = self.client.get("/api/m04/documents", params={"department_id": "NNMT", "q": "phan loai rac thai sinh hoat"}, headers=self.owner).json()["documents"]
    self.assertGreaterEqual(len(waste), 1)

    # Review Focus #1: ambiguous unaccented syllables ("pho", "bo") must NOT match off-topic queries
    off_topic = self.client.get("/api/m04/documents", params={"department_id": "VP", "q": "cach nau pho bo ngon"}, headers=self.owner).json()["documents"]
    self.assertEqual(off_topic, [])

def test_official_doc_source_url_validation_and_attachment_rbac(self) -> None:
    # Review Focus #4: reject javascript: scheme in source_url
    bad = self.client.post(
        "/api/m04/documents",
        headers=self.owner,
        json={
            "doc_number": "12/2026/QĐ",
            "title": "Văn bản kiểm tra URL",
            "tier": "dia_phuong",
            "department_id": "ALL",
            "source_url": "javascript:alert(1)",
            "content": "Nội dung kiểm thử an toàn URL.",
        },
    )
    self.assertIn(bad.status_code, (400, 422))

    # Create private NNMT doc + attach PDF -> NNMT officer without private_repo_access gets 403 on /file
    priv_doc = self.client.post(
        "/api/m04/documents",
        headers=self.owner,
        json={
            "doc_number": "NB-99/NNMT",
            "title": "Sổ địa chính nội bộ",
            "tier": "kho_rieng",
            "department_id": "NNMT",
            "source_url": "https://vbpl.vn/tw/Pages/home.aspx",
            "content": "Tài liệu địa chính lưu hành nội bộ.",
        },
    ).json()
    att = self.client.post(
        f"/api/m04/documents/{priv_doc['id']}/attachment",
        headers=self.owner,
        files={"file": ("so_dia_chinh.pdf", b"%PDF-1.4 sample pdf content", "application/pdf")},
    )
    self.assertEqual(att.status_code, 200)
    self.assertTrue(att.json()["has_attachment"])
    self.assertNotIn("attachment_blob", att.json())

    # Review Focus #3: unauthorized officer blocked from streaming private attachment
    self.assertEqual(self.client.get(f"/api/m04/documents/{priv_doc['id']}/file", headers=self.nnmt_officer).status_code, 403)
    ok_file = self.client.get(f"/api/m04/documents/{priv_doc['id']}/file", headers=self.owner)
    self.assertEqual(ok_file.status_code, 200)
    self.assertEqual(ok_file.headers["content-type"], "application/pdf")
    self.assertTrue(ok_file.content.startswith(b"%PDF-1.4"))

def test_session_raw_file_streaming_isolation_and_ram_wipe(self) -> None:
    up = self.client.post(
        "/api/m05/sessions/sess-view-1/upload?department_id=VP",
        headers=self.owner,
        files={"file": ("to_trinh.pdf", b"%PDF-1.4 session binary bytes", "application/pdf")},
    ).json()
    fid = up["files"][0]["file_id"]
    # Cross-user and cross-dept access denied
    self.assertEqual(
        self.client.get(f"/api/m05/sessions/sess-view-1/files/{fid}/raw?department_id=VP", headers=self.vp_officer).status_code,
        404,
    )
    raw_ok = self.client.get(f"/api/m05/sessions/sess-view-1/files/{fid}/raw?department_id=VP", headers=self.owner)
    self.assertEqual(raw_ok.status_code, 200)
    self.assertEqual(raw_ok.content, b"%PDF-1.4 session binary bytes")

    # Wipe session -> binary bytes purged from RAM
    self.client.delete("/api/sessions/sess-view-1?department_id=VP", headers=self.owner)
    self.assertEqual(
        self.client.get(f"/api/m05/sessions/sess-view-1/files/{fid}/raw?department_id=VP", headers=self.owner).status_code,
        404,
    )
```

- [ ] **Step 2: Run the new test file to confirm failure**

Run: `python3 -m unittest backend/tests/test_vn_search_and_doc_viewer.py -v`  
Expected: FAIL (`nd30` returns `[]` on unaccented query and `/attachment` / `/raw` return `404`/`405`).

- [ ] **Step 3: Implement `fold_vietnamese` search, `official_documents` source/attachment columns, and raw file streaming**

1. In `backend/services/legal_kb.py`:
   - Implement `fold_vietnamese(text: str) -> str` (`đ/Đ -> d/D`, `unicodedata.normalize("NFD", ...)`, drop `Mn` marks, lowercase) and `has_vietnamese_diacritics(text: str) -> bool`.
   - Precompute folded `VIETNAMESE_ADMIN_STOPWORDS`, folded `GENERIC_ADMIN_PHRASES`, `FOLDED_AMBIGUOUS_SYLLABLES` (`{"bo", "pho", "ban", "uy", "nam", "co", "so", "cap", "an", "vi", "don", "hanh", "chinh", "luat", "nghi", "dinh", "thong", "tu", "ngay", "thang", "nguoi", "viec", "nha", "nuoc"}`), and folded `CONCEPT_TRIGGERS`.
   - In `_score_single_query`, keep exact accented scoring untouched, and add folded scoring on `doc_number` (`+12.0` / `+8.0`), folded multi-word n-grams (`+8.0` trigram / `+4.5` bigram in title, `+3.5` / `+2.0` in summary/content), folded `CONCEPT_TRIGGERS`, and non-ambiguous folded tokens with `len >= 4` so unaccented domain queries exceed `min_score = 3.0` while `"cach nau pho bo ngon"` scores `0.0`.
2. In `backend/db.py` & `backend/schemas.py`:
   - Migrate `official_documents` (`source_url`, `attachment_filename`, `attachment_mime`, `attachment_size`, `attachment_blob`), backfill default `https://vbpl.vn/...` `source_url` for seeded docs when empty, validate `source_url` (`""` or `^https?://` via Pydantic validator on `CreateDocRequest`, `PatchDocRequest`, `DocUpdateReviewRequest`), and add `serialize_official_doc(row)`.
   - Extend `EphemeralSessionStore` (`_blobs` dictionary keyed by session key + `file_id`, cleared inside `wipe()`).
3. In `backend/routers/docs_and_files.py` & `backend/services/ai_engine.py`:
   - Add `GET /api/m04/documents/{doc_id}`, `PATCH /api/m04/documents/{doc_id}`, `DELETE /api/m04/documents/{doc_id}`, `POST /api/m04/documents/{doc_id}/attachment` (validating extension/size via `parse_uploaded_bytes` <= 10 MB), `GET /api/m04/documents/{doc_id}/file`, and `GET /api/m05/sessions/{session_id}/files/{file_id}/raw`.
   - Update `ai_engine.py` (`search_official_documents` & citation objects in `run_assistant_turn`) to serialize docs safely and include `id`, `source_url`, and `has_attachment` on each citation.

- [ ] **Step 4: Run full Backend test suite**

Run: `python3 -m unittest discover -s backend/tests -p "test_*.py"`  
Expected: All Backend tests PASS (70 existing + Task 1 + Task 2).

- [ ] **Step 5: Commit Task 2**

```bash
git add backend/
git commit -m "feat(backend): add unaccented Vietnamese search and direct document/file streaming"
```

---

### Task 3: Frontend Login (`/dang-nhap`), Auth Session Wiring & Granular RBAC Controls (`Shell`, `M04`, `M06`, `M07`)

**Files:**
- Create: `app/app/lib/vietnamese-search.ts`
- Modify: `app/app/lib/session.ts`
- Modify: `app/app/lib/api.ts`
- Modify: `app/app/lib/m06-m07-helpers.ts`
- Create: `app/app/routes/login.tsx`
- Modify: `app/app/routes.ts`
- Modify: `app/app/routes/workspace-layout.tsx`
- Modify: `app/app/components/layout/workspace-shell.tsx`
- Modify: `app/app/routes/m06-tasks.tsx`
- Modify: `app/app/routes/m07-admin.tsx`
- Create: `app/tests/auth-rbac-and-vnsearch.test.ts`

**Interfaces:**
- Consumes: `/api/auth/accounts`, `/api/auth/login`, `/api/auth/logout`, `/api/auth/me`, granular `RbacUser` fields from Task 1.
- Produces:
  - `app/app/lib/vietnamese-search.ts`:
    - `foldVietnamese(text: string): string`
    - `matchesVietnameseQuery(haystack: string, query: string): boolean`
    - `isSafeHttpUrl(url: string | null | undefined): boolean`
  - `app/app/lib/session.ts`:
    - `getActiveAuthToken(): string`, `setAuthSession(params: { token: string; actorEmail: string; tenantSlug: string }): void`, `clearAuthSession(): void`
    - `parseServerCookies(cookieHeader)` returns `{ actorEmail, tenantSlug, authToken }`
  - `app/app/lib/api.ts`:
    - Updated `RbacUser` (`can_manage_docs: boolean`, `can_approve_doc_requests: boolean`, `can_manage_tasks: boolean`), `OfficialDoc` (`source_url: string`, `attachment_filename: string`, `attachment_mime: string`, `attachment_size: number`, `has_attachment: boolean`), `CitationItem` (`id?: number | null`, `source_url?: string`, `has_attachment?: boolean`)
    - `fetchBinaryBlob(path: string, options?: { baseUrl?: string }): Promise<{ blob: Blob; contentType: string }>`
    - `uploadOfficialDocAttachment(docId: number, file: File): Promise<OfficialDoc>`

- [ ] **Step 1: Write failing Frontend unit tests in `app/tests/auth-rbac-and-vnsearch.test.ts`**

Create `app/tests/auth-rbac-and-vnsearch.test.ts` (using relative `.ts` imports so `node --experimental-strip-types --test` runs directly) testing:
```ts
test("foldVietnamese and matchesVietnameseQuery handle đ/Đ and multi-tone strings", () => {
  assert.equal(foldVietnamese("Nghị định 30/2020/NĐ-CP — Đất đai"), "nghi dinh 30/2020/nd-cp — dat dai");
  assert.equal(matchesVietnameseQuery("Luật Hộ tịch và Chứng thực tại Phường", "ho tich chung thuc"), true);
  assert.equal(matchesVietnameseQuery("Luật Đất đai", "ngan sach"), false);
});

test("isSafeHttpUrl allows http/https and rejects javascript/data schemes", () => {
  assert.equal(isSafeHttpUrl("https://vbpl.vn/tw/Pages/home.aspx"), true);
  assert.equal(isSafeHttpUrl("javascript:alert(1)"), false);
  assert.equal(isSafeHttpUrl("data:text/html,<script>alert(1)</script>"), false);
});

test("parseServerCookies extracts ubnd_auth_token and granular RBAC helpers evaluate permissions", () => {
  const parsed = parseServerCookies("ubnd_actor_email=canbo.vp%40ubnd.vn; ubnd_tenant_slug=default; ubnd_auth_token=tok.sig");
  assert.equal(parsed.authToken, "tok.sig");
  assert.equal(canManageOfficialDocs({ role: "officer", can_manage_docs: true }), true);
  assert.equal(canManageOfficialDocs({ role: "officer", can_manage_docs: false }), false);
  assert.equal(canManageOfficialDocs({ role: "owner", can_manage_docs: false }), true);
});
```

- [ ] **Step 2: Run Frontend tests to verify failure**

Run: `cd app && npm test`  
Expected: FAIL with `ERR_MODULE_NOT_FOUND` for `../app/lib/vietnamese-search.ts`.

- [ ] **Step 3: Implement `/dang-nhap` route, auth cookie/token plumbing, and granular RBAC UI in `WorkspaceShell`, `M06`, and `M07`**

1. Create `app/app/lib/vietnamese-search.ts`, update `app/app/lib/session.ts`, `app/app/lib/api.ts` (attach `Authorization: Bearer <token>` when `authToken` is present on SSR & client, implement `loginWithPassword`, `logoutSession`, `fetchBinaryBlob`, `uploadOfficialDocAttachment`), and add `canManageOfficialDocs`, `canApproveDocRequests`, `canManageDepartmentTasks` in `app/app/lib/m06-m07-helpers.ts`.
2. Create `app/app/routes/login.tsx` and register `route("dang-nhap", "routes/login.tsx")` in `app/app/routes.ts`:
   - Left hero panel in `#0C1E35` Sovereign Navy with `<CivicCrest />`, heading `"Hệ thống Trợ lý AI Hành chính Cấp Xã, Phường"`, Zero-Trust security summary; right form with Commune selector, Email, Password, show/hide toggle, submit button, and 5 one-click **Tài khoản mẫu đánh giá nhanh** cards (`Ubnd@2026`) showing each persona's exact permission badges.
3. Update `app/app/routes/workspace-layout.tsx` & `app/app/components/layout/workspace-shell.tsx`:
   - In `workspace-layout.tsx` `loader`: redirect to `/dang-nhap?next=...` when `authToken` cookie is missing or `/api/auth/me` returns `401`/`403` (clearing stale token cookie on `401`).
   - In `WorkspaceShell`: display active user's granular permission chips (`Quản lý kho VB`, `Duyệt đề nghị`, `Giao việc`, `Kho riêng`), keep Owner tenant switcher, and add **Đăng xuất** button (`logoutSession()` -> `navigate("/dang-nhap")`).
4. Update `app/app/routes/m06-tasks.tsx` & `app/app/routes/m07-admin.tsx`:
   - `m06-tasks.tsx`: gate **Giao nhiệm vụ mới** dialog & **Nhắc việc** button on `canManageDepartmentTasks(currentUser)` and add an accent-insensitive search input (`matchesVietnameseQuery` on `title`, `assignee`, `ref_doc_number`).
   - `m07-admin.tsx`: add switches for `can_manage_docs`, `can_approve_doc_requests`, `can_manage_tasks`, `private_repo_access`, `active`, password input when adding/resetting a user, disable self-lockout toggle on the logged-in Owner row, and add accent-insensitive search filtering on the Users and Audit Logs tabs.

- [ ] **Step 4: Run Frontend unit tests and TypeScript typecheck**

Run: `cd app && npm test && npm run typecheck`  
Expected: All tests PASS and `react-router typegen && tsc` exits `0`.

- [ ] **Step 5: Commit Task 3**

```bash
git add app/
git commit -m "feat(frontend): add /dang-nhap login flow, granular RBAC controls, and accent-insensitive filters"
```

---

### Task 4: Direct Document & File Viewer (`M01`, `M04`, `M05`) + Live Deployment Verification & CI/CD Sync

**Files:**
- Create: `app/app/components/workspace/document-viewer-dialog.tsx`
- Modify: `app/app/routes/m01-assistant.tsx`
- Modify: `app/app/routes/m04-official-docs.tsx`
- Modify: `app/app/routes/m05-doc-session.tsx`
- Modify: `deploy/scripts/verify-live-deployment.py`
- Modify: `backend/tests/test_live_verify.py`

**Interfaces:**
- Consumes: `fetchBinaryBlob`, `uploadOfficialDocAttachment`, `isSafeHttpUrl`, `canManageOfficialDocs`, `canApproveDocRequests` from Task 3; `/api/m04/documents/{id}`, `/api/m04/documents/{id}/file`, `/api/m05/sessions/{sid}/files/{fid}/raw` from Task 2.
- Produces:
  - `app/app/components/workspace/document-viewer-dialog.tsx`:
    - `DirectDocumentViewerDialog` accepting `open: boolean`, `onOpenChange: (open: boolean) => void`, and discriminated `target: { kind: "official"; doc: OfficialDoc } | { kind: "session"; sessionId: string; departmentId: DepartmentId; file: SessionFileItem } | null`.

- [ ] **Step 1: Write failing live-verifier test for `/api/auth/login` and unaccented search in `backend/tests/test_live_verify.py`**

Extend `BackendHandler` (`do_POST` for `/api/auth/login` returning `{"token": "mock.tok", "user": {"email": "tsh.co@tshorg.vn"}}`) and `test_live_verify.py` to assert `verify_deployment` checks `backend_auth_login == "PASS"` and `backend_unaccented_search == "PASS"`.

- [ ] **Step 2: Run `test_live_verify.py` to confirm failure**

Run: `python3 -m unittest backend/tests/test_live_verify.py -v`  
Expected: FAIL (`KeyError: 'backend_auth_login'`).

- [ ] **Step 3: Implement `<DirectDocumentViewerDialog>`, integrate across `M01`/`M04`/`M05`, and update `verify-live-deployment.py`**

1. Create `app/app/components/workspace/document-viewer-dialog.tsx`:
   - Fetches binary content via `fetchBinaryBlob` when viewing a `.pdf` or downloading an original file; creates `URL.createObjectURL(blob)` in `useEffect` and revokes it in cleanup to prevent memory leaks.
   - Renders inline `<iframe title={...} src={blobUrl} className="h-[68vh] w-full rounded-md border" />` for PDFs, `<DocumentPaperSheet>` / `<FormattedMarkdown>` for `.docx`/`.md`/`.txt`/`.csv`/`.json` and official legal text, a **Tải tệp gốc** button, and a **Mở nguồn văn bản gốc ↗** external link button whenever `isSafeHttpUrl(source_url)` is true.
2. Integrate viewer & delegated document management:
   - `app/app/routes/m04-official-docs.tsx`: unlock **Bổ sung văn bản**, **Đính kèm tệp gốc (.pdf/.docx/...)**, **Cập nhật link nguồn**, and **Xóa** when `canManageOfficialDocs(currentUser)` is true; unlock **Duyệt / Từ chối** tab actions when `canApproveDocRequests(currentUser)` is true; replace plain text dialog with `<DirectDocumentViewerDialog>` + external source badge on cards; update search placeholder to note support for unaccented Vietnamese (`VD: nghi dinh 30, dat dai, ho tich`).
   - `app/app/routes/m01-assistant.tsx`: add **Xem trực tiếp** button on each uploaded session file chip, and make citation badges open `<DirectDocumentViewerDialog>` (loading `/api/m04/documents/{citation.id}` or `/api/m04/documents?q=...`) with full text + **Mở nguồn văn bản gốc ↗**.
   - `app/app/routes/m05-doc-session.tsx`: add **Xem trực tiếp** button on each uploaded file row in the session dossier list opening `<DirectDocumentViewerDialog>`.
3. Update `deploy/scripts/verify-live-deployment.py`:
   - Add check for `POST <be>/api/auth/login` (`tsh.co@tshorg.vn` / `Ubnd@2026`) and `GET <be>/api/m04/documents?department_id=VP&q=nghi+dinh+30` using the returned Bearer token (`backend_auth_login: "PASS"`, `backend_unaccented_search: "PASS"`).

- [ ] **Step 4: Run full Backend tests, Frontend tests, TypeScript check, and production SSR build**

Run: `python3 -m unittest discover -s backend/tests -p "test_*.py" && (cd app && npm test && npm run typecheck && npm run build)`  
Expected: All Backend unit tests PASS, all Frontend unit tests PASS, `tsc` exits `0`, and `react-router build` succeeds cleanly.

- [ ] **Step 5: Commit Task 4 and sync/deploy via `split-and-push-repos.sh` once approved for live push**

```bash
git add app/ backend/ deploy/ docs/
git commit -m "feat: add direct document/file viewer across M01/M04/M05 and live auth/search checks"
```
(When deploying to live Render & Vercel at branch completion: run `bash deploy/scripts/split-and-push-repos.sh --push`, wait for GitHub Actions runs on `ubnd-ai-backend` and `ubnd-ai-frontend` to complete, and run `python3 deploy/scripts/verify-live-deployment.py`.)
