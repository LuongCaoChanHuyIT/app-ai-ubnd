# Clean Redeploy & GitHub Actions CI/CD (Render + Vercel) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Consolidate the upgraded Civic UI/UX branch, add GitHub Actions CI/CD workflows and an automated E2E production verifier to both standalone repositories (`ubnd-ai-backend` and `ubnd-ai-frontend`), and execute a clean full redeploy on Render (`https://ubnd-ai-backend.onrender.com`) and Vercel (`https://ubnd-ai-frontend.vercel.app`).

**Architecture:** Fast-forward `feat/ubnd-ai-7-modules` to include `feat/civic-ui-ux-upgrade`, build a zero-dependency Python E2E verifier (`deploy/scripts/verify-live-deployment.py`) with cold-start backoff, and ship `.github/workflows/ci-deploy.yml` into both standalone repositories via `deploy/scripts/split-and-push-repos.sh`. Backend CI verifies all unit tests + Docker build (with optional Render Deploy Hook); Frontend CI verifies unit tests, TypeScript, SSR build, and `api/ssr.js` runtime (with conditional `vercel deploy --prebuilt --prod` when Vercel secrets are present), followed by live redeploy and verification across Render and Vercel.

**Tech Stack:** Python `3.12+` (`urllib`, `unittest`), Node.js `22+` / React Router `v8.5` SSR, Docker, GitHub Actions, GitHub CLI (`gh`), Render Free Web Service, Vercel Serverless SSR (`api/ssr.js`), Chrome DevTools Browser Subagent.

**Spec:** `docs/superpowers/specs/2026-11-19-clean-redeploy-cicd-design.md`

## Global Constraints

- Never push to or modify the backup monorepo `LuongCaoChanHuyIT/app-ai-ubnd` on GitHub.
- Preserve existing repository visibility (`LuongCaoChanHuyIT/ubnd-ai-backend` remains `PRIVATE`; `LuongCaoChanHuyIT/ubnd-ai-frontend` remains `PUBLIC`).
- Never pass `--token` as a CLI argument in GitHub Actions workflows — read `VERCEL_TOKEN` strictly from environment variables so tokens never leak in process lists or logs.
- GitHub Actions workflows MUST succeed (`0` exit code) even when optional deployment secrets (`VERCEL_TOKEN`, `VERCEL_ORG_ID`, `VERCEL_PROJECT_ID`, `RENDER_DEPLOY_HOOK_URL`) are not yet configured in repository secrets.
- `deploy/scripts/verify-live-deployment.py` MUST use Python standard library only and retry transient Render Free cold-start responses (`502`, `503`, `504`, `TimeoutError`, `URLError`) before failing.
- Local GitHub Desktop clones (`/home/fedora/Documents/UBND-AI-Support/ubnd-ai-backend` and `/home/fedora/Documents/UBND-AI-Support/ubnd-ai-frontend`) MUST be fast-forwarded (`git pull --ff-only`) to match remote `main`.

## Review Focus

- Running `verify-live-deployment.py` while Render Free is waking from sleep (returning 1–2 transient `HTTP 502`/`503` responses before `200 OK`) must retry cleanly and pass once warm, rather than aborting on attempt 1.
- Running `verify-live-deployment.py` against a Backend missing `Access-Control-Allow-Origin: https://ubnd-ai-frontend.vercel.app` or a Frontend serving stale pre-Civic HTML (missing `#0C1E35` or `Trợ lý AI Hành chính`) must raise a descriptive `VerificationError` and exit non-zero.
- Pushing to `LuongCaoChanHuyIT/ubnd-ai-frontend` or `LuongCaoChanHuyIT/ubnd-ai-backend` when `VERCEL_TOKEN` / `RENDER_DEPLOY_HOOK_URL` secrets are empty must run all test/build checks and skip the secret-gated deploy step cleanly without failing the workflow run.
- Running `deploy/scripts/split-and-push-repos.sh --export-only` must include `.github/workflows/ci-deploy.yml` in **both** `ubnd-ai-backend` and `ubnd-ai-frontend`, without copying `.git`, `.venv`, `node_modules`, or `.db` files.
- Re-deploying Vercel (`congtytnhhdaututh79-s-projects/ubnd-ai-frontend`) must leave only the single canonical project `ubnd-ai-frontend` active on `https://ubnd-ai-frontend.vercel.app` with `API_BASE_URL` and `VITE_API_BASE_URL` pointing to `https://ubnd-ai-backend.onrender.com`.

