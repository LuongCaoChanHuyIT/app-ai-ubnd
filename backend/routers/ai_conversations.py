from __future__ import annotations

import html
import json
import re
import secrets
import threading
import time
import unicodedata
from collections.abc import Iterator
from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from fastapi.responses import StreamingResponse

from backend.auth import ActorContext, assert_agency_and_security_access, get_actor
from backend.db import get_conn, log_audit, utc_now_iso
from backend.schemas import (
    ChatArtifactPatchRequest,
    ConversationCreateRequest,
    ConversationMessageSendRequest,
    ConversationRenameRequest,
    ConversationRunCancelRequest,
    MessageFeedbackRequest,
)
from backend.services.ai_engine import (
    LEGAL_RESPONSIBILITY_NOTE,
    _infer_draft_type_and_subject,
    get_department_info,
    synthesize_hybrid_conversation_turn,
)
from backend.services.doc_parser import (
    FileTooLargeError,
    UnsupportedFileError,
    parse_document_full,
    read_upload_bounded,
)
from backend.services.legal_kb import fold_vietnamese
from backend.services.nd30_engine import build_nd30_draft, export_nd30_docx_bytes
from backend.services.tool_trace import (
    compute_actor_task_buckets,
    compute_actor_work_card_buckets,
    resolve_work_card_role_profile,
    select_dynamic_work_cards,
)

router = APIRouter(prefix="/api/ai", tags=["ai-conversations"])

MAX_FILES_PER_CONVERSATION = 20
_CONV_FILE_META_COLS = (
    "id, conversation_id, filename, mime_type, size_bytes, security_level, "
    "hold_status, char_count, extracted_text, doc_profile_json, "
    "toc_segments_json, warnings_json, tables_json, created_at"
)
HELD_ATTACHMENT_NOTICE = "Tệp có dấu MẬT — đang cách ly, AI chưa dùng tệp này"
INTERRUPTED_REPLY_MD = "*Phản hồi bị gián đoạn.*"
_SENSITIVE_LOCK = threading.Lock()
_SENSITIVE_CONVS: dict[str, dict[str, Any]] = {}
_SENSITIVE_ARTIFACTS: dict[str, dict[str, Any]] = {}
_SENSITIVE_NEXT_ID = 100_000
_ACTIVE_RUNS_LOCK = threading.Lock()
_ACTIVE_RUNS: dict[str, dict[str, Any]] = {}
_COMPLETED_RUNS: dict[tuple[str, str], float] = {}


def _remember_completed_run(run_key: str, run_id: str) -> None:
    _COMPLETED_RUNS[(run_key, run_id)] = time.monotonic()
    if len(_COMPLETED_RUNS) > 512:
        oldest = sorted(_COMPLETED_RUNS, key=_COMPLETED_RUNS.__getitem__)[:128]
        for key in oldest:
            del _COMPLETED_RUNS[key]


