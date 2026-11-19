# Clean Redeploy & GitHub Actions CI/CD (Render Backend + Vercel Frontend) — Design Spec

## 1. Intent & Why
Execute a clean, end-to-end production redeploy ("deploy lại") of both standalone services after the "Hành Chính Công Chuẩn Mực" UI/UX upgrade, while adding automated GitHub Actions CI/CD pipelines and an automated live production verification script so every release is tested, reproducible, and verified from Backend to Frontend:
- **Backend (`LuongCaoChanHuyIT/ubnd-ai-backend`) → Render (`https://ubnd-ai-backend.onrender.com`, Service `srv-dbv9mc1srm7s73broc70`)**
- **Frontend (`LuongCaoChanHuyIT/ubnd-ai-frontend`) → Vercel (`https://ubnd-ai-frontend.vercel.app`, Team `congtytnhhdaututh79-s-projects`)**

## 2. Goals, Non-Goals & Anti-Goals
- **Goals:**
  1. Consolidate the completed `feat/civic-ui-ux-upgrade` branch into `feat/ubnd-ai-7-modules` locally so all deployment manifests and Civic UI/UX upgrades live on one unified branch.
  2. Add a stdlib-only live deployment verification CLI (`deploy/scripts/verify-live-deployment.py`) with cold-start retry tolerance that validates Render `/api/health`, seeded `/api/m04/documents`, CORS preflight (`OPTIONS` from `https://ubnd-ai-frontend.vercel.app`), Vercel SSR `/` Civic UI markers (`#0C1E35`, `Be+Vietnam+Pro`, `Trợ lý AI Hành chính`), `/hello-check` SSR-to-Render connectivity, and `/api/health` SSR proxy fallback.
  3. Add GitHub Actions workflows (`.github/workflows/ci-deploy.yml`) to both standalone repositories:
     - `ubnd-ai-backend`: runs Python `3.12` unit tests + Docker image build check on every push/PR, and triggers optional `RENDER_DEPLOY_HOOK_URL` when configured.
     - `ubnd-ai-frontend`: runs Node `22` unit tests, `typecheck`, `build`, and `api/ssr.js` smoke check on every push/PR, and runs `vercel pull --yes --environment=production` → `vercel build --prod` → `vercel deploy --prebuilt --prod` via environment secrets (`VERCEL_TOKEN`, `VERCEL_ORG_ID`, `VERCEL_PROJECT_ID`) when configured without failing CI when secrets are absent.
  4. Sync both standalone GitHub repositories + local GitHub Desktop clones, verify green GitHub Actions CI runs, trigger fresh live deployments on both Render and Vercel, and pass `verify-live-deployment.py` against live production URLs.
- **Non-Goals:**
  - Paid hosting tiers or paid persistent disks on Render.
  - Extracting or creating personal access tokens inside the user's browser without explicit request.
- **Anti-Goals:**
  - Passing `--token` on the `vercel` command line in CI logs (must use `VERCEL_TOKEN` environment variable only).
  - Failing GitHub Actions CI on pushes when optional deployment secrets (`VERCEL_TOKEN`, `RENDER_DEPLOY_HOOK_URL`) have not been added yet.
  - Pushing directly to the backup monorepo `LuongCaoChanHuyIT/app-ai-ubnd` on GitHub.

## 3. Constraints
- `deploy/scripts/verify-live-deployment.py` MUST use Python standard library only (`urllib.request`, `urllib.error`, `json`, `argparse`, `time`), retry transient cold-start errors (`502`, `503`, `504`, timeout/URLError) up to configurable `max_attempts`, and exit non-zero on any failed assertion.
- `app/.github/workflows/ci-deploy.yml` MUST pin a deterministic Vercel CLI major version (`vercel@50` or `vercel@^50.0.0` rather than unpinned floating install if needed, or `vercel@latest` with `--yes` and `VERCEL_TOKEN` in `env:`), never pass `--token` as a CLI flag, and gate the `deploy` job/step safely when `VERCEL_TOKEN` is unset.
- `deploy/scripts/split-and-push-repos.sh` MUST stage `deploy/standalone-backend/.github/` into `ubnd-ai-backend/.github/` and preserve existing repository visibility (`PUBLIC` on `ubnd-ai-frontend`, `PRIVATE` on `ubnd-ai-backend`).
- Both `https://ubnd-ai-backend.onrender.com` and `https://ubnd-ai-frontend.vercel.app` MUST be freshly redeployed and verified end-to-end.
