from __future__ import annotations

import asyncio
import json
import os
import time
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any
from urllib.parse import quote

import anyio
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response
from fastapi.responses import StreamingResponse

from backend.auth import (
    AUTH_COOKIE_NAME,
    ActorContext,
    create_auth_token,
    get_actor,
    hash_password,
    require_ward_admin_actor,
    verify_password,
)
from backend.db import (
    DEFAULT_DEMO_PASSWORD,
    get_commune_name,
    get_conn,
    get_db_path,
    log_audit,
    serialize_rbac_user,
    utc_now_iso,
)
from backend.schemas import (
    AdminFieldCreate,
    AdminFieldUpdate,
    AgencyCreate,
    AgencyUpdate,
    BotIntegrationPatch,
    DepartmentOrgCreate,
    DepartmentOrgPatch,
    OfficerOrgCreate,
    OfficerOrgPatch,
    PasswordChangeRequest,
    ProfileUpdateRequest,
    SecuritySettingsPatch,
    WardProfileUpdate,
)

router = APIRouter(prefix="/api", tags=["organization-and-profile"])


@router.get("/org/ward")
def get_ward_overview(actor: ActorContext = Depends(get_actor)) -> dict[str, Any]:
    root_db = get_db_path()
    with get_conn(actor.db_path) as conn:
        ward_row = conn.execute("SELECT * FROM ward_profile WHERE id = 1").fetchone()
        officer_count = conn.execute(
            "SELECT COUNT(*) AS c FROM users_rbac WHERE active = 1"
        ).fetchone()["c"]
        ward = dict(ward_row) if ward_row else {
            "id": 1,
            "code": actor.tenant_slug,
            "name": actor.commune_name,
            "unit_type": "Phường",
            "province_name": "TP. Hồ Chí Minh",
            "address": "",
            "status": "hoat_dong",
            "updated_at": "",
        }
        ward["officer_count"] = int(officer_count)

    def _count_active_officers(target_db: Path | str) -> int:
        try:
            p = Path(target_db)
            if not p.is_file():
                return 1
            with get_conn(p) as tc:
                return int(
                    tc.execute(
                        "SELECT COUNT(*) AS c FROM users_rbac WHERE active = 1"
                    ).fetchone()["c"]
                )
        except Exception:
            return 1

    tenants = [
        {
            "slug": "default",
            "commune_name": get_commune_name(root_db),
            "unit_type": "Phường",
            "province_name": "TP. Hồ Chí Minh",
            "officer_count": _count_active_officers(root_db),
            "status": "hoat_dong",
        }
    ]
    with get_conn(root_db) as rconn:
        for r in rconn.execute(
            "SELECT slug, commune_name, admin_email, db_path, created_at FROM cloned_tenants ORDER BY id ASC"
        ).fetchall():
            tenants.append(
                {
                    "slug": r["slug"],
                    "commune_name": r["commune_name"],
                    "admin_email": r["admin_email"],
                    "unit_type": "Phường",
                    "province_name": ward.get("province_name", "TP. Hồ Chí Minh"),
                    "officer_count": _count_active_officers(r["db_path"]),
                    "status": "hoat_dong",
                    "created_at": r["created_at"],
                }
            )
    return {"ward": ward, "wards": tenants}


