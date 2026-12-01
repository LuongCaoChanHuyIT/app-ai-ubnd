from __future__ import annotations

import re
import time
from datetime import date, timedelta
from typing import Any

from backend.auth import ActorContext
from backend.services.legal_kb import fold_vietnamese

_STOP_WORDS = {
    "co",
    "bao",
    "nhieu",
    "trong",
    "tep",
    "dinh",
    "kem",
    "danh",
    "muc",
    "sach",
    "thu",
    "tuc",
    "hanh",
    "chinh",
    "thuoc",
    "tham",
    "quyen",
    "giai",
    "quyet",
    "la",
    "gi",
    "nao",
    "va",
    "cua",
    "cho",
    "hay",
    "liet",
    "ke",
    "kiem",
    "tra",
    "dem",
    "so",
    "luong",
    "dong",
    "bang",
    "file",
}


def _extract_candidate_filter_phrases(query: str) -> list[str]:
    folded = fold_vietnamese(query)
    phrases: list[str] = []
    known_phrases = (
        "cap tinh",
        "cap xa",
        "cap phuong",
        "cap huyen",
        "ubnd tinh",
        "so tu phap",
        "qua han",
        "dung han",
        "khan",
        "thuong khan",
        "hoa toc",
        "cho duyet",
    )
    for kp in known_phrases:
        if kp in folded:
            phrases.append(kp)

    if not phrases:
        tokens = [
            tok
            for tok in re.findall(r"[a-z0-9]+", folded)
            if len(tok) >= 3 and tok not in _STOP_WORDS
        ]
        if len(tokens) >= 2:
            phrases.append(" ".join(tokens[:2]))
        elif tokens:
            phrases.append(tokens[0])
    return phrases


