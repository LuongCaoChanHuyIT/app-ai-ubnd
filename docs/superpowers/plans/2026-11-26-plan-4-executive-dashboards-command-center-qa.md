# Digital Ward Workspace (Plan 4: Socio-Economic KPIs, Executive Command Center, Officer Workload & Dual-Repo Release) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Complete the `ĐIỀU HÀNH` executive suite (`/dashboard/kinh-te-xa-hoi`, `/dieu-hanh`, `/dieu-hanh/can-bo`, `/admin/phan-anh`, `/admin/lich-hop`), unlock all 18 live Sidebar navigation items, run full cross-agency security & accessibility/WIG verification, and sync the standalone `ubnd-ai-frontend` and `ubnd-ai-backend` repositories cleanly.

**Architecture:** Seed and expose 32 realistic ward socio-economic indicators across 6 canonical groups (`#kinh-te` through `#xay-dung-dang`), citizen field feedbacks with normalized ward SVG hotspot coordinates, and ward meetings in SQLite. Compute `/dieu-hanh` North Star KPIs, 30-day SLA trend, pipeline funnel, field volume, agency/department comparison matrices, AI Executive Summary, and `/dieu-hanh/can-bo` workload rankings directly from live SQLite operational tables (`tasks`, `incoming_documents`, `outgoing_documents`, `citizen_feedbacks`, `ward_meetings`, `users_rbac`). Render `/dieu-hanh` charts with `recharts` and an interactive self-contained SVG Ward Hotspot Map (zero external map-tile network calls or SSR window crashes).

**Tech Stack:** Python 3.12+, FastAPI, SQLite, React 19.3, React Router v8.5 SSR, `recharts`, Tailwind CSS v4, TypeScript.

**Spec:** `docs/superpowers/specs/2026-11-26-digital-ward-workspace-18-routes-design.md`

## Global Constraints

- Zero external tile-server dependencies (`tile.openstreetmap.org`, Leaflet DOM-only globals) so SSR (`react-router build` & `react-router-serve`) renders 100% cleanly offline and under strict CSP.
- All 18 Sidebar items (`17` standard + `#18 Tích hợp & Hệ thống` for `ward_admin`/`super_admin`) MUST be live and enabled in `WorkspaceShell` upon Plan 4 completion with zero placeholder screens.
- Unused legacy route files (`m01-assistant.tsx` .. `m07-admin.tsx` if superseded) must either be cleanly removed or kept free of dead imports while `ui-design-a11y.test.ts` enforces WCAG 2.2 / WIG invariants across every active route in `app/app/routes/`.
- Standalone split directories `ubnd-ai-frontend/` and `ubnd-ai-backend/` (and root `ubnd-ai-backend/requirements.txt`) must be synced without leaking `.db`, `.venv`, `node_modules`, or secrets.

## Review Focus

- **Division-by-zero or empty-tenant crash on `/dieu-hanh` and `/dieu-hanh/can-bo`:** A freshly cloned ward tenant (`POST /api/m07/clone-tenant` / `/admin/to-chuc`) with zero tasks or feedbacks must return finite numeric KPIs (`0` / `100%`), empty-safe chart series, and valid AI Executive Summary without `ZeroDivisionError` or `NaN` in JSON. (Tested in Task 1)
- **Cross-agency task/confidentiality leak in `/dieu-hanh/can-bo` or `/dashboard/kinh-te-xa-hoi` task widget:** Non-admin `UBND` officers viewing workload or task summaries must only aggregate non-secret metrics within their authorized agency scope (`UBND`), whereas `ward_admin`/`super_admin` sees all 3 agencies (`UBND`, `DU`, `UBMTTQ`) in the `So sánh cơ quan` matrix. (Tested in Task 1)
- **SSR hydration / window-measurement crash in `recharts` or SVG Hotspot Map on `/dieu-hanh`:** Chart containers and fullscreen hotspot modal must render deterministically during SSR without accessing `window` during initial render. (Tested in Task 3 & Task 4)
- **Socio-economic indicator count or anchor mismatch on `/dashboard/kinh-te-xa-hoi`:** Must expose all 6 anchor groups (`#kinh-te`, `#van-hoa-xa-hoi`, `#moi-truong-do-thi`, `#cai-cach-hanh-chinh`, `#quoc-phong-an-ninh`, `#xay-dung-dang`), 32 quantitative indicators with `vuot_ke_hoach | dat_ke_hoach | dang_thuc_hien | chua_co_so_lieu` badges, and the City comparison table. (Tested in Task 1 & Task 2)
- **Standalone export drift (`ubnd-ai-frontend` / `ubnd-ai-backend`) missing new routers or components:** Running backend import/test check and frontend build check against the synced standalone directories must pass with zero missing modules. (Tested in Task 4)

