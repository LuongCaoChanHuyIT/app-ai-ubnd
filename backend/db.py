from __future__ import annotations

import contextlib
import copy
import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Mapping
from urllib.parse import quote_plus

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "data" / "ubnd_ai.db"
DEFAULT_DEMO_PASSWORD = os.environ.get("UBND_DEMO_PASSWORD", "Ubnd@2026")
PBKDF2_ITERATIONS = 120_000


def hash_password(plain: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        plain.encode("utf-8"),
        bytes.fromhex(salt),
        PBKDF2_ITERATIONS,
    ).hex()
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${dk}"


def verify_password(plain: str, stored_hash: str) -> bool:
    if not plain or not stored_hash:
        return False
    parts = stored_hash.split("$")
    if len(parts) != 4 or parts[0] != "pbkdf2_sha256":
        return False
    try:
        iterations = int(parts[1])
        salt_bytes = bytes.fromhex(parts[2])
        expected_hex = parts[3]
    except ValueError:
        return False
    computed_hex = hashlib.pbkdf2_hmac(
        "sha256",
        plain.encode("utf-8"),
        salt_bytes,
        iterations,
    ).hex()
    return hmac.compare_digest(computed_hex, expected_hex)


CANONICAL_RBAC_ROLES: tuple[str, ...] = (
    "super_admin",
    "ward_admin",
    "agency_leader",
    "dept_head",
    "clerk",
    "specialist",
)


def resolve_canonical_rbac_role(legacy_role: str, explicit_rbac_role: str = "") -> str:
    explicit = (explicit_rbac_role or "").strip().lower()
    if explicit in CANONICAL_RBAC_ROLES:
        return explicit
    if (legacy_role or "").strip().lower() == "owner":
        return "super_admin"
    return "specialist"


def serialize_rbac_user(row: Mapping[str, Any]) -> dict[str, Any]:
    d = dict(row)
    legacy_role = str(d.get("role") or "officer")
    rbac_role = resolve_canonical_rbac_role(legacy_role, str(d.get("rbac_role") or ""))
    is_admin = legacy_role == "owner" or rbac_role in {"super_admin", "ward_admin"}
    agency_id = str(d.get("agency_id") or "UBND").strip().upper() or "UBND"
    return {
        "id": d["id"],
        "email": d["email"],
        "full_name": d["full_name"],
        "position": d["position"],
        "role": legacy_role,
        "rbac_role": rbac_role,
        "agency_id": agency_id,
        "staff_code": str(d.get("staff_code") or ""),
        "phone": str(d.get("phone") or ""),
        "department_id": d["department_id"],
        "private_repo_access": True if is_admin else bool(d.get("private_repo_access")),
        "can_manage_docs": True if is_admin else bool(d.get("can_manage_docs")),
        "can_approve_doc_requests": (
            True if is_admin else bool(d.get("can_approve_doc_requests"))
        ),
        "can_manage_tasks": True if is_admin else bool(d.get("can_manage_tasks", 1)),
        "two_fa_enabled": False,
        "telegram_linked": bool(d.get("telegram_linked", 0)),
        "telegram_handle": str(d.get("telegram_handle") or ""),
        "home_launcher_mode": bool(d.get("home_launcher_mode", 0)),
        "last_login_at": str(d.get("last_login_at") or ""),
        "active": bool(d.get("active", 1)),
        "created_at": d.get("created_at", ""),
    }


def _default_source_url(doc_number: str, tier: str) -> str:
    if tier == "kho_rieng":
        return ""
    kw = quote_plus((doc_number or "").strip())
    if tier == "trung_uong":
        return f"https://vbpl.vn/tw/Pages/vbpq-timkiem.aspx?Keyword={kw}"
    return f"https://vbpl.vn/Pages/vbpq-timkiem.aspx?Keyword={kw}"


def serialize_official_doc(row: Mapping[str, Any]) -> dict[str, Any]:
    data = dict(row)
    data.pop("attachment_blob", None)
    att_name = str(data.get("attachment_filename") or "")
    att_mime = str(data.get("attachment_mime") or "")
    att_size = int(data.get("attachment_size") or 0)
    data["source_url"] = str(data.get("source_url") or "")
    data["attachment_filename"] = att_name
    data["attachment_mime"] = att_mime
    data["attachment_size"] = att_size
    data["has_attachment"] = bool(att_name)
    return data


def _ensure_column(
    conn: sqlite3.Connection, table_name: str, col_name: str, col_ddl: str
) -> None:
    cols = {
        str(r["name"])
        for r in conn.execute(f"PRAGMA table_info({table_name})").fetchall()
    }
    if col_name not in cols:
        conn.execute(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_ddl}")


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_db_path() -> Path:
    env_path = os.environ.get("UBND_DB_PATH")
    if env_path:
        return Path(env_path).resolve()
    return DEFAULT_DB_PATH


