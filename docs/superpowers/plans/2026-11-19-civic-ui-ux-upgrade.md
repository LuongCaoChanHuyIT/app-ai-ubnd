# Nâng Cấp Giao Diện UI/UX "Hành Chính Công Chuẩn Mực" Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Upgrade the entire `ubnd-ai-frontend` (`app/`) visual identity, component composition, accessibility, View Transitions, and LCP performance into a refined Vietnamese Civic Executive interface ("Hành Chính Công Chuẩn Mực") across `WorkspaceShell`, `/hello-check`, and all 7 operational modules (`M01`–`M07`), verified by automated guidelines/a11y tests and live browser inspection, then deployed to `https://ubnd-ai-frontend.vercel.app`.

**Architecture:** Establish a custom 5-token civic palette (`#0C1E35` Sovereign Navy, `#1B4D89` Civic Cobalt, `#B45309` Lacquer Bronze, `#F6F7F9`/`#FCFBF7` Archival Paper, `#0F172A` Ink Slate), Vietnamese-first typography (`Be Vietnam Pro` + `Noto Serif`), and React 19.3 `<ViewTransition>` + `prefers-reduced-motion` CSS recipes in `app.css` & `root.tsx`. Extract reusable compound components (`CivicCrest`, `ModuleSurface`, and `DocumentPaperSheet` for Nghị định `30/2020/NĐ-CP` A4 administrative previews) following `vercel-composition-patterns`, apply full `web-design-guidelines` + `a11y-debugging` compliance across `WorkspaceShell` and `M01`–`M07`, and verify via unit tests + browser LCP/a11y inspection.

**Tech Stack:** React `19.3` (`<ViewTransition>`), React Router `v8.5` (`<Link viewTransition>`), Tailwind CSS `v4`, `shadcn/ui`, TypeScript `5.9`, Node.js `--test`, Chrome DevTools / Browser verification.

**Spec:** `docs/superpowers/specs/2026-11-19-civic-ui-ux-upgrade-design.md`

## Global Constraints

- Preserve 100% of existing API endpoints, URL query parameters (`?dept=`, `?tab=`, `?newTask=1`, etc.), RBAC guards, and all existing unit tests (`app/tests/*.test.ts`).
- Core civic theme hex tokens MUST be defined in `app/app/app.css` (`--civic-navy: #0C1E35`, `--civic-cobalt: #1B4D89`, `--civic-bronze: #B45309`, `--civic-paper: #FCFBF7`, `--background: #F6F7F9`).
- Remove unused `@import "@fontsource-variable/geist"` from `app/app/app.css` to eliminate dead font payload and load `Be Vietnam Pro` + `Noto Serif` with `display=swap` in `app/app/root.tsx`.
- Every icon-only `<Button>` or `<button>` MUST carry an explicit Vietnamese `aria-label`; decorative icons inside labeled links/buttons MUST set `aria-hidden="true"`.
- `WorkspaceShell` MUST provide a keyboard skip link (`href="#main-workspace"`) targeting `<main id="main-workspace" tabIndex={-1}>`, and active navigation links MUST set `aria-current="page"`.
- Never use `transition-all` / `transition: all`; honor `@media (prefers-reduced-motion: reduce)` for all View Transitions and CSS animations.
- Numeric counters, scores, file sizes, latencies, and KPI badges MUST apply `tabular-nums`.
- User-facing placeholders and loading labels in modified routes MUST use typographic ellipsis `…` instead of ASCII `...`, and `root.tsx` `ErrorBoundary` MUST present actionable Vietnamese copy.

## Review Focus

- Mounting two `<ViewTransition>` boundaries with the same `name` simultaneously (e.g., rendering `sidebarContent` inside both desktop `<aside>` and mobile `<SheetContent>` at the same time) breaks React's shared-element View Transition — `sidebarContent` MUST only attach `name="sidebar-active-pill"` on the desktop sidebar instance (`variant="desktop"` vs `"mobile"`), never duplicating named VTs.
- Parsing raw ND30 plain-text/Markdown drafts in `DocumentPaperSheet` when the user edits freeform text without a standard header block must gracefully render the full body on archival paper without dropping lines or crashing on empty strings.
- Keyboard-only navigation (`Tab` from top of document) must surface a visible skip link (`Chuyển tới nội dung chính`) that moves focus to `#main-workspace` without being covered by the sticky top header (`scroll-mt-20`).
- `prefers-reduced-motion: reduce` users must experience zero sliding/scaling animations (`animation-duration: 0s !important` on `::view-transition-*`).
- Syncing the upgraded Frontend must update `LuongCaoChanHuyIT/ubnd-ai-frontend`, the local clone `/home/fedora/Documents/UBND-AI-Support/ubnd-ai-frontend`, AND the live Vercel deployment (`https://ubnd-ai-frontend.vercel.app`).