---

## File Structure

- Create: `backend/routers/executive_ops.py` — `/api/dieu-hanh/kinh-te-xa-hoi` (32 indicators, 6 hero KPIs, city comparison, task directive summary, `PATCH` indicator update for leaders/admins), `/api/dieu-hanh/trung-tam` (`?period=today|7d|30d|quarter`, AI Executive Summary refresh, live alerts, 6 North Star KPIs, hotspot points, 30d SLA trend, funnel, field volume, status distribution, agency matrix, department performance matrix, top workload officers, trending feedbacks, upcoming meetings), `/api/dieu-hanh/can-bo` (`?q=&department_id=&sort=`), and `/api/dieu-hanh/phan-anh` + `/api/dieu-hanh/lich-hop` CRUD.
- Modify: `backend/db.py`, `backend/schemas.py`, `backend/main.py` — Seed 32 realistic ward socio-economic indicators, citizen feedbacks across ward neighborhoods (`Khu phố 1`..`Khu phố 6`), and upcoming meetings (`init_db` idempotent seeders so cloned tenants also get valid structure), and mount `executive_ops_router`.
- Create: `app/app/components/executive/ward-hotspot-map.tsx` — Accessible interactive SVG Ward Hotspot Map with severity cluster pins (`Khẩn`, `Cao`, `Trung bình`, `Thấp`), neighborhood boundaries, detail tooltip, and fullscreen Dialog.
- Create: `app/app/routes/exec-kt-xh.tsx` (`/dashboard/kinh-te-xa-hoi`), `app/app/routes/exec-command-center.tsx` (`/dieu-hanh`), `app/app/routes/exec-officer-workload.tsx` (`/dieu-hanh/can-bo`), `app/app/routes/exec-feedbacks.tsx` (`/admin/phan-anh`), `app/app/routes/exec-meetings.tsx` (`/admin/lich-hop`).
- Modify: `app/app/lib/api.ts`, `app/app/components/layout/workspace-shell.tsx`, `app/app/routes.ts` — Unlock all 18 Sidebar items in `WorkspaceShell` and wire all `ĐIỀU HÀNH` routes.
- Create: `backend/tests/test_plan4_executive_dashboards.py`, `app/tests/plan4-executive-and-18-routes.test.ts` & Modify: `app/tests/ui-design-a11y.test.ts`.

---

### Task 1: Socio-Economic 32-Indicator, Command Center, Citizen Feedback, Meetings & Officer Workload Backend API (`backend/routers/executive_ops.py`)

**Files:**
- Modify: `backend/db.py`
- Modify: `backend/schemas.py`
- Create: `backend/routers/executive_ops.py`
- Modify: `backend/main.py`
- Create: `backend/tests/test_plan4_executive_dashboards.py`

**Interfaces:**
- Consumes: `tasks`, `incoming_documents`, `outgoing_documents`, `agencies`, `departments`, `users_rbac`, `assert_agency_and_security_access`.
- Produces HTTP endpoints:
  - `GET /api/dieu-hanh/kinh-te-xa-hoi` (`?scope=dept|mine&direction=assigned|received`) & `PATCH /api/dieu-hanh/kinh-te-xa-hoi/{indicator_id}`
  - `GET /api/dieu-hanh/trung-tam?period=today|7d|30d|quarter` & `POST /api/dieu-hanh/trung-tam/ai-briefing`
  - `GET /api/dieu-hanh/can-bo?q=&department_id=&sort=overdue_desc|workload_desc|sla_asc`
  - `GET /api/dieu-hanh/phan-anh`, `POST /api/dieu-hanh/phan-anh`, `PATCH /api/dieu-hanh/phan-anh/{fb_id}`
  - `GET /api/dieu-hanh/lich-hop`, `POST /api/dieu-hanh/lich-hop`

