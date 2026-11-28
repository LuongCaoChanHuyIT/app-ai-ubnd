from __future__ import annotations

import json
import re
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile

from backend.auth import (
    ActorContext,
    assert_agency_and_security_access,
    get_actor,
    require_doc_approver_actor,
)
from backend.db import (
    can_access_private_docs,
    get_conn,
    log_audit,
    serialize_official_doc,
    utc_now_iso,
)
from backend.schemas import (
    DocValidityPatchRequest,
    KbFolderCreateRequest,
    NotebookAskRequest,
    NotebookCreateRequest,
    NotebookPatchRequest,
)
from backend.services.doc_parser import (
    FileTooLargeError,
    UnsupportedFileError,
    parse_document_full,
    read_upload_bounded,
)
from backend.services.legal_kb import fold_vietnamese, search_official_docs_smart
from backend.services.llm_gateway import generate_llm_text

router = APIRouter(prefix="/api", tags=["notebooks-and-kb"])

MAX_SOURCES_PER_NOTEBOOK = 50
_NB_STOPWORDS = {
    "la",
    "gi",
    "nao",
    "bao",
    "nhieu",
    "theo",
    "trong",
    "tai",
    "cua",
    "va",
    "cho",
    "khi",
    "cac",
    "mot",
    "nhung",
    "duoc",
    "quy",
    "dinh",
    "ubnd",
    "phuong",
    "xa",
    "ngay",
    "may",
}


def _load_accessible_notebook(conn: Any, actor: ActorContext, nb_id: int) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM ai_notebooks WHERE id = ?", (nb_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Không tìm thấy sổ tay AI.")
    nb = dict(row)
    assert_agency_and_security_access(
        actor,
        resource_agency_id=str(nb["agency_id"]),
        security_level="thuong",
        assigned_emails=[str(nb["owner_email"])],
    )
    is_admin = actor.role == "owner" or actor.rbac_role in {"super_admin", "ward_admin"}
    is_owner = str(nb["owner_email"]).lower() == actor.email.lower()
    if not is_owner and not bool(nb["is_shared"]) and not is_admin:
        raise HTTPException(status_code=403, detail="Sổ tay này đang để chế độ riêng tư.")
    nb["is_shared"] = bool(nb["is_shared"])
    return nb


def _serialize_nb_source(row: dict[str, Any]) -> dict[str, Any]:
    sid = int(row["id"])
    try:
        profile = json.loads(str(row.get("doc_profile_json") or "{}"))
    except Exception:
        profile = {}
    try:
        toc = json.loads(str(row.get("toc_segments_json") or "[]"))
    except Exception:
        toc = []
    try:
        warnings = json.loads(str(row.get("warnings_json") or "[]"))
    except Exception:
        warnings = []
    return {
        "id": sid,
        "source_code": f"nguồn#{sid}",
        "file_code": f"nguồn#{sid}",
        "filename": row["filename"],
        "mime_type": row.get("mime_type", "text/plain"),
        "size_bytes": int(row.get("size_bytes") or 0),
        "table_count": int(row.get("table_count") or 0),
        "segment_count": len(toc),
        "active": bool(row.get("active", 1)),
        "doc_profile": profile,
        "toc_segments": toc,
        "warnings": warnings,
        "extracted_text": row.get("extracted_text", ""),
        "created_at": row.get("created_at", ""),
    }


@router.get("/ai/notebooks")
def list_notebooks(actor: ActorContext = Depends(get_actor)) -> dict[str, Any]:
    is_admin = actor.role == "owner" or actor.rbac_role in {"super_admin", "ward_admin"}
    with get_conn(actor.db_path) as conn:
        if is_admin:
            rows = conn.execute("SELECT * FROM ai_notebooks ORDER BY updated_at DESC, id DESC").fetchall()
        else:
            rows = conn.execute(
                """
                SELECT * FROM ai_notebooks
                WHERE upper(agency_id) = ?
                  AND (lower(owner_email) = ? OR is_shared = 1)
                ORDER BY updated_at DESC, id DESC
                """,
                (actor.agency_id.upper(), actor.email.lower()),
            ).fetchall()

        out: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            src_stats = conn.execute(
                "SELECT COUNT(*) AS sc, COALESCE(SUM(table_count), 0) AS tc FROM notebook_sources WHERE notebook_id = ?",
                (d["id"],),
            ).fetchone()
            d["is_shared"] = bool(d["is_shared"])
            d["source_count"] = int(src_stats["sc"])
            d["table_count"] = int(src_stats["tc"])
            out.append(d)
    return {"notebooks": out}