---

### Task 1: Civic Theme Tokens, LCP Font Optimization, View Transition CSS & Vietnamese Root Shell

**Files:**
- Modify: `app/app/app.css:1-131`
- Modify: `app/app/root.tsx:1-76`
- Create: `app/tests/ui-design-a11y.test.ts`

**Interfaces:**
- Consumes: Google Fonts `Be Vietnam Pro` & `Noto Serif` (`display=swap`)
- Produces:
  - CSS variables `--civic-navy`, `--civic-cobalt`, `--civic-bronze`, `--civic-paper`, `--font-sans`, `--font-serif` in `app/app/app.css`
  - View Transition classes `.fade-in`, `.fade-out`, `.slide-up`, `.slide-down`, `.nav-active-pill`, `persistent-nav` isolation, live root rules, and `@media (prefers-reduced-motion: reduce)` reset in `app/app/app.css`
  - `<meta name="theme-color" content="#0C1E35" />` and Vietnamese `ErrorBoundary` in `app/app/root.tsx`

- [ ] **Step 1: Write failing theme, LCP & root accessibility tests in `app/tests/ui-design-a11y.test.ts`**

Assert against `app/app/app.css` and `app/app/root.tsx`:
1. `app.css` does NOT import `@fontsource-variable/geist` (eliminates unused font bundle), defines `#0C1E35`, `#1B4D89`, `#B45309`, `#FCFBF7`, `--font-serif`, `.nav-active-pill`, and `@media (prefers-reduced-motion: reduce)`.
2. `app.css` does NOT contain `transition: all`.
3. `root.tsx` loads `Be+Vietnam+Pro` and `Noto+Serif` with `display=swap`, sets `<meta name="theme-color" content="#0C1E35" />`, and `ErrorBoundary` renders Vietnamese recovery copy (no `"Oops!"` or `"An unexpected error occurred."`).

- [ ] **Step 2: Run Frontend tests to verify failure**

Run: `cd app && npm test`
Expected: FAIL (`AssertionError` on `@fontsource-variable/geist` and missing civic tokens).

- [ ] **Step 3: Update `app/app/app.css` and `app/app/root.tsx`**

- In `app/app/app.css`:
  - Remove `@import "@fontsource-variable/geist";`.
  - Configure `--font-sans: "Be Vietnam Pro", ui-sans-serif, system-ui, sans-serif` and `--font-serif: "Noto Serif", "Times New Roman", Georgia, serif`.
  - Map `--primary` to `#1B4D89` (Civic Cobalt), `--background` to `#F6F7F9`, `--sidebar` to `#0C1E35` (Sovereign Navy), `--ring` to `#1B4D89`, plus `--civic-navy`, `--civic-cobalt`, `--civic-bronze`, `--civic-paper`.
  - Add `.nd30-paper-sheet` archival bond-paper surface styling, `touch-action: manipulation` on interactive controls, live-root + `.fade-in`/`.slide-up`/`.nav-active-pill` View Transition rules, and `@media (prefers-reduced-motion: reduce)` zero-duration override.
- In `app/app/root.tsx`:
  - Load `Be Vietnam Pro` (`400;500;600;700`) and `Noto Serif` (`400;600;700`) via preconnected Google Fonts stylesheet with `display=swap`.
  - Add `<meta name="theme-color" content="#0C1E35" />`.
  - Replace English `ErrorBoundary` with a clean Vietnamese administrative error card including a link back to `/`.

- [ ] **Step 4: Run Frontend tests & typecheck to verify GREEN**

Run: `cd app && npm test && npm run typecheck`
Expected: 100% PASS.

- [ ] **Step 5: Commit Task 1**

```bash
git add app/app/app.css app/app/root.tsx app/tests/ui-design-a11y.test.ts
git commit -m "feat(ui): establish Vietnamese civic token system, View Transition CSS, and LCP font setup"
```

---