def _extract_email_tokens(raw: str) -> list[str]:
    return list(
        dict.fromkeys(
            m.lower()
            for m in re.findall(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+", str(raw or ""))
        )
    )


def _extract_task_emails(row: dict[str, Any]) -> list[str]:
    raw_coords = row.get("coordinators_json") or row.get("coordinators") or ""
    if isinstance(raw_coords, list):
        coord_str = " ".join(str(c) for c in raw_coords)
    else:
        coord_str = str(raw_coords)
    return _extract_email_tokens(f"{row.get('assignee') or ''} {coord_str}")

_DRAFT_INTENT_RE = re.compile(
    r"\b(?:soạn(?:\s+thảo)?|soan(?:\s+thao)?|dự\s+thảo|du\s+thao|lập|lap|viết|viet)\s+"
    r"(?:nhanh\s+|giúp\s+|một\s+|bản\s+)?"
    r"(?:công\s+văn|cong\s+van|tờ\s+trình|to\s+trinh|báo\s+cáo|bao\s+cao|thông\s+báo|thong\s+bao|"
    r"quyết\s+định|quyet\s+dinh|giấy\s+mời|giay\s+moi|kế\s+hoạch|ke\s+hoach|biên\s+bản|bien\s+ban)\b",
    flags=re.IGNORECASE,
)


def _detect_drafting_intent(prompt_text: str, mode: str) -> bool:
    if (mode or "").strip() == "soan_thao":
        return True
    norm = unicodedata.normalize("NFC", prompt_text or "")
    return bool(_DRAFT_INTENT_RE.search(norm))


def render_official_artifact_html(
    content: str,
    doc_type: str = "Công văn",
    agency_id: str = "UBND",
) -> str:
    safe_doc_type = html.escape(str(doc_type or "Công văn"))
    safe_agency = html.escape(str(agency_id or "UBND"))
    lines = (content or "").splitlines()

    header_lines: list[str] = []
    body_start_idx = 0
    for idx, ln in enumerate(lines[:6]):
        up = ln.upper()
        st = ln.strip().upper()
        if not st:
            if header_lines:
                body_start_idx = idx + 1
                break
            continue
        if (
            "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM" in up
            or "ĐỘC LẬP - TỰ DO - HẠNH PHÚC" in up
            or "ĐẢNG CỘNG SẢN VIỆT NAM" in up
            or st.startswith(("ĐẢNG BỘ ", "ĐẢNG ỦY ", "ỦY BAN MTTQ", "SỐ:", "SỐ "))
        ):
            header_lines.append(ln)
            body_start_idx = idx + 1
        elif header_lines:
            break

    footer_start_idx: int | None = None
    for idx in range(body_start_idx, len(lines)):
        st_ln = lines[idx].strip()
        if st_ln.upper().startswith("NƠI NHẬN") or re.match(
            r"^THƯ KÝ\s{3,}NGƯỜI CHỦ TRÌ\s*$", st_ln, flags=re.IGNORECASE
        ):
            footer_start_idx = idx
            break

    chunks: list[str] = [
        f'<article class="official-document" data-doc-type="{safe_doc_type}" data-agency="{safe_agency}">'
    ]
    if header_lines:
        chunks.append('<table class="nd30-header-table" style="width:100%;border-collapse:collapse;margin-bottom:16px;"><tbody>')
        for raw_ln in header_lines:
            parts = re.split(r"\s{3,}", raw_ln.strip(), maxsplit=1)
            left_txt = html.escape(parts[0] if parts else raw_ln.strip())
            right_txt = html.escape(parts[1] if len(parts) > 1 else "")
            is_sym = left_txt.upper().startswith(("SỐ:", "SỐ "))
            l_style = "text-align:center;vertical-align:top;width:44%;font-size:13pt;" + ("" if is_sym else "font-weight:700;")
            r_style = "text-align:center;vertical-align:top;width:56%;font-size:13pt;" + ("font-style:italic;" if is_sym else "font-weight:700;")
            chunks.append(
                f'<tr><td style="{l_style}">{left_txt}</td><td style="{r_style}">{right_txt}</td></tr>'
            )
        chunks.append("</tbody></table>")

    body_slice = lines[body_start_idx : (footer_start_idx if footer_start_idx is not None else len(lines))]
    for raw_ln in body_slice:
        stripped = raw_ln.strip()
        if not stripped:
            continue
        esc = html.escape(stripped)
        is_centered = (
            stripped.isupper() and len(stripped) <= 80 and not stripped.startswith(("ĐIỀU ", "I.", "II.", "III."))
        ) or stripped.startswith(("Về việc ", "V/v "))
        styles = ["margin:0 0 8px 0;line-height:1.5;font-size:14pt;"]
        if is_centered:
            styles.append("text-align:center;")
        else:
            styles.append("text-align:justify;text-indent:28px;")
        if stripped.isupper() or stripped.startswith("Điều "):
            styles.append("font-weight:700;")
        if stripped.startswith(("Căn cứ ", "Theo đề nghị ")):
            styles.append("font-style:italic;")
        chunks.append(f'<p style="{"".join(styles)}">{esc}</p>')

    if footer_start_idx is not None:
        footer_lines = [ln for ln in lines[footer_start_idx:] if ln.strip()]
        left_items: list[str] = []
        right_items: list[str] = []
        for fln in footer_lines:
            if re.search(r"\s{3,}", fln.strip()):
                l_part, r_part = re.split(r"\s{3,}", fln.strip(), maxsplit=1)
                if l_part.strip():
                    left_items.append(html.escape(l_part.strip()))
                if r_part.strip():
                    right_items.append(html.escape(r_part.strip()))
            elif fln.startswith("            "):
                right_items.append(html.escape(fln.strip()))
            else:
                left_items.append(html.escape(fln.strip()))
        chunks.append(
            '<table class="nd30-footer-table" style="width:100%;border-collapse:collapse;margin-top:20px;"><tbody><tr>'
            f'<td style="vertical-align:top;width:48%;font-size:11pt;line-height:1.45;">{"<br/>".join(left_items)}</td>'
            f'<td style="vertical-align:top;width:52%;text-align:center;font-size:13pt;font-weight:700;line-height:1.5;">{"<br/>".join(right_items)}</td>'
            "</tr></tbody></table>"
        )

    chunks.append("</article>")
    return "".join(chunks)


def _serialize_artifact_row(row: dict[str, Any]) -> dict[str, Any]:
    raw_sources = row.get("sources")
    if not isinstance(raw_sources, list):
        try:
            parsed = json.loads(str(row.get("sources_json") or "[]"))
            raw_sources = parsed if isinstance(parsed, list) else []
        except Exception:
            raw_sources = []
    return {
        "artifact_id": str(row["artifact_id"]),
        "doc_type": str(row.get("doc_type") or "Công văn"),
        "title": str(row.get("title") or "Dự thảo văn bản"),
        "content": str(row.get("content") or ""),
        "html_preview": str(row.get("html_preview") or ""),
        "sources": raw_sources,
        "version_no": int(row.get("version_no") or 1),
        "updated_at": str(row.get("updated_at") or ""),
    }


def _maybe_build_chat_artifact(
    *,
    prompt_text: str,
    mode: str,
    actor: ActorContext,
    ready_files: list[dict[str, Any]],
) -> dict[str, Any] | None:
    if not _detect_drafting_intent(prompt_text, mode):
        return None
    inferred_type, inferred_subj = _infer_draft_type_and_subject(prompt_text)
    dept = get_department_info(actor.department_id, actor.db_path)
    extra_pts = "; ".join(
        f"Căn cứ tệp {f['filename']}: {str(f.get('extracted_text') or '')[:160].strip()}"
        for f in ready_files[:3]
        if str(f.get("extracted_text") or "").strip()
    )
    bundle = build_nd30_draft(
        department=dept,
        doc_type=inferred_type,
        title=inferred_subj,
        key_points=extra_pts,
        actor_email=actor.email,
        authority_mode="auto",
        db_path=actor.db_path,
        agency_id=actor.agency_id,
    )
    draft_text = str(bundle.get("draft_text") or "").strip()
    if not draft_text:
        return None
    sources = [
        {"label": str(f.get("file_code") or f"tệp#{f['id']}"), "filename": str(f["filename"])}
        for f in ready_files[:5]
    ]
    now = utc_now_iso()
    title_clean = f"{inferred_type}: {inferred_subj}"[:220]
    return {
        "artifact_id": f"art_{secrets.token_hex(8)}",
        "doc_type": inferred_type,
        "title": title_clean,
        "content": draft_text,
        "html_preview": render_official_artifact_html(draft_text, inferred_type, actor.agency_id),
        "sources": sources,
        "version_no": 1,
        "created_at": now,
        "updated_at": now,
    }


def detect_confidential_marker(
    filename: str,
    extracted_text: str,
    explicit_security_level: str = "thuong",
) -> bool:
    if (explicit_security_level or "").strip().lower() in {"mat", "toi_mat"}:
        return True
    norm_filename = unicodedata.normalize("NFC", filename or "")
    if re.search(
        r"(?i)(?:^|[\s_\-\[\(])(tối\s*mật|tuyệt\s*mật|độ\s*mật|mật)(?:$|[\s_\-\]\).])",
        norm_filename,
    ):
        return True
    head = unicodedata.normalize("NFC", (extracted_text or "")[:600])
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
        "artifacts": _parse_list(row.get("artifacts"), row.get("artifacts_json")),
        "work_refs": _parse_list(row.get("work_refs"), row.get("work_refs_json")),
        "attachment_ids": _parse_list(row.get("attachment_ids"), row.get("attachment_ids_json")),
        "feedback": include_feedback or [],
        "created_at": row.get("created_at", ""),
    }


_WORK_QUERY_RE = re.compile(
    r"\b(?:việc|nhiệm\s+vụ|công\s+việc|chưa\s+bắt\s+đầu|đang\s+xử\s+lý|quá\s+hạn|sắp\s+đến\s+hạn|"
    r"chờ\s+duyệt|gia\s+hạn|văn\s+bản\s+đến|chờ\s+trình|chờ\s+giao|giao\s+tiếp|tình\s+hình\s+công\s+việc)\b",
    flags=re.IGNORECASE,
)

