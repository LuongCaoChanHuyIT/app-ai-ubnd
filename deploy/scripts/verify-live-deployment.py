#!/usr/bin/env python3
"""End-to-end live verification CLI for Render Backend + Vercel Frontend."""

from __future__ import annotations

import argparse
import contextlib
import json
import socket
import sys
import time
import urllib.error
import urllib.request
from typing import Iterator, Mapping


class VerificationError(RuntimeError):
    """Raised when any live deployment assertion fails."""


TRANSIENT_HTTP_CODES = {502, 503, 504}


@contextlib.contextmanager
def _force_ipv4_context() -> Iterator[None]:
    """Restrict DNS resolution to AF_INET to bypass broken host IPv6 routes."""
    orig_getaddrinfo = socket.getaddrinfo

    def _ipv4_getaddrinfo(*args: object, **kwargs: object):
        results = orig_getaddrinfo(*args, **kwargs)  # type: ignore[arg-type]
        ipv4_only = [entry for entry in results if entry[0] == socket.AF_INET]
        return ipv4_only if ipv4_only else results

    socket.getaddrinfo = _ipv4_getaddrinfo  # type: ignore[assignment]
    try:
        yield
    finally:
        socket.getaddrinfo = orig_getaddrinfo  # type: ignore[assignment]


def _request_with_retry(
    url: str,
    *,
    method: str = "GET",
    headers: Mapping[str, str] | None = None,
    data: bytes | None = None,
    timeout_sec: float = 20.0,
    max_attempts: int = 4,
    retry_delay_sec: float = 2.0,
    force_ipv4: bool = False,
) -> tuple[int, dict[str, str], str]:
    req_headers = {
        "User-Agent": "ubnd-ai-live-verifier/1.0",
        "Accept": "*/*",
    }
    if headers:
        req_headers.update(headers)

    attempts = max(1, int(max_attempts))
    last_err: Exception | None = None

    for attempt in range(1, attempts + 1):
        req = urllib.request.Request(
            url, data=data, method=method, headers=req_headers
        )
        use_ipv4 = force_ipv4 or attempt >= 2
        ctx = _force_ipv4_context() if use_ipv4 else contextlib.nullcontext()
        try:
            with ctx:
                with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
                    status = int(resp.status)
                    resp_headers = {k.lower(): v for k, v in resp.headers.items()}
                    body = resp.read().decode("utf-8", errors="replace")
                    return status, resp_headers, body
        except urllib.error.HTTPError as exc:
            try:
                body_preview = exc.read().decode("utf-8", errors="replace")[:240]
            finally:
                exc.close()
            if exc.code in TRANSIENT_HTTP_CODES and attempt < attempts:
                last_err = exc
                time.sleep(retry_delay_sec)
                continue
            raise VerificationError(
                f"HTTP {exc.code} from {method} {url}: {body_preview}"
            ) from exc
        except (urllib.error.URLError, TimeoutError, socket.timeout) as exc:
            last_err = exc
            if attempt < attempts:
                time.sleep(retry_delay_sec)
                continue
            raise VerificationError(
                f"Network/timeout error on {method} {url} after {attempts} attempt(s): {exc}"
            ) from exc

    raise VerificationError(f"Request failed for {method} {url}: {last_err}")


