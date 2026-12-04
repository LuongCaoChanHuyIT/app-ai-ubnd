from __future__ import annotations

import re
from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile

from backend.auth import ActorContext, assert_agency_and_security_access, get_actor
from backend.routers.dispatches_and_tasks import _validate_dispatch_links
from backend.db import get_conn, log_audit, utc_now_iso
from backend.schemas import (
    DraftCopilotRequest,
    DraftV2CreateRequest,
    DraftV2PatchRequest,
)
from backend.services.doc_parser import (
    FileTooLargeError,
    UnsupportedFileError,
    parse_document_full,
    read_upload_bounded,
)
from backend.services.llm_gateway import generate_llm_text
from backend.services.nd30_engine import (
    ND124_COMPLAINT_CATALOG,
    ND30_BASE_DOC_TYPE_CATALOG,
    ND30_DOC_TYPE_CATALOG,
    ND30_SLUG_MAP,
    audit_nd30_draft,
    build_nd124_complaint_draft,
    build_nd30_draft,
    export_nd30_docx_bytes,
    sanitize_llm_nd30_body,
)

router = APIRouter(prefix="/api/soan-thao", tags=["drafting-v2"])


def _resolve_dept_row(conn: Any, actor: ActorContext) -> dict[str, Any]:
    row = conn.execute(
        "SELECT * FROM departments WHERE id = ?",
        (actor.department_id,),
    ).fetchone()
    if row:
        d = dict(row)
        if d["id"] not in {"VP", "KT", "VHXH", "NNMT"}:
            d["code"] = d.get("short_code") or "VP"
        return d
    return {
        "id": "VP",
        "code": "VP",
        "name": "Văn phòng HĐND và UBND",
    }


def _load_accessible_draft(conn: Any, actor: ActorContext, draft_id: int) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM draft_documents WHERE id = ?", (draft_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Không tìm thấy bản nháp văn bản.")
    draft = dict(row)
    if (str(draft["owner_email"]).lower() != actor.email.lower()
            and actor.role != "owner" and actor.rbac_role not in {"super_admin", "ward_admin"}):
        raise HTTPException(status_code=403, detail="Bản nháp thuộc cán bộ khác.")
    assert_agency_and_security_access(
        actor,
        resource_agency_id=str(draft["agency_id"]),
        security_level="thuong",
        assigned_emails=[str(draft["owner_email"])],
    )
    return draft


