import ipaddress
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypeVar
from urllib.parse import urlparse

import httpx
from google import genai
from pydantic import BaseModel

from backend.db import get_conn

TModel = TypeVar("TModel", bound=BaseModel)

DEFAULT_GEMINI_BASE_URL = "https://generativelanguage.googleapis.com"
DEFAULT_GEMINI_MODEL = "gemini-4-hydrogen"

_BLOCKED_METADATA_HOSTS = {
    "metadata.google.internal",
    "metadata",
    "169.254.169.254",
    "100.100.100.200",
    "fd00:ec2::254",
}


def validate_safe_connector_base_url(raw_url: str) -> str:
    cleaned = (raw_url or "").strip()
    if not cleaned:
        raise ValueError("Base URL không được để trống.")
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Base URL phải sử dụng giao thức http:// hoặc https:// hợp lệ.")

    host = parsed.hostname.strip().lower()
    if host in _BLOCKED_METADATA_HOSTS or host.endswith(".internal"):
        raise ValueError("Base URL trỏ vào dịch vụ siêu dữ liệu đám mây nội bộ bị từ chối (SSRF).")

    is_prod = os.environ.get("UBND_ENV", "").strip().lower() == "production"
    allow_private = os.environ.get("UBND_ALLOW_PRIVATE_LLM_URL", "").strip().lower() in {
        "1",
        "true",
        "yes",
    }

    try:
        ip_obj = ipaddress.ip_address(host)
    except ValueError:
        ip_obj = None

    if ip_obj is not None:
        mapped = getattr(ip_obj, "ipv4_mapped", None) or ip_obj
        if (
            mapped.is_link_local
            or mapped.is_unspecified
            or mapped.is_multicast
            or str(mapped) in _BLOCKED_METADATA_HOSTS
        ):
            raise ValueError("Base URL trỏ vào địa chỉ link-local/metadata bị từ chối (SSRF).")
        if is_prod and not allow_private and (mapped.is_loopback or mapped.is_private):
            raise ValueError(
                "Môi trường Production chặn kết nối cổng LLM tới địa chỉ mạng nội bộ/loopback."
            )
    elif is_prod and not allow_private and host in {"localhost", "ip6-localhost"}:
        raise ValueError(
            "Môi trường Production chặn kết nối cổng LLM tới địa chỉ mạng nội bộ/localhost."
        )

    return cleaned

GEMINI_MODEL_CASCADE: tuple[str, ...] = (
    "gemini-4-carbon",
    "gemini-4-argon",
    "gemini-4-hydrogen",
    "gemini-3.5-flash-lite",
)

GEMINI_MODEL_PRESETS: list[dict[str, str]] = [
    {
        "id": "gemini-4-carbon",
        "label": "Gemini 4 Carbon (Suy luận chuyên sâu — 1M tokens)",
        "tier": "frontier",
        "description": "Mô hình suy luận biên mạnh nhất cho thẩm định pháp lý phức tạp, đối chiếu hồ sơ nhiều tài liệu và dự thảo văn bản quan trọng.",
    },
    {
        "id": "gemini-4-argon",
        "label": "Gemini 4 Argon (Suy luận hiệu suất cao — 1M tokens)",
        "tier": "reasoning",
        "description": "Cân bằng tối ưu giữa chiều sâu phân tích nghiệp vụ công vụ và tốc độ phản hồi tức thời.",
    },
    {
        "id": "gemini-4-hydrogen",
        "label": "Gemini 4 Hydrogen (Mặc định đa năng tốc độ cao — 1M tokens)",
        "tier": "balanced",
        "description": "Mô hình mặc định ổn định, tốc độ nhanh, tương thích rộng với mọi hạn mức khóa Google AI Studio.",
    },
    {
        "id": "gemini-3.5-flash-lite",
        "label": "Gemini 3.5 Flash-Lite (Siêu tốc, tiết kiệm hạn mức — 1M tokens)",
        "tier": "fast",
        "description": "Phản hồi siêu nhanh với chi phí/hạn mức thấp nhất cho tác vụ tra cứu và tóm tắt thường xuyên.",
    },
]

_DEPRECATED_GEMINI_PREFIXES: tuple[str, ...] = (
    "gemini-2.5",
    "gemini-2.0",
    "gemini-1.5",
    "gemini-1.0",
    "gemini-pro",
)