@router.post("/ai/notebooks", status_code=201)
def create_notebook(
    req: NotebookCreateRequest,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    now = utc_now_iso()
    with get_conn(actor.db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO ai_notebooks(title, description, owner_email, agency_id, department_id, is_shared, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                req.title.strip(),
                req.description.strip(),
                actor.email.lower(),
                actor.agency_id.upper(),
                actor.department_id,
                1 if req.is_shared else 0,
                now,
                now,
            ),
        )
        conn.commit()
        nb = dict(conn.execute("SELECT * FROM ai_notebooks WHERE id = ?", (cur.lastrowid,)).fetchone())
    nb["is_shared"] = bool(nb["is_shared"])
    nb["source_count"] = 0
    nb["table_count"] = 0
    return {"notebook": nb}


@router.get("/ai/notebooks/{nb_id}")
def get_notebook_detail(
    nb_id: int,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    with get_conn(actor.db_path) as conn:
        nb = _load_accessible_notebook(conn, actor, nb_id)
        sources = [
            _serialize_nb_source(dict(r))
            for r in conn.execute(
                "SELECT * FROM notebook_sources WHERE notebook_id = ? ORDER BY id ASC",
                (nb_id,),
            ).fetchall()
        ]
        for s in sources:
            s.pop("extracted_text", None)
        msgs = []
        for mr in conn.execute(
            "SELECT * FROM notebook_messages WHERE notebook_id = ? ORDER BY id ASC",
            (nb_id,),
        ).fetchall():
            md = dict(mr)
            try:
                md["citations"] = json.loads(str(md.pop("citations_json", "[]")))
            except Exception:
                md["citations"] = []
            try:
                md["tool_steps"] = json.loads(str(md.pop("tool_steps_json", "[]")))
            except Exception:
                md["tool_steps"] = []
            msgs.append(md)
    return {"notebook": nb, "sources": sources, "messages": msgs}


@router.patch("/ai/notebooks/{nb_id}")
def patch_notebook(
    nb_id: int,
    req: NotebookPatchRequest,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    now = utc_now_iso()
    with get_conn(actor.db_path) as conn:
        nb = _load_accessible_notebook(conn, actor, nb_id)
        is_owner = str(nb["owner_email"]).lower() == actor.email.lower()
        is_admin = actor.role == "owner" or actor.rbac_role in {"super_admin", "ward_admin"}
        if not is_owner and not is_admin:
            raise HTTPException(status_code=403, detail="Chỉ người tạo sổ tay mới được chỉnh sửa cài đặt.")
        conn.execute(
            """
            UPDATE ai_notebooks
            SET title = ?, description = ?, is_shared = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                req.title.strip() if req.title is not None else nb["title"],
                req.description.strip() if req.description is not None else nb["description"],
                (1 if req.is_shared else 0) if req.is_shared is not None else (1 if nb["is_shared"] else 0),
                now,
                nb_id,
            ),
        )
        conn.commit()
        updated = _load_accessible_notebook(conn, actor, nb_id)
    return {"notebook": updated}


@router.delete("/ai/notebooks/{nb_id}")
def delete_notebook(
    nb_id: int,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    with get_conn(actor.db_path) as conn:
        nb = _load_accessible_notebook(conn, actor, nb_id)
        is_owner = str(nb["owner_email"]).lower() == actor.email.lower()
        is_admin = actor.role == "owner" or actor.rbac_role in {"super_admin", "ward_admin"}
        if not is_owner and not is_admin:
            raise HTTPException(status_code=403, detail="Chỉ người tạo sổ tay hoặc Quản trị viên mới được xóa.")
        conn.execute("DELETE FROM ai_notebooks WHERE id = ?", (nb_id,))
        conn.commit()
    return {"deleted": True, "id": nb_id}


@router.post("/ai/notebooks/{nb_id}/sources", status_code=201)
async def add_notebook_source(
    nb_id: int,
    file: UploadFile | None = File(default=None),
    official_doc_id: int | None = Form(default=None),
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    now = utc_now_iso()
    with get_conn(actor.db_path) as conn:
        nb = _load_accessible_notebook(conn, actor, nb_id)
        is_owner = str(nb["owner_email"]).lower() == actor.email.lower()
        is_admin = actor.role == "owner" or actor.rbac_role in {"super_admin", "ward_admin"}
        if not is_owner and not is_admin:
            raise HTTPException(
                status_code=403,
                detail="Chỉ chủ sở hữu sổ tay hoặc Quản trị viên mới được thêm tài liệu nguồn.",
            )
        cnt = conn.execute(
            "SELECT COUNT(*) AS c FROM notebook_sources WHERE notebook_id = ?",
            (nb_id,),
        ).fetchone()["c"]
        if int(cnt) >= MAX_SOURCES_PER_NOTEBOOK:
            raise HTTPException(status_code=400, detail="Mỗi sổ tay tối đa 50 tài liệu nguồn.")

        if official_doc_id is not None:
            doc = conn.execute(
                "SELECT * FROM official_documents WHERE id = ?",
                (official_doc_id,),
            ).fetchone()
            if not doc:
                raise HTTPException(status_code=404, detail="Không tìm thấy văn bản trong kho.")
            assert_agency_and_security_access(
                actor,
                resource_agency_id=str(doc["agency_id"] or "UBND"),
                security_level=str(doc["security_level"] or "thuong"),
            )
            parsed = parse_document_full(
                f"{doc['doc_number'].replace('/', '_')}.txt",
                f"{doc['doc_number']} - {doc['title']}\n{doc['content']}".encode("utf-8"),
            )
            fname = f"{doc['doc_number']} · {doc['title'][:80]}"
            mime = "text/plain"
            sz = len(str(doc["content"]).encode("utf-8"))
        elif file is not None:
            fname = file.filename or "nguon_tai_lieu.txt"
            mime = file.content_type or "application/octet-stream"
            try:
                raw = await read_upload_bounded(file)
                sz = len(raw)
                parsed = parse_document_full(fname, raw)
            except UnsupportedFileError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            except FileTooLargeError as exc:
                raise HTTPException(status_code=413, detail=str(exc)) from exc
        else:
            raise HTTPException(status_code=400, detail="Cần tải tệp lên hoặc chọn văn bản từ kho.")

        conn.execute(
            """
            INSERT INTO notebook_sources(
                notebook_id, filename, mime_type, size_bytes, extracted_text,
                doc_profile_json, toc_segments_json, warnings_json, table_count, active, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
            """,
            (
                nb["id"],
                fname,
                mime,
                sz,
                parsed["extracted_text"],
                json.dumps(parsed["doc_profile"], ensure_ascii=False),
                json.dumps(parsed["toc_segments"], ensure_ascii=False),
                json.dumps(parsed["warnings"], ensure_ascii=False),
                len(parsed["tables"]),
                now,
            ),
        )
        conn.execute("UPDATE ai_notebooks SET updated_at = ? WHERE id = ?", (now, nb["id"]))
        conn.commit()
        sources = [
            _serialize_nb_source(dict(r))
            for r in conn.execute(
                "SELECT * FROM notebook_sources WHERE notebook_id = ? ORDER BY id ASC",
                (nb_id,),
            ).fetchall()
        ]
    for s in sources:
        s.pop("extracted_text", None)
    return {"sources": sources}


@router.delete("/ai/notebooks/{nb_id}/sources/{src_id}")
def remove_notebook_source(
    nb_id: int,
    src_id: int,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    with get_conn(actor.db_path) as conn:
        nb = _load_accessible_notebook(conn, actor, nb_id)
        is_owner = str(nb["owner_email"]).lower() == actor.email.lower()
        is_admin = actor.role == "owner" or actor.rbac_role in {"super_admin", "ward_admin"}
        if not is_owner and not is_admin:
            raise HTTPException(
                status_code=403,
                detail="Chỉ chủ sở hữu sổ tay hoặc Quản trị viên mới được xóa tài liệu nguồn.",
            )
        conn.execute(
            "DELETE FROM notebook_sources WHERE id = ? AND notebook_id = ?",
            (src_id, nb_id),
        )
        conn.commit()
    return {"removed": True, "id": src_id}


def _score_notebook_sources(question: str, sources: list[dict[str, Any]]) -> list[dict[str, Any]]:
    q_tokens = list(
        dict.fromkeys(
            t
            for t in re.findall(r"[a-z0-9]+", fold_vietnamese(question))
            if len(t) >= 3 and t not in _NB_STOPWORDS
        )
    )
    if not q_tokens:
        return sources

    min_hits = 2 if len(q_tokens) >= 3 else 1
    scored: list[tuple[int, dict[str, Any]]] = []
    for s in sources:
        hay_words = set(
            re.findall(r"[a-z0-9]+", fold_vietnamese(f"{s['filename']} {s['extracted_text']}"))
        )
        hits = sum(1 for tok in q_tokens if tok in hay_words)
        if hits >= min_hits:
            scored.append((hits, s))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [s for _, s in scored]


@router.post("/ai/notebooks/{nb_id}/ask")
def ask_notebook(
    nb_id: int,
    req: NotebookAskRequest,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    now = utc_now_iso()
    with get_conn(actor.db_path) as conn:
        nb = _load_accessible_notebook(conn, actor, nb_id)
        sources = [
            _serialize_nb_source(dict(r))
            for r in conn.execute(
                "SELECT * FROM notebook_sources WHERE notebook_id = ? AND active = 1 ORDER BY id ASC",
                (nb_id,),
            ).fetchall()
        ]

    if not sources:
        raise HTTPException(
            status_code=400,
            detail="Sổ tay chưa có tài liệu nguồn. Vui lòng thêm ít nhất 1 nguồn tài liệu trước khi hỏi đáp.",
        )

    action_titles = {
        "tom_tat": "Tóm tắt toàn bộ tài liệu nguồn trong sổ tay",
        "cau_hoi_thuong_gap": "Tổng hợp các câu hỏi thường gặp từ bộ hồ sơ",
        "dong_thoi_gian": "Trích xuất dòng thời gian các mốc sự kiện/hạn xử lý trong tài liệu",
        "viec_can_lam": "Danh mục việc cần làm rút trích từ tài liệu nguồn",
    }
    effective_q = (
        action_titles[req.quick_action]
        if req.quick_action
        else req.question.strip()
    )
    if not effective_q:
        raise HTTPException(status_code=400, detail="Nội dung câu hỏi không được để trống.")

    matched_sources = sources if req.quick_action else _score_notebook_sources(effective_q, sources)
    model_used = ""

    if not matched_sources:
        reply_text = (
            "Không tìm thấy thông tin này trong các tài liệu nguồn của sổ tay "
            f"**{nb['title']}**. Trợ lý Sổ tay AI chỉ trả lời dựa nghiêm ngặt trên tài liệu nguồn đã nạp để tránh suy diễn ngoài hồ sơ."
        )
        citations: list[dict[str, Any]] = []
    else:
        citations = [
            {"source_id": s["id"], "source_code": s["source_code"], "filename": s["filename"]}
            for s in matched_sources[:6]
        ]
        corpus = "\n\n".join(
            f"=== {s['filename']} ([doc:{s['source_code']}]) ===\n{str(s['extracted_text'])[:8000]}"
            for s in matched_sources[:6]
        )
        if req.air_gapped:
            bullets = [
                f"- **{s['filename']}** (`[doc:{s['source_code']}]`): {str(s['extracted_text']).strip()[:360]}"
                for s in matched_sources[:5]
            ]
            reply_text = (
                f"## {effective_q}\n\n"
                + "\n".join(bullets)
                + "\n\n*Chế độ Mật (Air-Gapped): Tổng hợp cục bộ 100%, không gửi dữ liệu ra mô hình đám mây.*"
            )
            model_used = "local-airgapped"
        else:
            llm_res = generate_llm_text(
                system_instruction=(
                    "Bạn là Trợ lý Sổ tay AI công vụ. CHỈ trả lời dựa hoàn toàn trên các tài liệu nguồn được cung cấp bên dưới. "
                    "Nếu tài liệu nguồn không đề cập, hãy nói rõ 'Không tìm thấy thông tin này trong các tài liệu nguồn của sổ tay'. "
                    "Luôn gắn mã trích dẫn `[doc:nguồn#ID]` ngay cuối mỗi ý."
                ),
                user_input=f"Yêu cầu: {effective_q}\n\nTài liệu nguồn trong sổ tay:\n{corpus}",
                temperature=0.1,
                db_path=actor.db_path,
            )
            if llm_res.text:
                reply_text = llm_res.text
                if "[doc:nguồn#" not in reply_text:
                    reply_text += "\n\nNguồn: " + " ".join(f"`[doc:{s['source_code']}]`" for s in matched_sources[:4])
                model_used = llm_res.model_used or ""
            else:
                bullets = [
                    f"- **{s['filename']}** (`[doc:{s['source_code']}]`): {str(s['extracted_text']).strip()[:360]}"
                    for s in matched_sources[:5]
                ]
                reply_text = (
                    f"## {effective_q}\n\n"
                    + "\n".join(bullets)
                    + "\n\n*Trích xuất trực tiếp từ kho nguồn đóng khung của sổ tay.*"
                )

    with get_conn(actor.db_path) as conn:
        conn.execute(
            """
            INSERT INTO notebook_messages(notebook_id, actor_email, role, content, citations_json, tool_steps_json, model_used, created_at)
            VALUES (?, ?, 'user', ?, '[]', '[]', '', ?)
            """,
            (nb_id, actor.email.lower(), effective_q, now),
        )
        cur = conn.execute(
            """
            INSERT INTO notebook_messages(notebook_id, actor_email, role, content, citations_json, tool_steps_json, model_used, created_at)
            VALUES (?, ?, 'assistant', ?, ?, '[]', ?, ?)
            """,
            (
                nb_id,
                actor.email.lower(),
                reply_text,
                json.dumps(citations, ensure_ascii=False),
                model_used,
                utc_now_iso(),
            ),
        )
        conn.commit()
        saved_reply = {
            "id": cur.lastrowid,
            "role": "assistant",
            "content": reply_text,
            "citations": citations,
            "model_used": model_used,
        }
    return {"reply": saved_reply}


@router.get("/kb/folders")
def list_kb_folders(actor: ActorContext = Depends(get_actor)) -> dict[str, Any]:
    is_admin = actor.role == "owner" or actor.rbac_role in {"super_admin", "ward_admin"}
    with get_conn(actor.db_path) as conn:
        if is_admin:
            rows = [dict(r) for r in conn.execute("SELECT * FROM kb_folders ORDER BY id ASC").fetchall()]
        else:
            rows = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM kb_folders WHERE upper(agency_id) = ? ORDER BY id ASC",
                    (actor.agency_id.upper(),),
                ).fetchall()
            ]
    return {"folders": rows}


@router.post("/kb/folders", status_code=201)
def create_kb_folder(
    req: KbFolderCreateRequest,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    if not actor.can_manage_docs and actor.rbac_role not in {
        "super_admin",
        "ward_admin",
        "agency_leader",
        "dept_head",
    }:
        raise HTTPException(status_code=403, detail="Không có quyền tạo thư mục kho dữ liệu.")
    now = utc_now_iso()
    with get_conn(actor.db_path) as conn:
        cur = conn.execute(
            "INSERT INTO kb_folders(parent_id, name, agency_id, department_id, created_at) VALUES (?, ?, ?, ?, ?)",
            (req.parent_id, req.name.strip(), actor.agency_id.upper(), actor.department_id, now),
        )
        conn.commit()
        folder = dict(conn.execute("SELECT * FROM kb_folders WHERE id = ?", (cur.lastrowid,)).fetchone())
    return {"folder": folder}


@router.get("/kb/documents")
def list_kb_documents(
    q: str = Query(default=""),
    folder_id: int | None = Query(default=None),
    tier: str | None = Query(default=None),
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    allow_priv = can_access_private_docs(actor.email, actor.department_id, actor.db_path)
    docs = search_official_docs_smart(
        query=q.strip(),
        department_id=actor.department_id,
        tier=tier,
        include_private=allow_priv,
        db_path=actor.db_path,
        agency_id=actor.agency_id,
        include_expired=True,
    )
    if folder_id is not None:
        docs = [d for d in docs if d.get("folder_id") == folder_id]
    return {"documents": docs}


@router.post("/kb/documents/upload", status_code=201)
async def upload_kb_document(
    file: UploadFile = File(...),
    doc_number: str = Form(default="VB-NOIBO"),
    title: str = Form(default=""),
    tier: str = Form(default="kho_rieng"),
    folder_id: int | None = Form(default=None),
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    if not actor.can_manage_docs and actor.rbac_role not in {
        "super_admin",
        "ward_admin",
        "agency_leader",
        "dept_head",
    }:
        raise HTTPException(status_code=403, detail="Tài khoản chưa được phân quyền nạp tài liệu vào Trung tâm dữ liệu.")

    fname = file.filename or "tai_lieu.txt"
    try:
        raw = await read_upload_bounded(file)
        parsed = parse_document_full(fname, raw)
    except UnsupportedFileError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileTooLargeError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc

    now = utc_now_iso()
    use_title = title.strip() or parsed["doc_profile"].get("summary", fname)[:200]
    use_tier = tier if tier in {"trung_uong", "dia_phuong", "kho_rieng"} else "kho_rieng"

    with get_conn(actor.db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO official_documents(
                doc_number, title, doc_type, tier, department_id, issuer, issued_date,
                status, summary, content, attachment_filename, attachment_mime, attachment_size,
                attachment_blob, agency_id, folder_id, validity_status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'con_hieu_luc', ?, ?, ?, ?, ?, ?, ?, ?, 'con_hieu_luc', ?)
            """,
            (
                doc_number.strip(),
                use_title,
                parsed["doc_profile"].get("doc_type", "Tài liệu nội bộ"),
                use_tier,
                actor.department_id,
                parsed["doc_profile"].get("issuer", actor.commune_name),
                now[:10],
                parsed["doc_profile"].get("summary", use_title)[:400],
                parsed["extracted_text"],
                fname,
                file.content_type or "application/octet-stream",
                len(raw),
                raw,
                actor.agency_id.upper(),
                folder_id,
                now,
            ),
        )
        doc_id = int(cur.lastrowid)

        for tb in parsed["tables"]:
            conn.execute(
                """
                INSERT INTO extracted_tables(
                    document_id, agency_id, department_id, source_title, sheet_name,
                    headers_json, rows_json, has_cumulative_warning, warning_detail, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    doc_id,
                    actor.agency_id.upper(),
                    actor.department_id,
                    f"{doc_number.strip()} · {use_title}",
                    str(tb.get("sheet_name") or "Sheet1"),
                    json.dumps(tb.get("headers") or [], ensure_ascii=False),
                    json.dumps((tb.get("rows") or [])[:100], ensure_ascii=False),
                    1 if tb.get("has_cumulative_warning") else 0,
                    str(tb.get("warning_detail") or ""),
                    now,
                ),
            )
        conn.commit()
        created = serialize_official_doc(
            conn.execute("SELECT * FROM official_documents WHERE id = ?", (doc_id,)).fetchone()
        )
    log_audit(actor.email, actor.department_id, "KB", "UPLOAD_KB_DOC", f"Nạp tài liệu {doc_number} ({fname})", actor.db_path)
    return {"document": created, "extracted_table_count": len(parsed["tables"])}


@router.get("/kb/tables")
def list_extracted_tables(actor: ActorContext = Depends(get_actor)) -> dict[str, Any]:
    is_admin = actor.role == "owner" or actor.rbac_role in {"super_admin", "ward_admin"}
    with get_conn(actor.db_path) as conn:
        if is_admin:
            rows = conn.execute("SELECT * FROM extracted_tables ORDER BY id DESC").fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM extracted_tables WHERE upper(agency_id) = ? ORDER BY id DESC",
                (actor.agency_id.upper(),),
            ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d["has_cumulative_warning"] = bool(d["has_cumulative_warning"])
            try:
                d["headers"] = json.loads(str(d.pop("headers_json", "[]")))
            except Exception:
                d["headers"] = []
            try:
                d["rows"] = json.loads(str(d.pop("rows_json", "[]")))
            except Exception:
                d["rows"] = []
            out.append(d)
    return {"tables": out}


def _can_actor_see_doc_in_review_queue(actor: ActorContext, row: Any) -> bool:
    is_admin = actor.role == "owner" or actor.rbac_role in {"super_admin", "ward_admin"}
    if is_admin:
        return True
    doc_agency = str(row["agency_id"] or "UBND").upper()
    if doc_agency != actor.agency_id.upper():
        return False
    sec = str(row["security_level"] or "thuong").lower()
    if sec in {"mat", "toi_mat"} and actor.rbac_role not in {"agency_leader", "clerk"}:
        return False
    if str(row["tier"] or "") == "kho_rieng":
        if actor.rbac_role == "agency_leader":
            return True
        return bool(actor.private_repo_access) and str(row["department_id"] or "").upper() == actor.department_id.upper()
    return True


def _can_actor_see_update_request(
    actor: ActorContext, req_row: dict[str, Any], dept_agency_map: dict[str, str]
) -> bool:
    is_admin = actor.role == "owner" or actor.rbac_role in {"super_admin", "ward_admin"}
    if is_admin:
        return True
    req_dept = str(req_row.get("department_id") or "VP").upper()
    stored_ag = str(req_row.get("agency_id") or "").strip().upper()
    req_agency = (
        stored_ag
        if stored_ag and stored_ag != "UBND"
        else dept_agency_map.get(req_dept, "DU" if req_dept.startswith("DU") else (stored_ag or "UBND"))
    )
    if req_agency != actor.agency_id.upper():
        return False
    if actor.rbac_role in {"agency_leader", "clerk"} or actor.can_approve_doc_requests:
        if str(req_row.get("tier") or "") == "kho_rieng" and actor.rbac_role != "agency_leader":
            return req_dept == actor.department_id.upper()
        return True
    return (
        req_dept == actor.department_id.upper()
        or str(req_row.get("requested_by") or "").strip().lower() == actor.email.lower()
    )


@router.get("/kb/review-queue")
def get_kb_review_queue(
    tab: str = Query(default="cho_duyet"),
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    with get_conn(actor.db_path) as conn:
        dept_agency_map = {
            str(r["id"]).upper(): str(r["agency_id"] or "UBND").upper()
            for r in conn.execute("SELECT id, agency_id FROM departments").fetchall()
        }
        all_cho = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM doc_update_requests WHERE status = 'cho_duyet' ORDER BY id DESC"
            ).fetchall()
        ]
        vis_cho = [r for r in all_cho if _can_actor_see_update_request(actor, r, dept_agency_map)]

        all_da = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM doc_update_requests WHERE status != 'cho_duyet' ORDER BY id DESC"
            ).fetchall()
        ]
        vis_da = [r for r in all_da if _can_actor_see_update_request(actor, r, dept_agency_map)]

        all_hl_rows = conn.execute(
            """
            SELECT * FROM official_documents
            WHERE validity_status IN ('sap_het_hieu_luc', 'het_hieu_luc')
            ORDER BY id DESC
            """
        ).fetchall()
        vis_hl = [
            serialize_official_doc(r)
            for r in all_hl_rows
            if _can_actor_see_doc_in_review_queue(actor, r)
        ]

    if tab == "hieu_luc":
        items: list[dict[str, Any]] = vis_hl
    elif tab == "da_xu_ly":
        items = vis_da
    else:
        items = vis_cho

    return {
        "tab": tab,
        "counts": {
            "cho_duyet": len(vis_cho),
            "hieu_luc": len(vis_hl),
            "da_xu_ly": len(vis_da),
        },
        "items": items,
    }


@router.patch("/kb/documents/{doc_id}/validity")
def patch_document_validity(
    doc_id: int,
    req: DocValidityPatchRequest,
    actor: ActorContext = Depends(require_doc_approver_actor),
) -> dict[str, Any]:
    with get_conn(actor.db_path) as conn:
        row = conn.execute("SELECT * FROM official_documents WHERE id = ?", (doc_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Không tìm thấy văn bản.")
        assert_agency_and_security_access(
            actor,
            resource_agency_id=str(row["agency_id"] or "UBND"),
            security_level=str(row["security_level"] or "thuong"),
            assigned_department_id=(
                str(row["department_id"] or "ALL")
                if str(row["tier"] or "") == "kho_rieng"
                else None
            ),
        )
        conn.execute(
            """
            UPDATE official_documents
            SET validity_status = ?, status = ?, superseded_by = ?, expiry_date = ?
            WHERE id = ?
            """,
            (
                req.validity_status,
                req.validity_status,
                req.superseded_by.strip(),
                req.expiry_date.strip(),
                doc_id,
            ),
        )
        conn.commit()
        updated = serialize_official_doc(
            conn.execute("SELECT * FROM official_documents WHERE id = ?", (doc_id,)).fetchone()
        )
    log_audit(actor.email, actor.department_id, "KB", "PATCH_VALIDITY", f"Cập nhật hiệu lực VB #{doc_id} -> {req.validity_status}", actor.db_path)
    return {"document": updated}