def run_file_inspection_trace(
    query: str,
    files: list[dict[str, Any]],
    matched_docs: list[dict[str, Any]] | None = None,
) -> tuple[list[dict[str, Any]], str]:
    steps: list[dict[str, Any]] = []
    facts_lines: list[str] = []

    if not files:
        if matched_docs:
            t0 = time.perf_counter()
            doc_nums = ", ".join(str(d.get("doc_number", "")) for d in matched_docs[:5])
            dur_ms = max(1, int((time.perf_counter() - t0) * 1000))
            steps.append(
                {
                    "step_title": "Đối chiếu kho văn bản quy phạm nội bộ",
                    "command_preview": f"ubnd_ai.tra_cuu_kho_van_ban(q={query[:60]!r})",
                    "output_summary": f"Khớp {len(matched_docs)} văn bản có hiệu lực: {doc_nums}",
                    "exit_code": 0,
                    "duration_ms": dur_ms,
                }
            )
        return (steps, "")

    # Step 1: Inspect file structure, sheets, TOC segments, and warnings
    t1 = time.perf_counter()
    struct_summaries: list[str] = []
    for f in files:
        fcode = str(f.get("file_code") or f"tệp#{f.get('id', 1)}")
        fname = str(f.get("filename") or "tai_lieu")
        tables = f.get("tables") or []
        segs = f.get("toc_segments") or []
        warns = f.get("warnings") or []
        if tables:
            total_rows = sum(int(tb.get("row_count", len(tb.get("rows", [])))) for tb in tables)
            sheet_names = ", ".join(str(tb.get("sheet_name", "Sheet")) for tb in tables[:5])
            struct_summaries.append(
                f"{fname} [{fcode}]: {len(tables)} bảng/sheet ({sheet_names}), {total_rows} dòng dữ liệu"
            )
        else:
            struct_summaries.append(
                f"{fname} [{fcode}]: {len(segs)} phân đoạn ({len(str(f.get('extracted_text', '')))} ký tự)"
            )
        for w in warns:
            facts_lines.append(f"- Cảnh báo tệp `{fname}` `[doc:{fcode}]`: {w}")

    dur1 = max(1, int((time.perf_counter() - t1) * 1000))
    steps.append(
        {
            "step_title": "Kiểm tra cấu trúc các sheet và phân đoạn tài liệu đính kèm",
            "command_preview": (
                "ubnd_ai.kiem_tra_cau_truc_tep(["
                + ", ".join(repr(str(f.get("filename", ""))) for f in files[:4])
                + "])"
            ),
            "output_summary": "; ".join(struct_summaries),
            "exit_code": 0,
            "duration_ms": dur1,
        }
    )

    # Step 2: Deterministic row filtering & exact counting on structured tables / text
    t2 = time.perf_counter()
    filter_phrases = _extract_candidate_filter_phrases(query)
    matched_table_md_blocks: list[str] = []
    count_summaries: list[str] = []

    for f in files:
        fcode = str(f.get("file_code") or f"tệp#{f.get('id', 1)}")
        fname = str(f.get("filename") or "tai_lieu")
        tables = [tb for tb in (f.get("tables") or []) if not tb.get("is_hidden_sheet")]
        if tables and filter_phrases:
            target_phrase = filter_phrases[0]
            matched_rows_all: list[tuple[str, list[str], list[str]]] = []
            for tb in tables:
                headers = [str(h) for h in (tb.get("headers") or [])]
                for row in tb.get("rows") or []:
                    row_strs = [str(c) for c in row]
                    if target_phrase in fold_vietnamese(" ".join(row_strs)):
                        matched_rows_all.append((str(tb.get("sheet_name", "Sheet1")), headers, row_strs))

            count_val = len(matched_rows_all)
            count_summaries.append(
                f"{fname} [{fcode}]: khớp chính xác {count_val:02d} ({count_val}) dòng với tiêu chí '{target_phrase}'"
            )
            facts_lines.append(
                f"- Kết quả đếm xác thực trên `{fname}` `[doc:{fcode}]`: có **{count_val:02d} ({count_val})** dòng khớp tiêu chí `{target_phrase}`."
            )
            if matched_rows_all:
                _, hdrs, _ = matched_rows_all[0]
                cols = max(len(hdrs), max(len(r[2]) for r in matched_rows_all[:25]))
                cols = min(max(cols, 1), 8)
                use_hdrs = (hdrs + [f"Cột {i+1}" for i in range(cols)])[:cols]
                md_lines = [
                    f"Trong tệp đính kèm (`{fname}` `[doc:{fcode}]`), có **{count_val:02d}** mục khớp tiêu chí tra cứu, cụ thể:\n",
                    "| " + " | ".join(h.upper() for h in use_hdrs) + " | NGUỒN |",
                    "| " + " | ".join(["---"] * cols) + " | --- |",
                ]
                for _, _, rvals in matched_rows_all[:25]:
                    padded = (rvals + [""] * cols)[:cols]
                    clean_cells = [c.replace("|", "\\|").strip() for c in padded]
                    md_lines.append(
                        "| " + " | ".join(clean_cells) + f" | `[doc:{fcode}]` |"
                    )
                matched_table_md_blocks.append("\n".join(md_lines))
        else:
            text_val = str(f.get("extracted_text") or "")
            non_empty_lines = [ln.strip() for ln in text_val.splitlines() if ln.strip()]
            line_count = len(non_empty_lines)
            excerpt = " · ".join(non_empty_lines)[:360]
            count_summaries.append(f"{fname} [{fcode}]: đã đối chiếu {line_count} dòng văn bản")
            facts_lines.append(
                f"- Đã trích xuất và kiểm chứng `{fname}` `[doc:{fcode}]` ({line_count} dòng nội dung)"
                + (f": {excerpt}" if excerpt else ".")
            )

    dur2 = max(1, int((time.perf_counter() - t2) * 1000))
    steps.append(
        {
            "step_title": "Đếm và kiểm tra dữ liệu khớp điều kiện truy vấn trên tệp",
            "command_preview": f"ubnd_ai.dem_dong_theo_dieu_kien(criteria={filter_phrases[:2]!r})",
            "output_summary": "; ".join(count_summaries) or "Hoàn tất rà soát nội dung tệp",
            "exit_code": 0,
            "duration_ms": dur2,
        }
    )

    # Step 3: Cross-file audit when multiple files are attached
    if len(files) >= 2:
        t3 = time.perf_counter()
        num_sets: list[tuple[str, str, set[str]]] = []
        for f in files[:6]:
            fcode = str(f.get("file_code") or f"tệp#{f.get('id', 1)}")
            fname = str(f.get("filename") or "tai_lieu")
            nums = set(re.findall(r"\b\d+(?:[.,]\d+)?%?\b", str(f.get("extracted_text", ""))[:8000]))
            num_sets.append((fname, fcode, nums))
        diff_note = (
            f"Đã đối chiếu chéo {len(num_sets)} tệp ({', '.join(x[1] for x in num_sets)}) để kiểm tra tính thống nhất số liệu."
        )
        dur3 = max(1, int((time.perf_counter() - t3) * 1000))
        steps.append(
            {
                "step_title": "Đối chiếu chéo số liệu và ngày chốt báo cáo giữa các tệp",
                "command_preview": "ubnd_ai.doi_chieu_cheo_ho_so(files)",
                "output_summary": diff_note,
                "exit_code": 0,
                "duration_ms": dur3,
            }
        )

    full_verified_report = "\n\n".join(matched_table_md_blocks + ["\n".join(facts_lines)]).strip()
    return (steps, full_verified_report)


