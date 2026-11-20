from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote

from fastapi import Depends, Header, HTTPException, Request

from backend.db import (
    DEFAULT_DEMO_PASSWORD,
    get_commune_name,
    get_conn,
    get_db_path,
    hash_password,
    init_db,
    verify_password,
)

AUTH_COOKIE_NAME = "ubnd_auth_token"
DEFAULT_AUTH_SECRET = "ubnd-civic-dev-hmac-secret-2026"

__all__ = [
    "AUTH_COOKIE_NAME",
    "DEFAULT_DEMO_PASSWORD",
    "ActorContext",
    "create_auth_token",
    "enforce_dept_scope",
    "extract_bearer_or_cookie_token",
    "get_actor",
    "hash_password",
    "require_doc_approver_actor",
    "require_doc_manager_actor",
    "require_owner_actor",
    "resolve_tenant_from_request",
    "verify_auth_token",
    "verify_password",
]


@dataclass(frozen=True)
class ActorContext:
    email: str
    full_name: str
    position: str
    role: str
    department_id: str
    private_repo_access: bool
    can_manage_docs: bool
    can_approve_doc_requests: bool
    can_manage_tasks: bool
    tenant_slug: str
    db_path: Path
    commune_name: str


def _get_auth_secret() -> bytes:
    raw = os.environ.get("UBND_AUTH_SECRET", "").strip() or DEFAULT_AUTH_SECRET
    return raw.encode("utf-8")


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _b64url_decode(segment: str) -> bytes:
    padding = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode(segment + padding)


def create_auth_token(email: str, ttl_seconds: int = 604800) -> str:
    clean_email = email.strip().lower()
    if not clean_email:
        raise ValueError("Email cannot be empty")
    payload = {
        "sub": clean_email,
        "exp": int(time.time()) + int(ttl_seconds),
    }
    payload_b64 = _b64url_encode(
        json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    )
    sig_bytes = hmac.new(
        _get_auth_secret(),
        payload_b64.encode("ascii"),
        hashlib.sha256,
    ).digest()
    return f"{payload_b64}.{_b64url_encode(sig_bytes)}"


def verify_auth_token(token: str) -> str:
    cleaned = (token or "").strip()
    parts = cleaned.split(".")
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise HTTPException(
            status_code=401,
            detail="Mã phiên đăng nhập không đúng định dạng.",
        )
    payload_b64, sig_b64 = parts
    expected_sig = _b64url_encode(
        hmac.new(
            _get_auth_secret(),
            payload_b64.encode("ascii"),
            hashlib.sha256,
        ).digest()
    )
    if not hmac.compare_digest(sig_b64, expected_sig):
        raise HTTPException(
            status_code=401,
            detail="Mã phiên đăng nhập không hợp lệ hoặc đã bị thay đổi.",
        )
    try:
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        email = str(payload.get("sub", "")).strip().lower()
        exp = int(payload.get("exp", 0))
    except Exception as exc:
        raise HTTPException(
            status_code=401,
            detail="Không thể giải mã thông tin phiên đăng nhập.",
        ) from exc

    if not email or exp <= int(time.time()):
        raise HTTPException(
            status_code=401,
            detail="Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.",
        )
    return email


def extract_bearer_or_cookie_token(
    request: Request,
    authorization: str = "",
    x_auth_token: str = "",
) -> str:
    auth_hdr = (authorization or request.headers.get("authorization", "")).strip()
    if auth_hdr.lower().startswith("bearer "):
        candidate = auth_hdr[7:].strip()
        if candidate:
            return candidate
    hdr_tok = (x_auth_token or request.headers.get("x-auth-token", "")).strip()
    if hdr_tok:
        return hdr_tok
    return unquote(request.cookies.get(AUTH_COOKIE_NAME, "")).strip()


def resolve_tenant_from_request(
    request: Request,
    x_tenant_slug: str = Header(default=""),
) -> tuple[str, Path, str]:
    raw_slug = (
        x_tenant_slug.strip()
        or unquote(request.cookies.get("ubnd_tenant_slug", "")).strip()
    )
    root_db = get_db_path()
    if not raw_slug or raw_slug == "default":
        return ("default", root_db, get_commune_name(root_db))

    if not re.fullmatch(r"[a-z0-9-]+", raw_slug):
        raise HTTPException(status_code=400, detail="Mã đơn vị xã/phường không hợp lệ.")

    tenants_dir = (root_db.parent / "tenants").resolve()
    target_db = (tenants_dir / f"{raw_slug}.db").resolve()
    if target_db.parent != tenants_dir or not target_db.exists():
        raise HTTPException(
            status_code=404,
            detail=f"Không tìm thấy cơ sở dữ liệu của đơn vị '{raw_slug}'.",
        )

    with get_conn(root_db) as conn:
        row = conn.execute(
            "SELECT commune_name, admin_email FROM cloned_tenants WHERE slug = ?",
            (raw_slug,),
        ).fetchone()
        if not row:
            raise HTTPException(
                status_code=404,
                detail=f"Đơn vị '{raw_slug}' chưa được đăng ký trên hệ thống.",
            )
        commune_name = row["commune_name"]
        admin_email = row["admin_email"]

    # Ensure cloned tenant DB has latest idempotent schema migrations
    init_db(target_db, commune_name=commune_name, owner_email=admin_email)
    return (raw_slug, target_db, commune_name)