---

### Task 1: Consolidate Branch & Build Automated Live Deployment Verifier (`verify-live-deployment.py`)

**Files:**
- Create: `deploy/scripts/verify-live-deployment.py`
- Create: `backend/tests/test_live_verify.py`

**Interfaces:**
- Consumes: Live or local HTTP URLs `backend_url: str`, `frontend_url: str`
- Produces:
  - `VerificationError(RuntimeError)` in `deploy/scripts/verify-live-deployment.py`
  - `verify_deployment(backend_url: str, frontend_url: str, *, timeout_sec: float = 20.0, max_attempts: int = 4, retry_delay_sec: float = 2.0) -> dict[str, object]` validating 6 end-to-end checks:
    1. `GET <backend>/api/health` → `200` JSON `{"status": "ok", "service": "ubnd-ai-backend"}`
    2. `GET <backend>/api/m04/documents?department_id=VP` → `200` JSON with `len(documents) >= 8`
    3. `OPTIONS <backend>/api/health` with `Origin: <frontend_url>` + `Access-Control-Request-Method: POST` → `access-control-allow-origin == <frontend_url>`
    4. `GET <frontend>/` → `200` HTML containing `#0C1E35`, `Be+Vietnam+Pro`, and `Trợ lý AI Hành chính`
    5. `GET <frontend>/hello-check` → `200` HTML containing `Đã kết nối FastAPI`
    6. `GET <frontend>/api/health` → `200` JSON `{"status": "ok"}` (verifying Vercel `/api/*` SSR proxy fallback)

- [ ] **Step 1: Merge `feat/civic-ui-ux-upgrade` into `feat/ubnd-ai-7-modules` via fast-forward**

Run:
```bash
git checkout feat/ubnd-ai-7-modules && git merge --ff-only feat/civic-ui-ux-upgrade && git branch -d feat/civic-ui-ux-upgrade
```
Expected: `Fast-forward` to `8adb836` on `feat/ubnd-ai-7-modules` and `Deleted branch feat/civic-ui-ux-upgrade`.

- [ ] **Step 2: Write failing unit tests in `backend/tests/test_live_verify.py`**

Create `backend/tests/test_live_verify.py` spinning up lightweight `http.server.ThreadingHTTPServer` mock Backend & Frontend instances to test:
1. `test_verify_deployment_succeeds_after_transient_502_cold_start`: Backend returns `502` on first `/api/health` call then `200` on retry (`retry_delay_sec=0.05`); all 6 checks pass and return summary dict.
2. `test_verify_deployment_fails_on_missing_cors_header`: Backend omits `Access-Control-Allow-Origin`; raises `VerificationError` matching `"CORS"`.
3. `test_verify_deployment_fails_on_stale_frontend_ui`: Frontend `/` omits `Trợ lý AI Hành chính` / `#0C1E35`; raises `VerificationError` matching `"Civic UI"`.

- [ ] **Step 3: Run `test_live_verify.py` to verify failure**

Run: `.venv/bin/python -m unittest backend/tests/test_live_verify.py -v`
Expected: FAIL (`ModuleNotFoundError` / `FileNotFoundError` for `deploy/scripts/verify-live-deployment.py`).

- [ ] **Step 4: Implement `deploy/scripts/verify-live-deployment.py`**

Implement `VerificationError`, `_request_with_retry(...)`, `verify_deployment(...)`, and a `main()` CLI (`--backend-url`, `--frontend-url`, `--timeout`, `--max-attempts`, `--retry-delay`) printing a structured JSON/line report and exiting `0` on success or `1` on `VerificationError`.

- [ ] **Step 5: Run Backend test suite to verify GREEN**

Run: `.venv/bin/python -m unittest discover -s backend/tests -v`
Expected: 100% PASS (including the 3 new `test_live_verify.py` tests).