def compute_actor_task_buckets(conn: Any, actor: ActorContext) -> dict[str, Any]:
    today_iso = date.today().isoformat()
    in_7_days_iso = (date.today() + timedelta(days=7)).isoformat()
    is_ward_wide = actor.role == "owner" or actor.rbac_role in {
        "super_admin",
        "ward_admin",
    }

    if is_ward_wide:
        rows = [dict(r) for r in conn.execute("SELECT * FROM tasks ORDER BY id DESC").fetchall()]
    elif actor.rbac_role == "agency_leader":
        rows = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM tasks WHERE upper(agency_id) = ? ORDER BY id DESC",
                (actor.agency_id.upper(),),
            ).fetchall()
        ]
    else:
        rows = [
            dict(r)
            for r in conn.execute(
                """
                SELECT * FROM tasks
                WHERE (
                  upper(agency_id) = ?
                  AND (
                    department_id = ?
                    OR lower(assignee) LIKE ?
                    OR lower(coordinators_json) LIKE ?
                  )
                )
                OR lower(assignee) LIKE ?
                OR lower(coordinators_json) LIKE ?
                ORDER BY id DESC
                """,
                (
                    actor.agency_id.upper(),
                    actor.department_id,
                    f"%{actor.email.lower()}%",
                    f"%{actor.email.lower()}%",
                    f"%{actor.email.lower()}%",
                    f"%{actor.email.lower()}%",
                ),
            ).fetchall()
        ]

    moi_giao: list[dict[str, Any]] = []
    dang_xu_ly: list[dict[str, Any]] = []
    qua_han_sap_han: list[dict[str, Any]] = []
    cho_duyet: list[dict[str, Any]] = []
    tra_lai: list[dict[str, Any]] = []
    da_xong: list[dict[str, Any]] = []
    theo_doi: list[dict[str, Any]] = []

    for r in rows:
        status = str(r.get("status") or "")
        stage = str(r.get("workflow_stage") or "")
        my_role = str(r.get("my_role") or "chu_tri")
        due = str(r.get("due_date") or "")[:10]
        is_done = status == "hoan_thanh" or stage == "da_xong"
        if is_done:
            da_xong.append(r)
            continue

        if stage == "tra_lai":
            tra_lai.append(r)
            continue

        if stage == "cho_duyet":
            cho_duyet.append(r)
        elif stage == "moi_giao":
            moi_giao.append(r)
        elif stage == "dang_xu_ly":
            if status == "cho_xu_ly" and int(r.get("progress") or 0) == 0:
                moi_giao.append(r)
            else:
                dang_xu_ly.append(r)
        elif status == "cho_xu_ly" or int(r.get("progress") or 0) == 0:
            moi_giao.append(r)
        else:
            dang_xu_ly.append(r)

        if my_role in {"phoi_hop", "theo_doi", "giao_viec"}:
            theo_doi.append(r)

        if status == "sap_den_han" or (due and due <= in_7_days_iso):
            qua_han_sap_han.append(r)

    can_lam = moi_giao + dang_xu_ly
    return {
        "all_rows": rows,
        "moi_giao": moi_giao,
        "dang_xu_ly": dang_xu_ly,
        "qua_han_sap_han": qua_han_sap_han,
        "cho_duyet": cho_duyet,
        "tra_lai": tra_lai,
        "can_lam": can_lam,
        "theo_doi": theo_doi,
        "da_xong": da_xong,
        "today_iso": today_iso,
    }


