# Google Gemini 4 (Interactions API v1) Full-Stack AI Upgrade Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Upgrade the platform's AI engine to Google Gemini 4 (`google-genai >= 3.2.0`, Interactions API `v1` with `gemini-4-carbon`, `gemini-4-argon`, `gemini-4-hydrogen`, and `gemini-3.5-flash-lite`) across Modules 01, 02, 03, 05, and the Module 07 API Connector Console with live connection testing, automatic tier fallback, and `store=False` Zero-Retention privacy.

**Architecture:** Introduce `backend/services/llm_gateway.py` wrapping the official `google-genai` Interactions API (`client.interactions.create(..., store=False)`) alongside OpenAI-compatible fallback, resolving credentials from the tenant's active `api_connectors` record or `GEMINI_API_KEY` env var. Wire multi-turn RAG synthesis into M01, Pydantic-validated structured JSON generation into M02, hybrid NĐ30-compliant body authoring + review into M03, full-dossier synthesis into M05, and a Gemini 4 preset + live probe UI into M07 (`m07-admin.tsx`).

**Tech Stack:** Python 3.12, FastAPI, `google-genai>=3.2.0` (`Interactions API v1`), Pydantic v2, `httpx`, React 19, React Router v7 SSR, TypeScript.

**Spec:** `docs/superpowers/specs/2026-11-20-gemini-4-llm-upgrade-design.md`

## Global Constraints

- Use ONLY `google-genai>=3.2.0` (`from google import genai` and `client.interactions.create`); NEVER use deprecated `google-generativeai` or deprecated `gemini-2.5-*` / `gemini-2.0-*` / `gemini-1.5-*` model IDs.
- Every `client.interactions.create(...)` call MUST set `store=False` to enforce commune Zero-Retention privacy for citizen dossiers and internal drafts.
- NEVER store, log, commit, or transmit a user's personal Google/Gmail password anywhere in code, tests, configs, or database tables; authenticate to Gemini exclusively via `GEMINI_API_KEY` (`AIza...`) or M07 `api_connectors.api_key`.
- All API responses and exception messages MUST redact API keys (`mask_secret` / regex redaction) so raw `AIza...` or `sk-...` secrets never leak to clients or `audit_logs`.
- Preserve 100% deterministic offline fallback when no API key is configured so all existing 81 Backend tests and 47 Frontend tests remain green without network calls.
- Do NOT modify `.github/workflows/ci-deploy.yml` in `backend/` or `app/`.

## Review Focus

- **Tier/quota error on `gemini-4-carbon` (`429` / `403` / `404` on free-tier AI Studio keys):** When a higher-tier model fails with quota/permission/not-found, `llm_gateway.py` must automatically cascade through `gemini-4-argon` → `gemini-4-hydrogen` → `gemini-3.5-flash-lite` before falling back to deterministic synthesis.
- **Zero-Retention privacy violation (`store=True` default in Interactions API):** Every `interactions.create` invocation across text generation, structured output, and M07 probe must explicitly pass `store=False`.
- **Malformed JSON or incomplete option list from LLM in M02 (`analyze_extended_options`):** Invalid JSON, fewer than 3 options, or empty `pros`/`cons` must be caught by Pydantic validation and fall back cleanly to deterministic 3-option output without raising HTTP 500.
- **LLM breaking Nghị định 30/2020/NĐ-CP header/signer compliance in M03 (`generate_administrative_draft`):** LLM-generated body text must be sanitized of duplicate headers/signers and embedded inside `build_nd30_draft`'s deterministic header, symbol, `Nơi nhận`, and `TM. ỦY BAN NHÂN DÂN` / `CHỦ TỊCH` signer block so `audit_nd30_draft` still passes 5/5 criteria.
- **Raw API key leakage in M07 `/test` error messages or connector payloads:** Exceptions thrown by SDK/HTTP calls containing an API key string must be scrubbed before returning `detail` or writing `audit_logs`.

---

## File Structure