- [ ] **Step 6: Commit Task 1**

```bash
git add deploy/scripts/verify-live-deployment.py backend/tests/test_live_verify.py
git commit -m "feat(deploy): add live Render + Vercel E2E deployment verifier with cold-start retry"
```

---

### Task 2: Add GitHub Actions CI/CD Workflows (`ci-deploy.yml`) & Update Standalone Repo Exporter

**Files:**
- Create: `deploy/standalone-backend/.github/workflows/ci-deploy.yml`
- Create: `app/.github/workflows/ci-deploy.yml`
- Modify: `deploy/scripts/split-and-push-repos.sh:95-196`
- Modify: `deploy/standalone-backend/README.md`
- Modify: `app/README.md`
- Modify: `backend/tests/test_split_repos.py`

**Interfaces:**
- Consumes: `app/api/ssr.js`, `app/vercel.json`, `deploy/standalone-backend/Dockerfile`, `deploy/scripts/verify-live-deployment.py`
- Produces:
  - `ubnd-ai-backend/.github/workflows/ci-deploy.yml` (exported by `split-and-push-repos.sh`)
  - `ubnd-ai-frontend/.github/workflows/ci-deploy.yml` (exported by `split-and-push-repos.sh`)
  - Accurate visibility status reporting in `deploy/scripts/split-and-push-repos.sh`

- [ ] **Step 1: Write failing CI/CD workflow & export tests in `backend/tests/test_split_repos.py`**

Extend `SplitReposTests` to assert:
1. `--export-only` copies `.github/workflows/ci-deploy.yml` into **both** `ubnd-ai-backend` and `ubnd-ai-frontend`, and copies `deploy/scripts/verify-live-deployment.py` into `ubnd-ai-backend/deploy/scripts/verify-live-deployment.py` while keeping `split-and-push-repos.sh` excluded.
2. `ubnd-ai-backend/.github/workflows/ci-deploy.yml` runs `unittest discover -s backend/tests` and `docker build`, and gates Render webhook trigger safely via `if [ -n "$RENDER_DEPLOY_HOOK_URL" ]`.
3. `ubnd-ai-frontend/.github/workflows/ci-deploy.yml` runs `npm ci`, `npm test`, `npm run typecheck`, `npm run build`, and `api/ssr.js` smoke check; uses `VERCEL_TOKEN` via `env:` (zero `--token` occurrences); and gates `vercel deploy --prebuilt --prod` safely when `VERCEL_TOKEN` is empty.

- [ ] **Step 2: Run `test_split_repos.py` to verify failure**

Run: `.venv/bin/python -m unittest backend/tests/test_split_repos.py -v`
Expected: FAIL (`AssertionError: False is not true` on `be_root / ".github/workflows/ci-deploy.yml"`).

- [ ] **Step 3: Create both `ci-deploy.yml` workflows, update `split-and-push-repos.sh`, and document CI secrets**

1. Create `deploy/standalone-backend/.github/workflows/ci-deploy.yml`:
   - Triggers: `push` (`main`), `pull_request` (`main`), `workflow_dispatch`.
   - `verify` job (`ubuntu-latest`, Python `3.12`): `pip install -r requirements.txt`, `python -m unittest discover -s backend/tests -v`, `docker build -t ubnd-ai-backend:ci .`.
   - Optional step `"Trigger Render Deploy Hook (if configured)"` with `env: RENDER_DEPLOY_HOOK_URL: ${{ secrets.RENDER_DEPLOY_HOOK_URL }}` checking `if [ -n "$RENDER_DEPLOY_HOOK_URL" ]; then curl -fsSL -X POST "$RENDER_DEPLOY_HOOK_URL"; fi`.