- [ ] **Step 1: Write failing tests for 32 KT-XH indicators, Command Center KPIs/matrices, empty-cloned-tenant safety, and cross-agency scoping**

Create `backend/tests/test_plan4_executive_dashboards.py` testing:
1. `test_kt_xh_endpoint_returns_32_indicators_six_groups_six_hero_kpis_and_city_comparison`: asserts total indicators `== 32`, all 6 group slugs (`kinh-te`, `van-hoa-xa-hoi`, `moi-truong-do-thi`, `cai-cach-hanh-chinh`, `quoc-phong-an-ninh`, `xay-dung-dang`) present, 4 status counters sum cleanly, and `agency_leader`/`super_admin` can update an indicator while `specialist` gets `403`.
2. `test_command_center_and_officer_workload_handle_fresh_cloned_tenant_without_nan_or_zero_division`: clones a brand-new ward tenant, queries `/api/dieu-hanh/trung-tam?period=30d` and `/api/dieu-hanh/can-bo` under that tenant, and asserts `200 OK`, finite numbers, 6 North Star KPIs, AI briefing string, and `UBND` officer scope isolation.

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m unittest backend/tests/test_plan4_executive_dashboards.py -v`  
Expected: FAIL (`404 Not Found` on `/api/dieu-hanh/kinh-te-xa-hoi`).

- [ ] **Step 3: Seed 32 indicators, hotspots, and meetings in `backend/db.py` and implement `executive_ops.py`**

Add realistic 32-indicator seed data (matching budget collection, public investment disbursement, BHXH, BHYT, on-time dossier rate, GRDP, and 6 sectoral groups + city comparison rows), neighborhood hotspot feedbacks, and ward meetings in `init_db`, implement `backend/routers/executive_ops.py` with zero-safe division and AI/deterministic executive summary synthesis, and register in `backend/main.py`.

- [ ] **Step 4: Run tests to verify GREEN**

Run: `.venv/bin/python -m unittest backend/tests/test_plan4_executive_dashboards.py -v && .venv/bin/python -m unittest discover -s backend/tests -p "test_*.py"`  
Expected: All Backend tests PASS.

- [ ] **Step 5: Commit Task 1**

```bash
git add backend/db.py backend/schemas.py backend/routers/executive_ops.py backend/main.py backend/tests/test_plan4_executive_dashboards.py
git commit -m "feat(dieu-hanh-api): add 32 KT-XH indicators, executive command center, hotspots, meetings, and workload APIs"
```

---

### Task 2: Socio-Economic Dashboard (`/dashboard/kinh-te-xa-hoi`) & Officer Workload Tracker (`/dieu-hanh/can-bo`)

**Files:**
- Create: `app/app/routes/exec-kt-xh.tsx`
- Create: `app/app/routes/exec-officer-workload.tsx`
- Modify: `app/app/lib/api.ts`
- Modify: `app/app/routes.ts`
- Create: `app/tests/plan4-executive-and-18-routes.test.ts`

**Interfaces:**
- Consumes: `/api/dieu-hanh/kinh-te-xa-hoi` and `/api/dieu-hanh/can-bo` from Task 1.
- Produces:
  - `/dashboard/kinh-te-xa-hoi`: 32-indicator overview bar + 4 status cards (`Vượt kế hoạch`, `Đạt kế hoạch`, `Đang thực hiện`, `Chưa có số liệu`), 6 Hero KPI cards with `<Progress aria-label=...>`, 6 sticky anchor tabs (`#kinh-te` .. `#xay-dung-dang`) with expandable indicator rows, `So sánh với Thành phố` table with cumulative-methodology note, and `Chỉ đạo, điều hành (Nhiệm vụ)` dual pill filter linking to `/van-ban/cong-viec`.
  - `/dieu-hanh/can-bo`: 4 clickable KPI filter cards (`TỔNG CÁN BỘ`, `CÓ VIỆC QUÁ HẠN`, `QUÁ TẢI (≥12 VIỆC)`, `ĐÚNG HẠN TB (30D)`), search + department + sort toolbar, and `Thẻ` (Card Grid) | `Bảng` (8 exact columns: `CÁN BỘ`, `PHÒNG`, `CƠ QUAN`, `ĐANG ÔM`, `QUÁ HẠN`, `SLA`, `TUẦN`, `TRẠNG THÁI`) toggle.