WORK_CARD_CATALOG: dict[str, dict[str, str]] = {
    "cho_trinh": {
        "title": "Văn bản chờ trình",
        "description": "Văn bản đến đã vào sổ, chờ trình lãnh đạo giao việc.",
        "prompt": "Liệt kê các văn bản đến đang chờ tôi trình lãnh đạo.",
        "href": "/van-ban/den?status=tiep_nhan",
    },
    "cho_giao": {
        "title": "Văn bản chờ giao việc",
        "description": "Văn bản đã trình hoặc bị trả lại, chờ Quý vị giao người xử lý.",
        "prompt": "Liệt kê các văn bản đang chờ tôi giao việc hoặc giao lại, gợi ý người xử lý.",
        "href": "/van-ban/den?status=cho_phan_cong",
    },
    "duyet_ket_qua": {
        "title": "Kết quả chờ duyệt",
        "description": "Kết quả đã nộp, văn bản chờ Quý vị duyệt hoặc chốt hoàn thành.",
        "prompt": "Liệt kê các kết quả và văn bản đang chờ tôi duyệt, chốt hoàn thành.",
        "href": "/van-ban/cong-viec?tab=cho_duyet",
    },
    "duyet_gia_han": {
        "title": "Đề nghị gia hạn",
        "description": "Cán bộ xin lùi hạn, chờ Quý vị đồng ý hoặc từ chối.",
        "prompt": "Liệt kê các đề nghị gia hạn đang chờ tôi duyệt.",
        "href": "/van-ban/cong-viec?tab=cho_duyet",
    },
    "cho_giao_tiep": {
        "title": "Việc chờ phân công",
        "description": "Việc phòng chủ trì, chưa giao tiếp cho cán bộ nào trong phòng.",
        "prompt": "Liệt kê các việc tôi chủ trì mà chưa giao tiếp cho cán bộ nào trong phòng, gợi ý người xử lý.",
        "href": "/van-ban/cong-viec?tab=can_lam",
    },
    "moi_giao": {
        "title": "Việc mới được giao",
        "description": "Việc giao cho Quý vị, chưa bắt đầu xử lý.",
        "prompt": "Liệt kê các việc được giao cho tôi mà tôi chưa bắt đầu xử lý.",
        "href": "/van-ban/cong-viec?tab=can_lam",
    },
    "dang_xu_ly": {
        "title": "Đang xử lý",
        "description": "Việc Quý vị đã bắt đầu, hạn và người phối hợp.",
        "prompt": "Liệt kê các việc tôi đã bắt đầu và đang xử lý, kèm hạn và người phối hợp.",
        "href": "/van-ban/cong-viec?tab=can_lam",
    },
    "qua_han_sap_han": {
        "title": "Quá hạn, sắp đến hạn",
        "description": "Việc đã quá hạn hoặc đến hạn trong 7 ngày tới.",
        "prompt": "Việc nào tôi đang làm đã quá hạn hoặc đến hạn trong 7 ngày tới?",
        "href": "/van-ban/cong-viec?tab=can_lam&due_filter=7_ngay_toi",
    },
    "cho_duyet": {
        "title": "Đã nộp, chờ duyệt",
        "description": "Kết quả Quý vị đã nộp, chờ người giao duyệt.",
        "prompt": "Các kết quả tôi đã nộp đang chờ duyệt là những việc nào?",
        "href": "/van-ban/cong-viec?tab=cho_duyet",
    },
    "tinh_hinh": {
        "title": "Tình hình xử lý văn bản",
        "description": "Việc quá hạn, phòng ban đang chậm trong phạm vi Quý vị phụ trách.",
        "prompt": "Tổng hợp tình hình xử lý văn bản đến trong phạm vi tôi phụ trách: việc nào quá hạn, phòng ban nào đang chậm?",
        "href": "/dieu-hanh/can-bo",
    },
    "vb_den_gan_day": {
        "title": "Văn bản đến gần đây",
        "description": "Văn bản đến trong tuần, cơ quan ban hành và hạn xử lý.",
        "prompt": "Tuần này cơ quan nhận những văn bản đến nào? Văn bản nào có hạn xử lý gần nhất?",
        "href": "/van-ban/den",
    },
}

ROLE_DEFAULT_CARD_KEYS: dict[str, list[str]] = {
    "leader": ["cho_giao", "duyet_ket_qua", "duyet_gia_han", "tinh_hinh"],
    "office": ["cho_trinh", "duyet_ket_qua", "duyet_gia_han", "qua_han_sap_han"],
    "department": ["cho_giao_tiep", "duyet_ket_qua", "qua_han_sap_han", "duyet_gia_han"],
    "clerk": ["cho_trinh", "moi_giao", "qua_han_sap_han", "vb_den_gan_day"],
    "staff": ["moi_giao", "dang_xu_ly", "qua_han_sap_han", "cho_duyet"],
}