2. Create `app/.github/workflows/ci-deploy.yml`:
   - Triggers: `push` (`main`), `pull_request` (`main`), `workflow_dispatch`.
   - `verify-and-deploy` job (`ubuntu-latest`, Node `22` with `cache: npm`):
     - `npm ci`
     - `npm test`
     - `npm run typecheck`
     - `npm run build`
     - `node` smoke test booting `./api/ssr.js` on `127.0.0.1:0` and asserting `GET /hello-check` returns `HTTP 200`
     - Conditional step `"Deploy Prebuilt Output to Vercel (when secrets configured)"` (`if: github.event_name != 'pull_request'`) reading `VERCEL_TOKEN`, `VERCEL_ORG_ID`, `VERCEL_PROJECT_ID` from `env:` — if all 3 are non-empty, runs `npx --yes vercel@50 pull --yes --environment=production`, `npx --yes vercel@50 build --prod`, `npx --yes vercel@50 deploy --prebuilt --prod --yes`; otherwise prints an informational notice and exits `0`.
3. Update `deploy/scripts/split-and-push-repos.sh`:
   - Keep `--exclude="scripts/split-and-push-repos.sh"` intact (so `verify-live-deployment.py` is exported into `${be_out}/deploy/scripts/` while `split-and-push-repos.sh` stays excluded).
   - Stage `${REPO_ROOT}/deploy/standalone-backend/.github/` into `${be_out}/.github/` via `rsync -a --delete`.
   - Query actual repo visibility (`gh repo view "${full_slug}" --json visibility -q .visibility`) when the repo already exists so log output accurately reflects `PRIVATE` (`ubnd-ai-backend`) vs `PUBLIC` (`ubnd-ai-frontend`).
   - Add `.github` to `app/.dockerignore` and `deploy/standalone-backend/.dockerignore` so CI workflow edits do not invalidate Docker build caches.
4. Update `app/README.md` and `deploy/standalone-backend/README.md` with concise CI/CD documentation (`VERCEL_TOKEN`, `VERCEL_ORG_ID`, `VERCEL_PROJECT_ID`, and `RENDER_DEPLOY_HOOK_URL`).

- [ ] **Step 4: Run full Backend & Frontend test suites to verify GREEN**

Run: `.venv/bin/python -m unittest discover -s backend/tests -v && (cd app && npm test && npm run typecheck)`
Expected: 100% PASS.

- [ ] **Step 5: Commit Task 2**

```bash
git add deploy/standalone-backend/.github/workflows/ci-deploy.yml app/.github/workflows/ci-deploy.yml deploy/scripts/split-and-push-repos.sh deploy/standalone-backend/README.md app/README.md backend/tests/test_split_repos.py docs/superpowers/specs/2026-11-19-clean-redeploy-cicd-design.md docs/superpowers/plans/2026-11-19-clean-redeploy-cicd.md
git commit -m "feat(cicd): add GitHub Actions CI/CD workflows for standalone backend and frontend repos"
```

---

### Task 3: Sync Standalone GitHub Repositories, Verify GitHub Actions CI & Fast-Forward Local Clones

**Files:**
- Execute: `deploy/scripts/split-and-push-repos.sh`

**Interfaces:**
- Consumes: `deploy/standalone-backend/.github/workflows/ci-deploy.yml`, `app/.github/workflows/ci-deploy.yml`, `deploy/scripts/verify-live-deployment.py`
- Produces:
  - Updated `LuongCaoChanHuyIT/ubnd-ai-backend:main` (`PRIVATE`) with passing GitHub Actions run + automatic Render build trigger
  - Updated `LuongCaoChanHuyIT/ubnd-ai-frontend:main` (`PUBLIC`) with passing GitHub Actions run
  - Fast-forwarded local clones `/home/fedora/Documents/UBND-AI-Support/ubnd-ai-backend` and `/home/fedora/Documents/UBND-AI-Support/ubnd-ai-frontend`

- [ ] **Step 1: Push updates to both standalone GitHub repositories and fast-forward local clones**

Run:
```bash
bash deploy/scripts/split-and-push-repos.sh
git -C /home/fedora/Documents/UBND-AI-Support/ubnd-ai-backend pull --ff-only
git -C /home/fedora/Documents/UBND-AI-Support/ubnd-ai-frontend pull --ff-only
gh repo view LuongCaoChanHuyIT/ubnd-ai-backend --json name,visibility
gh repo view LuongCaoChanHuyIT/ubnd-ai-frontend --json name,visibility
```
Expected: Both remote `main` branches and local clones advance cleanly; `ubnd-ai-backend` is `PRIVATE` and `ubnd-ai-frontend` is `PUBLIC`.