_TASK_STAGE_LABELS = {
    "moi_giao": "Chưa bắt đầu",
    "dang_xu_ly": "Đang xử lý",
    "cho_duyet": "Chờ duyệt",
    "tra_lai": "Đã trả lại",
    "da_xong": "Đã xong",
}

_INCOMING_STATUS_LABELS = {
    "tiep_nhan": "Mới tiếp nhận / Chờ trình",
    "cho_phan_cong": "Chờ lãnh đạo giao",
    "da_phan_cong": "Đã phân công",
    "dang_xu_ly": "Đang xử lý",
    "da_xu_ly": "Đã xử lý",
    "thu_hoi": "Đã thu hồi",
}


def _task_row_to_work_ref(row: dict[str, Any]) -> dict[str, Any]:
    tid = int(row["id"])
    stage = str(row.get("workflow_stage") or "dang_xu_ly")
    code = str(row.get("ref_doc_number") or "").strip() or f"CV#{tid}"
    return {
        "incoming_doc_id": int(row["incoming_doc_id"]) if row.get("incoming_doc_id") is not None else None,
        "task_id": tid,
        "code": code,
        "title": str(row.get("title") or f"Công việc #{tid}"),
        "due_date": str(row.get("due_date") or ""),
        "status_label": _TASK_STAGE_LABELS.get(stage, stage),
    }


def _incoming_row_to_work_ref(row: dict[str, Any]) -> dict[str, Any]:
    did = int(row["id"])
    st = str(row.get("status") or "tiep_nhan")
    code = str(row.get("doc_number") or "").strip() or f"VBĐ#{did}"
    return {
        "incoming_doc_id": did,
        "task_id": None,
        "code": code,
        "title": str(row.get("title") or row.get("summary") or row.get("doc_number") or f"Văn bản đến #{did}"),
        "due_date": str(row.get("due_date") or ""),
        "status_label": _INCOMING_STATUS_LABELS.get(st, st),
    }


def _resolve_work_refs_and_grounding(
    *,
    actor: ActorContext,
    prompt_text: str,
    work_context: dict[str, Any] | None,
) -> tuple[list[dict[str, Any]], str]:
    refs: list[dict[str, Any]] = []
    seen_keys: set[tuple[int | None, int | None]] = set()
    context_lines: list[str] = []

    def _add_ref(item: dict[str, Any]) -> None:
        k = (item.get("task_id"), item.get("incoming_doc_id"))
        if k not in seen_keys:
            seen_keys.add(k)
            refs.append(item)

    with get_conn(actor.db_path) as conn:
        if isinstance(work_context, dict):
            raw_tid = work_context.get("task_id")
            raw_did = work_context.get("incoming_doc_id")
            if raw_tid is not None:
                try:
                    t_row = conn.execute("SELECT * FROM tasks WHERE id = ?", (int(raw_tid),)).fetchone()
                except Exception:
                    t_row = None
                if t_row:
                    td = dict(t_row)
                    task_allowed = True
                    try:
                        assert_agency_and_security_access(
                            actor,
                            resource_agency_id=str(td.get("agency_id") or "UBND"),
                            security_level="thuong",
                            assigned_emails=_extract_task_emails(td),
                            assigned_department_id=str(td.get("department_id") or "ALL"),
                        )
                    except HTTPException:
                        task_allowed = False
                    if task_allowed:
                        ref_item = _task_row_to_work_ref(td)
                        _add_ref(ref_item)
                        context_lines.append(
                            f"### Công việc đang trao đổi: `{ref_item['code']}` — {ref_item['title']}\n"
                            f"- **Trạng thái:** {ref_item['status_label']} (tiến độ {int(td.get('progress') or 0)}%)\n"
                            f"- **Người chủ trì:** {td.get('assignee') or 'Chưa phân công'}\n"
                            f"- **Hạn xử lý:** {td.get('due_date') or 'Chưa đặt hạn'}\n"
                            f"- **Nội dung / Yêu cầu chỉ đạo:** {td.get('description') or '(Chưa có mô tả chi tiết)'}"
                        )
                        if td.get("incoming_doc_id") is not None and raw_did is None:
                            raw_did = td["incoming_doc_id"]

            if raw_did is not None:
                try:
                    d_row = conn.execute("SELECT * FROM incoming_documents WHERE id = ?", (int(raw_did),)).fetchone()
                except Exception:
                    d_row = None
                if d_row:
                    dd = dict(d_row)
                    doc_allowed = True
                    try:
                        assert_agency_and_security_access(
                            actor,
                            resource_agency_id=str(dd.get("agency_id") or "UBND"),
                            security_level=str(dd.get("security_level") or "thuong"),
                            assigned_emails=_extract_email_tokens(str(dd.get("assigned_to") or "")),
                            assigned_department_id=str(dd.get("department_id") or "ALL"),
                        )
                    except HTTPException:
                        doc_allowed = False
                    if doc_allowed:
                        doc_ref = _incoming_row_to_work_ref(dd)
                        if not refs:
                            _add_ref(doc_ref)
                        context_lines.append(
                            f"### Văn bản đến liên quan: `{doc_ref['code']}` — {doc_ref['title']}\n"
                            f"- **Cơ quan ban hành:** {dd.get('issuer') or 'Chưa rõ'} | **Ngày ban hành:** {dd.get('issued_date') or ''}\n"
                            f"- **Hạn xử lý:** {dd.get('due_date') or 'Chưa đặt hạn'} | **Trạng thái:** {doc_ref['status_label']}\n"
                            f"- **Trích yếu / Nội dung:** {str(dd.get('extracted_text') or dd.get('summary') or '')[:900]}"
                        )

        norm_prompt = unicodedata.normalize("NFC", prompt_text or "")
        if _WORK_QUERY_RE.search(norm_prompt):
            buckets = compute_actor_work_card_buckets(conn, actor)
            lower_p = norm_prompt.lower()
            ordered_bucket_keys: list[str] = []
            if "chưa bắt đầu" in lower_p or "mới được giao" in lower_p or "mới giao" in lower_p:
                ordered_bucket_keys.append("moi_giao")
            if "đang xử lý" in lower_p:
                ordered_bucket_keys.append("dang_xu_ly")
            if "quá hạn" in lower_p or "sắp đến hạn" in lower_p:
                ordered_bucket_keys.append("qua_han_sap_han")
            if "chờ duyệt" in lower_p or "đã nộp" in lower_p or "duyệt kết quả" in lower_p:
                ordered_bucket_keys.extend(["cho_duyet", "duyet_ket_qua"])
            if "chờ trình" in lower_p:
                ordered_bucket_keys.append("cho_trinh")
            if "chờ giao" in lower_p:
                ordered_bucket_keys.extend(["cho_giao", "cho_giao_tiep"])
            if "văn bản đến" in lower_p:
                ordered_bucket_keys.append("vb_den_gan_day")
            if not ordered_bucket_keys:
                ordered_bucket_keys = [
                    "moi_giao",
                    "dang_xu_ly",
                    "qua_han_sap_han",
                    "cho_duyet",
                    "cho_trinh",
                    "cho_giao",
                    "vb_den_gan_day",
                ]

            for bk in ordered_bucket_keys:
                b_items = buckets.get(bk, {}).get("items") or []
                for raw_item in b_items:
                    if len(refs) >= 8:
                        break
                    if "workflow_stage" in raw_item or "assignee" in raw_item:
                        _add_ref(_task_row_to_work_ref(raw_item))
                    else:
                        _add_ref(_incoming_row_to_work_ref(raw_item))
                if len(refs) >= 8:
                    break

            if refs and not context_lines:
                table_rows = [
                    "| Mã | Công việc / Văn bản | Hạn xử lý | Trạng thái |",
                    "| --- | --- | --- | --- |",
                ]
                for rf in refs:
                    safe_t = str(rf["title"]).replace("|", "/")
                    table_rows.append(
                        f"| `{rf['code']}` | {safe_t} | {rf['due_date'] or '—'} | {rf['status_label']} |"
                    )
                context_lines.append(
                    f"## Tổng hợp {len(refs)} đầu việc / văn bản liên quan trong hồ sơ công việc\n\n"
                    + "\n".join(table_rows)
                    + "\n\n*Bấm vào chip công việc bên dưới để mở **Bảng việc** và thao tác trực tiếp.*"
                )

    return refs[:8], "\n\n".join(context_lines)