@router.patch("/org/ward")
def update_ward_profile(
    req: WardProfileUpdate,
    actor: ActorContext = Depends(require_ward_admin_actor),
) -> dict[str, Any]:
    now = utc_now_iso()
    with get_conn(actor.db_path) as conn:
        existing = conn.execute("SELECT * FROM ward_profile WHERE id = 1").fetchone()
        curr = dict(existing) if existing else {
            "code": "phuongchoquan",
            "name": actor.commune_name,
            "unit_type": "Phường",
            "province_name": "TP. Hồ Chí Minh",
            "address": "",
            "status": "hoat_dong",
        }
        next_name = req.name if req.name is not None else curr["name"]
        conn.execute(
            """
            INSERT OR REPLACE INTO ward_profile(id, code, name, unit_type, province_name, address, status, updated_at)
            VALUES (1, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                req.code if req.code is not None else curr["code"],
                next_name,
                req.unit_type if req.unit_type is not None else curr["unit_type"],
                req.province_name if req.province_name is not None else curr["province_name"],
                req.address if req.address is not None else curr["address"],
                req.status if req.status is not None else curr["status"],
                now,
            ),
        )
        conn.execute(
            "INSERT OR REPLACE INTO tenant_meta(key, value) VALUES ('commune_name', ?)",
            (next_name,),
        )
        conn.commit()
        updated = dict(conn.execute("SELECT * FROM ward_profile WHERE id = 1").fetchone())
    log_audit(actor.email, actor.department_id, "ORG", "UPDATE_WARD", f"Cập nhật địa phương {next_name}", actor.db_path)
    return {"ward": updated}


@router.get("/org/agencies")
def list_agencies(actor: ActorContext = Depends(get_actor)) -> dict[str, Any]:
    with get_conn(actor.db_path) as conn:
        rows = conn.execute("SELECT * FROM agencies ORDER BY is_default DESC, id ASC").fetchall()
        agencies: list[dict[str, Any]] = []
        for r in rows:
            code = str(r["code"])
            dept_c = conn.execute(
                "SELECT COUNT(*) AS c FROM departments WHERE upper(agency_id) = ? AND active = 1",
                (code.upper(),),
            ).fetchone()["c"]
            off_c = conn.execute(
                "SELECT COUNT(*) AS c FROM users_rbac WHERE upper(agency_id) = ? AND active = 1",
                (code.upper(),),
            ).fetchone()["c"]
            item = dict(r)
            item["is_default"] = bool(item["is_default"])
            item["department_count"] = int(dept_c)
            item["officer_count"] = int(off_c)
            agencies.append(item)
    return {"agencies": agencies}


@router.post("/org/agencies", status_code=201)
def create_agency(
    req: AgencyCreate,
    actor: ActorContext = Depends(require_ward_admin_actor),
) -> dict[str, Any]:
    code = req.code.strip().upper()
    now = utc_now_iso()
    with get_conn(actor.db_path) as conn:
        exists = conn.execute("SELECT 1 FROM agencies WHERE upper(code) = ?", (code,)).fetchone()
        if exists:
            raise HTTPException(status_code=409, detail=f"Mã cơ quan '{code}' đã tồn tại.")
        cur = conn.execute(
            """
            INSERT INTO agencies(code, short_name, name, is_default, status, created_at)
            VALUES (?, ?, ?, ?, 'hoat_dong', ?)
            """,
            (code, req.short_name.strip(), req.name.strip(), 1 if req.is_default else 0, now),
        )
        conn.commit()
        created = dict(conn.execute("SELECT * FROM agencies WHERE id = ?", (cur.lastrowid,)).fetchone())
    log_audit(actor.email, actor.department_id, "ORG", "CREATE_AGENCY", f"Thêm cơ quan {code}", actor.db_path)
    return {"agency": created}


@router.patch("/org/agencies/{agency_id}")
def update_agency(
    agency_id: int,
    req: AgencyUpdate,
    actor: ActorContext = Depends(require_ward_admin_actor),
) -> dict[str, Any]:
    with get_conn(actor.db_path) as conn:
        row = conn.execute("SELECT * FROM agencies WHERE id = ?", (agency_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Không tìm thấy cơ quan.")
        curr = dict(row)
        conn.execute(
            "UPDATE agencies SET short_name = ?, name = ?, status = ? WHERE id = ?",
            (
                req.short_name if req.short_name is not None else curr["short_name"],
                req.name if req.name is not None else curr["name"],
                req.status if req.status is not None else curr["status"],
                agency_id,
            ),
        )
        conn.commit()
        updated = dict(conn.execute("SELECT * FROM agencies WHERE id = ?", (agency_id,)).fetchone())
    return {"agency": updated}


@router.delete("/org/agencies/{agency_id}")
def delete_agency(
    agency_id: int,
    actor: ActorContext = Depends(require_ward_admin_actor),
) -> dict[str, Any]:
    with get_conn(actor.db_path) as conn:
        row = conn.execute("SELECT * FROM agencies WHERE id = ?", (agency_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Không tìm thấy cơ quan.")
        if bool(row["is_default"]) or str(row["code"]) in {"UBND", "DU", "UBMTTQ"}:
            raise HTTPException(
                status_code=400,
                detail="Không được xóa 3 cơ quan nòng cốt mặc định của địa phương.",
            )
        conn.execute("DELETE FROM agencies WHERE id = ?", (agency_id,))
        conn.commit()
    return {"deleted": True, "id": agency_id}


@router.get("/org/departments")
def list_org_departments(
    agency_id: str = Query(default=""),
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    clean_agency = agency_id.strip().upper()
    with get_conn(actor.db_path) as conn:
        agency_names = {
            str(r["code"]).upper(): str(r["name"])
            for r in conn.execute("SELECT code, name FROM agencies").fetchall()
        }
        sql = "SELECT * FROM departments"
        params: tuple[Any, ...] = ()
        if clean_agency:
            sql += " WHERE upper(agency_id) = ?"
            params = (clean_agency,)
        sql += " ORDER BY CASE agency_id WHEN 'UBND' THEN 1 WHEN 'DU' THEN 2 ELSE 3 END, code ASC"
        rows = conn.execute(sql, params).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            did = str(d["id"])
            ag_code = str(d.get("agency_id") or "UBND").upper()
            off_c = conn.execute(
                "SELECT COUNT(*) AS c FROM users_rbac WHERE department_id = ? AND active = 1",
                (did,),
            ).fetchone()["c"]
            try:
                f_codes = json.loads(str(d.get("field_codes_json") or "[]"))
            except Exception:
                f_codes = []
            # Redact instruction for officers outside dept unless admin/leader
            if (
                actor.role != "owner"
                and actor.rbac_role not in {"super_admin", "ward_admin", "agency_leader"}
                and actor.department_id != did
            ):
                d["instruction"] = ""
            d["agency_name"] = agency_names.get(ag_code, ag_code)
            d["field_codes"] = f_codes if isinstance(f_codes, list) else []
            d["officer_count"] = int(off_c)
            d["active"] = bool(d.get("active", 1))
            out.append(d)
    return {"departments": out}


@router.post("/org/departments", status_code=201)
def create_org_department(
    req: DepartmentOrgCreate,
    actor: ActorContext = Depends(require_ward_admin_actor),
) -> dict[str, Any]:
    did = req.id.strip().upper()
    now = utc_now_iso()
    with get_conn(actor.db_path) as conn:
        if conn.execute("SELECT 1 FROM departments WHERE upper(id) = ?", (did,)).fetchone():
            raise HTTPException(status_code=409, detail=f"Mã phòng ban '{did}' đã tồn tại.")
        conn.execute(
            """
            INSERT INTO departments(
                id, code, name, scope_summary, instruction, updated_at,
                agency_id, short_code, leader_email, field_codes_json, active
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
            """,
            (
                did,
                req.code.strip().upper(),
                req.name.strip(),
                req.scope_summary.strip(),
                req.instruction.strip(),
                now,
                req.agency_id.strip().upper() or "UBND",
                (req.short_code or did).strip().upper(),
                req.leader_email.strip().lower(),
                json.dumps(req.field_codes, ensure_ascii=False),
            ),
        )
        conn.commit()
        created = dict(conn.execute("SELECT * FROM departments WHERE id = ?", (did,)).fetchone())
    return {"department": created}


@router.patch("/org/departments/{dept_id}")
def patch_org_department(
    dept_id: str,
    req: DepartmentOrgPatch,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    did = dept_id.strip().upper()
    is_admin = actor.role == "owner" or actor.rbac_role in {"super_admin", "ward_admin"}
    is_own_dept_head = actor.rbac_role == "dept_head" and actor.department_id == did
    if not is_admin and not is_own_dept_head:
        raise HTTPException(
            status_code=403,
            detail="Không có quyền chỉnh sửa cấu hình phòng ban này.",
        )
    if not is_admin and (
        req.name is not None
        or req.agency_id is not None
        or req.leader_email is not None
        or req.active is not None
    ):
        raise HTTPException(
            status_code=403,
            detail="Trưởng phòng chỉ được cập nhật chỉ dẫn AI (instruction) của phòng mình.",
        )

    now = utc_now_iso()
    with get_conn(actor.db_path) as conn:
        row = conn.execute("SELECT * FROM departments WHERE upper(id) = ?", (did,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Không tìm thấy phòng ban.")
        curr = dict(row)
        next_fields = (
            json.dumps(req.field_codes, ensure_ascii=False)
            if req.field_codes is not None
            else str(curr.get("field_codes_json") or "[]")
        )
        conn.execute(
            """
            UPDATE departments
            SET name = ?, short_code = ?, agency_id = ?, scope_summary = ?,
                instruction = ?, leader_email = ?, field_codes_json = ?, active = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                req.name if req.name is not None else curr["name"],
                req.short_code if req.short_code is not None else curr.get("short_code", ""),
                req.agency_id.upper() if req.agency_id is not None else curr.get("agency_id", "UBND"),
                req.scope_summary if req.scope_summary is not None else curr["scope_summary"],
                req.instruction if req.instruction is not None else curr["instruction"],
                req.leader_email.lower() if req.leader_email is not None else curr.get("leader_email", ""),
                next_fields,
                (1 if req.active else 0) if req.active is not None else int(curr.get("active", 1)),
                now,
                curr["id"],
            ),
        )
        conn.commit()
        updated = dict(conn.execute("SELECT * FROM departments WHERE id = ?", (curr["id"],)).fetchone())
    log_audit(actor.email, actor.department_id, "ORG", "PATCH_DEPT", f"Cập nhật phòng ban {did}", actor.db_path)
    return {"department": updated}