- [ ] **Step 2: Watch and verify GitHub Actions CI runs on both standalone repositories**

Run:
```bash
sleep 5
BE_RUN_ID=$(gh run list --repo LuongCaoChanHuyIT/ubnd-ai-backend --limit 1 --json databaseId -q '.[0].databaseId')
FE_RUN_ID=$(gh run list --repo LuongCaoChanHuyIT/ubnd-ai-frontend --limit 1 --json databaseId -q '.[0].databaseId')
gh run watch "$BE_RUN_ID" --repo LuongCaoChanHuyIT/ubnd-ai-backend --exit-status
gh run watch "$FE_RUN_ID" --repo LuongCaoChanHuyIT/ubnd-ai-frontend --exit-status
```
Expected: Both GitHub Actions workflows complete with status `completed` and conclusion `success` (`0` exit code).

---

### Task 4: Fresh Redeploy on Render + Vercel (`congtytnhhdaututh79-s-projects`) & Live E2E Verification

**Files:**
- Execute: `deploy/scripts/verify-live-deployment.py`

**Interfaces:**
- Consumes: Latest `main` commits on `LuongCaoChanHuyIT/ubnd-ai-backend` and `LuongCaoChanHuyIT/ubnd-ai-frontend` (Task 3)
- Produces:
  - Fresh `Live` deployment on Render `https://ubnd-ai-backend.onrender.com` (`srv-dbv9mc1srm7s73broc70`)
  - Fresh `Ready` deployment on Vercel `https://ubnd-ai-frontend.vercel.app` (`prj_ZfxUW53UP7J10phkWvH8SHZdop2K`)
  - `6/6` passing live production checks from `verify-live-deployment.py`

- [ ] **Step 1: Redeploy Render Backend & Vercel Frontend via `browser` subagent**

Delegate to `browser` subagent:
1. **Render (`https://dashboard.render.com/web/srv-dbv9mc1srm7s73broc70`):**
   - Check the Events/Deploys feed for the new commit pushed in Task 3; if not already deploying/live on the latest `main` SHA, trigger **Manual Deploy → Deploy latest commit**.
   - Confirm environment variables (`UBND_ENV=production`, `UBND_DB_PATH=/var/lib/ubnd-ai/ubnd_ai.db`, `UBND_ALLOWED_ORIGINS=https://ubnd-ai-frontend.vercel.app`, `UBND_ALLOW_ORIGIN_REGEX=^https://ubnd-ai-frontend(-[a-z0-9-]+)?\.vercel\.app$`) and wait until status is **Live**.
2. **Vercel (`https://vercel.com/congtytnhhdaututh79-s-projects/ubnd-ai-frontend`):**
   - Clone/sync the latest `https://github.com/LuongCaoChanHuyIT/ubnd-ai-frontend` (`main`) into `congtytnhhdaututh79`, connect it to canonical project `ubnd-ai-frontend`, trigger a fresh Production build on `main`, remove any duplicate temporary Vercel project so only `ubnd-ai-frontend` remains, verify `API_BASE_URL` & `VITE_API_BASE_URL` = `https://ubnd-ai-backend.onrender.com`, and wait until status is **Ready**.
3. Open `https://ubnd-ai-frontend.vercel.app/` and `https://ubnd-ai-frontend.vercel.app/hello-check` in Chrome and confirm `0` console errors and `Đã kết nối FastAPI`.

- [ ] **Step 2: Run automated live E2E verification CLI against production URLs**

Run:
```bash
.venv/bin/python deploy/scripts/verify-live-deployment.py \
  --backend-url https://ubnd-ai-backend.onrender.com \
  --frontend-url https://ubnd-ai-frontend.vercel.app \
  --timeout 25 \
  --max-attempts 4
```
Expected: Exit code `0` with all 6 live checks (`backend_health`, `backend_m04_docs`, `backend_cors`, `frontend_ssr_civic_ui`, `frontend_hello_roundtrip`, `frontend_api_proxy`) reporting `PASS`.
