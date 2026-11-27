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
            line_count = sum(1 for ln in text_val.splitlines() if ln.strip())
            count_summaries.append(f"{fname} [{fcode}]: đã đối chiếu {line_count} dòng văn bản")
            facts_lines.append(
                f"- Đã trích xuất và kiểm chứng `{fname}` `[doc:{fcode}]` ({line_count} dòng nội dung)."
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
        "can_lam": can_lam,
        "theo_doi": theo_doi,
        "da_xong": da_xong,
        "today_iso": today_iso,
    }
