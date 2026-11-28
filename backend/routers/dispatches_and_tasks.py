from __future__ import annotations

import json
import re
from datetime import date, timedelta
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile

from backend.auth import ActorContext, assert_agency_and_security_access, get_actor
from backend.db import get_conn, log_audit, utc_now_iso
from backend.schemas import (
    IncomingDocAssignRequest,
    IncomingDocCreateRequest,
    IncomingDocPatchRequest,
    OutgoingDocCreateRequest,
    OutgoingDocPatchRequest,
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
from backend.services.nd30_engine import resolve_doc_symbol_and_kind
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
    tokens = [
        p.strip().lower()
        for p in re.split(r"[,;|\s]+", f"{raw_assigned} {extra_creator}")
        if "@" in p
    ]
    return tokens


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
        conn.commit()
        saved = _serialize_incoming(
            conn.execute("SELECT * FROM incoming_documents WHERE id = ?", (doc_id,)).fetchone()
        )
    log_audit(actor.email, actor.department_id, "VB_DEN", "CREATE_INCOMING", f"Tiếp nhận VB đến {req.doc_number}", actor.db_path)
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
        linked_tasks = [
            dict(t)
            for t in conn.execute(
                "SELECT * FROM tasks WHERE incoming_doc_id = ? ORDER BY id DESC",
                (doc_id,),
            ).fetchall()
        ]
    return {"document": doc, "linked_tasks": linked_tasks}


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
            "SELECT full_name, department_id FROM users_rbac WHERE lower(email) = ?",
            (assignee_email,),
        ).fetchone()
        assignee_display = (
            f"{u_row['full_name']} ({assignee_email})" if u_row else assignee_email
        )
        target_dept = (
            req.department_id.strip().upper()
            or (str(u_row["department_id"]).upper() if u_row else "VP")
        )
        use_due = req.due_date.strip() or str(doc.get("due_date") or "") or (date.today() + timedelta(days=5)).isoformat()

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
    norm_key = _normalize_issue_number_key(issue_number)
    if not norm_key:
        return
    rows = conn.execute(
        """
        SELECT id, issue_number FROM outgoing_documents
        WHERE id != ?
          AND upper(agency_id) = ?
          AND substr(created_at, 1, 4) = ?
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
    year = date.today().year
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
              AND substr(created_at, 1, 4) = ?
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
        if clean_issue:
            _assert_unique_outgoing_issue_number(
                conn,
                agency_id=actor.agency_id.upper(),
                issue_number=clean_issue,
                year_str=now[:4],
                exclude_id=0,
            )
        cur = conn.execute(
            """
            INSERT INTO outgoing_documents(
                issue_number, doc_type, title, recipient, urgency, security_level,
                signer, status, content, agency_id, department_id, incoming_doc_id, task_id,
                created_by, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
            ),
        )
        doc_id = int(cur.lastrowid)
        if req.status == "hoan_thanh" and req.incoming_doc_id:
            conn.execute(
                """
                UPDATE incoming_documents
                SET status = 'da_xu_ly', updated_at = ?
                WHERE id = ? AND status != 'thu_hoi'
                """,
                (now, int(req.incoming_doc_id)),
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
        year_str = str(doc.get("created_at") or now)[:4] or str(date.today().year)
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

        conn.execute(
            """
            UPDATE outgoing_documents
            SET issue_number = ?, title = ?, recipient = ?, urgency = ?, security_level = ?,
                signer = ?, status = ?, content = ?, updated_at = ?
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
        conn.commit()
        updated = dict(conn.execute("SELECT * FROM outgoing_documents WHERE id = ?", (doc_id,)).fetchone())
    log_audit(actor.email, actor.department_id, "VB_DI", "PATCH_OUTGOING", f"Cập nhật VB đi #{doc_id}", actor.db_path)
    return {"document": updated}


def _serialize_task_v2(row: dict[str, Any]) -> dict[str, Any]:
    d = dict(row)
    d["needs_reply_doc"] = bool(d.get("needs_reply_doc", 0))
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
        item = _serialize_task_v2(raw_r)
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
    now = utc_now_iso()
    with get_conn(actor.db_path) as conn:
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
            assigned_emails=_extract_assigned_tokens(str(t.get("assignee") or "")),
        )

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
        elif req.status == "hoan_thanh" and actor.role != "owner" and actor.rbac_role not in {
            "super_admin",
            "ward_admin",
            "agency_leader",
            "dept_head",
        }:
            raise HTTPException(
                status_code=403,
                detail="Chỉ Lãnh đạo cơ quan, Trưởng phòng hoặc Quản trị viên mới được phê duyệt hoàn thành nhiệm vụ.",
            )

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
            dict(conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone())
        )
    return {"task": updated}