@router.get("/org/fields")
def list_admin_fields(actor: ActorContext = Depends(get_actor)) -> dict[str, Any]:
    with get_conn(actor.db_path) as conn:
        dept_names = {
            str(r["id"]): str(r["name"])
            for r in conn.execute("SELECT id, name FROM departments").fetchall()
        }
        rows = [dict(r) for r in conn.execute("SELECT * FROM admin_fields ORDER BY code ASC").fetchall()]
        for r in rows:
            r["department_name"] = dept_names.get(str(r["department_id"]), str(r["department_id"]))
    return {"fields": rows}


@router.post("/org/fields", status_code=201)
def create_admin_field(
    req: AdminFieldCreate,
    actor: ActorContext = Depends(require_ward_admin_actor),
) -> dict[str, Any]:
    code = req.code.strip().upper()
    now = utc_now_iso()
    with get_conn(actor.db_path) as conn:
        if conn.execute("SELECT 1 FROM admin_fields WHERE upper(code) = ?", (code,)).fetchone():
            raise HTTPException(status_code=409, detail=f"Mã lĩnh vực '{code}' đã tồn tại.")
        conn.execute(
            """
            INSERT INTO admin_fields(code, name, department_id, description, status, updated_at)
            VALUES (?, ?, ?, ?, 'dang_dung', ?)
            """,
            (code, req.name.strip(), req.department_id.strip().upper(), req.description.strip(), now),
        )
        conn.commit()
        created = dict(conn.execute("SELECT * FROM admin_fields WHERE code = ?", (code,)).fetchone())
    return {"field": created}