@contextlib.contextmanager
def get_conn(db_path: Path | str | None = None) -> Iterator[sqlite3.Connection]:
    resolved = Path(db_path).resolve() if db_path else get_db_path()
    resolved.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(resolved), timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 15000;")
    conn.execute("PRAGMA journal_mode = WAL;")
    try:
        yield conn
    finally:
        conn.close()


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS tenant_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS departments (
    id TEXT PRIMARY KEY,
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    scope_summary TEXT NOT NULL,
    instruction TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS official_documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_number TEXT NOT NULL,
    title TEXT NOT NULL,
    doc_type TEXT NOT NULL,
    tier TEXT NOT NULL,
    department_id TEXT NOT NULL,
    issuer TEXT NOT NULL,
    issued_date TEXT NOT NULL,
    status TEXT NOT NULL,
    summary TEXT NOT NULL,
    content TEXT NOT NULL,
    source_url TEXT NOT NULL DEFAULT '',
    attachment_filename TEXT NOT NULL DEFAULT '',
    attachment_mime TEXT NOT NULL DEFAULT '',
    attachment_size INTEGER NOT NULL DEFAULT 0,
    attachment_blob BLOB,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS doc_update_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_number TEXT NOT NULL,
    title TEXT NOT NULL,
    tier TEXT NOT NULL,
    department_id TEXT NOT NULL,
    reason TEXT NOT NULL,
    requested_by TEXT NOT NULL,
    status TEXT NOT NULL,
    agency_id TEXT NOT NULL DEFAULT 'UBND',
    replaces_doc_number TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    department_id TEXT NOT NULL,
    assignee TEXT NOT NULL,
    due_date TEXT NOT NULL,
    priority TEXT NOT NULL,
    status TEXT NOT NULL,
    progress INTEGER NOT NULL DEFAULT 0,
    ref_doc_number TEXT NOT NULL DEFAULT '',
    reminder_count INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users_rbac (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL UNIQUE,
    full_name TEXT NOT NULL,
    position TEXT NOT NULL,
    role TEXT NOT NULL,
    department_id TEXT NOT NULL,
    private_repo_access INTEGER NOT NULL DEFAULT 1,
    can_manage_docs INTEGER NOT NULL DEFAULT 0,
    can_approve_doc_requests INTEGER NOT NULL DEFAULT 0,
    can_manage_tasks INTEGER NOT NULL DEFAULT 1,
    password_hash TEXT NOT NULL DEFAULT '',
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS api_connectors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    provider TEXT NOT NULL,
    base_url TEXT NOT NULL,
    model_name TEXT NOT NULL,
    api_key TEXT NOT NULL DEFAULT '',
    active INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor_email TEXT NOT NULL,
    department_id TEXT NOT NULL,
    module_code TEXT NOT NULL,
    action TEXT NOT NULL,
    detail TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cloned_tenants (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    commune_name TEXT NOT NULL,
    admin_email TEXT NOT NULL,
    db_path TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ward_profile (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    unit_type TEXT NOT NULL DEFAULT 'Phường',
    province_name TEXT NOT NULL DEFAULT 'TP. Hồ Chí Minh',
    address TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'hoat_dong',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS agencies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    short_name TEXT NOT NULL,
    name TEXT NOT NULL,
    is_default INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'hoat_dong',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS admin_fields (
    code TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    department_id TEXT NOT NULL DEFAULT 'VP',
    description TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'dang_dung',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    recipient_email TEXT NOT NULL,
    agency_id TEXT NOT NULL DEFAULT 'UBND',
    title TEXT NOT NULL,
    body TEXT NOT NULL DEFAULT '',
    link_href TEXT NOT NULL DEFAULT '/van-ban/cong-viec',
    category TEXT NOT NULL DEFAULT 'cong_viec',
    is_read INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS conversations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    public_id TEXT NOT NULL UNIQUE,
    actor_email TEXT NOT NULL,
    agency_id TEXT NOT NULL DEFAULT 'UBND',
    department_id TEXT NOT NULL DEFAULT 'VP',
    title TEXT NOT NULL,
    mode TEXT NOT NULL DEFAULT 'nghiep_vu',
    pinned INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS conversation_files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL,
    filename TEXT NOT NULL,
    mime_type TEXT NOT NULL DEFAULT 'application/octet-stream',
    size_bytes INTEGER NOT NULL DEFAULT 0,
    security_level TEXT NOT NULL DEFAULT 'thuong',
    extracted_text TEXT NOT NULL DEFAULT '',
    doc_profile_json TEXT NOT NULL DEFAULT '{}',
    toc_segments_json TEXT NOT NULL DEFAULT '[]',
    warnings_json TEXT NOT NULL DEFAULT '[]',
    tables_json TEXT NOT NULL DEFAULT '[]',
    file_blob BLOB,
    created_at TEXT NOT NULL,
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS conversation_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    mode TEXT NOT NULL DEFAULT 'nghiep_vu',
    model_used TEXT NOT NULL DEFAULT '',
    citations_json TEXT NOT NULL DEFAULT '[]',
    tool_steps_json TEXT NOT NULL DEFAULT '[]',
    attachment_ids_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS message_feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    message_id INTEGER NOT NULL,
    actor_email TEXT NOT NULL,
    rating TEXT NOT NULL,
    comment TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    FOREIGN KEY (message_id) REFERENCES conversation_messages(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS chat_artifacts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    artifact_id TEXT NOT NULL UNIQUE,
    conversation_id INTEGER NOT NULL,
    message_id INTEGER,
    owner_email TEXT NOT NULL,
    agency_id TEXT NOT NULL DEFAULT 'UBND',
    doc_type TEXT NOT NULL DEFAULT 'Công văn',
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    html_preview TEXT NOT NULL DEFAULT '',
    sources_json TEXT NOT NULL DEFAULT '[]',
    version_no INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS ai_notebooks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    owner_email TEXT NOT NULL,
    agency_id TEXT NOT NULL DEFAULT 'UBND',
    department_id TEXT NOT NULL DEFAULT 'VP',
    is_shared INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS notebook_sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    notebook_id INTEGER NOT NULL,
    filename TEXT NOT NULL,
    mime_type TEXT NOT NULL DEFAULT 'text/plain',
    size_bytes INTEGER NOT NULL DEFAULT 0,
    extracted_text TEXT NOT NULL DEFAULT '',
    doc_profile_json TEXT NOT NULL DEFAULT '{}',
    toc_segments_json TEXT NOT NULL DEFAULT '[]',
    warnings_json TEXT NOT NULL DEFAULT '[]',
    table_count INTEGER NOT NULL DEFAULT 0,
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    FOREIGN KEY (notebook_id) REFERENCES ai_notebooks(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS notebook_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    notebook_id INTEGER NOT NULL,
    actor_email TEXT NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    citations_json TEXT NOT NULL DEFAULT '[]',
    tool_steps_json TEXT NOT NULL DEFAULT '[]',
    model_used TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    FOREIGN KEY (notebook_id) REFERENCES ai_notebooks(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS kb_folders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    parent_id INTEGER,
    name TEXT NOT NULL,
    agency_id TEXT NOT NULL DEFAULT 'UBND',
    department_id TEXT NOT NULL DEFAULT 'ALL',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS extracted_tables (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id INTEGER,
    agency_id TEXT NOT NULL DEFAULT 'UBND',
    department_id TEXT NOT NULL DEFAULT 'VP',
    source_title TEXT NOT NULL,
    sheet_name TEXT NOT NULL DEFAULT 'Sheet1',
    headers_json TEXT NOT NULL DEFAULT '[]',
    rows_json TEXT NOT NULL DEFAULT '[]',
    has_cumulative_warning INTEGER NOT NULL DEFAULT 0,
    warning_detail TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS incoming_documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    arrival_number INTEGER NOT NULL,
    doc_number TEXT NOT NULL,
    issued_date TEXT NOT NULL,
    received_date TEXT NOT NULL,
    doc_type TEXT NOT NULL DEFAULT 'Công văn',
    issuer TEXT NOT NULL,
    field_code TEXT NOT NULL DEFAULT 'HC',
    title TEXT NOT NULL,
    urgency TEXT NOT NULL DEFAULT 'thuong',
    security_level TEXT NOT NULL DEFAULT 'thuong',
    signer TEXT NOT NULL DEFAULT '',
    due_date TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'tiep_nhan',
    agency_id TEXT NOT NULL DEFAULT 'UBND',
    department_id TEXT NOT NULL DEFAULT 'VP',
    assigned_to TEXT NOT NULL DEFAULT '',
    extracted_text TEXT NOT NULL DEFAULT '',
    attachments_json TEXT NOT NULL DEFAULT '[]',
    created_by TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS outgoing_documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    issue_number TEXT NOT NULL DEFAULT '',
    doc_type TEXT NOT NULL DEFAULT 'Công văn',
    title TEXT NOT NULL,
    recipient TEXT NOT NULL DEFAULT '',
    urgency TEXT NOT NULL DEFAULT 'thuong',
    security_level TEXT NOT NULL DEFAULT 'thuong',
    signer TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'du_thao',
    content TEXT NOT NULL DEFAULT '',
    agency_id TEXT NOT NULL DEFAULT 'UBND',
    department_id TEXT NOT NULL DEFAULT 'VP',
    incoming_doc_id INTEGER,
    task_id INTEGER,
    created_by TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS draft_documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_slug TEXT NOT NULL,
    doc_type TEXT NOT NULL,
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    agency_id TEXT NOT NULL DEFAULT 'UBND',
    department_id TEXT NOT NULL DEFAULT 'VP',
    owner_email TEXT NOT NULL,
    incoming_doc_id INTEGER,
    outgoing_doc_id INTEGER,
    task_id INTEGER,
    audit_score INTEGER NOT NULL DEFAULT 100,
    status TEXT NOT NULL DEFAULT 'da_luu',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS socio_economic_indicators (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    group_slug TEXT NOT NULL,
    group_title TEXT NOT NULL,
    name TEXT NOT NULL,
    target_text TEXT NOT NULL,
    actual_text TEXT NOT NULL,
    progress_pct REAL NOT NULL DEFAULT 0.0,
    status TEXT NOT NULL DEFAULT 'dang_thuc_hien',
    is_hero INTEGER NOT NULL DEFAULT 0,
    city_value_text TEXT NOT NULL DEFAULT '',
    ward_share_text TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS citizen_feedbacks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    neighborhood TEXT NOT NULL,
    field_code TEXT NOT NULL DEFAULT 'DT',
    severity TEXT NOT NULL DEFAULT 'trung_binh',
    status TEXT NOT NULL DEFAULT 'dang_xu_ly',
    svg_x REAL NOT NULL DEFAULT 50.0,
    svg_y REAL NOT NULL DEFAULT 50.0,
    agency_id TEXT NOT NULL DEFAULT 'UBND',
    department_id TEXT NOT NULL DEFAULT 'NNMT',
    satisfaction_score INTEGER,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ward_meetings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    host_name TEXT NOT NULL,
    room_name TEXT NOT NULL,
    agency_id TEXT NOT NULL DEFAULT 'UBND',
    starts_at TEXT NOT NULL,
    urgency_bucket TEXT NOT NULL DEFAULT 'hom_nay',
    status TEXT NOT NULL DEFAULT 'sap_dien_ra',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS task_extension_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL,
    requester_email TEXT NOT NULL,
    old_due_date TEXT NOT NULL DEFAULT '',
    new_due_date TEXT NOT NULL,
    reason TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'cho_duyet',
    reviewer_email TEXT NOT NULL DEFAULT '',
    review_note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    decided_at TEXT NOT NULL DEFAULT '',
    FOREIGN KEY (task_id) REFERENCES tasks(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS document_comments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_kind TEXT NOT NULL,
    doc_id INTEGER NOT NULL,
    author_email TEXT NOT NULL,
    author_name TEXT NOT NULL DEFAULT '',
    body TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS document_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_kind TEXT NOT NULL,
    doc_id INTEGER NOT NULL,
    actor_email TEXT NOT NULL,
    actor_name TEXT NOT NULL DEFAULT '',
    action TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
"""


def _build_seed_documents(commune_name: str, now: str) -> list[tuple[Any, ...]]:
    """Return 36 substantive commune-level legal & internal documents across VP (10), KT (8), VHXH (8), NNMT (10)."""
    return [
        # =====================================================================
        # PHÒNG VP — VĂN PHÒNG HĐND & UBND (10 văn bản: 8 chính thức + 2 kho_rieng)
        # =====================================================================
        (
            "72/2025/QH15",
            "Luật Tổ chức chính quyền địa phương",
            "Luật",
            "trung_uong",
            "VP",
            "Quốc hội",
            "2025-06-16",
            "con_hieu_luc",
            "Phân định rõ nhiệm vụ, quyền hạn giữa tập thể HĐND cấp xã, tập thể UBND cấp xã và cá nhân Chủ tịch UBND cấp xã.",
            (
                "1. Thẩm quyền tập thể HĐND cấp xã: ban hành Nghị quyết về kế hoạch phát triển kinh tế - xã hội hằng năm, "
                "quyết định dự toán thu - chi và phân bổ ngân sách cấp xã, phê chuẩn quyết toán ngân sách xã, giám sát hoạt động của UBND cùng cấp. "
                "2. Thẩm quyền tập thể UBND cấp xã: thảo luận tập thể và quyết định theo đa số đối với Quy chế làm việc của UBND xã, "
                "kế hoạch phát triển kinh tế - xã hội, dự toán ngân sách trình HĐND xã, các biện pháp quản lý hành chính nhà nước và đề án lớn trên địa bàn "
                "(văn bản ký thay mặt tập thể ghi 'TM. ỦY BAN NHÂN DÂN'). "
                "3. Thẩm quyền cá nhân Chủ tịch UBND cấp xã: lãnh đạo, điều hành công việc của UBND; quyết định xử phạt vi phạm hành chính, "
                "giải quyết khiếu nại lần đầu, giải quyết tố cáo đối với cán bộ công chức thuộc quyền quản lý, quyết định tặng danh hiệu Gia đình văn hóa, "
                "thành lập các tổ kiểm tra/hội đồng tư vấn/hội đồng hòa giải và áp dụng biện pháp bảo vệ trẻ em khẩn cấp "
                "(văn bản ký trực tiếp ghi chức danh 'CHỦ TỊCH', không ghi 'TM. ỦY BAN NHÂN DÂN')."
            ),
            now,
        ),
        (
            "30/2020/NĐ-CP",
            "Nghị định về công tác văn thư",
            "Nghị định",
            "trung_uong",
            "VP",
            "Chính phủ",
            "2020-03-05",
            "con_hieu_luc",
            "Quy định chuẩn thể thức, kỹ thuật trình bày văn bản hành chính (Điều 8–13), Phụ lục I chữ viết tắt ký hiệu, thẩm quyền ký và Nơi nhận.",
            (
                "Điều 8–13 quy định 09 thành phần thể thức văn bản hành chính: (1) Quốc hiệu và Tiêu ngữ; (2) Tên cơ quan, tổ chức ban hành văn bản; "
                "(3) Số, ký hiệu của văn bản; (4) Địa danh và thời gian ban hành văn bản (ngày dưới 10 và tháng 1, 2 ghi thêm số 0 phía trước); "
                "(5) Tên loại và trích yếu nội dung văn bản; (6) Nội dung văn bản; (7) Chức vụ, họ tên và chữ ký của người có thẩm quyền; "
                "(8) Dấu, chữ ký số của cơ quan; (9) Nơi nhận. "
                "Phụ lục I quy định chữ viết tắt tên loại văn bản có tên loại: Quyết định (QĐ-UBND), Kế hoạch (KH-UBND), Báo cáo (BC-UBND), "
                "Thông báo (TB-UBND), Tờ trình (TTr-UBND); riêng Kế hoạch và Báo cáo ghi trực tiếp trích yếu dưới tên loại văn bản, KHÔNG ghi cụm từ 'Về việc'. "
                "Công văn là văn bản hành chính không có tên loại, ký hiệu ghi Số: .../UBND-VP (hoặc mã phòng soạn thảo KT, VHXH, NNMT) và trích yếu ghi 'V/v ...'. "
                "Quy tắc ký: làm việc theo chế độ tập thể ghi 'TM. ỦY BAN NHÂN DÂN / CHỦ TỊCH' (hoặc KT. CHỦ TỊCH / PHÓ CHỦ TỊCH); "
                "thẩm quyền riêng người đứng đầu ghi 'CHỦ TỊCH'. Nơi nhận không liệt kê lại chính chức danh người trực tiếp ký và kết thúc bằng 'Lưu: VT, [Đơn vị soạn thảo].'."
            ),
            now,
        ),
        (
            "60/2014/QH13",
            "Luật Hộ tịch (kèm quy định chi tiết thi hành tại Nghị định 123/2015/NĐ-CP)",
            "Luật",
            "trung_uong",
            "VP",
            "Quốc hội",
            "2014-11-20",
            "con_hieu_luc",
            "Quy định thẩm quyền, trình tự đăng ký khai sinh, kết hôn, khai tử, nhận cha mẹ con và cấp Giấy xác nhận tình trạng hôn nhân tại UBND cấp xã.",
            (
                "UBND cấp xã nơi cư trú của công dân thực hiện đăng ký khai sinh (giải quyết ngay trong ngày tiếp nhận đủ hồ sơ hợp lệ), "
                "đăng ký kết hôn (hai bên nam, nữ phải có mặt trực tiếp ký vào Sổ đăng ký kết hôn và Giấy chứng nhận kết hôn), đăng ký khai tử, "
                "đăng ký nhận cha, mẹ, con không có yếu tố nước ngoài và thay đổi, cải chính hộ tịch cho người chưa đủ 14 tuổi. "
                "Theo Nghị định 123/2015/NĐ-CP, thủ tục cấp Giấy xác nhận tình trạng hôn nhân giải quyết trong thời hạn 03 ngày làm việc kể từ ngày nhận đủ hồ sơ; "
                "trường hợp công dân đã từng cư trú tại nhiều nơi khác nhau cần gửi văn bản xác minh thì thời hạn giải quyết không quá 20 ngày."
            ),
            now,
        ),
        (
            "42/2013/QH13",
            "Luật Tiếp công dân",
            "Luật",
            "trung_uong",
            "VP",
            "Quốc hội",
            "2013-11-25",
            "con_hieu_luc",
            "Quy định trách nhiệm tổ chức tiếp công dân thường xuyên và lịch tiếp công dân định kỳ hằng tuần của Chủ tịch UBND cấp xã.",
            (
                "Điều 15 Luật Tiếp công dân quy định việc tiếp công dân tại cấp xã được thực hiện tại trụ sở UBND cấp xã. "
                "Chủ tịch UBND cấp xã trực tiếp phụ trách công tác tiếp công dân tại địa phương: phân công công chức Văn phòng - Thống kê / Tư pháp thường trực tiếp công dân, "
                "niêm yết công khai nội quy và lịch tiếp công dân; Chủ tịch UBND cấp xã phải trực tiếp tiếp công dân định kỳ ít nhất 01 ngày trong 01 tuần "
                "và tiếp công dân đột xuất trong trường hợp vụ việc gay gắt, phức tạp, có nhiều người tham gia hoặc có nguy cơ ảnh hưởng an ninh, trật tự cơ sở."
            ),
            now,
        ),
        (
            "02/2011/QH13",
            "Luật Khiếu nại",
            "Luật",
            "trung_uong",
            "VP",
            "Quốc hội",
            "2011-11-11",
            "con_hieu_luc",
            "Quy định thẩm quyền Chủ tịch UBND cấp xã giải quyết khiếu nại lần đầu, thời hạn thụ lý 10 ngày và thời hạn giải quyết 30–45 ngày.",
            (
                "Điều 17 Luật Khiếu nại quy định Chủ tịch UBND cấp xã có thẩm quyền giải quyết khiếu nại lần đầu đối với quyết định hành chính, "
                "hành vi hành chính của mình và của người có trách nhiệm do mình quản lý trực tiếp. "
                "Điều 27, Điều 28 quy định thời hạn thụ lý để giải quyết là 10 ngày kể từ ngày nhận được khiếu nại thuộc thẩm quyền; "
                "thời hạn giải quyết khiếu nại lần đầu không quá 30 ngày kể từ ngày thụ lý (đối với vụ việc phức tạp thì không quá 45 ngày; "
                "ở vùng sâu, vùng xa đi lại khó khăn thời hạn không quá 45 ngày, vụ việc phức tạp không quá 60 ngày). "
                "Trước khi ban hành Quyết định giải quyết khiếu nại lần đầu (ký chức danh CHỦ TỊCH), bắt buộc phải tổ chức đối thoại với người khiếu nại và lập biên bản đối thoại."
            ),
            now,
        ),
        (
            "25/2018/QH14",
            "Luật Tố cáo",
            "Luật",
            "trung_uong",
            "VP",
            "Quốc hội",
            "2018-06-12",
            "con_hieu_luc",
            "Quy định thẩm quyền của Chủ tịch UBND cấp xã giải quyết tố cáo hành vi vi phạm pháp luật của cán bộ, công chức cấp xã và bảo vệ người tố cáo.",
            (
                "Điều 13 Luật Tố cáo quy định Chủ tịch UBND cấp xã có thẩm quyền giải quyết tố cáo hành vi vi phạm pháp luật trong việc thực hiện nhiệm vụ, "
                "công vụ của cán bộ, công chức khác do mình quản lý trực tiếp. Thời hạn giải quyết tố cáo không quá 30 ngày kể từ ngày thụ lý tố cáo; "
                "trường hợp vụ việc phức tạp thì có thể gia hạn giải quyết tố cáo một lần nhưng không quá 30 ngày. "
                "UBND và công chức tham mưu phải giữ bí mật tuyệt đối họ tên, địa chỉ, bút tích của người tố cáo theo Chương VI Luật Tố cáo."
            ),
            now,
        ),
        (
            "61/2018/NĐ-CP",
            "Nghị định về thực hiện cơ chế một cửa, một cửa liên thông trong giải quyết thủ tục hành chính (sửa đổi, bổ sung tại Nghị định 107/2021/NĐ-CP)",
            "Nghị định",
            "trung_uong",
            "VP",
            "Chính phủ",
            "2018-04-23",
            "con_hieu_luc",
            "Quy định quy trình tiếp nhận, số hóa hồ sơ, trả kết quả điện tử và tái sử dụng dữ liệu tại Bộ phận Một cửa UBND cấp xã.",
            (
                "Nghị định 61/2018/NĐ-CP và Nghị định 107/2021/NĐ-CP quy định Bộ phận Tiếp nhận và Trả kết quả cấp xã thực hiện kiểm tra tính đầy đủ, "
                "lập Giấy tiếp nhận hồ sơ và hẹn trả kết quả, thực hiện số hóa thành phần hồ sơ và kết quả giải quyết thủ tục hành chính gắn chữ ký số "
                "lưu vào Kho quản lý dữ liệu điện tử của tổ chức, cá nhân; kết nối, khai thác Cơ sở dữ liệu quốc gia về dân cư, không yêu cầu công dân nộp lại "
                "bản sao chứng thực đối với thông tin, giấy tờ đã được xác thực điện tử."
            ),
            now,
        ),
        (
            "23/2015/NĐ-CP",
            "Nghị định về cấp bản sao từ sổ gốc, chứng thực bản sao từ bản chính, chứng thực chữ ký và chứng thực hợp đồng, giao dịch",
            "Nghị định",
            "trung_uong",
            "VP",
            "Chính phủ",
            "2015-02-16",
            "con_hieu_luc",
            "Quy định thẩm quyền và thời hạn chứng thực bản sao, chứng thực chữ ký, chứng thực hợp đồng giao dịch tại UBND cấp xã.",
            (
                "Điều 5 Nghị định 23/2015/NĐ-CP quy định UBND cấp xã có thẩm quyền: chứng thực bản sao từ bản chính các giấy tờ, văn bản do cơ quan có thẩm quyền của Việt Nam cấp bằng tiếng Việt; "
                "chứng thực chữ ký trong các giấy tờ, văn bản (trừ chứng thực chữ ký người dịch thuộc thẩm quyền theo quy định riêng); "
                "chứng thực hợp đồng, giao dịch liên quan đến tài sản là động sản, quyền sử dụng đất, nhà ở và di chúc, văn bản khai nhận/thỏa thuận phân chia di sản. "
                "Chủ tịch, Phó Chủ tịch UBND cấp xã thực hiện ký chứng thực và đóng dấu của UBND cấp xã; thời hạn thực hiện ngay trong ngày tiếp nhận yêu cầu "
                "hoặc trong ngày làm việc tiếp theo nếu tiếp nhận sau 15 giờ."
            ),
            now,
        ),
        (
            "QC-01/2026/UBND-VP",
            f"Quy chế làm việc mẫu của UBND cấp xã và phối hợp liên thông nội bộ ({commune_name})",
            "Quy chế nội bộ",
            "kho_rieng",
            "VP",
            commune_name,
            "2026-09-01",
            "con_hieu_luc",
            "Tài liệu kho riêng Văn phòng HĐND & UBND (mã tham chiếu QC-01/VP-UBND) về chế độ hội họp, trình ký và phối hợp giữa 04 bộ phận.",
            (
                "Quy chế làm việc nội bộ mã QC-01/VP-UBND quy định: các bộ phận chuyên môn (VP, KT, VHXH, NNMT) khi nhận phiếu lấy ý kiến phối hợp liên thông "
                "phải phản hồi bằng văn bản trên hệ thống trong tối đa 02 ngày làm việc; tờ trình kèm dự thảo thuộc thẩm quyền tập thể UBND phải lấy đủ ý kiến thành viên UBND trước khi ban hành."
            ),
            now,
        ),
        (
            "QT-02/2026/UBND-VP",
            f"Quy trình kiểm soát thể thức và thẩm quyền văn bản trước khi trình ký ban hành ({commune_name})",
            "Quy trình nội bộ",
            "kho_rieng",
            "VP",
            commune_name,
            "2026-09-05",
            "con_hieu_luc",
            "Danh mục kiểm tra 05 điểm bắt buộc tại bộ phận Văn thư - Văn phòng trước 15h00 hằng ngày trước khi trình Lãnh đạo UBND ký số.",
            (
                "Mọi dự thảo Quyết định, Kế hoạch, Báo cáo, Tờ trình, Thông báo, Công văn trình Lãnh đạo UBND phải được công chức Văn phòng rà soát: "
                "(1) Đúng ký hiệu Phụ lục I Nghị định 30/2020/NĐ-CP; (2) Không lặp 'Về việc Về việc' và không ghi 'Về việc' trên Báo cáo, Kế hoạch; "
                "(3) Đúng thẩm quyền ký TM. ỦY BAN NHÂN DÂN hay CHỦ TỊCH; (4) Căn cứ pháp lý còn hiệu lực; (5) Đầy đủ Nơi nhận và Lưu: VT."
            ),
            now,
        ),
        # =====================================================================
        # PHÒNG KT — KINH TẾ (8 văn bản: 6 chính thức + 2 kho_rieng)
        # =====================================================================
        (
            "83/2015/QH13",
            "Luật Ngân sách nhà nước (kèm Thông tư 344/2016/TT-BTC quy định quản lý ngân sách xã và các hoạt động tài chính khác của xã, phường, thị trấn)",
            "Luật",
            "trung_uong",
            "KT",
            "Quốc hội & Bộ Tài chính",
            "2015-06-25",
            "con_hieu_luc",
            "Quy định lập dự toán, HĐND xã quyết định phân bổ, chấp hành chi qua Kho bạc Nhà nước và quyết toán, công khai ngân sách cấp xã.",
            (
                "Luật Ngân sách nhà nước số 83/2015/QH13 và Thông tư số 344/2016/TT-BTC của Bộ Tài chính quy định: "
                "UBND cấp xã lập dự toán thu ngân sách nhà nước trên địa bàn, dự toán thu - chi ngân sách xã và phương án phân bổ ngân sách xã trình HĐND cấp xã quyết định trước ngày 31/12 năm trước. "
                "Chủ tịch UBND cấp xã là Chủ tài khoản ngân sách xã (có thể ủy quyền Phó Chủ tịch); công chức Tài chính - Kế toán kiểm soát chứng từ hợp pháp, hợp lệ, "
                "đúng dự toán được giao trước khi lập Giấy rút dự toán gửi Kho bạc Nhà nước; thực hiện công khai dự toán và quyết toán ngân sách xã tại trụ sở UBND và thôn, tổ dân phố."
            ),
            now,
        ),
        (
            "58/2024/QH15",
            "Luật Đầu tư công",
            "Luật",
            "trung_uong",
            "KT",
            "Quốc hội",
            "2024-11-29",
            "con_hieu_luc",
            "Quy định trách nhiệm của UBND cấp xã khi làm chủ đầu tư dự án quy mô nhỏ, nông thôn mới và cơ chế giám sát đầu tư của cộng đồng.",
            (
                "Luật Đầu tư công số 58/2024/QH15 quy định trình tự lập, thẩm định, quyết định chủ trương đầu tư và quyết định đầu tư dự án đầu tư công cấp xã; "
                "khi UBND cấp xã làm chủ đầu tư các dự án cải tạo hạ tầng dân sinh, giao thông ngõ xóm, trường trạm quy mô nhỏ và chương trình mục tiêu quốc gia nông thôn mới, "
                "phải tuân thủ dự toán được duyệt, công khai thông tin dự án tại khu dân cư và tạo điều kiện để Ban Giám sát đầu tư của cộng đồng (do Ủy ban MTTQ Việt Nam cấp xã thành lập) giám sát chất lượng, tiến độ."
            ),
            now,
        ),
        (
            "15/2017/QH14",
            "Luật Quản lý, sử dụng tài sản công (kèm Nghị định 151/2017/NĐ-CP)",
            "Luật",
            "trung_uong",
            "KT",
            "Quốc hội",
            "2017-06-21",
            "con_hieu_luc",
            "Quy định lập hồ sơ, kiểm kê định kỳ hằng năm, bảo dưỡng trụ sở, trang thiết bị và nhà văn hóa thôn, tổ dân phố.",
            (
                "Luật Quản lý, sử dụng tài sản công số 15/2017/QH14 và Nghị định 151/2017/NĐ-CP quy định UBND cấp xã trực tiếp quản lý trụ sở làm việc, máy móc thiết bị, "
                "nhà văn hóa thôn/tổ dân phố, trạm truyền thanh và kết cấu hạ tầng cấp xã; bắt buộc mở sổ theo dõi tài sản công, tính hao mòn và tổ chức kiểm kê thực tế định kỳ chốt số liệu 0h00 ngày 01/01 hằng năm. "
                "Nghiêm cấm tự ý cho thuê mặt bằng trụ sở, nhà văn hóa hoặc thanh lý tài sản công khi chưa có quyết định phê duyệt của cơ quan có thẩm quyền."
            ),
            now,
        ),
        (
            "01/2021/NĐ-CP",
            "Nghị định về đăng ký doanh nghiệp, hộ kinh doanh và phối hợp quản lý chợ dân sinh, tiểu thủ công nghiệp cấp xã",
            "Nghị định",
            "trung_uong",
            "KT",
            "Chính phủ",
            "2021-01-04",
            "con_hieu_luc",
            "Quy định phối hợp hậu kiểm hộ kinh doanh cá thể, sắp xếp trật tự thương mại chợ hạng 3, chợ dân sinh và tiểu thủ công nghiệp tại xã, phường.",
            (
                "Nghị định 01/2021/NĐ-CP và quy định quản lý thương mại cơ sở giao UBND cấp xã phối hợp rà soát tình trạng hoạt động thực tế của hộ kinh doanh cá thể trên địa bàn, "
                "tổ chức quản lý chợ hạng 3 / điểm kinh doanh dân sinh, kiểm tra niêm yết giá, an toàn thực phẩm ngành Công Thương, phòng cháy chữa cháy tại chợ "
                "và khuyến khích phát triển nghề truyền thống, tiểu thủ công nghiệp, sản phẩm OCOP địa phương."
            ),
            now,
        ),
        (
            "38/2019/QH14",
            "Luật Quản lý thuế (quy định về Hội đồng tư vấn thuế xã, phường, thị trấn)",
            "Luật",
            "trung_uong",
            "KT",
            "Quốc hội",
            "2019-06-13",
            "con_hieu_luc",
            "Quy định tổ chức Hội đồng tư vấn thuế cấp xã tư vấn mức thuế khoán hộ kinh doanh và phối hợp thu thuế sử dụng đất phi nông nghiệp.",
            (
                "Điều 28 Luật Quản lý thuế số 38/2019/QH14 quy định Chủ tịch UBND cấp xã phối hợp cơ quan thuế vận hành Hội đồng tư vấn thuế xã, phường, thị trấn "
                "(gồm Lãnh đạo UBND xã, công chức Tài chính - Kế toán, đại diện MTTQ xã, Công an xã, Tổ trưởng dân phố/Trưởng thôn và đại diện hộ kinh doanh) "
                "để tư vấn về doanh thu và mức thuế khoán dự kiến ổn định đầu năm, mức điều chỉnh thuế đối với hộ kinh doanh, cá nhân kinh doanh; "
                "niêm yết công khai thông tin hộ khoán tại trụ sở UBND xã và phối hợp rà soát sổ bộ thu thuế sử dụng đất phi nông nghiệp."
            ),
            now,
        ),
        (
            "85/2019/TT-BTC",
            "Thông tư hướng dẫn về phí và lệ phí thuộc thẩm quyền của HĐND cấp tỉnh và chế độ thu, nộp phí, lệ phí tại Bộ phận Một cửa cấp xã",
            "Thông tư",
            "trung_uong",
            "KT",
            "Bộ Tài chính",
            "2019-11-29",
            "con_hieu_luc",
            "Quy định niêm yết mức thu, xuất biên lai điện tử, miễn lệ phí cho đối tượng chính sách và nộp ngân sách các khoản phí, lệ phí tại cấp xã.",
            (
                "UBND cấp xã thực hiện niêm yết công khai mức thu phí chứng thực, lệ phí hộ tịch tại Bộ phận Một cửa theo Nghị quyết của HĐND cấp tỉnh "
                "và quy định của Bộ Tài chính; thực hiện miễn lệ phí hộ tịch đối với người thuộc gia đình có công với cách mạng, người thuộc hộ nghèo, người khuyết tật "
                "và các trường hợp đăng ký khai sinh, kết hôn, khai tử đúng hạn; xuất biên lai thu phí, lệ phí điện tử và nộp đầy đủ vào Kho bạc Nhà nước theo định kỳ."
            ),
            now,
        ),
        (
            "HD-02/2026/UBND-KT",
            f"Hướng dẫn nội bộ kiểm soát hồ sơ thanh toán, tạm ứng Kho bạc Nhà nước cấp xã ({commune_name})",
            "Hướng dẫn nội bộ",
            "kho_rieng",
            "KT",
            commune_name,
            "2026-09-10",
            "con_hieu_luc",
            "Kho dữ liệu riêng Phòng Kinh tế (mã tham chiếu HD-02/KT-UBND) phục vụ rà soát chứng từ chi thường xuyên và tạm ứng ngân sách xã.",
            (
                "Hướng dẫn nội bộ mã HD-02/KT-UBND quy định hồ sơ đề nghị thanh toán hoặc tạm ứng chi ngân sách xã phải đủ 05 thành phần: "
                "(1) Dự toán/Kế hoạch chi đã được Chủ tịch UBND phê duyệt trong phạm vi dự toán HĐND xã giao; (2) Hợp đồng hoặc bảng báo giá cạnh tranh; "
                "(3) Biên bản nghiệm thu bàn giao khối lượng; (4) Hóa đơn điện tử hợp pháp; (5) Khớp đúng mã nguồn ngân sách, chương, tiểu mục mục lục ngân sách nhà nước."
            ),
            now,
        ),
        (
            "ST-03/2026/UBND-KT",
            f"Sổ tay đối chiếu dự toán - biên bản nghiệm thu công trình dân sinh và duy tu hạ tầng ({commune_name})",
            "Sổ tay nội bộ",
            "kho_rieng",
            "KT",
            commune_name,
            "2026-09-18",
            "con_hieu_luc",
            "Quy trình nội bộ Phòng Kinh tế đối chiếu chéo khối lượng thực tế và chữ ký Ban Giám sát đầu tư cộng đồng trước khi quyết toán.",
            (
                "Trước khi trình Chủ tịch UBND xã ký duyệt hồ sơ quyết toán công trình duy tu đường ngõ xóm, thoát nước, sửa chữa nhà văn hóa thôn, "
                "công chức Kinh tế bắt buộc đối chiếu khớp 100% giữa Bảng tổng hợp dự toán được duyệt, Nhật ký thi công, Biên bản nghiệm thu thực địa "
                "và Biên bản xác nhận của Ban Giám sát đầu tư của cộng đồng."
            ),
            now,
        ),
        # =====================================================================
        # PHÒNG VHXH — VĂN HÓA - XÃ HỘI (8 văn bản: 6 chính thức + 2 kho_rieng)
        # =====================================================================
        (
            "20/2021/NĐ-CP",
            "Nghị định quy định chính sách trợ giúp xã hội đối với đối tượng bảo trợ xã hội (điều chỉnh mức chuẩn tại Nghị định 76/2024/NĐ-CP)",
            "Nghị định",
            "trung_uong",
            "VHXH",
            "Chính phủ",
            "2021-03-15",
            "con_hieu_luc",
            "Quy định đối tượng bảo trợ xã hội, mức chuẩn trợ giúp xã hội 500.000 đồng/tháng (Nghị định 76/2024/NĐ-CP), hệ số và quy trình xét duyệt tại cấp xã.",
            (
                "Nghị định 20/2021/NĐ-CP và Nghị định 76/2024/NĐ-CP quy định mức chuẩn trợ giúp xã hội áp dụng từ ngày 01/7/2024 là 500.000 đồng/tháng "
                "(tăng từ 360.000 đồng/tháng), nhân với hệ số tương ứng từng nhóm đối tượng (trẻ em mồ côi, người khuyết tật nặng/đặc biệt nặng, "
                "người cao tuổi thuộc hộ nghèo không có người phụng dưỡng, người từ đủ 80 tuổi trở lên không có lương hưu/trợ cấp BHXH hằng tháng, người đơn thân nghèo nuôi con) "
                "và hỗ trợ chi phí mai táng tối thiểu bằng 20 lần mức chuẩn. Tại cấp xã: tiếp nhận tờ khai tại Bộ phận Một cửa, rà soát xác minh, "
                "niêm yết công khai kết quả xét duyệt tại trụ sở UBND cấp xã trong 02 ngày làm việc và hoàn thiện hồ sơ trình cấp có thẩm quyền quyết định trợ cấp."
            ),
            now,
        ),
        (
            "02/2020/UBTVQH14",
            "Pháp lệnh Ưu đãi người có công với cách mạng (kèm Nghị định 131/2021/NĐ-CP hướng dẫn thi hành)",
            "Pháp lệnh",
            "trung_uong",
            "VHXH",
            "Ủy ban Thường vụ Quốc hội",
            "2020-12-09",
            "con_hieu_luc",
            "Quy định trách nhiệm của UBND cấp xã trong tiếp nhận, xác nhận hồ sơ người có công, quản lý chi trả trợ cấp và thăm hỏi lễ, Tết.",
            (
                "Pháp lệnh số 02/2020/UBTVQH14 và Nghị định 131/2021/NĐ-CP quy định UBND cấp xã thực hiện tiếp nhận, kiểm tra, niêm yết công khai "
                "và xác nhận hồ sơ đề nghị công nhận, giải quyết chế độ ưu đãi đối với người có công với cách mạng và thân nhân liệt sĩ (thương binh, bệnh binh, "
                "người hoạt động kháng chiến bị nhiễm chất độc hóa học, Bà mẹ Việt Nam anh hùng, trợ cấp thờ cúng liệt sĩ); quản lý chi trả trợ cấp ưu đãi đúng kỳ hạn, "
                "chăm sóc nghĩa trang/nhà bia liệt sĩ và tổ chức rà soát danh sách thăm hỏi, tặng quà nhân dịp Tết Nguyên đán, ngày Thương binh - Liệt sĩ 27/7."
            ),
            now,
        ),
        (
            "110/2018/NĐ-CP",
            "Nghị định quy định về quản lý và tổ chức lễ hội",
            "Nghị định",
            "trung_uong",
            "VHXH",
            "Chính phủ",
            "2018-08-29",
            "con_hieu_luc",
            "Quy định trình tự thông báo, tổ chức lễ hội truyền thống tại xã, phường; bảo đảm an ninh trật tự, văn minh lễ hội và quản lý tiền công đức.",
            (
                "Nghị định 110/2018/NĐ-CP quy định UBND cấp xã chịu trách nhiệm quản lý nhà nước về hoạt động lễ hội trên địa bàn; "
                "thành lập Ban Tổ chức lễ hội đối với lễ hội thuộc thẩm quyền cấp xã, thực hiện thủ tục thông báo/đăng ký tổ chức lễ hội theo phân cấp, "
                "xây dựng phương án bảo đảm an ninh trật tự, phòng chống cháy nổ, an toàn giao thông, vệ sinh an toàn thực phẩm, vệ sinh môi trường; "
                "nghiêm cấm hoạt động mê tín dị đoan, cờ bạc trá hình, ép giá dịch vụ và bảo đảm thu - chi tiền công đức công khai, minh bạch."
            ),
            now,
        ),
        (
            "86/2023/NĐ-CP",
            "Nghị định quy định về khung tiêu chuẩn và trình tự, thủ tục, hồ sơ xét tặng danh hiệu Gia đình văn hóa, Thôn, tổ dân phố văn hóa, Xã, phường, thị trấn tiêu biểu",
            "Nghị định",
            "trung_uong",
            "VHXH",
            "Chính phủ",
            "2023-12-07",
            "con_hieu_luc",
            "Phân định rõ thẩm quyền cá nhân Chủ tịch UBND cấp xã quyết định tặng danh hiệu Gia đình văn hóa hằng năm trên cơ sở bình xét khu dân cư.",
            (
                "Nghị định 86/2023/NĐ-CP quy định trình tự bình xét công khai, dân chủ tại thôn, tổ dân phố đối với các hộ gia đình đăng ký thi đua hằng năm; "
                "Trưởng ban công tác Mặt trận phối hợp Trưởng thôn/Tổ trưởng tổ dân phố tổng hợp biên bản bình xét gửi UBND cấp xã. "
                "Thẩm quyền: cá nhân Chủ tịch UBND cấp xã ban hành Quyết định công nhận và tặng danh hiệu 'Gia đình văn hóa' hằng năm (ký chức danh CHỦ TỊCH, hoàn thành trước 25/11); "
                "UBND cấp xã hoàn thiện hồ sơ trình Chủ tịch UBND cấp trên xét tặng danh hiệu 'Thôn, tổ dân phố văn hóa'."
            ),
            now,
        ),
        (
            "07/2021/NĐ-CP",
            "Nghị định quy định chuẩn nghèo đa chiều giai đoạn 2021–2025 và quy trình rà soát hộ nghèo, hộ cận nghèo tại cấp xã",
            "Nghị định",
            "trung_uong",
            "VHXH",
            "Chính phủ",
            "2021-01-27",
            "con_hieu_luc",
            "Quy định tiêu chí thu nhập, mức độ thiếu hụt dịch vụ xã hội cơ bản và quy trình rà soát, niêm yết công khai hộ nghèo, hộ cận nghèo tại xã.",
            (
                "Nghị định 07/2021/NĐ-CP quy định chuẩn nghèo đa chiều gồm tiêu chí thu nhập và 06 chiều thiếu hụt dịch vụ xã hội cơ bản (việc làm, y tế, giáo dục, "
                "nhà ở, nước sạch và vệ sinh, thông tin). Hằng năm hoặc đột xuất khi công dân có giấy đề nghị, Ban Chỉ đạo rà soát cấp xã tổ chức nhận dạng nhanh, "
                "chấm điểm B1/B2, họp dân bình xét tại thôn/tổ dân phố có sự giám sát của MTTQ, niêm yết công khai kết quả trong 03 ngày làm việc tại nhà văn hóa thôn "
                "và trụ sở UBND xã trước khi Chủ tịch UBND cấp xã ký Quyết định công nhận danh sách hộ nghèo, hộ cận nghèo, hộ thoát nghèo."
            ),
            now,
        ),
        (
            "102/2016/QH13",
            "Luật Trẻ em (kèm Nghị định 56/2017/NĐ-CP quy định bảo vệ trẻ em ba cấp độ tại cơ sở)",
            "Luật",
            "trung_uong",
            "VHXH",
            "Quốc hội",
            "2016-04-05",
            "con_hieu_luc",
            "Quy định trách nhiệm bảo vệ trẻ em cấp độ phòng ngừa, hỗ trợ và thẩm quyền can thiệp khẩn cấp của Chủ tịch UBND cấp xã.",
            (
                "Điều 50, 51, 52 Luật Trẻ em số 102/2016/QH13 và Nghị định 56/2017/NĐ-CP quy định trách nhiệm của UBND và Chủ tịch UBND cấp xã trong bảo vệ trẻ em "
                "theo 03 cấp độ (phòng ngừa, hỗ trợ, can thiệp). Khi tiếp nhận thông tin trẻ em bị xâm hại, bạo lực, bóc lột, bỏ rơi hoặc có nguy cơ mất an toàn nghiêm trọng, "
                "người làm công tác bảo vệ trẻ em cấp xã phối hợp Công an xã và Trạm Y tế xác minh ngay tại hiện trường; Chủ tịch UBND cấp xã có thẩm quyền "
                "ra Quyết định tạm thời cách ly trẻ em khỏi cha, mẹ, người chăm sóc gây tổn hại trong trường hợp khẩn cấp (trong vòng 12 giờ) và phê duyệt Kế hoạch hỗ trợ, can thiệp."
            ),
            now,
        ),
        (
            "ST-01/2026/UBND-VHXH",
            f"Sổ tay nội bộ rà soát danh sách chi trả bảo trợ xã hội không dùng tiền mặt và đối soát biến động nhân khẩu ({commune_name})",
            "Sổ tay nội bộ",
            "kho_rieng",
            "VHXH",
            commune_name,
            "2026-09-12",
            "con_hieu_luc",
            "Kho dữ liệu riêng Phòng Văn hóa - Xã hội hướng dẫn đối soát liên thông Hộ tịch - Bảo trợ xã hội trước ngày 05 hằng tháng.",
            (
                "Định kỳ trước ngày 05 hằng tháng, công chức Văn hóa - Xã hội đối chiếu danh sách chi trả trợ cấp bảo trợ xã hội, người có công qua tài khoản an sinh "
                "với sổ đăng ký khai tử và danh sách chuyển khẩu để kịp thời tham mưu dừng/điều chỉnh trợ cấp, tuyệt đối không để phát sinh chi trùng hoặc chi quá kỳ."
            ),
            now,
        ),
        (
            "QT-02/2026/UBND-VHXH",
            f"Quy trình phối hợp Trường học - Trạm Y tế - Đoàn thể bảo vệ trẻ em và cứu trợ an sinh cơ sở ({commune_name})",
            "Quy trình nội bộ",
            "kho_rieng",
            "VHXH",
            commune_name,
            "2026-09-20",
            "con_hieu_luc",
            "Quy trình nội bộ Phòng Văn hóa - Xã hội phản ứng nhanh trong 02 giờ đối với ca bảo vệ trẻ em và hộ dân gặp thiên tai, hỏa hoạn.",
            (
                "Khi nhận tin báo từ nhà trường, Trạm Y tế xã, Tổng đài 111 hoặc Tổ dân phố về trẻ em bị bạo hành/bỏ rơi hoặc hộ dân gặp hỏa hoạn, tai nạn nặng, "
                "công chức VHXH kích hoạt tổ phối hợp liên ngành xác minh trong 02 giờ, lập biên bản đánh giá nguy cơ và tham mưu Chủ tịch UBND xã quyết định hỗ trợ đột xuất theo Nghị định 20/2021/NĐ-CP."
            ),
            now,
        ),
        # =====================================================================
        # PHÒNG NNMT — NÔNG NGHIỆP VÀ MÔI TRƯỜNG (10 văn bản: 8 chính thức + 2 kho_rieng)
        # =====================================================================
        (
            "31/2024/QH15",
            "Luật Đất đai",
            "Luật",
            "trung_uong",
            "NNMT",
            "Quốc hội",
            "2024-01-18",
            "con_hieu_luc",
            "Quy định tách bạch trách nhiệm UBND cấp xã hòa giải tranh chấp đất đai (Điều 235), xác nhận nguồn gốc & niêm yết 15 ngày (Điều 137, 138) và thẩm quyền cấp GCN (Điều 136).",
            (
                "1. Điều 235 (Hòa giải tranh chấp đất đai tại UBND cấp xã): Khi các bên không tự hòa giải được và gửi đơn đến UBND cấp xã nơi có đất tranh chấp, "
                "Chủ tịch UBND cấp xã thành lập Hội đồng hòa giải tranh chấp đất đai (Chủ tịch hoặc Phó Chủ tịch UBND xã làm Chủ tịch Hội đồng, đại diện Ủy ban MTTQ cấp xã, "
                "công chức làm công tác địa chính và người cư trú lâu năm biết rõ nguồn gốc, quá trình sử dụng đất). Thời hạn thực hiện thủ tục hòa giải tại UBND cấp xã "
                "không quá 30 ngày kể từ ngày nhận được đơn yêu cầu hòa giải; kết quả phải lập thành Biên bản hòa giải thành hoặc hòa giải không thành có chữ ký các bên và xác nhận của UBND cấp xã. "
                "2. Điều 137, Điều 138 (Xác nhận nguồn gốc sử dụng đất khi đăng ký, cấp GCN lần đầu): UBND cấp xã có trách nhiệm kiểm tra thực địa, xác nhận hiện trạng sử dụng đất, "
                "nguồn gốc và thời điểm bắt đầu sử dụng đất ổn định, tình trạng không có tranh chấp đất đai, sự phù hợp với quy hoạch và tổ chức niêm yết công khai kết quả kiểm tra "
                "trong thời hạn 15 ngày liên tục tại trụ sở UBND cấp xã và khu dân cư nơi có đất. "
                "3. Điều 136 (Thẩm quyền cấp Giấy chứng nhận quyền sử dụng đất, quyền sở hữu tài sản gắn liền với đất lần đầu): Thẩm quyền ký cấp Giấy chứng nhận lần đầu cho hộ gia đình, cá nhân "
                "thuộc cơ quan có thẩm quyền theo Luật Đất đai 2024 (cấp trên / cơ quan được phân quyền hợp pháp); UBND cấp xã KHÔNG tự ký cấp sổ đỏ lần đầu vượt thẩm quyền "
                "khi chưa có văn bản phân quyền đặc thù, mà thực hiện thẩm tra, xác nhận nguồn gốc, niêm yết 15 ngày và chuyển hồ sơ liên thông lên cơ quan có thẩm quyền."
            ),
            now,
        ),
        (
            "101/2024/NĐ-CP",
            "Nghị định quy định về điều tra cơ bản đất đai; đăng ký, cấp Giấy chứng nhận quyền sử dụng đất, quyền sở hữu tài sản gắn liền với đất và Hệ thống thông tin đất đai",
            "Nghị định",
            "trung_uong",
            "NNMT",
            "Chính phủ",
            "2024-07-29",
            "con_hieu_luc",
            "Quy định trình tự tiếp nhận hồ sơ đăng ký đất đai, lấy ý kiến khu dân cư và niêm yết công khai 15 ngày tại UBND cấp xã.",
            (
                "Nghị định 101/2024/NĐ-CP quy định chi tiết trình tự UBND cấp xã kiểm tra hồ sơ đăng ký đất đai, cấp Giấy chứng nhận lần đầu: "
                "đối chiếu bản đồ địa chính/mảnh trích đo bản đồ địa chính, lấy ý kiến những người từng cư trú cùng thời điểm bắt đầu sử dụng đất tại khu dân cư, "
                "lập danh sách công khai kết quả kiểm tra tại trụ sở UBND xã và thôn/tổ dân phố trong thời hạn 15 ngày, lập biên bản kết thúc công khai và xác nhận vào Đơn đăng ký đất đai."
            ),
            now,
        ),
        (
            "123/2024/NĐ-CP",
            "Nghị định quy định về xử phạt vi phạm hành chính trong lĩnh vực đất đai",
            "Nghị định",
            "trung_uong",
            "NNMT",
            "Chính phủ",
            "2024-10-04",
            "con_hieu_luc",
            "Quy định xử phạt hành vi lấn đất, chiếm đất, tự ý chuyển mục đích sử dụng đất và giới hạn thẩm quyền xử phạt đến 5.000.000 đồng của Chủ tịch UBND cấp xã.",
            (
                "Nghị định 123/2024/NĐ-CP quy định khung xử phạt đối với hành vi lấn đất, chiếm đất, hủy hoại đất, tự ý chuyển đất trồng lúa/đất nông nghiệp sang đất phi nông nghiệp hoặc đất ở. "
                "Tại cấp xã: công chức Địa chính - Nông nghiệp - Xây dựng và Môi trường đang thi hành công vụ có thẩm quyền lập biên bản vi phạm hành chính ngay khi phát hiện hành vi vi phạm; "
                "cá nhân Chủ tịch UBND cấp xã có thẩm quyền phạt cảnh cáo, phạt tiền tối đa đến 5.000.000 đồng đối với cá nhân (gấp 02 lần đối với tổ chức) "
                "và áp dụng biện pháp khắc phục hậu quả buộc khôi phục lại tình trạng ban đầu của đất trước khi vi phạm. Trường hợp khung phạt tiền hoặc biện pháp xử lý vượt thẩm quyền của Chủ tịch UBND cấp xã, "
                "UBND xã phải củng cố hồ sơ, giữ nguyên hiện trạng và chuyển ngay hồ sơ lên Chủ tịch UBND cấp có thẩm quyền xử phạt theo Luật Xử lý vi phạm hành chính."
            ),
            now,
        ),
        (
            "72/2020/QH14",
            "Luật Bảo vệ môi trường",
            "Luật",
            "trung_uong",
            "NNMT",
            "Quốc hội",
            "2020-11-17",
            "con_hieu_luc",
            "Điều 75, 76, 77 quy định phân loại chất thải rắn sinh hoạt tại nguồn thành 03 nhóm và trách nhiệm giám sát của UBND cấp xã.",
            (
                "Điều 75, Điều 76, Điều 77 Luật Bảo vệ môi trường số 72/2020/QH14 quy định chất thải rắn sinh hoạt phát sinh từ hộ gia đình, cá nhân được phân loại tại nguồn thành 03 nhóm: "
                "(1) Chất thải rắn có khả năng tái sử dụng, tái chế; (2) Chất thải thực phẩm; và (3) Chất thải rắn sinh hoạt khác. "
                "UBND cấp xã có trách nhiệm xây dựng kế hoạch và kiểm tra việc chấp hành pháp luật bảo vệ môi trường của hộ gia đình, cá nhân; "
                "giám sát chất lượng, tần suất thu gom của đơn vị dịch vụ thu gom chất thải rắn sinh hoạt (có quyền từ chối thu gom rác không phân loại theo lộ trình địa phương); "
                "phối hợp Ủy ban MTTQ Việt Nam và các tổ chức chính trị - xã hội cấp xã vận động cộng đồng dân cư phân loại rác tại nguồn."
            ),
            now,
        ),
        (
            "45/2022/NĐ-CP",
            "Nghị định quy định về xử phạt vi phạm hành chính trong lĩnh vực bảo vệ môi trường",
            "Nghị định",
            "trung_uong",
            "NNMT",
            "Chính phủ",
            "2022-07-07",
            "con_hieu_luc",
            "Quy định mức xử phạt đối với hộ gia đình, cá nhân không phân loại chất thải rắn sinh hoạt, vứt rác bừa bãi và thẩm quyền xử phạt của Chủ tịch UBND cấp xã.",
            (
                "Nghị định 45/2022/NĐ-CP (Điều 25, Điều 26) quy định phạt tiền từ 500.000 đồng đến 1.000.000 đồng đối với hành vi hộ gia đình, cá nhân không phân loại chất thải rắn sinh hoạt theo quy định; "
                "xử phạt hành vi vứt, thải, bỏ rác thải sinh hoạt trên vỉa hè, lòng đường, hệ thống thoát nước, ao hồ kênh rạch hoặc đốt chất thải rắn sinh hoạt trái quy định. "
                "Chủ tịch UBND cấp xã có thẩm quyền phạt tiền đến 5.000.000 đồng đối với cá nhân vi phạm và buộc khôi phục lại tình trạng vệ sinh môi trường ban đầu."
            ),
            now,
        ),
        (
            "16/2022/NĐ-CP",
            "Nghị định quy định xử phạt vi phạm hành chính về xây dựng (kèm quy định quản lý trật tự xây dựng tại cơ sở)",
            "Nghị định",
            "trung_uong",
            "NNMT",
            "Chính phủ",
            "2022-01-28",
            "con_hieu_luc",
            "Quy định trách nhiệm của UBND cấp xã kiểm tra trật tự xây dựng, lập biên bản yêu cầu ngừng thi công và chuyển hồ sơ trong 24 giờ nếu vượt thẩm quyền.",
            (
                "Theo Luật Xây dựng sửa đổi và Nghị định 16/2022/NĐ-CP, UBND cấp xã chịu trách nhiệm kiểm tra, phát hiện kịp thời hành vi xây dựng không phép, sai phép, "
                "xây dựng lấn chiếm hành lang bảo vệ công trình hoặc xây dựng trái phép trên đất nông nghiệp. Ngay khi phát hiện vi phạm, công chức chuyên trách phải lập biên bản vi phạm hành chính, "
                "yêu cầu tổ chức, cá nhân ngừng thi công xây dựng công trình ngay; Chủ tịch UBND cấp xã xử phạt trong phạm vi thẩm quyền (phạt tiền tối đa đến 5.000.000 đồng đối với cá nhân) "
                "hoặc lập hồ sơ báo cáo, chuyển người có thẩm quyền cấp trên xử lý trong thời hạn 24 giờ kể từ khi lập biên bản nếu vượt thẩm quyền."
            ),
            now,
        ),
        (
            "318/2022/QĐ-TTg",
            "Quyết định ban hành Bộ tiêu chí quốc gia về xã nông thôn mới và Bộ tiêu chí quốc gia về xã nông thôn mới nâng cao",
            "Quyết định",
            "trung_uong",
            "NNMT",
            "Thủ tướng Chính phủ",
            "2022-03-08",
            "con_hieu_luc",
            "Quy định 19 tiêu chí xã nông thôn mới, nông thôn mới nâng cao và định hướng nông thôn mới kiểu mẫu về hạ tầng, kinh tế nông thôn và môi trường sống.",
            (
                "Quyết định 318/2022/QĐ-TTg quy định 19 tiêu chí đánh giá xã đạt chuẩn nông thôn mới và nông thôn mới nâng cao, trọng tâm là tiêu chí Quy hoạch, Giao thông, Thủy lợi và phòng chống thiên tai, "
                "Tổ chức sản xuất và phát triển kinh tế nông thôn (sản phẩm OCOP, mã số vùng trồng), Môi trường và an toàn thực phẩm (tỷ lệ thu gom, xử lý chất thải rắn sinh hoạt, "
                "tỷ lệ hộ thực hiện phân loại chất thải rắn tại nguồn, cảnh quan môi trường sáng - xanh - sạch - đẹp) và Quốc phòng, an ninh, hành chính công."
            ),
            now,
        ),
        (
            "24/2026/QĐ-UBND",
            "Quyết định ban hành Quy chế phối hợp quản lý đất đai, trật tự xây dựng và bảo vệ môi trường cấp xã, phường",
            "Quyết định",
            "dia_phuong",
            "NNMT",
            "UBND Thành phố",
            "2026-08-15",
            "con_hieu_luc",
            "Quy định cơ chế phối hợp liên thông giữa bộ phận Nông nghiệp - Môi trường với Văn phòng Đăng ký đất đai và các bộ phận chuyên môn trong 02 ngày làm việc.",
            (
                "Các bộ phận chuyên môn trực thuộc UBND xã, phường có trách nhiệm cho ý kiến thẩm định phối hợp nội bộ đối với hồ sơ địa chính, xây dựng, môi trường "
                "trong tối đa 02 ngày làm việc kể từ khi nhận phiếu chuyển điện tử; phối hợp tuần tra định kỳ hằng tuần tại các khu vực đất công, hành lang thoát lũ và điểm giáp ranh."
            ),
            now,
        ),
        (
            "HD-03/2026/UBND-NNMT",
            f"Sổ tay nghiệp vụ hòa giải tranh chấp đất đai và đo đạc xác minh hiện trạng tại thực địa ({commune_name})",
            "Sổ tay nội bộ",
            "kho_rieng",
            "NNMT",
            commune_name,
            "2026-09-15",
            "con_hieu_luc",
            "Kho dữ liệu riêng Phòng Nông nghiệp và Môi trường hướng dẫn quy trình 04 bước xác minh thực địa trước phiên họp Hội đồng hòa giải.",
            (
                "Khi thụ lý đơn hòa giải tranh chấp đất đai hoặc xác nhận nguồn gốc đất, công chức địa chính bắt buộc: (1) Đối chiếu bản đồ địa chính qua các thời kỳ và sổ mục kê; "
                "(2) Kiểm tra thực địa, đo đạc kích thước tứ cận có sự chứng kiến của các hộ giáp ranh; (3) Lập phiếu lấy ý kiến khu dân cư; "
                "(4) Hoàn thành tổ chức họp Hội đồng hòa giải và lập biên bản trong đúng hạn 30 ngày theo Điều 235 Luật Đất đai 2024."
            ),
            now,
        ),
        (
            "QT-04/2026/UBND-NNMT",
            f"Quy trình kiểm tra tuần tra, lập biên bản vi phạm trật tự xây dựng và vệ sinh môi trường cấp xã ({commune_name})",
            "Quy trình nội bộ",
            "kho_rieng",
            "NNMT",
            commune_name,
            "2026-09-22",
            "con_hieu_luc",
            "Quy trình nội bộ Phòng Nông nghiệp và Môi trường xử lý tin báo xây dựng trái phép trên đất nông nghiệp và đổ trộm rác thải trong 04 giờ.",
            (
                "Ngay khi nhận phản ánh tự ý san lấp, xây dựng trên đất nông nghiệp hoặc đổ trộm chất thải rắn, Tổ kiểm tra do công chức NNMT chủ trì phối hợp Công an xã và Tổ trưởng dân phố "
                "có mặt tại hiện trường trong 04 giờ, chụp ảnh tọa độ, lập biên bản yêu cầu đình chỉ hành vi ngay và báo cáo Chủ tịch UBND xã xử lý hoặc chuyển cấp trên trong 24 giờ nếu vượt khung phạt 5.000.000 đồng."
            ),
            now,
        ),
    ]


def init_db(
    db_path: Path | str | None = None,
    commune_name: str = "UBND xã, phường trung tâm",
    owner_email: str = "tsh.co@tshorg.vn",
) -> None:
    now = utc_now_iso()
    with get_conn(db_path) as conn:
        conn.executescript(SCHEMA_SQL)
        _ensure_column(
            conn, "users_rbac", "can_manage_docs", "INTEGER NOT NULL DEFAULT 0"
        )
        _ensure_column(
            conn,
            "users_rbac",
            "can_approve_doc_requests",
            "INTEGER NOT NULL DEFAULT 0",
        )
        _ensure_column(
            conn, "users_rbac", "can_manage_tasks", "INTEGER NOT NULL DEFAULT 1"
        )
        _ensure_column(
            conn, "users_rbac", "password_hash", "TEXT NOT NULL DEFAULT ''"
        )
        _ensure_column(
            conn, "official_documents", "source_url", "TEXT NOT NULL DEFAULT ''"
        )
        _ensure_column(
            conn,
            "official_documents",
            "attachment_filename",
            "TEXT NOT NULL DEFAULT ''",
        )
        _ensure_column(
            conn,
            "official_documents",
            "attachment_mime",
            "TEXT NOT NULL DEFAULT ''",
        )
        _ensure_column(
            conn,
            "official_documents",
            "attachment_size",
            "INTEGER NOT NULL DEFAULT 0",
        )
        _ensure_column(conn, "official_documents", "attachment_blob", "BLOB")
        _ensure_column(
            conn, "official_documents", "agency_id", "TEXT NOT NULL DEFAULT 'UBND'"
        )
        _ensure_column(conn, "official_documents", "folder_id", "INTEGER")
        _ensure_column(
            conn,
            "official_documents",
            "security_level",
            "TEXT NOT NULL DEFAULT 'thuong'",
        )
        _ensure_column(
            conn, "official_documents", "effective_date", "TEXT NOT NULL DEFAULT ''"
        )
        _ensure_column(
            conn, "official_documents", "expiry_date", "TEXT NOT NULL DEFAULT ''"
        )
        _ensure_column(
            conn, "official_documents", "superseded_by", "TEXT NOT NULL DEFAULT ''"
        )
        _ensure_column(
            conn,
            "official_documents",
            "validity_status",
            "TEXT NOT NULL DEFAULT 'con_hieu_luc'",
        )

        _ensure_column(
            conn, "departments", "agency_id", "TEXT NOT NULL DEFAULT 'UBND'"
        )
        _ensure_column(
            conn, "departments", "short_code", "TEXT NOT NULL DEFAULT ''"
        )
        _ensure_column(
            conn, "departments", "leader_email", "TEXT NOT NULL DEFAULT ''"
        )
        _ensure_column(
            conn, "departments", "field_codes_json", "TEXT NOT NULL DEFAULT '[]'"
        )
        _ensure_column(
            conn, "departments", "active", "INTEGER NOT NULL DEFAULT 1"
        )

        _ensure_column(
            conn, "users_rbac", "staff_code", "TEXT NOT NULL DEFAULT ''"
        )
        _ensure_column(
            conn, "users_rbac", "agency_id", "TEXT NOT NULL DEFAULT 'UBND'"
        )
        _ensure_column(conn, "users_rbac", "phone", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(
            conn, "users_rbac", "rbac_role", "TEXT NOT NULL DEFAULT ''"
        )
        _ensure_column(
            conn, "users_rbac", "two_fa_enabled", "INTEGER NOT NULL DEFAULT 0"
        )
        _ensure_column(
            conn, "users_rbac", "telegram_linked", "INTEGER NOT NULL DEFAULT 0"
        )
        _ensure_column(
            conn, "users_rbac", "telegram_handle", "TEXT NOT NULL DEFAULT ''"
        )
        _ensure_column(
            conn, "users_rbac", "home_launcher_mode", "INTEGER NOT NULL DEFAULT 0"
        )
        _ensure_column(
            conn, "users_rbac", "last_login_at", "TEXT NOT NULL DEFAULT ''"
        )

        _ensure_column(conn, "tasks", "agency_id", "TEXT NOT NULL DEFAULT 'UBND'")
        _ensure_column(
            conn,
            "tasks",
            "workflow_stage",
            "TEXT NOT NULL DEFAULT 'dang_xu_ly'",
        )
        _ensure_column(
            conn, "tasks", "my_role", "TEXT NOT NULL DEFAULT 'chu_tri'"
        )
        _ensure_column(
            conn, "tasks", "urgency", "TEXT NOT NULL DEFAULT 'thuong'"
        )
        _ensure_column(
            conn, "tasks", "coordinators_json", "TEXT NOT NULL DEFAULT '[]'"
        )
        _ensure_column(
            conn, "tasks", "needs_reply_doc", "INTEGER NOT NULL DEFAULT 0"
        )
        _ensure_column(conn, "tasks", "incoming_doc_id", "INTEGER")
        _ensure_column(conn, "tasks", "internal_due_date", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "tasks", "delegated_by", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "tasks", "delegation_note", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "tasks", "return_reason", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "tasks", "redo_note", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "tasks", "reopen_count", "INTEGER NOT NULL DEFAULT 0")
        _ensure_column(conn, "outgoing_documents", "incoming_doc_id", "INTEGER")
        _ensure_column(conn, "outgoing_documents", "task_id", "INTEGER")
        _ensure_column(conn, "outgoing_documents", "return_reason", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "outgoing_documents", "recall_reason", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "outgoing_documents", "approved_by", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "outgoing_documents", "approved_at", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "draft_documents", "task_id", "INTEGER")
        _ensure_column(conn, "citizen_feedbacks", "task_id", "INTEGER")
        _ensure_column(
            conn, "doc_update_requests", "agency_id", "TEXT NOT NULL DEFAULT 'UBND'"
        )
        _ensure_column(
            conn,
            "doc_update_requests",
            "replaces_doc_number",
            "TEXT NOT NULL DEFAULT ''",
        )
        _ensure_column(
            conn,
            "conversation_files",
            "hold_status",
            "TEXT NOT NULL DEFAULT 'ready'",
        )
        _ensure_column(
            conn,
            "conversation_files",
            "char_count",
            "INTEGER NOT NULL DEFAULT 0",
        )
        _ensure_column(
            conn,
            "conversation_files",
            "file_blob",
            "BLOB",
        )
        _ensure_column(
            conn,
            "conversation_messages",
            "reasoning_text",
            "TEXT NOT NULL DEFAULT ''",
        )
        _ensure_column(
            conn,
            "conversation_messages",
            "reasoning_ms",
            "INTEGER NOT NULL DEFAULT 0",
        )
        _ensure_column(
            conn,
            "conversation_messages",
            "artifacts_json",
            "TEXT NOT NULL DEFAULT '[]'",
        )
        _ensure_column(
            conn,
            "conversation_messages",
            "work_refs_json",
            "TEXT NOT NULL DEFAULT '[]'",
        )
        _ensure_column(
            conn,
            "message_feedback",
            "tags_json",
            "TEXT NOT NULL DEFAULT '[]'",
        )
        existing_meta = conn.execute(
            "SELECT value FROM tenant_meta WHERE key = 'commune_name'"
        ).fetchone()
        if not existing_meta:
            conn.execute(
                "INSERT INTO tenant_meta(key, value) VALUES ('commune_name', ?)",
                (commune_name.strip(),),
            )

        dept_count = conn.execute("SELECT COUNT(*) AS c FROM departments").fetchone()["c"]
        if dept_count == 0:
            departments = [
                (
                    "VP",
                    "VP",
                    "Văn phòng HĐND & UBND",
                    "Tổng hợp, văn thư, tư pháp - hộ tịch, chứng thực, tiếp công dân, giải quyết khiếu nại - tố cáo và kiểm soát TTHC",
                    f"Tham mưu cho {commune_name} chuẩn thể thức Nghị định 30/2020/NĐ-CP, Luật Tổ chức chính quyền địa phương 72/2025/QH15, Luật Hộ tịch, Nghị định 23/2015/NĐ-CP và Luật Tiếp công dân, Khiếu nại, Tố cáo. Luôn phân định rạch ròi thẩm quyền tập thể UBND và thẩm quyền cá nhân Chủ tịch UBND cấp xã.",
                    now,
                ),
                (
                    "KT",
                    "KT",
                    "Kinh tế",
                    "Tài chính - ngân sách xã, kế hoạch đầu tư công, quản lý tài sản công, chợ dân sinh, hộ kinh doanh và Hội đồng tư vấn thuế",
                    f"Tham mưu cho bộ phận Kinh tế thuộc {commune_name} theo Luật Ngân sách nhà nước 83/2015/QH13, Thông tư 344/2016/TT-BTC, Luật Đầu tư công 58/2024/QH15 và Luật Quản lý, sử dụng tài sản công; kiểm soát chặt dự toán, chứng từ thanh quyết toán và giám sát đầu tư của cộng đồng.",
                    now,
                ),
                (
                    "VHXH",
                    "VHXH",
                    "Văn hóa - Xã hội",
                    "Bảo trợ xã hội, chính sách người có công, giảm nghèo đa chiều, bảo vệ trẻ em, xét tặng Gia đình văn hóa và quản lý lễ hội",
                    f"Tham mưu cho bộ phận Văn hóa - Xã hội thuộc {commune_name} theo Nghị định 20/2021/NĐ-CP, Nghị định 76/2024/NĐ-CP (mức chuẩn 500.000 đồng/tháng), Pháp lệnh Ưu đãi người có công, Nghị định 86/2023/NĐ-CP và Luật Trẻ em; bảo đảm đúng đối tượng, đúng định mức và công khai dân chủ tại khu dân cư.",
                    now,
                ),
                (
                    "NNMT",
                    "NNMT",
                    "Nông nghiệp và Môi trường",
                    "Địa chính - đất đai, hòa giải tranh chấp, trật tự xây dựng, phân loại chất thải rắn tại nguồn và xây dựng nông thôn mới",
                    f"Tham mưu cho bộ phận Nông nghiệp và Môi trường thuộc {commune_name} theo Luật Đất đai 31/2024/QH15 (Điều 235 hòa giải 30 ngày, Điều 137–138 niêm yết 15 ngày, Điều 136 không ký vượt thẩm quyền cấp sổ đỏ), Nghị định 123/2024/NĐ-CP, Luật Bảo vệ môi trường 72/2020/QH14 và Nghị định 16/2022/NĐ-CP.",
                    now,
                ),
            ]
            conn.executemany(
                "INSERT INTO departments(id, code, name, scope_summary, instruction, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                departments,
            )

        doc_count = conn.execute("SELECT COUNT(*) AS c FROM official_documents").fetchone()["c"]
        if doc_count == 0:
            docs = _build_seed_documents(commune_name, now)
            conn.executemany(
                """
                INSERT INTO official_documents(
                    doc_number, title, doc_type, tier, department_id,
                    issuer, issued_date, status, summary, content, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                docs,
            )

        _ensure_column(conn, "outgoing_documents", "issue_year", "TEXT NOT NULL DEFAULT ''")
        conn.execute(
            """UPDATE official_documents SET validity_status = 'het_hieu_luc', status = 'het_hieu_luc',
               expiry_date = '2025-06-16', superseded_by = '72/2025/QH15'
               WHERE doc_number = '65/2025/QH15' AND tier = 'trung_uong'"""
        )
        if doc_count and not conn.execute(
            "SELECT 1 FROM official_documents WHERE doc_number = '72/2025/QH15' AND tier = 'trung_uong'"
        ).fetchone():
            conn.execute(
                """INSERT INTO official_documents(doc_number, title, doc_type, tier, department_id,
                       issuer, issued_date, status, summary, content, created_at, source_url, effective_date)
                   VALUES ('72/2025/QH15', 'Luật Tổ chức chính quyền địa phương', 'Luật', 'trung_uong',
                       'VP', 'Quốc hội', '2025-06-16', 'con_hieu_luc',
                       'Luật Tổ chức chính quyền địa phương có hiệu lực từ 16/06/2025.',
                       'Xem toàn văn chính thức trước khi áp dụng vào hồ sơ cụ thể.', ?,
                       'https://vanban.chinhphu.vn/?docid=214553&pageid=27160', '2025-06-16')""",
                (now,),
            )

        src_seeded = conn.execute(
            "SELECT value FROM tenant_meta WHERE key = 'source_url_seeded'"
        ).fetchone()
        if not src_seeded:
            empty_src_rows = conn.execute(
                "SELECT id, doc_number, tier FROM official_documents WHERE source_url = '' AND tier != 'kho_rieng'"
            ).fetchall()
            for r in empty_src_rows:
                conn.execute(
                    "UPDATE official_documents SET source_url = ? WHERE id = ?",
                    (_default_source_url(str(r["doc_number"]), str(r["tier"])), r["id"]),
                )
            conn.execute(
                "INSERT OR REPLACE INTO tenant_meta(key, value) VALUES ('source_url_seeded', '1')"
            )

        task_count = conn.execute("SELECT COUNT(*) AS c FROM tasks").fetchone()["c"]
        if task_count == 0:
            seed_tasks = [
                (
                    "Tổng hợp báo cáo kết quả cải cách hành chính và số hóa Bộ phận Một cửa tháng 11/2026",
                    "Rà soát tỷ lệ số hóa hồ sơ theo Nghị định 107/2021/NĐ-CP và trình Lãnh đạo UBND ký ban hành.",
                    "VP",
                    "Nguyễn Minh Tuấn",
                    "2026-11-22",
                    "cao",
                    "dang_thuc_hien",
                    70,
                    "61/2018/NĐ-CP",
                    0,
                    now,
                    now,
                ),
                (
                    "Lập dự toán thu - chi ngân sách xã năm 2027 trình kỳ họp HĐND cuối năm",
                    "Tổng hợp đề xuất kinh phí từ các bộ phận chuyên môn theo Thông tư 344/2016/TT-BTC.",
                    "KT",
                    "Trần Thị Mai",
                    "2026-11-25",
                    "khan",
                    "sap_den_han",
                    45,
                    "HD-02/2026/UBND-KT",
                    1,
                    now,
                    now,
                ),
                (
                    "Rà soát danh sách chi trả trợ cấp bảo trợ xã hội đợt tháng 11/2026",
                    "Đối chiếu biến động nhân khẩu với dữ liệu hộ tịch theo mức chuẩn 500.000 đồng/tháng.",
                    "VHXH",
                    "Lê Hoàng Nam",
                    "2026-11-20",
                    "trung_binh",
                    "hoan_thanh",
                    100,
                    "20/2021/NĐ-CP",
                    0,
                    now,
                    now,
                ),
                (
                    "Xác minh thực địa và tổ chức hòa giải hồ sơ tranh chấp ranh giới thửa đất số 42",
                    "Lập biên bản xác minh hiện trạng và thông báo lịch họp Hội đồng hòa giải trong hạn 30 ngày.",
                    "NNMT",
                    "Phạm Quốc Bảo",
                    "2026-11-21",
                    "cao",
                    "sap_den_han",
                    60,
                    "31/2024/QH15",
                    1,
                    now,
                    now,
                ),
            ]
            conn.executemany(
                """
                INSERT INTO tasks(
                    title, description, department_id, assignee, due_date,
                    priority, status, progress, ref_doc_number, reminder_count, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                seed_tasks,
            )

        demo_pwd = os.environ.get("UBND_DEMO_PASSWORD", DEFAULT_DEMO_PASSWORD)
        user_count = conn.execute("SELECT COUNT(*) AS c FROM users_rbac").fetchone()["c"]
        if user_count == 0:
            demo_pwd_hash = hash_password(demo_pwd)
            owner_clean = owner_email.strip().lower()
            default_officers = [
                (
                    "canbo.vp@ubnd.vn",
                    "Nguyễn Minh Tuấn",
                    "Công chức Văn phòng - Thống kê",
                    "officer",
                    "VP",
                    1,
                    1,
                    1,
                    1,
                    demo_pwd_hash,
                    1,
                    now,
                ),
                (
                    "canbo.kt@ubnd.vn",
                    "Trần Thị Mai",
                    "Công chức Tài chính - Kế toán",
                    "officer",
                    "KT",
                    1,
                    0,
                    0,
                    1,
                    demo_pwd_hash,
                    1,
                    now,
                ),
                (
                    "canbo.vhxh@ubnd.vn",
                    "Lê Hoàng Nam",
                    "Công chức Văn hóa - Xã hội",
                    "officer",
                    "VHXH",
                    1,
                    0,
                    0,
                    0,
                    demo_pwd_hash,
                    1,
                    now,
                ),
                (
                    "canbo.nnmt@ubnd.vn",
                    "Phạm Quốc Bảo",
                    "Công chức Địa chính - Môi trường",
                    "officer",
                    "NNMT",
                    0,
                    0,
                    0,
                    1,
                    demo_pwd_hash,
                    1,
                    now,
                ),
            ]
            users = [
                (
                    owner_clean,
                    f"Chủ sở hữu ({commune_name})",
                    "Chủ sở hữu hệ thống",
                    "owner",
                    "VP",
                    1,
                    1,
                    1,
                    1,
                    demo_pwd_hash,
                    1,
                    now,
                ),
            ]
            if owner_clean != "tsh.co@tshorg.vn":
                users.append(
                    (
                        "tsh.co@tshorg.vn",
                        "Quản trị viên Hệ thống (TSH)",
                        "Chủ sở hữu nền tảng",
                        "owner",
                        "VP",
                        1,
                        1,
                        1,
                        1,
                        demo_pwd_hash,
                        1,
                        now,
                    )
                )
            users.extend(
                [
                    u
                    for u in default_officers
                    if u[0].lower() not in {owner_clean, "tsh.co@tshorg.vn"}
                ]
            )
            conn.executemany(
                """
                INSERT INTO users_rbac(
                    email, full_name, position, role, department_id,
                    private_repo_access, can_manage_docs, can_approve_doc_requests,
                    can_manage_tasks, password_hash, active, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                users,
            )
        else:
            needs_pwd = conn.execute(
                "SELECT 1 FROM users_rbac WHERE password_hash = '' LIMIT 1"
            ).fetchone()
            if needs_pwd:
                conn.execute(
                    "UPDATE users_rbac SET password_hash = ? WHERE password_hash = ''",
                    (hash_password(demo_pwd),),
                )
            conn.execute(
                """
                UPDATE users_rbac
                SET can_manage_docs = 1, can_approve_doc_requests = 1, can_manage_tasks = 1
                WHERE role = 'owner' AND (can_manage_docs = 0 OR can_approve_doc_requests = 0 OR can_manage_tasks = 0)
                """
            )

        conn_count = conn.execute("SELECT COUNT(*) AS c FROM api_connectors").fetchone()["c"]
        if conn_count == 0:
            conn.execute(
                """
                INSERT INTO api_connectors(name, provider, base_url, model_name, api_key, active, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "Google Gemini 4 (Interactions API v1)",
                    "google-gemini",
                    "https://generativelanguage.googleapis.com",
                    "gemini-4-hydrogen",
                    "",
                    0,
                    now,
                ),
            )
        else:
            conn.execute(
                """
                UPDATE api_connectors
                SET name = ?, provider = ?, base_url = ?, model_name = ?, updated_at = ?
                WHERE provider = 'openai-compatible'
                  AND model_name = 'gpt-4o-mini'
                  AND (api_key IS NULL OR api_key = '')
                  AND active = 0
                """,
                (
                    "Google Gemini 4 (Interactions API v1)",
                    "google-gemini",
                    "https://generativelanguage.googleapis.com",
                    "gemini-4-hydrogen",
                    now,
                ),
            )
            conn.execute(
                """
                UPDATE api_connectors
                SET model_name = 'gemini-4-hydrogen', updated_at = ?
                WHERE provider IN ('google-gemini', 'gemini', 'google')
                  AND (
                    lower(model_name) LIKE 'gemini-2.5%'
                    OR lower(model_name) LIKE 'gemini-2.0%'
                    OR lower(model_name) LIKE 'gemini-1.5%'
                  )
                """,
                (now,),
            )

        conn.execute(
            """
            INSERT OR IGNORE INTO ward_profile(id, code, name, unit_type, province_name, address, status, updated_at)
            VALUES (1, 'phuongchoquan', ?, 'Phường', 'TP. Hồ Chí Minh', 'Số 01 Trần Bình Trọng, Phường Chợ Quán, TP. Hồ Chí Minh', 'hoat_dong', ?)
            """,
            (commune_name.strip(), now),
        )

        seed_agencies = [
            ("UBND", "UBND", "Uỷ ban nhân dân", 1, "hoat_dong", now),
            ("DU", "ĐU", "Đảng uỷ", 0, "hoat_dong", now),
            ("UBMTTQ", "MTTQ", "Uỷ ban Mặt trận Tổ quốc", 0, "hoat_dong", now),
        ]
        conn.executemany(
            """
            INSERT OR IGNORE INTO agencies(code, short_name, name, is_default, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            seed_agencies,
        )

        extended_depts = [
            (
                "TTPVHCC",
                "PB-0004",
                "Trung tâm Phục vụ hành chính công",
                "Tiếp nhận, số hóa và trả kết quả giải quyết thủ tục hành chính một cửa, một cửa liên thông",
                f"Tham mưu giải quyết TTHC đúng hạn cho {commune_name} theo Nghị định 61/2018/NĐ-CP và Nghị định 107/2021/NĐ-CP.",
                now,
                "UBND",
                "HCC",
                '["CCHC","HC","TP"]',
            ),
            (
                "DU_XD",
                "PB-0001",
                "Ban Xây dựng Đảng",
                "Công tác tổ chức cán bộ, đảng viên, tuyên giáo và dân vận của Đảng ủy",
                f"Tham mưu công tác xây dựng Đảng thuộc Đảng ủy {commune_name}.",
                now,
                "DU",
                "BXDĐ",
                '["KHAC"]',
            ),
            (
                "DU_VP",
                "PB-0002",
                "Văn phòng Đảng ủy",
                "Tổng hợp, văn thư, lưu trữ, tài chính Đảng và phục vụ cấp ủy",
                f"Tham mưu văn bản cấp ủy và tổng hợp báo cáo cho Đảng ủy {commune_name}.",
                now,
                "DU",
                "VPĐU",
                '["HC","CNTT"]',
            ),
            (
                "DU_UBKT",
                "PB-0003",
                "Ủy ban Kiểm tra Đảng ủy",
                "Công tác kiểm tra, giám sát và thi hành kỷ luật trong Đảng",
                f"Tham mưu kiểm tra, giám sát theo Điều lệ Đảng tại {commune_name}.",
                now,
                "DU",
                "UBKT",
                '["KHAC"]',
            ),
        ]
        conn.executemany(
            """
            INSERT OR IGNORE INTO departments(
                id, code, name, scope_summary, instruction, updated_at,
                agency_id, short_code, field_codes_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            extended_depts,
        )
        conn.execute(
            "UPDATE departments SET short_code = id WHERE short_code = '' AND id IN ('VP','KT','VHXH','NNMT')"
        )

        seed_fields = [
            ("ANTT", "An ninh trật tự", "VP", "Bảo đảm an ninh chính trị, trật tự an toàn xã hội, PCCC cơ sở"),
            ("CCHC", "Cải cách hành chính", "VP", "Kiểm soát TTHC, cơ chế một cửa, dịch vụ công trực tuyến"),
            ("CNTT", "Công nghệ thông tin", "VP", "Chuyển đổi số, hạ tầng số, an toàn thông tin cơ sở"),
            ("DD", "Đất đai", "NNMT", "Quản lý địa chính, xác nhận nguồn gốc đất, hòa giải tranh chấp đất đai"),
            ("DT", "Đô thị - Xây dựng", "NNMT", "Trật tự xây dựng, chỉnh trang đô thị, quản lý vỉa hè lòng đường"),
            ("GD", "Giáo dục - Đào tạo", "VHXH", "Phổ cập giáo dục, quản lý cơ sở mầm non ngoài công lập, khuyến học"),
            ("GT", "Giao thông", "KT", "Hạ tầng giao thông ngõ hẻm, an toàn giao thông đô thị"),
            ("HC", "Hành chính", "VP", "Công tác văn thư, lưu trữ, tổng hợp, điều hành chung"),
            ("KHAC", "Khác", "VP", "Công tác phối hợp liên ngành và nhiệm vụ đột xuất khác"),
            ("KT", "Kinh tế - Tài chính", "KT", "Thu chi ngân sách, đầu tư công, hộ kinh doanh, thương mại dịch vụ"),
            ("LDTBXH", "Lao động - Thương binh & Xã hội", "VHXH", "Người có công, bảo trợ xã hội, giảm nghèo bền vững, trẻ em"),
            ("MT", "Môi trường", "NNMT", "Vệ sinh môi trường, phân loại chất thải rắn tại nguồn, cây xanh"),
            ("TP", "Tư pháp - Hộ tịch", "VP", "Đăng ký hộ tịch, chứng thực, phổ biến giáo dục pháp luật, hòa giải cơ sở"),
            ("VHXH", "Văn hóa - Xã hội", "VHXH", "Đời sống văn hóa cơ sở, thông tin tuyên truyền, quản lý lễ hội"),
            ("YT", "Y tế", "VHXH", "Y tế dự phòng, an toàn thực phẩm, bảo hiểm y tế toàn dân"),
        ]
        conn.executemany(
            """
            INSERT OR IGNORE INTO admin_fields(code, name, department_id, description, status, updated_at)
            VALUES (?, ?, ?, ?, 'dang_dung', ?)
            """,
            [(c, n, d, desc, now) for (c, n, d, desc) in seed_fields],
        )

        folder_count = conn.execute("SELECT COUNT(*) AS c FROM kb_folders").fetchone()["c"]
        if folder_count == 0:
            conn.executemany(
                "INSERT INTO kb_folders(parent_id, name, agency_id, department_id, created_at) VALUES (?, ?, ?, ?, ?)",
                [
                    (None, "Văn bản quy phạm pháp luật", "UBND", "ALL", now),
                    (None, "Báo cáo định kỳ KT-XH", "UBND", "ALL", now),
                    (None, "Danh mục Thủ tục hành chính", "UBND", "VP", now),
                    (None, "Tài liệu nội bộ Đảng ủy", "DU", "DU_VP", now),
                ],
            )

        inc_count = conn.execute("SELECT COUNT(*) AS c FROM incoming_documents").fetchone()["c"]
        if inc_count == 0:
            today_d = now[:10]
            conn.executemany(
                """
                INSERT INTO incoming_documents(
                    arrival_number, doc_number, issued_date, received_date, doc_type,
                    issuer, field_code, title, urgency, security_level, signer, due_date,
                    status, agency_id, department_id, assigned_to, extracted_text, created_by, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        101,
                        "4812/UBND-ĐT",
                        today_d,
                        today_d,
                        "Công văn",
                        "UBND TP. Hồ Chí Minh",
                        "DT",
                        "Về tăng cường kiểm tra trật tự xây dựng và mỹ quan đô thị cuối năm",
                        "khan",
                        "thuong",
                        "Phó Chủ tịch UBND TP",
                        "2026-12-10",
                        "da_phan_cong",
                        "UBND",
                        "NNMT",
                        "canbo.nnmt@ubnd.vn",
                        "Yêu cầu UBND các phường rà soát toàn bộ công trình xây dựng trên địa bàn.",
                        "canbo.vp@ubnd.vn",
                        now,
                        now,
                    ),
                    (
                        102,
                        "2105/STC-NS",
                        today_d,
                        today_d,
                        "Hướng dẫn",
                        "Sở Tài chính",
                        "KT",
                        "Hướng dẫn khóa sổ kế toán và quyết toán thu ngân sách nhà nước năm 2026",
                        "thuong",
                        "thuong",
                        "Giám đốc Sở Tài chính",
                        "2026-12-20",
                        "cho_phan_cong",
                        "UBND",
                        "KT",
                        "canbo.kt@ubnd.vn",
                        "Hướng dẫn đối chiếu số liệu kho bạc nhà nước và biểu mẫu quyết toán.",
                        "canbo.vp@ubnd.vn",
                        now,
                        now,
                    ),
                    (
                        103,
                        "89/CV-ĐU",
                        today_d,
                        today_d,
                        "Công văn",
                        "Ban Tổ chức Thành ủy",
                        "KHAC",
                        "Về kiểm điểm, đánh giá chất lượng tổ chức cơ sở Đảng và đảng viên cuối năm",
                        "khan",
                        "thuong",
                        "Trưởng Ban Tổ chức",
                        "2026-12-05",
                        "tiep_nhan",
                        "DU",
                        "DU_XD",
                        "",
                        "Hướng dẫn kiểm điểm tập thể và cá nhân đảng viên thuộc Đảng bộ phường.",
                        "tsh.co@tshorg.vn",
                        now,
                        now,
                    ),
                ],
            )

        out_count = conn.execute("SELECT COUNT(*) AS c FROM outgoing_documents").fetchone()["c"]
        if out_count == 0:
            conn.executemany(
                """
                INSERT INTO outgoing_documents(
                    issue_number, doc_type, title, recipient, urgency, security_level,
                    signer, status, content, agency_id, department_id, created_by, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        "315/BC-UBND",
                        "Báo cáo",
                        "Báo cáo tình hình kinh tế – xã hội tháng 11 và phương hướng tháng 12 năm 2026",
                        "UBND Thành phố; Đảng ủy Phường",
                        "thuong",
                        "thuong",
                        "Chủ tịch UBND Phường",
                        "hoan_thanh",
                        "ỦY BAN NHÂN DÂN                 CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\n"
                        f"{commune_name.upper()}                 Độc lập - Tự do - Hạnh phúc\n\n"
                        "BÁO CÁO\nTình hình kinh tế – xã hội tháng 11 năm 2026",
                        "UBND",
                        "VP",
                        "canbo.vp@ubnd.vn",
                        now,
                        now,
                    ),
                    (
                        "",
                        "Kế hoạch",
                        "Dự thảo Kế hoạch cao điểm đảm bảo an toàn thực phẩm dịp Tết",
                        "Các phòng chuyên môn, Công an Phường, Trạm Y tế",
                        "khan",
                        "thuong",
                        "Phó Chủ tịch UBND Phường",
                        "cho_ky",
                        "Dự thảo Kế hoạch kiểm tra liên ngành an toàn thực phẩm.",
                        "UBND",
                        "VHXH",
                        "canbo.vhxh@ubnd.vn",
                        now,
                        now,
                    ),
                ],
            )

        ind_count = conn.execute("SELECT COUNT(*) AS c FROM socio_economic_indicators").fetchone()["c"]
        if ind_count == 0:
            seed_indicators = [
                # I. Kinh tế (6) — includes 3 Hero KPIs
                ("KT-01", "kinh-te", "I. Kinh tế", "Thu ngân sách nhà nước", "68,5 tỷ đồng", "71,4 tỷ đồng", 104.2, "vuot_ke_hoach", 1, "502.800 tỷ đồng", "Đạt 104,2% dự toán Quận/TP giao", "Thu thuế công thương nghiệp ngoài quốc doanh tăng khá"),
                ("KT-02", "kinh-te", "I. Kinh tế", "Giải ngân đầu tư công", "100% kế hoạch vốn", "91,8% kế hoạch vốn", 91.8, "dang_thuc_hien", 1, "84,5% toàn Thành phố", "Cao hơn bình quân Thành phố 7,3 điểm %", "04 dự án nâng cấp hẻm và thoát nước đang nghiệm thu"),
                ("KT-03", "kinh-te", "I. Kinh tế", "Tăng trưởng GRDP (Giá trị sản xuất thương mại – dịch vụ)", "8,5%", "8,9%", 104.7, "vuot_ke_hoach", 1, "7,8% toàn Thành phố", "Nhóm dẫn đầu khối phường trung tâm", "Thương mại bán lẻ, dịch vụ ăn uống phục hồi mạnh"),
                ("KT-04", "kinh-te", "I. Kinh tế", "Phát triển hộ kinh doanh cá thể mới", "240 hộ", "248 hộ", 103.3, "vuot_ke_hoach", 0, "48.200 hộ toàn TP", "Chiếm 0,51% hộ đăng ký mới", "100% đăng ký thuế điện tử"),
                ("KT-05", "kinh-te", "I. Kinh tế", "Tỷ lệ hộ kinh doanh sử dụng hóa đơn điện tử", "100%", "100%", 100.0, "dat_ke_hoach", 0, "99,4% toàn Thành phố", "Hoàn thành 100% chỉ tiêu", "Phối hợp Đội Thuế rà soát định kỳ"),
                ("KT-06", "kinh-te", "I. Kinh tế", "Tỷ lệ giải ngân vốn sự nghiệp kinh tế chỉnh trang", "95%", "88,5%", 88.5, "dang_thuc_hien", 0, "", "", "Đang quyết toán hạng mục chiếu sáng ngõ hẻm"),
                # II. Văn hóa – xã hội (6) — includes 2 Hero KPIs
                ("VH-01", "van-hoa-xa-hoi", "II. Văn hóa – xã hội", "Bảo hiểm xã hội (Tỷ lệ lực lượng lao động tham gia BHXH)", "52,0%", "52,6%", 101.2, "vuot_ke_hoach", 1, "51,8% toàn Thành phố", "Vượt 0,8 điểm % bình quân TP", "Vận động BHXH tự nguyện tại 6 khu phố"),
                ("VH-02", "van-hoa-xa-hoi", "II. Văn hóa – xã hội", "Bảo hiểm y tế (Tỷ lệ bao phủ BHYT toàn dân)", "95,5%", "96,2%", 100.7, "vuot_ke_hoach", 1, "94,8% toàn Thành phố", "Vượt chỉ tiêu Nghị quyết HĐND", "Hỗ trợ 100% thẻ BHYT hộ cận nghèo"),
                ("VH-03", "van-hoa-xa-hoi", "II. Văn hóa – xã hội", "Tỷ lệ hộ gia đình đạt chuẩn Gia đình văn hóa", "94,0%", "95,1%", 101.1, "dat_ke_hoach", 0, "", "", "6/6 khu phố giữ vững danh hiệu Khu phố văn hóa"),
                ("VH-04", "van-hoa-xa-hoi", "II. Văn hóa – xã hội", "Giảm hộ nghèo theo chuẩn đa chiều mới", "Giảm 18 hộ", "Giảm 20 hộ", 111.1, "vuot_ke_hoach", 0, "", "", "Vượt kế hoạch giảm nghèo bền vững"),
                ("VH-05", "van-hoa-xa-hoi", "II. Văn hóa – xã hội", "Tỷ lệ trẻ em trong độ tuổi đến trường", "100%", "100%", 100.0, "dat_ke_hoach", 0, "", "", "Duy trì chuẩn phổ cập giáo dục"),
                ("VH-06", "van-hoa-xa-hoi", "II. Văn hóa – xã hội", "Kiểm tra an toàn thực phẩm cơ sở kinh doanh ăn uống", "180 cơ sở", "164 cơ sở", 91.1, "dang_thuc_hien", 0, "", "", "Đang mở đợt cao điểm kiểm tra cuối năm"),
                # III. Môi trường – đô thị (5)
                ("MT-01", "moi-truong-do-thi", "III. Môi trường – đô thị", "Tỷ lệ thu gom, xử lý chất thải rắn sinh hoạt trong ngày", "100%", "100%", 100.0, "dat_ke_hoach", 0, "99,2% toàn Thành phố", "Đạt chuẩn 100% thu gom đêm", "Không còn điểm tồn đọng rác qua đêm"),
                ("MT-02", "moi-truong-do-thi", "III. Môi trường – đô thị", "Tỷ lệ hộ dân phân loại rác tại nguồn", "85,0%", "82,4%", 96.9, "dang_thuc_hien", 0, "", "", "Tăng cường tuyên truyền tại Khu phố 3, Khu phố 5"),
                ("MT-03", "moi-truong-do-thi", "III. Môi trường – đô thị", "Xử lý dứt điểm vi phạm trật tự xây dựng phát sinh", "100%", "100%", 100.0, "dat_ke_hoach", 0, "", "", "Kiểm tra 100% công trình có giấy phép xây dựng"),
                ("MT-04", "moi-truong-do-thi", "III. Môi trường – đô thị", "Chỉnh trang mảng xanh, điểm sinh hoạt cộng đồng", "04 điểm", "04 điểm", 100.0, "dat_ke_hoach", 0, "", "", "Hoàn thành xã hội hóa công viên mini Khu phố 2"),
                ("MT-05", "moi-truong-do-thi", "III. Môi trường – đô thị", "Quan trắc tiếng ồn thương mại ban đêm định kỳ", "12 đợt", "Chưa chốt kỳ Q4", 0.0, "chua_co_so_lieu", 0, "", "", "Chờ biên bản đo kiểm liên ngành tháng 12"),
                # IV. CCHC – chuyển đổi số (5) — includes 1 Hero KPI
                ("CC-01", "cai-cach-hanh-chinh", "IV. CCHC – chuyển đổi số", "Hồ sơ đúng hạn", "99,0%", "99,4%", 100.4, "vuot_ke_hoach", 1, "98,7% toàn Thành phố", "Cao hơn trung bình TP 0,7 điểm %", "Trung tâm PVHCC giải quyết trước và đúng hạn 99,4%"),
                ("CC-02", "cai-cach-hanh-chinh", "IV. CCHC – chuyển đổi số", "Tỷ lệ số hóa hồ sơ và kết quả giải quyết TTHC", "95,0%", "96,8%", 101.9, "vuot_ke_hoach", 0, "93,5% toàn Thành phố", "Đứng tốp đầu chuyển đổi số cấp phường", "Ký số 100% kết quả hộ tịch – chứng thực"),
                ("CC-03", "cai-cach-hanh-chinh", "IV. CCHC – chuyển đổi số", "Tỷ lệ thanh toán phí, lệ phí không dùng tiền mặt", "90,0%", "94,2%", 104.7, "vuot_ke_hoach", 0, "", "", "Triển khai biên lai điện tử tích hợp QR"),
                ("CC-04", "cai-cach-hanh-chinh", "IV. CCHC – chuyển đổi số", "Mức độ hài lòng của người dân, tổ chức (SIPAS)", "98,0%", "98,6%", 100.6, "dat_ke_hoach", 0, "", "", "Khảo sát trực tuyến qua mã QR tại quầy Một cửa"),
                ("CC-05", "cai-cach-hanh-chinh", "IV. CCHC – chuyển đổi số", "Tỷ lệ văn bản đi/đến xử lý hoàn toàn trên môi trường mạng", "100%", "100%", 100.0, "dat_ke_hoach", 0, "", "", "Áp dụng chữ ký số chuyên dùng Chính phủ"),
                # V. Quốc phòng – an ninh (5)
                ("QP-01", "quoc-phong-an-ninh", "V. Quốc phòng – an ninh", "Chỉ tiêu giao quân nghĩa vụ quân sự và Công an nhân dân", "100%", "100%", 100.0, "dat_ke_hoach", 0, "", "", "Hoàn thành 100% chỉ tiêu giao quân năm 2026"),
                ("QP-02", "quoc-phong-an-ninh", "V. Quốc phòng – an ninh", "Tỷ lệ điều tra khám phá vụ việc trật tự xã hội", "85,0%", "88,0%", 103.5, "vuot_ke_hoach", 0, "", "", "Hệ thống camera an ninh kết nối trực ban Công an phường"),
                ("QP-03", "quoc-phong-an-ninh", "V. Quốc phòng – an ninh", "Xây dựng Tổ liên gia an toàn PCCC và điểm chữa cháy công cộng", "28 tổ", "30 tổ", 107.1, "vuot_ke_hoach", 0, "", "", "Thực tập phương án PCCC tại 100% hẻm sâu"),
                ("QP-04", "quoc-phong-an-ninh", "V. Quốc phòng – an ninh", "Giải quyết đơn thư khiếu nại, tố cáo thuộc thẩm quyền", "95,0%", "92,0%", 92.0, "dang_thuc_hien", 0, "", "", "Đang đối thoại 01 hồ sơ địa chính tồn đọng"),
                ("QP-05", "quoc-phong-an-ninh", "V. Quốc phòng – an ninh", "Hòa giải thành tại cơ sở", "85,0%", "87,5%", 102.9, "dat_ke_hoach", 0, "", "", "6/6 Tổ hòa giải khu phố hoạt động hiệu quả"),
                # VI. Xây dựng Đảng – hệ thống chính trị (5)
                ("XD-01", "xay-dung-dang", "VI. Xây dựng Đảng – hệ thống chính trị", "Kết nạp đảng viên mới từ nguồn đoàn viên, quần chúng ưu tú", "18 đảng viên", "19 đảng viên", 105.6, "vuot_ke_hoach", 0, "", "", "Đạt 105,6% chỉ tiêu Ban Thường vụ giao"),
                ("XD-02", "xay-dung-dang", "VI. Xây dựng Đảng – hệ thống chính trị", "Tỷ lệ chi bộ trực thuộc hoàn thành tốt nhiệm vụ trở lên", "90,0%", "92,3%", 102.6, "dat_ke_hoach", 0, "", "", "Sinh hoạt chi bộ định kỳ trên Sổ tay đảng viên điện tử"),
                ("XD-03", "xay-dung-dang", "VI. Xây dựng Đảng – hệ thống chính trị", "Cuộc kiểm tra, giám sát chuyên đề theo chương trình năm", "08 cuộc", "08 cuộc", 100.0, "dat_ke_hoach", 0, "", "", "Ủy ban Kiểm tra Đảng ủy hoàn thành 100% kế hoạch"),
                ("XD-04", "xay-dung-dang", "VI. Xây dựng Đảng – hệ thống chính trị", "Mô hình Dân vận khéo đăng ký và được công nhận", "12 mô hình", "11 mô hình", 91.7, "dang_thuc_hien", 0, "", "", "Đang thẩm định 02 mô hình tự quản khu phố"),
                ("XD-05", "xay-dung-dang", "VI. Xây dựng Đảng – hệ thống chính trị", "Chấm điểm xếp loại thi đua khối Mặt trận và đoàn thể năm 2026", "Hoàn thành xuất sắc", "Chờ hội nghị tổng kết", 0.0, "chua_co_so_lieu", 0, "", "", "Tổng hợp hồ sơ chấm điểm trước 15/12/2026"),
            ]
            conn.executemany(
                """
                INSERT INTO socio_economic_indicators(
                    code, group_slug, group_title, name, target_text, actual_text,
                    progress_pct, status, is_hero, city_value_text, ward_share_text, note, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [(*row, now) for row in seed_indicators],
            )

        fb_count = conn.execute("SELECT COUNT(*) AS c FROM citizen_feedbacks").fetchone()["c"]
        if fb_count == 0:
            conn.executemany(
                """
                INSERT INTO citizen_feedbacks(
                    code, title, neighborhood, field_code, severity, status,
                    svg_x, svg_y, agency_id, department_id, satisfaction_score, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    ("PA-2026-01", "Lấn chiếm vỉa hè kinh doanh trước cổng chợ buổi chiều", "Khu phố 1", "DT", "khan", "dang_xu_ly", 28.0, 36.0, "UBND", "NNMT", None, now, now),
                    ("PA-2026-02", "Nắp cối thoát nước hư hỏng tại hẻm 114 Trần Bình Trọng", "Khu phố 2", "GT", "cao", "dang_xu_ly", 46.0, 42.0, "UBND", "KT", None, now, now),
                    ("PA-2026-03", "Tập kết rác sinh hoạt sai giờ quy định gần trường tiểu học", "Khu phố 3", "MT", "trung_binh", "dang_xu_ly", 64.0, 32.0, "UBND", "NNMT", None, now, now),
                    ("PA-2026-04", "Đèn chiếu sáng dân lập chập chờn tại hẻm liên khu 4-5", "Khu phố 4", "DT", "thap", "da_xu_ly", 38.0, 68.0, "UBND", "KT", 96, now, now),
                    ("PA-2026-05", "Tiếng ồn loa kéo quá giờ quy định sau 22h00", "Khu phố 5", "ANTT", "cao", "da_xu_ly", 72.0, 64.0, "UBND", "VP", 94, now, now),
                    ("PA-2026-06", "Đề nghị hướng dẫn thủ tục xác nhận tình trạng hôn nhân trực tuyến", "Khu phố 6", "CCHC", "thap", "da_xu_ly", 82.0, 48.0, "UBND", "VP", 99, now, now),
                ],
            )

        mt_count = conn.execute("SELECT COUNT(*) AS c FROM ward_meetings").fetchone()["c"]
        if mt_count == 0:
            conn.executemany(
                """
                INSERT INTO ward_meetings(
                    title, host_name, room_name, agency_id, starts_at, urgency_bucket, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    ("Giao ban Thường trực UBND rà soát tiến độ giải ngân và TTHC tuần 48", "Chủ tịch UBND Phường", "Phòng họp A (Lầu 2)", "UBND", "2026-11-27T08:00:00", "hom_nay", "sap_dien_ra", now),
                    ("Hội nghị đối thoại hộ kinh doanh về văn minh thương mại – trật tự vỉa hè", "Phó Chủ tịch Kinh tế – Đô thị", "Hội trường lớn UBND", "UBND", "2026-11-28T14:00:00", "tuan_nay", "sap_dien_ra", now),
                    ("Họp Ban Thường vụ Đảng ủy đánh giá công tác phát triển đảng viên Quý IV", "Bí thư Đảng ủy Phường", "Phòng họp Đảng ủy", "DU", "2026-11-29T08:30:00", "tuan_nay", "sap_dien_ra", now),
                    ("Hiệp thương phối hợp giám sát an toàn thực phẩm dịp cuối năm", "Chủ tịch Ủy ban MTTQ", "Phòng họp Khối Vận", "UBMTTQ", "2026-12-02T09:00:00", "thang_toi", "sap_dien_ra", now),
                ],
            )

        conn.execute(
            "UPDATE users_rbac SET rbac_role = 'super_admin' WHERE role = 'owner' AND rbac_role = ''"
        )
        conn.execute(
            "UPDATE users_rbac SET rbac_role = 'specialist' WHERE role != 'owner' AND rbac_role = ''"
        )

        conn.commit()


def get_commune_name(db_path: Path | str | None = None) -> str:
    with get_conn(db_path) as conn:
        try:
            row = conn.execute(
                "SELECT value FROM tenant_meta WHERE key = 'commune_name'"
            ).fetchone()
            if row and row["value"]:
                return str(row["value"])
        except sqlite3.OperationalError:
            pass
    return "UBND xã, phường trung tâm"


def can_access_private_docs(
    actor_email: str,
    target_dept_id: str,
    db_path: Path | str | None = None,
) -> bool:
    email = (actor_email or "").strip().lower()
    if not email:
        return False
    with get_conn(db_path) as conn:
        row = conn.execute(
            "SELECT role, rbac_role, department_id, private_repo_access, active FROM users_rbac WHERE lower(email) = ?",
            (email,),
        ).fetchone()
        if not row or not row["active"]:
            return False
        if row["role"] == "owner" or (row["rbac_role"] or "") in {"super_admin", "ward_admin"}:
            return True
        return bool(row["private_repo_access"]) and row["department_id"] == target_dept_id


_AUDIT_SECRET_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"AIza[0-9A-Za-z_-]{4,}"), "AIza***REDACTED***"),
    (re.compile(r"sk-[0-9A-Za-z_-]{4,}"), "sk-***REDACTED***"),
    (re.compile(r"(?i)(key=)[^&\s\"']+"), r"\1[REDACTED]"),
    (re.compile(r"(?i)(bearer\s+)[0-9A-Za-z._-]+"), r"\1[REDACTED]"),
    (re.compile(r"(?i)(password\s*[:=]\s*)[^\s\"']+"), r"\1[REDACTED]"),
    (re.compile(r"(?i)(ubnd_auth_token=)[^;\s\"']+"), r"\1[REDACTED]"),
)


def _redact_audit_detail(detail: str) -> str:
    cleaned = str(detail or "")
    for pattern, repl in _AUDIT_SECRET_RULES:
        cleaned = pattern.sub(repl, cleaned)
    return cleaned


def log_audit(
    actor_email: str,
    department_id: str,
    module_code: str,
    action: str,
    detail: str,
    db_path: Path | str | None = None,
    *,
    connection: sqlite3.Connection | None = None,
) -> None:
    if connection is None:
        with get_conn(db_path) as conn:
            log_audit(actor_email, department_id, module_code, action, detail, connection=conn)
            conn.commit()
        return
    safe_detail = _redact_audit_detail(detail)
    connection.execute(
        """
        INSERT INTO audit_logs(actor_email, department_id, module_code, action, detail, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (actor_email, department_id, module_code, action, safe_detail, utc_now_iso()),
    )


class EphemeralSessionStore:
    """In-memory session store isolated by (tenant_slug, actor_email, department_id, session_id)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._sessions: dict[str, dict[str, Any]] = {}
        self._blobs: dict[str, dict[str, dict[str, Any]]] = {}

    @staticmethod
    def _compose_key(
        session_id: str,
        tenant_slug: str = "default",
        actor_email: str = "local",
        department_id: str = "VP",
    ) -> str:
        return (
            f"{(tenant_slug or 'default').strip().lower()}"
            f"::{(actor_email or 'local').strip().lower()}"
            f"::{(department_id or 'VP').strip().upper()}"
            f"::{session_id}"
        )

    def get_or_create(
        self,
        session_id: str,
        *,
        tenant_slug: str = "default",
        actor_email: str = "local",
        department_id: str = "VP",
    ) -> dict[str, Any]:
        key = self._compose_key(session_id, tenant_slug, actor_email, department_id)
        with self._lock:
            if key not in self._sessions:
                self._sessions[key] = {
                    "session_id": session_id,
                    "tenant_slug": tenant_slug,
                    "actor_email": actor_email.lower(),
                    "department_id": department_id.upper(),
                    "created_at": utc_now_iso(),
                    "files": [],
                    "messages": [],
                }
            state = self._sessions[key]
            return {
                "session_id": state["session_id"],
                "tenant_slug": state["tenant_slug"],
                "department_id": state["department_id"],
                "created_at": state["created_at"],
                "files": copy.deepcopy(state["files"]),
                "messages": copy.deepcopy(state["messages"]),
            }

    def add_file(
        self,
        session_id: str,
        record: dict[str, Any],
        *,
        raw_bytes: bytes = b"",
        mime_type: str = "application/octet-stream",
        tenant_slug: str = "default",
        actor_email: str = "local",
        department_id: str = "VP",
    ) -> dict[str, Any]:
        key = self._compose_key(session_id, tenant_slug, actor_email, department_id)
        rec = copy.deepcopy(record)
        rec["mime_type"] = mime_type
        rec["has_raw"] = bool(raw_bytes)
        with self._lock:
            if key not in self._sessions:
                self._sessions[key] = {
                    "session_id": session_id,
                    "tenant_slug": tenant_slug,
                    "actor_email": actor_email.lower(),
                    "department_id": department_id.upper(),
                    "created_at": utc_now_iso(),
                    "files": [],
                    "messages": [],
                }
            self._sessions[key]["files"].append(rec)
            if raw_bytes:
                self._blobs.setdefault(key, {})[str(rec["file_id"])] = {
                    "bytes": raw_bytes,
                    "mime_type": mime_type,
                    "filename": str(rec.get("filename", "tai_lieu")),
                }
        return self.get_or_create(
            session_id,
            tenant_slug=tenant_slug,
            actor_email=actor_email,
            department_id=department_id,
        )

    def get_file_blob(
        self,
        session_id: str,
        file_id: str,
        *,
        tenant_slug: str = "default",
        actor_email: str = "local",
        department_id: str = "VP",
    ) -> dict[str, Any] | None:
        key = self._compose_key(session_id, tenant_slug, actor_email, department_id)
        with self._lock:
            blob_map = self._blobs.get(key)
            if not blob_map or file_id not in blob_map:
                return None
            return dict(blob_map[file_id])

    def append_message(
        self,
        session_id: str,
        msg: dict[str, Any],
        *,
        tenant_slug: str = "default",
        actor_email: str = "local",
        department_id: str = "VP",
    ) -> dict[str, Any]:
        key = self._compose_key(session_id, tenant_slug, actor_email, department_id)
        with self._lock:
            if key not in self._sessions:
                self._sessions[key] = {
                    "session_id": session_id,
                    "tenant_slug": tenant_slug,
                    "actor_email": actor_email.lower(),
                    "department_id": department_id.upper(),
                    "created_at": utc_now_iso(),
                    "files": [],
                    "messages": [],
                }
            self._sessions[key]["messages"].append(copy.deepcopy(msg))
        return self.get_or_create(
            session_id,
            tenant_slug=tenant_slug,
            actor_email=actor_email,
            department_id=department_id,
        )

    def wipe(
        self,
        session_id: str,
        *,
        tenant_slug: str = "default",
        actor_email: str = "local",
        department_id: str = "VP",
    ) -> bool:
        key = self._compose_key(session_id, tenant_slug, actor_email, department_id)
        with self._lock:
            existed = key in self._sessions or key in self._blobs
            self._sessions.pop(key, None)
            self._blobs.pop(key, None)
            return existed


SESSION_STORE = EphemeralSessionStore()
