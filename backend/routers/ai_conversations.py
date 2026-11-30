from __future__ import annotations

import json
import re
import secrets
import threading
import time
from collections.abc import Iterator
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse

from backend.auth import ActorContext, get_actor
from backend.db import get_conn, log_audit, utc_now_iso
from backend.schemas import (
    ConversationCreateRequest,
    ConversationMessageSendRequest,
    ConversationRenameRequest,
    ConversationRunCancelRequest,
    MessageFeedbackRequest,
)
from backend.services.ai_engine import synthesize_hybrid_conversation_turn
from backend.services.doc_parser import (
    FileTooLargeError,
    UnsupportedFileError,
    parse_document_full,
    read_upload_bounded,
)
from backend.services.tool_trace import (
    compute_actor_task_buckets,
    compute_actor_work_card_buckets,
    resolve_work_card_role_profile,
    select_dynamic_work_cards,
)

router = APIRouter(prefix="/api/ai", tags=["ai-conversations"])

MAX_FILES_PER_CONVERSATION = 20
HELD_ATTACHMENT_NOTICE = "Tệp có dấu MẬT — đang cách ly, AI chưa dùng tệp này"
INTERRUPTED_REPLY_MD = "*Phản hồi bị gián đoạn.*"
_SENSITIVE_LOCK = threading.Lock()
_SENSITIVE_CONVS: dict[str, dict[str, Any]] = {}
_SENSITIVE_NEXT_ID = 100_000
_ACTIVE_RUNS_LOCK = threading.Lock()
_ACTIVE_RUNS: dict[str, dict[str, Any]] = {}


def detect_confidential_marker(
    filename: str,
    extracted_text: str,
    explicit_security_level: str = "thuong",
) -> bool:
    if (explicit_security_level or "").strip().lower() in {"mat", "toi_mat"}:
        return True
    if re.search(
        r"(?i)(?:^|[\s_\-\[\(])(tối\s*mật|tuyệt\s*mật|độ\s*mật|mật)(?:$|[\s_\-\]\).])",
        filename or "",
    ):
        return True
    head = (extracted_text or "")[:600]
    if re.search(r"(?m)^\s*\[?\s*(TỐI\s*MẬT|TUYỆT\s*MẬT|MẬT)\s*\]?\s*$", head):
        return True
    if re.search(
        r"ĐỘ\s*MẬT\s*:\s*(TỐI\s*MẬT|TUYỆT\s*MẬT|MẬT)",
        head,
        flags=re.IGNORECASE,
    ):
        return True
    return False


def compute_file_attention_warning(
    char_count: int,
    hold_status: str = "ready",
) -> dict[str, str] | None:
    if hold_status == "held":
        return None
    if char_count <= 0:
        return {
            "short": "không trích được chữ",
            "full": "Không trích được chữ từ tệp này (có thể là bản scan mờ hoặc tệp chỉ có hình) — AI không đọc được nội dung.",
        }
    if char_count > 150_000:
        k_chars = max(150, round(char_count / 1000))
        return {
            "short": "dài, AI chỉ đọc ~60 trang đầu",
            "full": f"Tệp dài khoảng {k_chars} nghìn ký tự — khi soạn báo cáo, AI chỉ đọc khoảng 150 nghìn ký tự đầu (~60 trang), phần sau bị bỏ. Nên tách tệp hoặc chỉ đính kèm phần cần dùng.",
        }
    return None


def _ephem_key(actor: ActorContext, public_id: str) -> str:
    return f"{actor.tenant_slug}::{actor.email.lower()}::{public_id}"


def _serialize_conv_file(row: dict[str, Any]) -> dict[str, Any]:
    fid = int(row["id"])
    try:
        profile = (
            row["doc_profile"]
            if isinstance(row.get("doc_profile"), dict)
            else json.loads(str(row.get("doc_profile_json") or "{}"))
        )
    except Exception:
        profile = {}
    try:
        toc = (
            row["toc_segments"]
            if isinstance(row.get("toc_segments"), list)
            else json.loads(str(row.get("toc_segments_json") or "[]"))
        )
    except Exception:
        toc = []
    try:
        warnings = (
            row["warnings"]
            if isinstance(row.get("warnings"), list)
            else json.loads(str(row.get("warnings_json") or "[]"))
        )
    except Exception:
        warnings = []
    try:
        tables = (
            row["tables"]
            if isinstance(row.get("tables"), list)
            else json.loads(str(row.get("tables_json") or "[]"))
        )
    except Exception:
        tables = []
    extracted = str(row.get("extracted_text") or "")
    raw_char_count = row.get("char_count")
    char_count = (
        int(raw_char_count)
        if raw_char_count is not None and int(raw_char_count) > 0
        else len(extracted.strip())
    )
    hold_status = "held" if str(row.get("hold_status") or "ready") == "held" else "ready"
    return {
        "id": fid,
        "file_code": f"tệp#{fid}",
        "filename": row["filename"],
        "mime_type": row.get("mime_type", "application/octet-stream"),
        "size_bytes": int(row.get("size_bytes") or 0),
        "security_level": row.get("security_level", "thuong"),
        "hold_status": hold_status,
        "char_count": char_count,
        "attention_warning": compute_file_attention_warning(char_count, hold_status),
        "status": HELD_ATTACHMENT_NOTICE if hold_status == "held" else "Đã sẵn sàng",
        "segment_count": len(toc),
        "doc_profile": profile,
        "toc_segments": toc,
        "warnings": warnings,
        "tables": tables,
        "extracted_text": extracted,
        "created_at": row.get("created_at", ""),
    }


