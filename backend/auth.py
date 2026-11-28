from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote

from fastapi import Depends, Header, HTTPException, Request

from backend.db import (
    CANONICAL_RBAC_ROLES,
    DEFAULT_DEMO_PASSWORD,
    get_commune_name,
    get_conn,
    get_db_path,
    hash_password,
    init_db,
    resolve_canonical_rbac_role,
    verify_password,
)

AUTH_COOKIE_NAME = "ubnd_auth_token"
DEFAULT_AUTH_SECRET = "ubnd-civic-dev-hmac-secret-2026"
_PROD_AUTO_SECRETS: dict[str, bytes] = {}
_MIGRATED_TENANT_DBS: set[tuple[str, int]] = set()

__all__ = [
    "AUTH_COOKIE_NAME",
    "CANONICAL_RBAC_ROLES",
    "DEFAULT_DEMO_PASSWORD",
    "ActorContext",
    "assert_agency_and_security_access",
    "create_auth_token",
    "enforce_dept_scope",
    "extract_bearer_or_cookie_token",
    "get_actor",
    "hash_password",
    "require_doc_approver_actor",
    "require_doc_manager_actor",
    "require_owner_actor",
    "require_ward_admin_actor",
    "resolve_canonical_rbac_role",
    "resolve_tenant_from_request",
    "verify_auth_token",
    "verify_auth_token_claims",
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
    rbac_role: str = "specialist"
    agency_id: str = "UBND"


def _get_auth_secret() -> bytes:
    configured = os.environ.get("UBND_AUTH_SECRET", "").strip()
    if configured:
        return configured.encode("utf-8")
    is_prod = os.environ.get("UBND_ENV", "").strip().lower() == "production"
    if is_prod:
        secret_file = (get_db_path().parent / ".ubnd_auth_secret").resolve()
        cache_key = str(secret_file)
        cached = _PROD_AUTO_SECRETS.get(cache_key)
        if cached:
            return cached
        secret_file.parent.mkdir(parents=True, exist_ok=True)
        if secret_file.is_file():
            existing = secret_file.read_text(encoding="utf-8").strip()
            if len(existing) >= 32:
                raw_bytes = existing.encode("utf-8")
                _PROD_AUTO_SECRETS[cache_key] = raw_bytes
                return raw_bytes
        generated = secrets.token_hex(32)
        secret_file.write_text(generated, encoding="utf-8")
        try:
            secret_file.chmod(0o600)
        except OSError:
            pass
        raw_bytes = generated.encode("utf-8")
        _PROD_AUTO_SECRETS[cache_key] = raw_bytes
        return raw_bytes
    return DEFAULT_AUTH_SECRET.encode("utf-8")


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _b64url_decode(segment: str) -> bytes:
    padding = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode(segment + padding)


def _password_fingerprint(password_hash: str) -> str:
    return hashlib.sha256((password_hash or "").encode("utf-8")).hexdigest()[:16]


def create_auth_token(
    email: str,
    ttl_seconds: int = 604800,
    tenant_slug: str | None = None,
    password_hash: str | None = None,
) -> str:
    clean_email = email.strip().lower()
    if not clean_email:
        raise ValueError("Email cannot be empty")
    payload: dict[str, object] = {
        "sub": clean_email,
        "exp": int(time.time()) + int(ttl_seconds),
    }
    if tenant_slug and tenant_slug.strip():
        payload["tid"] = tenant_slug.strip().lower()
    if password_hash and password_hash.strip():
        payload["pvh"] = _password_fingerprint(password_hash.strip())
    payload_b64 = _b64url_encode(
        json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    )
    sig_bytes = hmac.new(
        _get_auth_secret(),
        payload_b64.encode("ascii"),
        hashlib.sha256,
    ).digest()
    return f"{payload_b64}.{_b64url_encode(sig_bytes)}"


def verify_auth_token_full_claims(token: str) -> tuple[str, str | None, str | None]:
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
        raw_tid = payload.get("tid")
        tid = str(raw_tid).strip().lower() if raw_tid else None
        raw_pvh = payload.get("pvh")
        pvh = str(raw_pvh).strip() if raw_pvh else None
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
    return email, tid, pvh


def verify_auth_token_claims(token: str) -> tuple[str, str | None]:
    email, tid, _ = verify_auth_token_full_claims(token)
    return email, tid


def verify_auth_token(token: str) -> str:
    email, _ = verify_auth_token_claims(token)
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

    # Run idempotent schema migrations at most once per cloned tenant DB file
    cache_sig = (str(target_db), target_db.stat().st_ino)
    if cache_sig not in _MIGRATED_TENANT_DBS:
        init_db(target_db, commune_name=commune_name, owner_email=admin_email)
        _MIGRATED_TENANT_DBS.add(cache_sig)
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
    is_prod = os.environ.get("UBND_ENV", "").strip().lower() == "production"
    raw_req_flag = os.environ.get("UBND_REQUIRE_AUTH_TOKEN", "").strip().lower()
    if raw_req_flag in {"1", "true", "yes"}:
        require_token = True
    elif raw_req_flag in {"0", "false", "no"}:
        require_token = False
    else:
        require_token = is_prod

    token_tid: str | None = None
    token_pvh: str | None = None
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
            raw_email, token_tid, token_pvh = verify_auth_token_full_claims(raw_token)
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
                   can_manage_tasks, active, password_hash, rbac_role, agency_id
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

    resolved_rbac_role = resolve_canonical_rbac_role(
        str(row["role"]), str(row["rbac_role"] or "")
    )
    resolved_agency_id = str(row["agency_id"] or "UBND").strip().upper() or "UBND"
    is_owner = str(row["role"]) == "owner" or resolved_rbac_role in {
        "super_admin",
        "ward_admin",
    }
    if token_tid and str(row["role"]) != "owner" and resolved_rbac_role != "super_admin" and token_tid != tenant_slug:
        raise HTTPException(
            status_code=403,
            detail="Phiên đăng nhập của cán bộ chỉ có hiệu lực tại đơn vị đã đăng nhập.",
        )

    if token_pvh:
        if not token_tid or token_tid == tenant_slug:
            expected_pvh = _password_fingerprint(str(row["password_hash"]))
            if not hmac.compare_digest(token_pvh, expected_pvh):
                raise HTTPException(
                    status_code=401,
                    detail="Phiên đăng nhập đã hết hiệu lực do mật khẩu thay đổi. Vui lòng đăng nhập lại.",
                )
        elif (str(row["role"]) == "owner" or resolved_rbac_role == "super_admin") and token_tid == "default":
            with get_conn(get_db_path()) as rconn:
                root_row = rconn.execute(
                    "SELECT password_hash, active FROM users_rbac WHERE lower(email) = ?",
                    (raw_email,),
                ).fetchone()
            if (
                not root_row
                or not root_row["active"]
                or not hmac.compare_digest(
                    token_pvh, _password_fingerprint(str(root_row["password_hash"]))
                )
            ):
                raise HTTPException(
                    status_code=401,
                    detail="Phiên đăng nhập của Chủ sở hữu đã hết hiệu lực. Vui lòng đăng nhập lại.",
                )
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
        rbac_role=resolved_rbac_role,
        agency_id=resolved_agency_id,
    )