@router.patch("/org/fields/{code}")
def update_admin_field(
    code: str,
    req: AdminFieldUpdate,
    actor: ActorContext = Depends(require_ward_admin_actor),
) -> dict[str, Any]:
    clean_code = code.strip().upper()
    now = utc_now_iso()
    with get_conn(actor.db_path) as conn:
        row = conn.execute("SELECT * FROM admin_fields WHERE upper(code) = ?", (clean_code,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Không tìm thấy lĩnh vực.")
        curr = dict(row)
        conn.execute(
            """
            UPDATE admin_fields
            SET name = ?, department_id = ?, description = ?, status = ?, updated_at = ?
            WHERE code = ?
            """,
            (
                req.name if req.name is not None else curr["name"],
                req.department_id.upper() if req.department_id is not None else curr["department_id"],
                req.description if req.description is not None else curr["description"],
                req.status if req.status is not None else curr["status"],
                now,
                curr["code"],
            ),
        )
        conn.commit()
        updated = dict(conn.execute("SELECT * FROM admin_fields WHERE code = ?", (curr["code"],)).fetchone())
    return {"field": updated}


@router.delete("/org/fields/{code}")
def delete_admin_field(
    code: str,
    actor: ActorContext = Depends(require_ward_admin_actor),
) -> dict[str, Any]:
    clean_code = code.strip().upper()
    with get_conn(actor.db_path) as conn:
        res = conn.execute("DELETE FROM admin_fields WHERE upper(code) = ?", (clean_code,))
        conn.commit()
        if res.rowcount == 0:
            raise HTTPException(status_code=404, detail="Không tìm thấy lĩnh vực.")
    return {"deleted": True, "code": clean_code}


@router.get("/org/officers")
def list_org_officers(
    q: str = Query(default=""),
    active: str = Query(default="all"),
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    kw = q.strip().lower()
    with get_conn(actor.db_path) as conn:
        dept_names = {
            str(r["id"]): str(r["name"])
            for r in conn.execute("SELECT id, name FROM departments").fetchall()
        }
        agency_names = {
            str(r["code"]).upper(): str(r["name"])
            for r in conn.execute("SELECT code, name FROM agencies").fetchall()
        }
        rows = conn.execute(
            "SELECT * FROM users_rbac ORDER BY CASE WHEN role = 'owner' THEN 0 ELSE 1 END, id ASC"
        ).fetchall()
        officers: list[dict[str, Any]] = []
        for r in rows:
            item = serialize_rbac_user(r)
            if active == "active" and not item["active"]:
                continue
            if active == "inactive" and item["active"]:
                continue
            if kw:
                haystack = f"{item['full_name']} {item['email']} {item['position']} {item['staff_code']}".lower()
                if kw not in haystack:
                    continue
            item["department_name"] = dept_names.get(str(item["department_id"]), str(item["department_id"]))
            item["agency_name"] = agency_names.get(str(item["agency_id"]).upper(), str(item["agency_id"]))
            officers.append(item)
    return {"officers": officers}


@router.post("/org/officers", status_code=201)
def create_org_officer(
    req: OfficerOrgCreate,
    actor: ActorContext = Depends(require_ward_admin_actor),
) -> dict[str, Any]:
    email = req.email.strip().lower()
    legacy_role = "owner" if req.rbac_role == "super_admin" else "officer"
    can_docs = req.rbac_role in {"super_admin", "ward_admin", "agency_leader", "dept_head"}
    can_approve = req.rbac_role in {"super_admin", "ward_admin", "agency_leader"}
    pwd = req.password.strip() or os.environ.get("UBND_DEMO_PASSWORD", DEFAULT_DEMO_PASSWORD)
    pwd_hash = hash_password(pwd)
    now = utc_now_iso()

    with get_conn(actor.db_path) as conn:
        if conn.execute("SELECT 1 FROM users_rbac WHERE lower(email) = ?", (email,)).fetchone():
            raise HTTPException(status_code=409, detail=f"Email '{email}' đã tồn tại trong hệ thống.")
        cur = conn.execute(
            """
            INSERT INTO users_rbac(
                email, full_name, position, role, department_id,
                private_repo_access, can_manage_docs, can_approve_doc_requests,
                can_manage_tasks, password_hash, active, created_at,
                staff_code, agency_id, phone, rbac_role
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?, 1, ?, ?, ?, ?, ?)
            """,
            (
                email,
                req.full_name.strip(),
                req.position.strip(),
                legacy_role,
                req.department_id.strip().upper(),
                1 if req.private_repo_access else 0,
                1 if can_docs else 0,
                1 if can_approve else 0,
                pwd_hash,
                now,
                req.staff_code.strip(),
                req.agency_id.strip().upper() or "UBND",
                req.phone.strip(),
                req.rbac_role,
            ),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM users_rbac WHERE id = ?", (cur.lastrowid,)).fetchone()
    log_audit(actor.email, actor.department_id, "ORG", "CREATE_OFFICER", f"Tạo cán bộ {email} ({req.rbac_role})", actor.db_path)
    return {"officer": serialize_rbac_user(row)}


@router.patch("/org/officers/{user_id}")
def patch_org_officer(
    user_id: int,
    req: OfficerOrgPatch,
    actor: ActorContext = Depends(require_ward_admin_actor),
) -> dict[str, Any]:
    with get_conn(actor.db_path) as conn:
        row = conn.execute("SELECT * FROM users_rbac WHERE id = ?", (user_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản cán bộ.")
        curr = dict(row)
        next_active = (1 if req.active else 0) if req.active is not None else int(curr["active"])
        if str(curr["email"]).lower() == actor.email.lower() and next_active == 0:
            raise HTTPException(status_code=400, detail="Không thể tự khóa tài khoản của chính mình.")

        next_rbac = req.rbac_role if req.rbac_role is not None else (curr.get("rbac_role") or "specialist")
        next_legacy = "owner" if next_rbac == "super_admin" else (
            "owner" if curr["role"] == "owner" and req.rbac_role is None else "officer"
        )
        was_super = curr["role"] == "owner" or (curr.get("rbac_role") or "") == "super_admin"
        will_be_active_super = next_active == 1 and (next_legacy == "owner" or next_rbac == "super_admin")
        if was_super and not will_be_active_super:
            other_supers = conn.execute(
                """
                SELECT COUNT(*) AS c FROM users_rbac
                WHERE id != ? AND active = 1 AND (role = 'owner' OR rbac_role = 'super_admin')
                """,
                (user_id,),
            ).fetchone()["c"]
            if int(other_supers) < 1:
                raise HTTPException(
                    status_code=400,
                    detail="Phải giữ lại ít nhất 01 tài khoản Quản trị hệ thống (Super Admin) đang hoạt động.",
                )

        if req.rbac_role is not None:
            is_mgr_role = next_rbac in {"super_admin", "ward_admin", "agency_leader", "dept_head"}
            next_can_manage_docs = 1 if (is_mgr_role or next_rbac == "clerk") else 0
            next_can_approve_docs = 1 if is_mgr_role else 0
            next_can_manage_tasks = 1 if (is_mgr_role or next_rbac == "clerk") else int(curr.get("can_manage_tasks", 1))
        else:
            next_can_manage_docs = int(curr.get("can_manage_docs", 0))
            next_can_approve_docs = int(curr.get("can_approve_doc_requests", 0))
            next_can_manage_tasks = int(curr.get("can_manage_tasks", 1))

        next_pwd_hash = (
            hash_password(req.new_password.strip())
            if req.new_password and req.new_password.strip()
            else curr["password_hash"]
        )
        conn.execute(
            """
            UPDATE users_rbac
            SET full_name = ?, position = ?, role = ?, rbac_role = ?,
                agency_id = ?, department_id = ?, staff_code = ?, phone = ?,
                can_manage_docs = ?, can_approve_doc_requests = ?, can_manage_tasks = ?,
                active = ?, password_hash = ?
            WHERE id = ?
            """,
            (
                req.full_name if req.full_name is not None else curr["full_name"],
                req.position if req.position is not None else curr["position"],
                next_legacy,
                next_rbac,
                req.agency_id.upper() if req.agency_id is not None else (curr.get("agency_id") or "UBND"),
                req.department_id.upper() if req.department_id is not None else curr["department_id"],
                req.staff_code if req.staff_code is not None else (curr.get("staff_code") or ""),
                req.phone if req.phone is not None else (curr.get("phone") or ""),
                next_can_manage_docs,
                next_can_approve_docs,
                next_can_manage_tasks,
                next_active,
                next_pwd_hash,
                user_id,
            ),
        )
        conn.commit()
        updated = conn.execute("SELECT * FROM users_rbac WHERE id = ?", (user_id,)).fetchone()
    log_audit(actor.email, actor.department_id, "ORG", "PATCH_OFFICER", f"Cập nhật cán bộ ID {user_id}", actor.db_path)
    return {"officer": serialize_rbac_user(updated)}


@router.get("/org/integrations")
def get_integrations_overview(
    actor: ActorContext = Depends(require_ward_admin_actor),
) -> dict[str, Any]:
    with get_conn(actor.db_path) as conn:
        bot_row = conn.execute(
            "SELECT value FROM tenant_meta WHERE key = 'bot_integration_json'"
        ).fetchone()
        try:
            bot_cfg = json.loads(bot_row["value"]) if bot_row else {}
        except Exception:
            bot_cfg = {}
        logs = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM audit_logs ORDER BY id DESC LIMIT 80"
            ).fetchall()
        ]
    return {
        "bot": {
            "telegram_bot_name": bot_cfg.get("telegram_bot_name", "NEXGOV_TROLY_BOT"),
            "zalo_oa_name": bot_cfg.get("zalo_oa_name", f"Chính quyền số {actor.commune_name}"),
            "webhook_enabled": bool(bot_cfg.get("webhook_enabled", False)),
        },
        "audit_logs": logs,
    }


@router.patch("/org/integrations/bot")
def patch_bot_integration(
    req: BotIntegrationPatch,
    actor: ActorContext = Depends(require_ward_admin_actor),
) -> dict[str, Any]:
    payload = {
        "telegram_bot_name": req.telegram_bot_name,
        "zalo_oa_name": req.zalo_oa_name,
        "webhook_enabled": req.webhook_enabled,
    }
    with get_conn(actor.db_path) as conn:
        conn.execute(
            "INSERT OR REPLACE INTO tenant_meta(key, value) VALUES ('bot_integration_json', ?)",
            (json.dumps(payload, ensure_ascii=False),),
        )
        conn.commit()
    log_audit(actor.email, actor.department_id, "ORG", "PATCH_BOT", "Cập nhật cấu hình Bot Telegram/Zalo", actor.db_path)
    return {"bot": payload}


@router.get("/me/profile")
def get_my_profile(actor: ActorContext = Depends(get_actor)) -> dict[str, Any]:
    with get_conn(actor.db_path) as conn:
        row = conn.execute(
            "SELECT * FROM users_rbac WHERE lower(email) = ?",
            (actor.email.lower(),),
        ).fetchone()
        dept = conn.execute(
            "SELECT name, leader_email FROM departments WHERE id = ?",
            (actor.department_id,),
        ).fetchone()
        agency = conn.execute(
            "SELECT name FROM agencies WHERE upper(code) = ?",
            (actor.agency_id.upper(),),
        ).fetchone()
    user_data = serialize_rbac_user(row)
    user_data["department_name"] = str(dept["name"]) if dept else actor.department_id
    user_data["direct_leader_email"] = str(dept["leader_email"]) if dept else ""
    user_data["agency_name"] = str(agency["name"]) if agency else actor.agency_id
    return {"user": user_data}


@router.patch("/me/profile")
def update_my_profile(
    req: ProfileUpdateRequest,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    with get_conn(actor.db_path) as conn:
        row = conn.execute(
            "SELECT * FROM users_rbac WHERE lower(email) = ?",
            (actor.email.lower(),),
        ).fetchone()
        curr = dict(row)
        conn.execute(
            """
            UPDATE users_rbac
            SET full_name = ?, phone = ?, position = ?, home_launcher_mode = ?
            WHERE id = ?
            """,
            (
                req.full_name if req.full_name is not None else curr["full_name"],
                req.phone if req.phone is not None else (curr.get("phone") or ""),
                req.position if req.position is not None else curr["position"],
                (1 if req.home_launcher_mode else 0)
                if req.home_launcher_mode is not None
                else int(curr.get("home_launcher_mode") or 0),
                curr["id"],
            ),
        )
        conn.commit()
        updated = conn.execute("SELECT * FROM users_rbac WHERE id = ?", (curr["id"],)).fetchone()
    return {"user": serialize_rbac_user(updated)}


@router.patch("/me/security")
def update_my_security(
    req: SecuritySettingsPatch,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    if req.two_fa_enabled:
        raise HTTPException(status_code=409, detail="Chưa có phương thức xác thực hai lớp để kích hoạt.")
    with get_conn(actor.db_path) as conn:
        row = conn.execute(
            "SELECT * FROM users_rbac WHERE lower(email) = ?",
            (actor.email.lower(),),
        ).fetchone()
        curr = dict(row)
        conn.execute(
            """
            UPDATE users_rbac
            SET two_fa_enabled = ?, telegram_linked = ?, telegram_handle = ?
            WHERE id = ?
            """,
            (
                (1 if req.two_fa_enabled else 0)
                if req.two_fa_enabled is not None
                else int(curr.get("two_fa_enabled") or 0),
                (1 if req.telegram_linked else 0)
                if req.telegram_linked is not None
                else int(curr.get("telegram_linked") or 0),
                req.telegram_handle
                if req.telegram_handle is not None
                else str(curr.get("telegram_handle") or ""),
                curr["id"],
            ),
        )
        conn.commit()
        updated = conn.execute("SELECT * FROM users_rbac WHERE id = ?", (curr["id"],)).fetchone()
    log_audit(actor.email, actor.department_id, "AUTH", "UPDATE_SECURITY", "Cập nhật bảo mật 2FA / Bot cá nhân", actor.db_path)
    return {"user": serialize_rbac_user(updated)}


@router.post("/me/password")
def change_my_password(
    req: PasswordChangeRequest,
    response: Response,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    with get_conn(actor.db_path) as conn:
        row = conn.execute(
            "SELECT * FROM users_rbac WHERE lower(email) = ?",
            (actor.email.lower(),),
        ).fetchone()
        if not row or not verify_password(req.current_password, str(row["password_hash"])):
            raise HTTPException(status_code=400, detail="Mật khẩu hiện tại không chính xác.")
        new_hash = hash_password(req.new_password)
        conn.execute(
            "UPDATE users_rbac SET password_hash = ? WHERE id = ?",
            (new_hash, row["id"]),
        )
        conn.commit()

    new_token = create_auth_token(
        actor.email,
        ttl_seconds=604800,
        tenant_slug=actor.tenant_slug,
        password_hash=new_hash,
    )
    is_secure = os.environ.get("UBND_ENV", "").strip().lower() == "production"
    response.set_cookie(
        key=AUTH_COOKIE_NAME,
        value=new_token,
        max_age=604800,
        path="/",
        samesite="lax",
        secure=is_secure,
    )
    response.set_cookie(
        key="ubnd_actor_email",
        value=quote(actor.email, safe=""),
        max_age=604800,
        path="/",
        samesite="lax",
        secure=is_secure,
    )
    log_audit(actor.email, actor.department_id, "AUTH", "CHANGE_PASSWORD", "Đổi mật khẩu cá nhân thành công", actor.db_path)
    return {"ok": True, "token": new_token}


@router.get("/me/notifications")
def list_my_notifications(actor: ActorContext = Depends(get_actor)) -> dict[str, Any]:
    email = actor.email.lower()
    with get_conn(actor.db_path) as conn:
        rows = [
            dict(r)
            for r in conn.execute(
                """
                SELECT * FROM notifications
                WHERE lower(recipient_email) = ?
                ORDER BY id DESC
                LIMIT 60
                """,
                (email,),
            ).fetchall()
        ]
        for r in rows:
            r["is_read"] = bool(r["is_read"])
        unread = sum(1 for r in rows if not r["is_read"])
    return {"notifications": rows, "unread_count": unread}


@router.post("/me/notifications/{notif_id}/read")
def mark_notification_read(
    notif_id: int,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    email = actor.email.lower()
    with get_conn(actor.db_path) as conn:
        conn.execute(
            "UPDATE notifications SET is_read = 1 WHERE id = ? AND lower(recipient_email) = ?",
            (notif_id, email),
        )
        conn.commit()
        unread = conn.execute(
            "SELECT COUNT(*) AS c FROM notifications WHERE lower(recipient_email) = ? AND is_read = 0",
            (email,),
        ).fetchone()["c"]
    return {"ok": True, "unread_count": int(unread)}


@router.post("/me/notifications/read-all")
def mark_all_notifications_read(actor: ActorContext = Depends(get_actor)) -> dict[str, Any]:
    email = actor.email.lower()
    with get_conn(actor.db_path) as conn:
        conn.execute(
            "UPDATE notifications SET is_read = 1 WHERE lower(recipient_email) = ?",
            (email,),
        )
        conn.commit()
    return {"ok": True, "unread_count": 0}


@router.get("/me/notifications/stream")
def stream_my_notifications(
    once: bool = Query(default=False),
    since_id: int = Query(default=0, ge=0),
    last_event_id: str = Header(default="", alias="Last-Event-ID"),
    actor: ActorContext = Depends(get_actor),
) -> StreamingResponse:
    email = actor.email.lower()
    db_path = actor.db_path
    header_cursor = int(last_event_id.strip()) if last_event_id.strip().isdigit() else 0
    initial_cursor = max(since_id, header_cursor)

    def _query_snapshot() -> tuple[int, int, list[dict[str, Any]]]:
        with get_conn(db_path) as conn:
            unread = int(
                conn.execute(
                    "SELECT COUNT(*) AS c FROM notifications WHERE lower(recipient_email) = ? AND is_read = 0",
                    (email,),
                ).fetchone()["c"]
            )
            latest_rows = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT * FROM notifications
                    WHERE lower(recipient_email) = ?
                    ORDER BY id DESC
                    LIMIT 10
                    """,
                    (email,),
                ).fetchall()
            ]
        latest_id = int(latest_rows[0]["id"]) if latest_rows else 0
        for item in latest_rows:
            item["is_read"] = bool(item["is_read"])
        return unread, latest_id, latest_rows

    async def _event_gen() -> AsyncIterator[str]:
        unread, latest_id, latest_rows = await anyio.to_thread.run_sync(_query_snapshot)
        last_id = max(initial_cursor, latest_id) if initial_cursor == 0 else initial_cursor
        yield f"event: ready\ndata: {json.dumps({'unread_count': unread, 'latest_id': latest_id}, ensure_ascii=False)}\n\n"
        if initial_cursor > 0 and latest_id > initial_cursor:
            missed = [r for r in reversed(latest_rows) if int(r["id"]) > initial_cursor]
            for item in missed:
                yield f"id: {item['id']}\nevent: notification\ndata: {json.dumps({'notification': item, 'unread_count': unread}, ensure_ascii=False)}\n\n"
            last_id = latest_id
        if once:
            if initial_cursor == 0 and latest_rows and not latest_rows[0]["is_read"]:
                top = latest_rows[0]
                yield f"id: {top['id']}\nevent: notification\ndata: {json.dumps({'notification': top, 'unread_count': unread}, ensure_ascii=False)}\n\n"
            return

        # Keep connection bounded (~24s) with non-blocking asyncio.sleep so browser EventSource reconnects cleanly
        deadline = time.monotonic() + 24.0
        while time.monotonic() < deadline:
            await asyncio.sleep(3.0)
            cur_unread, cur_latest_id, cur_rows = await anyio.to_thread.run_sync(_query_snapshot)
            if cur_latest_id > last_id:
                new_items = [r for r in reversed(cur_rows) if int(r["id"]) > last_id]
                for item in new_items:
                    yield f"id: {item['id']}\nevent: notification\ndata: {json.dumps({'notification': item, 'unread_count': cur_unread}, ensure_ascii=False)}\n\n"
                last_id = cur_latest_id
                unread = cur_unread
            elif cur_unread != unread:
                yield f"event: ready\ndata: {json.dumps({'unread_count': cur_unread, 'latest_id': last_id}, ensure_ascii=False)}\n\n"
                unread = cur_unread
            else:
                yield ": keepalive\n\n"

    return StreamingResponse(
        _event_gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