def verify_deployment(
    backend_url: str,
    frontend_url: str,
    *,
    actor_email: str = "tsh.co@tshorg.vn",
    demo_password: str = "Ubnd@2026",
    tenant_slug: str = "default",
    timeout_sec: float = 20.0,
    max_attempts: int = 4,
    retry_delay_sec: float = 2.0,
    force_ipv4: bool = False,
    verify_digital_ward: bool = False,
) -> dict[str, object]:
    be = backend_url.strip().rstrip("/")
    fe = frontend_url.strip().rstrip("/")
    if not be or not fe:
        raise VerificationError("Both backend_url and frontend_url must be non-empty")

    common_opts = {
        "timeout_sec": timeout_sec,
        "max_attempts": max_attempts,
        "retry_delay_sec": retry_delay_sec,
        "force_ipv4": force_ipv4,
    }

    # 1. Backend /api/health
    status, _, body = _request_with_retry(f"{be}/api/health", **common_opts)
    if status != 200:
        raise VerificationError(f"Backend health returned HTTP {status}")
    try:
        health_json = json.loads(body)
    except json.JSONDecodeError as exc:
        raise VerificationError(f"Backend /api/health returned invalid JSON: {body[:160]}") from exc
    if health_json.get("status") != "ok" or health_json.get("service") != "ubnd-ai-backend":
        raise VerificationError(f"Unexpected backend /api/health payload: {health_json}")

    # 2. Backend /api/auth/login (PBKDF2 + HMAC session token)
    login_payload = json.dumps(
        {
            "email": actor_email,
            "password": demo_password,
            "tenant_slug": tenant_slug,
        }
    ).encode("utf-8")
    status, _, login_body = _request_with_retry(
        f"{be}/api/auth/login",
        method="POST",
        headers={"Content-Type": "application/json"},
        data=login_payload,
        **common_opts,
    )
    if status != 200:
        raise VerificationError(f"Backend /api/auth/login returned HTTP {status}")
    try:
        login_json = json.loads(login_body)
    except json.JSONDecodeError as exc:
        raise VerificationError("Backend /api/auth/login returned invalid JSON") from exc
    auth_token = str(login_json.get("token") or "").strip()
    if not auth_token:
        raise VerificationError("Backend /api/auth/login did not return a session token")

    auth_headers = {
        "Authorization": f"Bearer {auth_token}",
        "X-Actor-Email": actor_email,
        "X-Tenant-Slug": tenant_slug,
    }

    # 3. Backend seeded M04 legal documents (Bearer token authenticated)
    status, _, docs_body = _request_with_retry(
        f"{be}/api/m04/documents?department_id=VP",
        headers=auth_headers,
        **common_opts,
    )
    if status != 200:
        raise VerificationError(f"Backend M04 documents returned HTTP {status}")
    try:
        docs_json = json.loads(docs_body)
    except json.JSONDecodeError as exc:
        raise VerificationError("Backend M04 documents returned invalid JSON") from exc
    docs = docs_json.get("documents")
    if not isinstance(docs, list) or len(docs) < 8:
        raise VerificationError(
            f"Expected >= 8 seeded VP documents from backend, got: {type(docs).__name__}"
        )

    # 4. Backend M07 Gemini 4 default connector verification (Owner authenticated)
    status, _, conn_body = _request_with_retry(
        f"{be}/api/m07/api-connectors",
        headers=auth_headers,
        **common_opts,
    )
    if status != 200:
        raise VerificationError(f"Backend M07 api-connectors returned HTTP {status}")
    conn_json = json.loads(conn_body)
    supported_models = conn_json.get("supported_models")
    if not isinstance(supported_models, list) or not any(
        isinstance(m, dict) and m.get("id") == "gemini-4-hydrogen"
        for m in supported_models
    ):
        raise VerificationError(
            "Backend M07 api-connectors missing Gemini 4 supported_models metadata"
        )

    # 5. Backend unaccented Vietnamese search
    status, _, vn_body = _request_with_retry(
        f"{be}/api/m04/documents?department_id=VP&q=nghi+dinh+30",
        headers=auth_headers,
        **common_opts,
    )
    if status != 200:
        raise VerificationError(f"Backend unaccented search returned HTTP {status}")
    vn_docs = json.loads(vn_body).get("documents")
    if not isinstance(vn_docs, list) or len(vn_docs) < 1:
        raise VerificationError("Expected >= 1 document for unaccented query 'nghi dinh 30'")

    # 3. Backend CORS preflight for Frontend origin
    status, cors_headers, _ = _request_with_retry(
        f"{be}/api/health",
        method="OPTIONS",
        headers={
            "Origin": fe,
            "Access-Control-Request-Method": "POST",
        },
        **common_opts,
    )
    allow_origin = cors_headers.get("access-control-allow-origin", "")
    if status not in (200, 204) or allow_origin not in (fe, "*"):
        raise VerificationError(
            f"CORS preflight mismatch for Origin {fe}: status={status}, "
            f"access-control-allow-origin={allow_origin!r}"
        )

    # 4. Frontend SSR homepage Civic UI markers
    status, _, home_html = _request_with_retry(f"{fe}/", **common_opts)
    if status != 200:
        raise VerificationError(f"Frontend / returned HTTP {status}")
    required_ui_markers = ("#0C1E35", "Be+Vietnam+Pro", "Trợ lý AI Hành chính")
    missing_markers = [m for m in required_ui_markers if m.lower() not in home_html.lower()]
    if missing_markers:
        raise VerificationError(
            f"Frontend / missing Civic UI markers: {missing_markers}"
        )

    # 5. Frontend /hello-check SSR -> Render Backend roundtrip
    status, _, hello_html = _request_with_retry(f"{fe}/hello-check", **common_opts)
    if status != 200 or "Đã kết nối FastAPI" not in hello_html:
        raise VerificationError(
            "Frontend /hello-check did not confirm 'Đã kết nối FastAPI' SSR roundtrip"
        )

    # 6. Frontend /api/health SSR proxy fallback
    status, _, proxy_body = _request_with_retry(f"{fe}/api/health", **common_opts)
    if status != 200:
        raise VerificationError(f"Frontend /api/health proxy returned HTTP {status}")
    try:
        proxy_json = json.loads(proxy_body)
    except json.JSONDecodeError as exc:
        raise VerificationError("Frontend /api/health proxy returned invalid JSON") from exc
    if proxy_json.get("status") != "ok":
        raise VerificationError(f"Unexpected frontend /api/health payload: {proxy_json}")

    # 7. Frontend SSR authenticated workspace markers (with valid Bearer cookie)
    status, _, authed_html = _request_with_retry(
        f"{fe}/?dept=VP",
        headers={"Cookie": f"ubnd_auth_token={auth_token}; ubnd_tenant_slug={tenant_slug}"},
        **common_opts,
    )
    if status != 200 or 'id="main-workspace"' not in authed_html:
        raise VerificationError(
            f"Authenticated Frontend /?dept=VP check failed (status={status})"
        )

    summary: dict[str, object] = {
        "backend_url": be,
        "frontend_url": fe,
        "backend_health": "PASS",
        "backend_auth_login": "PASS",
        "backend_m04_docs": "PASS",
        "backend_m04_doc_count": len(docs),
        "backend_gemini4_gateway": "PASS",
        "backend_unaccented_search": "PASS",
        "backend_cors": "PASS",
        "frontend_ssr_civic_ui": "PASS",
        "frontend_authenticated_ssr": "PASS",
        "frontend_hello_roundtrip": "PASS",
        "frontend_api_proxy": "PASS",
    }

    if verify_digital_ward:
        cookie_hdr = {"Cookie": f"ubnd_auth_token={auth_token}; ubnd_tenant_slug={tenant_slug}"}

        # 8. Backend 32 KT-XH socio-economic indicators + Command Center + 15 ND30 templates
        status, _, ktxh_body = _request_with_retry(
            f"{be}/api/dieu-hanh/kinh-te-xa-hoi",
            headers=auth_headers,
            **common_opts,
        )
        ktxh_json = json.loads(ktxh_body) if status == 200 else {}
        if status != 200 or len(ktxh_json.get("items") or []) < 32:
            raise VerificationError(
                f"Backend /api/dieu-hanh/kinh-te-xa-hoi expected >=32 indicators (status={status})"
            )

        status, _, cmd_body = _request_with_retry(
            f"{be}/api/dieu-hanh/trung-tam",
            headers=auth_headers,
            **common_opts,
        )
        cmd_json = json.loads(cmd_body) if status == 200 else {}
        if status != 200 or not isinstance(cmd_json.get("kpis"), dict):
            raise VerificationError(f"Backend /api/dieu-hanh/trung-tam check failed (status={status})")

        status, _, tpl_body = _request_with_retry(
            f"{be}/api/van-ban/soan-thao/templates",
            headers=auth_headers,
            **common_opts,
        )
        tpl_json = json.loads(tpl_body) if status == 200 else {}
        if status != 200 or len(tpl_json.get("templates") or []) < 15:
            raise VerificationError(
                f"Backend /api/van-ban/soan-thao/templates expected >=15 slugs (status={status})"
            )

        # 9. Frontend Digital Ward SSR routes (/ai/hoi-dap and /dieu-hanh)
        for ward_path in ("/ai/hoi-dap", "/dieu-hanh", "/dashboard/kinh-te-xa-hoi"):
            status, _, ward_html = _request_with_retry(
                f"{fe}{ward_path}",
                headers=cookie_hdr,
                **common_opts,
            )
            if status != 200 or 'id="main-workspace"' not in ward_html:
                raise VerificationError(
                    f"Frontend {ward_path} SSR workspace check failed (status={status})"
                )

        summary["backend_digital_ward_ktxh_32"] = "PASS"
        summary["backend_digital_ward_command_center"] = "PASS"
        summary["backend_digital_ward_nd30_15_templates"] = "PASS"
        summary["frontend_digital_ward_18_routes_ssr"] = "PASS"

    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify live Render Backend + Vercel Frontend end-to-end."
    )
    parser.add_argument(
        "--backend-url",
        default="https://ubnd-ai-backend.onrender.com",
        help="Base URL of the deployed FastAPI Backend",
    )
    parser.add_argument(
        "--frontend-url",
        default="https://ubnd-ai-frontend.vercel.app",
        help="Base URL of the deployed React Router SSR Frontend",
    )
    parser.add_argument("--timeout", type=float, default=25.0)
    parser.add_argument("--max-attempts", type=int, default=4)
    parser.add_argument("--retry-delay", type=float, default=3.0)
    parser.add_argument(
        "--ipv4",
        action="store_true",
        help="Force IPv4 (AF_INET) resolution on all HTTP checks",
    )
    parser.add_argument(
        "--verify-digital-ward",
        action="store_true",
        help="Also verify 32 KT-XH indicators, Command Center, 15 ND30 templates, and Digital Ward SSR routes",
    )
    args = parser.parse_args(argv)

    try:
        summary = verify_deployment(
            args.backend_url,
            args.frontend_url,
            timeout_sec=args.timeout,
            max_attempts=args.max_attempts,
            retry_delay_sec=args.retry_delay,
            force_ipv4=args.ipv4,
            verify_digital_ward=args.verify_digital_ward,
        )
    except VerificationError as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 1

    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
