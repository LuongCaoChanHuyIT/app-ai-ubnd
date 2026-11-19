# Render.com (Backend) + Vercel `congtytnhhdaututh79-s-projects` (Frontend) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Configure, sync, and deploy `ubnd-ai-backend` onto `https://dashboard.render.com/` (Free Docker Web Service) and `ubnd-ai-frontend` onto `https://vercel.com/congtytnhhdaututh79-s-projects` (Vercel Hobby/Team SSR + Edge CDN), wired together end-to-end.

**Architecture:** Backend adds trailing-slash normalization on `UBND_ALLOWED_ORIGINS`, regex origin matching (`UBND_ALLOW_ORIGIN_REGEX`) for Vercel production & team preview URLs (`*.vercel.app`), and a Render Free Docker Blueprint (`render.yaml`). Frontend adds a Vercel Node SSR entrypoint (`api/ssr.js` using `@react-router/node` `createRequestListener` + `vercel.json` with `"framework": null` and `"maxDuration": 60`), a same-origin `/api/*` SSR proxy fallback (`app/app/routes/api-proxy.ts`) with loop protection, and a `35000ms` cold-start timeout on `fetchBackendHello`, then pushes to both GitHub repos and deploys live on Render + Vercel (`congtytnhhdaututh79-s-projects`).

**Tech Stack:** Python `3.12+` / FastAPI / Docker / Render Blueprint (`render.yaml`), TypeScript / Node.js `22+` / React Router `v8.5` SSR (`@react-router/node`) / Vercel Functions (`vercel.json`), GitHub CLI (`gh`), Browser Subagent (Render & Vercel Dashboards).

**Spec:** `docs/superpowers/specs/2026-11-19-render-vercel-free-deploy-design.md`

## Global Constraints