### Task 2: Compound Workspace Primitives (`CivicCrest`, `ModuleSurface`, `DocumentPaperSheet`), `WorkspaceShell` A11y & `/hello-check`

**Files:**
- Create: `app/app/components/workspace/civic-crest.tsx`
- Create: `app/app/components/workspace/module-surface.tsx`
- Create: `app/app/components/workspace/nd30-paper.tsx`
- Create: `app/app/lib/nd30-paper-helpers.ts`
- Modify: `app/app/components/layout/workspace-shell.tsx`
- Modify: `app/app/routes/home.tsx`
- Modify: `app/tests/ui-design-a11y.test.ts`

**Interfaces:**
- Consumes: Civic CSS tokens & `.nav-active-pill` from Task 1
- Produces:
  - `CivicCrest({ className?: string })` in `app/app/components/workspace/civic-crest.tsx`
  - Compound `ModuleHeader` (`Root`, `Eyebrow`, `Title`, `Description`, `Actions`), `MetricStrip` (`Root`, `Item`), and `EmptyStatePanel` in `app/app/components/workspace/module-surface.tsx`
  - `parseNd30PreviewSections(rawText: string): { agencyLines: string[]; mottoLines: string[]; datePlaceLine: string; bodyLines: string[] }` in `app/app/lib/nd30-paper-helpers.ts`
  - Compound `DocumentPaperSheet` (`Root`, `Toolbar`, `Canvas`) in `app/app/components/workspace/nd30-paper.tsx`

- [ ] **Step 1: Add failing unit & structural tests in `app/tests/ui-design-a11y.test.ts`**

Test:
1. `parseNd30PreviewSections(rawText)` extracts agency/symbol lines, Quốc hiệu (`CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM` / `Độc lập - Tự do - Hạnh phúc`), date/place line (`..., ngày ... tháng ... năm ...`), and remaining body lines cleanly, and falls back gracefully without losing text when given arbitrary plain text or empty string `""`.
2. `workspace-shell.tsx` includes skip link `href="#main-workspace"`, `<main id="main-workspace"`, `aria-label` on the mobile menu button, `aria-current={active ? "page" : undefined}`, `<Link` with `viewTransition`, and guards `name="sidebar-active-pill"` to desktop-only so mobile `SheetContent` never mounts a duplicate ViewTransition name.
3. `home.tsx` (`/hello-check`) uses `CivicCrest`, `tabular-nums` on latency display, and typographic `…` (no ASCII `...`).

- [ ] **Step 2: Run Frontend tests to verify failure**

Run: `cd app && npm test`
Expected: FAIL (`ERR_MODULE_NOT_FOUND` for `../app/lib/nd30-paper-helpers.ts`).

- [ ] **Step 3: Implement `nd30-paper-helpers.ts`, `civic-crest.tsx`, `module-surface.tsx`, `nd30-paper.tsx`, and upgrade `workspace-shell.tsx` & `home.tsx`**

- Implement `parseNd30PreviewSections` in `app/app/lib/nd30-paper-helpers.ts`.
- Create `CivicCrest` (precision geometric bronze-and-gold lotus-star administrative emblem SVG with `aria-hidden="true"`).
- Create compound `ModuleHeader`, `MetricStrip`, and `EmptyStatePanel` in `module-surface.tsx` using React 19 patterns (children composition, zero boolean mode props, `tabular-nums` on metric values).
- Create `DocumentPaperSheet` in `nd30-paper.tsx` rendering authentic Nghị định `30/2020/NĐ-CP` two-column Quốc hiệu / Cơ quan ban hành header with hairline rule and `font-serif` body on `#FCFBF7` archival bond paper, alongside a seamless `"Chỉnh sửa văn bản gốc"` mode.
- Upgrade `workspace-shell.tsx`:
  - Sovereign Navy (`bg-[#0C1E35]`) sidebar with `CivicCrest` + fine bronze top border.
  - Render `renderSidebar("desktop" | "mobile")` so `<ViewTransition name="sidebar-active-pill" share="nav-active-pill" default="none">` only mounts in `"desktop"` mode.
  - Add `<Link viewTransition aria-current={active ? "page" : undefined}>`, `aria-hidden="true"` on nav icons, `aria-label="Mở trình đơn điều hướng"` on mobile `SheetTrigger` button (`h-10 w-10`), skip link `href="#main-workspace"`, and `<main id="main-workspace" tabIndex={-1} className="... scroll-mt-20">`.