- Modify: `backend/requirements.txt` — Add `google-genai>=3.2.0`.
- Create: `backend/services/llm_gateway.py` — `GEMINI_SUPPORTED_MODELS`, `LlmConfig`, `LlmGenerationResult`, `resolve_active_llm_config`, `scrub_secrets`, `generate_llm_text`, `generate_llm_structured`, and `probe_llm_connector` with `store=False` and model cascade fallback.
- Modify: `backend/db.py` — Seed default `api_connectors` row with `provider="google-gemini"`, `base_url="https://generativelanguage.googleapis.com"`, `model_name="gemini-4-hydrogen"` (and migrate untouched `gpt-4o-mini` empty-key rows).
- Modify: `backend/schemas.py` — Add `ConnectorProbeRequest` and `M02StructuredOption` / `M02StructuredResponse`.
- Modify: `backend/services/nd30_engine.py` — Add optional `custom_body_lines: list[str] | None = None` parameter to `build_nd30_draft` + `sanitize_llm_nd30_body(raw_text: str) -> list[str]` so Gemini 4 authors rich body clauses without corrupting deterministic NĐ30 header/footer blocks.
- Modify: `backend/services/ai_engine.py` — Upgrade `run_assistant_turn` (M01 multi-turn + 12k file context + `model_used` metadata + off-topic legal guardrail), `analyze_extended_options` (M02 structured JSON via Gemini 4), `generate_administrative_draft` & `audit_administrative_draft` (M03 hybrid NĐ30 + Gemini 4), and `process_session_files` (M05 full-dossier synthesis + preserved conflict highlights).
- Modify: `backend/routers/ops_and_admin.py` — Add `GET /api/m07/llm-models` (or include presets in `/api/m07/api-connectors`) and `POST /api/m07/api-connectors/{connector_id}/test`.
- Create: `backend/tests/test_gemini_llm_gateway.py` — Unit/API tests verifying `store=False`, `gemini-4-carbon -> gemini-4-argon -> gemini-4-hydrogen` cascade fallback, M01/M02/M03/M05 Gemini synthesis + deterministic fallbacks, NĐ30 5/5 audit preservation, and API key scrubbing on `/test`.
- Modify: `app/app/lib/api.ts` — Add `GEMINI_MODEL_PRESETS`, `ConnectorProbeResponse`, `probeApiConnector`, and optional `model_used?: string` on `SessionMessageItem` / `ExtendedAnalyzeResponse` / `SessionProcessResult`.
- Modify: `app/app/routes/m07-admin.tsx` & `app/app/routes/m01-assistant.tsx` — Upgrade M07 API Connector tab with Google Gemini provider selector, 4 Gemini 4 model presets, AI Studio key guide link (`https://aistudio.google.com/apikey`), and **Kiểm tra kết nối AI** live test button; show subtle `model_used` badge on M01 assistant replies when powered by live Gemini 4.
- Create: `app/tests/gemini-connector-ui.test.ts` — Frontend unit tests for `GEMINI_MODEL_PRESETS` (asserting zero deprecated `gemini-2.5`/`2.0`/`1.5` models), `probeApiConnector`, and M07/M01 UI integration.
- Modify: `deploy/standalone-backend/render.yaml` & `deploy/standalone-backend/.env.example` — Document `GEMINI_API_KEY` and `GEMINI_MODEL=gemini-4-hydrogen`.

---

### Task 1: Gemini 4 `llm_gateway.py` (`google-genai >= 3.2.0`), Cascade Fallback, `store=False` & M07 Probe Endpoint

**Files:**
- Modify: `backend/requirements.txt`
- Create: `backend/services/llm_gateway.py`
- Modify: `backend/db.py`
- Modify: `backend/schemas.py`
- Modify: `backend/routers/ops_and_admin.py`
- Modify: `deploy/standalone-backend/render.yaml`
- Modify: `deploy/standalone-backend/.env.example`
- Create: `backend/tests/test_gemini_llm_gateway.py`

