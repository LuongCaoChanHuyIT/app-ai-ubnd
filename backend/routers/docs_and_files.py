from __future__ import annotations

import mimetypes
import uuid
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile

from backend.auth import (
    ActorContext,
    assert_agency_and_security_access,
    enforce_dept_scope,
    get_actor,
    require_doc_approver_actor,
)
from backend.db import (
    SESSION_STORE,
    _default_source_url,
    can_access_private_docs,
    get_conn,
    log_audit,
    serialize_official_doc,
    utc_now_iso,
)
from backend.schemas import (
    CreateDocRequest,
    DocUpdateRequestCreate,
    DocUpdateReviewRequest,
    PatchDocRequest,
    ProcessSessionRequest,
)
from backend.services.ai_engine import (
    process_session_files,
    search_official_documents,
)
from backend.services.doc_parser import (
    FileTooLargeError,
    UnsupportedFileError,
    has_unsafe_filename_chars,
    parse_document_full,
    read_upload_bounded,
)

router = APIRouter(prefix="/api", tags=["docs-and-files-m04-m05"])

MIME_BY_EXT: dict[str, str] = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".doc": "application/msword",
    ".md": "text/markdown; charset=utf-8",
    ".txt": "text/plain; charset=utf-8",
    ".csv": "text/csv; charset=utf-8",
    ".json": "application/json; charset=utf-8",
}


_UNSAFE_INLINE_MIME_PREFIXES = (
    "text/html",
    "application/xhtml",
    "image/svg",
    "text/xml",
    "application/xml",
    "text/javascript",
    "application/javascript",
)


def _infer_mime_type(filename: str, content_type: str | None = None) -> str:
    ext = Path(filename).suffix.lower()
    if ext in MIME_BY_EXT:
        return MIME_BY_EXT[ext]
    guessed, _ = mimetypes.guess_type(filename)
    candidate = (guessed or content_type or "application/octet-stream").strip()
    if candidate.lower().startswith(_UNSAFE_INLINE_MIME_PREFIXES):
        return "application/octet-stream"
    return candidate


def _safe_inline_stream_headers(filename: str, mime_type: str) -> tuple[str, dict[str, str]]:
    clean_mime = (mime_type or "").strip()
    if not clean_mime or clean_mime.lower().startswith(_UNSAFE_INLINE_MIME_PREFIXES):
        clean_mime = _infer_mime_type(filename)
    headers: dict[str, str] = {
        "Content-Disposition": _content_disposition_inline(filename),
        "X-Content-Type-Options": "nosniff",
    }
    if not clean_mime.lower().startswith("application/pdf"):
        headers["Content-Security-Policy"] = "default-src 'none'"
    return clean_mime, headers


def _content_disposition_inline(filename: str) -> str:
    safe_ascii = "".join(
        ch if (32 <= ord(ch) < 127 and ch not in {'"', "\\"}) else "_"
        for ch in filename
    )
    encoded = quote(filename, safe="")
    return f"inline; filename=\"{safe_ascii}\"; filename*=UTF-8''{encoded}"


def _assert_can_read_doc(actor: ActorContext, doc_row: Mapping[str, Any]) -> None:
    if str(doc_row["tier"]) == "kho_rieng" or doc_row["security_level"] != "thuong":
        assert_agency_and_security_access(
            actor, resource_agency_id=doc_row["agency_id"], security_level=doc_row["security_level"]
        )
    if str(doc_row["tier"]) == "kho_rieng":
        dept = str(doc_row["department_id"])
        if dept != "ALL":
            enforce_dept_scope(actor, dept)
        if not can_access_private_docs(actor.email, dept, actor.db_path):
            raise HTTPException(
                status_code=403,
                detail=f"Tài khoản không có quyền truy cập tài liệu Kho dữ liệu riêng của phòng {dept}.",
            )


