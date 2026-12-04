from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile

from backend.auth import ActorContext, assert_agency_and_security_access, get_actor
from backend.db import get_conn, log_audit, utc_now_iso
from backend.schemas import (
    DocumentCommentCreateRequest,
    DocumentCommentPatchRequest,
    IncomingDocAssignRequest,
    IncomingDocCreateRequest,
    IncomingDocPatchRequest,
    OutgoingActionNoteRequest,
    OutgoingActionReasonRequest,
    OutgoingDocCreateRequest,
    OutgoingDocPatchRequest,
    TaskDelegateRequest,
    TaskExtensionCreateRequest,
    TaskExtensionDecisionRequest,
    TaskRedoRequest,
    TaskReturnRequest,
    TaskV2CreateRequest,
    TaskV2PatchRequest,
)
from backend.services.doc_parser import (
    FileTooLargeError,
    UnsupportedFileError,
    parse_document_full,
    read_upload_bounded,
)
from backend.services.legal_kb import fold_vietnamese
from backend.services.nd30_engine import audit_nd30_draft, resolve_doc_symbol_and_kind
from backend.services.tool_trace import compute_actor_task_buckets

router = APIRouter(prefix="/api/van-ban", tags=["dispatches-and-tasks"])

INTAKE_ALLOWED_ROLES = {
    "super_admin",
    "ward_admin",
    "agency_leader",
    "dept_head",
    "clerk",
}


def _require_intake_actor(actor: ActorContext) -> None:
    if actor.role != "owner" and actor.rbac_role not in INTAKE_ALLOWED_ROLES:
        raise HTTPException(
            status_code=403,
            detail="Chỉ Văn thư, Trưởng phòng, Lãnh đạo cơ quan hoặc Quản trị viên mới được phép tiếp nhận / phân công văn bản đến.",
        )


def _normalize_date_token(d_str: str, m_str: str, y_str: str) -> str:
    try:
        return f"{int(y_str):04d}-{int(m_str):02d}-{int(d_str):02d}"
    except ValueError:
        return date.today().isoformat()


def _extract_clerical_metadata(text: str, filename: str, profile: dict[str, Any]) -> dict[str, Any]:
    cleaned = text.strip()
    folded = fold_vietnamese(cleaned)

    # 1. doc_number
    doc_num = str(profile.get("doc_number") or "").strip()
    m_num = re.search(
        r"(?:Số|So)\s*:\s*([0-9]{1,6}\s*/\s*[A-Za-zÀ-ỹ0-9\-]+)",
        cleaned,
        flags=re.IGNORECASE,
    )
    if m_num:
        doc_num = re.sub(r"\s+", "", m_num.group(1))
    elif not doc_num:
        m_any = re.search(r"\b(\d{1,5}/[A-ZÀ-Ỹ0-9\-]{2,20})\b", cleaned)
        doc_num = m_any.group(1) if m_any else "VB-DEN"

    # 2. issued_date
    issued_iso = date.today().isoformat()
    m_slash = re.search(r"ngày\s+(\d{1,2})[/-](\d{1,2})[/-](\d{4})", cleaned, flags=re.IGNORECASE)
    m_words = re.search(
        r"ngày\s+(\d{1,2})\s+tháng\s+(\d{1,2})\s+năm\s+(\d{4})",
        cleaned,
        flags=re.IGNORECASE,
    )
    if m_slash:
        issued_iso = _normalize_date_token(m_slash.group(1), m_slash.group(2), m_slash.group(3))
    elif m_words:
        issued_iso = _normalize_date_token(m_words.group(1), m_words.group(2), m_words.group(3))

    # 3. suggested_due_date
    due_iso = (date.today() + timedelta(days=7)).isoformat()
    m_due = re.search(
        r"(?:trước\s+ngày|chậm\s+nhất\s+ngày|hạn\s+xử\s+lý[:\s]*|hoàn\s+thành\s+trước\s+ngày)\s*(\d{1,2})[/-](\d{1,2})[/-](\d{4})",
        cleaned,
        flags=re.IGNORECASE,
    )
    if m_due:
        due_iso = _normalize_date_token(m_due.group(1), m_due.group(2), m_due.group(3))

    # 4. issuer
    issuer = str(profile.get("issuer") or "").strip()
    m_issuer = re.search(
        r"của\s+((?:Sở|Bộ|UBND|Ủy ban nhân dân|Công an|Ban|Văn phòng|Thanh tra)[^\n,;]{2,80}?)(?:\s+về\s+|\n|$)",
        cleaned,
        flags=re.IGNORECASE,
    )
    if m_issuer:
        issuer = m_issuer.group(1).strip()
    elif not issuer or issuer == "UBND Phường, Xã":
        first_line = next((ln.strip() for ln in cleaned.splitlines() if ln.strip()), "")
        issuer = first_line[:120] if first_line else "Cơ quan cấp trên"

    # 5. doc_type
    doc_type = "Công văn"
    for kw, label in [
        ("quyet dinh", "Quyết định"),
        ("ke hoach", "Kế hoạch"),
        ("bao cao", "Báo cáo"),
        ("thong bao", "Thông báo"),
        ("to trinh", "Tờ trình"),
        ("giay moi", "Giấy mời"),
        ("huong dan", "Hướng dẫn"),
        ("cong dien", "Công điện"),
    ]:
        if kw in folded[:400]:
            doc_type = label
            break

    # 6. field_code
    field_code = "HC"
    for kw, fc in [
        ("tu phap", "TP"),
        ("phap luat", "TP"),
        ("ho tich", "TP"),
        ("dat dai", "DD"),
        ("trat tu xay dung", "DT"),
        ("do thi", "DT"),
        ("moi truong", "MT"),
        ("ngan sach", "KT"),
        ("tai chinh", "KT"),
        ("an ninh", "ANTT"),
        ("ho ngheo", "LDTBXH"),
        ("bao tro", "LDTBXH"),
        ("y te", "YT"),
        ("giao duc", "GD"),
        ("cai cach hanh chinh", "CCHC"),
    ]:
        if kw in folded:
            field_code = fc
            break

    # 7. title
    m_about = re.search(r"\b(về\s+(?:việc\s+)?[^\n.]{6,220})", cleaned, flags=re.IGNORECASE)
    if m_about:
        raw_t = m_about.group(1).strip()
        title = raw_t[0].upper() + raw_t[1:]
    else:
        title = str(profile.get("summary") or filename)[:240]

    # 8. urgency & security
    urgency = "thuong"
    if "hoa toc" in folded[:400]:
        urgency = "hoa_toc"
    elif "thuong khan" in folded[:400]:
        urgency = "thuong_khan"
    elif "khan" in folded[:300]:
        urgency = "khan"

    security_level = "thuong"
    if "toi mat" in folded[:300]:
        security_level = "toi_mat"
    elif re.search(r"\bmat\b", folded[:250]):
        security_level = "mat"

    # 9. signer
    signer = ""
    m_sig = re.search(r"(?:GIÁM ĐỐC|CHỦ TỊCH|TRƯỞNG PHÒNG|TRƯỞNG BAN)\s*[-–:\n]+\s*([^\n]{3,60})", cleaned)
    if m_sig:
        signer = m_sig.group(1).strip()

    return {
        "doc_number": doc_num,
        "issued_date": issued_iso,
        "received_date": date.today().isoformat(),
        "doc_type": doc_type,
        "issuer": issuer,
        "field_code": field_code,
        "title": title,
        "urgency": urgency,
        "security_level": security_level,
        "signer": signer,
        "suggested_due_date": due_iso,
        "extracted_summary": cleaned[:500],
        "extracted_text": cleaned[:25000],
    }


def _extract_assigned_tokens(raw_assigned: str, extra_creator: str = "") -> list[str]:
    return list(
        dict.fromkeys(
            m.lower()
            for m in re.findall(
                r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+",
                f"{raw_assigned} {extra_creator}",
            )
        )
    )


def _extract_task_participants(task: dict[str, Any]) -> list[str]:
    raw_coords = task.get("coordinators_json") or task.get("coordinators") or ""
    if isinstance(raw_coords, list):
        coord_str = " ".join(str(c) for c in raw_coords)
    else:
        coord_str = str(raw_coords)
    return _extract_assigned_tokens(str(task.get("assignee") or ""), coord_str)


def _parse_iso_date_or_400(raw: str, label: str) -> date:
    cleaned = (raw or "").strip()
    try:
        parsed = date.fromisoformat(cleaned)
        if parsed.isoformat() != cleaned:
            raise ValueError("Expected YYYY-MM-DD")
        return parsed
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=f"{label} không đúng định dạng ngày YYYY-MM-DD.",
        ) from exc


def _can_actor_see_dispatch_in_list(actor: ActorContext, row: dict[str, Any], is_outgoing: bool = False) -> bool:
    if actor.role == "owner" or actor.rbac_role in {"super_admin", "ward_admin"}:
        return True
    row_agency = str(row.get("agency_id") or "UBND").upper()
    actor_agency = str(actor.agency_id or "UBND").upper()
    assigned_raw = str(row.get("assigned_to") or "")
    creator = str(row.get("created_by") or "")
    assigned_emails = set(_extract_assigned_tokens(assigned_raw, creator if is_outgoing else ""))
    is_assigned = actor.email.lower() in assigned_emails or (
        not assigned_emails
        and bool(actor.full_name)
        and actor.full_name.strip().lower() == assigned_raw.strip().lower()
    )

    if row_agency != actor_agency and not is_assigned:
        return False

    sec = str(row.get("security_level") or "thuong").lower()
    if sec in {"mat", "toi_mat"}:
        if actor.rbac_role in {"agency_leader", "clerk"} and row_agency == actor_agency:
            return True
        return is_assigned

    if actor.rbac_role in {"agency_leader", "clerk"}:
        return True

    # specialist / dept_head: own dept, explicitly assigned, or agency-wide general ('ALL' / '')
    row_dept = str(row.get("department_id") or "ALL").upper()
    if row_dept in {"ALL", "", actor.department_id.upper()} or is_assigned:
        return True
    # Outgoing issued dispatches in same agency are visible when non-secret; drafts stay dept-scoped
    if is_outgoing and str(row.get("status") or "") != "du_thao":
        return True
    return False


def _serialize_incoming(row: Any) -> dict[str, Any]:
    d = dict(row)
    try:
        d["attachments"] = json.loads(str(d.pop("attachments_json", "[]")))
    except Exception:
        d["attachments"] = []
    return d