**Interfaces:**
- Produces:
  - `backend/services/llm_gateway.py`:
    - `GEMINI_MODEL_CASCADE: tuple[str, ...] = ("gemini-4-carbon", "gemini-4-argon", "gemini-4-hydrogen", "gemini-3.5-flash-lite")`
    - `LlmGenerationResult(text: str | None, model_used: str | None, provider: str | None)`
    - `resolve_active_llm_config(db_path: Path | str | None = None) -> LlmConfig | None`
    - `generate_llm_text(system_instruction: str, user_input: str | list[dict[str, Any]], *, temperature: float = 0.2, db_path: Path | str | None = None) -> LlmGenerationResult`
    - `generate_llm_structured(system_instruction: str, user_input: str, schema_cls: type[TModel], *, temperature: float = 0.25, db_path: Path | str | None = None) -> tuple[TModel | None, str | None]`
    - `probe_llm_connector(*, provider: str, base_url: str, model_name: str, api_key: str) -> dict[str, Any]`
  - HTTP Endpoint:
    - `POST /api/m07/api-connectors/{connector_id}/test` (`ConnectorProbeRequest { provider?, base_url?, model_name?, api_key? }`) -> `{"ok": bool, "provider": str, "resolved_model": str, "latency_ms": int, "sample_reply": str, "detail": str}`

- [ ] **Step 1: Merge `feat/rbac-login-viewer-vnsearch` into `feat/ubnd-ai-7-modules`, cut `feat/gemini-4-llm-upgrade`, install `google-genai>=3.2.0` in `.venv`, and write failing gateway tests**

Run branch setup and install `google-genai>=3.2.0` into `.venv`, then create `backend/tests/test_gemini_llm_gateway.py` testing:
1. `test_gemini_gateway_enforces_store_false_and_cascades_on_tier_quota_error` (asserts `interactions.create` receives `store=False`, and when `gemini-4-carbon` raises a `429`/`403` error, it retries `gemini-4-argon` and returns `model_used == "gemini-4-argon"`).
2. `test_m07_connector_defaults_to_google_gemini_and_probe_scrubs_api_keys` (asserts seeded connector uses `provider == "google-gemini"` and `model_name == "gemini-4-hydrogen"`, and when a probe fails with an exception containing `"AIzaSySecretKey123456"`, neither the HTTP response nor `audit_logs` contains `"AIzaSySecretKey123456"`).

- [ ] **Step 2: Run `test_gemini_llm_gateway.py` to confirm failure**

Run: `.venv/bin/python -m unittest backend/tests/test_gemini_llm_gateway.py -v`  
Expected: FAIL with `ModuleNotFoundError: No module named 'backend.services.llm_gateway'`.

- [ ] **Step 3: Implement `llm_gateway.py`, DB connector migration, and `POST /api/m07/api-connectors/{connector_id}/test`**

1. Add `google-genai>=3.2.0` to `backend/requirements.txt` and document `GEMINI_API_KEY` / `GEMINI_MODEL=gemini-4-hydrogen` in `deploy/standalone-backend/.env.example` and `render.yaml` (`sync: false` placeholder or comment so Render builds cleanly).
2. Implement `backend/services/llm_gateway.py` using `from google import genai`:
   - Normalize deprecated model names (`gemini-2.5-*`, `gemini-2.0-*`, `gemini-1.5-*` -> `"gemini-4-hydrogen"`).
   - Always pass `store=False`, `system_instruction=system_instruction`, and `generation_config={"temperature": temperature}` to `client.interactions.create(...)`.
   - For `generate_llm_structured`, pass top-level `response_format={"type": "text", "mime_type": "application/json", "schema": schema_cls.model_json_schema()}` and parse `interaction.output_text` via `schema_cls.model_validate_json(...)`.
   - Implement `scrub_secrets(text: str, raw_key: str = "") -> str` stripping `raw_key`, `AIza[0-9A-Za-z_-]{16,}`, and `sk-[0-9A-Za-z_-]{16,}`.
3. Update `backend/db.py` (`init_db`) to seed `Google Gemini 4 (Interactions API v1)` (`provider="google-gemini"`, `model_name="gemini-4-hydrogen"`) and upgrade untouched `gpt-4o-mini` default rows with empty `api_key`.
4. Add `ConnectorProbeRequest` in `backend/schemas.py` and `POST /api/m07/api-connectors/{connector_id}/test` + `supported_models` metadata on `GET /api/m07/api-connectors` in `backend/routers/ops_and_admin.py`.

- [ ] **Step 4: Run Backend test suite to verify GREEN**

Run: `.venv/bin/python -m unittest discover -s backend/tests -p "test_*.py"`  
Expected: All Backend tests PASS.

- [ ] **Step 5: Commit Task 1**

```bash
git add backend/ deploy/
git commit -m "feat(llm): add Google Gemini 4 Interactions API gateway, model cascade, and M07 probe"
```