- [ ] **Step 1: Write failing frontend tests for `/dashboard/kinh-te-xa-hoi` 6 anchors & `/dieu-hanh/can-bo` Card/Table toggle**

Create `app/tests/plan4-executive-and-18-routes.test.ts` asserting all 6 `#` anchors, 4 status badges, City comparison section, and all 8 officer workload columns + `Thẻ`/`Bảng` view toggle exist and satisfy WIG/WCAG rules.

- [ ] **Step 2: Run test to verify it fails**

Run: `npm --prefix app test`  
Expected: FAIL (`ENOENT` on `exec-kt-xh.tsx`).

- [ ] **Step 3: Implement `exec-kt-xh.tsx` and `exec-officer-workload.tsx` and wire in `app/app/routes.ts`**

Build both routes with `tabular-nums`, accessible `<Progress aria-label=...>`, disclosure rows, and `useDeferredValue` search filtering.

- [ ] **Step 4: Run Frontend tests & typecheck**

Run: `npm --prefix app test && npm --prefix app run typecheck`  
Expected: PASS.

- [ ] **Step 5: Commit Task 2**

```bash
git add app/
git commit -m "feat(dieu-hanh-ui): add 32-indicator socio-economic dashboard and card/table officer workload monitor"
```

---

### Task 3: Executive Command Center (`/dieu-hanh`), Interactive SVG Ward Hotspot Map, `/admin/phan-anh` & `/admin/lich-hop` + Unlock All 18 Sidebar Items

**Files:**
- Create: `app/app/components/executive/ward-hotspot-map.tsx`
- Create: `app/app/routes/exec-command-center.tsx`
- Create: `app/app/routes/exec-feedbacks.tsx`
- Create: `app/app/routes/exec-meetings.tsx`
- Modify: `app/app/components/layout/workspace-shell.tsx`
- Modify: `app/app/routes.ts`
- Modify: `app/tests/plan4-executive-and-18-routes.test.ts`

**Interfaces:**
- Consumes: `/api/dieu-hanh/trung-tam*`, `/api/dieu-hanh/phan-anh*`, `/api/dieu-hanh/lich-hop*` from Task 1.
- Produces:
  - `WardHotspotMap`: SSR-safe interactive SVG neighborhood map with severity filter, clickable hotspot pins (`Khẩn`, `Cao`, `Trung bình`, `Thấp`), and `Mở toàn màn hình` Dialog.
  - `/dieu-hanh`: Period filter (`Hôm nay | 7 ngày | 30 ngày | Quý`), `AI TÓM TẮT ĐIỀU HÀNH` card with regenerate button, `CẢNH BÁO TRỰC TIẾP` alert strip, 6 North Star KPIs, `WardHotspotMap` + 4 SSR-safe visual/Recharts analytics widgets (`Xu hướng tỷ lệ đúng hạn`, `Funnel hồ sơ`, `Khối lượng hồ sơ theo lĩnh vực`, `Phân bố trạng thái hồ sơ`), `So sánh cơ quan` & `So sánh phòng ban` matrices, `Cán bộ tải nhiều việc`, `Phản ánh nóng`, and `Phiên họp sắp tới`.
  - `/admin/phan-anh` & `/admin/lich-hop` operational management views.
  - Unlocks all 18 items (`17` general + `#18 Tích hợp & Hệ thống` for admins) in `WorkspaceShell`.

- [ ] **Step 1: Write failing tests for Command Center 6 KPIs, SSR-safe `WardHotspotMap`, `/admin/phan-anh`, `/admin/lich-hop`, and all 18 live Sidebar items**

Extend `app/tests/plan4-executive-and-18-routes.test.ts` verifying `WardHotspotMap` uses zero external tile URLs, `exec-command-center.tsx` renders all 6 North Star KPIs + both comparison matrices, and `WorkspaceShell` enables all 17 general items + item #18 (`/admin/tich-hop`) for admins with every single `href` backed by a registered route in `app/app/routes.ts`.