- `LuongCaoChanHuyIT/app-ai-ubnd` (`origin`) MUST NOT be pushed to or modified on GitHub.
- `app/vercel.json` MUST explicitly set `"framework": null` (bypassing Vercel's React Router v7 preset), `"outputDirectory": "build/client"`, and `"maxDuration": 60` + `"includeFiles": "build/server/**"` on `api/ssr.js`.
- Backend `render.yaml` MUST target `runtime: docker`, `plan: free`, `healthCheckPath: /api/health`, keeping `--workers 1` in `Dockerfile`.
- `/api/*` SSR proxy (`app/app/routes/api-proxy.ts`) MUST preserve binary `multipart/form-data` bodies, auth headers, query strings, and upstream HTTP status codes, and MUST block self-proxy loops (`X-UBND-Proxy-Hop`) with `HTTP 502`.
- Local clones `/home/fedora/Documents/UBND-AI-Support/ubnd-ai-backend` and `/home/fedora/Documents/UBND-AI-Support/ubnd-ai-frontend` MUST be fast-forwarded via `git pull --ff-only` after syncing GitHub.

## Review Focus

- `UBND_ALLOWED_ORIGINS="https://ubnd-ai-frontend.vercel.app///, https://ubnd-ai-frontend-congtytnhhdaututh79-s-projects.vercel.app/"` with trailing slashes must match browser `Origin` headers without trailing slashes, and `UBND_ALLOW_ORIGIN_REGEX` must match Vercel team preview subdomains.
- Leaving `"framework"` unset in `vercel.json` would trigger Vercel's incompatible `@vercel/react-router` v7 builder — tests must verify `"framework": null`, `"maxDuration": 60`, and real HTTP SSR execution through `app/api/ssr.js` after `npm run build`.
- Misconfiguring `API_BASE_URL` on Vercel to point to the Vercel Frontend URL itself must be caught on hop 2 via `X-UBND-Proxy-Hop` and return `HTTP 502` JSON instead of infinite recursion.
- Uploading a `multipart/form-data` file or receiving a `413`/`403` error through `/api/*` SSR proxy must preserve exact bytes, status code, and Vietnamese error JSON; unreachable Backend must return `HTTP 502` JSON without crashing SSR.
- Render Free Backend cold-starting (~30s) when `/hello-check` loads must not fail at `4000ms` (`fetchBackendHello` defaults to `35000ms` while allowing explicit `timeoutMs` override in tests).

---

### Task 1: Backend CORS Trailing-Slash/Regex Support & Render Free Blueprint

**Files:**
- Modify: `backend/main.py:28-55`
- Create: `deploy/standalone-backend/render.yaml`
- Modify: `deploy/standalone-backend/.env.example`
- Modify: `deploy/standalone-backend/README.md`
- Test: `backend/tests/test_production_config.py`

**Interfaces:**
- Consumes: `os.environ["UBND_ALLOWED_ORIGINS"]`, `os.environ["UBND_ALLOW_ORIGIN_REGEX"]`
- Produces:
  - `_resolve_allowed_origins() -> list[str]` in `backend/main.py` stripping whitespace and trailing `/`
  - `_resolve_allow_origin_regex() -> str | None` in `backend/main.py` passed to `CORSMiddleware(allow_origin_regex=...)`
  - `deploy/standalone-backend/render.yaml` (`type: web`, `name: ubnd-ai-backend`, `runtime: docker`, `plan: free`, `healthCheckPath: /api/health`)

- [ ] **Step 1: Write failing CORS normalization & regex test in `backend/tests/test_production_config.py`**

Add to `ProductionConfigTests`:

```python
    def test_allowed_origins_strips_trailing_slashes_and_supports_vercel_origin_regex(self) -> None:
        with patch.dict(
            os.environ,
            {
                "UBND_ENV": "production",
                "UBND_ALLOWED_ORIGINS": "https://ubnd-ai-frontend.vercel.app///, https://custom.ubnd.vn/ ",
                "UBND_ALLOW_ORIGIN_REGEX": r"^https://ubnd-ai-frontend(-[a-z0-9-]+)?\.vercel\.app$",
                "UBND_DB_PATH": str(self.db_path),
            },
        ):
            prod_app = create_app()
            client = TestClient(prod_app)

            res_exact = client.options(
                "/api/health",
                headers={
                    "Origin": "https://ubnd-ai-frontend.vercel.app",
                    "Access-Control-Request-Method": "POST",
                },
            )
            self.assertEqual(
                res_exact.headers.get("access-control-allow-origin"),
                "https://ubnd-ai-frontend.vercel.app",
            )

            res_preview = client.options(
                "/api/health",
                headers={
                    "Origin": "https://ubnd-ai-frontend-congtytnhhdaututh79-s-projects.vercel.app",
                    "Access-Control-Request-Method": "POST",
                },
            )
            self.assertEqual(
                res_preview.headers.get("access-control-allow-origin"),
                "https://ubnd-ai-frontend-congtytnhhdaututh79-s-projects.vercel.app",
            )
```

- [ ] **Step 2: Run Backend test to verify failure**

Run: `.venv/bin/python -m unittest backend/tests/test_production_config.py -v`
Expected: FAIL (`AssertionError: None != 'https://ubnd-ai-frontend.vercel.app'`).

- [ ] **Step 3: Implement CORS normalization + `UBND_ALLOW_ORIGIN_REGEX` in `backend/main.py` and create `deploy/standalone-backend/render.yaml`**

- In `backend/main.py`:
  - Strip trailing slashes in `_resolve_allowed_origins()`: `parsed = [item.strip().rstrip("/") for item in raw.split(",") if item.strip().rstrip("/")]`.
  - Add `_resolve_allow_origin_regex() -> str | None` returning `os.environ.get("UBND_ALLOW_ORIGIN_REGEX", "").strip() or None`, and pass `allow_origin_regex=_resolve_allow_origin_regex()` to `CORSMiddleware`.
- Create `deploy/standalone-backend/render.yaml` with `plan: free`, `runtime: docker`, `healthCheckPath: /api/health`, `UBND_ENV=production`, `UBND_DB_PATH=/var/lib/ubnd-ai/ubnd_ai.db`, `UBND_ALLOWED_ORIGINS=https://ubnd-ai-frontend.vercel.app`, and `UBND_ALLOW_ORIGIN_REGEX=^https://ubnd-ai-frontend(-[a-z0-9-]+)?\.vercel\.app$`.
- Update `deploy/standalone-backend/.env.example` and `deploy/standalone-backend/README.md` with Render Dashboard instructions.

- [ ] **Step 4: Run Backend test suite to verify GREEN**

Run: `.venv/bin/python -m unittest discover -s backend/tests -v`
Expected: 100% PASS.

- [ ] **Step 5: Commit Task 1**

```bash
git add backend/main.py backend/tests/test_production_config.py deploy/standalone-backend/render.yaml deploy/standalone-backend/.env.example deploy/standalone-backend/README.md
git commit -m "feat(backend): normalize CORS trailing slashes, add Vercel origin regex and Render blueprint"
```

---

### Task 2: Frontend Vercel Node SSR Entrypoint (`vercel.json` + `api/ssr.js`), `/api/*` Proxy & Cold-Start Timeout

**Files:**
- Create: `app/app/routes/api-proxy.ts`
- Modify: `app/app/routes.ts:1-14`
- Modify: `app/app/lib/api.ts:450-490`
- Create: `app/api/ssr.js`
- Create: `app/vercel.json`
- Create: `app/render.yaml`
- Modify: `app/.dockerignore`
- Modify: `app/README.md`
- Test: `app/tests/api-client.test.ts`

**Interfaces:**
- Consumes: `resolveServerApiBase()` from `app/app/lib/api.ts`, `createRequestListener` from `@react-router/node`
- Produces:
  - `proxyApiRequest(request: Request): Promise<Response>`, `loader`, and `action` in `app/app/routes/api-proxy.ts`
  - `route("api/*", "routes/api-proxy.ts")` in `app/app/routes.ts`
  - `fetchBackendHello(options?: { baseUrl?: string; name?: string; timeoutMs?: number }): Promise<HelloResult>` defaulting `timeoutMs` to `35000`
  - `app/api/ssr.js` default-exporting a Node `RequestListener` backed by `../build/server/index.js`
  - `app/vercel.json` (`"framework": null`, `"outputDirectory": "build/client"`, `maxDuration: 60`, `includeFiles: "build/server/**"`)

- [ ] **Step 1: Write failing tests in `app/tests/api-client.test.ts`**

Add tests covering:
1. `proxyApiRequest` forwards GET query params, POST JSON, binary `multipart/form-data`, `X-Actor-Email`, `X-Tenant-Slug`, and upstream `413` JSON responses to `process.env.API_BASE_URL`.
2. `proxyApiRequest` returns `HTTP 502` JSON when `X-UBND-Proxy-Hop` is present (loop protection) or when `API_BASE_URL` points to an closed port (network error protection).
3. `fetchBackendHello` accepts `timeoutMs` (aborting cleanly when `timeoutMs: 60` against a `250ms` delayed server, and succeeding with default timeout against a `120ms` server).
4. `app/vercel.json` pins `"framework": null`, `"outputDirectory": "build/client"`, `"maxDuration": 60`, and `"includeFiles": "build/server/**"`.

- [ ] **Step 2: Run Frontend tests to verify failure**

Run: `cd app && npm test`
Expected: FAIL (`ERR_MODULE_NOT_FOUND` for `../app/routes/api-proxy.ts`).

- [ ] **Step 3: Implement `api-proxy.ts`, `routes.ts`, `fetchBackendHello` timeout, `api/ssr.js`, `vercel.json`, `render.yaml`, `.dockerignore`, and `README.md`**

- Implement `app/app/routes/api-proxy.ts` and register `route("api/*", "routes/api-proxy.ts")` in `app/app/routes.ts`.
- Update `fetchBackendHello` in `app/app/lib/api.ts` with `const timeoutMs = options?.timeoutMs ?? 35000;`.
- Create `app/api/ssr.js`:
  ```javascript
  import { createRequestListener } from "@react-router/node";
  import * as serverBuild from "../build/server/index.js";

  export default createRequestListener({
    build: serverBuild,
    mode: process.env.NODE_ENV ?? "production",
  });
  ```
- Create `app/vercel.json` (`"framework": null`, `"buildCommand": "npm run build"`, `"outputDirectory": "build/client"`, `functions["api/ssr.js"]` with `"includeFiles": "build/server/**"`, `"maxDuration": 60`, and rewrite `"/((?!assets/|favicon\\.ico).*)"` -> `"/api/ssr"`).
- Create `app/render.yaml` as fallback Docker blueprint, add `api` and `vercel.json` to `app/.dockerignore`, and update `app/README.md` with Vercel (`congtytnhhdaututh79-s-projects`) + Render deployment steps.

- [ ] **Step 4: Run Frontend tests, typecheck, production build, and live `api/ssr.js` smoke test**

Run:
```bash
cd app && npm test && npm run typecheck && npm run build && node -e '
import http from "node:http";
import handler from "./api/ssr.js";
const srv = http.createServer(handler);
await new Promise((r) => srv.listen(0, "127.0.0.1", r));
const port = srv.address().port;
const res = await fetch(`http://127.0.0.1:${port}/hello-check`);
const html = await res.text();
srv.close();
if (res.status !== 200 || !html.includes("Bộ Trợ lý AI")) process.exit(1);
console.log("Vercel api/ssr.js smoke OK:", res.status);
'
```
Expected: All tests PASS, build succeeds, and `Vercel api/ssr.js smoke OK: 200`.

- [ ] **Step 5: Commit Task 2**

```bash
git add app/app/routes/api-proxy.ts app/app/routes.ts app/app/lib/api.ts app/tests/api-client.test.ts app/api/ssr.js app/vercel.json app/render.yaml app/.dockerignore app/README.md
git commit -m "feat(frontend): add Vercel SSR entrypoint, /api/* proxy fallback, and 35s cold-start timeout"
```

---

### Task 3: Sync Standalone Repositories on GitHub & Local Clones

**Files:**
- Modify: `deploy/scripts/split-and-push-repos.sh:90-108`
- Modify: `backend/tests/test_split_repos.py`

**Interfaces:**
- Consumes: `deploy/standalone-backend/render.yaml` (Task 1), `app/vercel.json`, `app/api/ssr.js`, `app/render.yaml`, `app/app/routes/api-proxy.ts` (Task 2)
- Produces:
  - Updated `LuongCaoChanHuyIT/ubnd-ai-backend` (`main`) and `/home/fedora/Documents/UBND-AI-Support/ubnd-ai-backend`
  - Updated `LuongCaoChanHuyIT/ubnd-ai-frontend` (`main`) and `/home/fedora/Documents/UBND-AI-Support/ubnd-ai-frontend`

- [ ] **Step 1: Add failing export tests in `backend/tests/test_split_repos.py`**

Assert `--export-only` outputs `render.yaml` in `ubnd-ai-backend` and `vercel.json`, `api/ssr.js`, `render.yaml`, and `app/routes/api-proxy.ts` in `ubnd-ai-frontend`.

- [ ] **Step 2: Run `test_split_repos.py` to verify failure**

Run: `.venv/bin/python -m unittest backend/tests/test_split_repos.py -v`
Expected: FAIL (`AssertionError: False is not true` on `be_root / "render.yaml"`).

- [ ] **Step 3: Copy `render.yaml` in `deploy/scripts/split-and-push-repos.sh`**

Add `cp "${REPO_ROOT}/deploy/standalone-backend/render.yaml" "${be_out}/render.yaml"` inside `stage_repositories()`.

- [ ] **Step 4: Run tests, commit, push to both standalone GitHub repos, and fast-forward both local clones**

Run:
```bash
.venv/bin/python -m unittest discover -s backend/tests -v && (cd app && npm test)
git add deploy/scripts/split-and-push-repos.sh backend/tests/test_split_repos.py docs/superpowers/specs/2026-11-19-render-vercel-free-deploy-design.md docs/superpowers/plans/2026-11-19-render-vercel-free-deploy.md
git commit -m "feat(deploy): sync Render and Vercel deployment manifests to standalone repos"
bash deploy/scripts/split-and-push-repos.sh
git -C /home/fedora/Documents/UBND-AI-Support/ubnd-ai-backend pull --ff-only
git -C /home/fedora/Documents/UBND-AI-Support/ubnd-ai-frontend pull --ff-only
git ls-remote https://github.com/LuongCaoChanHuyIT/app-ai-ubnd.git
```
Expected: 100% PASS, `ubnd-ai-backend` and `ubnd-ai-frontend` updated on GitHub and locally, `app-ai-ubnd` still at `158cc0db6003a32031db9dec93f6621667e2a208`.

---

### Task 4: Live Provisioning & Deployment on Render Dashboard + Vercel (`congtytnhhdaututh79-s-projects`)

**Files:**
- None (executes live browser automation via the `browser` subagent against `https://dashboard.render.com/` and `https://vercel.com/congtytnhhdaututh79-s-projects`)

**Interfaces:**
- Consumes: Live GitHub repos `LuongCaoChanHuyIT/ubnd-ai-backend` and `LuongCaoChanHuyIT/ubnd-ai-frontend` (`main` branch from Task 3)
- Produces:
  - Live Render Backend URL (`https://<backend-service>.onrender.com`) returning `HTTP 200` on `/api/health`
  - Live Vercel Frontend URL (`https://<frontend-project>.vercel.app`) under `congtytnhhdaututh79-s-projects` connected end-to-end to the Render Backend

- [ ] **Step 1: Deploy `ubnd-ai-backend` on `https://dashboard.render.com/` via `browser` subagent**

Invoke `browser` subagent:
- Navigate to `https://dashboard.render.com/`. (If not signed in or if GitHub repository permission for `LuongCaoChanHuyIT/ubnd-ai-backend` needs user approval, pause immediately and ask the user).
- Create a **New Web Service** connected to GitHub repository `LuongCaoChanHuyIT/ubnd-ai-backend` (`main` branch, `Docker` runtime, **`Free`** instance type).
- Configure environment variables:
  - `UBND_ENV` = `production`
  - `UBND_DB_PATH` = `/var/lib/ubnd-ai/ubnd_ai.db`
  - `UBND_ALLOWED_ORIGINS` = `https://ubnd-ai-frontend.vercel.app`
  - `UBND_ALLOW_ORIGIN_REGEX` = `^https://ubnd-ai-frontend(-[a-z0-9-]+)?\.vercel\.app$`
- Deploy, wait for status **Live**, verify `/api/health`, and return the exact `https://<backend>.onrender.com` URL.

- [ ] **Step 2: Deploy `ubnd-ai-frontend` on `https://vercel.com/congtytnhhdaututh79-s-projects` via `browser` subagent**

Invoke/message `browser` subagent:
- Navigate to `https://vercel.com/congtytnhhdaututh79-s-projects` (if login or GitHub App access to `LuongCaoChanHuyIT/ubnd-ai-frontend` is required, pause and ask the user).
- Click **Add New... → Project**, import `LuongCaoChanHuyIT/ubnd-ai-frontend` (`main`).
- Ensure Framework Preset is **Other** (matching `"framework": null` in `vercel.json`), and add Environment Variables (Production, Preview, Development):
  - `API_BASE_URL` = `<exact https://...onrender.com URL from Step 1>`
  - `VITE_API_BASE_URL` = `<exact https://...onrender.com URL from Step 1>`
- Click **Deploy**, wait for deployment Ready, capture the production `.vercel.app` domain, update `UBND_ALLOWED_ORIGINS` on Render if the Vercel project slug differs from `ubnd-ai-frontend`, and verify live workspace + `/hello-check` in the browser!
