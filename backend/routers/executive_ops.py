from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.auth import ActorContext, get_actor
from backend.db import get_conn, log_audit, utc_now_iso
from backend.schemas import (
    CitizenFeedbackAssignRequest,
    CitizenFeedbackCreateRequest,
    CitizenFeedbackPatchRequest,
    KtXhIndicatorPatchRequest,
    WardMeetingCreateRequest,
)
from backend.services.legal_kb import fold_vietnamese
from backend.services.llm_gateway import generate_llm_text

router = APIRouter(prefix="/api/dieu-hanh", tags=["executive-ops"])

GROUP_META = [
    ("kinh-te", "I. Kinh tế"),
    ("van-hoa-xa-hoi", "II. Văn hóa – xã hội"),
    ("moi-truong-do-thi", "III. Môi trường – đô thị"),
    ("cai-cach-hanh-chinh", "IV. CCHC – chuyển đổi số"),
    ("quoc-phong-an-ninh", "V. Quốc phòng – an ninh"),
    ("xay-dung-dang", "VI. Xây dựng Đảng – hệ thống chính trị"),
]


def _safe_pct(num: float, den: float, default_when_zero: float = 100.0) -> float:
    if den <= 0:
        return round(default_when_zero, 1)
    return round((num / den) * 100.0, 1)


def _is_ward_admin(actor: ActorContext) -> bool:
    return actor.role == "owner" or actor.rbac_role in {"super_admin", "ward_admin"}


_EMAIL_RE = re.compile(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+")


def _task_matches_officer(task_row: dict[str, Any], email_l: str, full_name_l: str) -> bool:
    raw = str(task_row.get("assignee") or "").strip()
    if not raw:
        return False
    emails = [m.lower() for m in _EMAIL_RE.findall(raw)]
    if emails:
        return email_l in emails
    return bool(full_name_l) and raw.lower() == full_name_l


def _period_cutoff_iso(period: str) -> str:
    today = date.today()
    if period == "today":
        return today.isoformat()
    if period == "7d":
        return (today - timedelta(days=7)).isoformat()
    if period == "30d":
        return (today - timedelta(days=30)).isoformat()
    if period == "quarter":
        return (today - timedelta(days=90)).isoformat()
    return ""


@router.get("/kinh-te-xa-hoi")
def get_socio_economic_dashboard(
    scope: str = Query(default="dept"),
    direction: str = Query(default="received"),
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    with get_conn(actor.db_path) as conn:
        indicators = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM socio_economic_indicators ORDER BY id ASC"
            ).fetchall()
        ]
        # Scoped directive tasks (isolated to actor's agency unless ward_admin)
        if _is_ward_admin(actor):
            t_rows = [
                dict(r)
                for r in conn.execute("SELECT * FROM tasks ORDER BY id DESC").fetchall()
            ]
        else:
            all_ag_tasks = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM tasks WHERE upper(agency_id) = ? ORDER BY id DESC",
                    (actor.agency_id.upper(),),
                ).fetchall()
            ]
            if scope == "mine":
                t_rows = [
                    r
                    for r in all_ag_tasks
                    if _task_matches_officer(r, actor.email.lower(), actor.full_name.strip().lower())
                ]
            else:
                t_rows = all_ag_tasks

        if direction in {"follow", "theo_doi"}:
            t_rows = [
                r for r in t_rows if str(r.get("my_role") or "chu_tri") in {"phoi_hop", "theo_doi"}
            ]
        elif direction in {"received", "assigned"}:
            t_rows = [
                r for r in t_rows if str(r.get("my_role") or "chu_tri") == "chu_tri"
            ]

    status_counts = {
        "vuot_ke_hoach": 0,
        "dat_ke_hoach": 0,
        "dang_thuc_hien": 0,
        "chua_co_so_lieu": 0,
    }
    hero_kpis: list[dict[str, Any]] = []
    city_comparison: list[dict[str, Any]] = []

    for item in indicators:
        item["is_hero"] = bool(item["is_hero"])
        st = str(item["status"])
        if st in status_counts:
            status_counts[st] += 1
        else:
            status_counts["dang_thuc_hien"] += 1
        if item["is_hero"]:
            hero_kpis.append(item)
        if item.get("city_value_text"):
            city_comparison.append(
                {
                    "code": item["code"],
                    "name": item["name"],
                    "ward_value": item["actual_text"],
                    "city_value": item["city_value_text"],
                    "comparison_note": item["ward_share_text"],
                }
            )

    return {
        "total": len(indicators),
        "groups": [{"slug": s, "title": t} for s, t in GROUP_META],
        "status_counts": status_counts,
        "hero_kpis": hero_kpis[:6],
        "indicators": indicators,
        "city_comparison": city_comparison,
        "directive_tasks": t_rows[:10],
        "scope": scope,
        "direction": direction,
    }