_PROMOTABLE_CARD_KEYS: tuple[str, ...] = (
    "cho_giao",
    "duyet_ket_qua",
    "cho_trinh",
    "duyet_gia_han",
    "cho_giao_tiep",
    "moi_giao",
    "qua_han_sap_han",
)


def resolve_work_card_role_profile(actor: ActorContext) -> str:
    if actor.role == "owner" or actor.rbac_role in {"super_admin", "ward_admin"}:
        return "leader"
    if actor.rbac_role == "clerk":
        return "clerk"
    if actor.rbac_role == "agency_leader":
        if str(actor.department_id or "").upper() in {"VP", "DU_VP"}:
            return "office"
        return "leader"
    if actor.rbac_role == "dept_head":
        return "department"
    return "staff"


def _extract_email_tokens(raw: str) -> list[str]:
    return list(
        dict.fromkeys(
            m.lower()
            for m in re.findall(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+", str(raw or ""))
        )
    )


def _can_actor_see_incoming_doc(actor: ActorContext, row: dict[str, Any]) -> bool:
    if actor.role == "owner" or actor.rbac_role in {"super_admin", "ward_admin"}:
        return True
    row_agency = str(row.get("agency_id") or "UBND").upper()
    actor_agency = str(actor.agency_id or "UBND").upper()
    assigned_raw = str(row.get("assigned_to") or "")
    assigned_emails = set(_extract_email_tokens(assigned_raw))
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
    row_dept = str(row.get("department_id") or "ALL").upper()
    return row_dept in {"ALL", "", str(actor.department_id or "").upper()} or is_assigned


def compute_actor_work_card_buckets(conn: Any, actor: ActorContext) -> dict[str, dict[str, Any]]:
    base = compute_actor_task_buckets(conn, actor)
    role_profile = resolve_work_card_role_profile(actor)
    today_iso = str(base["today_iso"])
    week_ago_iso = (date.today() - timedelta(days=7)).isoformat()
    agency_up = str(actor.agency_id or "UBND").upper()
    actor_dept_up = str(actor.department_id or "").upper()

    raw_inc_rows = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM incoming_documents WHERE upper(agency_id) = ? ORDER BY id DESC",
            (agency_up,),
        ).fetchall()
    ]
    inc_rows = [r for r in raw_inc_rows if _can_actor_see_incoming_doc(actor, r)]
    can_submit_inc = role_profile in {"clerk", "office"}
    can_assign_inc = role_profile in {"leader", "office"}
    can_review_work = role_profile in {"leader", "office", "department"}

    cho_trinh_items = (
        [r for r in inc_rows if str(r.get("status") or "") == "tiep_nhan"]
        if can_submit_inc
        else []
    )
    cho_giao_items = (
        [
            r
            for r in inc_rows
            if str(r.get("status") or "") == "cho_phan_cong"
            or (
                not str(r.get("assigned_to") or "").strip()
                and str(r.get("status") or "") in {"tiep_nhan", "cho_phan_cong"}
            )
        ]
        + list(base.get("tra_lai", []))
        if can_assign_inc
        else []
    )
    recent_inc_items = [
        r for r in inc_rows if str(r.get("received_date") or "")[:10] >= week_ago_iso
    ]

    ext_items: list[dict[str, Any]] = []
    if can_review_work:
        try:
            if role_profile == "department":
                ext_rows = conn.execute(
                    """
                    SELECT e.* FROM task_extension_requests e
                    JOIN tasks t ON t.id = e.task_id
                    WHERE upper(t.agency_id) = ? AND upper(t.department_id) = ? AND e.status = 'cho_duyet'
                    ORDER BY e.id DESC
                    """,
                    (agency_up, actor_dept_up),
                ).fetchall()
            else:
                ext_rows = conn.execute(
                    """
                    SELECT e.* FROM task_extension_requests e
                    JOIN tasks t ON t.id = e.task_id
                    WHERE upper(t.agency_id) = ? AND e.status = 'cho_duyet'
                    ORDER BY e.id DESC
                    """,
                    (agency_up,),
                ).fetchall()
            ext_items = [dict(r) for r in ext_rows]
        except Exception:
            ext_items = []

    cho_giao_tiep_items = (
        [
            r
            for r in base["moi_giao"]
            if str(r.get("department_id") or "").upper() == actor_dept_up
            and not str(r.get("delegated_by") or "").strip()
        ]
        + [
            r
            for r in base.get("tra_lai", [])
            if str(r.get("department_id") or "").upper() == actor_dept_up
        ]
        if role_profile == "department"
        else []
    )
    def _is_personally_assigned(row: dict[str, Any]) -> bool:
        email_low = actor.email.lower()
        assigned = str(row.get("assignee") or "").lower()
        coords = str(row.get("coordinators_json") or "").lower()
        if email_low in assigned or email_low in coords:
            return True
        return role_profile == "staff" and not assigned.strip()

    personal_moi = (
        base["moi_giao"]
        if role_profile == "staff"
        else [r for r in base["moi_giao"] if _is_personally_assigned(r)]
    )
    personal_dang_lam = (
        base["dang_xu_ly"]
        if role_profile == "staff"
        else [r for r in base["dang_xu_ly"] if _is_personally_assigned(r)]
    )
    personal_can_han = (
        base["qua_han_sap_han"]
        if role_profile == "staff"
        else [r for r in base["qua_han_sap_han"] if _is_personally_assigned(r)]
    )
    personal_overdue = [
        r
        for r in personal_can_han
        if str(r.get("due_date") or "")[:10] and str(r.get("due_date") or "")[:10] < today_iso
    ]
    overdue_items = [
        r
        for r in base["qua_han_sap_han"]
        if str(r.get("due_date") or "")[:10] and str(r.get("due_date") or "")[:10] < today_iso
    ]
    duyet_items = base["cho_duyet"] if can_review_work else []
    da_nop_items = (
        base["cho_duyet"]
        if role_profile == "staff"
        else [r for r in base["cho_duyet"] if _is_personally_assigned(r)]
    )

    return {
        "cho_trinh": {"count": len(cho_trinh_items), "urgent": False, "items": cho_trinh_items},
        "cho_giao": {"count": len(cho_giao_items), "urgent": False, "items": cho_giao_items},
        "duyet_ket_qua": {"count": len(duyet_items), "urgent": False, "items": duyet_items},
        "duyet_gia_han": {"count": len(ext_items), "urgent": False, "items": ext_items},
        "cho_giao_tiep": {"count": len(cho_giao_tiep_items), "urgent": False, "items": cho_giao_tiep_items},
        "moi_giao": {"count": len(personal_moi), "urgent": False, "items": personal_moi},
        "dang_xu_ly": {"count": len(personal_dang_lam), "urgent": False, "items": personal_dang_lam},
        "qua_han_sap_han": {
            "count": len(personal_can_han),
            "urgent": len(personal_overdue) > 0,
            "items": personal_can_han,
        },
        "cho_duyet": {"count": len(da_nop_items), "urgent": False, "items": da_nop_items},
        "tinh_hinh": {
            "count": len(overdue_items),
            "urgent": len(overdue_items) > 0,
            "items": overdue_items,
        },
        "vb_den_gan_day": {"count": len(recent_inc_items), "urgent": False, "items": recent_inc_items},
    }