- Upgrade `home.tsx` (`/hello-check`) with `CivicCrest`, Sovereign Navy/Civic Cobalt palette, `tabular-nums` latency badge, `aria-live="polite"`, and typographic `…`.

- [ ] **Step 4: Run Frontend tests & typecheck to verify GREEN**

Run: `cd app && npm test && npm run typecheck`
Expected: 100% PASS.

- [ ] **Step 5: Commit Task 2**

```bash
git add app/app/lib/nd30-paper-helpers.ts app/app/components/workspace app/app/components/layout/workspace-shell.tsx app/app/routes/home.tsx app/tests/ui-design-a11y.test.ts
git commit -m "feat(ui): add compound civic workspace primitives, ND30 paper sheet, and accessible shell"
```

---

### Task 3: Upgrade All 7 Operational Modules (`M01`–`M07`) with Compound Headers, ND30 Paper Sheet, View Transitions & A11y Polish

**Files:**
- Modify: `app/app/routes/m01-assistant.tsx`
- Modify: `app/app/routes/m02-extended.tsx`
- Modify: `app/app/routes/m03-drafting.tsx`
- Modify: `app/app/routes/m04-official-docs.tsx`
- Modify: `app/app/routes/m05-doc-session.tsx`
- Modify: `app/app/routes/m06-tasks.tsx`
- Modify: `app/app/routes/m07-admin.tsx`
- Modify: `app/tests/ui-design-a11y.test.ts`

**Interfaces:**
- Consumes: `ModuleHeader`, `MetricStrip`, `EmptyStatePanel`, `DocumentPaperSheet` (from Task 2), `<ViewTransition>` & `startTransition` from `"react"`
- Produces: Upgraded, accessible, guidelines-compliant routes `m01-assistant.tsx` through `m07-admin.tsx`

- [ ] **Step 1: Add failing route-level guidelines & accessibility tests in `app/tests/ui-design-a11y.test.ts`**

Scan all 7 route files (`m01-assistant.tsx` .. `m07-admin.tsx`) and assert:
1. Zero occurrences of `transition-all` across any route file.
2. Zero ASCII triple-dot `...` inside user-facing string literals (`placeholder="..."`, `"Đang ..."` -> must use `…`).
3. `m03-drafting.tsx` integrates `DocumentPaperSheet` and `tabular-nums` on the audit score readout.
4. `m06-tasks.tsx` integrates `MetricStrip` (or `tabular-nums` KPI counters) and `ModuleHeader`.
5. `m07-admin.tsx` sets `spellCheck={false}` on email / URL / API key / slug inputs and `role="status"` / `aria-live="polite"` on feedback banners.
6. Every `<ViewTransition` across routes (`m01`, `m02`, `m03`, `m05`) pairs explicit `default="none"` on reveal boundaries so background revalidations never trigger unwanted flashes.

- [ ] **Step 2: Run Frontend tests to verify failure**

Run: `cd app && npm test`
Expected: FAIL (`AssertionError` on ASCII `...`, missing `DocumentPaperSheet` in `m03-drafting.tsx`, and missing `spellCheck={false}` in `m07-admin.tsx`).

- [ ] **Step 3: Upgrade `M01`–`M07` routes**

- **M01 (`m01-assistant.tsx`):** Apply `ModuleHeader`, tactile mode selector pills in Civic Cobalt (`#1B4D89`), accessible composer `<label htmlFor="m01-prompt-input" className="sr-only">`, icon button `aria-label`s, `aria-live="polite"` on loading/error banner, typographic `…`, and `<ViewTransition key={idx} enter="slide-up" default="none">` around conversation turns updated via `startTransition`.
- **M02 (`m02-extended.tsx`):** Apply `ModuleHeader`, clean scope callout, labeled form inputs (`htmlFor`), typographic `…`, and `<ViewTransition enter="slide-up" default="none">` around the 3-option executive comparison cards.
- **M03 (`m03-drafting.tsx`):** Apply `ModuleHeader`, labeled drafting form controls, integrate `DocumentPaperSheet` (switching cleanly between **Xem bản thể thức NĐ30 (Giấy A4)** and **Chỉnh sửa nội dung gốc**), and render the 5-criteria audit scorecard with `tabular-nums` score badge and `<ViewTransition enter="slide-up" default="none">`.
- **M04 (`m04-official-docs.tsx`):** Apply `ModuleHeader`, `tabular-nums` on document & request counts, refined tier badges (Trung ương / Địa phương / Kho riêng), `font-serif` legal document reader dialog, labeled inputs, and `aria-live="polite"` feedback.
- **M05 (`m05-doc-session.tsx`):** Apply `ModuleHeader`, accessible upload dropzone + explicit button parity, `tabular-nums` file byte/char metrics, typographic `…`, and `<ViewTransition enter="slide-up" default="none">` on dossier diff results.
- **M06 (`m06-tasks.tsx`):** Apply `ModuleHeader`, `MetricStrip` (`tabular-nums` for Tổng việc, Quá hạn, Sắp đến hạn, Hoàn thành), `tabular-nums` progress bars & reminder counters, labeled task creation dialog, and `aria-live="polite"` feedback.
- **M07 (`m07-admin.tsx`):** Apply `ModuleHeader`, `spellCheck={false}` + `autoComplete="off"` on RBAC email, API base URL, model name, API key, and tenant admin email inputs, `tabular-nums` on audit timestamps/counts, and `role="status"` `aria-live="polite"` banners.