def get_actor(
    request: Request,
    authorization: str = Header(default=""),
    x_auth_token: str = Header(default=""),
    x_actor_email: str = Header(default=""),
    x_tenant_slug: str = Header(default=""),
    cf_access_authenticated_user_email: str = Header(default=""),
) -> ActorContext:
    tenant_slug, db_path, commune_name = resolve_tenant_from_request(
        request, x_tenant_slug
    )
    trust_cf = os.environ.get("UBND_TRUST_CF_ACCESS", "").strip().lower() in {
        "1",
        "true",
        "yes",
    }
    require_token = os.environ.get("UBND_REQUIRE_AUTH_TOKEN", "").strip().lower() in {
        "1",
        "true",
        "yes",
    }

    if trust_cf:
        raw_email = cf_access_authenticated_user_email.strip().lower()
        if not raw_email:
            raise HTTPException(
                status_code=401,
                detail="Yêu cầu xác thực qua cổng Cloudflare Zero Trust Access hợp lệ.",
            )
    else:
        raw_token = extract_bearer_or_cookie_token(request, authorization, x_auth_token)
        if raw_token:
            raw_email = verify_auth_token(raw_token)
        elif require_token:
            raise HTTPException(
                status_code=401,
                detail="Vui lòng đăng nhập bằng tài khoản cán bộ hợp lệ để tiếp tục.",
            )
        else:
            raw_email = (
                x_actor_email.strip()
                or unquote(request.cookies.get("ubnd_actor_email", "")).strip()
            ).lower()

    if not raw_email:
        raise HTTPException(
            status_code=401,
            detail="Chưa xác thực danh tính cán bộ. Vui lòng đăng nhập vào hệ thống.",
        )

    with get_conn(db_path) as conn:
        row = conn.execute(
            """
            SELECT email, full_name, position, role, department_id,
                   private_repo_access, can_manage_docs, can_approve_doc_requests,
                   can_manage_tasks, active
            FROM users_rbac
            WHERE lower(email) = ?
            """,
            (raw_email,),
        ).fetchone()

    if not row or not row["active"]:
        raise HTTPException(
            status_code=403,
            detail=f"Tài khoản '{raw_email}' không tồn tại hoặc đang tạm khóa tại {commune_name}.",
        )

    is_owner = str(row["role"]) == "owner"
    return ActorContext(
        email=row["email"],
        full_name=row["full_name"],
        position=row["position"],
        role=row["role"],
        department_id=row["department_id"],
        private_repo_access=True if is_owner else bool(row["private_repo_access"]),
        can_manage_docs=True if is_owner else bool(row["can_manage_docs"]),
        can_approve_doc_requests=(
            True if is_owner else bool(row["can_approve_doc_requests"])
        ),
        can_manage_tasks=True if is_owner else bool(row["can_manage_tasks"]),
        tenant_slug=tenant_slug,
        db_path=db_path,
        commune_name=commune_name,
    )


def require_owner_actor(actor: ActorContext = Depends(get_actor)) -> ActorContext:
    if actor.role != "owner":
        raise HTTPException(
            status_code=403,
            detail="Chỉ tài khoản Chủ sở hữu hệ thống (owner) mới được phép truy cập chức năng quản trị này.",
        )
    return actor


def require_doc_manager_actor(actor: ActorContext = Depends(get_actor)) -> ActorContext:
    if not actor.can_manage_docs:
        raise HTTPException(
            status_code=403,
            detail="Tài khoản chưa được phân quyền Quản lý Kho văn bản chính thức.",
        )
    return actor


def require_doc_approver_actor(
    actor: ActorContext = Depends(get_actor),
) -> ActorContext:
    if not actor.can_approve_doc_requests:
        raise HTTPException(
            status_code=403,
            detail="Tài khoản chưa được phân quyền Phê duyệt đề nghị cập nhật văn bản.",
        )
    return actor


def enforce_dept_scope(actor: ActorContext, target_dept_id: str) -> None:
    normalized = (target_dept_id or "").strip().upper()
    if actor.role != "owner" and actor.department_id != normalized:
        raise HTTPException(
            status_code=403,
            detail=(
                f"Tài khoản cán bộ thuộc bộ phận {actor.department_id} không được phép "
                f"thao tác hoặc khai thác dữ liệu của bộ phận {normalized}."
            ),
        )