---

### Task 2: Upgrade M01, M02, M03 & M05 Synthesis with Gemini 4 (`ai_engine.py` & `nd30_engine.py`)

**Files:**
- Modify: `backend/schemas.py`
- Modify: `backend/services/nd30_engine.py`
- Modify: `backend/services/ai_engine.py`
- Modify: `backend/tests/test_gemini_llm_gateway.py`

**Interfaces:**
- Consumes: `generate_llm_text`, `generate_llm_structured`, `LlmGenerationResult` from Task 1.
- Produces:
  - `M01` `reply` includes `"model_used": str | None`
  - `M02` `ExtendedAnalyzeResponse` includes `"model_used": str | None` and 3 validated `options`
  - `M03` `generate_administrative_draft` returns NĐ30-valid `draft_text` + `"model_used": str | None`; `audit_administrative_draft` enriches `summary` + `"model_used": str | None`
  - `M05` `process_session_files` returns Gemini-synthesized `result_markdown` + deterministic `highlights` + `"model_used": str | None`

- [ ] **Step 1: Write failing tests in `backend/tests/test_gemini_llm_gateway.py` for M01, M02, M03, and M05 Gemini 4 synthesis & guardrails**

Add tests verifying:
1. `test_m01_uses_gemini_with_history_and_blocks_off_topic_hallucination` (when `matched_docs` exist, M01 calls `generate_llm_text` with prior turn history and sets `reply["model_used"] == "gemini-4-hydrogen"`; when query is off-topic `"cách nấu phở bò ngon"` with `matched_docs == []` and no session files in `nghiep_vu` mode, M01 returns the deterministic legal warning without hallucinating).
2. `test_m02_uses_structured_gemini_json_and_falls_back_on_malformed_schema` (valid structured JSON returns custom Gemini 4 options + `model_used`; malformed JSON / `<3` options falls back cleanly to 3 deterministic options without 500).
3. `test_m03_hybrid_nd30_draft_strips_duplicate_llm_headers_and_passes_five_audit_criteria` (even if LLM output contains duplicate `"CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM"` or `"Nơi nhận:"`, `sanitize_llm_nd30_body` strips them and embeds the body inside `build_nd30_draft` so `audit_administrative_draft` still passes 5/5 criteria).
4. `test_m05_combines_deterministic_conflict_highlights_with_gemini_executive_report` (preserves `highlights` from `run_structured_session_processing` while upgrading `result_markdown` with Gemini 4 analysis).

- [ ] **Step 2: Run `test_gemini_llm_gateway.py` to confirm failure**

Run: `.venv/bin/python -m unittest backend/tests/test_gemini_llm_gateway.py -v`  
Expected: FAIL (`KeyError: 'model_used'` / `ImportError: sanitize_llm_nd30_body`).

- [ ] **Step 3: Implement Gemini 4 synthesis across `nd30_engine.py` and `ai_engine.py`**

1. In `backend/schemas.py`: define `M02StructuredOption` (`code`, `title`, `summary`, `pros: list[str]`, `cons: list[str]`, `feasibility`) and `M02StructuredResponse` (`options: list[M02StructuredOption]` with validator requiring `len(options) == 3` and non-empty `pros`/`cons`).
2. In `backend/services/nd30_engine.py`: implement `sanitize_llm_nd30_body(raw_text: str) -> list[str]` (strips markdown code fences, duplicate motto/agency headers, and trailing `Nơi nhận:` / signer blocks) and add optional `custom_body_lines: list[str] | None = None` to `build_nd30_draft`.
3. In `backend/services/ai_engine.py`: replace `_try_live_llm` with `llm_gateway` calls across `run_assistant_turn` (M01), `analyze_extended_options` (M02), `generate_administrative_draft` & `audit_administrative_draft` (M03), and `process_session_files` (M05), always appending `LEGAL_RESPONSIBILITY_NOTE` if absent and falling back seamlessly when `model_used is None`.

- [ ] **Step 4: Run full Backend test suite**

Run: `.venv/bin/python -m unittest discover -s backend/tests -p "test_*.py"`  
Expected: All Backend tests PASS.

- [ ] **Step 5: Commit Task 2**