- [ ] **Step 4: Run Frontend unit tests, typecheck, and production SSR build**

Run: `cd app && npm test && npm run typecheck && npm run build`
Expected: 100% PASS and clean production build.

- [ ] **Step 5: Commit Task 3**

```bash
git add app/app/routes/m01-assistant.tsx app/app/routes/m02-extended.tsx app/app/routes/m03-drafting.tsx app/app/routes/m04-official-docs.tsx app/app/routes/m05-doc-session.tsx app/app/routes/m06-tasks.tsx app/app/routes/m07-admin.tsx app/tests/ui-design-a11y.test.ts
git commit -m "feat(ui): upgrade M01-M07 with compound layouts, ND30 paper preview, View Transitions, and WCAG a11y"
```

---

### Task 4: Browser Visual, Accessibility & LCP Audit + Sync to Standalone Repos & Live Vercel Production

**Files:**
- Execute: `deploy/scripts/split-and-push-repos.sh`

**Interfaces:**
- Consumes: Production build of `app/` (Tasks 1–3) and live Render Backend `https://ubnd-ai-backend.onrender.com`
- Produces:
  - Verified desktop (`1440×900`) & mobile (`390×844`) visual, accessibility-tree, and LCP check
  - Synced `LuongCaoChanHuyIT/ubnd-ai-frontend` (`main`) + local clone `/home/fedora/Documents/UBND-AI-Support/ubnd-ai-frontend`
  - Updated live production deployment on `https://ubnd-ai-frontend.vercel.app`

- [ ] **Step 1: Sync standalone repositories & local clone**

Run:
```bash
.venv/bin/python -m unittest discover -s backend/tests -q && (cd app && npm test && npm run typecheck && npm run build)
bash deploy/scripts/split-and-push-repos.sh
git -C /home/fedora/Documents/UBND-AI-Support/ubnd-ai-frontend pull --ff-only
```
Expected: All Backend & Frontend tests PASS, `LuongCaoChanHuyIT/ubnd-ai-frontend` and local clone fast-forwarded cleanly.

- [ ] **Step 2: Deploy updated `ubnd-ai-frontend` to `https://ubnd-ai-frontend.vercel.app` and run live Visual + A11y + LCP verification via `browser` subagent**

Use the `browser` subagent to:
1. Update/sync `congtytnhhdaututh79/ubnd-ai-frontend` (via GitHub *"Sync fork"* / import update or Vercel deployment trigger on `https://vercel.com/congtytnhhdaututh79-s-projects/ubnd-ai-frontend`) so `https://ubnd-ai-frontend.vercel.app` builds and serves the new UI (`Ready`).
2. Audit `https://ubnd-ai-frontend.vercel.app/` (M01), `/soan-thao-kiem-tra?dept=VP` (M03 ND30 Paper Preview), `/dieu-hanh-cong-viec?dept=VP` (M06 MetricStrip), and mobile `390×844` drawer:
   - Verify accessibility tree (`h1` hierarchy, skip-link, zero unnamed icon buttons, zero console errors).
   - Generate a sample ND30 draft in M03 and verify the archival A4 `DocumentPaperSheet` renders Quốc hiệu – Tiêu ngữ in `Noto Serif`.
   - Capture screenshots for review.