_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"AIza[0-9A-Za-z_-]{12,}"),
    re.compile(r"sk-[0-9A-Za-z_-]{8,}"),
    re.compile(r"(?i)(key=)[^&\s\"']+"),
    re.compile(r"(?i)(bearer\s+)[0-9A-Za-z._-]+"),
)


@dataclass(frozen=True)
class LlmConfig:
    provider: str
    base_url: str
    model_name: str
    api_key: str


@dataclass(frozen=True)
class LlmGenerationResult:
    text: str | None
    model_used: str | None
    provider: str | None


def scrub_secrets(text: str, raw_key: str = "") -> str:
    cleaned = str(text or "")
    candidate_key = (raw_key or "").strip()
    if len(candidate_key) >= 4:
        cleaned = cleaned.replace(candidate_key, "[REDACTED_API_KEY]")
    cleaned = _SECRET_PATTERNS[0].sub("AIza***REDACTED***", cleaned)
    cleaned = _SECRET_PATTERNS[1].sub("sk-***REDACTED***", cleaned)
    cleaned = _SECRET_PATTERNS[2].sub(r"\1[REDACTED]", cleaned)
    cleaned = _SECRET_PATTERNS[3].sub(r"\1[REDACTED]", cleaned)
    return cleaned


def is_gemini_provider(provider: str, base_url: str = "", api_key: str = "") -> bool:
    p = (provider or "").strip().lower()
    b = (base_url or "").strip().lower()
    k = (api_key or "").strip()
    if p in {"google-gemini", "gemini", "google", "google-ai-studio"}:
        return True
    if "generativelanguage.googleapis.com" in b:
        return True
    if k.startswith("AIza") and p not in {"openai", "openai-compatible"}:
        return True
    return False


def normalize_gemini_model(model_name: str) -> str:
    raw = (model_name or "").strip()
    if raw.startswith("models/"):
        raw = raw[len("models/") :].strip()
    lower = raw.lower()
    if not lower:
        return DEFAULT_GEMINI_MODEL
    if any(lower.startswith(prefix) for prefix in _DEPRECATED_GEMINI_PREFIXES):
        return DEFAULT_GEMINI_MODEL
    if lower.startswith("gpt-"):
        return DEFAULT_GEMINI_MODEL
    return raw


def build_gemini_cascade(preferred_model: str) -> list[str]:
    primary = normalize_gemini_model(preferred_model)
    if primary in GEMINI_MODEL_CASCADE:
        idx = GEMINI_MODEL_CASCADE.index(primary)
        return list(GEMINI_MODEL_CASCADE[idx:])
    fallback_chain = [primary]
    for candidate in (DEFAULT_GEMINI_MODEL, "gemini-3.5-flash-lite"):
        if candidate not in fallback_chain:
            fallback_chain.append(candidate)
    return fallback_chain


def _is_invalid_key_error(err_text: str) -> bool:
    lower = err_text.lower()
    return (
        "api_key_invalid" in lower
        or "api key not valid" in lower
        or "invalid api key" in lower
        or "invalid key" in lower
        or "unauthenticated" in lower
    )


def _should_cascade_gemini_error(exc: Exception) -> bool:
    msg = str(exc or "")
    if _is_invalid_key_error(msg):
        return False
    status_code = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    if status_code in {403, 404, 429, 503}:
        return True
    lower = msg.lower()
    retry_markers = (
        "429",
        "403",
        "404",
        "503",
        "resource_exhausted",
        "permission_denied",
        "not_found",
        "unavailable",
        "quota",
        "rate limit",
        "not supported",
        "overloaded",
    )
    return any(marker in lower for marker in retry_markers)


def _create_gemini_client(api_key: str, base_url: str = "") -> Any:
    cleaned_base = (base_url or "").strip().rstrip("/")
    http_opts: dict[str, Any] = {"retry_options": {"attempts": 1}}
    if cleaned_base and cleaned_base != DEFAULT_GEMINI_BASE_URL:
        http_opts["base_url"] = cleaned_base
    return genai.Client(api_key=api_key, http_options=http_opts)