@router.get("/catalog")
def get_soan_thao_catalog(actor: ActorContext = Depends(get_actor)) -> dict[str, Any]:
    is_admin = actor.role == "owner" or actor.rbac_role in {"super_admin", "ward_admin"}
    with get_conn(actor.db_path) as conn:
        if is_admin:
            rows = conn.execute(
                "SELECT * FROM draft_documents ORDER BY updated_at DESC, id DESC LIMIT 40"
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT * FROM draft_documents
                WHERE upper(agency_id) = ? AND lower(owner_email) = ?
                ORDER BY updated_at DESC, id DESC LIMIT 40
                """,
                (actor.agency_id.upper(), actor.email.lower()),
            ).fetchall()
    return {
        "doc_types": ND30_BASE_DOC_TYPE_CATALOG,
        "complaint_templates": ND124_COMPLAINT_CATALOG,
        "all_templates": ND30_DOC_TYPE_CATALOG,
        "drafts": [dict(r) for r in rows],
    }


@router.post("/drafts", status_code=201)
def create_nd30_draft(
    req: DraftV2CreateRequest,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    slug = req.doc_slug.strip().lower()
    spec = ND30_SLUG_MAP.get(slug)
    if not spec:
        raise HTTPException(
            status_code=404,
            detail=f"Loại văn bản '{slug}' không thuộc danh mục mẫu văn bản Nghị định 30/2020/NĐ-CP & Nghị định 124/2020/NĐ-CP.",
        )

    now = utc_now_iso()
    with get_conn(actor.db_path) as conn:
        _validate_dispatch_links(conn, actor, req.incoming_doc_id, req.task_id)
        dept = _resolve_dept_row(conn, actor)
        inc_context = ""
        use_title = req.title.strip()
        if req.incoming_doc_id:
            inc = conn.execute(
                "SELECT doc_number, issuer, title, extracted_text, agency_id, security_level, assigned_to, department_id FROM incoming_documents WHERE id = ?",
                (req.incoming_doc_id,),
            ).fetchone()
            if inc:
                assert_agency_and_security_access(
                    actor,
                    resource_agency_id=str(inc["agency_id"] or "UBND"),
                    security_level=str(inc["security_level"] or "thuong"),
                    assigned_emails=[
                        p.strip().lower()
                        for p in re.split(r"[,;|\s]+", str(inc["assigned_to"] or ""))
                        if "@" in p
                    ],
                    assigned_department_id=str(inc["department_id"] or "ALL"),
                )
                if not use_title:
                    use_title = f"Phúc đáp văn bản {inc['doc_number']} của {inc['issuer']}"
                inc_context = f"Căn cứ văn bản đến số {inc['doc_number']} của {inc['issuer']} về {inc['title']}."

        if not use_title:
            use_title = f"Thực hiện công tác chuyên môn ({spec['doc_type']})"

        default_rcpt_map = {
            "DU": "Các chi bộ, ban xây dựng Đảng trực thuộc Đảng ủy",
            "UBMTTQ": "Ban Công tác Mặt trận các khu phố và các đoàn thể",
        }
        if slug.startswith("kn-"):
            built = build_nd124_complaint_draft(
                slug=slug,
                department=dept,
                title=use_title,
                key_points=req.key_points.strip() or inc_context,
                recipient=req.recipient.strip()
                or "Ông/Bà người khiếu nại và các cơ quan, đơn vị liên quan",
                db_path=actor.db_path,
                agency_id=actor.agency_id.upper(),
            )
        else:
            built = build_nd30_draft(
                department=dept,
                doc_type=spec["doc_type"],
                title=use_title,
                key_points=req.key_points.strip() or inc_context,
                recipient=req.recipient.strip()
                or default_rcpt_map.get(actor.agency_id.upper(), "Các bộ phận chuyên môn trực thuộc UBND"),
                actor_email=actor.email,
                authority_mode="auto",
                db_path=actor.db_path,
                agency_id=actor.agency_id.upper(),
            )
        content = built["draft_text"]
        audit_agency = "UBND" if slug.startswith("kn-") else actor.agency_id.upper()
        audit = audit_nd30_draft(
            department_id=dept["code"],
            doc_type=spec["doc_type"],
            draft_text=content,
            db_path=actor.db_path,
            agency_id=audit_agency,
        )
        cur = conn.execute(
            """
            INSERT INTO draft_documents(
                doc_slug, doc_type, title, content, agency_id, department_id,
                owner_email, incoming_doc_id, outgoing_doc_id, task_id, audit_score, status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, 'da_luu', ?, ?)
            """,
            (
                slug,
                spec["doc_type"],
                use_title,
                content,
                actor.agency_id.upper(),
                dept["code"],
                actor.email.lower(),
                req.incoming_doc_id,
                req.task_id,
                int(audit["score"]),
                now,
                now,
            ),
        )
        draft_id = int(cur.lastrowid)
        conn.commit()
        saved = dict(conn.execute("SELECT * FROM draft_documents WHERE id = ?", (draft_id,)).fetchone())
    return {"draft": saved, "audit": audit}


@router.get("/drafts/{draft_id}")
def get_nd30_draft(
    draft_id: int,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    with get_conn(actor.db_path) as conn:
        draft = _load_accessible_draft(conn, actor, draft_id)
    audit_agency = "UBND" if str(draft["doc_slug"]).startswith("kn-") else str(draft["agency_id"] or "UBND")
    audit = audit_nd30_draft(
        department_id=str(draft["department_id"] or "VP"),
        doc_type=str(draft["doc_type"]),
        draft_text=str(draft["content"]),
        db_path=actor.db_path,
        agency_id=audit_agency,
    )
    return {"draft": draft, "audit": audit}


@router.patch("/drafts/{draft_id}")
def patch_nd30_draft(
    draft_id: int,
    req: DraftV2PatchRequest,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    now = utc_now_iso()
    with get_conn(actor.db_path) as conn:
        draft = _load_accessible_draft(conn, actor, draft_id)
        next_title = req.title.strip() if req.title is not None else str(draft["title"])
        next_content = req.content if req.content is not None else str(draft["content"])
        next_status = req.status.strip() if req.status is not None else str(draft["status"])

        audit_agency = "UBND" if str(draft["doc_slug"]).startswith("kn-") else str(draft["agency_id"] or "UBND")
        audit = audit_nd30_draft(
            department_id=str(draft["department_id"] or "VP"),
            doc_type=str(draft["doc_type"]),
            draft_text=next_content,
            db_path=actor.db_path,
            agency_id=audit_agency,
        )
        conn.execute(
            """
            UPDATE draft_documents
            SET title = ?, content = ?, status = ?, audit_score = ?, updated_at = ?
            WHERE id = ?
            """,
            (next_title, next_content, next_status, int(audit["score"]), now, draft_id),
        )
        conn.commit()
        updated = dict(conn.execute("SELECT * FROM draft_documents WHERE id = ?", (draft_id,)).fetchone())
    return {"draft": updated, "audit": audit}


@router.delete("/drafts/{draft_id}")
def delete_nd30_draft(
    draft_id: int,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    with get_conn(actor.db_path) as conn:
        draft = _load_accessible_draft(conn, actor, draft_id)
        if str(draft["owner_email"]).lower() != actor.email.lower() and actor.role != "owner":
            raise HTTPException(status_code=403, detail="Chỉ người tạo bản nháp mới được xóa.")
        conn.execute("DELETE FROM draft_documents WHERE id = ?", (draft_id,))
        conn.commit()
    return {"deleted": True, "id": draft_id}


def _formalize_instruction_clause(instruction: str, ref_text: str) -> list[str]:
    clean_inst = re.sub(r"^(?:hãy|vui\s+lòng|bổ\s+sung(?:\s+nội\s+dung)?|viết\s+thêm)\s*[:,-]?\s*", "", instruction.strip(), flags=re.IGNORECASE).strip()
    if clean_inst:
        clean_inst = clean_inst[0].upper() + clean_inst[1:]
    clauses: list[str] = []
    if clean_inst:
        clauses.append(clean_inst.rstrip(".") + ".")
    if ref_text.strip():
        first_ref = next((ln.strip() for ln in ref_text.splitlines() if len(ln.strip()) >= 12), "")
        if first_ref:
            clauses.append(f"Triển khai đồng bộ theo nội dung tài liệu căn cứ: {first_ref[:220].rstrip('.')}.")
    return clauses


@router.post("/drafts/{draft_id}/copilot")
def run_nd30_draft_copilot(
    draft_id: int,
    req: DraftCopilotRequest,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    now = utc_now_iso()
    with get_conn(actor.db_path) as conn:
        draft = _load_accessible_draft(conn, actor, draft_id)
        dept = _resolve_dept_row(conn, actor)
        draft_ag = str(draft["agency_id"] or "UBND").upper()
        draft_dept_code = str(draft["department_id"] or dept["code"]).strip().upper()
        matched_dept = conn.execute(
            """
            SELECT * FROM departments
            WHERE upper(id) = ?
               OR (upper(agency_id) = ? AND upper(short_code) = ?)
            ORDER BY CASE WHEN upper(id) = ? THEN 0 ELSE 1 END
            LIMIT 1
            """,
            (draft_dept_code, draft_ag, draft_dept_code, draft_dept_code),
        ).fetchone()
        if matched_dept:
            dept = dict(matched_dept)
            if dept["id"] not in {"VP", "KT", "VHXH", "NNMT"}:
                dept["code"] = dept.get("short_code") or draft_dept_code
        else:
            dept["code"] = draft_dept_code

        existing_body = sanitize_llm_nd30_body(str(draft["content"]))
        llm_res = generate_llm_text(
            system_instruction=(
                "Bạn là Trợ lý AI soạn thảo văn bản hành chính theo Nghị định 30/2020/NĐ-CP. "
                "Chỉ trả về từ 3 đến 6 câu điều khoản/nội dung hành chính trang trọng (mỗi ý 1 dòng), "
                "KHÔNG sinh lại Quốc hiệu, Tiêu ngữ, Số ký hiệu hoặc Nơi nhận."
            ),
            user_input=(
                f"Loại văn bản: {draft['doc_type']}\n"
                f"Trích yếu: {draft['title']}\n"
                f"Nội dung hiện tại:\n" + "\n".join(existing_body) + "\n\n"
                f"Yêu cầu chỉnh sửa/bổ sung: {req.instruction}\n"
                f"Tài liệu căn cứ đính kèm: {req.reference_file_text[:4000]}"
            ),
            temperature=0.2,
            db_path=actor.db_path,
        )
        llm_clauses = sanitize_llm_nd30_body(llm_res.text) if llm_res.text else []
        if llm_clauses:
            merged_clauses = llm_clauses
        else:
            added = _formalize_instruction_clause(req.instruction, req.reference_file_text)
            merged_clauses = (existing_body[:4] + added)[:7]

        is_nd124 = str(draft["doc_slug"]).startswith("kn-")
        if is_nd124:
            rebuilt = build_nd124_complaint_draft(
                slug=str(draft["doc_slug"]),
                department=dept,
                title=str(draft["title"]),
                key_points="\n".join(merged_clauses),
                db_path=actor.db_path,
                agency_id="UBND",
            )
        else:
            rebuilt = build_nd30_draft(
                department=dept,
                doc_type=str(draft["doc_type"]),
                title=str(draft["title"]),
                key_points="\n".join(merged_clauses),
                actor_email=actor.email,
                authority_mode="auto",
                db_path=actor.db_path,
                custom_body_lines=merged_clauses,
                agency_id=str(draft["agency_id"] or "UBND"),
            )
        new_content = rebuilt["draft_text"]
        audit = audit_nd30_draft(
            department_id=str(draft["department_id"] or "VP"),
            doc_type=str(draft["doc_type"]),
            draft_text=new_content,
            db_path=actor.db_path,
            agency_id="UBND" if is_nd124 else str(draft["agency_id"] or "UBND"),
        )
        conn.execute(
            "UPDATE draft_documents SET content = ?, audit_score = ?, updated_at = ? WHERE id = ?",
            (new_content, int(audit["score"]), now, draft_id),
        )
        conn.commit()
        updated = dict(conn.execute("SELECT * FROM draft_documents WHERE id = ?", (draft_id,)).fetchone())

    return {
        "draft": updated,
        "audit": audit,
        "copilot_message": (
            f"Đã cập nhật nội dung dự thảo {draft['doc_type']} theo yêu cầu và giữ nguyên thể thức Quốc hiệu – Tiêu ngữ – Nơi nhận chuẩn Nghị định 30/2020/NĐ-CP."
        ),
        "model_used": llm_res.model_used or "",
    }


@router.get("/drafts/{draft_id}/export-docx")
def export_nd30_draft_docx(
    draft_id: int,
    actor: ActorContext = Depends(get_actor),
) -> Response:
    with get_conn(actor.db_path) as conn:
        draft = _load_accessible_draft(conn, actor, draft_id)
    docx_bytes = export_nd30_docx_bytes(str(draft["content"]), str(draft["title"]))
    safe_slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", str(draft["doc_slug"]))
    fname = f"{safe_slug}-{draft_id}.docx"
    encoded = quote(fname, safe="")
    return Response(
        content=docx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={
            "Content-Disposition": f"attachment; filename=\"{fname}\"; filename*=UTF-8''{encoded}",
        },
    )


@router.post("/extract-reference")
async def extract_copilot_reference_file(
    file: UploadFile = File(...),
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    fname = file.filename or "tai_lieu_can_cu.txt"
    try:
        raw = await read_upload_bounded(file)
        parsed = parse_document_full(fname, raw)
    except UnsupportedFileError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileTooLargeError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc

    return {
        "filename": fname,
        "extracted_text": str(parsed.get("extracted_text") or "")[:15000],
        "warnings": list(parsed.get("warnings") or []),
    }


@router.post("/drafts/{draft_id}/publish-outgoing")
def publish_draft_to_outgoing(
    draft_id: int,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    now = utc_now_iso()
    with get_conn(actor.db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        draft = _load_accessible_draft(conn, actor, draft_id)
        _validate_dispatch_links(conn, actor, draft["incoming_doc_id"], draft["task_id"])
        existing_out_id = draft.get("outgoing_doc_id")
        if existing_out_id:
            outgoing = conn.execute("SELECT status, issue_number FROM outgoing_documents WHERE id = ?", (existing_out_id,)).fetchone()
            if outgoing is None or outgoing["status"] not in {"du_thao", "tra_lai"} or outgoing["issue_number"]:
                raise HTTPException(status_code=409, detail="Văn bản đi đã được trình duyệt hoặc cấp số.")
            conn.execute(
                """
                UPDATE outgoing_documents
                SET doc_type = ?, title = ?, content = ?,
                    incoming_doc_id = COALESCE(incoming_doc_id, ?),
                    task_id = COALESCE(task_id, ?),
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    draft["doc_type"],
                    draft["title"],
                    draft["content"],
                    draft.get("incoming_doc_id"),
                    draft.get("task_id"),
                    now,
                    existing_out_id,
                ),
            )
            out_id = int(existing_out_id)
        else:
            draft_ag = str(draft["agency_id"] or "UBND").upper()
            default_signer = {
                "DU": "Bí thư Đảng ủy",
                "UBMTTQ": "Chủ tịch Ủy ban MTTQVN",
            }.get(draft_ag, "Chủ tịch UBND")
            cur = conn.execute(
                """
                INSERT INTO outgoing_documents(
                    issue_number, doc_type, title, recipient, urgency, security_level,
                    signer, status, content, agency_id, department_id, incoming_doc_id, task_id,
                    created_by, created_at, updated_at
                ) VALUES ('', ?, ?, 'Các bộ phận, đơn vị liên quan', 'thuong', 'thuong', ?, 'du_thao', ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    draft["doc_type"],
                    draft["title"],
                    default_signer,
                    draft["content"],
                    draft_ag,
                    str(draft["department_id"] or actor.department_id),
                    draft.get("incoming_doc_id"),
                    draft.get("task_id"),
                    actor.email.lower(),
                    now,
                    now,
                ),
            )
            out_id = int(cur.lastrowid)
            conn.execute(
                "UPDATE draft_documents SET outgoing_doc_id = ?, status = 'da_chuyen_vb_di', updated_at = ? WHERE id = ?",
                (out_id, now, draft_id),
            )
        conn.commit()
        updated_draft = dict(conn.execute("SELECT * FROM draft_documents WHERE id = ?", (draft_id,)).fetchone())
        out_doc = dict(conn.execute("SELECT * FROM outgoing_documents WHERE id = ?", (out_id,)).fetchone())
    log_audit(actor.email, actor.department_id, "SOAN_THAO", "PUBLISH_OUTGOING", f"Chuyển nháp #{draft_id} sang VB đi #{out_id}", actor.db_path)
    return {"draft": updated_draft, "outgoing_document": out_doc}