def require_owner_actor(actor: ActorContext = Depends(get_actor)) -> ActorContext:
    if actor.role != "owner" and actor.rbac_role != "super_admin":
        raise HTTPException(
            status_code=403,
            detail="Chỉ tài khoản Chủ sở hữu hệ thống (owner) mới được phép truy cập chức năng quản trị này.",
        )
    return actor


def require_ward_admin_actor(actor: ActorContext = Depends(get_actor)) -> ActorContext:
    if actor.role != "owner" and actor.rbac_role not in {"super_admin", "ward_admin"}:
        raise HTTPException(
            status_code=403,
            detail="Chức năng này yêu cầu quyền Quản trị địa phương hoặc Quản trị hệ thống.",
        )
    return actor


def assert_agency_and_security_access(
    actor: ActorContext,
    *,
    resource_agency_id: str,
    security_level: str = "thuong",
    assigned_emails: list[str] | tuple[str, ...] = (),
    assigned_department_id: str = "",
) -> None:
    if actor.role == "owner" or actor.rbac_role in {"super_admin", "ward_admin"}:
        return

    actor_email = actor.email.strip().lower()
    normalized_assigned = {e.strip().lower() for e in assigned_emails if e and e.strip()}
    is_explicitly_assigned = actor_email in normalized_assigned

    target_agency = (resource_agency_id or "UBND").strip().upper()
    actor_agency = (actor.agency_id or "UBND").strip().upper()
    if actor_agency != target_agency and not is_explicitly_assigned:
        raise HTTPException(
            status_code=403,
            detail=f"Tài khoản thuộc cơ quan {actor_agency} không được phép truy cập dữ liệu nội bộ của cơ quan {target_agency}.",
        )

    sec = (security_level or "thuong").strip().lower()
    if sec in {"mat", "toi_mat"}:
        if actor.rbac_role in {"agency_leader", "clerk"} and actor_agency == target_agency:
            return
        if is_explicitly_assigned:
            return
        raise HTTPException(
            status_code=403,
            detail="Văn bản/hồ sơ có độ mật hạn chế; chỉ Lãnh đạo cơ quan, Văn thư được ủy quyền hoặc cán bộ được phân công đích danh mới được truy cập.",
        )

    if assigned_department_id:
        dept_norm = assigned_department_id.strip().upper()
        if (
            dept_norm
            and dept_norm != "ALL"
            and actor.rbac_role not in {"agency_leader", "clerk"}
            and actor.department_id != dept_norm
            and not is_explicitly_assigned
        ):
            raise HTTPException(
                status_code=403,
                detail=f"Hồ sơ thuộc phạm vi bộ phận {dept_norm}; tài khoản chưa được phân công xử lý.",
            )


def require_doc_manager_actor(actor: ActorContext = Depends(get_actor)) -> ActorContext:
    if not actor.can_manage_docs and actor.rbac_role not in {
        "super_admin",
        "ward_admin",
        "agency_leader",
        "dept_head",
    }:
        raise HTTPException(
            status_code=403,
            detail="Tài khoản chưa được phân quyền Quản lý Kho văn bản chính thức.",
        )
    return actor


def require_doc_approver_actor(
    actor: ActorContext = Depends(get_actor),
) -> ActorContext:
    if not actor.can_approve_doc_requests and actor.rbac_role not in {
        "super_admin",
        "ward_admin",
        "agency_leader",
    }:
        raise HTTPException(
            status_code=403,
            detail="Tài khoản chưa được phân quyền Phê duyệt đề nghị cập nhật văn bản.",
        )
    return actor


def enforce_dept_scope(actor: ActorContext, target_dept_id: str) -> None:
    normalized = (target_dept_id or "").strip().upper()
    actor_dept = (actor.department_id or "").strip().upper()
    is_ward_wide = actor.role == "owner" or actor.rbac_role in {
        "super_admin",
        "ward_admin",
        "agency_leader",
    }
    if not is_ward_wide and actor_dept != normalized:
        raise HTTPException(
            status_code=403,
            detail=(
                f"Tài khoản cán bộ thuộc bộ phận {actor.department_id} không được phép "
                f"thao tác hoặc khai thác dữ liệu của bộ phận {normalized}."
            ),
        )