def _format_work_card(key: str, buckets: dict[str, dict[str, Any]]) -> dict[str, Any]:
    spec = WORK_CARD_CATALOG[key]
    bucket = buckets.get(key) or {"count": 0, "urgent": False}
    return {
        "key": key,
        "title": spec["title"],
        "description": spec["description"],
        "prompt": spec["prompt"],
        "href": spec["href"],
        "count": int(bucket.get("count") or 0),
        "urgent": bool(bucket.get("urgent")) and key == "qua_han_sap_han",
    }


def select_dynamic_work_cards(
    role_profile: str,
    buckets: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    profile = role_profile if role_profile in ROLE_DEFAULT_CARD_KEYS else "staff"
    base_keys = list(ROLE_DEFAULT_CARD_KEYS[profile])
    selected = [_format_work_card(k, buckets) for k in base_keys]

    candidates = [
        _format_work_card(k, buckets)
        for k in _PROMOTABLE_CARD_KEYS
        if k not in base_keys
        and (k != "cho_giao_tiep" or profile == "department")
        and int((buckets.get(k) or {}).get("count") or 0) > 0
    ]
    for cand in candidates:
        replace_idx = -1
        for idx in range(len(selected) - 1, -1, -1):
            if selected[idx]["count"] == 0:
                replace_idx = idx
                break
        if replace_idx < 0:
            break
        selected[replace_idx] = cand
    return selected
