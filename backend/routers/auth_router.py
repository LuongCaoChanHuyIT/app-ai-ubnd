from __future__ import annotations

import os
from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response

from backend.auth import (
    AUTH_COOKIE_NAME,
    ActorContext,
    create_auth_token,
    extract_bearer_or_cookie_token,
    get_actor,
    resolve_tenant_from_request,
    verify_auth_token_claims,
    verify_password,
)
from backend.db import (
    get_commune_name,
    get_conn,
    get_db_path,
    log_audit,
    serialize_rbac_user,
)
from backend.schemas import LoginRequest

router = APIRouter(prefix="/api/auth", tags=["authentication"])

COOKIE_MAX_AGE = 604800


@router.get("/accounts")
def list_login_accounts(
    request: Request,
    tenant_slug: str = Query(default=""),
    x_tenant_slug: str = Header(default=""),
) -> dict[str, Any]:
    effective_hint = tenant_slug.strip() or x_tenant_slug.strip()
    active_slug, db_path, commune_name = resolve_tenant_from_request(
        request, effective_hint
    )
    root_db = get_db_path()
    available_tenants = [
        {"slug": "default", "commune_name": get_commune_name(root_db)}
    ]
    with get_conn(root_db) as rconn:
        for row in rconn.execute(
            "SELECT slug, commune_name FROM cloned_tenants ORDER BY id ASC"
        ).fetchall():
            available_tenants.append(
                {"slug": row["slug"], "commune_name": row["commune_name"]}
            )

    show_demo = os.environ.get("UBND_SHOW_DEMO_ACCOUNTS", "1").strip().lower() not in {
        "0",
        "false",
        "no",
    }
    demo_accounts: list[dict[str, Any]] = []
    if show_demo:
        with get_conn(db_path) as conn:
            rows = conn.execute(
                """
                SELECT id, email, full_name, position, role, department_id,
                       private_repo_access, can_manage_docs, can_approve_doc_requests,
                       can_manage_tasks, active, created_at
                FROM users_rbac
                WHERE active = 1
                ORDER BY CASE WHEN role = 'owner' THEN 0 ELSE 1 END, id ASC
                """
            ).fetchall()
            demo_accounts = [serialize_rbac_user(r) for r in rows]

    return {
        "commune_name": commune_name,
        "active_tenant_slug": active_slug,
        "available_tenants": available_tenants,
        "demo_accounts": demo_accounts,
    }


@router.post("/login")
def login_user(
    req: LoginRequest,
    request: Request,
    response: Response,
) -> dict[str, Any]:
    target_slug, db_path, commune_name = resolve_tenant_from_request(
        request, req.tenant_slug.strip()
    )
    email = req.email.strip().lower()
    with get_conn(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM users_rbac WHERE lower(email) = ?",
            (email,),
        ).fetchone()

    if not row:
        raise HTTPException(
            status_code=401,
            detail="Email hoặc mật khẩu không chính xác.",
        )
    if not row["active"]:
        raise HTTPException(
            status_code=403,
            detail="Tài khoản cán bộ đang tạm khóa. Vui lòng liên hệ Quản trị viên.",
        )
    if not verify_password(req.password, row["password_hash"]):
        raise HTTPException(
            status_code=401,
            detail="Email hoặc mật khẩu không chính xác.",
        )

    from backend.db import utc_now_iso

    now_iso = utc_now_iso()
    with get_conn(db_path) as conn:
        conn.execute(
            "UPDATE users_rbac SET last_login_at = ? WHERE id = ?",
            (now_iso, row["id"]),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM users_rbac WHERE id = ?",
            (row["id"],),
        ).fetchone()

    token = create_auth_token(
        row["email"],
        ttl_seconds=COOKIE_MAX_AGE,
        tenant_slug=target_slug,
        password_hash=str(row["password_hash"]),
    )
    user_payload = serialize_rbac_user(row)
    is_secure = os.environ.get("UBND_ENV", "").strip().lower() == "production"

    response.set_cookie(
        key=AUTH_COOKIE_NAME,
        value=token,
        max_age=COOKIE_MAX_AGE,
        path="/",
        samesite="lax",
        secure=is_secure,
    )
    response.set_cookie(
        key="ubnd_actor_email",
        value=quote(row["email"], safe=""),
        max_age=COOKIE_MAX_AGE,
        path="/",
        samesite="lax",
        secure=is_secure,
    )
    response.set_cookie(
        key="ubnd_tenant_slug",
        value=quote(target_slug, safe=""),
        max_age=COOKIE_MAX_AGE,
        path="/",
        samesite="lax",
        secure=is_secure,
    )

    log_audit(
        actor_email=row["email"],
        department_id=row["department_id"],
        module_code="AUTH",
        action="USER_LOGIN",
        detail=f"Đăng nhập thành công vào {commune_name}",
        db_path=db_path,
    )
    return {
        "token": token,
        "tenant_slug": target_slug,
        "commune_name": commune_name,
        "user": user_payload,
    }


@router.post("/logout")
def logout_user(
    request: Request,
    response: Response,
    authorization: str = Header(default=""),
    x_auth_token: str = Header(default=""),
    x_tenant_slug: str = Header(default=""),
) -> dict[str, Any]:
    raw_token = extract_bearer_or_cookie_token(request, authorization, x_auth_token)
    if raw_token:
        try:
            email, token_tid = verify_auth_token_claims(raw_token)
            active_slug, db_path, commune_name = resolve_tenant_from_request(
                request, x_tenant_slug
            )
            with get_conn(db_path) as conn:
                row = conn.execute(
                    "SELECT email, role, department_id FROM users_rbac WHERE lower(email) = ?",
                    (email,),
                ).fetchone()
            if row and (
                str(row["role"]) == "owner"
                or not token_tid
                or token_tid == active_slug
            ):
                log_audit(
                    actor_email=row["email"],
                    department_id=row["department_id"],
                    module_code="AUTH",
                    action="USER_LOGOUT",
                    detail=f"Đăng xuất khỏi {commune_name}",
                    db_path=db_path,
                )
        except HTTPException:
            pass

    is_secure = os.environ.get("UBND_ENV", "").strip().lower() == "production"
    for cookie_key in (AUTH_COOKIE_NAME, "ubnd_actor_email", "ubnd_tenant_slug"):
        response.delete_cookie(
            key=cookie_key,
            path="/",
            samesite="lax",
            secure=is_secure,
        )
    return {"logged_out": True}


@router.get("/me")
def get_current_user_profile(
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    with get_conn(actor.db_path) as conn:
        row = conn.execute(
            "SELECT * FROM users_rbac WHERE lower(email) = ?",
            (actor.email.lower(),),
        ).fetchone()
    if not row or not row["active"]:
        raise HTTPException(
            status_code=403,
            detail="Tài khoản không tồn tại hoặc đang tạm khóa.",
        )
    return {
        "user": serialize_rbac_user(row),
        "tenant_slug": actor.tenant_slug,
        "commune_name": actor.commune_name,
    }