def _record_doc_history(
    conn: Any,
    *,
    doc_kind: str,
    doc_id: int,
    actor: ActorContext,
    action: str,
    detail: str,
    now: str,
) -> None:
    conn.execute(
        """
        INSERT INTO document_history(doc_kind, doc_id, actor_email, actor_name, action, detail, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            doc_kind,
            int(doc_id),
            actor.email.lower(),
            actor.full_name or actor.email,
            action,
            detail,
            now,
        ),
    )


def _load_accessible_doc_for_kind(
    conn: Any,
    actor: ActorContext,
    doc_kind: str,
    doc_id: int,
    *,
    enforce_dept_scope: bool = False,
) -> dict[str, Any]:
    kind = doc_kind.strip().lower()
    if kind not in {"den", "di"}:
        raise HTTPException(status_code=400, detail="Loại văn bản không hợp lệ (chỉ chấp nhận 'den' hoặc 'di').")
    if kind == "den":
        row = conn.execute("SELECT * FROM incoming_documents WHERE id = ?", (doc_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Không tìm thấy văn bản đến.")
        doc = _serialize_incoming(row)
        assert_agency_and_security_access(
            actor,
            resource_agency_id=str(doc["agency_id"]),
            security_level=str(doc["security_level"]),
            assigned_emails=_extract_assigned_tokens(str(doc.get("assigned_to") or "")),
            assigned_department_id=str(doc.get("department_id") or "ALL"),
        )
        return doc
    row = conn.execute("SELECT * FROM outgoing_documents WHERE id = ?", (doc_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Không tìm thấy văn bản đi.")
    doc = dict(row)
    assert_agency_and_security_access(
        actor,
        resource_agency_id=str(doc["agency_id"]),
        security_level=str(doc["security_level"]),
        assigned_emails=_extract_assigned_tokens("", str(doc.get("created_by") or "")),
        assigned_department_id=(
            str(doc.get("department_id") or "ALL")
            if enforce_dept_scope or str(doc.get("status") or "") == "du_thao"
            else ""
        ),
    )
    return doc


@router.post("/den/extract")
async def extract_incoming_dispatch(
    main_file: UploadFile = File(...),
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    _require_intake_actor(actor)
    fname = main_file.filename or "van_ban_den.txt"
    try:
        raw = await read_upload_bounded(main_file)
        parsed = parse_document_full(fname, raw)
    except UnsupportedFileError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileTooLargeError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc

    extracted = _extract_clerical_metadata(
        parsed["extracted_text"],
        fname,
        parsed.get("doc_profile") or {},
    )
    return {"extracted": extracted, "warnings": parsed.get("warnings") or []}


@router.get("/den")
def list_incoming_dispatches(
    q: str = Query(default=""),
    status: str = Query(default=""),
    urgency: str = Query(default=""),
    from_date: str = Query(default=""),
    to_date: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    with get_conn(actor.db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM incoming_documents ORDER BY arrival_number DESC, id DESC"
        ).fetchall()

    visible: list[dict[str, Any]] = []
    q_fold = fold_vietnamese(q)
    for r in rows:
        item = _serialize_incoming(r)
        if not _can_actor_see_dispatch_in_list(actor, item, is_outgoing=False):
            continue
        if status and item["status"] != status:
            continue
        if urgency and item["urgency"] != urgency:
            continue
        rec_d = str(item.get("received_date") or "")[:10]
        if from_date and rec_d and rec_d < from_date[:10]:
            continue
        if to_date and rec_d and rec_d > to_date[:10]:
            continue
        if q_fold:
            hay = fold_vietnamese(
                f"{item['doc_number']} {item['title']} {item['issuer']} {item['signer']}"
            )
            if q_fold not in hay:
                continue
        visible.append(item)

    page_size = 25
    start = (page - 1) * page_size
    return {
        "total": len(visible),
        "page": page,
        "documents": visible[start : start + page_size],
    }


@router.post("/den", status_code=201)
def create_incoming_dispatch(
    req: IncomingDocCreateRequest,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    _require_intake_actor(actor)
    now = utc_now_iso()
    rec_date = req.received_date.strip() or date.today().isoformat()
    init_status = req.status
    if req.assigned_to.strip() and init_status == "tiep_nhan":
        init_status = "da_phan_cong"

    with get_conn(actor.db_path) as conn:
        if req.arrival_number and req.arrival_number > 0:
            arr_num = req.arrival_number
        else:
            max_row = conn.execute(
                "SELECT COALESCE(MAX(arrival_number), 100) AS m FROM incoming_documents WHERE upper(agency_id) = ?",
                (actor.agency_id.upper(),),
            ).fetchone()
            arr_num = int(max_row["m"]) + 1

        cur = conn.execute(
            """
            INSERT INTO incoming_documents(
                arrival_number, doc_number, issued_date, received_date, doc_type,
                issuer, field_code, title, urgency, security_level, signer, due_date,
                status, agency_id, department_id, assigned_to, extracted_text,
                attachments_json, created_by, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                arr_num,
                req.doc_number.strip(),
                req.issued_date.strip(),
                rec_date,
                req.doc_type.strip(),
                req.issuer.strip(),
                req.field_code.strip().upper(),
                req.title.strip(),
                req.urgency,
                req.security_level,
                req.signer.strip(),
                req.due_date.strip(),
                init_status,
                actor.agency_id.upper(),
                req.department_id.strip().upper() or "ALL",
                req.assigned_to.strip(),
                req.extracted_text,
                json.dumps(req.attachments, ensure_ascii=False),
                actor.email.lower(),
                now,
                now,
            ),
        )
        doc_id = int(cur.lastrowid)
        _record_doc_history(
            conn,
            doc_kind="den",
            doc_id=doc_id,
            actor=actor,
            action="CREATE",
            detail=f"Tiếp nhận văn bản đến {req.doc_number} ({req.issuer})",
            now=now,
        )
        log_audit(actor.email, actor.department_id, "VB_DEN", "CREATE_INCOMING",
                  f"Tiếp nhận VB đến {req.doc_number}", connection=conn)
        conn.commit()
        saved = _serialize_incoming(
            conn.execute("SELECT * FROM incoming_documents WHERE id = ?", (doc_id,)).fetchone()
        )
    return {"document": saved}


