# Render.com (Backend) + Vercel `congtytnhhdaututh79-s-projects` (Frontend) Deployment — Design Spec

## 1. Intent & Why
Deploy the split repositories end-to-end onto the two free-tier platforms selected by the user:
- **Backend (`LuongCaoChanHuyIT/ubnd-ai-backend`) → Render.com (`https://dashboard.render.com/`)** as a `Free` Docker Web Service.
- **Frontend (`LuongCaoChanHuyIT/ubnd-ai-frontend`) → Vercel (`https://vercel.com/congtytnhhdaututh79-s-projects`)** under team `congtytnhhdaututh79-s-projects`.

## 2. Goals, Non-Goals & Anti-Goals
- **Goals:**
  - Harden Backend CORS (`UBND_ALLOWED_ORIGINS` trailing-slash stripping + `UBND_ALLOW_ORIGIN_REGEX`) so both production `.vercel.app` domains and `*-congtytnhhdaututh79-s-projects.vercel.app` preview URLs pass CORS preflight cleanly, and add `render.yaml` (`plan: free`, `runtime: docker`, `healthCheckPath: /api/health`).
  - Configure Frontend for Vercel Node 22 SSR (`vercel.json` with `"framework": null`, `"outputDirectory": "build/client"`, `api/ssr.js` wrapping `@react-router/node` `createRequestListener` with `"includeFiles": "build/server/**"` and `"maxDuration": 60` to survive Render's ~30–45s cold start).
  - Add a React Router `/api/*` SSR proxy fallback (`app/app/routes/api-proxy.ts` with `X-UBND-Proxy-Hop` loop guard) and raise `fetchBackendHello` default timeout to `35000ms`.
  - Push updated configurations to `ubnd-ai-backend` and `ubnd-ai-frontend`, fast-forward both local GitHub Desktop clones, and execute live deployment on `https://dashboard.render.com/` and `https://vercel.com/congtytnhhdaututh79-s-projects`.
- **Non-Goals:**
  - Paid persistent volumes on Render (Render Free re-runs `init_db()` on wake-up, automatically seeding 36 legal documents, 4 departments, RBAC accounts, and sample tasks).
- **Anti-Goals:**
  - Installing `@vercel/react-router` (conflicts with `@react-router/dev@^8.5.1`) or leaving `"framework"` unset in `vercel.json` (which triggers Vercel's incompatible React Router v7 builder).
  - Modifying `LuongCaoChanHuyIT/app-ai-ubnd` on GitHub.

## 3. Constraints
- `vercel.json` MUST set `"framework": null` and `"maxDuration": 60` on `api/ssr.js`.
- `api/ssr.js` MUST statically import `* as serverBuild from "../build/server/index.js"` so `@vercel/nft` traces server chunks reliably alongside `"includeFiles": "build/server/**"`.
- Backend `render.yaml` MUST set `plan: free`, `runtime: docker`, `healthCheckPath: /api/health`, `UBND_ENV=production`, `UBND_DB_PATH=/var/lib/ubnd-ai/ubnd_ai.db`, and `UBND_ALLOW_ORIGIN_REGEX=^https://ubnd-ai-frontend(-[a-z0-9-]+)?\.vercel\.app$`.
- When driving `dashboard.render.com` and `vercel.com/congtytnhhdaututh79-s-projects` via the browser subagent, pause and ask the user if authentication or GitHub App repository access approval is required.

## 4. Approaches Considered
1. **Selected — Render Docker (`ubnd-ai-backend`) + Vercel `"framework": null` Custom `@react-router/node` SSR Function (`ubnd-ai-frontend`):**
   - Zero peer-dependency conflicts with React Router `v8.5.1`, 0ms global CDN for static client assets on Vercel, `maxDuration: 60` for Render cold-start tolerance, full `10 MB` file upload support via direct `VITE_API_BASE_URL` to Render, plus `/api/*` SSR proxy fallback.
2. **Rejected — Vercel Automatic `react-router` Framework Preset:** Breaks build on React Router `v8.5.1` because `@vercel/react-router@1.3.7` locks peerDependency `@react-router/dev@7`.
3. **Rejected — Both Services on Render Free:** Causes double cold-start (both Frontend and Backend sleep after 15 minutes idle), whereas Vercel Frontend never sleeps.