@router.patch("/kinh-te-xa-hoi/{indicator_id}")
def patch_socio_economic_indicator(
    indicator_id: int,
    req: KtXhIndicatorPatchRequest,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    if actor.role != "owner" and actor.rbac_role not in {
        "super_admin",
        "ward_admin",
        "agency_leader",
        "dept_head",
    }:
        raise HTTPException(
            status_code=403,
            detail="Chỉ Lãnh đạo cơ quan, Trưởng phòng hoặc Quản trị viên mới được cập nhật số liệu chỉ tiêu KT-XH.",
        )

    now = utc_now_iso()
    with get_conn(actor.db_path) as conn:
        row = conn.execute(
            "SELECT * FROM socio_economic_indicators WHERE id = ?",
            (indicator_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Không tìm thấy chỉ tiêu KT-XH.")
        cur = dict(row)
        conn.execute(
            """
            UPDATE socio_economic_indicators
            SET actual_text = ?, target_text = ?, progress_pct = ?, status = ?, note = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                req.actual_text.strip() if req.actual_text is not None else cur["actual_text"],
                req.target_text.strip() if req.target_text is not None else cur["target_text"],
                float(req.progress_pct) if req.progress_pct is not None else float(cur["progress_pct"]),
                req.status if req.status is not None else cur["status"],
                req.note.strip() if req.note is not None else cur["note"],
                now,
                indicator_id,
            ),
        )
        conn.commit()
        updated = dict(
            conn.execute(
                "SELECT * FROM socio_economic_indicators WHERE id = ?",
                (indicator_id,),
            ).fetchone()
        )
        updated["is_hero"] = bool(updated["is_hero"])
    log_audit(actor.email, actor.department_id, "KT_XH", "PATCH_INDICATOR", f"Cập nhật chỉ tiêu #{indicator_id}", actor.db_path)
    return {"indicator": updated}


def _compute_officer_workload_rows(
    conn: Any, actor: ActorContext
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    today_iso = date.today().isoformat()
    if _is_ward_admin(actor):
        u_rows = [
            dict(r)
            for r in conn.execute("SELECT * FROM users_rbac WHERE active = 1 ORDER BY id ASC").fetchall()
        ]
        t_rows = [dict(r) for r in conn.execute("SELECT * FROM tasks").fetchall()]
    else:
        u_rows = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM users_rbac WHERE active = 1 AND upper(agency_id) = ? ORDER BY id ASC",
                (actor.agency_id.upper(),),
            ).fetchall()
        ]
        t_rows = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM tasks WHERE upper(agency_id) = ?",
                (actor.agency_id.upper(),),
            ).fetchall()
        ]

    officers: list[dict[str, Any]] = []
    for u in u_rows:
        email_l = str(u["email"]).lower()
        name_l = str(u["full_name"]).strip().lower()
        matched = [
            t
            for t in t_rows
            if _task_matches_officer(t, email_l, name_l)
        ]
        active_cnt = 0
        overdue_cnt = 0
        done_cnt = 0
        on_time_cnt = 0
        for t in matched:
            is_done = t.get("status") == "hoan_thanh" or t.get("workflow_stage") == "da_xong"
            due = str(t.get("due_date") or "")[:10]
            if is_done:
                done_cnt += 1
                on_time_cnt += 1
            else:
                active_cnt += 1
                if due and due < today_iso:
                    overdue_cnt += 1
                else:
                    on_time_cnt += 1

        total_assigned = active_cnt + done_cnt
        sla_pct = _safe_pct(on_time_cnt, total_assigned, 100.0)
        if active_cnt >= 12:
            load_status = "qua_tai"
        elif overdue_cnt > 0:
            load_status = "co_qua_han"
        else:
            load_status = "on_dinh"

        officers.append(
            {
                "email": u["email"],
                "full_name": u["full_name"],
                "position": u["position"],
                "rbac_role": u.get("rbac_role") or "specialist",
                "department_id": u["department_id"],
                "agency_id": u.get("agency_id") or "UBND",
                "active_tasks": active_cnt,
                "overdue_tasks": overdue_cnt,
                "sla_pct": sla_pct,
                "weekly_done": done_cnt,
                "load_status": load_status,
            }
        )

    avg_sla = (
        round(sum(o["sla_pct"] for o in officers) / len(officers), 1)
        if officers
        else 100.0
    )
    summary = {
        "total_officers": len(officers),
        "with_overdue": sum(1 for o in officers if o["overdue_tasks"] > 0),
        "overloaded": sum(1 for o in officers if o["active_tasks"] >= 12),
        "avg_sla_pct": avg_sla,
    }
    return officers, summary


@router.get("/can-bo")
def list_officer_workload(
    q: str = Query(default=""),
    department_id: str = Query(default=""),
    filter_mode: str = Query(default="all"),
    sort: str = Query(default="overdue_desc"),
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    with get_conn(actor.db_path) as conn:
        officers, summary = _compute_officer_workload_rows(conn, actor)

    q_fold = fold_vietnamese(q)
    filtered = []
    for o in officers:
        if department_id and o["department_id"].upper() != department_id.strip().upper():
            continue
        if filter_mode == "overdue" and o["overdue_tasks"] == 0:
            continue
        if filter_mode == "overloaded" and o["active_tasks"] < 12:
            continue
        if q_fold and q_fold not in fold_vietnamese(
            f"{o['full_name']} {o['email']} {o['position']} {o['department_id']}"
        ):
            continue
        filtered.append(o)

    if sort == "workload_desc":
        filtered.sort(key=lambda x: (x["active_tasks"], x["overdue_tasks"]), reverse=True)
    elif sort == "sla_asc":
        filtered.sort(key=lambda x: x["sla_pct"])
    else:
        filtered.sort(key=lambda x: (x["overdue_tasks"], x["active_tasks"]), reverse=True)

    return {"summary": summary, "officers": filtered}


def _synthesize_executive_briefing(
    commune_name: str,
    total_intake: int,
    sla_rate: float,
    overdue_count: int,
    open_fb: int,
) -> str:
    return (
        f"Tổng hợp điều hành {commune_name}: Tiếp nhận {total_intake} hồ sơ/nhiệm vụ trong kỳ, "
        f"tỷ lệ giải quyết đúng hạn đạt {sla_rate:.1f}%, hiện có {overdue_count} đầu việc quá hạn cần đôn đốc "
        f"và {open_fb} phản ánh hiện trường đang mở cần các bộ phận chuyên môn xử lý dứt điểm."
    )


@router.get("/trung-tam")
def get_command_center_snapshot(
    period: str = Query(default="30d"),
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    today_iso = date.today().isoformat()
    ward_wide = _is_ward_admin(actor)

    with get_conn(actor.db_path) as conn:
        if ward_wide:
            tasks = [dict(r) for r in conn.execute("SELECT * FROM tasks").fetchall()]
            incomings = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM incoming_documents WHERE security_level = 'thuong'"
                ).fetchall()
            ]
            feedbacks = [
                dict(r)
                for r in conn.execute("SELECT * FROM citizen_feedbacks ORDER BY id DESC").fetchall()
            ]
            meetings = [
                dict(r)
                for r in conn.execute("SELECT * FROM ward_meetings ORDER BY starts_at ASC").fetchall()
            ]
            agencies = [
                dict(r)
                for r in conn.execute("SELECT * FROM agencies ORDER BY id ASC").fetchall()
            ]
            depts = [
                dict(r)
                for r in conn.execute("SELECT * FROM departments ORDER BY id ASC").fetchall()
            ]
        else:
            ag = actor.agency_id.upper()
            tasks = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM tasks WHERE upper(agency_id) = ?", (ag,)
                ).fetchall()
            ]
            incomings = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM incoming_documents WHERE upper(agency_id) = ? AND security_level = 'thuong'",
                    (ag,),
                ).fetchall()
            ]
            feedbacks = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM citizen_feedbacks WHERE upper(agency_id) = ? ORDER BY id DESC",
                    (ag,),
                ).fetchall()
            ]
            meetings = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM ward_meetings WHERE upper(agency_id) = ? ORDER BY starts_at ASC",
                    (ag,),
                ).fetchall()
            ]
            agencies = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM agencies WHERE upper(code) = ?", (ag,)
                ).fetchall()
            ]
            depts = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM departments WHERE upper(agency_id) = ? ORDER BY id ASC",
                    (ag,),
                ).fetchall()
            ]

        officers, _ = _compute_officer_workload_rows(conn, actor)

    cutoff_iso = _period_cutoff_iso(period)
    if cutoff_iso:
        tasks = [
            t
            for t in tasks
            if not str(t.get("created_at") or "")[:10]
            or str(t.get("created_at") or "")[:10] >= cutoff_iso
        ]
        incomings = [
            inc
            for inc in incomings
            if not str(inc.get("received_date") or inc.get("created_at") or "")[:10]
            or str(inc.get("received_date") or inc.get("created_at") or "")[:10] >= cutoff_iso
        ]

    total_tasks = len(tasks)
    total_intake = total_tasks + len(incomings)
    overdue_tasks = [
        t
        for t in tasks
        if t.get("status") != "hoan_thanh"
        and t.get("workflow_stage") != "da_xong"
        and str(t.get("due_date") or "")[:10]
        and str(t.get("due_date") or "")[:10] < today_iso
    ]
    overdue_count = len(overdue_tasks)
    on_time_count = max(0, total_tasks - overdue_count)
    sla_rate = _safe_pct(on_time_count, total_tasks, 100.0)

    scored_fb = [
        int(f["satisfaction_score"])
        for f in feedbacks
        if f.get("satisfaction_score") is not None
    ]
    satisfaction_pct = (
        round(sum(scored_fb) / len(scored_fb), 1) if scored_fb else None
    )
    open_fb_list = [f for f in feedbacks if f.get("status") != "da_xu_ly"]
    open_fb_count = len(open_fb_list)

    north_star_kpis = [
        {
            "key": "tong_tiep_nhan",
            "label": "Tổng tiếp nhận",
            "display_value": f"{total_intake}",
            "numeric_value": float(total_intake),
            "trend_text": f"Kỳ {period}",
        },
        {
            "key": "ty_le_dung_han",
            "label": "Tỷ lệ đúng hạn",
            "display_value": f"{sla_rate:.1f}%",
            "numeric_value": float(sla_rate),
            "trend_text": "Mục tiêu ≥ 98,0%",
        },
        {
            "key": "ho_so_qua_han",
            "label": "Hồ sơ quá hạn",
            "display_value": f"{overdue_count}",
            "numeric_value": float(overdue_count),
            "trend_text": "Cần đôn đốc ngay" if overdue_count > 0 else "Không có tồn đọng",
        },
        {
            "key": "thoi_gian_tb",
            "label": "Thời gian xử lý TB",
            "display_value": "Chưa có dữ liệu",
            "numeric_value": None,
            "trend_text": "Cần thời điểm hoàn thành hồ sơ",
        },
        {
            "key": "hai_long_dan",
            "label": "Hài lòng dân",
            "display_value": f"{satisfaction_pct:.1f}%" if satisfaction_pct is not None else "Chưa có dữ liệu",
            "numeric_value": satisfaction_pct,
            "trend_text": "Khảo sát Một cửa & Khu phố",
        },
        {
            "key": "phan_anh_mo",
            "label": "Phản ánh mở",
            "display_value": f"{open_fb_count}",
            "numeric_value": float(open_fb_count),
            "trend_text": "Trên bản đồ địa bàn",
        },
    ]

    # 30d SLA trend series (7 checkpoints)
    sla_trend_30d: list[dict[str, Any]] = []

    moi_c = sum(1 for t in tasks if t.get("workflow_stage") == "moi_giao" or t.get("status") == "cho_xu_ly")
    cho_c = sum(1 for t in tasks if t.get("workflow_stage") == "cho_duyet")
    xong_c = sum(1 for t in tasks if t.get("workflow_stage") == "da_xong" or t.get("status") == "hoan_thanh")
    dang_c = max(0, total_tasks - moi_c - cho_c - xong_c)

    pipeline_funnel = [
        {"stage": "Mới tiếp nhận", "count": moi_c + len(incomings)},
        {"stage": "Đang xử lý", "count": dang_c},
        {"stage": "Chờ lãnh đạo duyệt", "count": cho_c},
        {"stage": "Đã hoàn thành", "count": xong_c},
    ]

    field_counts: dict[str, int] = {}
    for inc in incomings:
        fc = str(inc.get("field_code") or "HC")
        field_counts[fc] = field_counts.get(fc, 0) + 1
    for fb in feedbacks:
        fc = str(fb.get("field_code") or "DT")
        field_counts[fc] = field_counts.get(fc, 0) + 1
    if not field_counts:
        field_counts = {"HC": 0, "DT": 0, "KT": 0, "VHXH": 0}
    field_volume = [
        {"field": k, "count": v}
        for k, v in sorted(field_counts.items(), key=lambda x: x[1], reverse=True)[:8]
    ]

    status_distribution = [
        {"name": "Đúng hạn / Đang xử lý", "value": dang_c + moi_c},
        {"name": "Đã hoàn thành", "value": xong_c},
        {"name": "Chờ duyệt", "value": cho_c},
        {"name": "Quá hạn", "value": overdue_count},
    ]

    agency_matrix = []
    for ag_row in agencies:
        code = str(ag_row["code"]).upper()
        ag_tasks = [t for t in tasks if str(t.get("agency_id") or "UBND").upper() == code]
        ag_done = sum(
            1
            for t in ag_tasks
            if t.get("status") == "hoan_thanh" or t.get("workflow_stage") == "da_xong"
        )
        ag_over = sum(
            1
            for t in ag_tasks
            if t.get("status") != "hoan_thanh"
            and t.get("workflow_stage") != "da_xong"
            and str(t.get("due_date") or "")[:10]
            and str(t.get("due_date") or "")[:10] < today_iso
        )
        agency_matrix.append(
            {
                "agency_id": code,
                "agency_name": ag_row["name"],
                "total_tasks": len(ag_tasks),
                "completed_tasks": ag_done,
                "overdue_tasks": ag_over,
                "sla_pct": _safe_pct(len(ag_tasks) - ag_over, len(ag_tasks), 100.0),
            }
        )

    department_matrix = []
    for dp in depts:
        did = str(dp["id"]).upper()
        dp_tasks = [t for t in tasks if str(t.get("department_id") or "").upper() == did]
        dp_done = sum(
            1
            for t in dp_tasks
            if t.get("status") == "hoan_thanh" or t.get("workflow_stage") == "da_xong"
        )
        dp_over = sum(
            1
            for t in dp_tasks
            if t.get("status") != "hoan_thanh"
            and t.get("workflow_stage") != "da_xong"
            and str(t.get("due_date") or "")[:10]
            and str(t.get("due_date") or "")[:10] < today_iso
        )
        department_matrix.append(
            {
                "department_id": did,
                "department_name": dp["name"],
                "agency_id": dp.get("agency_id") or "UBND",
                "total_tasks": len(dp_tasks),
                "completed_tasks": dp_done,
                "overdue_tasks": dp_over,
                "sla_pct": _safe_pct(len(dp_tasks) - dp_over, len(dp_tasks), 100.0),
            }
        )

    live_alerts: list[dict[str, str]] = []
    if overdue_count > 0:
        live_alerts.append(
            {
                "severity": "cao",
                "title": f"Có {overdue_count} nhiệm vụ đã quá hạn xử lý",
                "href": "/van-ban/cong-viec?tab=can_lam",
            }
        )
    urgent_fb = [f for f in open_fb_list if f.get("severity") in {"khan", "cao"}]
    if urgent_fb:
        live_alerts.append(
            {
                "severity": "khan",
                "title": f"{len(urgent_fb)} điểm nóng phản ánh hiện trường mức Khẩn/Cao đang mở",
                "href": "/admin/phan-anh",
            }
        )

    top_officers = sorted(
        officers, key=lambda o: (o["active_tasks"], o["overdue_tasks"]), reverse=True
    )[:6]

    return {
        "period": period,
        "commune_name": actor.commune_name,
        "ai_briefing": _synthesize_executive_briefing(
            actor.commune_name, total_intake, sla_rate, overdue_count, open_fb_count
        ),
        "live_alerts": live_alerts,
        "north_star_kpis": north_star_kpis,
        "hotspots": feedbacks,
        "sla_trend_30d": sla_trend_30d,
        "pipeline_funnel": pipeline_funnel,
        "field_volume": field_volume,
        "status_distribution": status_distribution,
        "agency_matrix": agency_matrix,
        "department_matrix": department_matrix,
        "top_workload_officers": top_officers,
        "trending_feedbacks": open_fb_list[:6],
        "upcoming_meetings": meetings[:6],
    }


@router.post("/trung-tam/ai-briefing")
def refresh_ai_executive_briefing(
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    snap = get_command_center_snapshot(period="30d", actor=actor)
    base_briefing = snap["ai_briefing"]
    llm_res = generate_llm_text(
        system_instruction=(
            "Bạn là Trợ lý Điều hành Chủ tịch UBND Phường. Hãy tóm tắt 3 câu ngắn gọn, sắc bén về tình hình giải quyết hồ sơ, công việc quá hạn và phản ánh dân sinh."
        ),
        user_input=base_briefing,
        temperature=0.2,
        db_path=actor.db_path,
    )
    return {
        "briefing": llm_res.text.strip() if llm_res.text else base_briefing,
        "model_used": llm_res.model_used or "",
    }


@router.get("/phan-anh")
def list_citizen_feedbacks(actor: ActorContext = Depends(get_actor)) -> dict[str, Any]:
    with get_conn(actor.db_path) as conn:
        if _is_ward_admin(actor):
            rows = conn.execute("SELECT * FROM citizen_feedbacks ORDER BY id DESC").fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM citizen_feedbacks WHERE upper(agency_id) = ? ORDER BY id DESC",
                (actor.agency_id.upper(),),
            ).fetchall()
    return {"feedbacks": [dict(r) for r in rows]}


@router.post("/phan-anh", status_code=201)
def create_citizen_feedback(
    req: CitizenFeedbackCreateRequest,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    now = utc_now_iso()
    with get_conn(actor.db_path) as conn:
        cnt = conn.execute("SELECT COUNT(*) AS c FROM citizen_feedbacks").fetchone()["c"]
        code = f"PA-2026-{int(cnt) + 10:02d}"
        cur = conn.execute(
            """
            INSERT INTO citizen_feedbacks(
                code, title, neighborhood, field_code, severity, status,
                svg_x, svg_y, agency_id, department_id, satisfaction_score, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, 'dang_xu_ly', ?, ?, ?, ?, NULL, ?, ?)
            """,
            (
                code,
                req.title.strip(),
                req.neighborhood.strip(),
                req.field_code.strip().upper(),
                req.severity,
                float(req.svg_x),
                float(req.svg_y),
                actor.agency_id.upper(),
                req.department_id.strip().upper(),
                now,
                now,
            ),
        )
        fb_id = int(cur.lastrowid)
        conn.commit()
        created = dict(
            conn.execute("SELECT * FROM citizen_feedbacks WHERE id = ?", (fb_id,)).fetchone()
        )
    return {"feedback": created}


@router.patch("/phan-anh/{fb_id}")
def patch_citizen_feedback(
    fb_id: int,
    req: CitizenFeedbackPatchRequest,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    if not _is_ward_admin(actor) and actor.rbac_role not in {"agency_leader", "dept_head"}:
        raise HTTPException(
            status_code=403,
            detail="Chỉ Lãnh đạo cơ quan, Trưởng phòng hoặc Quản trị viên mới được cập nhật trạng thái phản ánh hiện trường.",
        )
    now = utc_now_iso()
    with get_conn(actor.db_path) as conn:
        row = conn.execute("SELECT * FROM citizen_feedbacks WHERE id = ?", (fb_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Không tìm thấy phản ánh hiện trường.")
        cur = dict(row)
        if not _is_ward_admin(actor) and str(cur.get("agency_id") or "UBND").upper() != actor.agency_id.upper():
            raise HTTPException(
                status_code=403,
                detail="Không được cập nhật phản ánh thuộc cơ quan khác.",
            )
        conn.execute(
            """
            UPDATE citizen_feedbacks
            SET status = ?, severity = ?, satisfaction_score = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                req.status if req.status is not None else cur["status"],
                req.severity if req.severity is not None else cur["severity"],
                req.satisfaction_score
                if req.satisfaction_score is not None
                else cur["satisfaction_score"],
                now,
                fb_id,
            ),
        )
        conn.commit()
        updated = dict(
            conn.execute("SELECT * FROM citizen_feedbacks WHERE id = ?", (fb_id,)).fetchone()
        )
    return {"feedback": updated}


@router.post("/phan-anh/{fb_id}/assign", status_code=201)
def assign_citizen_feedback_task(
    fb_id: int,
    req: CitizenFeedbackAssignRequest,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    if not _is_ward_admin(actor) and actor.rbac_role not in {"agency_leader", "dept_head"}:
        raise HTTPException(
            status_code=403,
            detail="Chỉ Lãnh đạo cơ quan, Trưởng phòng hoặc Quản trị viên mới được giao nhiệm vụ xử lý phản ánh hiện trường.",
        )

    now = utc_now_iso()
    assignee_email = req.assignee_email.strip().lower()
    with get_conn(actor.db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM citizen_feedbacks WHERE id = ?", (fb_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Không tìm thấy phản ánh hiện trường.")
        fb = dict(row)
        fb_agency = str(fb.get("agency_id") or "UBND").upper()
        if not _is_ward_admin(actor) and fb_agency != actor.agency_id.upper():
            raise HTTPException(
                status_code=403,
                detail="Không được giao việc đối với phản ánh thuộc cơ quan khác.",
            )

        if fb.get("task_id") is not None:
            raise HTTPException(status_code=409, detail="Phản ánh đã được giao xử lý.")
        u_row = conn.execute(
            "SELECT full_name, department_id, agency_id FROM users_rbac WHERE lower(email) = ? AND active = 1",
            (assignee_email,),
        ).fetchone()
        target_dept = (
            req.department_id.strip().upper()
            or (str(u_row["department_id"]).upper() if u_row else str(fb.get("department_id") or "NNMT").upper())
        )
        if actor.rbac_role == "dept_head" and not _is_ward_admin(actor) and target_dept != actor.department_id.upper():
            raise HTTPException(
                status_code=403,
                detail="Trưởng phòng chỉ được giao xử lý phản ánh trong phạm vi bộ phận phụ trách.",
            )

        assignee_display = f"{u_row['full_name']} ({assignee_email})" if u_row else assignee_email
        sev = str(fb.get("severity") or "trung_binh")
        sla_days = 1 if sev == "khan" else 2 if sev == "cao" else 5
        use_due = req.due_date.strip() or (date.today() + timedelta(days=sla_days)).isoformat()
        task_prio = "cao" if sev in {"khan", "cao"} else sev
        task_urg = "khan" if sev == "khan" else "thuong"

        t_cur = conn.execute(
            """
            INSERT INTO tasks(
                title, description, department_id, assignee, due_date, priority, status,
                progress, ref_doc_number, reminder_count, created_at, updated_at,
                agency_id, workflow_stage, my_role, urgency, coordinators_json, needs_reply_doc, incoming_doc_id
            ) VALUES (?, ?, ?, ?, ?, ?, 'cho_xu_ly', 0, ?, 0, ?, ?, ?, 'moi_giao', 'chu_tri', ?, '[]', 0, NULL)
            """,
            (
                f"Xử lý phản ánh {fb['code']}: {fb['title'][:180]}",
                req.note.strip() or f"Xử lý phản ánh hiện trường {fb['code']} tại {fb['neighborhood']}.",
                target_dept,
                assignee_display,
                use_due,
                task_prio,
                str(fb["code"]),
                now,
                now,
                fb_agency,
                task_urg,
            ),
        )
        task_id = int(t_cur.lastrowid)

        conn.execute(
            """
            UPDATE citizen_feedbacks
            SET task_id = ?, department_id = ?, status = 'dang_xu_ly', updated_at = ?
            WHERE id = ?
            """,
            (task_id, target_dept, now, fb_id),
        )
        conn.execute(
            """
            INSERT INTO notifications(recipient_email, agency_id, title, body, link_href, category, is_read, created_at)
            VALUES (?, ?, ?, ?, '/van-ban/cong-viec?tab=can_lam', 'cong_viec', 0, ?)
            """,
            (
                assignee_email,
                fb_agency,
                f"Giao xử lý phản ánh hiện trường {fb['code']}",
                f"{fb['title']} ({fb['neighborhood']} — Hạn SLA: {use_due})",
                now,
            ),
        )
        conn.commit()
        updated_fb = dict(conn.execute("SELECT * FROM citizen_feedbacks WHERE id = ?", (fb_id,)).fetchone())
        created_task = dict(conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone())

    log_audit(
        actor.email,
        actor.department_id,
        "PHAN_ANH",
        "ASSIGN_FEEDBACK",
        f"Giao phản ánh {fb['code']} -> công việc #{task_id} cho {assignee_email}",
        actor.db_path,
    )
    return {"feedback": updated_fb, "task": created_task}


@router.get("/lich-hop")
def list_ward_meetings(actor: ActorContext = Depends(get_actor)) -> dict[str, Any]:
    with get_conn(actor.db_path) as conn:
        if _is_ward_admin(actor):
            rows = conn.execute("SELECT * FROM ward_meetings ORDER BY starts_at ASC").fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM ward_meetings WHERE upper(agency_id) = ? ORDER BY starts_at ASC",
                (actor.agency_id.upper(),),
            ).fetchall()
    return {"meetings": [dict(r) for r in rows]}


@router.post("/lich-hop", status_code=201)
def create_ward_meeting(
    req: WardMeetingCreateRequest,
    actor: ActorContext = Depends(get_actor),
) -> dict[str, Any]:
    try:
        datetime.fromisoformat(req.starts_at)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Thời gian họp không hợp lệ.") from exc
    now = utc_now_iso()
    with get_conn(actor.db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO ward_meetings(
                title, host_name, room_name, agency_id, starts_at, urgency_bucket, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, 'sap_dien_ra', ?)
            """,
            (
                req.title.strip(),
                req.host_name.strip(),
                req.room_name.strip(),
                actor.agency_id.upper(),
                req.starts_at.strip(),
                req.urgency_bucket,
                now,
            ),
        )
        mt_id = int(cur.lastrowid)
        conn.commit()
        created = dict(
            conn.execute("SELECT * FROM ward_meetings WHERE id = ?", (mt_id,)).fetchone()
        )
    return {"meeting": created}