def resolve_active_llm_config(db_path: Path | str | None = None) -> LlmConfig | None:
    try:
        with get_conn(db_path) as conn:
            row = conn.execute(
                """
                SELECT provider, base_url, model_name, api_key
                FROM api_connectors
                WHERE active = 1
                ORDER BY id ASC
                LIMIT 1
                """
            ).fetchone()
            if row and (row["api_key"] or "").strip():
                raw_provider = (row["provider"] or "google-gemini").strip()
                raw_base = (row["base_url"] or "").strip()
                if raw_base:
                    validate_safe_connector_base_url(raw_base)
                raw_key = row["api_key"].strip()
                raw_model = (row["model_name"] or "").strip()
                if is_gemini_provider(raw_provider, raw_base, raw_key):
                    return LlmConfig(
                        provider="google-gemini",
                        base_url=raw_base or DEFAULT_GEMINI_BASE_URL,
                        model_name=normalize_gemini_model(raw_model),
                        api_key=raw_key,
                    )
                return LlmConfig(
                    provider="openai-compatible",
                    base_url=raw_base or "https://api.openai.com/v1",
                    model_name=raw_model or "gpt-4o-mini",
                    api_key=raw_key,
                )
    except Exception:
        pass

    gemini_env_key = (
        os.getenv("GEMINI_API_KEY", "").strip()
        or os.getenv("GOOGLE_API_KEY", "").strip()
    )
    if gemini_env_key:
        gem_base = (
            os.getenv("GEMINI_BASE_URL", DEFAULT_GEMINI_BASE_URL).strip()
            or DEFAULT_GEMINI_BASE_URL
        )
        try:
            validate_safe_connector_base_url(gem_base)
            return LlmConfig(
                provider="google-gemini",
                base_url=gem_base,
                model_name=normalize_gemini_model(
                    os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
                ),
                api_key=gemini_env_key,
            )
        except ValueError:
            pass

    openai_env_key = os.getenv("LLM_API_KEY", "").strip()
    if openai_env_key:
        oai_base = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1").strip() or "https://api.openai.com/v1"
        try:
            validate_safe_connector_base_url(oai_base)
            return LlmConfig(
                provider="openai-compatible",
                base_url=oai_base,
                model_name=os.getenv("LLM_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini",
                api_key=openai_env_key,
            )
        except ValueError:
            pass

    return None


def _compose_gemini_input(
    user_input: str | list[dict[str, Any]],
    history_steps: list[dict[str, Any]] | None = None,
) -> str | list[dict[str, Any]]:
    if isinstance(user_input, list):
        return user_input
    if not history_steps:
        return user_input
    steps: list[dict[str, Any]] = list(history_steps)
    steps.append(
        {
            "type": "user_input",
            "content": [{"type": "text", "text": user_input}],
        }
    )
    return steps


def _call_openai_compatible_text(
    cfg: LlmConfig,
    system_instruction: str,
    user_input: str | list[dict[str, Any]],
    history_steps: list[dict[str, Any]] | None = None,
    temperature: float = 0.2,
    timeout: float = 20.0,
) -> str | None:
    messages: list[dict[str, str]] = [{"role": "system", "content": system_instruction}]
    if history_steps:
        for step in history_steps:
            role = "assistant" if step.get("type") == "model_output" else "user"
            parts = step.get("content") or []
            text_chunks = [
                str(p.get("text", ""))
                for p in parts
                if isinstance(p, dict) and p.get("text")
            ]
            if text_chunks:
                messages.append({"role": role, "content": "\n".join(text_chunks)})
    if isinstance(user_input, list):
        for step in user_input:
            role = "assistant" if step.get("type") == "model_output" else "user"
            parts = step.get("content") or []
            text_chunks = [
                str(p.get("text", ""))
                for p in parts
                if isinstance(p, dict) and p.get("text")
            ]
            if text_chunks:
                messages.append({"role": role, "content": "\n".join(text_chunks)})
    else:
        messages.append({"role": "user", "content": user_input})

    resp = httpx.post(
        f"{cfg.base_url.rstrip('/')}/chat/completions",
        headers={"Authorization": f"Bearer {cfg.api_key}"},
        json={
            "model": cfg.model_name,
            "temperature": temperature,
            "messages": messages,
        },
        timeout=timeout,
        follow_redirects=False,
    )
    if resp.status_code == 200:
        data = resp.json()
        if not isinstance(data, dict):
            return None
        choices = data.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            return None
        message_obj = choices[0].get("message")
        if not isinstance(message_obj, dict):
            return None
        raw_content = message_obj.get("content")
        if not isinstance(raw_content, str):
            return None
        text = raw_content.strip()
        return text or None
    return None


def generate_llm_text(
    system_instruction: str,
    user_input: str | list[dict[str, Any]],
    *,
    history_steps: list[dict[str, Any]] | None = None,
    temperature: float = 0.2,
    db_path: Path | str | None = None,
) -> LlmGenerationResult:
    cfg = resolve_active_llm_config(db_path)
    if not cfg:
        return LlmGenerationResult(text=None, model_used=None, provider=None)

    if cfg.provider == "google-gemini":
        try:
            client = _create_gemini_client(cfg.api_key, cfg.base_url)
        except Exception:
            return LlmGenerationResult(text=None, model_used=None, provider=None)

        payload_input = _compose_gemini_input(user_input, history_steps)
        candidates = build_gemini_cascade(cfg.model_name)
        for idx, model_candidate in enumerate(candidates):
            try:
                interaction = client.interactions.create(
                    model=model_candidate,
                    input=payload_input,
                    system_instruction=system_instruction,
                    generation_config={"temperature": temperature},
                    store=False,
                    timeout=25.0,
                )
                text = (getattr(interaction, "output_text", None) or "").strip()
                if text:
                    return LlmGenerationResult(
                        text=text,
                        model_used=model_candidate,
                        provider="google-gemini",
                    )
            except Exception as exc:
                if idx < len(candidates) - 1 and _should_cascade_gemini_error(exc):
                    continue
                return LlmGenerationResult(text=None, model_used=None, provider=None)
        return LlmGenerationResult(text=None, model_used=None, provider=None)

    try:
        text = _call_openai_compatible_text(
            cfg,
            system_instruction,
            user_input,
            history_steps=history_steps,
            temperature=temperature,
        )
        if text:
            return LlmGenerationResult(
                text=text,
                model_used=cfg.model_name,
                provider=cfg.provider,
            )
    except Exception:
        pass
    return LlmGenerationResult(text=None, model_used=None, provider=None)


def generate_llm_structured(
    system_instruction: str,
    user_input: str,
    schema_cls: type[TModel],
    *,
    temperature: float = 0.25,
    db_path: Path | str | None = None,
) -> tuple[TModel | None, str | None]:
    cfg = resolve_active_llm_config(db_path)
    if not cfg:
        return None, None

    if cfg.provider == "google-gemini":
        try:
            client = _create_gemini_client(cfg.api_key, cfg.base_url)
        except Exception:
            return None, None

        candidates = build_gemini_cascade(cfg.model_name)
        json_schema = schema_cls.model_json_schema()
        for idx, model_candidate in enumerate(candidates):
            try:
                interaction = client.interactions.create(
                    model=model_candidate,
                    input=user_input,
                    system_instruction=system_instruction,
                    generation_config={"temperature": temperature},
                    response_format={
                        "type": "text",
                        "mime_type": "application/json",
                        "schema": json_schema,
                    },
                    store=False,
                    timeout=30.0,
                )
                raw_json = (getattr(interaction, "output_text", None) or "").strip()
                if not raw_json:
                    if idx < len(candidates) - 1:
                        continue
                    return None, None
                parsed = schema_cls.model_validate_json(raw_json)
                return parsed, model_candidate
            except Exception as exc:
                if idx < len(candidates) - 1 and _should_cascade_gemini_error(exc):
                    continue
                return None, None
        return None, None

    try:
        prompt_with_schema = (
            f"{user_input}\n\n"
            f"BẮT BUỘC trả về duy nhất chuỗi JSON hợp lệ khớp JSON Schema sau:\n"
            f"{schema_cls.model_json_schema()}"
        )
        raw_text = _call_openai_compatible_text(
            cfg,
            system_instruction,
            prompt_with_schema,
            temperature=temperature,
            timeout=25.0,
        )
        if raw_text:
            cleaned = raw_text.strip()
            if cleaned.startswith("```"):
                cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.S).strip()
            return schema_cls.model_validate_json(cleaned), cfg.model_name
    except Exception:
        pass
    return None, None