def _assert_can_write_doc(actor: ActorContext, doc_row: Mapping[str, Any]) -> None:
    _assert_can_read_doc(actor, doc_row)
    tier = str(doc_row["tier"])
    dept = str(doc_row["department_id"])
    if tier in {"trung_uong", "dia_phuong"} or dept == "ALL":
        if not actor.can_manage_docs:
            raise HTTPException(
                status_code=403,
                detail="Tài khoản chưa được phân quyền Quản lý Kho văn bản chính thức.",
            )
    else:
        enforce_dept_scope(actor, dept)
        if not can_access_private_docs(actor.email, dept, actor.db_path):
            raise HTTPException(
                status_code=403,
                detail=f"Tài khoản không có quyền chỉnh sửa tài liệu Kho dữ liệu riêng của phòng {dept}.",
            )


@router.get("/m04/documents")
def list_official_documents(
    q: str = Query(default=""),
    tier: str | None = Query(default=None),
    department_id: str | None = Query(default=None),
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    effective_dept = (department_id or actor.department_id).strip().upper()
    enforce_dept_scope(actor, effective_dept)

    can_view_private = can_access_private_docs(
        actor.email, effective_dept, actor.db_path
    )
    docs = search_official_documents(
        query=q.strip(),
        department_id=effective_dept,
        tier=tier,
        include_private=can_view_private,
        fallback_on_empty=False,
        db_path=actor.db_path,
        agency_id=None if actor.rbac_role in {"super_admin", "ward_admin"} else actor.agency_id,
    )
    return {
        "documents": docs,
        "count": len(docs),
        "department_id": effective_dept,
    }


@router.get("/m04/documents/{doc_id}")
def get_official_document_detail(
    doc_id: int,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    with get_conn(actor.db_path) as conn:
        row = conn.execute(
            """
            SELECT id, doc_number, title, doc_type, tier, department_id,
                   issuer, issued_date, status, summary, content,
                   source_url, attachment_filename, attachment_mime,
                   attachment_size, created_at, agency_id, security_level
            FROM official_documents
            WHERE id = ?
            """,
            (doc_id,),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Không tìm thấy văn bản.")
    _assert_can_read_doc(actor, row)
    return serialize_official_doc(row)


@router.post("/m04/documents")
def create_official_document(
    req: CreateDocRequest,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    target_dept = (
        "ALL" if req.tier in {"trung_uong", "dia_phuong"} else req.department_id
    )

    if req.tier in {"trung_uong", "dia_phuong"} or target_dept == "ALL":
        if not actor.can_manage_docs:
            raise HTTPException(
                status_code=403,
                detail="Tài khoản chưa được phân quyền Quản lý Kho văn bản chính thức; cán bộ chuyên môn vui lòng gửi Đề nghị cập nhật văn bản.",
            )
    else:
        enforce_dept_scope(actor, target_dept)
        if not can_access_private_docs(actor.email, target_dept, actor.db_path):
            raise HTTPException(
                status_code=403,
                detail=f"Tài khoản không có quyền thêm văn bản vào kho dữ liệu riêng của phòng {target_dept}.",
            )

    now = utc_now_iso()
    summary = req.summary.strip() or req.content.strip()[:220]
    source_url = req.source_url.strip() or _default_source_url(
        req.doc_number.strip(), req.tier
    )
    with get_conn(actor.db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO official_documents(
                doc_number, title, doc_type, tier, department_id,
                issuer, issued_date, status, summary, content, source_url, created_at, agency_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                req.doc_number.strip(),
                req.title.strip(),
                req.doc_type.strip(),
                req.tier,
                target_dept,
                req.issuer.strip(),
                req.issued_date.strip(),
                req.status.strip(),
                summary,
                req.content.strip(),
                source_url,
                now,
                actor.agency_id,
            ),
        )
        new_id = cur.lastrowid
        conn.commit()
        row = serialize_official_doc(
            conn.execute(
                "SELECT * FROM official_documents WHERE id = ?",
                (new_id,),
            ).fetchone()
        )

    log_audit(
        actor_email=actor.email,
        department_id=target_dept,
        module_code="M04",
        action="ADD_DOCUMENT",
        detail=f"Bổ sung văn bản {req.doc_number} ({req.tier})",
        db_path=actor.db_path,
    )
    return row


@router.patch("/m04/documents/{doc_id}")
def patch_official_document(
    doc_id: int,
    req: PatchDocRequest,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    with get_conn(actor.db_path) as conn:
        existing = conn.execute(
            "SELECT * FROM official_documents WHERE id = ?",
            (doc_id,),
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Không tìm thấy văn bản.")
        _assert_can_write_doc(actor, existing)

        next_title = req.title.strip() if req.title is not None else existing["title"]
        next_type = (
            req.doc_type.strip() if req.doc_type is not None else existing["doc_type"]
        )
        next_issuer = (
            req.issuer.strip() if req.issuer is not None else existing["issuer"]
        )
        next_date = (
            req.issued_date.strip()
            if req.issued_date is not None
            else existing["issued_date"]
        )
        next_status = (
            req.status.strip() if req.status is not None else existing["status"]
        )
        next_summary = (
            req.summary.strip() if req.summary is not None else existing["summary"]
        )
        next_content = (
            req.content.strip() if req.content is not None else existing["content"]
        )
        next_source_url = (
            req.source_url if req.source_url is not None else existing["source_url"]
        )

        conn.execute(
            """
            UPDATE official_documents
            SET title = ?, doc_type = ?, issuer = ?, issued_date = ?,
                status = ?, summary = ?, content = ?, source_url = ?
            WHERE id = ?
            """,
            (
                next_title,
                next_type,
                next_issuer,
                next_date,
                next_status,
                next_summary,
                next_content,
                next_source_url,
                doc_id,
            ),
        )
        conn.commit()
        updated = serialize_official_doc(
            conn.execute(
                "SELECT * FROM official_documents WHERE id = ?",
                (doc_id,),
            ).fetchone()
        )

    log_audit(
        actor_email=actor.email,
        department_id=updated["department_id"],
        module_code="M04",
        action="UPDATE_DOCUMENT",
        detail=f"Cập nhật văn bản {updated['doc_number']}",
        db_path=actor.db_path,
    )
    return updated


@router.delete("/m04/documents/{doc_id}")
def delete_official_document(
    doc_id: int,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    with get_conn(actor.db_path) as conn:
        existing = conn.execute(
            "SELECT id, doc_number, tier, department_id, agency_id, security_level FROM official_documents WHERE id = ?",
            (doc_id,),
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Không tìm thấy văn bản.")
        _assert_can_write_doc(actor, existing)
        conn.execute("DELETE FROM official_documents WHERE id = ?", (doc_id,))
        conn.commit()

    log_audit(
        actor_email=actor.email,
        department_id=existing["department_id"],
        module_code="M04",
        action="DELETE_DOCUMENT",
        detail=f"Xóa văn bản {existing['doc_number']}",
        db_path=actor.db_path,
    )
    return {"deleted": True, "id": doc_id}


@router.post("/m04/documents/{doc_id}/attachment")
async def upload_official_document_attachment(
    doc_id: int,
    file: UploadFile = File(...),
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    with get_conn(actor.db_path) as conn:
        existing = conn.execute(
            "SELECT id, doc_number, tier, department_id, agency_id, security_level FROM official_documents WHERE id = ?",
            (doc_id,),
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Không tìm thấy văn bản.")
        _assert_can_write_doc(actor, existing)

    raw_filename = file.filename or "van_ban.pdf"
    if has_unsafe_filename_chars(raw_filename):
        raise HTTPException(
            status_code=400,
            detail="Tên tệp chứa ký tự điều khiển hoặc ký tự rỗng không hợp lệ.",
        )
    filename = Path(raw_filename).name
    try:
        raw_bytes = await read_upload_bounded(file)
        parse_document_full(filename, raw_bytes)
    except FileTooLargeError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except (UnsupportedFileError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    mime_type = _infer_mime_type(filename, file.content_type)
    with get_conn(actor.db_path) as conn:
        conn.execute(
            """
            UPDATE official_documents
            SET attachment_filename = ?,
                attachment_mime = ?,
                attachment_size = ?,
                attachment_blob = ?
            WHERE id = ?
            """,
            (filename, mime_type, len(raw_bytes), raw_bytes, doc_id),
        )
        conn.commit()
        updated = serialize_official_doc(
            conn.execute(
                "SELECT * FROM official_documents WHERE id = ?",
                (doc_id,),
            ).fetchone()
        )

    log_audit(
        actor_email=actor.email,
        department_id=updated["department_id"],
        module_code="M04",
        action="ATTACH_DOCUMENT_FILE",
        detail=f"Đính kèm tệp {filename} ({len(raw_bytes)} bytes) cho văn bản {updated['doc_number']}",
        db_path=actor.db_path,
    )
    return updated


@router.get("/m04/documents/{doc_id}/file")
def stream_official_document_attachment(
    doc_id: int,
    actor: ActorContext = Depends(get_actor),
) -> Response:
    with get_conn(actor.db_path) as conn:
        row = conn.execute(
            """
            SELECT id, tier, department_id, agency_id, security_level, attachment_filename, attachment_mime, attachment_blob
            FROM official_documents
            WHERE id = ?
            """,
            (doc_id,),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Không tìm thấy văn bản.")
    _assert_can_read_doc(actor, row)

    blob = row["attachment_blob"]
    filename = str(row["attachment_filename"] or "")
    if not blob or not filename:
        raise HTTPException(
            status_code=404,
            detail="Văn bản này chưa có tệp gốc đính kèm.",
        )
    raw_mime = str(row["attachment_mime"] or _infer_mime_type(filename))
    safe_mime, stream_headers = _safe_inline_stream_headers(filename, raw_mime)
    return Response(
        content=bytes(blob),
        media_type=safe_mime,
        headers=stream_headers,
    )


@router.get("/m04/update-requests")
def list_doc_update_requests(
    department_id: str | None = Query(default=None),
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    is_ward_admin = actor.role == "owner" or actor.rbac_role in {"super_admin", "ward_admin"}
    if not actor.can_approve_doc_requests and actor.rbac_role != "agency_leader":
        if department_id and department_id.strip().upper() != actor.department_id.upper():
            raise HTTPException(
                status_code=403,
                detail=f"Cán bộ phòng {actor.department_id} chỉ được xem đề nghị cập nhật của phòng mình.",
            )
        effective_dept: str | None = actor.department_id.upper()
    else:
        effective_dept = department_id.strip().upper() if department_id and department_id.strip() else None

    with get_conn(actor.db_path) as conn:
        if is_ward_admin:
            if effective_dept:
                rows = conn.execute(
                    "SELECT * FROM doc_update_requests WHERE upper(department_id) = ? ORDER BY id DESC",
                    (effective_dept,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM doc_update_requests ORDER BY id DESC"
                ).fetchall()
        else:
            priv_flag = 1 if actor.private_repo_access else 0
            if effective_dept:
                rows = conn.execute(
                    """
                    SELECT * FROM doc_update_requests
                    WHERE upper(agency_id) = ?
                      AND upper(department_id) = ?
                      AND (tier != 'kho_rieng' OR (upper(department_id) = ? AND ? = 1) OR ? = 1)
                    ORDER BY id DESC
                    """,
                    (
                        actor.agency_id.upper(),
                        effective_dept,
                        actor.department_id.upper(),
                        priv_flag,
                        1 if actor.rbac_role == "agency_leader" else 0,
                    ),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT * FROM doc_update_requests
                    WHERE upper(agency_id) = ?
                      AND (tier != 'kho_rieng' OR (upper(department_id) = ? AND ? = 1) OR ? = 1)
                    ORDER BY id DESC
                    """,
                    (
                        actor.agency_id.upper(),
                        actor.department_id.upper(),
                        priv_flag,
                        1 if actor.rbac_role == "agency_leader" else 0,
                    ),
                ).fetchall()
    return {"requests": [dict(r) for r in rows]}


@router.post("/m04/update-requests")
def create_doc_update_request(
    req: DocUpdateRequestCreate,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    dept_clean = req.department_id.strip().upper()
    enforce_dept_scope(actor, dept_clean)
    now = utc_now_iso()
    requester = actor.email
    replaces_clean = req.replaces_doc_number.strip()
    with get_conn(actor.db_path) as conn:
        dept_exists = conn.execute(
            "SELECT id, agency_id FROM departments WHERE upper(id) = ?",
            (dept_clean,),
        ).fetchone()
        if not dept_exists and dept_clean not in {"VP", "KT", "VHXH", "NNMT", "TTPVHCC", "DU_VP", "DU_XD", "DU_UBKT", "MTTQ"}:
            raise HTTPException(
                status_code=422,
                detail=f"Mã bộ phận '{dept_clean}' không thuộc danh mục phòng ban của đơn vị.",
            )
        req_agency = (
            str(dept_exists["agency_id"]).upper()
            if dept_exists and (actor.role == "owner" or actor.rbac_role in {"super_admin", "ward_admin"})
            else actor.agency_id.upper()
        )
        cur = conn.execute(
            """
            INSERT INTO doc_update_requests(
                doc_number, title, tier, department_id, reason, requested_by, status,
                agency_id, replaces_doc_number, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, 'cho_duyet', ?, ?, ?)
            """,
            (
                req.doc_number.strip(),
                req.title.strip(),
                req.tier,
                dept_clean,
                req.reason.strip(),
                requester,
                req_agency,
                replaces_clean,
                now,
            ),
        )
        new_id = cur.lastrowid
        conn.commit()
        row = dict(
            conn.execute(
                "SELECT * FROM doc_update_requests WHERE id = ?",
                (new_id,),
            ).fetchone()
        )

    log_audit(
        actor_email=actor.email,
        department_id=dept_clean,
        module_code="M04",
        action="REQUEST_DOC_UPDATE",
        detail=f"Đề nghị cập nhật văn bản {req.doc_number}: {req.title[:80]}",
        db_path=actor.db_path,
    )
    return row


@router.patch("/m04/update-requests/{request_id}/review")
def review_doc_update_request(
    request_id: int,
    req: DocUpdateReviewRequest,
    actor: ActorContext = Depends(require_doc_approver_actor),
) -> dict[str, Any]:
    from backend.auth import assert_agency_and_security_access

    now = utc_now_iso()
    inserted_doc: dict[str, Any] | None = None
    with get_conn(actor.db_path) as conn:
        existing_row = conn.execute(
            "SELECT * FROM doc_update_requests WHERE id = ?",
            (request_id,),
        ).fetchone()
        if not existing_row:
            raise HTTPException(status_code=404, detail="Không tìm thấy đề nghị cập nhật.")
        existing = dict(existing_row)
        req_agency = str(existing.get("agency_id") or "UBND").upper()
        assert_agency_and_security_access(
            actor,
            resource_agency_id=req_agency,
            security_level="thuong",
        )
        if str(existing["tier"]) == "kho_rieng":
            enforce_dept_scope(actor, str(existing["department_id"]))
            if actor.role != "owner" and not actor.private_repo_access and actor.rbac_role not in {"super_admin", "ward_admin", "agency_leader"}:
                raise HTTPException(
                    status_code=403,
                    detail="Tài khoản không được cấp quyền thao tác Kho dữ liệu riêng của phòng.",
                )
        if existing["status"] != "cho_duyet":
            raise HTTPException(
                status_code=409,
                detail="Đề nghị cập nhật này đã được xử lý trước đó.",
            )

        conn.execute(
            "UPDATE doc_update_requests SET status = ? WHERE id = ?",
            (req.status, request_id),
        )

        if req.status == "da_duyet":
            target_dept = (
                str(existing["department_id"]).upper()
                if existing["tier"] == "kho_rieng"
                else "ALL"
            )
            doc_content = (
                req.content.strip()
                or f"Văn bản cập nhật theo đề nghị của bộ phận {existing['department_id']}: {existing['reason']}"
            )
            doc_summary = req.summary.strip() or existing["reason"][:220]
            doc_source_url = req.source_url.strip() or _default_source_url(
                str(existing["doc_number"]), str(existing["tier"])
            )
            cur = conn.execute(
                """
                INSERT INTO official_documents(
                    doc_number, title, doc_type, tier, department_id,
                    issuer, issued_date, status, summary, content, source_url,
                    agency_id, validity_status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'moi_cap_nhat', ?, ?, ?, ?, 'con_hieu_luc', ?)
                """,
                (
                    existing["doc_number"],
                    existing["title"],
                    req.doc_type.strip(),
                    existing["tier"],
                    target_dept,
                    req.issuer.strip(),
                    req.issued_date.strip(),
                    doc_summary,
                    doc_content,
                    doc_source_url,
                    req_agency,
                    now,
                ),
            )
            new_doc_id = int(cur.lastrowid)
            replaces_num = str(existing.get("replaces_doc_number") or "").strip()
            if replaces_num:
                import unicodedata

                def _norm_doc_num(val: str) -> str:
                    return unicodedata.normalize("NFC", val or "").strip().casefold()

                replaces_folded = _norm_doc_num(replaces_num)
                is_ward_admin = actor.role == "owner" or actor.rbac_role in {
                    "super_admin",
                    "ward_admin",
                }
                req_tier = str(existing["tier"])
                if req_tier == "kho_rieng":
                    cand_rows = conn.execute(
                        """
                        SELECT id, doc_number FROM official_documents
                        WHERE id != ? AND tier = 'kho_rieng' AND upper(agency_id) = ?
                        """,
                        (new_doc_id, req_agency),
                    ).fetchall()
                elif req_tier == "dia_phuong":
                    cand_rows = conn.execute(
                        """
                        SELECT id, doc_number FROM official_documents
                        WHERE id != ? AND tier = 'dia_phuong' AND upper(agency_id) = ?
                        """,
                        (new_doc_id, req_agency),
                    ).fetchall()
                elif req_tier == "trung_uong" and is_ward_admin:
                    cand_rows = conn.execute(
                        """
                        SELECT id, doc_number FROM official_documents
                        WHERE id != ? AND tier = 'trung_uong'
                        """,
                        (new_doc_id,),
                    ).fetchall()
                else:
                    cand_rows = []
                expired_ids = [
                    int(r["id"])
                    for r in cand_rows
                    if _norm_doc_num(str(r["doc_number"] or "")) == replaces_folded
                ]
                for old_id in expired_ids:
                    conn.execute(
                        """
                        UPDATE official_documents
                        SET validity_status = 'het_hieu_luc',
                            status = 'het_hieu_luc',
                            superseded_by = ?
                        WHERE id = ?
                        """,
                        (unicodedata.normalize("NFC", str(existing["doc_number"])).strip(), old_id),
                    )
            inserted_doc = serialize_official_doc(
                conn.execute(
                    "SELECT * FROM official_documents WHERE id = ?",
                    (new_doc_id,),
                ).fetchone()
            )

        conn.commit()
        updated_req = dict(
            conn.execute(
                "SELECT * FROM doc_update_requests WHERE id = ?",
                (request_id,),
            ).fetchone()
        )

    log_audit(
        actor_email=actor.email,
        department_id=updated_req["department_id"],
        module_code="M04",
        action="APPROVE_DOC_REQUEST" if req.status == "da_duyet" else "REJECT_DOC_REQUEST",
        detail=f"{'Phê duyệt' if req.status == 'da_duyet' else 'Từ chối'} đề nghị {updated_req['doc_number']}",
        db_path=actor.db_path,
    )
    return {"request": updated_req, "inserted_document": inserted_doc}


@router.post("/m05/sessions/{session_id}/upload")
async def upload_session_document(
    session_id: str,
    file: UploadFile = File(...),
    department_id: str | None = Query(default=None),
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    effective_dept = (department_id or actor.department_id).strip().upper()
    enforce_dept_scope(actor, effective_dept)

    raw_filename = file.filename or "tai_lieu.txt"
    if has_unsafe_filename_chars(raw_filename):
        raise HTTPException(
            status_code=400,
            detail="Tên tệp chứa ký tự điều khiển hoặc ký tự rỗng không hợp lệ.",
        )
    filename = Path(raw_filename).name
    try:
        raw_bytes = await read_upload_bounded(file)
        parsed = parse_document_full(filename, raw_bytes)
        extracted_text, parse_note = parsed["extracted_text"], parsed["parse_note"]
    except FileTooLargeError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except UnsupportedFileError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    mime_type = _infer_mime_type(filename, file.content_type)
    record = {
        "file_id": uuid.uuid4().hex[:12],
        "filename": filename,
        "size_bytes": len(raw_bytes),
        "ext": Path(filename).suffix.lower(),
        "extracted_text": extracted_text,
        "parse_note": parse_note,
        "uploaded_at": utc_now_iso(),
    }
    state = SESSION_STORE.add_file(
        session_id,
        record,
        raw_bytes=raw_bytes,
        mime_type=mime_type,
        tenant_slug=actor.tenant_slug,
        actor_email=actor.email,
        department_id=effective_dept,
    )
    log_audit(
        actor_email=actor.email,
        department_id=effective_dept,
        module_code="M05",
        action="SESSION_UPLOAD",
        detail=f"Tải tệp tạm trong phiên: {filename} ({len(raw_bytes)} bytes)",
        db_path=actor.db_path,
    )
    return state


@router.get("/m05/sessions/{session_id}/files/{file_id}/raw")
def stream_session_uploaded_file(
    session_id: str,
    file_id: str,
    department_id: str | None = Query(default=None),
    actor: ActorContext = Depends(get_actor),
) -> Response:
    effective_dept = (department_id or actor.department_id).strip().upper()
    enforce_dept_scope(actor, effective_dept)

    blob_info = SESSION_STORE.get_file_blob(
        session_id,
        file_id,
        tenant_slug=actor.tenant_slug,
        actor_email=actor.email,
        department_id=effective_dept,
    )
    if not blob_info:
        raise HTTPException(
            status_code=404,
            detail="Tệp phiên không tồn tại hoặc đã được xóa khỏi bộ nhớ tạm.",
        )
    filename = str(blob_info["filename"])
    raw_mime = str(blob_info["mime_type"])
    safe_mime, stream_headers = _safe_inline_stream_headers(filename, raw_mime)
    return Response(
        content=bytes(blob_info["bytes"]),
        media_type=safe_mime,
        headers=stream_headers,
    )


@router.post("/m05/sessions/{session_id}/process")
def process_session_documents(
    session_id: str,
    req: ProcessSessionRequest,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    enforce_dept_scope(actor, req.department_id)
    result = process_session_files(
        session_id=session_id,
        department_id=req.department_id,
        action=req.action,
        actor_email=actor.email,
        tenant_slug=actor.tenant_slug,
        db_path=actor.db_path,
    )
    log_audit(
        actor_email=actor.email,
        department_id=req.department_id,
        module_code="M05",
        action=f"PROCESS_{req.action.upper()}",
        detail=f"Xử lý {result['file_count']} tệp phiên với tác vụ {req.action}",
        db_path=actor.db_path,
    )
    return result