@router.get("/den/{doc_id}")
def get_incoming_dispatch_detail(
    doc_id: int,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    with get_conn(actor.db_path) as conn:
        row = conn.execute("SELECT * FROM incoming_documents WHERE id = ?", (doc_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Không tìm thấy văn bản đến.")
        doc = _serialize_incoming(row)
        assert_agency_and_security_access(
            actor,
            resource_agency_id=str(doc["agency_id"]),
            security_level=str(doc["security_level"]),
            assigned_emails=_extract_assigned_tokens(str(doc.get("assigned_to") or "")),
            assigned_department_id=str(doc.get("department_id") or "ALL"),
        )
        raw_linked = [
            dict(t)
            for t in conn.execute(
                "SELECT * FROM tasks WHERE incoming_doc_id = ? ORDER BY id DESC",
                (doc_id,),
            ).fetchall()
        ]
        ext_map = _load_pending_extensions_map(conn, [int(t["id"]) for t in raw_linked])
        linked_tasks = [_serialize_task_v2(t, ext_map.get(int(t["id"]), [])) for t in raw_linked]
    return {"document": doc, "linked_tasks": linked_tasks}


@router.get("/den/{doc_id}/delegate-suggestions")
def get_incoming_delegate_suggestions(
    doc_id: int,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    with get_conn(actor.db_path) as conn:
        row = conn.execute("SELECT * FROM incoming_documents WHERE id = ?", (doc_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Không tìm thấy văn bản đến.")
        doc = _serialize_incoming(row)
        assert_agency_and_security_access(
            actor,
            resource_agency_id=str(doc["agency_id"]),
            security_level=str(doc["security_level"]),
            assigned_emails=_extract_assigned_tokens(str(doc.get("assigned_to") or "")),
            assigned_department_id=str(doc.get("department_id") or "ALL"),
        )
        doc_agency = str(doc.get("agency_id") or actor.agency_id or "UBND").upper()
        doc_field = str(doc.get("field_code") or "").strip().upper()
        doc_dept = str(doc.get("department_id") or "").strip().upper()

        # Resolve departments whose field_codes_json matches doc_field
        matching_depts: set[str] = set()
        if doc_dept and doc_dept != "ALL":
            matching_depts.add(doc_dept)
        for d_row in conn.execute(
            "SELECT id, field_codes_json FROM departments WHERE upper(agency_id) = ? AND active = 1",
            (doc_agency,),
        ).fetchall():
            try:
                fcodes = [str(c).strip().upper() for c in json.loads(str(d_row["field_codes_json"] or "[]"))]
            except Exception:
                fcodes = []
            if doc_field and doc_field in fcodes:
                matching_depts.add(str(d_row["id"]).upper())

        open_counts: dict[str, int] = {}
        for t_row in conn.execute(
            """
            SELECT assignee
            FROM tasks
            WHERE upper(agency_id) = ?
              AND workflow_stage != 'da_xong'
              AND status != 'hoan_thanh'
            """,
            (doc_agency,),
        ).fetchall():
            for tok in _extract_assigned_tokens(str(t_row["assignee"] or "")):
                open_counts[tok] = open_counts.get(tok, 0) + 1

        users = conn.execute(
            """
            SELECT email, full_name, position, department_id, rbac_role
            FROM users_rbac
            WHERE active = 1
              AND upper(agency_id) = ?
              AND rbac_role IN ('specialist', 'dept_head', 'clerk', '')
            ORDER BY id ASC
            """,
            (doc_agency,),
        ).fetchall()

        candidates: list[dict[str, Any]] = []
        for u in users:
            u_email = str(u["email"]).strip().lower()
            u_dept = str(u["department_id"] or "VP").upper()
            u_rbac = str(u["rbac_role"] or "specialist")
            matches_field = u_dept in matching_depts
            candidates.append(
                {
                    "email": u_email,
                    "full_name": str(u["full_name"] or u_email),
                    "position": str(u["position"] or ""),
                    "department_id": u_dept,
                    "rbac_role": u_rbac,
                    "matches_field": matches_field,
                    "open_task_count": open_counts.get(u_email, 0),
                }
            )

        candidates.sort(
            key=lambda c: (
                0 if c["matches_field"] else 1,
                c["open_task_count"],
                0 if c["rbac_role"] == "specialist" else 1,
                c["full_name"].lower(),
            )
        )

    due_date_str = str(doc.get("due_date") or "").strip()[:10]
    suggested_internal = due_date_str
    if due_date_str:
        try:
            due_dt = date.fromisoformat(due_date_str)
            today_dt = date.today()
            cand_dt = due_dt - timedelta(days=2)
            if cand_dt < today_dt <= due_dt:
                cand_dt = due_dt - timedelta(days=1) if (due_dt - today_dt).days >= 1 else due_dt
            suggested_internal = cand_dt.isoformat()
        except ValueError:
            suggested_internal = due_date_str

    return {
        "due_date": due_date_str,
        "suggested_internal_due_date": suggested_internal,
        "candidates": candidates,
    }


@router.patch("/den/{doc_id}")
def patch_incoming_dispatch(
    doc_id: int,
    req: IncomingDocPatchRequest,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    _require_intake_actor(actor)
    now = utc_now_iso()
    with get_conn(actor.db_path) as conn:
        row = conn.execute("SELECT * FROM incoming_documents WHERE id = ?", (doc_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Không tìm thấy văn bản đến.")
        doc = _serialize_incoming(row)
        assert_agency_and_security_access(
            actor,
            resource_agency_id=str(doc["agency_id"]),
            security_level=str(doc["security_level"]),
            assigned_emails=_extract_assigned_tokens(str(doc.get("assigned_to") or "")),
            assigned_department_id=str(doc.get("department_id") or "ALL"),
        )
        next_status = req.status if req.status is not None else str(doc["status"])
        next_due = req.due_date.strip() if req.due_date is not None else str(doc.get("due_date") or "")
        next_assigned = req.assigned_to.strip() if req.assigned_to is not None else str(doc.get("assigned_to") or "")
        conn.execute(
            """
            UPDATE incoming_documents
            SET status = ?, due_date = ?, assigned_to = ?, updated_at = ?
            WHERE id = ?
            """,
            (next_status, next_due, next_assigned, now, doc_id),
        )
        _record_doc_history(
            conn,
            doc_kind="den",
            doc_id=doc_id,
            actor=actor,
            action="UPDATE",
            detail=f"Cập nhật trạng thái văn bản đến -> {next_status}",
            now=now,
        )
        conn.commit()
        updated = _serialize_incoming(
            conn.execute("SELECT * FROM incoming_documents WHERE id = ?", (doc_id,)).fetchone()
        )
    log_audit(
        actor.email,
        actor.department_id,
        "VB_DEN",
        "PATCH_INCOMING",
        f"Cập nhật VB đến #{doc_id} -> {next_status}",
        actor.db_path,
    )
    return {"document": updated}


@router.post("/den/{doc_id}/assign", status_code=201)
def assign_incoming_dispatch(
    doc_id: int,
    req: IncomingDocAssignRequest,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    _require_intake_actor(actor)
    now = utc_now_iso()
    assignee_email = req.assignee_email.strip().lower()
    with get_conn(actor.db_path) as conn:
        row = conn.execute("SELECT * FROM incoming_documents WHERE id = ?", (doc_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Không tìm thấy văn bản đến.")
        doc = _serialize_incoming(row)
        assert_agency_and_security_access(
            actor,
            resource_agency_id=str(doc["agency_id"]),
            security_level=str(doc["security_level"]),
            assigned_emails=_extract_assigned_tokens(str(doc.get("assigned_to") or "")),
            assigned_department_id=str(doc.get("department_id") or "ALL"),
        )
        if str(doc.get("status") or "") == "thu_hoi":
            raise HTTPException(
                status_code=409,
                detail="Văn bản đến đã có lệnh thu hồi, không thể phân công xử lý mới.",
            )
        u_row = conn.execute(
            "SELECT full_name, department_id FROM users_rbac WHERE lower(email) = ? AND active = 1",
            (assignee_email,),
        ).fetchone()
        if u_row is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy cán bộ đang hoạt động.")
        assignee_display = f"{u_row['full_name']} ({assignee_email})"
        target_dept = req.department_id.strip().upper() or str(u_row["department_id"]).upper()
        if target_dept != str(u_row["department_id"]).upper():
            raise HTTPException(status_code=400, detail="Cán bộ không thuộc phòng được chọn.")
        use_due = req.due_date.strip() or str(doc.get("due_date") or "") or (date.today() + timedelta(days=5)).isoformat()
        _parse_iso_date_or_400(use_due, "Hạn xử lý")

        t_cur = conn.execute(
            """
            INSERT INTO tasks(
                title, description, department_id, assignee, due_date, priority, status,
                progress, ref_doc_number, reminder_count, created_at, updated_at,
                agency_id, workflow_stage, my_role, urgency, coordinators_json, needs_reply_doc, incoming_doc_id
            ) VALUES (?, ?, ?, ?, ?, ?, 'cho_xu_ly', 0, ?, 0, ?, ?, ?, 'moi_giao', 'chu_tri', ?, ?, ?, ?)
            """,
            (
                f"Xử lý VB đến {doc['doc_number']}: {doc['title'][:180]}",
                req.note.strip() or f"Phân công xử lý văn bản đến {doc['doc_number']} của {doc['issuer']}.",
                target_dept,
                assignee_display,
                use_due,
                req.priority,
                doc["doc_number"],
                now,
                now,
                str(doc["agency_id"]).upper(),
                req.urgency,
                json.dumps(req.coordinators, ensure_ascii=False),
                1 if req.needs_reply_doc else 0,
                doc_id,
            ),
        )
        task_id = int(t_cur.lastrowid)

        conn.execute(
            """
            UPDATE incoming_documents
            SET status = 'da_phan_cong', assigned_to = ?, department_id = ?, due_date = ?, updated_at = ?
            WHERE id = ?
            """,
            (assignee_email, target_dept, use_due, now, doc_id),
        )
        _record_doc_history(
            conn,
            doc_kind="den",
            doc_id=doc_id,
            actor=actor,
            action="ASSIGN",
            detail=f"Phân công xử lý cho {assignee_display} (hạn {use_due})",
            now=now,
        )
        conn.execute(
            """
            INSERT INTO notifications(recipient_email, agency_id, title, body, link_href, category, is_read, created_at)
            VALUES (?, ?, ?, ?, '/van-ban/cong-viec?tab=can_lam', 'cong_viec', 0, ?)
            """,
            (
                assignee_email,
                str(doc["agency_id"]).upper(),
                f"Phân công xử lý văn bản đến {doc['doc_number']}",
                f"{doc['title']} (Hạn xử lý: {use_due})",
                now,
            ),
        )
        conn.commit()
        updated_doc = _serialize_incoming(
            conn.execute("SELECT * FROM incoming_documents WHERE id = ?", (doc_id,)).fetchone()
        )
        created_task = dict(
            conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        )
    log_audit(actor.email, actor.department_id, "VB_DEN", "ASSIGN_INCOMING", f"Phân công VB #{doc_id} cho {assignee_email}", actor.db_path)
    return {"document": updated_doc, "task": created_task}


@router.get("/di")
def list_outgoing_dispatches(
    q: str = Query(default=""),
    status: str = Query(default=""),
    from_date: str = Query(default=""),
    to_date: str = Query(default=""),
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    with get_conn(actor.db_path) as conn:
        rows = [
            dict(r)
            for r in conn.execute("SELECT * FROM outgoing_documents ORDER BY id DESC").fetchall()
        ]
    q_fold = fold_vietnamese(q)
    out: list[dict[str, Any]] = []
    for item in rows:
        if not _can_actor_see_dispatch_in_list(actor, item, is_outgoing=True):
            continue
        if status and item["status"] != status:
            continue
        created_d = str(item.get("created_at") or "")[:10]
        if from_date and created_d and created_d < from_date[:10]:
            continue
        if to_date and created_d and created_d > to_date[:10]:
            continue
        if q_fold:
            hay = fold_vietnamese(
                f"{item['issue_number']} {item['title']} {item['recipient']} {item['signer']}"
            )
            if q_fold not in hay:
                continue
        out.append(item)
    return {"total": len(out), "documents": out}


def _registry_year(timestamp: str) -> int:
    return datetime.fromisoformat(timestamp).astimezone(ZoneInfo("Asia/Ho_Chi_Minh")).year


def _normalize_issue_number_key(issue_number: str) -> str:
    cleaned = re.sub(r"\s+", "", (issue_number or "").strip()).lower()
    return re.sub(r"^0+(\d+)(?=[/-])", r"\1", cleaned)


def _assert_unique_outgoing_issue_number(
    conn: Any,
    *,
    agency_id: str,
    issue_number: str,
    year_str: str,
    exclude_id: int = 0,
) -> None:
    _check_issue_number(conn, agency_id=agency_id, issue_number=issue_number,
                        year_str=year_str, exclude_id=exclude_id)


def _check_issue_number(conn: Any, *, agency_id: str, issue_number: str,
                        year_str: str, exclude_id: int) -> None:
    norm_key = _normalize_issue_number_key(issue_number)
    if not norm_key:
        return
    rows = conn.execute(
        """
        SELECT id, issue_number FROM outgoing_documents
        WHERE id != ?
          AND upper(agency_id) = ?
          AND COALESCE(NULLIF(issue_year, ''), substr(created_at, 1, 4)) = ?
          AND trim(issue_number) != ''
        """,
        (exclude_id, agency_id.upper(), year_str),
    ).fetchall()
    for r in rows:
        if _normalize_issue_number_key(str(r["issue_number"])) == norm_key:
            raise HTTPException(
                status_code=409,
                detail=f"Số phát hành '{issue_number.strip()}' đã được cấp cho văn bản đi #{r['id']} trong năm {year_str}.",
            )


def _inject_issue_number_into_content(
    content: str, issue_number: str, previous_issue_number: str = ""
) -> str:
    clean_num = (issue_number or "").strip()
    if not clean_num or not content:
        return content
    prev_clean = (previous_issue_number or "").strip()
    if prev_clean:
        replaced_prev, n_prev = re.subn(
            r"Số\s*:?\s*" + re.escape(prev_clean),
            f"Số: {clean_num}",
            content,
            count=1,
            flags=re.IGNORECASE,
        )
        if n_prev > 0:
            return replaced_prev
    return re.sub(
        r"Số\s*:?\s*(?:\.{2,}|…|\d+)(?:\s*[/-]\s*[^\s]+)?",
        f"Số: {clean_num}",
        content,
        count=1,
    )


@router.get("/di/next-number")
def get_next_outgoing_issue_number(
    doc_type: str = Query(default="Công văn"),
    department_id: str = Query(default=""),
    agency_id: str = Query(default=""),
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    year = _registry_year(utc_now_iso())
    year_str = f"{year:04d}"
    is_ward_wide = actor.role == "owner" or actor.rbac_role in {"super_admin", "ward_admin"}
    req_ag = agency_id.strip().upper()
    if req_ag and not is_ward_wide and req_ag != actor.agency_id.upper():
        raise HTTPException(
            status_code=403,
            detail="Không được tra cứu sổ cấp số văn bản đi của cơ quan khác.",
        )
    agency_code = req_ag if (req_ag and is_ward_wide) else actor.agency_id.upper()
    dept_code = (department_id.strip().upper() or actor.department_id.upper() or "VP")

    with get_conn(actor.db_path) as conn:
        dept_row = conn.execute(
            "SELECT short_code, code FROM departments WHERE upper(id) = ?",
            (dept_code,),
        ).fetchone()
        if dept_row and dept_code not in {"VP", "KT", "VHXH", "NNMT"}:
            dept_short = str(dept_row["short_code"] or dept_row["code"] or dept_code).upper()
        else:
            dept_short = dept_code

        rows = conn.execute(
            """
            SELECT issue_number FROM outgoing_documents
            WHERE upper(agency_id) = ?
              AND COALESCE(NULLIF(issue_year, ''), substr(created_at, 1, 4)) = ?
              AND trim(issue_number) != ''
            """,
            (agency_code, year_str),
        ).fetchall()

    max_seq = 0
    for r in rows:
        m = re.match(r"^\s*0*(\d+)", str(r["issue_number"] or ""))
        if m:
            max_seq = max(max_seq, int(m.group(1)))
    next_seq = max_seq + 1
    seq_str = f"{next_seq:02d}" if next_seq < 10 else str(next_seq)
    _, sym = resolve_doc_symbol_and_kind(doc_type.strip() or "Công văn", dept_short, agency_code)
    sep = "-" if agency_code == "DU" else "/"
    return {
        "suggested_issue_number": f"{seq_str}{sep}{sym}",
        "next_seq": next_seq,
        "year": year,
    }


def _validate_dispatch_links(conn: Any, actor: ActorContext, incoming_id: int | None, task_id: int | None) -> None:
    if incoming_id is not None:
        _load_accessible_doc_for_kind(conn, actor, "den", incoming_id)
    if task_id is not None:
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhiệm vụ liên kết.")
        task = dict(row)
        assert_agency_and_security_access(
            actor, resource_agency_id=task["agency_id"],
            assigned_emails=_extract_task_participants(task),
            assigned_department_id=task["department_id"],
        )
        if incoming_id is not None and task["incoming_doc_id"] not in (None, incoming_id):
            raise HTTPException(status_code=409, detail="Nhiệm vụ thuộc văn bản đến khác.")


@router.post("/di", status_code=201)
def create_outgoing_dispatch(
    req: OutgoingDocCreateRequest,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    if req.status != "du_thao" or req.issue_number.strip():
        _require_intake_actor(actor)
    target_dept = req.department_id.strip().upper() or actor.department_id
    if (
        actor.role != "owner"
        and actor.rbac_role not in {"super_admin", "ward_admin", "agency_leader", "clerk"}
        and target_dept != actor.department_id.upper()
    ):
        raise HTTPException(
            status_code=403,
            detail="Không được tạo văn bản đi thuộc phòng ban khác.",
        )
    now = utc_now_iso()
    clean_issue = req.issue_number.strip()
    next_content = _inject_issue_number_into_content(req.content, clean_issue) if clean_issue else req.content
    with get_conn(actor.db_path) as conn:
        _validate_dispatch_links(conn, actor, req.incoming_doc_id, req.task_id)
        if req.status == "hoan_thanh":
            raise HTTPException(status_code=409, detail="Phải duyệt và phát hành văn bản sau khi tạo.")
        if clean_issue:
            _assert_unique_outgoing_issue_number(
                conn,
                agency_id=actor.agency_id.upper(),
                issue_number=clean_issue,
                year_str=str(_registry_year(now)),
                exclude_id=0,
            )
        cur = conn.execute(
            """
            INSERT INTO outgoing_documents(
                issue_number, doc_type, title, recipient, urgency, security_level,
                signer, status, content, agency_id, department_id, incoming_doc_id, task_id,
                created_by, created_at, updated_at, issue_year
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                clean_issue,
                req.doc_type.strip(),
                req.title.strip(),
                req.recipient.strip(),
                req.urgency,
                req.security_level,
                req.signer.strip(),
                req.status,
                next_content,
                actor.agency_id.upper(),
                target_dept,
                req.incoming_doc_id,
                req.task_id,
                actor.email.lower(),
                now,
                now,
                str(_registry_year(now)) if clean_issue else "",
            ),
        )
        doc_id = int(cur.lastrowid)
        if clean_issue:
            _check_issue_number(conn, agency_id=actor.agency_id, issue_number=clean_issue,
                                year_str=str(_registry_year(now)), exclude_id=doc_id)
        _record_doc_history(
            conn,
            doc_kind="di",
            doc_id=doc_id,
            actor=actor,
            action="CREATE",
            detail=f"Khởi tạo văn bản đi ({req.doc_type}): {req.title.strip()[:120]}",
            now=now,
        )
        conn.commit()
        doc = dict(conn.execute("SELECT * FROM outgoing_documents WHERE id = ?", (doc_id,)).fetchone())
    log_audit(actor.email, actor.department_id, "VB_DI", "CREATE_OUTGOING", f"Tạo VB đi #{doc_id}: {req.title[:80]}", actor.db_path)
    return {"document": doc}


@router.get("/di/{doc_id}")
def get_outgoing_dispatch_detail(
    doc_id: int,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    with get_conn(actor.db_path) as conn:
        row = conn.execute("SELECT * FROM outgoing_documents WHERE id = ?", (doc_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Không tìm thấy văn bản đi.")
        doc = dict(row)
        assert_agency_and_security_access(
            actor,
            resource_agency_id=str(doc["agency_id"]),
            security_level=str(doc["security_level"]),
            assigned_emails=_extract_assigned_tokens("", str(doc.get("created_by") or "")),
            assigned_department_id=(
                str(doc.get("department_id") or "ALL")
                if str(doc.get("status") or "") == "du_thao"
                else None
            ),
        )
    return {"document": doc}


@router.patch("/di/{doc_id}")
def patch_outgoing_dispatch(
    doc_id: int,
    req: OutgoingDocPatchRequest,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    now = utc_now_iso()
    with get_conn(actor.db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM outgoing_documents WHERE id = ?", (doc_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Không tìm thấy văn bản đi.")
        doc = dict(row)
        creator_email = str(doc.get("created_by") or "").strip().lower()
        assert_agency_and_security_access(
            actor,
            resource_agency_id=str(doc["agency_id"]),
            security_level=str(doc["security_level"]),
            assigned_emails=_extract_assigned_tokens("", creator_email),
            assigned_department_id=str(doc.get("department_id") or "ALL"),
        )
        is_creator = bool(creator_email) and creator_email == actor.email.lower()
        if actor.role != "owner" and actor.rbac_role not in INTAKE_ALLOWED_ROLES and not is_creator:
            raise HTTPException(
                status_code=403,
                detail="Chỉ người soạn thảo, Văn thư hoặc Lãnh đạo mới được chỉnh sửa văn bản đi này.",
            )
        if (req.issue_number is not None and req.issue_number.strip()) or (
            req.status is not None and req.status != "du_thao"
        ):
            _require_intake_actor(actor)

        next_issue = req.issue_number.strip() if req.issue_number is not None else str(doc["issue_number"] or "")
        year_str = str(doc.get("issue_year") or (str(doc["created_at"])[:4] if doc["issue_number"] else _registry_year(now)))
        if next_issue:
            _assert_unique_outgoing_issue_number(
                conn,
                agency_id=str(doc["agency_id"] or "UBND"),
                issue_number=next_issue,
                year_str=year_str,
                exclude_id=doc_id,
            )

        base_content = req.content if req.content is not None else str(doc["content"] or "")
        next_content = (
            _inject_issue_number_into_content(
                base_content,
                next_issue,
                previous_issue_number=str(doc.get("issue_number") or ""),
            )
            if next_issue
            else base_content
        )
        next_status = req.status if req.status is not None else str(doc["status"])
        if doc["status"] in {"luu_tru", "thu_hoi"} and req.issue_number is not None:
            raise HTTPException(status_code=409, detail="Số văn bản đã lưu trữ hoặc thu hồi không được sửa.")
        if doc["status"] == "hoan_thanh" and next_issue != doc["issue_number"]:
            if not next_issue or (actor.role != "owner" and actor.rbac_role not in {"super_admin", "ward_admin", "agency_leader"}):
                raise HTTPException(status_code=403, detail="Chỉ lãnh đạo được đính chính số đã phát hành.")
        if req.status in {"cho_phat_hanh", "tra_lai", "luu_tru", "thu_hoi"}:
            raise HTTPException(status_code=409, detail="Hãy dùng thao tác nghiệp vụ tương ứng.")
        if doc["status"] in {"hoan_thanh", "luu_tru", "thu_hoi"} and (
            req.status not in {None, doc["status"]} or any(
                getattr(req, field) is not None and getattr(req, field) != doc[field] for field in
                ("title", "recipient", "urgency", "security_level", "signer", "content")
            )
        ):
            raise HTTPException(status_code=409, detail="Không được sửa nội dung văn bản đã phát hành.")
        approved_by, approved_at = doc["approved_by"], doc["approved_at"]
        if doc["status"] == "cho_phat_hanh" and any(
            getattr(req, field) is not None and getattr(req, field) != doc[field]
            for field in ("title", "recipient", "urgency", "security_level", "signer", "content")
        ):
            raise HTTPException(status_code=409, detail="Trả lại dự thảo để sửa văn bản đã được duyệt.")
        if next_status == "hoan_thanh":
            if not next_issue or not (req.signer if req.signer is not None else doc["signer"]).strip():
                raise HTTPException(status_code=409, detail="Văn bản phát hành cần số và người ký.")
            if not approved_by:
                if actor.role != "owner" and actor.rbac_role not in {"super_admin", "ward_admin", "agency_leader"}:
                    raise HTTPException(status_code=409, detail="Văn bản chưa được lãnh đạo phê duyệt.")
                approved_by, approved_at = actor.email, now
            _validate_dispatch_links(conn, actor, doc["incoming_doc_id"], doc["task_id"])

        conn.execute(
            """
            UPDATE outgoing_documents
            SET issue_number = ?, title = ?, recipient = ?, urgency = ?, security_level = ?,
                signer = ?, status = ?, content = ?, issue_year = ?, approved_by = ?, approved_at = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                next_issue,
                req.title.strip() if req.title is not None else doc["title"],
                req.recipient.strip() if req.recipient is not None else doc["recipient"],
                req.urgency if req.urgency is not None else doc["urgency"],
                req.security_level if req.security_level is not None else doc["security_level"],
                req.signer.strip() if req.signer is not None else doc["signer"],
                next_status,
                next_content,
                year_str if next_issue else "",
                approved_by,
                approved_at,
                now,
                doc_id,
            ),
        )
        if next_issue:
            conn.execute(
                "UPDATE draft_documents SET content = ?, status = CASE WHEN ? = 'hoan_thanh' THEN 'da_ban_hanh' ELSE status END, updated_at = ? WHERE outgoing_doc_id = ?",
                (next_content, next_status, now, doc_id),
            )
        if next_status == "hoan_thanh" and doc.get("incoming_doc_id"):
            conn.execute(
                """
                UPDATE incoming_documents
                SET status = 'da_xu_ly', updated_at = ?
                WHERE id = ? AND status != 'thu_hoi'
                """,
                (now, int(doc["incoming_doc_id"])),
            )
        if (
            next_status == "hoan_thanh"
            and doc.get("task_id")
            and (
                actor.role == "owner"
                or actor.rbac_role
                in {"super_admin", "ward_admin", "agency_leader", "dept_head"}
            )
        ):
            linked_tid = int(doc["task_id"])
            conn.execute(
                """
                UPDATE tasks
                SET workflow_stage = 'da_xong', status = 'hoan_thanh', progress = 100, updated_at = ?
                WHERE id = ?
                """,
                (now, linked_tid),
            )
            conn.execute(
                """
                UPDATE citizen_feedbacks
                SET status = 'da_xu_ly', updated_at = ?
                WHERE task_id = ? AND status != 'da_xu_ly'
                """,
                (now, linked_tid),
            )
        _record_doc_history(
            conn,
            doc_kind="di",
            doc_id=doc_id,
            actor=actor,
            action="ISSUE_NUMBER" if (req.issue_number and req.issue_number.strip()) else "UPDATE",
            detail=(
                f"Cấp số phát hành {req.issue_number.strip()} (trạng thái {next_status})"
                if (req.issue_number and req.issue_number.strip())
                else f"Cập nhật văn bản đi (trạng thái {next_status})"
            ),
            now=now,
        )
        conn.commit()
        updated = dict(conn.execute("SELECT * FROM outgoing_documents WHERE id = ?", (doc_id,)).fetchone())
    log_audit(actor.email, actor.department_id, "VB_DI", "PATCH_OUTGOING", f"Cập nhật VB đi #{doc_id}", actor.db_path)
    return {"document": updated}


@router.get("/di/{doc_id}/ai-summary")
def get_outgoing_ai_summary(
    doc_id: int,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    with get_conn(actor.db_path) as conn:
        doc = _load_accessible_doc_for_kind(conn, actor, "di", doc_id)

    content = str(doc.get("content") or "")
    lines = [ln.strip() for ln in content.splitlines() if ln.strip()]
    legal_bases: list[str] = []
    key_points: list[str] = []
    for ln in lines:
        low = ln.lower()
        if low.startswith(("căn cứ ", "theo đề nghị ", "xét đề nghị ")):
            legal_bases.append(ln.rstrip(";,."))
        elif re.match(r"^(?:điều\s+\d+|i{1,3}\.|[1-9]\.|-\s+)", low) and not low.startswith("- lưu"):
            key_points.append(ln)
    if not key_points and lines:
        key_points = [
            ln
            for ln in lines
            if len(ln) >= 24
            and not ln.isupper()
            and not ln.lower().startswith(("căn cứ", "số:", "nơi nhận", "- lưu"))
        ][:4]

    audit = audit_nd30_draft(
        department_id=str(doc.get("department_id") or "VP"),
        doc_type=str(doc.get("doc_type") or "Công văn"),
        draft_text=content,
        db_path=actor.db_path,
        agency_id=str(doc.get("agency_id") or "UBND"),
    )
    recipient_scope = str(doc.get("recipient") or "").strip() or "Các bộ phận chuyên môn và tổ chức liên quan"
    headline = f"{doc.get('doc_type') or 'Văn bản'}: {doc.get('title') or ''}".strip()
    purpose = (
        f"Trình {doc.get('signer') or 'Lãnh đạo cơ quan'} xem xét ký duyệt gửi {recipient_scope}."
    )
    return {
        "doc_id": doc_id,
        "headline": headline,
        "purpose": purpose,
        "legal_bases": legal_bases[:6],
        "key_points": key_points[:6],
        "recipient_scope": recipient_scope,
        "audit_score": int(audit.get("score") or 0),
    }


@router.post("/di/{doc_id}/leader-approve")
def leader_approve_outgoing_dispatch(
    doc_id: int,
    req: OutgoingActionNoteRequest,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    if actor.role != "owner" and actor.rbac_role not in {"super_admin", "ward_admin", "agency_leader"}:
        raise HTTPException(
            status_code=403,
            detail="Chỉ Lãnh đạo cơ quan hoặc Quản trị viên mới được phép duyệt ký văn bản đi.",
        )
    now = utc_now_iso()
    with get_conn(actor.db_path) as conn:
        doc = _load_accessible_doc_for_kind(conn, actor, "di", doc_id, enforce_dept_scope=True)
        if str(doc.get("status") or "") in {"thu_hoi", "hoan_thanh", "da_phat_hanh", "luu_tru"}:
            raise HTTPException(
                status_code=409,
                detail="Không thể duyệt ký văn bản đi đã thu hồi, lưu kho hoặc đã hoàn thành phát hành.",
            )
        conn.execute(
            """
            UPDATE outgoing_documents
            SET status = 'cho_phat_hanh', approved_by = ?, approved_at = ?, updated_at = ?
            WHERE id = ?
            """,
            (actor.email.lower(), now, now, doc_id),
        )
        _record_doc_history(
            conn,
            doc_kind="di",
            doc_id=doc_id,
            actor=actor,
            action="LEADER_APPROVE",
            detail=req.note.strip() or "Lãnh đạo phê duyệt, chuyển Văn thư cấp số phát hành",
            now=now,
        )
        doc_agency = str(doc.get("agency_id") or actor.agency_id or "UBND").upper()
        notify_targets: list[str] = []
        creator_em = str(doc.get("created_by") or "").strip().lower()
        if "@" in creator_em:
            notify_targets.append(creator_em)
        for c_row in conn.execute(
            "SELECT email FROM users_rbac WHERE active = 1 AND upper(agency_id) = ? AND rbac_role = 'clerk'",
            (doc_agency,),
        ).fetchall():
            notify_targets.append(str(c_row["email"]).lower())
        for rcpt in dict.fromkeys(notify_targets):
            conn.execute(
                """
                INSERT INTO notifications(recipient_email, agency_id, title, body, link_href, category, is_read, created_at)
                VALUES (?, ?, ?, ?, ?, 'van_ban_di', 0, ?)
                """,
                (
                    rcpt,
                    doc_agency,
                    f"Lãnh đạo đã duyệt VB đi #{doc_id} — chờ cấp số phát hành",
                    str(doc.get("title") or ""),
                    f"/van-ban/di/{doc_id}",
                    now,
                ),
            )
        conn.commit()
        updated = dict(conn.execute("SELECT * FROM outgoing_documents WHERE id = ?", (doc_id,)).fetchone())
    log_audit(actor.email, actor.department_id, "VB_DI", "LEADER_APPROVE", f"Duyệt ký VB đi #{doc_id}", actor.db_path)
    return {"document": updated}


@router.post("/di/{doc_id}/return")
def return_outgoing_dispatch(
    doc_id: int,
    req: OutgoingActionReasonRequest,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    _require_task_approver(actor, "trả lại dự thảo văn bản đi")
    now = utc_now_iso()
    with get_conn(actor.db_path) as conn:
        doc = _load_accessible_doc_for_kind(conn, actor, "di", doc_id, enforce_dept_scope=True)
        if str(doc.get("status") or "") in {"thu_hoi", "hoan_thanh", "da_phat_hanh"}:
            raise HTTPException(
                status_code=409,
                detail="Không thể trả lại văn bản đi đã thu hồi hoặc đã phát hành.",
            )
        conn.execute(
            """
            UPDATE outgoing_documents
            SET status = 'tra_lai', return_reason = ?, updated_at = ?
            WHERE id = ?
            """,
            (req.reason.strip(), now, doc_id),
        )
        _record_doc_history(
            conn,
            doc_kind="di",
            doc_id=doc_id,
            actor=actor,
            action="RETURN_DRAFT",
            detail=f"Trả lại dự thảo: {req.reason.strip()}",
            now=now,
        )
        creator_em = str(doc.get("created_by") or "").strip().lower()
        if "@" in creator_em:
            conn.execute(
                """
                INSERT INTO notifications(recipient_email, agency_id, title, body, link_href, category, is_read, created_at)
                VALUES (?, ?, ?, ?, ?, 'van_ban_di', 0, ?)
                """,
                (
                    creator_em,
                    str(doc.get("agency_id") or actor.agency_id or "UBND").upper(),
                    f"Văn bản đi #{doc_id} bị trả lại chỉnh sửa",
                    f"{doc.get('title') or ''} — Lý do: {req.reason.strip()}",
                    f"/van-ban/di/{doc_id}",
                    now,
                ),
            )
        conn.commit()
        updated = dict(conn.execute("SELECT * FROM outgoing_documents WHERE id = ?", (doc_id,)).fetchone())
    log_audit(actor.email, actor.department_id, "VB_DI", "RETURN_OUTGOING", f"Trả lại VB đi #{doc_id}", actor.db_path)
    return {"document": updated}


@router.post("/di/{doc_id}/archive")
def archive_outgoing_dispatch(
    doc_id: int,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    _require_intake_actor(actor)
    now = utc_now_iso()
    with get_conn(actor.db_path) as conn:
        _load_accessible_doc_for_kind(conn, actor, "di", doc_id, enforce_dept_scope=True)
        conn.execute(
            "UPDATE outgoing_documents SET status = 'luu_tru', updated_at = ? WHERE id = ?",
            (now, doc_id),
        )
        _record_doc_history(
            conn,
            doc_kind="di",
            doc_id=doc_id,
            actor=actor,
            action="ARCHIVE",
            detail="Lưu kho hồ sơ văn bản đi",
            now=now,
        )
        conn.commit()
        updated = dict(conn.execute("SELECT * FROM outgoing_documents WHERE id = ?", (doc_id,)).fetchone())
    log_audit(actor.email, actor.department_id, "VB_DI", "ARCHIVE_OUTGOING", f"Lưu kho VB đi #{doc_id}", actor.db_path)
    return {"document": updated}


@router.post("/di/{doc_id}/recall")
def recall_outgoing_dispatch(
    doc_id: int,
    req: OutgoingActionReasonRequest,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    _require_intake_actor(actor)
    now = utc_now_iso()
    with get_conn(actor.db_path) as conn:
        doc = _load_accessible_doc_for_kind(conn, actor, "di", doc_id, enforce_dept_scope=True)
        conn.execute(
            """
            UPDATE outgoing_documents
            SET status = 'thu_hoi', recall_reason = ?, updated_at = ?
            WHERE id = ?
            """,
            (req.reason.strip(), now, doc_id),
        )
        _record_doc_history(
            conn,
            doc_kind="di",
            doc_id=doc_id,
            actor=actor,
            action="RECALL",
            detail=f"Thu hồi văn bản đi: {req.reason.strip()}",
            now=now,
        )
        creator_em = str(doc.get("created_by") or "").strip().lower()
        if "@" in creator_em:
            conn.execute(
                """
                INSERT INTO notifications(recipient_email, agency_id, title, body, link_href, category, is_read, created_at)
                VALUES (?, ?, ?, ?, ?, 'van_ban_di', 0, ?)
                """,
                (
                    creator_em,
                    str(doc.get("agency_id") or actor.agency_id or "UBND").upper(),
                    f"Thu hồi văn bản đi #{doc_id}",
                    f"{doc.get('title') or ''} — Lý do: {req.reason.strip()}",
                    f"/van-ban/di/{doc_id}",
                    now,
                ),
            )
        conn.commit()
        updated = dict(conn.execute("SELECT * FROM outgoing_documents WHERE id = ?", (doc_id,)).fetchone())
    log_audit(actor.email, actor.department_id, "VB_DI", "RECALL_OUTGOING", f"Thu hồi VB đi #{doc_id}", actor.db_path)
    return {"document": updated}


@router.get("/{doc_kind}/{doc_id}/comments")
def list_document_comments(
    doc_kind: str,
    doc_id: int,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    kind = doc_kind.strip().lower()
    with get_conn(actor.db_path) as conn:
        _load_accessible_doc_for_kind(conn, actor, kind, doc_id)
        rows = [
            dict(r)
            for r in conn.execute(
                """
                SELECT * FROM document_comments
                WHERE doc_kind = ? AND doc_id = ?
                ORDER BY id ASC
                """,
                (kind, doc_id),
            ).fetchall()
        ]
    return {"comments": rows}


@router.post("/{doc_kind}/{doc_id}/comments", status_code=201)
def create_document_comment(
    doc_kind: str,
    doc_id: int,
    req: DocumentCommentCreateRequest,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    kind = doc_kind.strip().lower()
    now = utc_now_iso()
    with get_conn(actor.db_path) as conn:
        _load_accessible_doc_for_kind(conn, actor, kind, doc_id)
        cur = conn.execute(
            """
            INSERT INTO document_comments(doc_kind, doc_id, author_email, author_name, body, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (kind, doc_id, actor.email.lower(), actor.full_name or actor.email, req.body.strip(), now, now),
        )
        cid = int(cur.lastrowid)
        conn.commit()
        saved = dict(conn.execute("SELECT * FROM document_comments WHERE id = ?", (cid,)).fetchone())
    return {"comment": saved}


@router.patch("/{doc_kind}/{doc_id}/comments/{comment_id}")
def patch_document_comment(
    doc_kind: str,
    doc_id: int,
    comment_id: int,
    req: DocumentCommentPatchRequest,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    kind = doc_kind.strip().lower()
    now = utc_now_iso()
    with get_conn(actor.db_path) as conn:
        _load_accessible_doc_for_kind(conn, actor, kind, doc_id)
        c_row = conn.execute(
            "SELECT * FROM document_comments WHERE id = ? AND doc_kind = ? AND doc_id = ?",
            (comment_id, kind, doc_id),
        ).fetchone()
        if not c_row:
            raise HTTPException(status_code=404, detail="Không tìm thấy bình luận.")
        if str(c_row["author_email"]).lower() != actor.email.lower() and actor.role != "owner":
            raise HTTPException(status_code=403, detail="Chỉ tác giả mới được sửa bình luận này.")
        conn.execute(
            "UPDATE document_comments SET body = ?, updated_at = ? WHERE id = ?",
            (req.body.strip(), now, comment_id),
        )
        conn.commit()
        updated = dict(conn.execute("SELECT * FROM document_comments WHERE id = ?", (comment_id,)).fetchone())
    return {"comment": updated}


@router.delete("/{doc_kind}/{doc_id}/comments/{comment_id}")
def delete_document_comment(
    doc_kind: str,
    doc_id: int,
    comment_id: int,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    kind = doc_kind.strip().lower()
    with get_conn(actor.db_path) as conn:
        _load_accessible_doc_for_kind(conn, actor, kind, doc_id)
        c_row = conn.execute(
            "SELECT * FROM document_comments WHERE id = ? AND doc_kind = ? AND doc_id = ?",
            (comment_id, kind, doc_id),
        ).fetchone()
        if not c_row:
            raise HTTPException(status_code=404, detail="Không tìm thấy bình luận.")
        if str(c_row["author_email"]).lower() != actor.email.lower() and actor.role != "owner":
            raise HTTPException(status_code=403, detail="Chỉ tác giả mới được xóa bình luận này.")
        conn.execute("DELETE FROM document_comments WHERE id = ?", (comment_id,))
        conn.commit()
    return {"deleted": True, "id": comment_id}


@router.get("/{doc_kind}/{doc_id}/history")
def list_document_history(
    doc_kind: str,
    doc_id: int,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    kind = doc_kind.strip().lower()
    with get_conn(actor.db_path) as conn:
        _load_accessible_doc_for_kind(conn, actor, kind, doc_id)
        rows = [
            dict(r)
            for r in conn.execute(
                """
                SELECT * FROM document_history
                WHERE doc_kind = ? AND doc_id = ?
                ORDER BY id ASC
                """,
                (kind, doc_id),
            ).fetchall()
        ]
    return {"history": rows}


def _load_pending_extensions_map(conn: Any, task_ids: list[int]) -> dict[int, list[dict[str, Any]]]:
    clean_ids = sorted({int(tid) for tid in task_ids if tid})
    if not clean_ids:
        return {}
    placeholders = ",".join("?" for _ in clean_ids)
    rows = conn.execute(
        f"""
        SELECT * FROM task_extension_requests
        WHERE task_id IN ({placeholders}) AND status = 'cho_duyet'
        ORDER BY id DESC
        """,
        clean_ids,
    ).fetchall()
    out: dict[int, list[dict[str, Any]]] = {}
    for r in rows:
        d = dict(r)
        out.setdefault(int(d["task_id"]), []).append(d)
    return out


def _serialize_task_v2(
    row: dict[str, Any],
    pending_extensions: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    d = dict(row)
    d["needs_reply_doc"] = bool(d.get("needs_reply_doc", 0))
    d["reopen_count"] = int(d.get("reopen_count") or 0)
    d["internal_due_date"] = str(d.get("internal_due_date") or "")
    d["delegated_by"] = str(d.get("delegated_by") or "")
    d["delegation_note"] = str(d.get("delegation_note") or "")
    d["return_reason"] = str(d.get("return_reason") or "")
    d["redo_note"] = str(d.get("redo_note") or "")
    d["pending_extensions"] = pending_extensions if pending_extensions is not None else []
    try:
        d["coordinators"] = json.loads(str(d.get("coordinators_json") or "[]"))
    except Exception:
        d["coordinators"] = []
    return d


@router.get("/cong-viec")
def list_tasks_v2(
    tab: str = Query(default="can_lam"),
    q: str = Query(default=""),
    due_filter: str = Query(default="tat_ca"),
    my_role: str = Query(default="tat_ca"),
    urgency: str = Query(default="tat_ca"),
    priority: str = Query(default="tat_ca"),
    agency_id: str = Query(default=""),
    from_date: str = Query(default=""),
    to_date: str = Query(default=""),
    needs_reply_doc: str = Query(default=""),
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    today_iso = date.today().isoformat()
    in_7_iso = (date.today() + timedelta(days=7)).isoformat()

    with get_conn(actor.db_path) as conn:
        buckets = compute_actor_task_buckets(conn, actor)
        all_tids = [int(r["id"]) for r in buckets["all_rows"] if r.get("id")]
        pending_ext_map = _load_pending_extensions_map(conn, all_tids)

    counts = {
        "can_lam": len(buckets["can_lam"]),
        "cho_duyet": len(buckets["cho_duyet"]),
        "theo_doi": len(buckets["theo_doi"]),
        "da_xong": len(buckets["da_xong"]),
        "tat_ca": len(buckets["all_rows"]),
    }

    tab_map = {
        "can_lam": buckets["can_lam"],
        "cho_duyet": buckets["cho_duyet"],
        "theo_doi": buckets["theo_doi"],
        "da_xong": buckets["da_xong"],
        "tat_ca": buckets["all_rows"],
    }
    pool = tab_map.get(tab, buckets["can_lam"])
    q_fold = fold_vietnamese(q)
    want_reply = needs_reply_doc.strip().lower() in {"1", "true", "yes"}

    filtered: list[dict[str, Any]] = []
    for raw_r in pool:
        item = _serialize_task_v2(raw_r, pending_ext_map.get(int(raw_r["id"]), []))
        due = str(item.get("due_date") or "")[:10]

        # 1. due_filter
        if due_filter == "qua_han" and (not due or due >= today_iso):
            continue
        if due_filter == "hom_nay" and due != today_iso:
            continue
        if due_filter == "7_ngay_toi" and (not due or due > in_7_iso):
            continue
        if due_filter == "khong_han" and due:
            continue

        # 2. my_role
        if my_role and my_role != "tat_ca" and item.get("my_role", "chu_tri") != my_role:
            continue

        # 3. urgency
        if urgency == "khan_tro_len" and item.get("urgency", "thuong") not in {
            "khan",
            "thuong_khan",
            "hoa_toc",
        }:
            continue
        if urgency == "thuong" and item.get("urgency", "thuong") != "thuong":
            continue

        # 4. priority
        if priority and priority != "tat_ca":
            row_prio = str(item.get("priority") or "trung_binh")
            if priority == "thuong" and row_prio not in {"thuong", "trung_binh"}:
                continue
            elif priority != "thuong" and row_prio != priority:
                continue

        # 5. agency_id
        if agency_id and str(item.get("agency_id") or "UBND").upper() != agency_id.strip().upper():
            continue

        # 6. date range (created_at)
        created_d = str(item.get("created_at") or "")[:10]
        if from_date and created_d and created_d < from_date[:10]:
            continue
        if to_date and created_d and created_d > to_date[:10]:
            continue

        # 7. needs_reply_doc
        if want_reply and not item["needs_reply_doc"]:
            continue

        if q_fold:
            hay = fold_vietnamese(
                f"{item['title']} {item['description']} {item['assignee']} {item.get('ref_doc_number', '')}"
            )
            if q_fold not in hay:
                continue

        filtered.append(item)

    return {"tab": tab, "counts": counts, "tasks": filtered}


@router.post("/cong-viec", status_code=201)
def create_task_v2(
    req: TaskV2CreateRequest,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    is_mgr = actor.role == "owner" or actor.rbac_role in INTAKE_ALLOWED_ROLES
    if not is_mgr and not actor.can_manage_tasks:
        raise HTTPException(
            status_code=403,
            detail="Tài khoản chưa được phân quyền giao nhiệm vụ công tác.",
        )
    target_dept = req.department_id.strip().upper() or actor.department_id
    if (
        actor.role != "owner"
        and actor.rbac_role not in {"super_admin", "ward_admin", "agency_leader", "clerk"}
        and target_dept != actor.department_id.upper()
    ):
        raise HTTPException(
            status_code=403,
            detail="Không được giao việc sang phòng ban khác ngoài phạm vi phụ trách.",
        )
    _parse_iso_date_or_400(req.due_date, "Hạn xử lý")
    now = utc_now_iso()
    with get_conn(actor.db_path) as conn:
        _validate_dispatch_links(conn, actor, req.incoming_doc_id, None)
        cur = conn.execute(
            """
            INSERT INTO tasks(
                title, description, department_id, assignee, due_date, priority, status,
                progress, ref_doc_number, reminder_count, created_at, updated_at,
                agency_id, workflow_stage, my_role, urgency, coordinators_json, needs_reply_doc, incoming_doc_id
            ) VALUES (?, ?, ?, ?, ?, ?, 'cho_xu_ly', 0, ?, 0, ?, ?, ?, 'moi_giao', ?, ?, ?, ?, ?)
            """,
            (
                req.title.strip(),
                req.description.strip() or req.title.strip(),
                target_dept,
                req.assignee.strip(),
                req.due_date.strip(),
                req.priority,
                req.ref_doc_number.strip(),
                now,
                now,
                actor.agency_id.upper(),
                req.my_role,
                req.urgency,
                json.dumps(req.coordinators, ensure_ascii=False),
                1 if req.needs_reply_doc else 0,
                req.incoming_doc_id,
            ),
        )
        task_id = int(cur.lastrowid)
        emails = _extract_assigned_tokens(req.assignee)
        if emails:
            conn.execute(
                """
                INSERT INTO notifications(recipient_email, agency_id, title, body, link_href, category, is_read, created_at)
                VALUES (?, ?, ?, ?, '/van-ban/cong-viec?tab=can_lam', 'cong_viec', 0, ?)
                """,
                (
                    emails[0],
                    actor.agency_id.upper(),
                    f"Giao nhiệm vụ mới: {req.title[:100]}",
                    f"Hạn hoàn thành: {req.due_date}",
                    now,
                ),
            )
        conn.commit()
        created = _serialize_task_v2(
            dict(conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone())
        )
    return {"task": created}


@router.patch("/cong-viec/{task_id}")
def patch_task_v2(
    task_id: int,
    req: TaskV2PatchRequest,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    now = utc_now_iso()
    with get_conn(actor.db_path) as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhiệm vụ.")
        t = dict(row)
        assert_agency_and_security_access(
            actor,
            resource_agency_id=str(t.get("agency_id") or "UBND"),
            security_level="thuong",
            assigned_emails=_extract_task_participants(t),
            assigned_department_id=str(t.get("department_id") or "ALL"),
        )

        is_manager = actor.role == "owner" or actor.rbac_role in {
            "super_admin", "ward_admin", "agency_leader", "dept_head"
        }
        if not is_manager and actor.email.lower() not in _extract_task_participants(t):
            raise HTTPException(status_code=403, detail="Chỉ người tham gia hoặc quản lý mới được sửa nhiệm vụ.")
        if req.due_date is not None:
            _require_task_approver(actor, "sửa hạn nhiệm vụ")
            _parse_iso_date_or_400(req.due_date, "Hạn xử lý")

        next_stage = req.workflow_stage if req.workflow_stage is not None else str(t.get("workflow_stage") or "dang_xu_ly")
        next_prog = req.progress if req.progress is not None else int(t.get("progress") or 0)
        next_status = req.status if req.status is not None else str(t.get("status") or "dang_thuc_hien")

        if req.workflow_stage == "moi_giao":
            next_status = "cho_xu_ly"
            if req.progress is None:
                next_prog = 0
        elif req.workflow_stage == "dang_xu_ly":
            next_status = "dang_thuc_hien"
            if next_prog == 0:
                next_prog = 15
        elif req.workflow_stage == "cho_duyet":
            next_status = "dang_thuc_hien"
            if next_prog < 80 and req.progress is None:
                next_prog = 90
        elif req.workflow_stage == "da_xong":
            if actor.role != "owner" and actor.rbac_role not in {
                "super_admin",
                "ward_admin",
                "agency_leader",
                "dept_head",
            }:
                raise HTTPException(
                    status_code=403,
                    detail="Chỉ Lãnh đạo cơ quan, Trưởng phòng hoặc Quản trị viên mới được phê duyệt hoàn thành nhiệm vụ.",
                )
            next_status = "hoan_thanh"
            next_prog = 100
        elif req.status == "hoan_thanh":
            _require_task_approver(actor, "phê duyệt hoàn thành nhiệm vụ")
            if req.workflow_stage is not None:
                raise HTTPException(status_code=409, detail="Trạng thái và giai đoạn nhiệm vụ không nhất quán.")
            next_stage, next_status, next_prog = "da_xong", "hoan_thanh", 100

        conn.execute(
            """
            UPDATE tasks
            SET workflow_stage = ?, status = ?, progress = ?,
                priority = ?, urgency = ?, my_role = ?,
                needs_reply_doc = ?, due_date = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                next_stage,
                next_status,
                next_prog,
                req.priority if req.priority is not None else t["priority"],
                req.urgency if req.urgency is not None else t.get("urgency", "thuong"),
                req.my_role if req.my_role is not None else t.get("my_role", "chu_tri"),
                (1 if req.needs_reply_doc else 0)
                if req.needs_reply_doc is not None
                else int(t.get("needs_reply_doc") or 0),
                req.due_date.strip() if req.due_date is not None else t["due_date"],
                now,
                task_id,
            ),
        )
        inc_id = t.get("incoming_doc_id")
        if inc_id:
            if next_stage in {"dang_xu_ly", "cho_duyet"}:
                conn.execute(
                    """
                    UPDATE incoming_documents
                    SET status = 'dang_xu_ly', updated_at = ?
                    WHERE id = ? AND status IN ('tiep_nhan', 'cho_phan_cong', 'da_phan_cong')
                    """,
                    (now, int(inc_id)),
                )
            elif next_stage == "da_xong" or next_status == "hoan_thanh":
                open_cnt = int(
                    conn.execute(
                        """
                        SELECT COUNT(*) AS c FROM tasks
                        WHERE incoming_doc_id = ?
                          AND workflow_stage != 'da_xong'
                          AND status != 'hoan_thanh'
                        """,
                        (int(inc_id),),
                    ).fetchone()["c"]
                )
                if open_cnt == 0:
                    conn.execute(
                        """
                        UPDATE incoming_documents
                        SET status = 'da_xu_ly', updated_at = ?
                        WHERE id = ? AND status != 'thu_hoi'
                        """,
                        (now, int(inc_id)),
                    )

        if next_stage in {"dang_xu_ly", "cho_duyet"}:
            conn.execute(
                """
                UPDATE citizen_feedbacks
                SET status = 'dang_xu_ly', updated_at = ?
                WHERE task_id = ? AND status = 'tiep_nhan'
                """,
                (now, task_id),
            )
        elif next_stage == "da_xong" or next_status == "hoan_thanh":
            conn.execute(
                """
                UPDATE citizen_feedbacks
                SET status = 'da_xu_ly', updated_at = ?
                WHERE task_id = ? AND status != 'da_xu_ly'
                """,
                (now, task_id),
            )
        if req.workflow_stage == "cho_duyet":
            task_agency = str(t.get("agency_id") or "UBND").upper()
            task_dept = str(t.get("department_id") or "").upper()
            approvers = [
                str(r["email"]).lower()
                for r in conn.execute(
                    """
                    SELECT email FROM users_rbac
                    WHERE active = 1
                      AND (
                        (upper(agency_id) = ? AND rbac_role = 'agency_leader')
                        OR (upper(agency_id) = ? AND upper(department_id) = ? AND rbac_role = 'dept_head')
                      )
                    ORDER BY id ASC
                    """,
                    (task_agency, task_agency, task_dept),
                ).fetchall()
            ]
            if not approvers:
                approvers = [
                    str(r["email"]).lower()
                    for r in conn.execute(
                        """
                        SELECT email FROM users_rbac
                        WHERE active = 1 AND (role = 'owner' OR rbac_role IN ('super_admin', 'ward_admin'))
                        ORDER BY id ASC LIMIT 2
                        """
                    ).fetchall()
                ]
            for rcpt in dict.fromkeys(approvers):
                if rcpt == actor.email.lower() and len(approvers) > 1:
                    continue
                conn.execute(
                    """
                    INSERT INTO notifications(recipient_email, agency_id, title, body, link_href, category, is_read, created_at)
                    VALUES (?, ?, ?, ?, '/van-ban/cong-viec?tab=cho_duyet', 'phe_duyet', 0, ?)
                    """,
                    (
                        rcpt,
                        task_agency,
                        f"Trình duyệt kết quả nhiệm vụ #{task_id}",
                        t["title"],
                        now,
                    ),
                )
        conn.commit()
        updated = _serialize_task_v2(
            dict(conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()),
            _load_pending_extensions_map(conn, [task_id]).get(task_id, []),
        )
    return {"task": updated}


def _require_task_approver(actor: ActorContext, action_label: str) -> None:
    if actor.role != "owner" and actor.rbac_role not in {
        "super_admin",
        "ward_admin",
        "agency_leader",
        "dept_head",
    }:
        raise HTTPException(
            status_code=403,
            detail=f"Chỉ Lãnh đạo cơ quan, Trưởng phòng hoặc Quản trị viên mới được phép {action_label}.",
        )


def _notify_task_approvers(
    conn: Any,
    *,
    task: dict[str, Any],
    actor_email: str,
    title: str,
    body: str,
    link_href: str,
    category: str,
    now: str,
) -> None:
    task_agency = str(task.get("agency_id") or "UBND").upper()
    task_dept = str(task.get("department_id") or "").upper()
    recipients: list[str] = []
    delegated_by = str(task.get("delegated_by") or "").strip().lower()
    if delegated_by:
        recipients.append(delegated_by)
    for r in conn.execute(
        """
        SELECT email FROM users_rbac
        WHERE active = 1
          AND (
            (upper(agency_id) = ? AND rbac_role = 'agency_leader')
            OR (upper(agency_id) = ? AND upper(department_id) = ? AND rbac_role = 'dept_head')
          )
        ORDER BY id ASC
        """,
        (task_agency, task_agency, task_dept),
    ).fetchall():
        recipients.append(str(r["email"]).lower())
    for rcpt in dict.fromkeys(recipients):
        if rcpt == actor_email.lower() and len(recipients) > 1:
            continue
        conn.execute(
            """
            INSERT INTO notifications(recipient_email, agency_id, title, body, link_href, category, is_read, created_at)
            VALUES (?, ?, ?, ?, ?, ?, 0, ?)
            """,
            (rcpt, task_agency, title, body, link_href, category, now),
        )


@router.post("/cong-viec/{task_id}/delegate")
def delegate_task_v2(
    task_id: int,
    req: TaskDelegateRequest,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    _require_task_approver(actor, "giao tiếp công việc trong phòng")
    now = utc_now_iso()
    lead_email = req.lead_email.strip().lower()
    clean_coords = list(
        dict.fromkeys(
            e.strip().lower()
            for e in (req.coordinator_emails or [])
            if e.strip() and e.strip().lower() != lead_email
        )
    )
    internal_due = req.internal_due_date.strip()[:10]

    with get_conn(actor.db_path) as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhiệm vụ.")
        t = dict(row)
        assert_agency_and_security_access(
            actor,
            resource_agency_id=str(t.get("agency_id") or "UBND"),
            security_level="thuong",
            assigned_emails=_extract_task_participants(t),
            assigned_department_id=str(t.get("department_id") or "ALL"),
        )
        parent_due = str(t.get("due_date") or "").strip()[:10]
        if internal_due:
            internal_due_dt = _parse_iso_date_or_400(internal_due, "Hạn nội bộ")
            if parent_due:
                try:
                    parent_due_dt = date.fromisoformat(parent_due)
                except ValueError:
                    parent_due_dt = None
                if parent_due_dt is not None and internal_due_dt > parent_due_dt:
                    raise HTTPException(
                        status_code=400,
                        detail="Hạn nội bộ không được muộn hơn hạn được giao.",
                    )

        next_stage = (
            "moi_giao"
            if str(t.get("workflow_stage") or "") in {"moi_giao", "tra_lai", ""}
            else str(t.get("workflow_stage"))
        )
        conn.execute(
            """
            UPDATE tasks
            SET assignee = ?, coordinators_json = ?, internal_due_date = ?,
                delegated_by = ?, delegation_note = ?, workflow_stage = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                lead_email,
                json.dumps(clean_coords, ensure_ascii=False),
                internal_due,
                actor.email.lower(),
                req.note.strip(),
                next_stage,
                now,
                task_id,
            ),
        )
        if t.get("incoming_doc_id") is not None:
            _record_doc_history(
                conn,
                doc_kind="den",
                doc_id=int(t["incoming_doc_id"]),
                actor=actor,
                action="DELEGATE_TASK",
                detail=f"Giao tiếp nhiệm vụ #{task_id} cho {lead_email}" + (f" (hạn nội bộ {internal_due})" if internal_due else ""),
                now=now,
            )
        task_agency = str(t.get("agency_id") or actor.agency_id or "UBND").upper()
        for rcpt in dict.fromkeys([lead_email, *clean_coords]):
            conn.execute(
                """
                INSERT INTO notifications(recipient_email, agency_id, title, body, link_href, category, is_read, created_at)
                VALUES (?, ?, ?, ?, '/van-ban/cong-viec?tab=can_lam', 'cong_viec', 0, ?)
                """,
                (
                    rcpt,
                    task_agency,
                    f"Giao tiếp công việc #{task_id}" + (f" (hạn nội bộ {internal_due})" if internal_due else ""),
                    f"{t['title']}" + (f" — {req.note.strip()}" if req.note.strip() else ""),
                    now,
                ),
            )
        conn.commit()
        updated = _serialize_task_v2(
            dict(conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()),
            _load_pending_extensions_map(conn, [task_id]).get(task_id, []),
        )
    log_audit(
        actor.email,
        actor.department_id,
        "CONG_VIEC",
        "DELEGATE_TASK",
        f"Giao tiếp nhiệm vụ #{task_id} cho {lead_email} (phối hợp: {len(clean_coords)}, hạn nội bộ: {internal_due or 'không'})",
        actor.db_path,
    )
    return {"task": updated}


@router.post("/cong-viec/{task_id}/extensions", status_code=201)
def create_task_extension_request(
    task_id: int,
    req: TaskExtensionCreateRequest,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    now = utc_now_iso()
    new_due = req.new_due_date.strip()[:10]
    new_due_dt = _parse_iso_date_or_400(new_due, "Hạn đề nghị mới")
    with get_conn(actor.db_path) as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhiệm vụ.")
        t = dict(row)
        participants = _extract_task_participants(t)
        assert_agency_and_security_access(
            actor,
            resource_agency_id=str(t.get("agency_id") or "UBND"),
            security_level="thuong",
            assigned_emails=participants,
            assigned_department_id=str(t.get("department_id") or "ALL"),
        )
        is_manager = actor.role == "owner" or actor.rbac_role in {
            "super_admin",
            "ward_admin",
            "agency_leader",
            "dept_head",
        }
        if not is_manager and actor.email.lower() not in set(participants):
            raise HTTPException(
                status_code=403,
                detail="Chỉ cán bộ được phân công thực hiện hoặc lãnh đạo phụ trách mới được gửi đề nghị gia hạn.",
            )
        if str(t.get("workflow_stage") or "") == "da_xong" or str(t.get("status") or "") == "hoan_thanh":
            raise HTTPException(
                status_code=409,
                detail="Không thể xin gia hạn đối với nhiệm vụ đã hoàn thành.",
            )
        old_due = str(t.get("due_date") or "").strip()[:10]
        if old_due:
            try:
                old_due_dt = date.fromisoformat(old_due)
            except ValueError:
                old_due_dt = None
            if old_due_dt is not None and new_due_dt <= old_due_dt:
                raise HTTPException(
                    status_code=400,
                    detail="Hạn gia hạn mới phải muộn hơn hạn xử lý hiện tại.",
                )
        cur = conn.execute(
            """
            INSERT INTO task_extension_requests(
                task_id, requester_email, old_due_date, new_due_date, reason, status, created_at
            ) VALUES (?, ?, ?, ?, ?, 'cho_duyet', ?)
            """,
            (task_id, actor.email.lower(), old_due, new_due, req.reason.strip(), now),
        )
        ext_id = int(cur.lastrowid)
        _notify_task_approvers(
            conn,
            task=t,
            actor_email=actor.email,
            title=f"Đề nghị gia hạn nhiệm vụ #{task_id} đến {new_due}",
            body=f"{t['title']} — Lý do: {req.reason.strip()}",
            link_href="/van-ban/cong-viec?tab=tat_ca",
            category="gia_han",
            now=now,
        )
        conn.commit()
        ext_row = dict(
            conn.execute("SELECT * FROM task_extension_requests WHERE id = ?", (ext_id,)).fetchone()
        )
        updated_task = _serialize_task_v2(
            dict(conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()),
            _load_pending_extensions_map(conn, [task_id]).get(task_id, []),
        )
    log_audit(
        actor.email,
        actor.department_id,
        "CONG_VIEC",
        "REQUEST_EXTENSION",
        f"Xin gia hạn nhiệm vụ #{task_id} từ {old_due} sang {new_due}",
        actor.db_path,
    )
    return {"extension": ext_row, "task": updated_task}


@router.patch("/cong-viec/{task_id}/extensions/{ext_id}")
def decide_task_extension_request(
    task_id: int,
    ext_id: int,
    req: TaskExtensionDecisionRequest,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    _require_task_approver(actor, "duyệt yêu cầu gia hạn công việc")
    now = utc_now_iso()
    with get_conn(actor.db_path) as conn:
        t_row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if not t_row:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhiệm vụ.")
        t = dict(t_row)
        assert_agency_and_security_access(
            actor,
            resource_agency_id=str(t.get("agency_id") or "UBND"),
            security_level="thuong",
            assigned_emails=_extract_task_participants(t),
            assigned_department_id=str(t.get("department_id") or "ALL"),
        )
        ext_row = conn.execute(
            "SELECT * FROM task_extension_requests WHERE id = ? AND task_id = ?",
            (ext_id, task_id),
        ).fetchone()
        if not ext_row:
            raise HTTPException(status_code=404, detail="Không tìm thấy đề nghị gia hạn.")
        ext = dict(ext_row)
        if str(ext.get("status") or "") != "cho_duyet":
            raise HTTPException(
                status_code=409,
                detail="Đề nghị gia hạn này đã được xử lý trước đó.",
            )
        next_status = "da_duyet" if req.approved else "tu_choi"
        changed = conn.execute(
            """
            UPDATE task_extension_requests
            SET status = ?, reviewer_email = ?, review_note = ?, decided_at = ?
            WHERE id = ? AND status = 'cho_duyet'
              AND EXISTS (SELECT 1 FROM tasks WHERE id = ?
                  AND workflow_stage != 'da_xong' AND status != 'hoan_thanh')
            """,
            (next_status, actor.email.lower(), req.review_note.strip(), now, ext_id, task_id),
        ).rowcount
        if changed != 1:
            raise HTTPException(status_code=409, detail="Đề nghị hoặc nhiệm vụ đã được xử lý.")
        if req.approved:
            conn.execute(
                "UPDATE tasks SET due_date = ?, updated_at = ? WHERE id = ?",
                (str(ext["new_due_date"]), now, task_id),
            )
        task_agency = str(t.get("agency_id") or actor.agency_id or "UBND").upper()
        conn.execute(
            """
            INSERT INTO notifications(recipient_email, agency_id, title, body, link_href, category, is_read, created_at)
            VALUES (?, ?, ?, ?, '/van-ban/cong-viec?tab=can_lam', 'gia_han', 0, ?)
            """,
            (
                str(ext["requester_email"]).lower(),
                task_agency,
                f"{'Đã duyệt' if req.approved else 'Từ chối'} gia hạn nhiệm vụ #{task_id}",
                f"{t['title']} ({ext['new_due_date']})"
                + (f" — {req.review_note.strip()}" if req.review_note.strip() else ""),
                now,
            ),
        )
        conn.commit()
        updated_ext = dict(
            conn.execute("SELECT * FROM task_extension_requests WHERE id = ?", (ext_id,)).fetchone()
        )
        updated_task = _serialize_task_v2(
            dict(conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()),
            _load_pending_extensions_map(conn, [task_id]).get(task_id, []),
        )
    log_audit(
        actor.email,
        actor.department_id,
        "CONG_VIEC",
        "DECIDE_EXTENSION",
        f"{'Duyệt' if req.approved else 'Từ chối'} gia hạn #{ext_id} cho nhiệm vụ #{task_id}",
        actor.db_path,
    )
    return {"extension": updated_ext, "task": updated_task}


@router.post("/cong-viec/{task_id}/return")
def return_task_v2(
    task_id: int,
    req: TaskReturnRequest,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    now = utc_now_iso()
    with get_conn(actor.db_path) as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhiệm vụ.")
        t = dict(row)
        participants = _extract_task_participants(t)
        assert_agency_and_security_access(
            actor,
            resource_agency_id=str(t.get("agency_id") or "UBND"),
            security_level="thuong",
            assigned_emails=participants,
            assigned_department_id=str(t.get("department_id") or "ALL"),
        )
        is_manager = actor.role == "owner" or actor.rbac_role in {
            "super_admin",
            "ward_admin",
            "agency_leader",
            "dept_head",
        }
        if not is_manager and actor.email.lower() not in set(participants):
            raise HTTPException(
                status_code=403,
                detail="Chỉ cán bộ được phân công thực hiện hoặc lãnh đạo phụ trách mới được trả lại nhiệm vụ.",
            )
        if str(t.get("workflow_stage") or "") == "da_xong" or str(t.get("status") or "") == "hoan_thanh":
            raise HTTPException(
                status_code=409,
                detail="Không thể trả lại nhiệm vụ đã hoàn thành.",
            )
        conn.execute(
            """
            UPDATE tasks
            SET workflow_stage = 'tra_lai', status = 'cho_xu_ly', return_reason = ?, updated_at = ?
            WHERE id = ?
            """,
            (req.reason.strip(), now, task_id),
        )
        if t.get("incoming_doc_id") is not None:
            _record_doc_history(
                conn,
                doc_kind="den",
                doc_id=int(t["incoming_doc_id"]),
                actor=actor,
                action="RETURN_TASK",
                detail=f"Trả lại nhiệm vụ #{task_id}: {req.reason.strip()}",
                now=now,
            )
        _notify_task_approvers(
            conn,
            task=t,
            actor_email=actor.email,
            title=f"Cán bộ trả lại nhiệm vụ #{task_id}",
            body=f"{t['title']} — Lý do: {req.reason.strip()}",
            link_href="/van-ban/cong-viec?tab=tat_ca",
            category="cong_viec",
            now=now,
        )
        conn.commit()
        updated = _serialize_task_v2(
            dict(conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()),
            _load_pending_extensions_map(conn, [task_id]).get(task_id, []),
        )
    log_audit(
        actor.email,
        actor.department_id,
        "CONG_VIEC",
        "RETURN_TASK",
        f"Trả lại nhiệm vụ #{task_id}: {req.reason.strip()[:160]}",
        actor.db_path,
    )
    return {"task": updated}


@router.post("/cong-viec/{task_id}/redo")
def redo_task_v2(
    task_id: int,
    req: TaskRedoRequest,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    _require_task_approver(actor, "yêu cầu làm lại kết quả công việc")
    now = utc_now_iso()
    with get_conn(actor.db_path) as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhiệm vụ.")
        t = dict(row)
        assert_agency_and_security_access(
            actor,
            resource_agency_id=str(t.get("agency_id") or "UBND"),
            security_level="thuong",
            assigned_emails=_extract_task_participants(t),
            assigned_department_id=str(t.get("department_id") or "ALL"),
        )
        if str(t.get("workflow_stage") or "") not in {"cho_duyet", "da_xong"}:
            raise HTTPException(
                status_code=400,
                detail="Chỉ có thể yêu cầu làm lại đối với nhiệm vụ đang chờ duyệt hoặc đã hoàn thành.",
            )
        next_reopen = int(t.get("reopen_count") or 0) + 1
        next_prog = min(int(t.get("progress") or 50), 70)
        conn.execute(
            """
            UPDATE tasks
            SET workflow_stage = 'dang_xu_ly', status = 'dang_thuc_hien',
                progress = ?, reopen_count = ?, redo_note = ?, updated_at = ?
            WHERE id = ?
            """,
            (next_prog, next_reopen, req.points_to_fix.strip(), now, task_id),
        )
        conn.execute(
            "UPDATE citizen_feedbacks SET status = 'dang_xu_ly', updated_at = ? WHERE task_id = ? AND status = 'da_xu_ly'",
            (now, task_id),
        )
        if t.get("incoming_doc_id") is not None:
            conn.execute(
                "UPDATE incoming_documents SET status = 'dang_xu_ly', updated_at = ? WHERE id = ? AND status = 'da_xu_ly'",
                (now, t["incoming_doc_id"]),
            )
            _record_doc_history(
                conn,
                doc_kind="den",
                doc_id=int(t["incoming_doc_id"]),
                actor=actor,
                action="REDO_TASK",
                detail=f"Yêu cầu làm lại nhiệm vụ #{task_id} (lần {next_reopen}): {req.points_to_fix.strip()}",
                now=now,
            )
        task_agency = str(t.get("agency_id") or actor.agency_id or "UBND").upper()
        for rcpt in _extract_assigned_tokens(str(t.get("assignee") or "")):
            conn.execute(
                """
                INSERT INTO notifications(recipient_email, agency_id, title, body, link_href, category, is_read, created_at)
                VALUES (?, ?, ?, ?, '/van-ban/cong-viec?tab=can_lam', 'cong_viec', 0, ?)
                """,
                (
                    rcpt,
                    task_agency,
                    f"Yêu cầu làm lại nhiệm vụ #{task_id} (lần {next_reopen})",
                    f"{t['title']} — Điểm cần sửa: {req.points_to_fix.strip()}",
                    now,
                ),
            )
        conn.commit()
        updated = _serialize_task_v2(
            dict(conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()),
            _load_pending_extensions_map(conn, [task_id]).get(task_id, []),
        )
    log_audit(
        actor.email,
        actor.department_id,
        "CONG_VIEC",
        "REDO_TASK",
        f"Yêu cầu làm lại nhiệm vụ #{task_id} (lần {next_reopen}): {req.points_to_fix.strip()[:160]}",
        actor.db_path,
    )
    return {"task": updated}