def _serialize_feedback_row(fb: dict[str, Any]) -> dict[str, Any]:
    raw_tags = fb.get("tags")
    if not isinstance(raw_tags, list):
        try:
            parsed = json.loads(str(fb.get("tags_json") or "[]"))
            raw_tags = [str(t) for t in parsed if str(t).strip()] if isinstance(parsed, list) else []
        except Exception:
            raw_tags = []
    return {
        "rating": str(fb.get("rating") or ""),
        "tags": raw_tags,
        "comment": str(fb.get("comment") or ""),
        "created_at": str(fb.get("created_at") or ""),
    }


def _build_reasoning_summary(tool_steps: list[dict[str, Any]], citations: list[dict[str, Any]]) -> str:
    lines: list[str] = []
    for step in tool_steps:
        title = str(step.get("step_title") or "").strip()
        summary = str(step.get("output_summary") or "").strip()
        if title and summary:
            lines.append(f"- {title}: {summary}")
        elif title:
            lines.append(f"- {title}")
    if citations:
        cited = ", ".join(
            str(c.get("doc_number") or c.get("filename") or c.get("title") or "").strip()
            for c in citations[:4]
            if str(c.get("doc_number") or c.get("filename") or c.get("title") or "").strip()
        )
        if cited:
            lines.append(f"- Đối chiếu căn cứ: {cited}")
    if not lines:
        lines.append("- Phân tích yêu cầu nghiệp vụ hành chính cấp xã và đối chiếu quy định hiện hành.")
    return "\n".join(lines)