- [ ] **Step 2: Run test to verify it fails**

Run: `npm --prefix app test`  
Expected: FAIL (`ENOENT` on `ward-hotspot-map.tsx`).

- [ ] **Step 3: Implement `ward-hotspot-map.tsx`, `exec-command-center.tsx`, `exec-feedbacks.tsx`, `exec-meetings.tsx`, and unlock all 18 Sidebar items**

Implement all components and routes cleanly (guarding any client-only `ResponsiveContainer` width measurement behind mounted state or fixed viewBox/SVG chart primitives so SSR HTML renders cleanly with zero hydration mismatch), register in `app/app/routes.ts`, and enable all 18 items in `WorkspaceShell`.

- [ ] **Step 4: Run Frontend tests, typecheck, and SSR build**

Run: `npm --prefix app test && npm --prefix app run typecheck && npm --prefix app run build`  
Expected: PASS and `react-router build` exits `0`.

- [ ] **Step 5: Commit Task 3**

```bash
git add app/
git commit -m "feat(command-center): add /dieu-hanh command center, SVG hotspot map, feedback/meeting views, and unlock all 18 routes"
```

---

### Task 4: Full-Suite WIG/WCAG Audit, Legacy Cleanup & Standalone Dual-Repo Sync (`ubnd-ai-frontend` & `ubnd-ai-backend`)

**Files:**
- Modify: `app/tests/ui-design-a11y.test.ts`
- Modify: `deploy/standalone-backend/requirements.txt` (if present) / `ubnd-ai-backend/` & `ubnd-ai-frontend/` local export sync via `rsync` (without pushing to remote unless requested)
- Modify: `backend/tests/test_wave28_standalone_ci_and_clean_build_test.py` (verify compatibility if tracked/present)

**Interfaces:**
- Consumes: All Backend & Frontend modules from Plans 1–4.
- Produces: 100% green Backend unittest suite, Frontend `node --test` suite, TypeScript `typecheck`, `react-router build`, and synced `ubnd-ai-frontend/` + `ubnd-ai-backend/` directories verified clean of `.db`/`.venv`/`node_modules` artifacts.

- [ ] **Step 1: Update `ui-design-a11y.test.ts` to audit EVERY route in `app/app/routes/*.tsx` for WIG/WCAG 2.2 invariants and run to spot any violations**

Update `app/tests/ui-design-a11y.test.ts` so every canonical route file in `app/app/routes/` is checked for zero `transition-all`, zero ASCII `...` in UI literals, explicit `<button type>`, labeled `<Input>`/`<Textarea>`, `rel="noopener"` on external links, `tabular-nums` on KPI/table views, and `prefers-reduced-motion`.

- [ ] **Step 2: Run full Frontend + Backend test suites to catch any violation (or confirm failure if any route missed an invariant)**

Run: `npm --prefix app test && .venv/bin/python -m unittest discover -s backend/tests -p "test_*.py"`  
Expected: Identify and fix any remaining WIG/a11y or test assertion mismatch until 100% PASS.

- [ ] **Step 3: Sync `app/` -> `ubnd-ai-frontend/` and `backend/` -> `ubnd-ai-backend/` locally (excluding `.git`, `node_modules`, `.venv`, `*.db*`) and verify standalone builds/imports**

Sync local standalone export folders cleanly (do NOT `git push` to remote without explicit user instruction per `executing-plans` stop rules!) and run standalone import + build checks.

- [ ] **Step 4: Run complete end-to-end verification across monorepo Backend, Frontend tests, TypeScript typecheck, and SSR build**

Run: `.venv/bin/python -m unittest discover -s backend/tests -p "test_*.py" && npm --prefix app test && npm --prefix app run typecheck && npm --prefix app run build`  
Expected: 0 failures across all Backend tests, 0 failures across all Frontend tests, `typecheck` exit `0`, `build` exit `0`.

- [ ] **Step 5: Commit Task 4**

```bash
git add app/ backend/ deploy/ docs/
git commit -m "chore(qa,release): enforce WIG/WCAG invariants across all 18 routes and verify full-stack production build"
```