@router.get("/work-context")
def get_ai_work_context(
    task_id: int | None = Query(default=None),
    incoming_doc_id: int | None = Query(default=None),
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    task_out: dict[str, Any] | None = None
    incoming_out: dict[str, Any] | None = None
    sibling_tasks: list[dict[str, Any]] = []
    reply_dispatches: list[dict[str, Any]] = []

    def _filter_reply_dispatches(rows: list[Any]) -> list[dict[str, Any]]:
        allowed_items: list[dict[str, Any]] = []
        for raw in rows:
            rd = dict(raw)
            try:
                assert_agency_and_security_access(
                    actor,
                    resource_agency_id=str(rd.get("agency_id") or "UBND"),
                    security_level=str(rd.get("security_level") or "thuong"),
                    assigned_emails=_extract_email_tokens(str(rd.get("created_by") or "")),
                    assigned_department_id=(
                        str(rd.get("department_id") or "ALL")
                        if str(rd.get("status") or "") == "du_thao"
                        else ""
                    ),
                )
            except HTTPException:
                continue
            allowed_items.append(
                {
                    "id": rd["id"],
                    "doc_number": rd["doc_number"],
                    "doc_type": rd["doc_type"],
                    "summary": rd["summary"],
                    "status": rd["status"],
                    "issued_date": rd["issued_date"],
                }
            )
        return allowed_items

    with get_conn(actor.db_path) as conn:
        resolved_doc_id = incoming_doc_id
        if task_id is not None:
            t_row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            if not t_row:
                raise HTTPException(status_code=404, detail="Không tìm thấy công việc.")
            td = dict(t_row)
            assert_agency_and_security_access(
                actor,
                resource_agency_id=str(td.get("agency_id") or "UBND"),
                security_level="thuong",
                assigned_emails=_extract_task_emails(td),
                assigned_department_id=str(td.get("department_id") or "ALL"),
            )
            task_out = td
            if resolved_doc_id is None and td.get("incoming_doc_id") is not None:
                resolved_doc_id = int(td["incoming_doc_id"])

        if resolved_doc_id is not None:
            d_row = conn.execute(
                "SELECT * FROM incoming_documents WHERE id = ?", (resolved_doc_id,)
            ).fetchone()
            if d_row:
                dd = dict(d_row)
                assert_agency_and_security_access(
                    actor,
                    resource_agency_id=str(dd.get("agency_id") or "UBND"),
                    security_level=str(dd.get("security_level") or "thuong"),
                    assigned_emails=_extract_email_tokens(str(dd.get("assigned_to") or "")),
                    assigned_department_id=str(dd.get("department_id") or "ALL"),
                )
                incoming_out = dd
                raw_siblings = conn.execute(
                    "SELECT * FROM tasks WHERE incoming_doc_id = ? ORDER BY id DESC",
                    (resolved_doc_id,),
                ).fetchall()
                for r in raw_siblings:
                    sd = dict(r)
                    try:
                        assert_agency_and_security_access(
                            actor,
                            resource_agency_id=str(sd.get("agency_id") or "UBND"),
                            security_level="thuong",
                            assigned_emails=_extract_task_emails(sd),
                            assigned_department_id=str(sd.get("department_id") or "ALL"),
                        )
                        sibling_tasks.append(sd)
                    except HTTPException:
                        continue
                reply_dispatches = _filter_reply_dispatches(
                    conn.execute(
                        """
                        SELECT id, issue_number AS doc_number, doc_type, title AS summary, status,
                               created_at AS issued_date, agency_id, security_level, department_id, created_by
                        FROM outgoing_documents WHERE incoming_doc_id = ? ORDER BY id DESC
                        """,
                        (resolved_doc_id,),
                    ).fetchall()
                )
        elif task_out is not None:
            reply_dispatches = _filter_reply_dispatches(
                conn.execute(
                    """
                    SELECT id, issue_number AS doc_number, doc_type, title AS summary, status,
                           created_at AS issued_date, agency_id, security_level, department_id, created_by
                    FROM outgoing_documents WHERE task_id = ? ORDER BY id DESC
                    """,
                    (task_out["id"],),
                ).fetchall()
            )
            sibling_tasks = [task_out]

    return {
        "task": task_out,
        "incoming_doc": incoming_out,
        "reply_dispatches": reply_dispatches,
        "sibling_tasks": sibling_tasks,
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
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    kw_folded = fold_vietnamese(q)
    items: list[tuple[int, str, dict[str, Any]]] = []

    with _SENSITIVE_LOCK:
        prefix = f"{actor.tenant_slug}::{actor.email.lower()}::"
        for k, conv in _SENSITIVE_CONVS.items():
            if k.startswith(prefix):
                if not kw_folded or kw_folded in fold_vietnamese(str(conv["title"])):
                    items.append(
                        (
                            0,
                            str(conv["updated_at"]),
                            {
                                "public_id": conv["public_id"],
                                "title": conv["title"],
                                "mode": conv["mode"],
                                "is_sensitive": True,
                                "created_at": conv["created_at"],
                                "updated_at": conv["updated_at"],
                            },
                        )
                    )

    with get_conn(actor.db_path) as conn:
        rows = conn.execute(
            """
            SELECT public_id, title, mode, pinned, created_at, updated_at
            FROM conversations
            WHERE lower(actor_email) = ? AND upper(agency_id) = ?
            ORDER BY pinned DESC, updated_at DESC, id DESC
            LIMIT 500
            """,
            (actor.email.lower(), actor.agency_id.upper()),
        ).fetchall()
        for r in rows:
            if kw_folded and kw_folded not in fold_vietnamese(str(r["title"])):
                continue
            items.append(
                (
                    1 if r["pinned"] else 0,
                    str(r["updated_at"]),
                    {
                        "public_id": r["public_id"],
                        "title": r["title"],
                        "mode": r["mode"],
                        "is_sensitive": False,
                        "created_at": r["created_at"],
                        "updated_at": r["updated_at"],
                    },
                )
            )
    items.sort(key=lambda entry: (entry[0], entry[1]), reverse=True)
    flat_items = [entry[2] for entry in items]
    total = len(flat_items)
    paged = flat_items[offset : offset + limit]
    has_more = (offset + limit) < total
    return {"conversations": paged, "total": total, "has_more": has_more}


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
            msgs = []
            for m in conv["messages"]:
                sm = _serialize_conv_msg(m)
                if sm["artifacts"]:
                    hydrated: list[dict[str, Any]] = []
                    for a in sm["artifacts"]:
                        if isinstance(a, dict) and a.get("artifact_id"):
                            ak = f"{actor.tenant_slug}::{actor.email.lower()}::{a['artifact_id']}"
                            live_art = _SENSITIVE_ARTIFACTS.get(ak)
                            hydrated.append(_serialize_artifact_row(live_art) if live_art else a)
                    sm["artifacts"] = hydrated
                msgs.append(sm)
            meta = {k: v for k, v in conv.items() if k not in {"files", "messages"}}
        return {"conversation": meta, "files": files, "messages": msgs}

    with get_conn(actor.db_path) as conn:
        conv = _load_sql_conversation_or_404(conn, actor, conv_id)
        f_rows = [
            _serialize_conv_file(dict(r))
            for r in conn.execute(
                f"SELECT {_CONV_FILE_META_COLS} FROM conversation_files WHERE conversation_id = ? ORDER BY id ASC",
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
        art_map: dict[str, dict[str, Any]] = {
            str(ar["artifact_id"]): _serialize_artifact_row(dict(ar))
            for ar in conn.execute(
                "SELECT * FROM chat_artifacts WHERE conversation_id = ? ORDER BY id ASC",
                (conv["id"],),
            ).fetchall()
        }
        msgs: list[dict[str, Any]] = []
        for mr in m_rows:
            fbs = [
                _serialize_feedback_row(dict(fb))
                for fb in conn.execute(
                    "SELECT rating, comment, tags_json, created_at FROM message_feedback WHERE message_id = ? ORDER BY id DESC",
                    (mr["id"],),
                ).fetchall()
            ]
            serialized_m = _serialize_conv_msg(dict(mr), include_feedback=fbs)
            if serialized_m["artifacts"]:
                serialized_m["artifacts"] = [
                    art_map.get(str(a.get("artifact_id")), a)
                    for a in serialized_m["artifacts"]
                    if isinstance(a, dict)
                ]
            msgs.append(serialized_m)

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
            popped = _SENSITIVE_CONVS.pop(_ephem_key(actor, conv_id), None)
            existed = popped is not None
            user_prefix = f"{actor.tenant_slug}::{actor.email.lower()}::"
            art_ids_to_drop: set[str] = set()
            if popped:
                for m in popped.get("messages", []):
                    for a in m.get("artifacts", []) or []:
                        if isinstance(a, dict) and a.get("artifact_id"):
                            art_ids_to_drop.add(f"{user_prefix}{a['artifact_id']}")
            for ak, av in list(_SENSITIVE_ARTIFACTS.items()):
                if ak in art_ids_to_drop or (
                    ak.startswith(user_prefix) and av.get("conv_public_id") == conv_id
                ):
                    _SENSITIVE_ARTIFACTS.pop(ak, None)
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
            if not conv or str(conv.get("agency_id") or "").upper() != actor.agency_id.upper():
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
                "file_blob": raw_bytes,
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
                toc_segments_json, warnings_json, tables_json, file_blob, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
                raw_bytes,
                now,
            ),
        )
        conn.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (now, conv["id"]))
        conn.commit()
        f_rows = [
            _serialize_conv_file(dict(r))
            for r in conn.execute(
                f"SELECT {_CONV_FILE_META_COLS} FROM conversation_files WHERE conversation_id = ? ORDER BY id ASC",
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
            if not conv or str(conv.get("agency_id") or "").upper() != actor.agency_id.upper():
                raise HTTPException(status_code=404, detail="Phiên nhạy cảm không tồn tại.")
            target = next((f for f in conv["files"] if int(f["id"]) == file_id), None)
            if not target:
                raise HTTPException(status_code=404, detail="Không tìm thấy tệp đính kèm.")
            target["hold_status"] = "ready"
            target_filename = str(target.get("filename") or "")
            files_out = [_serialize_conv_file(x) for x in conv["files"]]
        for fo in files_out:
            fo.pop("extracted_text", None)
            fo.pop("tables", None)
        approved = next(fo for fo in files_out if fo["id"] == file_id)
        log_audit(
            actor.email,
            actor.department_id,
            "AI",
            "APPROVE_HELD_FILE",
            f"Phê duyệt đưa tệp có dấu MẬT #{file_id} ({target_filename}) vào ngữ cảnh AI trong phiên nhạy cảm {conv_id}",
            actor.db_path,
        )
        return {"file": approved, "files": files_out}

    with get_conn(actor.db_path) as conn:
        conv = _load_sql_conversation_or_404(conn, actor, conv_id)
        row = conn.execute(
            "SELECT id FROM conversation_files WHERE id = ? AND conversation_id = ?",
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
                f"SELECT {_CONV_FILE_META_COLS} FROM conversation_files WHERE conversation_id = ? ORDER BY id ASC",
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


@router.get("/conversations/{conv_id}/files/{file_id}/download")
def download_conversation_file(
    conv_id: str,
    file_id: int,
    actor: ActorContext = Depends(get_actor),
) -> Response:
    fname = f"tai_lieu_{file_id}.txt"
    media_type = "application/octet-stream"
    raw_blob: bytes | None = None
    extracted_text = ""

    if conv_id.startswith("ephem_"):
        with _SENSITIVE_LOCK:
            conv = _SENSITIVE_CONVS.get(_ephem_key(actor, conv_id))
            if not conv or str(conv.get("agency_id") or "").upper() != actor.agency_id.upper():
                raise HTTPException(status_code=404, detail="Phiên nhạy cảm không tồn tại.")
            target = next((f for f in conv["files"] if int(f["id"]) == file_id), None)
            if not target:
                raise HTTPException(status_code=404, detail="Không tìm thấy tệp đính kèm.")
            fname = str(target.get("filename") or fname)
            media_type = str(target.get("mime_type") or "application/octet-stream")
            raw_val = target.get("file_blob")
            raw_blob = bytes(raw_val) if raw_val is not None else None
            extracted_text = str(target.get("extracted_text") or "")
    else:
        with get_conn(actor.db_path) as conn:
            conv = _load_sql_conversation_or_404(conn, actor, conv_id)
            row = conn.execute(
                """
                SELECT id, filename, mime_type, file_blob, extracted_text
                FROM conversation_files
                WHERE id = ? AND conversation_id = ?
                """,
                (file_id, conv["id"]),
            ).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Không tìm thấy tệp đính kèm.")
            fname = str(row["filename"] or fname)
            media_type = str(row["mime_type"] or "application/octet-stream")
            raw_blob = bytes(row["file_blob"]) if row["file_blob"] is not None else None
            extracted_text = str(row["extracted_text"] or "")

    if raw_blob is not None:
        content_bytes = raw_blob
        download_name = fname
    else:
        content_bytes = extracted_text.encode("utf-8")
        media_type = "text/plain; charset=utf-8"
        download_name = fname if fname.lower().endswith(".txt") else f"{fname.rsplit('.', 1)[0]}.txt"

    ascii_fallback = re.sub(r"[^a-zA-Z0-9._-]+", "-", download_name).strip("-") or f"tep-{file_id}"
    encoded = quote(download_name, safe="")
    return Response(
        content=content_bytes,
        media_type=media_type,
        headers={
            "Content-Disposition": f"attachment; filename=\"{ascii_fallback}\"; filename*=UTF-8''{encoded}",
        },
    )


@router.delete("/conversations/{conv_id}/files/{file_id}")
def remove_conversation_file(
    conv_id: str,
    file_id: int,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    if conv_id.startswith("ephem_"):
        with _SENSITIVE_LOCK:
            conv = _SENSITIVE_CONVS.get(_ephem_key(actor, conv_id))
            if not conv or str(conv.get("agency_id") or "").upper() != actor.agency_id.upper():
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
            if not conv or str(conv.get("agency_id") or "").upper() != actor.agency_id.upper():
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

        ready_files_ephem = [f for f in files_full if f.get("hold_status", "ready") != "held"]
        ephem_work_refs, ephem_work_grounding = _resolve_work_refs_and_grounding(
            actor=actor,
            prompt_text=prompt_text,
            work_context=req.work_context,
        )
        synth = synthesize_hybrid_conversation_turn(
            message=prompt_text,
            mode=use_mode,
            department_id=actor.department_id,
            agency_id=actor.agency_id,
            actor_email=actor.email,
            prior_messages=prior,
            attached_files=ready_files_ephem,
            air_gapped=req.air_gapped,
            db_path=actor.db_path,
        )
        ephem_art = _maybe_build_chat_artifact(
            prompt_text=prompt_text,
            mode=use_mode,
            actor=actor,
            ready_files=ready_files_ephem,
        )
        ephem_artifacts = [_serialize_artifact_row(ephem_art)] if ephem_art else []
        ephem_reply = str(synth["content"] or "")
        if ephem_work_grounding:
            if "Hiện chưa tìm thấy văn bản pháp quy khớp trực tiếp" in ephem_reply:
                ephem_reply = f"{ephem_work_grounding}\n\n*{LEGAL_RESPONSIBILITY_NOTE}*"
            elif req.work_context:
                ephem_reply = f"{ephem_work_grounding}\n\n---\n\n{ephem_reply}"
        if ephem_art and "Đã khởi tạo bản thảo" not in ephem_reply:
            ephem_reply = (
                f"Đã khởi tạo bản thảo **{ephem_art['title']}** đúng thể thức Nghị định 30/2020/NĐ-CP ở khung văn bản bên phải.\n\n"
                f"{ephem_reply}"
            )

        with _SENSITIVE_LOCK:
            conv = _SENSITIVE_CONVS.get(_ephem_key(actor, conv_id))
            if conv is None:
                raise HTTPException(status_code=404, detail="Phiên nhạy cảm đã bị xóa.")
            _SENSITIVE_NEXT_ID += 1
            u_id = _SENSITIVE_NEXT_ID
            _SENSITIVE_NEXT_ID += 1
            a_id = _SENSITIVE_NEXT_ID
            if ephem_art:
                _SENSITIVE_ARTIFACTS[f"{actor.tenant_slug}::{actor.email.lower()}::{ephem_art['artifact_id']}"] = {
                    **ephem_art,
                    "conv_public_id": conv_id,
                    "tenant_slug": actor.tenant_slug,
                    "owner_email": actor.email.lower(),
                    "agency_id": actor.agency_id.upper(),
                }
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
                    "artifacts": [],
                    "work_refs": [],
                    "attachment_ids": [f["id"] for f in files_full],
                    "created_at": now,
                }
            )
            conv["messages"].append(
                {
                    "id": a_id,
                    "role": "assistant",
                    "content": ephem_reply,
                    "mode": synth["mode"],
                    "model_used": synth["model_used"],
                    "citations": synth["citations"],
                    "tool_steps": synth["tool_steps"],
                    "artifacts": ephem_artifacts,
                    "work_refs": ephem_work_refs,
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
                f"SELECT {_CONV_FILE_META_COLS} FROM conversation_files WHERE conversation_id = ? ORDER BY id ASC",
                (conv["id"],),
            ).fetchall()
        ]

    use_mode = req.mode or str(conv["mode"])
    ready_files = [f for f in files_full if f.get("hold_status", "ready") != "held"]
    t_start = time.perf_counter()
    work_refs, work_grounding = _resolve_work_refs_and_grounding(
        actor=actor,
        prompt_text=prompt_text,
        work_context=req.work_context,
    )
    synth = synthesize_hybrid_conversation_turn(
        message=prompt_text,
        mode=use_mode,
        department_id=actor.department_id,
        agency_id=actor.agency_id,
        actor_email=actor.email,
        prior_messages=prior_rows,
        attached_files=ready_files,
        air_gapped=req.air_gapped,
        db_path=actor.db_path,
    )
    built_art = _maybe_build_chat_artifact(
        prompt_text=prompt_text,
        mode=use_mode,
        actor=actor,
        ready_files=ready_files,
    )
    artifacts_list = [_serialize_artifact_row(built_art)] if built_art else []
    reply_text = str(synth["content"] or "")
    if work_grounding:
        if "Hiện chưa tìm thấy văn bản pháp quy khớp trực tiếp" in reply_text:
            reply_text = f"{work_grounding}\n\n*{LEGAL_RESPONSIBILITY_NOTE}*"
        elif req.work_context:
            reply_text = f"{work_grounding}\n\n---\n\n{reply_text}"
    if built_art and "Đã khởi tạo bản thảo" not in reply_text:
        reply_text = (
            f"Đã khởi tạo bản thảo **{built_art['title']}** đúng thể thức Nghị định 30/2020/NĐ-CP ở khung văn bản bên phải.\n\n"
            f"{reply_text}"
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
                citations_json, tool_steps_json, artifacts_json, work_refs_json, attachment_ids_json, created_at
            ) VALUES (?, 'user', ?, ?, '', '', 0, '[]', '[]', '[]', '[]', ?, ?)
            """,
            (
                conv["id"],
                prompt_text,
                synth["mode"],
                json.dumps([f["id"] for f in files_full]),
                now,
            ),
        )
        cur_ai = conn.execute(
            """
            INSERT INTO conversation_messages(
                conversation_id, role, content, mode, model_used,
                reasoning_text, reasoning_ms,
                citations_json, tool_steps_json, artifacts_json, work_refs_json, attachment_ids_json, created_at
            ) VALUES (?, 'assistant', ?, ?, ?, ?, ?, ?, ?, ?, ?, '[]', ?)
            """,
            (
                conv["id"],
                reply_text,
                synth["mode"],
                synth["model_used"],
                reasoning_text,
                reasoning_ms,
                json.dumps(synth["citations"], ensure_ascii=False),
                json.dumps(synth["tool_steps"], ensure_ascii=False),
                json.dumps(artifacts_list, ensure_ascii=False),
                json.dumps(work_refs, ensure_ascii=False),
                utc_now_iso(),
            ),
        )
        ai_msg_id = int(cur_ai.lastrowid or 0)
        if built_art:
            conn.execute(
                """
                INSERT INTO chat_artifacts(
                    artifact_id, conversation_id, message_id, owner_email, agency_id,
                    doc_type, title, content, html_preview, sources_json, version_no, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (
                    built_art["artifact_id"],
                    conv["id"],
                    ai_msg_id,
                    actor.email.lower(),
                    actor.agency_id,
                    built_art["doc_type"],
                    built_art["title"],
                    built_art["content"],
                    built_art["html_preview"],
                    json.dumps(built_art["sources"], ensure_ascii=False),
                    built_art["created_at"],
                    built_art["updated_at"],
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
                    f"SELECT {_CONV_FILE_META_COLS} FROM conversation_files WHERE conversation_id = ? ORDER BY id ASC",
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
            ready_stream_files = [f for f in files_full if f.get("hold_status", "ready") != "held"]
            stream_work_refs, stream_work_grounding = _resolve_work_refs_and_grounding(
                actor=actor,
                prompt_text=prompt_text,
                work_context=req.work_context,
            )
            synth = synthesize_hybrid_conversation_turn(
                message=prompt_text,
                mode=use_mode,
                department_id=actor.department_id,
                agency_id=actor.agency_id,
                actor_email=actor.email,
                prior_messages=prior_rows,
                attached_files=ready_stream_files,
                air_gapped=req.air_gapped,
                db_path=actor.db_path,
            )
            built_stream_art = _maybe_build_chat_artifact(
                prompt_text=prompt_text,
                mode=use_mode,
                actor=actor,
                ready_files=ready_stream_files,
            )
            stream_artifacts = [_serialize_artifact_row(built_stream_art)] if built_stream_art else []
            reasoning_ms = max(80, int((time.perf_counter() - t0) * 1000))
            reasoning_text = _build_reasoning_summary(synth["tool_steps"], synth["citations"])
            yield _sse_frame("reasoning", {"text": reasoning_text, "duration_ms": reasoning_ms})

            for step in synth["tool_steps"]:
                if run_state["cancelled"]:
                    break
                yield _sse_frame("code_step", step)

            full_text = str(synth["content"] or "")
            if stream_work_grounding:
                if "Hiện chưa tìm thấy văn bản pháp quy khớp trực tiếp" in full_text:
                    full_text = f"{stream_work_grounding}\n\n*{LEGAL_RESPONSIBILITY_NOTE}*"
                elif req.work_context:
                    full_text = f"{stream_work_grounding}\n\n---\n\n{full_text}"
            if built_stream_art and "Đã khởi tạo bản thảo" not in full_text:
                full_text = (
                    f"Đã khởi tạo bản thảo **{built_stream_art['title']}** đúng thể thức Nghị định 30/2020/NĐ-CP ở khung văn bản bên phải.\n\n"
                    f"{full_text}"
                )
            emitted_parts: list[str] = []
            chunk_size = 64
            for idx in range(0, len(full_text), chunk_size):
                if run_state["cancelled"]:
                    break
                piece = full_text[idx : idx + chunk_size]
                emitted_parts.append(piece)
                yield _sse_frame("delta", {"text": piece})

            if built_stream_art and not run_state["cancelled"]:
                yield _sse_frame("artifact", stream_artifacts[0])

            if stream_work_refs and not run_state["cancelled"]:
                yield _sse_frame("work_refs", {"items": stream_work_refs})

            if run_state["cancelled"]:
                partial = "".join(emitted_parts).rstrip()
                final_content = (
                    f"{partial}\n\n{INTERRUPTED_REPLY_MD}" if partial else INTERRUPTED_REPLY_MD
                )
                stream_artifacts = []
                built_stream_art = None
                stream_work_refs = []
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
                            if built_stream_art:
                                _SENSITIVE_ARTIFACTS[
                                    f"{actor.tenant_slug}::{actor.email.lower()}::{built_stream_art['artifact_id']}"
                                ] = {
                                    **built_stream_art,
                                    "conv_public_id": conv_id,
                                    "tenant_slug": actor.tenant_slug,
                                    "owner_email": actor.email.lower(),
                                    "agency_id": actor.agency_id.upper(),
                                }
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
                                    "artifacts": [],
                                    "work_refs": [],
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
                                    "artifacts": stream_artifacts,
                                    "work_refs": stream_work_refs,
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
                                citations_json, tool_steps_json, artifacts_json, work_refs_json, attachment_ids_json, created_at
                            ) VALUES (?, 'user', ?, ?, '', '', 0, '[]', '[]', '[]', '[]', ?, ?)
                            """,
                            (
                                sql_conv_id,
                                prompt_text,
                                synth["mode"],
                                json.dumps([f["id"] for f in files_full]),
                                now,
                            ),
                        )
                        cur_ai = conn.execute(
                            """
                            INSERT INTO conversation_messages(
                                conversation_id, role, content, mode, model_used,
                                reasoning_text, reasoning_ms,
                                citations_json, tool_steps_json, artifacts_json, work_refs_json, attachment_ids_json, created_at
                            ) VALUES (?, 'assistant', ?, ?, ?, ?, ?, ?, ?, ?, ?, '[]', ?)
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
                                json.dumps(stream_artifacts, ensure_ascii=False),
                                json.dumps(stream_work_refs, ensure_ascii=False),
                                utc_now_iso(),
                            ),
                        )
                        ai_msg_id = int(cur_ai.lastrowid or 0)
                        if built_stream_art:
                            conn.execute(
                                """
                                INSERT INTO chat_artifacts(
                                    artifact_id, conversation_id, message_id, owner_email, agency_id,
                                    doc_type, title, content, html_preview, sources_json, version_no, created_at, updated_at
                                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                                """,
                                (
                                    built_stream_art["artifact_id"],
                                    sql_conv_id,
                                    ai_msg_id,
                                    actor.email.lower(),
                                    actor.agency_id,
                                    built_stream_art["doc_type"],
                                    built_stream_art["title"],
                                    built_stream_art["content"],
                                    built_stream_art["html_preview"],
                                    json.dumps(built_stream_art["sources"], ensure_ascii=False),
                                    built_stream_art["created_at"],
                                    built_stream_art["updated_at"],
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
                if run_state.get("saved"):
                    _remember_completed_run(run_key, run_id)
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
        already_completed = bool(req.run_id and (run_key, req.run_id) in _COMPLETED_RUNS)
        if active is not None:
            if req.run_id and req.run_id != active["run_id"]:
                raise HTTPException(status_code=409, detail="Lượt xử lý đã thay đổi.")
            active["cancelled"] = True
            if not active.get("saved") and prompt_fallback:
                active["saved"] = True
                need_persist_fallback = True
        elif prompt_fallback and not already_completed:
            if req.run_id:
                _remember_completed_run(run_key, req.run_id)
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


def _load_owned_artifact_or_404(conn: Any, actor: ActorContext, artifact_id: str) -> dict[str, Any]:
    row = conn.execute(
        """
        SELECT * FROM chat_artifacts
        WHERE artifact_id = ? AND lower(owner_email) = ? AND upper(agency_id) = ?
        """,
        (artifact_id, actor.email.lower(), actor.agency_id.upper()),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Không tìm thấy bản thảo văn bản.")
    return dict(row)


@router.get("/artifacts/{artifact_id}")
def get_chat_artifact(
    artifact_id: str,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    ephem_k = f"{actor.tenant_slug}::{actor.email.lower()}::{artifact_id}"
    with _SENSITIVE_LOCK:
        ephem_art = _SENSITIVE_ARTIFACTS.get(ephem_k)
        if ephem_art and str(ephem_art.get("agency_id") or "").upper() == actor.agency_id.upper():
            return {"artifact": _serialize_artifact_row(ephem_art)}
    with get_conn(actor.db_path) as conn:
        art = _load_owned_artifact_or_404(conn, actor, artifact_id)
    return {"artifact": _serialize_artifact_row(art)}


@router.patch("/artifacts/{artifact_id}")
def patch_chat_artifact(
    artifact_id: str,
    req: ChatArtifactPatchRequest,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    now = utc_now_iso()
    ephem_k = f"{actor.tenant_slug}::{actor.email.lower()}::{artifact_id}"
    with _SENSITIVE_LOCK:
        ephem_art = _SENSITIVE_ARTIFACTS.get(ephem_k)
        if ephem_art and str(ephem_art.get("agency_id") or "").upper() == actor.agency_id.upper():
            next_title = (req.title.strip() if req.title and req.title.strip() else str(ephem_art["title"]))[:240]
            ephem_art["title"] = next_title
            ephem_art["content"] = req.content
            ephem_art["html_preview"] = render_official_artifact_html(
                req.content, str(ephem_art.get("doc_type") or "Công văn"), actor.agency_id
            )
            ephem_art["version_no"] = int(ephem_art.get("version_no") or 1) + 1
            ephem_art["updated_at"] = now
            return {"artifact": _serialize_artifact_row(ephem_art)}

    with get_conn(actor.db_path) as conn:
        art = _load_owned_artifact_or_404(conn, actor, artifact_id)
        next_title = (req.title.strip() if req.title and req.title.strip() else str(art["title"]))[:240]
        next_version = int(art.get("version_no") or 1) + 1
        next_preview = render_official_artifact_html(
            req.content, str(art.get("doc_type") or "Công văn"), str(art.get("agency_id") or actor.agency_id)
        )
        conn.execute(
            """
            UPDATE chat_artifacts
            SET title = ?, content = ?, html_preview = ?, version_no = ?, updated_at = ?
            WHERE id = ?
            """,
            (next_title, req.content, next_preview, next_version, now, art["id"]),
        )
        conn.commit()
        updated = _load_owned_artifact_or_404(conn, actor, artifact_id)
    return {"artifact": _serialize_artifact_row(updated)}


@router.get("/artifacts/{artifact_id}/docx")
def export_chat_artifact_docx(
    artifact_id: str,
    actor: ActorContext = Depends(get_actor),
) -> Response:
    ephem_k = f"{actor.tenant_slug}::{actor.email.lower()}::{artifact_id}"
    art_data: dict[str, Any] | None = None
    with _SENSITIVE_LOCK:
        ephem_art = _SENSITIVE_ARTIFACTS.get(ephem_k)
        if ephem_art and str(ephem_art.get("agency_id") or "").upper() == actor.agency_id.upper():
            art_data = dict(ephem_art)
    if art_data is None:
        with get_conn(actor.db_path) as conn:
            art_data = _load_owned_artifact_or_404(conn, actor, artifact_id)

    docx_bytes = export_nd30_docx_bytes(str(art_data["content"]), str(art_data["title"]))
    safe_slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", artifact_id) or "du-thao"
    fname = f"du-thao-{safe_slug}.docx"
    encoded = quote(fname, safe="")
    return Response(
        content=docx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={
            "Content-Disposition": f"attachment; filename=\"{fname}\"; filename*=UTF-8''{encoded}",
        },
    )