def _serialize_conv_msg(row: dict[str, Any], include_feedback: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    def _parse_list(val: Any, raw_json: Any) -> list[Any]:
        if isinstance(val, list):
            return val
        try:
            parsed = json.loads(str(raw_json or "[]"))
            return parsed if isinstance(parsed, list) else []
        except Exception:
            return []

    return {
        "id": int(row["id"]),
        "role": row["role"],
        "content": row["content"],
        "mode": row.get("mode", "nghiep_vu"),
        "model_used": row.get("model_used", ""),
        "reasoning_text": str(row.get("reasoning_text") or ""),
        "reasoning_ms": int(row.get("reasoning_ms") or 0),
        "citations": _parse_list(row.get("citations"), row.get("citations_json")),
        "tool_steps": _parse_list(row.get("tool_steps"), row.get("tool_steps_json")),
        "attachment_ids": _parse_list(row.get("attachment_ids"), row.get("attachment_ids_json")),
        "feedback": include_feedback or [],
        "created_at": row.get("created_at", ""),
    }


@router.get("/live-task-cards")
def get_live_task_cards(actor: ActorContext = Depends(get_actor)) -> dict[str, Any]:
    role_profile = resolve_work_card_role_profile(actor)
    with get_conn(actor.db_path) as conn:
        buckets = compute_actor_work_card_buckets(conn, actor)
    cards = select_dynamic_work_cards(role_profile, buckets)
    return {"role_profile": role_profile, "cards": cards}


@router.get("/conversations")
def list_conversations(
    q: str = Query(default=""),
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    kw = q.strip().lower()
    items: list[dict[str, Any]] = []

    with _SENSITIVE_LOCK:
        prefix = f"{actor.tenant_slug}::{actor.email.lower()}::"
        for k, conv in _SENSITIVE_CONVS.items():
            if k.startswith(prefix):
                if not kw or kw in str(conv["title"]).lower():
                    items.append(
                        {
                            "public_id": conv["public_id"],
                            "title": conv["title"],
                            "mode": conv["mode"],
                            "is_sensitive": True,
                            "created_at": conv["created_at"],
                            "updated_at": conv["updated_at"],
                        }
                    )

    with get_conn(actor.db_path) as conn:
        rows = conn.execute(
            """
            SELECT public_id, title, mode, pinned, created_at, updated_at
            FROM conversations
            WHERE lower(actor_email) = ? AND upper(agency_id) = ?
            ORDER BY pinned DESC, updated_at DESC, id DESC
            LIMIT 100
            """,
            (actor.email.lower(), actor.agency_id.upper()),
        ).fetchall()
        for r in rows:
            if kw and kw not in str(r["title"]).lower():
                continue
            items.append(
                {
                    "public_id": r["public_id"],
                    "title": r["title"],
                    "mode": r["mode"],
                    "is_sensitive": False,
                    "created_at": r["created_at"],
                    "updated_at": r["updated_at"],
                }
            )
    return {"conversations": items}


@router.post("/conversations", status_code=201)
def create_conversation(
    req: ConversationCreateRequest,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    now = utc_now_iso()
    mode = req.mode if req.mode in {"soan_thao", "nghiep_vu", "tham_dinh"} else "nghiep_vu"
    title = req.title.strip() or "Cuộc trò chuyện mới"

    if req.is_sensitive:
        pub_id = f"ephem_{secrets.token_hex(8)}"
        conv_obj = {
            "public_id": pub_id,
            "title": title,
            "mode": mode,
            "is_sensitive": True,
            "department_id": actor.department_id,
            "agency_id": actor.agency_id,
            "created_at": now,
            "updated_at": now,
            "files": [],
            "messages": [],
        }
        with _SENSITIVE_LOCK:
            _SENSITIVE_CONVS[_ephem_key(actor, pub_id)] = conv_obj
        return {
            "conversation": {
                k: v for k, v in conv_obj.items() if k not in {"files", "messages"}
            }
        }

    pub_id = f"conv_{secrets.token_hex(8)}"
    with get_conn(actor.db_path) as conn:
        conn.execute(
            """
            INSERT INTO conversations(public_id, actor_email, agency_id, department_id, title, mode, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (pub_id, actor.email.lower(), actor.agency_id.upper(), actor.department_id, title, mode, now, now),
        )
        conn.commit()
    return {
        "conversation": {
            "public_id": pub_id,
            "title": title,
            "mode": mode,
            "is_sensitive": False,
            "created_at": now,
            "updated_at": now,
        }
    }


def _load_sql_conversation_or_404(conn: Any, actor: ActorContext, conv_id: str) -> dict[str, Any]:
    row = conn.execute(
        """
        SELECT * FROM conversations
        WHERE public_id = ? AND lower(actor_email) = ? AND upper(agency_id) = ?
        """,
        (conv_id, actor.email.lower(), actor.agency_id.upper()),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Không tìm thấy cuộc trò chuyện.")
    return dict(row)


@router.get("/conversations/{conv_id}")
def get_conversation_detail(
    conv_id: str,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    if conv_id.startswith("ephem_"):
        with _SENSITIVE_LOCK:
            conv = _SENSITIVE_CONVS.get(_ephem_key(actor, conv_id))
            if not conv:
                raise HTTPException(status_code=404, detail="Phiên nhạy cảm đã kết thúc hoặc không tồn tại.")
            files = [_serialize_conv_file(f) for f in conv["files"]]
            for f in files:
                f.pop("extracted_text", None)
                f.pop("tables", None)
            msgs = [_serialize_conv_msg(m) for m in conv["messages"]]
            meta = {k: v for k, v in conv.items() if k not in {"files", "messages"}}
        return {"conversation": meta, "files": files, "messages": msgs}

    with get_conn(actor.db_path) as conn:
        conv = _load_sql_conversation_or_404(conn, actor, conv_id)
        f_rows = [
            _serialize_conv_file(dict(r))
            for r in conn.execute(
                "SELECT * FROM conversation_files WHERE conversation_id = ? ORDER BY id ASC",
                (conv["id"],),
            ).fetchall()
        ]
        for f in f_rows:
            f.pop("extracted_text", None)
            f.pop("tables", None)
        m_rows = conn.execute(
            "SELECT * FROM conversation_messages WHERE conversation_id = ? ORDER BY id ASC",
            (conv["id"],),
        ).fetchall()
        msgs: list[dict[str, Any]] = []
        for mr in m_rows:
            fbs = [
                _serialize_feedback_row(dict(fb))
                for fb in conn.execute(
                    "SELECT rating, comment, tags_json, created_at FROM message_feedback WHERE message_id = ? ORDER BY id DESC",
                    (mr["id"],),
                ).fetchall()
            ]
            msgs.append(_serialize_conv_msg(dict(mr), include_feedback=fbs))

    return {
        "conversation": {
            "public_id": conv["public_id"],
            "title": conv["title"],
            "mode": conv["mode"],
            "is_sensitive": False,
            "created_at": conv["created_at"],
            "updated_at": conv["updated_at"],
        },
        "files": f_rows,
        "messages": msgs,
    }


@router.patch("/conversations/{conv_id}")
def rename_conversation(
    conv_id: str,
    req: ConversationRenameRequest,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    now = utc_now_iso()
    if conv_id.startswith("ephem_"):
        with _SENSITIVE_LOCK:
            conv = _SENSITIVE_CONVS.get(_ephem_key(actor, conv_id))
            if not conv:
                raise HTTPException(status_code=404, detail="Không tìm thấy phiên nhạy cảm.")
            conv["title"] = req.title.strip()
            conv["updated_at"] = now
            meta = {k: v for k, v in conv.items() if k not in {"files", "messages"}}
        return {"conversation": meta}

    with get_conn(actor.db_path) as conn:
        conv = _load_sql_conversation_or_404(conn, actor, conv_id)
        conn.execute(
            "UPDATE conversations SET title = ?, updated_at = ? WHERE id = ?",
            (req.title.strip(), now, conv["id"]),
        )
        conn.commit()
    return {"conversation": {"public_id": conv_id, "title": req.title.strip(), "updated_at": now}}


@router.delete("/conversations/{conv_id}")
def delete_conversation(
    conv_id: str,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    if conv_id.startswith("ephem_"):
        with _SENSITIVE_LOCK:
            existed = _SENSITIVE_CONVS.pop(_ephem_key(actor, conv_id), None) is not None
        log_audit(actor.email, actor.department_id, "AI", "WIPE_SENSITIVE_SESSION", "Đã hủy trắng phiên nhạy cảm khỏi RAM", actor.db_path)
        return {"deleted": True, "sensitive_wiped": existed}

    with get_conn(actor.db_path) as conn:
        conv = _load_sql_conversation_or_404(conn, actor, conv_id)
        conn.execute("DELETE FROM conversations WHERE id = ?", (conv["id"],))
        conn.commit()
    log_audit(actor.email, actor.department_id, "AI", "DELETE_CONVERSATION", f"Xóa hội thoại {conv_id}", actor.db_path)
    return {"deleted": True, "public_id": conv_id}


@router.post("/conversations/{conv_id}/files", status_code=201)
async def upload_conversation_file(
    conv_id: str,
    file: UploadFile = File(...),
    security_level: str = Form(default="thuong"),
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    global _SENSITIVE_NEXT_ID
    fname = file.filename or "tai_lieu.txt"
    sec = security_level if security_level in {"thuong", "mat", "toi_mat"} else "thuong"

    try:
        raw_bytes = await read_upload_bounded(file)
        parsed = parse_document_full(fname, raw_bytes)
    except UnsupportedFileError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileTooLargeError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc

    now = utc_now_iso()
    char_count = len(parsed["extracted_text"].strip())
    is_held = detect_confidential_marker(fname, parsed["extracted_text"], sec)
    hold_status = "held" if is_held else "ready"
    if is_held and sec == "thuong":
        sec = "mat"

    if conv_id.startswith("ephem_"):
        with _SENSITIVE_LOCK:
            conv = _SENSITIVE_CONVS.get(_ephem_key(actor, conv_id))
            if not conv:
                raise HTTPException(status_code=404, detail="Phiên nhạy cảm không tồn tại.")
            if len(conv["files"]) >= MAX_FILES_PER_CONVERSATION:
                raise HTTPException(status_code=400, detail="Tối đa 20 tệp mỗi cuộc trò chuyện.")
            _SENSITIVE_NEXT_ID += 1
            fid = _SENSITIVE_NEXT_ID
            f_entry = {
                "id": fid,
                "filename": fname,
                "mime_type": file.content_type or "application/octet-stream",
                "size_bytes": len(raw_bytes),
                "security_level": sec,
                "hold_status": hold_status,
                "char_count": char_count,
                "extracted_text": parsed["extracted_text"],
                "doc_profile": parsed["doc_profile"],
                "toc_segments": parsed["toc_segments"],
                "warnings": parsed["warnings"],
                "tables": parsed["tables"],
                "created_at": now,
            }
            conv["files"].append(f_entry)
            conv["updated_at"] = now
            files_out = [_serialize_conv_file(x) for x in conv["files"]]
        for fo in files_out:
            fo.pop("extracted_text", None)
            fo.pop("tables", None)
        return {"files": files_out}

    with get_conn(actor.db_path) as conn:
        conv = _load_sql_conversation_or_404(conn, actor, conv_id)
        existing_c = conn.execute(
            "SELECT COUNT(*) AS c FROM conversation_files WHERE conversation_id = ?",
            (conv["id"],),
        ).fetchone()["c"]
        if int(existing_c) >= MAX_FILES_PER_CONVERSATION:
            raise HTTPException(status_code=400, detail="Tối đa 20 tệp mỗi cuộc trò chuyện.")
        conn.execute(
            """
            INSERT INTO conversation_files(
                conversation_id, filename, mime_type, size_bytes, security_level,
                hold_status, char_count, extracted_text, doc_profile_json,
                toc_segments_json, warnings_json, tables_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                conv["id"],
                fname,
                file.content_type or "application/octet-stream",
                len(raw_bytes),
                sec,
                hold_status,
                char_count,
                parsed["extracted_text"],
                json.dumps(parsed["doc_profile"], ensure_ascii=False),
                json.dumps(parsed["toc_segments"], ensure_ascii=False),
                json.dumps(parsed["warnings"], ensure_ascii=False),
                json.dumps(parsed["tables"], ensure_ascii=False),
                now,
            ),
        )
        conn.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (now, conv["id"]))
        conn.commit()
        f_rows = [
            _serialize_conv_file(dict(r))
            for r in conn.execute(
                "SELECT * FROM conversation_files WHERE conversation_id = ? ORDER BY id ASC",
                (conv["id"],),
            ).fetchall()
        ]
    for fo in f_rows:
        fo.pop("extracted_text", None)
        fo.pop("tables", None)
    return {"files": f_rows}


@router.post("/conversations/{conv_id}/files/{file_id}/approve-held")
def approve_held_conversation_file(
    conv_id: str,
    file_id: int,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    if conv_id.startswith("ephem_"):
        with _SENSITIVE_LOCK:
            conv = _SENSITIVE_CONVS.get(_ephem_key(actor, conv_id))
            if not conv:
                raise HTTPException(status_code=404, detail="Phiên nhạy cảm không tồn tại.")
            target = next((f for f in conv["files"] if int(f["id"]) == file_id), None)
            if not target:
                raise HTTPException(status_code=404, detail="Không tìm thấy tệp đính kèm.")
            target["hold_status"] = "ready"
            files_out = [_serialize_conv_file(x) for x in conv["files"]]
        for fo in files_out:
            fo.pop("extracted_text", None)
            fo.pop("tables", None)
        approved = next(fo for fo in files_out if fo["id"] == file_id)
        return {"file": approved, "files": files_out}

    with get_conn(actor.db_path) as conn:
        conv = _load_sql_conversation_or_404(conn, actor, conv_id)
        row = conn.execute(
            "SELECT * FROM conversation_files WHERE id = ? AND conversation_id = ?",
            (file_id, conv["id"]),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Không tìm thấy tệp đính kèm.")
        conn.execute(
            "UPDATE conversation_files SET hold_status = 'ready' WHERE id = ? AND conversation_id = ?",
            (file_id, conv["id"]),
        )
        conn.commit()
        f_rows = [
            _serialize_conv_file(dict(r))
            for r in conn.execute(
                "SELECT * FROM conversation_files WHERE conversation_id = ? ORDER BY id ASC",
                (conv["id"],),
            ).fetchall()
        ]
    for fo in f_rows:
        fo.pop("extracted_text", None)
        fo.pop("tables", None)
    approved = next(fo for fo in f_rows if fo["id"] == file_id)
    log_audit(
        actor.email,
        actor.department_id,
        "AI",
        "APPROVE_HELD_FILE",
        f"Xác nhận sử dụng tệp độ mật {approved['filename']} trong hội thoại {conv_id}",
        actor.db_path,
    )
    return {"file": approved, "files": f_rows}


@router.delete("/conversations/{conv_id}/files/{file_id}")
def remove_conversation_file(
    conv_id: str,
    file_id: int,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    if conv_id.startswith("ephem_"):
        with _SENSITIVE_LOCK:
            conv = _SENSITIVE_CONVS.get(_ephem_key(actor, conv_id))
            if not conv:
                raise HTTPException(status_code=404, detail="Phiên nhạy cảm không tồn tại.")
            conv["files"] = [f for f in conv["files"] if int(f["id"]) != file_id]
        return {"removed": True, "file_id": file_id}

    with get_conn(actor.db_path) as conn:
        conv = _load_sql_conversation_or_404(conn, actor, conv_id)
        conn.execute(
            "DELETE FROM conversation_files WHERE id = ? AND conversation_id = ?",
            (file_id, conv["id"]),
        )
        conn.commit()
    return {"removed": True, "file_id": file_id}


@router.post("/conversations/{conv_id}/messages")
def send_conversation_message(
    conv_id: str,
    req: ConversationMessageSendRequest,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    global _SENSITIVE_NEXT_ID
    now = utc_now_iso()

    if conv_id.startswith("ephem_"):
        with _SENSITIVE_LOCK:
            conv = _SENSITIVE_CONVS.get(_ephem_key(actor, conv_id))
            if not conv:
                raise HTTPException(status_code=404, detail="Phiên nhạy cảm không tồn tại.")
            if req.edit_message_id is not None:
                conv["messages"] = [
                    m for m in conv["messages"] if int(m["id"]) < req.edit_message_id
                ]
            elif req.regenerate_last and conv["messages"]:
                if conv["messages"][-1]["role"] == "assistant":
                    conv["messages"].pop()
                if conv["messages"] and conv["messages"][-1]["role"] == "user":
                    last_u = conv["messages"].pop()
                    prompt_text = req.message.strip() or str(last_u["content"])
                else:
                    prompt_text = req.message.strip()
            else:
                prompt_text = req.message.strip()

            if req.edit_message_id is not None or not req.regenerate_last:
                prompt_text = req.message.strip()
            if not prompt_text:
                raise HTTPException(status_code=400, detail="Nội dung câu hỏi không được để trống.")

            prior = list(conv["messages"])
            files_full = [_serialize_conv_file(f) for f in conv["files"]]
            use_mode = req.mode or conv["mode"]

        synth = synthesize_hybrid_conversation_turn(
            message=prompt_text,
            mode=use_mode,
            department_id=actor.department_id,
            agency_id=actor.agency_id,
            actor_email=actor.email,
            prior_messages=prior,
            attached_files=[f for f in files_full if f.get("hold_status", "ready") != "held"],
            air_gapped=req.air_gapped,
            db_path=actor.db_path,
        )

        with _SENSITIVE_LOCK:
            conv = _SENSITIVE_CONVS[_ephem_key(actor, conv_id)]
            _SENSITIVE_NEXT_ID += 1
            u_id = _SENSITIVE_NEXT_ID
            _SENSITIVE_NEXT_ID += 1
            a_id = _SENSITIVE_NEXT_ID
            if conv["title"] == "Cuộc trò chuyện mới":
                conv["title"] = prompt_text[:72]
            conv["mode"] = synth["mode"]
            conv["updated_at"] = now
            conv["messages"].append(
                {
                    "id": u_id,
                    "role": "user",
                    "content": prompt_text,
                    "mode": synth["mode"],
                    "model_used": "",
                    "citations": [],
                    "tool_steps": [],
                    "attachment_ids": [f["id"] for f in files_full],
                    "created_at": now,
                }
            )
            conv["messages"].append(
                {
                    "id": a_id,
                    "role": "assistant",
                    "content": synth["content"],
                    "mode": synth["mode"],
                    "model_used": synth["model_used"],
                    "citations": synth["citations"],
                    "tool_steps": synth["tool_steps"],
                    "attachment_ids": [],
                    "created_at": utc_now_iso(),
                }
            )
            meta = {k: v for k, v in conv.items() if k not in {"files", "messages"}}
            msgs_out = [_serialize_conv_msg(m) for m in conv["messages"]]
            files_clean = []
            for f in files_full:
                fc = dict(f)
                fc.pop("extracted_text", None)
                fc.pop("tables", None)
                files_clean.append(fc)
        return {"conversation": meta, "messages": msgs_out, "files": files_clean}

    with get_conn(actor.db_path) as conn:
        conv = _load_sql_conversation_or_404(conn, actor, conv_id)
        prompt_text = req.message.strip()

        if req.edit_message_id is not None:
            conn.execute(
                "DELETE FROM conversation_messages WHERE conversation_id = ? AND id >= ?",
                (conv["id"], req.edit_message_id),
            )
            conn.commit()
        elif req.regenerate_last:
            last_rows = conn.execute(
                "SELECT id, role, content FROM conversation_messages WHERE conversation_id = ? ORDER BY id DESC LIMIT 2",
                (conv["id"],),
            ).fetchall()
            if last_rows and str(last_rows[0]["role"]) == "assistant":
                conn.execute("DELETE FROM conversation_messages WHERE id = ?", (last_rows[0]["id"],))
                if len(last_rows) >= 2 and str(last_rows[1]["role"]) == "user":
                    if not prompt_text:
                        prompt_text = str(last_rows[1]["content"])
                    conn.execute("DELETE FROM conversation_messages WHERE id = ?", (last_rows[1]["id"],))
                conn.commit()

        if not prompt_text:
            raise HTTPException(status_code=400, detail="Nội dung câu hỏi không được để trống.")

        prior_rows = [
            _serialize_conv_msg(dict(r))
            for r in conn.execute(
                "SELECT * FROM conversation_messages WHERE conversation_id = ? ORDER BY id ASC",
                (conv["id"],),
            ).fetchall()
        ]
        files_full = [
            _serialize_conv_file(dict(r))
            for r in conn.execute(
                "SELECT * FROM conversation_files WHERE conversation_id = ? ORDER BY id ASC",
                (conv["id"],),
            ).fetchall()
        ]

    use_mode = req.mode or str(conv["mode"])
    t_start = time.perf_counter()
    synth = synthesize_hybrid_conversation_turn(
        message=prompt_text,
        mode=use_mode,
        department_id=actor.department_id,
        agency_id=actor.agency_id,
        actor_email=actor.email,
        prior_messages=prior_rows,
        attached_files=[f for f in files_full if f.get("hold_status", "ready") != "held"],
        air_gapped=req.air_gapped,
        db_path=actor.db_path,
    )
    reasoning_ms = max(80, int((time.perf_counter() - t_start) * 1000))
    reasoning_text = _build_reasoning_summary(synth["tool_steps"], synth["citations"])

    with get_conn(actor.db_path) as conn:
        next_title = (
            prompt_text[:72]
            if str(conv["title"]) == "Cuộc trò chuyện mới"
            else str(conv["title"])
        )
        conn.execute(
            """
            INSERT INTO conversation_messages(
                conversation_id, role, content, mode, model_used,
                reasoning_text, reasoning_ms,
                citations_json, tool_steps_json, attachment_ids_json, created_at
            ) VALUES (?, 'user', ?, ?, '', '', 0, '[]', '[]', ?, ?)
            """,
            (
                conv["id"],
                prompt_text,
                synth["mode"],
                json.dumps([f["id"] for f in files_full]),
                now,
            ),
        )
        conn.execute(
            """
            INSERT INTO conversation_messages(
                conversation_id, role, content, mode, model_used,
                reasoning_text, reasoning_ms,
                citations_json, tool_steps_json, attachment_ids_json, created_at
            ) VALUES (?, 'assistant', ?, ?, ?, ?, ?, ?, ?, '[]', ?)
            """,
            (
                conv["id"],
                synth["content"],
                synth["mode"],
                synth["model_used"],
                reasoning_text,
                reasoning_ms,
                json.dumps(synth["citations"], ensure_ascii=False),
                json.dumps(synth["tool_steps"], ensure_ascii=False),
                utc_now_iso(),
            ),
        )
        conn.execute(
            "UPDATE conversations SET title = ?, mode = ?, updated_at = ? WHERE id = ?",
            (next_title, synth["mode"], utc_now_iso(), conv["id"]),
        )
        conn.commit()

    return get_conversation_detail(conv_id, actor)


def _sse_frame(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post("/conversations/{conv_id}/messages/stream")
def stream_conversation_message(
    conv_id: str,
    req: ConversationMessageSendRequest,
    actor: ActorContext = Depends(get_actor),
) -> StreamingResponse:
    global _SENSITIVE_NEXT_ID
    now = utc_now_iso()
    run_id = f"run_{secrets.token_hex(8)}"
    run_key = _ephem_key(actor, conv_id)

    if conv_id.startswith("ephem_"):
        with _SENSITIVE_LOCK:
            conv_ephem = _SENSITIVE_CONVS.get(run_key)
            if not conv_ephem:
                raise HTTPException(status_code=404, detail="Phiên nhạy cảm không tồn tại.")
            if req.edit_message_id is not None:
                conv_ephem["messages"] = [
                    m for m in conv_ephem["messages"] if int(m["id"]) < req.edit_message_id
                ]
                prompt_text = req.message.strip()
            elif req.regenerate_last and conv_ephem["messages"]:
                if conv_ephem["messages"][-1]["role"] == "assistant":
                    conv_ephem["messages"].pop()
                if conv_ephem["messages"] and conv_ephem["messages"][-1]["role"] == "user":
                    last_u = conv_ephem["messages"].pop()
                    prompt_text = req.message.strip() or str(last_u["content"])
                else:
                    prompt_text = req.message.strip()
            else:
                prompt_text = req.message.strip()
            if not prompt_text:
                raise HTTPException(status_code=400, detail="Nội dung câu hỏi không được để trống.")
            prior_rows = list(conv_ephem["messages"])
            files_full = [_serialize_conv_file(f) for f in conv_ephem["files"]]
            use_mode = req.mode or str(conv_ephem["mode"])
            sql_conv_id: int | None = None
            initial_title = str(conv_ephem["title"])
    else:
        with get_conn(actor.db_path) as conn:
            conv_sql = _load_sql_conversation_or_404(conn, actor, conv_id)
            prompt_text = req.message.strip()
            if req.edit_message_id is not None:
                conn.execute(
                    "DELETE FROM conversation_messages WHERE conversation_id = ? AND id >= ?",
                    (conv_sql["id"], req.edit_message_id),
                )
                conn.commit()
            elif req.regenerate_last:
                last_rows = conn.execute(
                    "SELECT id, role, content FROM conversation_messages WHERE conversation_id = ? ORDER BY id DESC LIMIT 2",
                    (conv_sql["id"],),
                ).fetchall()
                if last_rows and str(last_rows[0]["role"]) == "assistant":
                    conn.execute("DELETE FROM conversation_messages WHERE id = ?", (last_rows[0]["id"],))
                    if len(last_rows) >= 2 and str(last_rows[1]["role"]) == "user":
                        if not prompt_text:
                            prompt_text = str(last_rows[1]["content"])
                        conn.execute("DELETE FROM conversation_messages WHERE id = ?", (last_rows[1]["id"],))
                    conn.commit()
            if not prompt_text:
                raise HTTPException(status_code=400, detail="Nội dung câu hỏi không được để trống.")
            prior_rows = [
                _serialize_conv_msg(dict(r))
                for r in conn.execute(
                    "SELECT * FROM conversation_messages WHERE conversation_id = ? ORDER BY id ASC",
                    (conv_sql["id"],),
                ).fetchall()
            ]
            files_full = [
                _serialize_conv_file(dict(r))
                for r in conn.execute(
                    "SELECT * FROM conversation_files WHERE conversation_id = ? ORDER BY id ASC",
                    (conv_sql["id"],),
                ).fetchall()
            ]
            use_mode = req.mode or str(conv_sql["mode"])
            sql_conv_id = int(conv_sql["id"])
            initial_title = str(conv_sql["title"])

    run_state: dict[str, Any] = {
        "run_id": run_id,
        "cancelled": False,
        "saved": False,
        "prompt": prompt_text,
    }
    with _ACTIVE_RUNS_LOCK:
        _ACTIVE_RUNS[run_key] = run_state

    def _event_stream() -> Iterator[str]:
        global _SENSITIVE_NEXT_ID
        try:
            yield _sse_frame("run_started", {"run_id": run_id, "public_id": conv_id})
            t0 = time.perf_counter()
            synth = synthesize_hybrid_conversation_turn(
                message=prompt_text,
                mode=use_mode,
                department_id=actor.department_id,
                agency_id=actor.agency_id,
                actor_email=actor.email,
                prior_messages=prior_rows,
                attached_files=[f for f in files_full if f.get("hold_status", "ready") != "held"],
                air_gapped=req.air_gapped,
                db_path=actor.db_path,
            )
            reasoning_ms = max(80, int((time.perf_counter() - t0) * 1000))
            reasoning_text = _build_reasoning_summary(synth["tool_steps"], synth["citations"])
            yield _sse_frame("reasoning", {"text": reasoning_text, "duration_ms": reasoning_ms})

            for step in synth["tool_steps"]:
                if run_state["cancelled"]:
                    break
                yield _sse_frame("code_step", step)

            full_text = str(synth["content"] or "")
            emitted_parts: list[str] = []
            chunk_size = 64
            for idx in range(0, len(full_text), chunk_size):
                if run_state["cancelled"]:
                    break
                piece = full_text[idx : idx + chunk_size]
                emitted_parts.append(piece)
                yield _sse_frame("delta", {"text": piece})

            if run_state["cancelled"]:
                partial = "".join(emitted_parts).rstrip()
                final_content = (
                    f"{partial}\n\n{INTERRUPTED_REPLY_MD}" if partial else INTERRUPTED_REPLY_MD
                )
            else:
                final_content = full_text

            with _ACTIVE_RUNS_LOCK:
                already_saved = bool(run_state.get("saved"))
                run_state["saved"] = True

            if not already_saved:
                next_title = (
                    prompt_text[:72] if initial_title == "Cuộc trò chuyện mới" else initial_title
                )
                if conv_id.startswith("ephem_"):
                    with _SENSITIVE_LOCK:
                        conv_ref = _SENSITIVE_CONVS.get(run_key)
                        if conv_ref is not None:
                            _SENSITIVE_NEXT_ID += 1
                            u_id = _SENSITIVE_NEXT_ID
                            _SENSITIVE_NEXT_ID += 1
                            a_id = _SENSITIVE_NEXT_ID
                            conv_ref["title"] = next_title
                            conv_ref["mode"] = synth["mode"]
                            conv_ref["updated_at"] = utc_now_iso()
                            conv_ref["messages"].append(
                                {
                                    "id": u_id,
                                    "role": "user",
                                    "content": prompt_text,
                                    "mode": synth["mode"],
                                    "model_used": "",
                                    "reasoning_text": "",
                                    "reasoning_ms": 0,
                                    "citations": [],
                                    "tool_steps": [],
                                    "attachment_ids": [f["id"] for f in files_full],
                                    "created_at": now,
                                }
                            )
                            conv_ref["messages"].append(
                                {
                                    "id": a_id,
                                    "role": "assistant",
                                    "content": final_content,
                                    "mode": synth["mode"],
                                    "model_used": synth["model_used"],
                                    "reasoning_text": reasoning_text,
                                    "reasoning_ms": reasoning_ms,
                                    "citations": synth["citations"],
                                    "tool_steps": synth["tool_steps"],
                                    "attachment_ids": [],
                                    "created_at": utc_now_iso(),
                                }
                            )
                elif sql_conv_id is not None:
                    with get_conn(actor.db_path) as conn:
                        conn.execute(
                            """
                            INSERT INTO conversation_messages(
                                conversation_id, role, content, mode, model_used,
                                reasoning_text, reasoning_ms,
                                citations_json, tool_steps_json, attachment_ids_json, created_at
                            ) VALUES (?, 'user', ?, ?, '', '', 0, '[]', '[]', ?, ?)
                            """,
                            (
                                sql_conv_id,
                                prompt_text,
                                synth["mode"],
                                json.dumps([f["id"] for f in files_full]),
                                now,
                            ),
                        )
                        conn.execute(
                            """
                            INSERT INTO conversation_messages(
                                conversation_id, role, content, mode, model_used,
                                reasoning_text, reasoning_ms,
                                citations_json, tool_steps_json, attachment_ids_json, created_at
                            ) VALUES (?, 'assistant', ?, ?, ?, ?, ?, ?, ?, '[]', ?)
                            """,
                            (
                                sql_conv_id,
                                final_content,
                                synth["mode"],
                                synth["model_used"],
                                reasoning_text,
                                reasoning_ms,
                                json.dumps(synth["citations"], ensure_ascii=False),
                                json.dumps(synth["tool_steps"], ensure_ascii=False),
                                utc_now_iso(),
                            ),
                        )
                        conn.execute(
                            "UPDATE conversations SET title = ?, mode = ?, updated_at = ? WHERE id = ?",
                            (next_title, synth["mode"], utc_now_iso(), sql_conv_id),
                        )
                        conn.commit()

            detail = get_conversation_detail(conv_id, actor)
            yield _sse_frame("done", detail)
        finally:
            with _ACTIVE_RUNS_LOCK:
                if _ACTIVE_RUNS.get(run_key) is run_state:
                    _ACTIVE_RUNS.pop(run_key, None)

    return StreamingResponse(
        _event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/conversations/{conv_id}/run/cancel")
def cancel_conversation_run(
    conv_id: str,
    req: ConversationRunCancelRequest,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    global _SENSITIVE_NEXT_ID
    run_key = _ephem_key(actor, conv_id)
    now = utc_now_iso()

    if conv_id.startswith("ephem_"):
        with _SENSITIVE_LOCK:
            conv_ephem = _SENSITIVE_CONVS.get(run_key)
            if not conv_ephem:
                raise HTTPException(status_code=404, detail="Phiên nhạy cảm không tồn tại.")
    else:
        with get_conn(actor.db_path) as conn:
            conv_sql = _load_sql_conversation_or_404(conn, actor, conv_id)

    prompt_fallback = req.prompt.strip()
    need_persist_fallback = False

    with _ACTIVE_RUNS_LOCK:
        active = _ACTIVE_RUNS.get(run_key)
        if active is not None:
            active["cancelled"] = True
            if not active.get("saved") and prompt_fallback:
                active["saved"] = True
                need_persist_fallback = True
        elif prompt_fallback:
            need_persist_fallback = True

    if need_persist_fallback and prompt_fallback:
        if conv_id.startswith("ephem_"):
            with _SENSITIVE_LOCK:
                conv_ref = _SENSITIVE_CONVS.get(run_key)
                if conv_ref is not None:
                    _SENSITIVE_NEXT_ID += 1
                    u_id = _SENSITIVE_NEXT_ID
                    _SENSITIVE_NEXT_ID += 1
                    a_id = _SENSITIVE_NEXT_ID
                    if conv_ref["title"] == "Cuộc trò chuyện mới":
                        conv_ref["title"] = prompt_fallback[:72]
                    conv_ref["updated_at"] = now
                    conv_ref["messages"].append(
                        {
                            "id": u_id,
                            "role": "user",
                            "content": prompt_fallback,
                            "mode": conv_ref["mode"],
                            "model_used": "",
                            "citations": [],
                            "tool_steps": [],
                            "attachment_ids": [],
                            "created_at": now,
                        }
                    )
                    conv_ref["messages"].append(
                        {
                            "id": a_id,
                            "role": "assistant",
                            "content": INTERRUPTED_REPLY_MD,
                            "mode": conv_ref["mode"],
                            "model_used": "cancelled",
                            "citations": [],
                            "tool_steps": [],
                            "attachment_ids": [],
                            "created_at": now,
                        }
                    )
        else:
            with get_conn(actor.db_path) as conn:
                conv_sql = _load_sql_conversation_or_404(conn, actor, conv_id)
                next_title = (
                    prompt_fallback[:72]
                    if str(conv_sql["title"]) == "Cuộc trò chuyện mới"
                    else str(conv_sql["title"])
                )
                conn.execute(
                    """
                    INSERT INTO conversation_messages(
                        conversation_id, role, content, mode, model_used,
                        reasoning_text, reasoning_ms,
                        citations_json, tool_steps_json, attachment_ids_json, created_at
                    ) VALUES (?, 'user', ?, ?, '', '', 0, '[]', '[]', '[]', ?)
                    """,
                    (conv_sql["id"], prompt_fallback, conv_sql["mode"], now),
                )
                conn.execute(
                    """
                    INSERT INTO conversation_messages(
                        conversation_id, role, content, mode, model_used,
                        reasoning_text, reasoning_ms,
                        citations_json, tool_steps_json, attachment_ids_json, created_at
                    ) VALUES (?, 'assistant', ?, ?, 'cancelled', '', 0, '[]', '[]', '[]', ?)
                    """,
                    (conv_sql["id"], INTERRUPTED_REPLY_MD, conv_sql["mode"], now),
                )
                conn.execute(
                    "UPDATE conversations SET title = ?, updated_at = ? WHERE id = ?",
                    (next_title, now, conv_sql["id"]),
                )
                conn.commit()

    return {"cancelled": True, "public_id": conv_id}


@router.post("/messages/{message_id}/feedback")
def submit_message_feedback(
    message_id: int,
    req: MessageFeedbackRequest,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    clean_tags = [str(t).strip() for t in (req.tags or []) if str(t).strip()][:12]
    now = utc_now_iso()
    if message_id >= 100_000:
        return {
            "ok": True,
            "sensitive": True,
            "tags": clean_tags,
            "feedback": [
                {
                    "rating": req.rating,
                    "tags": clean_tags,
                    "comment": req.comment.strip(),
                    "created_at": now,
                }
            ],
        }

    with get_conn(actor.db_path) as conn:
        msg = conn.execute(
            """
            SELECT m.id FROM conversation_messages m
            JOIN conversations c ON c.id = m.conversation_id
            WHERE m.id = ? AND lower(c.actor_email) = ?
            """,
            (message_id, actor.email.lower()),
        ).fetchone()
        if not msg:
            raise HTTPException(status_code=404, detail="Không tìm thấy tin nhắn để phản hồi.")
        conn.execute(
            """
            INSERT INTO message_feedback(message_id, actor_email, rating, tags_json, comment, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                message_id,
                actor.email.lower(),
                req.rating,
                json.dumps(clean_tags, ensure_ascii=False),
                req.comment.strip(),
                now,
            ),
        )
        conn.commit()
        fbs = [
            _serialize_feedback_row(dict(fb))
            for fb in conn.execute(
                "SELECT rating, comment, tags_json, created_at FROM message_feedback WHERE message_id = ? ORDER BY id DESC",
                (message_id,),
            ).fetchall()
        ]
    return {
        "ok": True,
        "message_id": message_id,
        "rating": req.rating,
        "tags": clean_tags,
        "feedback": fbs,
    }