def probe_llm_connector(
    *,
    provider: str,
    base_url: str,
    model_name: str,
    api_key: str,
) -> dict[str, Any]:
    raw_key = (api_key or "").strip()
    use_gemini = is_gemini_provider(provider, base_url, raw_key)
    normalized_provider = "google-gemini" if use_gemini else "openai-compatible"
    normalized_model = (
        normalize_gemini_model(model_name)
        if use_gemini
        else ((model_name or "").strip() or "gpt-4o-mini")
    )

    if not raw_key:
        return {
            "ok": False,
            "provider": normalized_provider,
            "resolved_model": normalized_model,
            "latency_ms": 0,
            "sample_reply": "",
            "detail": "Chưa cung cấp khóa API (API Key) để kiểm tra kết nối.",
        }

    if base_url and base_url.strip():
        try:
            validate_safe_connector_base_url(base_url)
        except ValueError as exc:
            return {
                "ok": False,
                "provider": normalized_provider,
                "resolved_model": normalized_model,
                "latency_ms": 0,
                "sample_reply": "",
                "detail": str(exc),
            }

    started = time.perf_counter()
    probe_system = "Bạn là trợ lý kiểm tra kết nối kỹ thuật cho Hệ thống AI UBND cấp xã."
    probe_prompt = (
        "Hãy phản hồi ngắn gọn đúng một câu tiếng Việt xác nhận kết nối thành công "
        "với Hệ thống AI hỗ trợ cán bộ, công chức UBND cấp xã."
    )

    if use_gemini:
        last_err: Exception | None = None
        try:
            client = _create_gemini_client(raw_key, base_url)
            candidates = build_gemini_cascade(normalized_model)
            for idx, candidate in enumerate(candidates):
                try:
                    interaction = client.interactions.create(
                        model=candidate,
                        input=probe_prompt,
                        system_instruction=probe_system,
                        generation_config={"temperature": 0.1},
                        store=False,
                        timeout=15.0,
                    )
                    reply = (getattr(interaction, "output_text", None) or "").strip()
                    latency_ms = max(1, int((time.perf_counter() - started) * 1000))
                    if reply:
                        fallback_note = (
                            f" (tự động chuyển tầng từ {normalized_model} sang {candidate})"
                            if candidate != normalized_model
                            else ""
                        )
                        return {
                            "ok": True,
                            "provider": "google-gemini",
                            "resolved_model": candidate,
                            "latency_ms": latency_ms,
                            "sample_reply": scrub_secrets(reply[:240], raw_key),
                            "detail": f"Kết nối thành công tới {candidate} qua Interactions API v1 (Zero-Retention store=False){fallback_note}.",
                        }
                except Exception as exc:
                    last_err = exc
                    if idx < len(candidates) - 1 and _should_cascade_gemini_error(exc):
                        continue
                    break
        except Exception as exc:
            last_err = exc

        latency_ms = max(1, int((time.perf_counter() - started) * 1000))
        safe_detail = scrub_secrets(str(last_err or "Không nhận được phản hồi từ Gemini API."), raw_key)
        return {
            "ok": False,
            "provider": "google-gemini",
            "resolved_model": normalized_model,
            "latency_ms": latency_ms,
            "sample_reply": "",
            "detail": f"Không thể kết nối Google Gemini: {safe_detail[:280]}",
        }

    cfg = LlmConfig(
        provider="openai-compatible",
        base_url=(base_url or "").strip() or "https://api.openai.com/v1",
        model_name=normalized_model,
        api_key=raw_key,
    )
    try:
        reply = _call_openai_compatible_text(
            cfg,
            probe_system,
            probe_prompt,
            temperature=0.1,
            timeout=15.0,
        )
        latency_ms = max(1, int((time.perf_counter() - started) * 1000))
        if reply:
            return {
                "ok": True,
                "provider": "openai-compatible",
                "resolved_model": normalized_model,
                "latency_ms": latency_ms,
                "sample_reply": scrub_secrets(reply[:240], raw_key),
                "detail": f"Kết nối thành công tới {normalized_model}.",
            }
        return {
            "ok": False,
            "provider": "openai-compatible",
            "resolved_model": normalized_model,
            "latency_ms": latency_ms,
            "sample_reply": "",
            "detail": "Máy chủ LLM không trả về nội dung hợp lệ (kiểm tra lại Base URL hoặc API Key).",
        }
    except Exception as exc:
        latency_ms = max(1, int((time.perf_counter() - started) * 1000))
        safe_detail = scrub_secrets(str(exc), raw_key)
        return {
            "ok": False,
            "provider": "openai-compatible",
            "resolved_model": normalized_model,
            "latency_ms": latency_ms,
            "sample_reply": "",
            "detail": f"Lỗi kết nối cổng OpenAI-Compatible: {safe_detail[:280]}",
        }