```bash
git add backend/
git commit -m "feat(ai): upgrade M01, M02, M03, and M05 synthesis with Gemini 4 and ND30 guardrails"
```

---

### Task 3: Frontend Gemini 4 Connector Console (`M07`), Live Probe Button & AI Model Badge (`M01`)

**Files:**
- Modify: `app/app/lib/api.ts`
- Modify: `app/app/routes/m07-admin.tsx`
- Modify: `app/app/routes/m01-assistant.tsx`
- Create: `app/tests/gemini-connector-ui.test.ts`

**Interfaces:**
- Consumes: `POST /api/m07/api-connectors/{id}/test` from Task 1, `reply.model_used` from Task 2.
- Produces:
  - `app/app/lib/api.ts`:
    - `GEMINI_MODEL_PRESETS` (`gemini-4-carbon`, `gemini-4-argon`, `gemini-4-hydrogen`, `gemini-3.5-flash-lite`)
    - `probeApiConnector(connectorId: number, payload: { provider: string; base_url: string; model_name: string; api_key?: string | null }): Promise<ConnectorProbeResponse>`

- [ ] **Step 1: Write failing Frontend unit tests in `app/tests/gemini-connector-ui.test.ts`**

Create `app/tests/gemini-connector-ui.test.ts` asserting:
1. `GEMINI_MODEL_PRESETS` includes `gemini-4-carbon`, `gemini-4-argon`, `gemini-4-hydrogen`, `gemini-3.5-flash-lite` and contains ZERO deprecated `gemini-2.5`, `gemini-2.0`, or `gemini-1.5` entries.
2. `m07-admin.tsx` renders provider selection (`google-gemini` / `openai-compatible`), Gemini 4 model presets, safe link `https://aistudio.google.com/apikey`, and live probe trigger (`probeApiConnector`), obeying `ui-design-a11y.test.ts` rules (no `transition-all`, no ASCII `...` in string literals).
3. `m01-assistant.tsx` displays `msg.model_used` badge when present on assistant turns.

- [ ] **Step 2: Run Frontend tests to confirm failure**

Run: `cd app && npm test`  
Expected: FAIL (`GEMINI_MODEL_PRESETS` not exported from `../app/lib/api.ts`).

- [ ] **Step 3: Implement `GEMINI_MODEL_PRESETS`, `probeApiConnector`, M07 Gemini 4 Console, and M01 model badge**

1. Update `app/app/lib/api.ts` with `GEMINI_MODEL_PRESETS`, `ConnectorProbeResponse`, `probeApiConnector`, and optional `model_used?: string | null` on response interfaces.
2. Update `app/app/routes/m07-admin.tsx` (**Tab 3: Cổng API đấu nối**):
   - Provider `<Select>` (`google-gemini` vs `openai-compatible`), auto-setting `base_url` to `https://generativelanguage.googleapis.com` and `model_name` to `gemini-4-hydrogen` when switching to Gemini.
   - Gemini 4 Model `<Select>` (`gemini-4-carbon`, `gemini-4-argon`, `gemini-4-hydrogen`, `gemini-3.5-flash-lite`) when `provider === "google-gemini"`, plus freeform input for `openai-compatible`.
   - Guidance callout with external link `https://aistudio.google.com/apikey` (`target="_blank" rel="noopener noreferrer"`) explaining how to create a `GEMINI_API_KEY` (`AIza…`) from the user's Google account without exposing their Gmail password.
   - **Kiểm tra kết nối AI** button calling `probeApiConnector` and displaying real latency (`ms`), resolved model, and test reply.
3. Update `app/app/routes/m01-assistant.tsx` to display a compact badge (`Gemini · {msg.model_used}`) next to the assistant mode badge whenever `msg.model_used` is returned.

- [ ] **Step 4: Run full Backend tests, Frontend tests, TypeScript check, and production SSR build**

Run: `.venv/bin/python -m unittest discover -s backend/tests -p "test_*.py" && (cd app && npm test && npm run typecheck && npm run build)`  
Expected: All Backend tests PASS, all Frontend tests PASS, `tsc` exits `0`, and `react-router build` succeeds cleanly.

- [ ] **Step 5: Commit Task 3**

```bash
git add app/
git commit -m "feat(frontend): add Gemini 4 connector presets, live probe in M07, and M01 model badge"
```
