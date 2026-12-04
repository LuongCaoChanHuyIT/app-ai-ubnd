from __future__ import annotations

import re
import unicodedata
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from backend.db import can_access_private_docs, get_commune_name
from backend.services.legal_kb import fold_vietnamese, search_official_docs_smart

APPENDIX_I_SYMBOLS: dict[str, tuple[str, str]] = {
    "quyết định": ("Quyết định", "QĐ-UBND"),
    "kế hoạch": ("Kế hoạch", "KH-UBND"),
    "báo cáo": ("Báo cáo", "BC-UBND"),
    "thông báo": ("Thông báo", "TB-UBND"),
    "tờ trình": ("Tờ trình", "TTr-UBND"),
    "chỉ thị": ("Chỉ thị", "CT-UBND"),
    "chương trình": ("Chương trình", "CTr-UBND"),
    "phương án": ("Phương án", "PA-UBND"),
    "quy chế": ("Quy chế", "QC-UBND"),
    "quy định": ("Quy định", "QyĐ-UBND"),
    "công điện": ("Công điện", "CĐ-UBND"),
    "hướng dẫn": ("Hướng dẫn", "HD-UBND"),
    "giấy mời": ("Giấy mời", "GM-UBND"),
    "biên bản": ("Biên bản", "BB-UBND"),
    "giấy giới thiệu": ("Giấy giới thiệu", "GGT-UBND"),
}

NO_VE_VIEC_TYPES: set[str] = {
    "Kế hoạch",
    "Báo cáo",
    "Chương trình",
    "Phương án",
    "Quy chế",
    "Quy định",
    "Biên bản",
    "Giấy giới thiệu",
}
FOLDED_APPENDIX_I_SYMBOLS: dict[str, tuple[str, str]] = {
    fold_vietnamese(k): v for k, v in APPENDIX_I_SYMBOLS.items()
}

CANONICAL_LEGAL_CITATIONS: dict[str, str] = {
    "72/2025/QH15": "Căn cứ Luật Tổ chức chính quyền địa phương số 72/2025/QH15 ngày 16 tháng 6 năm 2025;",
    "30/2020/NĐ-CP": "Căn cứ Nghị định số 30/2020/NĐ-CP ngày 05 tháng 3 năm 2020 của Chính phủ về công tác văn thư;",
    "60/2014/QH13": "Căn cứ Luật Hộ tịch số 60/2014/QH13 ngày 20 tháng 11 năm 2014;",
    "42/2013/QH13": "Căn cứ Luật Tiếp công dân số 42/2013/QH13 ngày 25 tháng 11 năm 2013;",
    "02/2011/QH13": "Căn cứ Luật Khiếu nại số 02/2011/QH13 ngày 11 tháng 11 năm 2011;",
    "25/2018/QH14": "Căn cứ Luật Tố cáo số 25/2018/QH14 ngày 12 tháng 6 năm 2018;",
    "61/2018/NĐ-CP": "Căn cứ Nghị định số 61/2018/NĐ-CP ngày 23 tháng 4 năm 2018 của Chính phủ về thực hiện cơ chế một cửa, một cửa liên thông trong giải quyết thủ tục hành chính (được sửa đổi, bổ sung tại Nghị định số 107/2021/NĐ-CP);",
    "23/2015/NĐ-CP": "Căn cứ Nghị định số 23/2015/NĐ-CP ngày 16 tháng 02 năm 2015 của Chính phủ về cấp bản sao từ sổ gốc, chứng thực bản sao từ bản chính, chứng thực chữ ký và chứng thực hợp đồng, giao dịch;",
    "83/2015/QH13": "Căn cứ Luật Ngân sách nhà nước số 83/2015/QH13 ngày 25 tháng 6 năm 2015;",
    "58/2024/QH15": "Căn cứ Luật Đầu tư công số 58/2024/QH15 ngày 29 tháng 11 năm 2024;",
    "15/2017/QH14": "Căn cứ Luật Quản lý, sử dụng tài sản công số 15/2017/QH14 ngày 21 tháng 6 năm 2017;",
    "01/2021/NĐ-CP": "Căn cứ Nghị định số 01/2021/NĐ-CP ngày 04 tháng 01 năm 2021 của Chính phủ về đăng ký doanh nghiệp và hộ kinh doanh;",
    "38/2019/QH14": "Căn cứ Luật Quản lý thuế số 38/2019/QH14 ngày 13 tháng 6 năm 2019;",
    "85/2019/TT-BTC": "Căn cứ Thông tư số 85/2019/TT-BTC ngày 29 tháng 11 năm 2019 của Bộ trưởng Bộ Tài chính hướng dẫn về phí và lệ phí thuộc thẩm quyền quyết định của Hội đồng nhân dân tỉnh, thành phố trực thuộc Trung ương;",
    "20/2021/NĐ-CP": "Căn cứ Nghị định số 20/2021/NĐ-CP ngày 15 tháng 3 năm 2021 của Chính phủ quy định chính sách trợ giúp xã hội đối với đối tượng bảo trợ xã hội (được sửa đổi, bổ sung tại Nghị định số 76/2024/NĐ-CP);",
    "02/2020/UBTVQH14": "Căn cứ Pháp lệnh Ưu đãi người có công với cách mạng số 02/2020/UBTVQH14 ngày 09 tháng 12 năm 2020;",
    "110/2018/NĐ-CP": "Căn cứ Nghị định số 110/2018/NĐ-CP ngày 29 tháng 8 năm 2018 của Chính phủ quy định về quản lý và tổ chức lễ hội;",
    "86/2023/NĐ-CP": "Căn cứ Nghị định số 86/2023/NĐ-CP ngày 07 tháng 12 năm 2023 của Chính phủ quy định về khung tiêu chuẩn và trình tự, thủ tục, hồ sơ xét tặng danh hiệu Gia đình văn hóa, Thôn, tổ dân phố văn hóa, Xã, phường, thị trấn tiêu biểu;",
    "07/2021/NĐ-CP": "Căn cứ Nghị định số 07/2021/NĐ-CP ngày 27 tháng 01 năm 2021 của Chính phủ quy định chuẩn nghèo đa chiều giai đoạn 2021 - 2025;",
    "102/2016/QH13": "Căn cứ Luật Trẻ em số 102/2016/QH13 ngày 05 tháng 4 năm 2016;",
    "31/2024/QH15": "Căn cứ Luật Đất đai số 31/2024/QH15 ngày 18 tháng 01 năm 2024;",
    "101/2024/NĐ-CP": "Căn cứ Nghị định số 101/2024/NĐ-CP ngày 29 tháng 7 năm 2024 của Chính phủ quy định về điều tra cơ bản đất đai; đăng ký, cấp Giấy chứng nhận quyền sử dụng đất, quyền sở hữu tài sản gắn liền với đất và Hệ thống thông tin đất đai;",
    "123/2024/NĐ-CP": "Căn cứ Nghị định số 123/2024/NĐ-CP ngày 04 tháng 10 năm 2024 của Chính phủ quy định về xử phạt vi phạm hành chính trong lĩnh vực đất đai;",
    "72/2020/QH14": "Căn cứ Luật Bảo vệ môi trường số 72/2020/QH14 ngày 17 tháng 11 năm 2020;",
    "45/2022/NĐ-CP": "Căn cứ Nghị định số 45/2022/NĐ-CP ngày 07 tháng 7 năm 2022 của Chính phủ quy định về xử phạt vi phạm hành chính trong lĩnh vực bảo vệ môi trường;",
    "16/2022/NĐ-CP": "Căn cứ Nghị định số 16/2022/NĐ-CP ngày 28 tháng 01 năm 2022 của Chính phủ quy định xử phạt vi phạm hành chính về xây dựng;",
    "318/2022/QĐ-TTg": "Căn cứ Quyết định số 318/2022/QĐ-TTg ngày 08 tháng 3 năm 2022 của Thủ tướng Chính phủ ban hành Bộ tiêu chí quốc gia về xã nông thôn mới và Bộ tiêu chí quốc gia về xã nông thôn mới nâng cao;",
    "24/2026/QĐ-UBND": "Căn cứ Quyết định số 24/2026/QĐ-UBND ngày 15 tháng 8 năm 2026 của Ủy ban nhân dân Thành phố ban hành Quy chế phối hợp quản lý đất đai, trật tự xây dựng và bảo vệ môi trường cấp xã, phường;",
}

EXPIRED_LAWS_REGISTRY: list[tuple[str, str, str]] = [
    ("45/2013/QH13", "Luật Đất đai năm 2013 (45/2013/QH13)", "Luật Đất đai số 31/2024/QH15"),
    ("luật đất đai năm 2013", "Luật Đất đai năm 2013", "Luật Đất đai số 31/2024/QH15"),
    ("luật đất đai 2013", "Luật Đất đai 2013", "Luật Đất đai số 31/2024/QH15"),
    ("55/2014/QH13", "Luật Bảo vệ môi trường năm 2014 (55/2014/QH13)", "Luật Bảo vệ môi trường số 72/2020/QH14"),
    ("91/2019/NĐ-CP", "Nghị định 91/2019/NĐ-CP về xử phạt đất đai", "Nghị định số 123/2024/NĐ-CP"),
    ("136/2013/NĐ-CP", "Nghị định 136/2013/NĐ-CP về bảo trợ xã hội", "Nghị định số 20/2021/NĐ-CP và Nghị định số 76/2024/NĐ-CP"),
    ("110/2004/NĐ-CP", "Nghị định 110/2004/NĐ-CP về công tác văn thư", "Nghị định số 30/2020/NĐ-CP"),
    ("01/2011/TT-BNV", "Thông tư 01/2011/TT-BNV về thể thức văn bản", "Nghị định số 30/2020/NĐ-CP"),
    ("77/2015/QH13", "Luật Tổ chức chính quyền địa phương 2015 (77/2015/QH13)", "Luật Tổ chức chính quyền địa phương số 72/2025/QH15"),
]

CHU_TICH_PERSONAL_TRIGGERS: tuple[str, ...] = (
    "xử phạt",
    "vi phạm hành chính",
    "vphc",
    "khắc phục hậu quả",
    "cưỡng chế",
    "ngừng thi công",
    "đình chỉ thi công",
    "khiếu nại",
    "tố cáo",
    "đối thoại",
    "gia đình văn hóa",
    "khen thưởng",
    "giấy khen",
    "thành lập tổ",
    "tổ kiểm tra",
    "tổ công tác",
    "tổ rà soát",
    "hội đồng hòa giải",
    "hội đồng tư vấn",
    "ban chỉ đạo",
    "ban tổ chức",
    "hộ nghèo",
    "hộ cận nghèo",
    "thoát nghèo",
    "trợ cấp xã hội",
    "bảo trợ xã hội",
    "cách ly trẻ em",
    "can thiệp khẩn cấp",
)
FOLDED_CHU_TICH_PERSONAL_TRIGGERS: tuple[str, ...] = tuple(
    fold_vietnamese(t) for t in CHU_TICH_PERSONAL_TRIGGERS
)

COLLOQUIAL_WORDS_REGEX = re.compile(
    r"(?<!\w)(ko|dc|đc|ok|okay|thanks|thank|nhé|nha|lun|bik|ntn|j)(?!\w)",
    flags=re.IGNORECASE,
)
COLLOQUIAL_PHRASES: tuple[str, ...] = (
    "vì vậy nên là",
    "tụi mình",
    "anh em",
    "hên xui",
    "nói chung là",
)


def parse_commune_identity(commune_name: str) -> tuple[str, str, str]:
    """Return (unit_upper_line, unit_display, place_name) per Nghị định 30/2020/NĐ-CP."""
    norm = unicodedata.normalize("NFC", commune_name or "UBND Phường Trung Tâm")
    raw = " ".join(norm.split()).strip()
    stripped = re.sub(
        r"^(?:ủy\s+ban\s+nhân\s+dân|uy\s+ban\s+nhan\s+dan|ubnd)\s+",
        "",
        raw,
        flags=re.IGNORECASE,
    ).strip()
    if not stripped:
        stripped = "Xã, phường trung tâm"

    unit_upper = stripped.upper()

    # Extract dateline place_name per Phụ lục I NĐ 30/2020/NĐ-CP & Luật 72/2025/QH15:
    # "Phường Bến Nghé" -> "Bến Nghé"; "Đặc khu Phú Quốc" -> "Phú Quốc";
    # "Phường 1" or Roman-numeral "Phường IV" keeps "Phường 1" / "Phường IV"
    place_candidate = stripped
    m = re.match(
        r"^(?:phường|xã|thị\s+trấn|đặc\s+khu)\s+(.+)$",
        stripped,
        flags=re.IGNORECASE,
    )
    if m:
        tail = m.group(1).strip()
        is_roman = bool(re.fullmatch(r"[IVXLCDM]+", tail, flags=re.IGNORECASE))
        if not tail.isdigit() and not is_roman and len(tail) > 1:
            place_candidate = tail
    elif "xã, phường" in stripped.lower():
        place_candidate = re.sub(
            r"^xã\s*,\s*phường\s+",
            "",
            stripped,
            flags=re.IGNORECASE,
        ).strip().title() or "Trung Tâm"

    return unit_upper, stripped, place_candidate


PARTY_DOC_SYMBOLS: dict[str, str] = {
    "Công văn": "CV/ĐU",
    "Quyết định": "QĐ/ĐU",
    "Nghị quyết": "NQ/ĐU",
    "Kế hoạch": "KH/ĐU",
    "Báo cáo": "BC/ĐU",
    "Thông báo": "TB/ĐU",
    "Tờ trình": "TTr/ĐU",
    "Chỉ thị": "CT/ĐU",
    "Chương trình": "CTr/ĐU",
    "Phương án": "PA/ĐU",
    "Quy chế": "QC/ĐU",
    "Quy định": "QĐ/ĐU",
    "Công điện": "CĐ/ĐU",
    "Hướng dẫn": "HD/ĐU",
    "Giấy mời": "GM/ĐU",
    "Biên bản": "BB/ĐU",
    "Giấy giới thiệu": "GGT/ĐU",
}


def format_nd30_dateline(target_date: date | None = None) -> str:
    """Format date per Phụ lục I Nghị định 30/2020/NĐ-CP (zero-pad days <10 and months 01, 02 only)."""
    d = target_date or date.today()
    day_fmt = f"{d.day:02d}" if d.day < 10 else str(d.day)
    month_fmt = f"{d.month:02d}" if d.month in {1, 2} else str(d.month)
    return f"ngày {day_fmt} tháng {month_fmt} năm {d.year}"


def resolve_doc_symbol_and_kind(
    doc_type: str, dept_code: str, agency_id: str = "UBND"
) -> tuple[str, str]:
    raw_norm = unicodedata.normalize("NFC", doc_type or "Công văn")
    key = " ".join(raw_norm.strip().lower().split())
    folded = fold_vietnamese(raw_norm)
    if key in APPENDIX_I_SYMBOLS:
        canonical_type, ubnd_sym = APPENDIX_I_SYMBOLS[key]
    elif folded in FOLDED_APPENDIX_I_SYMBOLS:
        canonical_type, ubnd_sym = FOLDED_APPENDIX_I_SYMBOLS[folded]
    elif key == "công văn" or folded == "cong van":
        canonical_type, ubnd_sym = ("Công văn", f"UBND-{dept_code}")
    else:
        canonical_type, ubnd_sym = (raw_norm.strip().title(), f"UBND-{dept_code}")

    ag = (agency_id or "UBND").strip().upper()
    if ag == "DU":
        return (canonical_type, PARTY_DOC_SYMBOLS.get(canonical_type, "CV/ĐU"))
    if ag == "UBMTTQ":
        if canonical_type == "Công văn":
            return (canonical_type, "MTTQ-BTT")
        return (canonical_type, ubnd_sym.replace("-UBND", "-MTTQ"))
    return (canonical_type, ubnd_sym)


def _lower_first_unless_acronym(text: str) -> str:
    if not text:
        return text
    first_word = text.split()[0]
    if len(first_word) >= 2 and first_word.isupper():
        return text
    for proper_prefix in ("UBND", "HĐND", "MTTQ", "TTHC", "VPHC", "NĐ-CP", "Bộ phận"):
        if text.startswith(proper_prefix):
            return text
    return text[0].lower() + text[1:]


def clean_subject_title(raw_title: str, canonical_doc_type: str) -> str:
    """Strip duplicate 'Về việc' / 'V/v' prefixes and format subject per Phụ lục I NĐ 30/2020/NĐ-CP."""
    cleaned = " ".join(unicodedata.normalize("NFC", raw_title or "").split()).strip()
    prefix_re = re.compile(
        r"^\s*(?:về\s+việc|ve\s+viec|v\s*/\s*v)\s*[:\-–]?\s*",
        flags=re.IGNORECASE,
    )
    while prefix_re.match(cleaned):
        cleaned = prefix_re.sub("", cleaned, count=1).strip()

    # Strip redundant leading doc_type name (accented or unaccented, e.g., "Kế hoạch..." / "Ke hoach...")
    folded_dtype = fold_vietnamese(canonical_doc_type)
    dtype_patterns = [re.escape(canonical_doc_type)]
    if folded_dtype and folded_dtype != canonical_doc_type.lower():
        dtype_patterns.append(re.escape(folded_dtype))
    dtype_prefix_re = re.compile(
        r"^\s*(?:" + "|".join(dtype_patterns) + r")\s*[:\-–]?\s+",
        flags=re.IGNORECASE,
    )
    if dtype_prefix_re.match(cleaned):
        cleaned = dtype_prefix_re.sub("", cleaned, count=1).strip()
        while prefix_re.match(cleaned):
            cleaned = prefix_re.sub("", cleaned, count=1).strip()

    if not cleaned:
        cleaned = "thực hiện nhiệm vụ chuyên môn tại địa phương"

    if canonical_doc_type in NO_VE_VIEC_TYPES:
        return cleaned[0].upper() + cleaned[1:]
    if canonical_doc_type == "Công văn":
        return f"V/v {_lower_first_unless_acronym(cleaned)}"
    return f"Về việc {_lower_first_unless_acronym(cleaned)}"


def _format_vn_date(iso_date: str) -> str:
    m = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})$", (iso_date or "").strip())
    if not m:
        return ""
    year, month_s, day_s = m.group(1), m.group(2), m.group(3)
    day_i = int(day_s)
    month_i = int(month_s)
    day_fmt = f"{day_i:02d}" if day_i < 10 else str(day_i)
    month_fmt = f"{month_i:02d}" if month_i in {1, 2} else str(month_i)
    return f"ngày {day_fmt} tháng {month_fmt} năm {year}"


def format_legal_basis_line(doc: dict[str, Any]) -> str:
    """Render 100% grammatical Vietnamese clerical 'Căn cứ ...;' clause."""
    doc_num = unicodedata.normalize("NFC", doc.get("doc_number") or "").strip()
    if doc_num in CANONICAL_LEGAL_CITATIONS:
        return CANONICAL_LEGAL_CITATIONS[doc_num]

    doc_type = unicodedata.normalize("NFC", doc.get("doc_type") or "Văn bản").strip()
    raw_title = re.sub(
        r"\s*\([^)]*\)\s*",
        " ",
        unicodedata.normalize("NFC", doc.get("title") or ""),
    ).strip()
    raw_title = " ".join(raw_title.split())
    issuer = unicodedata.normalize("NFC", doc.get("issuer") or "").strip()
    date_phrase = _format_vn_date(doc.get("issued_date") or "")
    date_part = f" {date_phrase}" if date_phrase else ""

    if doc_type.lower() in {"luật", "bộ luật", "pháp lệnh"} or raw_title.lower().startswith(("luật ", "pháp lệnh ")):
        law_name = raw_title if raw_title.lower().startswith(("luật ", "bộ luật ", "pháp lệnh ")) else f"{doc_type} {raw_title}"
        if doc_num:
            law_name = re.sub(
                r"\s+(?:số\s+)?" + re.escape(doc_num) + r"$",
                "",
                law_name,
                flags=re.IGNORECASE,
            ).strip()
        return f"Căn cứ {law_name} số {doc_num}{date_part};"

    # Strip duplicate leading doc_type and optional repeated doc_number in title
    topic = re.sub(r"^\s*" + re.escape(doc_type) + r"\s+", "", raw_title, flags=re.IGNORECASE).strip()
    if doc_num:
        topic = re.sub(
            r"^(?:số\s+)?" + re.escape(doc_num) + r"\s*",
            "",
            topic,
            flags=re.IGNORECASE,
        ).strip()
    if not topic.lower().startswith(("về ", "quy định ", "ban hành ", "hướng dẫn ", "sửa đổi ")):
        topic = f"về {topic[0].lower() + topic[1:]}" if topic else ""
    else:
        topic = topic[0].lower() + topic[1:]
    issuer_part = f" của {issuer}" if issuer else ""
    topic_part = f" {topic}" if topic else ""
    return f"Căn cứ {doc_type} số {doc_num}{date_part}{issuer_part}{topic_part};"


def resolve_issuing_authority(
    authority_mode: str,
    canonical_doc_type: str,
    title: str,
    key_points: str,
) -> str:
    mode = (authority_mode or "auto").strip().lower()
    if mode in {"ubnd", "chu_tich"}:
        return mode

    # Auto classification based on Law on Organization of Local Government 72/2025/QH15:
    # Công văn, Kế hoạch, Báo cáo, Tờ trình, Chương trình, Quy chế are issued in the name of collective UBND ("TM. ỦY BAN NHÂN DÂN")
    if canonical_doc_type in {"Công văn", "Kế hoạch", "Báo cáo", "Tờ trình", "Chương trình", "Quy chế"}:
        return "ubnd"

    combined = unicodedata.normalize("NFC", f"{title} {key_points}").lower()
    combined_folded = fold_vietnamese(combined)
    if any(trig in combined for trig in CHU_TICH_PERSONAL_TRIGGERS) or any(
        trig in combined_folded for trig in FOLDED_CHU_TICH_PERSONAL_TRIGGERS
    ):
        return "chu_tich"
    if (
        canonical_doc_type == "Thông báo"
        and ("lịch tiếp công dân" in combined or "lich tiep cong dan" in combined_folded)
        and ("chủ tịch" in combined or "chu tich" in combined_folded)
    ):
        return "chu_tich"
    return "ubnd"


def sanitize_llm_nd30_body(raw_text: str) -> list[str]:
    """Strip duplicate NĐ30 headers/footers/fences from LLM output and return clean body clauses."""
    if not raw_text:
        return []
    cleaned_block = re.sub(r"```[a-zA-Z0-9_-]*\s*|\s*```", "", raw_text).strip()
    lines: list[str] = []

    stop_prefixes = (
        "nơi nhận",
        "tm. ủy ban nhân dân",
        "tm. ubnd",
        "tm. ban thường vụ",
        "tm. ban thường trực",
        "kt. chủ tịch",
        "kt. bí thư",
        "tl. chủ tịch",
        "quyền chủ tịch",
        "thư ký",
        "(chữ ký số",
        "(ký, ghi rõ",
        "(ký, đóng dấu",
    )
    skip_exact_upper = {
        "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM",
        "ĐỘC LẬP - TỰ DO - HẠNH PHÚC",
        "ĐẢNG CỘNG SẢN VIỆT NAM",
        "QUYẾT ĐỊNH",
        "QUYẾT ĐỊNH:",
        "CÔNG VĂN",
        "TỜ TRÌNH",
        "KẾ HOẠCH",
        "BÁO CÁO",
        "THÔNG BÁO",
        "CHƯƠNG TRÌNH",
        "PHƯƠNG ÁN",
        "ĐỀ ÁN",
        "QUY CHẾ",
        "QUY ĐỊNH",
        "HƯỚNG DẪN",
        "CHỈ THỊ",
        "BIÊN BẢN",
        "GIẤY MỜI",
        "GIẤY GIỚI THIỆU",
        "CÔNG ĐIỆN",
        "CHỦ TỊCH",
        "PHÓ CHỦ TỊCH",
        "BÍ THƯ",
        "PHÓ BÍ THƯ",
    }

    in_kinh_gui_block = False
    for raw_ln in cleaned_block.splitlines():
        ln = raw_ln.strip()
        if not ln:
            in_kinh_gui_block = False
            continue
        # Convert markdown links [Label](https://...) -> Label before stripping markdown tokens
        ln_unlinked = re.sub(r"\[([^\]]+)\]\(\s*https?://[^)]+\)", r"\1", ln)
        ln_no_md = re.sub(r"[*_`#]+", "", ln_unlinked).strip()
        if not ln_no_md:
            continue
        upper = ln_no_md.upper()
        lower = ln_no_md.lower()

        if any(lower.startswith(sp) for sp in stop_prefixes) or upper in {"CHỦ TỊCH", "PHÓ CHỦ TỊCH"}:
            break
        if re.match(r"^kính\s+gửi\s*:", lower):
            # If "Kính gửi:" has no inline recipient, skip subsequent bullet recipients until blank line or Căn cứ/Điều
            after_colon = re.sub(r"^kính\s+gửi\s*:\s*", "", ln_no_md, flags=re.IGNORECASE).strip()
            in_kinh_gui_block = (not after_colon) or after_colon.endswith(";")
            continue
        if in_kinh_gui_block:
            if re.match(r"^[-•+]\s*", ln_no_md) and not re.match(
                r"^[-•+]\s*(?:căn\s+cứ|điều\s+\d+)", lower
            ):
                if ln_no_md.endswith("."):
                    in_kinh_gui_block = False
                continue
            in_kinh_gui_block = False
        if upper in skip_exact_upper:
            continue
        if (
            "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM" in upper
            or "ĐỘC LẬP - TỰ DO - HẠNH PHÚC" in upper
            or "ĐẢNG CỘNG SẢN VIỆT NAM" in upper
        ):
            continue
        if upper.startswith(
            (
                "ỦY BAN NHÂN DÂN",
                "CHỦ TỊCH ỦY BAN NHÂN DÂN",
                "ĐẢNG BỘ ",
                "ĐẢNG ỦY ",
                "BAN THƯỜNG VỤ ĐẢNG ỦY",
                "ỦY BAN MTTQ",
                "BAN THƯỜNG TRỰC ỦY BAN MTTQ",
            )
        ):
            continue
        if re.match(
            r"^(?:số\s*:|số\s+\d|về\s+việc\b|v/v\b|căn\s+cứ\b|theo\s+đề\s+nghị\s+của\b|trân\s+trọng\s+kính\s+mời\s*:|trân\s+trọng\s+giới\s+thiệu\s*:|điện\s*:)",
            lower,
        ):
            continue
        if re.search(r"ngày\s+(?:\d{1,2}|\.{2,})\s+tháng\s+(?:\d{1,2}|\.{2,})\s+năm\s+\d{4}", lower):
            continue
        if re.match(r"^(?:I|II|III|IV|V|VI)\.\s+[A-ZÀ-Ỹ0-9\s,:;/()-]{4,}$", ln_no_md):
            continue
        if "có hiệu lực thi hành kể từ ngày ký" in lower or "có hiệu lực kể từ ngày ký" in lower:
            continue

        stripped = re.sub(
            r"^(?:điều\s+\d+\s*[.:-]\s*|\d+\s*[.):-]\s*|[-•+]\s*)",
            "",
            ln_no_md,
            flags=re.IGNORECASE,
        ).strip()
        stripped = re.sub(r"\[[^\]]*\]", "", stripped)
        stripped = stripped.replace("...", "").replace("…", "")
        stripped = re.sub(r"\./\.$", ".", stripped).strip()
        stripped = re.sub(r"\s+([.,;:!?])", r"\1", " ".join(stripped.split()))
        if len(stripped) >= 12:
            lines.append(stripped)

    return lines[:8]


def build_nd30_draft(
    department: dict[str, Any],
    doc_type: str,
    title: str,
    key_points: str,
    recipient: str = "Các bộ phận chuyên môn trực thuộc UBND",
    actor_email: str = "tsh.co@tshorg.vn",
    authority_mode: str = "auto",
    db_path: Path | str | None = None,
    custom_body_lines: list[str] | None = None,
    agency_id: str = "UBND",
    issued_date: date | None = None,
) -> dict[str, Any]:
    dept_id = department["id"]
    dept_code = department["code"]
    ag_upper = (agency_id or "UBND").strip().upper()
    commune_raw = get_commune_name(db_path)
    unit_upper, unit_display, place_name = parse_commune_identity(commune_raw)
    canonical_type, symbol_code = resolve_doc_symbol_and_kind(doc_type, dept_code, ag_upper)
    def _two_col(left_col: str, right_col: str, min_width: int = 32) -> str:
        pad = max(len(left_col) + 4, min_width)
        return f"{left_col:<{pad}}{right_col}"

    dateline_phrase = format_nd30_dateline(issued_date)
    symbol_prefix = f"Số: ...-{symbol_code}" if ag_upper == "DU" else f"Số: .../{symbol_code}"
    symbol_dateline_row = _two_col(symbol_prefix, f"{place_name}, {dateline_phrase}")
    subject_line = clean_subject_title(title, canonical_type)
    resolved_auth = resolve_issuing_authority(authority_mode, canonical_type, title, key_points)

    allow_private = can_access_private_docs(actor_email, dept_id, db_path)
    matched_docs = search_official_docs_smart(
        f"{title} {key_points}",
        dept_id,
        include_private=allow_private,
        fallback_on_empty=False,
        db_path=db_path,
    )
    public_matched = [d for d in matched_docs if d["tier"] in {"trung_uong", "dia_phuong"}][:2]

    legal_bases = [
        CANONICAL_LEGAL_CITATIONS["72/2025/QH15"],
    ]
    for d in public_matched:
        if d["doc_number"] != "72/2025/QH15":
            clause = format_legal_basis_line(d)
            if clause not in legal_bases:
                legal_bases.append(clause)
    if len(legal_bases) == 1:
        legal_bases.append(CANONICAL_LEGAL_CITATIONS["30/2020/NĐ-CP"])

    if custom_body_lines:
        raw_points = [
            p.strip(" -•\t")
            for p in custom_body_lines
            if p and p.strip(" -•\t")
        ]
    else:
        raw_points = [
            p.strip(" -•\t")
            for p in re.split(r"[;\n]+", key_points or "")
            if p.strip(" -•\t")
        ]
    if not raw_points:
        raw_points = [
            f"Giao bộ phận {department['name']} chủ trì rà soát hồ sơ, tham mưu tổ chức thực hiện đúng quy định pháp luật và tiến độ đề ra.",
            "Các bộ phận chuyên môn, Trưởng thôn/Tổ trưởng tổ dân phố phối hợp cung cấp thông tin, tuyên truyền và giám sát thực hiện tại cơ sở.",
            f"Định kỳ tổng hợp kết quả, báo cáo lãnh đạo UBND {unit_display} xem xét, chỉ đạo kịp thời.",
        ]

    if ag_upper == "DU":
        signer_block = "TM. BAN THƯỜNG VỤ ĐẢNG ỦY\n                                 BÍ THƯ"
        header_block = (
            _two_col(f"ĐẢNG BỘ {unit_upper}", "ĐẢNG CỘNG SẢN VIỆT NAM")
            + f"\nĐẢNG ỦY {unit_upper}\n"
        )
        luu_line = f"- Lưu: VPĐU, {dept_code}."
        middle_rcpts = [
            f"- Thường trực Đảng ủy {unit_display} (để b/c);",
            "- Các chi bộ trực thuộc;",
        ]
    elif ag_upper == "UBMTTQ":
        signer_block = "TM. BAN THƯỜNG TRỰC\n                                 CHỦ TỊCH"
        header_block = (
            _two_col("ỦY BAN MTTQ VIỆT NAM", "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM")
            + "\n"
            + _two_col(unit_upper, "Độc lập - Tự do - Hạnh phúc")
            + "\n"
        )
        luu_line = "- Lưu: VT, MTTQ."
        middle_rcpts = [
            f"- Thường trực Đảng ủy, UBND {unit_display};",
            "- Ban Công tác Mặt trận các khu phố;",
        ]
    else:
        if resolved_auth == "chu_tich":
            signer_block = "CHỦ TỊCH"
        else:
            signer_block = "TM. ỦY BAN NHÂN DÂN\n                                 CHỦ TỊCH"
        header_block = (
            _two_col("ỦY BAN NHÂN DÂN", "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM")
            + "\n"
            + _two_col(unit_upper, "Độc lập - Tự do - Hạnh phúc")
            + "\n"
        )
        luu_line = f"- Lưu: VT, {dept_code}."
        middle_rcpts = [
            f"- Thường trực Đảng ủy, HĐND {unit_display} (để b/c);",
            f"- Các Phó Chủ tịch UBND {unit_display};",
        ]

    # Build Nơi nhận without self-listing CHỦ TỊCH when CHỦ TỊCH signs directly
    if canonical_type == "Quyết định":
        last_art_num = len(raw_points) + 1
        first_recipient = f"- Như Điều {last_art_num};"
    elif canonical_type in {"Công văn", "Tờ trình", "Giấy mời", "Giấy giới thiệu", "Công điện"}:
        first_recipient = "- Như trên;"
    else:
        first_recipient = f"- {recipient};"

    noi_nhan_lines = [
        f"Nơi nhận:                        {signer_block}",
        first_recipient,
        *middle_rcpts,
        luu_line,
        "                                 (Chữ ký số, đóng dấu)",
    ]

    def _end_sentence(s: str) -> str:
        t = s.rstrip()
        return t if t.endswith((".", "!", "?", ";", ":")) else f"{t}."

    org_subject_name = {
        "DU": f"Ban Thường vụ Đảng ủy {unit_display}",
        "UBMTTQ": f"Ban Thường trực Ủy ban MTTQ Việt Nam {unit_display}",
    }.get(
        ag_upper,
        f"Chủ tịch Ủy ban nhân dân {unit_display}"
        if resolved_auth == "chu_tich"
        else f"Ủy ban nhân dân {unit_display}",
    )

    if canonical_type == "Công văn":
        numbered_body = "\n".join(f"{idx}. {_end_sentence(pt)}" for idx, pt in enumerate(raw_points, start=1))
        basis_intro = (
            f"Thực hiện chương trình công tác của Đảng bộ {unit_display}"
            if ag_upper == "DU"
            else legal_bases[-1].rstrip(";.")
        )
        draft_text = (
            f"{header_block}"
            f"{symbol_dateline_row}\n"
            f"{subject_line}\n\n"
            f"Kính gửi: {recipient}\n\n"
            f"{basis_intro}; nhằm bảo đảm tiến độ nhiệm vụ trọng tâm tại địa phương, "
            f"{org_subject_name} đề nghị triển khai các nội dung sau:\n"
            f"{numbered_body}\n\n"
            f"Đề nghị {recipient} nghiêm túc tổ chức thực hiện; nếu có vướng mắc kịp thời phản ánh qua "
            f"bộ phận {department['name']} để tổng hợp, báo cáo./.\n\n"
            + "\n".join(noi_nhan_lines)
        )
    elif canonical_type == "Quyết định":
        if ag_upper == "DU":
            promulgator = f"BAN THƯỜNG VỤ ĐẢNG ỦY {unit_upper}"
        elif ag_upper == "UBMTTQ":
            promulgator = f"BAN THƯỜNG TRỰC ỦY BAN MTTQ VIỆT NAM {unit_upper}"
        else:
            promulgator = (
                f"CHỦ TỊCH ỦY BAN NHÂN DÂN {unit_upper}"
                if resolved_auth == "chu_tich"
                else f"ỦY BAN NHÂN DÂN {unit_upper}"
            )
        articles = "\n".join(f"Điều {idx}. {_end_sentence(pt)}" for idx, pt in enumerate(raw_points, start=1))
        next_art = len(raw_points) + 1
        proposer_line = (
            f"Theo đề nghị của {department['name']}."
            if ag_upper in {"DU", "UBMTTQ"}
            else f"Theo đề nghị của Công chức phụ trách bộ phận {department['name']}."
        )
        draft_text = (
            f"{header_block}"
            f"{symbol_dateline_row}\n\n"
            f"QUYẾT ĐỊNH\n"
            f"{subject_line}\n\n"
            f"{promulgator}\n\n"
            + "\n".join(legal_bases)
            + f"\n{proposer_line}\n\n"
            f"QUYẾT ĐỊNH:\n\n"
            f"{articles}\n"
            f"Điều {next_art}. Quyết định này có hiệu lực thi hành kể từ ngày ký. "
            f"Bộ phận {department['name']} và {recipient} chịu trách nhiệm thi hành Quyết định này./.\n\n"
            + "\n".join(noi_nhan_lines)
        )
    elif canonical_type == "Tờ trình":
        numbered_body = "\n".join(f"{idx}. {_end_sentence(pt)}" for idx, pt in enumerate(raw_points, start=1))
        bases_period = legal_bases[:-1] + [legal_bases[-1].rstrip(";.") + "."]
        draft_text = (
            f"{header_block}"
            f"{symbol_dateline_row}\n\n"
            f"TỜ TRÌNH\n"
            f"{subject_line}\n\n"
            f"Kính gửi: {recipient}\n\n"
            + "\n".join(bases_period)
            + f"\n\n{org_subject_name} kính trình {recipient} xem xét, phê duyệt các nội dung trọng tâm sau:\n"
            f"{numbered_body}\n\n"
            f"{org_subject_name} kính trình {recipient} xem xét, quyết định./.\n\n"
            + "\n".join(noi_nhan_lines)
        )
    elif canonical_type == "Giấy mời":
        prep_lines = "\n".join(f"- {_end_sentence(pt)}" for pt in raw_points)
        meet_date = format_nd30_dateline((issued_date or date.today()) + timedelta(days=2))
        draft_text = (
            f"{header_block}"
            f"{symbol_dateline_row}\n\n"
            f"GIẤY MỜI\n"
            f"{subject_line}\n\n"
            f"Trân trọng kính mời: {recipient}.\n\n"
            f"{org_subject_name} tổ chức buổi làm việc với các nội dung cụ thể như sau:\n"
            f"1. Thành phần: Lãnh đạo {unit_display}, đại diện {department['name']} và thành phần được mời.\n"
            f"2. Thời gian: 08 giờ 00 phút, {meet_date}.\n"
            f"3. Địa điểm: Phòng họp trụ sở {unit_display}.\n"
            f"4. Nội dung và phân công chuẩn bị:\n{prep_lines}\n\n"
            f"Đề nghị các đại biểu sắp xếp công việc tham dự đúng thành phần và thời gian quy định./.\n\n"
            + "\n".join(noi_nhan_lines)
        )
    elif canonical_type == "Biên bản":
        discussion_lines = "\n".join(f"{idx}. {_end_sentence(pt)}" for idx, pt in enumerate(raw_points, start=1))
        draft_text = (
            f"{header_block}"
            f"{symbol_dateline_row}\n\n"
            f"BIÊN BẢN\n"
            f"{subject_line}\n\n"
            f"Hôm nay, vào lúc 08 giờ 30 phút, {dateline_phrase}, tại trụ sở {unit_display}, chúng tôi gồm:\n\n"
            f"I. THÀNH PHẦN THAM DỰ\n"
            f"1. Chủ trì: Đại diện Lãnh đạo {unit_display}.\n"
            f"2. Thư ký: Công chức bộ phận {department['name']}.\n"
            f"3. Thành phần tham gia: {recipient}.\n\n"
            f"II. NỘI DUNG LÀM VIỆC\n"
            f"{discussion_lines}\n\n"
            f"III. KẾT LUẬN VÀ THỐNG NHẤT\n"
            f"Các thành viên tham dự thống nhất nội dung biên bản để phối hợp tổ chức thực hiện theo đúng quy định pháp luật.\n"
            f"Biên bản kết thúc vào lúc 10 giờ 30 phút cùng ngày, đã đọc lại cho toàn thể thành phần tham dự cùng nghe, nhất trí thông qua và ký tên dưới đây./.\n\n"
            f"THƯ KÝ                           NGƯỜI CHỦ TRÌ\n"
            f"(Ký, ghi rõ họ tên)              (Ký, ghi rõ họ tên, đóng dấu)"
        )
    elif canonical_type == "Giấy giới thiệu":
        valid_until = format_nd30_dateline((issued_date or date.today()) + timedelta(days=15))
        purpose_clean = clean_subject_title(title, "Báo cáo")
        draft_text = (
            f"{header_block}"
            f"{symbol_dateline_row}\n\n"
            f"GIẤY GIỚI THIỆU\n\n"
            f"{org_subject_name}\n"
            f"Trân trọng giới thiệu:\n"
            f"Ông/Bà: Cán bộ chuyên trách bộ phận {department['name']}.\n"
            f"Chức vụ: Công chức {department['name']} — {unit_display}.\n"
            f"Được cử đến: {recipient}.\n"
            f"Về việc: {_end_sentence(purpose_clean)}\n\n"
            f"Đề nghị Quý cơ quan, đơn vị tạo điều kiện thuận lợi để Ông/Bà có tên nêu trên hoàn thành nhiệm vụ.\n"
            f"Giấy này có giá trị đến hết {valid_until}./.\n\n"
            + "\n".join(noi_nhan_lines)
        )
    elif canonical_type == "Công điện":
        numbered_body = "\n".join(f"{idx}. {_end_sentence(pt)}" for idx, pt in enumerate(raw_points, start=1))
        basis_intro = legal_bases[-1].rstrip(";.")
        draft_text = (
            f"{header_block}"
            f"{symbol_dateline_row}\n\n"
            f"CÔNG ĐIỆN\n"
            f"{subject_line}\n\n"
            f"{org_subject_name.upper()} ĐIỆN:\n"
            f"- {recipient};\n"
            f"- Bộ phận {department['name']}.\n\n"
            f"{basis_intro}; trước yêu cầu xử lý khẩn trương nhiệm vụ tại địa bàn, yêu cầu triển khai ngay các nội dung sau:\n"
            f"{numbered_body}\n\n"
            f"Yêu cầu các đơn vị, bộ phận nghiêm túc trực ban, tổ chức thực hiện và báo cáo kết quả kịp thời./.\n\n"
            + "\n".join(noi_nhan_lines)
        )
    else:
        # Kế hoạch, Báo cáo, Thông báo, Chương trình, Hướng dẫn, Quy chế, Quy định, Phương án...
        numbered_body = "\n".join(f"{idx}. {_end_sentence(pt)}" for idx, pt in enumerate(raw_points, start=1))
        bases_period = legal_bases[:-1] + [legal_bases[-1].rstrip(";.") + "."]
        header_bases = (
            f"Căn cứ Quy chế làm việc của Đảng ủy {unit_display}."
            if ag_upper == "DU"
            else "\n".join(bases_period)
        )
        section_one = "I. KẾT QUẢ VÀ NỘI DUNG ĐÁNH GIÁ" if canonical_type == "Báo cáo" else "I. NỘI DUNG TRIỂN KHAI TRỌNG TÂM"
        section_two = "II. ĐỀ XUẤT, KIẾN NGHỊ" if canonical_type == "Báo cáo" else "II. TỔ CHỨC THỰC HIỆN"
        draft_text = (
            f"{header_block}"
            f"{symbol_dateline_row}\n\n"
            f"{canonical_type.upper()}\n"
            f"{subject_line}\n\n"
            + header_bases
            + f"\n\n{section_one}\n{numbered_body}\n\n"
            f"{section_two}\n"
            f"Giao bộ phận {department['name']} chủ trì theo dõi, đôn đốc thực hiện {canonical_type.lower()} này, "
            f"tổng hợp kết quả báo cáo theo quy định./.\n\n"
            + "\n".join(noi_nhan_lines)
        )

    return {
        "department_id": dept_id,
        "doc_type": doc_type,
        "title": title,
        "authority_mode": resolved_auth,
        "symbol": f"...-{symbol_code}" if ag_upper == "DU" else f".../{symbol_code}",
        "draft_text": draft_text,
    }


def audit_nd30_draft(
    department_id: str,
    doc_type: str,
    draft_text: str,
    db_path: Path | str | None = None,
    agency_id: str = "UBND",
) -> dict[str, Any]:
    text = unicodedata.normalize("NFC", draft_text or "")
    text_upper = text.upper()
    text_lower = text.lower()
    text_folded = fold_vietnamese(text)
    ag_clean = (agency_id or "").strip().upper()
    header_zone = "\n".join(text_upper.splitlines()[:3]).lstrip()
    if "ĐẢNG CỘNG SẢN VIỆT NAM" in header_zone or (
        ag_clean == "DU" and "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM" not in header_zone
    ):
        eff_agency = "DU"
    elif header_zone.startswith("ỦY BAN MTTQ") or (
        ag_clean == "UBMTTQ" and not header_zone.startswith("ỦY BAN NHÂN DÂN")
    ):
        eff_agency = "UBMTTQ"
    else:
        eff_agency = "UBND"
    canonical_type, expected_symbol = resolve_doc_symbol_and_kind(
        doc_type, department_id, eff_agency
    )

    score = 100
    issues: list[dict[str, str]] = []

    def add_issue(
        code: str,
        criterion_id: str,
        penalty: int,
        severity: str,
        message: str,
        suggestion: str,
    ) -> None:
        nonlocal score
        score -= penalty
        issues.append(
            {
                "code": code,
                "criterion_id": criterion_id,
                "severity": severity,
                "message": message,
                "suggestion": suggestion,
            }
        )

    # =========================================================================
    # 1. BỐ CỤC & THỂ THỨC (NGHỊ ĐỊNH 30/2020/NĐ-CP)
    # =========================================================================
    bo_cuc_notes: list[str] = []
    bo_cuc_fail = False
    bo_cuc_warn = False

    if eff_agency == "DU":
        if "ĐẢNG CỘNG SẢN VIỆT NAM" not in text_upper or ("ĐẢNG ỦY" not in text_upper and "ĐẢNG BỘ" not in text_upper):
            bo_cuc_fail = True
            bo_cuc_notes.append("Thiếu tiêu đề 'ĐẢNG CỘNG SẢN VIỆT NAM' hoặc tên cấp ủy ban hành theo Quy định 66-QĐ/TW.")
            add_issue(
                "MISSING_PARTY_HEADER",
                "bo_cuc",
                18,
                "error",
                "Thiếu tiêu đề 'ĐẢNG CỘNG SẢN VIỆT NAM' hoặc tên Đảng ủy ban hành.",
                "Trình bày tên Đảng bộ / Đảng ủy góc trên trái và 'ĐẢNG CỘNG SẢN VIỆT NAM' góc trên phải theo Quy định 66-QĐ/TW.",
            )
    elif "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM" not in text_upper or "ĐỘC LẬP - TỰ DO - HẠNH PHÚC" not in text_upper:
        bo_cuc_fail = True
        bo_cuc_notes.append("Thiếu Quốc hiệu hoặc Tiêu ngữ chuẩn.")
        add_issue(
            "MISSING_NATIONAL_HEADER",
            "bo_cuc",
            18,
            "error",
            "Thiếu Quốc hiệu 'CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM' hoặc Tiêu ngữ 'Độc lập - Tự do - Hạnh phúc'.",
            "Bổ sung đầy đủ Quốc hiệu (in hoa, cỡ chữ 12–13, đứng đậm) và Tiêu ngữ ở góc trên bên phải theo Phụ lục I Nghị định 30/2020/NĐ-CP.",
        )

    if not re.search(r"ngày\s+(?:\d{1,2}|\.{2,})\s+tháng\s+(?:\d{1,2}|\.{2,})\s+năm\s+\d{4}", text_lower):
        bo_cuc_warn = True
        bo_cuc_notes.append("Thiếu địa danh và mốc ngày tháng năm ban hành.")
        add_issue(
            "MISSING_DATELINE",
            "bo_cuc",
            10,
            "warning",
            "Chưa ghi nhận dòng địa danh và ngày, tháng, năm ban hành văn bản đúng quy chuẩn.",
            "Bổ sung dòng '[Địa danh], ngày ... tháng ... năm 2026' (ngày < 10 và tháng 01, 02 có số 0 phía trước).",
        )

    if canonical_type == "Biên bản":
        if "THƯ KÝ" not in text_upper or "CHỦ TRÌ" not in text_upper:
            bo_cuc_fail = True
            bo_cuc_notes.append("Biên bản thiếu khối chữ ký 'THƯ KÝ' và 'NGƯỜI CHỦ TRÌ'.")
            add_issue(
                "MISSING_MINUTES_SIGNERS",
                "bo_cuc",
                14,
                "error",
                "Biên bản thiếu hai cột chữ ký 'THƯ KÝ' và 'NGƯỜI CHỦ TRÌ' ở cuối văn bản.",
                "Trình bày hai cột chữ ký THƯ KÝ (bên trái) và NGƯỜI CHỦ TRÌ (bên phải) theo mẫu Biên bản Phụ lục III Nghị định 30/2020/NĐ-CP.",
            )
    elif "NƠI NHẬN" not in text_upper:
        bo_cuc_fail = True
        bo_cuc_notes.append("Thiếu mục 'Nơi nhận:'.")
        add_issue(
            "MISSING_NOI_NHAN",
            "bo_cuc",
            14,
            "error",
            "Thiếu khối 'Nơi nhận:' ở cuối văn bản.",
            "Bổ sung mục 'Nơi nhận:' ngang hàng với quyền hạn, chức vụ của người ký.",
        )
    elif eff_agency == "DU":
        if not re.search(r"lưu\s*:\s*(?:vpđu|vt)", text_lower):
            bo_cuc_fail = True
            bo_cuc_notes.append("Mục Nơi nhận thiếu dòng 'Lưu: VPĐU...'.")
            add_issue(
                "MISSING_LUU_VPDU",
                "bo_cuc",
                12,
                "error",
                "Khối Nơi nhận thiếu dòng lưu trữ 'Lưu: VPĐU...'.",
                "Thêm dòng '- Lưu: VPĐU.' ở cuối mục Nơi nhận theo Quy định 66-QĐ/TW.",
            )
    elif not re.search(r"lưu\s*:\s*vt", text_lower):
        bo_cuc_fail = True
        bo_cuc_notes.append("Mục Nơi nhận thiếu dòng 'Lưu: VT, ...'.")
        add_issue(
            "MISSING_LUU_VT",
            "bo_cuc",
            12,
            "error",
            "Khối Nơi nhận thiếu dòng lưu trữ bắt buộc 'Lưu: VT, [Chữ viết tắt đơn vị soạn thảo].'.",
            f"Thêm dòng '- Lưu: VT, {department_id}.' ở dòng cuối cùng của mục Nơi nhận theo khoản 9 Điều 8 Nghị định 30/2020/NĐ-CP.",
        )

    # Check (a): Duplicate "Về việc Về việc" / "V/v V/v"
    if re.search(r"\b(?:về\s+việc|v/v)\s+(?:về\s+việc|v/v)\b", text_lower):
        bo_cuc_fail = True
        bo_cuc_notes.append("Trích yếu bị lặp tiền tố 'Về việc' / 'V/v'.")
        add_issue(
            "DUPLICATE_VE_VIEC",
            "bo_cuc",
            15,
            "error",
            "Phát hiện lỗi lặp tiền tố 'Về việc Về việc' hoặc 'V/v Về việc' trong trích yếu nội dung.",
            "Lược bỏ tiền tố thừa; chỉ giữ duy nhất một tiền tố ('Về việc' cho Quyết định/Thông báo/Tờ trình, 'V/v' cho Công văn).",
        )

    # Check (a2): Wrong "Về việc" on Báo cáo / Kế hoạch
    if canonical_type in {"Kế hoạch", "Báo cáo"}:
        non_empty_lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        for idx, ln in enumerate(non_empty_lines[:-1]):
            if ln.upper() == canonical_type.upper():
                subj = non_empty_lines[idx + 1]
                if re.match(r"^(?:về\s+việc|v/v)\b", subj, flags=re.IGNORECASE):
                    bo_cuc_fail = True
                    bo_cuc_notes.append(f"{canonical_type} không dùng tiền tố 'Về việc' ở dòng trích yếu.")
                    add_issue(
                        "WRONG_PREFIX_ON_REPORT_OR_PLAN",
                        "bo_cuc",
                        12,
                        "error",
                        f"Văn bản loại '{canonical_type}' đang gắn cụm từ 'Về việc'/'V/v' đầu trích yếu sai mẫu Phụ lục I Nghị định 30/2020/NĐ-CP.",
                        f"Xóa chữ 'Về việc' dưới dòng {canonical_type.upper()}, viết trực tiếp nội dung trích yếu (ví dụ: 'Kết quả công tác...').",
                    )
                break

    # Check (c): Symbol mismatch against doc_type & agency standard
    if eff_agency == "DU":
        if f"-{expected_symbol.lower()}" not in text_lower:
            bo_cuc_fail = True
            bo_cuc_notes.append(f"Ký hiệu văn bản Đảng chưa khớp chuẩn 'Số: ...-{expected_symbol}'.")
            add_issue(
                "SYMBOL_MISMATCH",
                "bo_cuc",
                14,
                "error",
                f"Số và ký hiệu văn bản Đảng chưa đúng mẫu 'Số: ...-{expected_symbol}' theo Quy định 66-QĐ/TW.",
                f"Sửa dòng số và ký hiệu thành 'Số: ...-{expected_symbol}'.",
            )
    elif eff_agency == "UBMTTQ":
        if f"/{expected_symbol.lower()}" not in text_lower:
            bo_cuc_fail = True
            bo_cuc_notes.append(f"Ký hiệu văn bản Mặt trận chưa khớp chuẩn '.../{expected_symbol}'.")
            add_issue(
                "SYMBOL_MISMATCH",
                "bo_cuc",
                14,
                "error",
                f"Số và ký hiệu văn bản Mặt trận thiếu '/{expected_symbol}'.",
                f"Sửa dòng số và ký hiệu thành 'Số: .../{expected_symbol}'.",
            )
    elif canonical_type == "Công văn":
        has_valid_cv_sym = bool(re.search(r"/ubnd-[a-z0-9]+", text_lower)) and "/cv-ubnd" not in text_lower
        if not has_valid_cv_sym:
            bo_cuc_fail = True
            bo_cuc_notes.append(f"Ký hiệu Công văn chưa đúng chuẩn '.../UBND-{department_id}'.")
            add_issue(
                "SYMBOL_MISMATCH",
                "bo_cuc",
                14,
                "error",
                f"Ký hiệu văn bản chưa khớp thể thức Công văn (Công văn không viết tắt CV-UBND mà ghi .../UBND-{department_id}).",
                f"Sửa dòng số và ký hiệu thành 'Số: .../UBND-{department_id}'.",
            )
    else:
        if f"/{expected_symbol.lower()}" not in text_lower:
            bo_cuc_fail = True
            bo_cuc_notes.append(f"Ký hiệu văn bản lệch loại '{canonical_type}' (cần '{expected_symbol}').")
            add_issue(
                "SYMBOL_MISMATCH",
                "bo_cuc",
                16,
                "error",
                f"Số và ký hiệu văn bản không khớp với loại văn bản '{canonical_type}' (thiếu '/{expected_symbol}').",
                f"Đổi ký hiệu văn bản thành 'Số: .../{expected_symbol}' theo Phụ lục I Nghị định 30/2020/NĐ-CP.",
            )

    bo_cuc_status = "khong_dat" if bo_cuc_fail else ("can_ra_soat" if bo_cuc_warn else "dat")
    bo_cuc_detail = (
        " ".join(bo_cuc_notes)
        if bo_cuc_notes
        else f"Đầy đủ Quốc hiệu, Tiêu ngữ, ký hiệu '{expected_symbol}', trích yếu, địa danh và khối Nơi nhận/Lưu: VT đúng Nghị định 30/2020/NĐ-CP."
    )

    # =========================================================================
    # 2. CĂN CỨ PHÁP LÝ
    # =========================================================================
    can_cu_notes: list[str] = []
    can_cu_fail = False
    can_cu_warn = False

    has_can_cu = (
        ("CĂN CỨ" in text_upper)
        or (canonical_type in {"Công văn", "Công điện"} and "THỰC HIỆN" in text_upper)
        or canonical_type in {"Giấy mời", "Biên bản", "Giấy giới thiệu"}
    )
    if not has_can_cu:
        can_cu_warn = True
        can_cu_notes.append("Chưa viện dẫn căn cứ pháp lý hoặc văn bản chỉ đạo đầu văn bản.")
        add_issue(
            "MISSING_LEGAL_BASIS",
            "can_cu",
            18,
            "warning",
            "Dự thảo chưa nêu căn cứ pháp lý trực tiếp (Luật Tổ chức chính quyền địa phương và văn bản chuyên ngành).",
            "Bổ sung các dòng 'Căn cứ ...;' đối với văn bản pháp quy đang còn hiệu lực thi hành.",
        )

    # Check (d1): Expired laws (NFC + unaccented ASCII parity)
    for expired_token, expired_label, replacement_law in EXPIRED_LAWS_REGISTRY:
        folded_tok = fold_vietnamese(expired_token)
        if expired_token.lower() in text_lower or (folded_tok and folded_tok in text_folded):
            can_cu_fail = True
            can_cu_notes.append(f"Viện dẫn văn bản đã hết hiệu lực: {expired_label}.")
            add_issue(
                "EXPIRED_LEGAL_BASIS",
                "can_cu",
                25,
                "error",
                f"Dự thảo đang viện dẫn '{expired_label}' đã hết hiệu lực pháp luật!",
                f"Thay thế ngay bằng '{replacement_law}' đang có hiệu lực hiện hành.",
            )

    # Check (d2): Clumsy grammar ("Căn cứ Luật số ... về Luật ...", "về Nghị định ...")
    if re.search(r"căn\s+cứ\s+(?:luật|nghị\s+định|thông\s+tư|quyết\s+định)[^\n;]{0,60}\bvề\s+(?:luật|nghị\s+định|thông\s+tư|quyết\s+định)\b", text_lower):
        can_cu_fail = True
        can_cu_notes.append("Câu 'Căn cứ' diễn đạt lủng củng lặp danh từ loại văn bản ('... về Luật/Nghị định ...').")
        add_issue(
            "AWKWARD_CAN_CU_GRAMMAR",
            "can_cu",
            12,
            "error",
            "Cấu trúc câu 'Căn cứ ... về Luật/Nghị định ...' sai ngữ pháp văn bản hành chính nhà nước.",
            "Viết chuẩn tên gọi văn bản: ví dụ 'Căn cứ Luật Đất đai số 31/2024/QH15 ngày 18 tháng 01 năm 2024;'.",
        )

    can_cu_status = "khong_dat" if can_cu_fail else ("can_ra_soat" if can_cu_warn else "dat")
    can_cu_detail = (
        " ".join(can_cu_notes)
        if can_cu_notes
        else "Các căn cứ pháp lý được trình bày đúng ngữ pháp hành chính và đang còn hiệu lực thi hành."
    )

    # =========================================================================
    # 3. THẨM QUYỀN BAN HÀNH & CHỮ KÝ
    # =========================================================================
    tq_notes: list[str] = []
    tq_fail = False
    tq_warn = False

    has_tm_ubnd = "TM. ỦY BAN NHÂN DÂN" in text_upper
    has_kt_ct = "KT. CHỦ TỊCH" in text_upper
    has_chu_tich_sig = "CHỦ TỊCH" in text_upper

    if canonical_type == "Biên bản":
        has_valid_sig = "THƯ KÝ" in text_upper and "CHỦ TRÌ" in text_upper
    elif eff_agency == "DU":
        has_valid_sig = any(k in text_upper for k in ("BÍ THƯ", "BAN THƯỜNG VỤ", "T/M ĐẢNG ỦY", "TM. ĐẢNG ỦY"))
    elif eff_agency == "UBMTTQ":
        has_valid_sig = "BAN THƯỜNG TRỰC" in text_upper or has_chu_tich_sig
    else:
        has_valid_sig = has_tm_ubnd or has_chu_tich_sig

    if not has_valid_sig:
        tq_warn = True
        tq_notes.append("Thiếu thể thức quyền hạn, chức vụ người ký.")
        add_issue(
            "MISSING_SIGNER_AUTHORITY",
            "tham_quyen",
            18,
            "error",
            "Chưa ghi rõ chức vụ và thẩm quyền người ký ban hành văn bản.",
            "Ghi đúng quyền hạn, chức vụ người ký theo cơ quan ban hành (TM. ỦY BAN NHÂN DÂN / CHỦ TỊCH, TM. BAN THƯỜNG VỤ / BÍ THƯ, hoặc THƯ KÝ - NGƯỜI CHỦ TRÌ).",
        )

    if canonical_type == "Giấy giới thiệu" and "CÓ GIÁ TRỊ ĐẾN HẾT" not in text_upper:
        tq_warn = True
        tq_notes.append("Giấy giới thiệu thiếu thời hạn hiệu lực ('Giấy này có giá trị đến hết ngày...').")
        add_issue(
            "MISSING_GGT_EXPIRY",
            "tham_quyen",
            12,
            "warning",
            "Giấy giới thiệu chưa ghi rõ thời hạn hiệu lực sử dụng.",
            "Bổ sung dòng 'Giấy này có giá trị đến hết ngày ... tháng ... năm ...' cuối Giấy giới thiệu.",
        )

    if eff_agency == "UBND" and canonical_type == "Quyết định":
        if "ĐIỀU 1" not in text_upper:
            tq_fail = True
            tq_notes.append("Quyết định thiếu kết cấu 'Điều 1...'.")
            add_issue(
                "MISSING_DIEU_1",
                "tham_quyen",
                15,
                "error",
                "Văn bản loại 'Quyết định' không có kết cấu điều khoản ('Điều 1. ...').",
                "Trình bày nội dung Quyết định theo Điều 1, Điều 2... và điều khoản hiệu lực, trách nhiệm thi hành.",
            )
        if "CHỊU TRÁCH NHIỆM THI HÀNH" not in text_upper and "HIỆU LỰC" not in text_upper:
            tq_warn = True
            tq_notes.append("Quyết định thiếu điều khoản hiệu lực và trách nhiệm thi hành.")
            add_issue(
                "MISSING_EXECUTION_ARTICLE",
                "tham_quyen",
                10,
                "warning",
                "Quyết định chưa nêu rõ hiệu lực thi hành và các bộ phận/cá nhân chịu trách nhiệm thi hành.",
                "Bổ sung điều khoản cuối: 'Quyết định này có hiệu lực kể từ ngày ký. Văn phòng HĐND và UBND... chịu trách nhiệm thi hành.'.",
            )

        # Check (e): Contradiction between promulgation line and signature block
        body_before_qd = text_upper.split("QUYẾT ĐỊNH:")[0] if "QUYẾT ĐỊNH:" in text_upper else text_upper
        promulgates_as_chairman = bool(re.search(r"CHỦ\s+TỊCH\s+ỦY\s+BAN\s+NHÂN\s+DÂN", body_before_qd))
        promulgates_as_ubnd_collective = (
            not promulgates_as_chairman
            and len(re.findall(r"ỦY\s+BAN\s+NHÂN\s+DÂN", body_before_qd)) >= 2
        )

        if promulgates_as_chairman and has_tm_ubnd:
            tq_fail = True
            tq_notes.append("Mâu thuẫn thẩm quyền: phần mở đầu ghi 'CHỦ TỊCH ỦY BAN NHÂN DÂN ... QUYẾT ĐỊNH:' nhưng cuối văn bản lại ký 'TM. ỦY BAN NHÂN DÂN'.")
            add_issue(
                "AUTHORITY_SIGNATURE_CONTRADICTION",
                "tham_quyen",
                22,
                "error",
                "Mâu thuẫn nghiêm trọng thẩm quyền ban hành: dòng thẩm quyền ghi cá nhân 'CHỦ TỊCH ỦY BAN NHÂN DÂN' nhưng phần chữ ký lại ghi thay mặt tập thể 'TM. ỦY BAN NHÂN DÂN'.",
                "Nếu thuộc thẩm quyền riêng Chủ tịch UBND (xử phạt VPHC, khiếu nại, Gia đình văn hóa...), xóa dòng 'TM. ỦY BAN NHÂN DÂN' và chỉ ký 'CHỦ TỊCH'.",
            )
        elif promulgates_as_ubnd_collective and has_chu_tich_sig and not has_tm_ubnd:
            tq_fail = True
            tq_notes.append("Mâu thuẫn thẩm quyền: Quyết định của tập thể UBND nhưng phần chữ ký thiếu 'TM. ỦY BAN NHÂN DÂN'.")
            add_issue(
                "MISSING_TM_ON_COLLECTIVE_DECISION",
                "tham_quyen",
                20,
                "error",
                "Quyết định ban hành nhân danh tập thể 'ỦY BAN NHÂN DÂN' nhưng chữ ký cuối trang không ghi 'TM. ỦY BAN NHÂN DÂN'.",
                "Thêm dòng 'TM. ỦY BAN NHÂN DÂN' phía trên chức vụ 'CHỦ TỊCH' theo khoản 7 Điều 8 Nghị định 30/2020/NĐ-CP.",
            )
    elif eff_agency == "UBND" and canonical_type != "Biên bản":
        speaks_as_collective_ubnd = (
            bool(re.search(r"(?<!chủ tịch\s)ủy\s+ban\s+nhân\s+dân\s+[^\n]{0,50}\b(?:đề\s+nghị|kính\s+trình|báo\s+cáo|thông\s+báo|ban\s+hành)", text_lower))
            or canonical_type in {"Kế hoạch", "Báo cáo", "Tờ trình"}
        )
        speaks_as_personal_chairman = bool(
            re.search(r"chủ\s+tịch\s+ủy\s+ban\s+nhân\s+dân\s+[^\n]{0,50}\b(?:đề\s+nghị|yêu\s+cầu|thông\s+báo)", text_lower)
        )
        if speaks_as_collective_ubnd and not speaks_as_personal_chairman and has_chu_tich_sig and not has_tm_ubnd and not has_kt_ct:
            tq_fail = True
            tq_notes.append(f"Mâu thuẫn thẩm quyền: {canonical_type} ban hành nhân danh tập thể UBND nhưng chữ ký cuối văn bản thiếu 'TM. ỦY BAN NHÂN DÂN'.")
            add_issue(
                "MISSING_TM_ON_COLLECTIVE_DOC",
                "tham_quyen",
                20,
                "error",
                f"Văn bản '{canonical_type}' ban hành nhân danh tập thể 'ỦY BAN NHÂN DÂN' nhưng phần chữ ký cuối trang thiếu dòng 'TM. ỦY BAN NHÂN DÂN'.",
                "Bổ sung dòng 'TM. ỦY BAN NHÂN DÂN' phía trên chức vụ 'CHỦ TỊCH' theo khoản 7 Điều 8 Nghị định 30/2020/NĐ-CP.",
            )

    # Check self-listing signer in Nơi nhận
    if has_chu_tich_sig and not has_kt_ct and re.search(r"-\s*chủ\s+tịch\s*(?:,|ubnd)", text_lower):
        tq_warn = True
        tq_notes.append("Mục Nơi nhận tự liệt kê lại chính Chủ tịch (người trực tiếp ký).")
        add_issue(
            "SELF_LISTED_IN_NOI_NHAN",
            "tham_quyen",
            8,
            "warning",
            "Chủ tịch UBND trực tiếp ký nhưng mục Nơi nhận vẫn ghi '- Chủ tịch, các PCT UBND...'.",
            "Đổi thành '- Thường trực Đảng ủy, HĐND (để b/c);' và '- Các Phó Chủ tịch UBND;'.",
        )

    tq_status = "khong_dat" if tq_fail else ("can_ra_soat" if tq_warn else "dat")
    tq_detail = (
        " ".join(tq_notes)
        if tq_notes
        else "Thẩm quyền ban hành, kết cấu văn bản và chữ ký thống nhất, đúng phạm vi UBND / Chủ tịch UBND cấp xã."
    )

    # =========================================================================
    # 4. TÍNH LOGIC & KHẢ THI NGHIỆP VỤ
    # =========================================================================
    logic_notes: list[str] = []
    logic_fail = False
    logic_warn = False

    has_ellipsis = "..." in text or "…" in text
    bracket_placeholders = re.findall(r"\[(?:điền|nhập|số|tên|ngày)[^\]]*\]", text, flags=re.IGNORECASE)

    if bracket_placeholders:
        logic_fail = True
        logic_notes.append(f"Còn trường trống chưa điền thông tin: {', '.join(bracket_placeholders[:3])}.")
        add_issue(
            "UNFILLED_BRACKET_PLACEHOLDERS",
            "logic",
            14,
            "error",
            f"Dự thảo còn ô giữ chỗ chưa hoàn thiện dữ liệu thực tế: {', '.join(bracket_placeholders[:3])}.",
            "Điền đầy đủ tên đơn vị, số tiền, mốc thời gian cụ thể trước khi trình Lãnh đạo ký ban hành.",
        )
    if has_ellipsis:
        logic_warn = True
        logic_notes.append("Còn dấu ba chấm '...' tại mục Số văn bản hoặc nội dung chờ hoàn thiện.")
        add_issue(
            "UNFILLED_ELLIPSIS",
            "logic",
            8,
            "warning",
            "Còn ký hiệu chờ '...' trong dự thảo (ví dụ tại mục Số văn bản).",
            "Rà soát nội dung số liệu và cấp số văn bản đi tại bộ phận Văn thư ngay sau khi Lãnh đạo ký duyệt.",
        )

    logic_status = "khong_dat" if logic_fail else ("can_ra_soat" if logic_warn else "dat")
    logic_detail = (
        " ".join(logic_notes)
        if logic_notes
        else "Bố cục điều khoản và số liệu thống nhất, không còn trường bỏ trống trước khi phát hành."
    )

    # =========================================================================
    # 5. CHÍNH TẢ & VĂN PHONG HÀNH CHÍNH
    # =========================================================================
    found_slang: list[str] = []
    for m in COLLOQUIAL_WORDS_REGEX.finditer(text):
        tok = m.group(1).lower()
        if tok not in found_slang:
            found_slang.append(tok)
    for phr in COLLOQUIAL_PHRASES:
        if phr in text_lower and phr not in found_slang:
            found_slang.append(phr)

    if found_slang:
        add_issue(
            "COLLOQUIAL_SLANG",
            "van_phong",
            16,
            "error",
            f"Phát hiện từ viết tắt tuỳ tiện / khẩu ngữ sai chuẩn văn phong hành chính: {', '.join(found_slang)}.",
            "Thay toàn bộ từ viết tắt/khẩu ngữ bằng thuật ngữ hành chính trang trọng, tường minh ('không', 'được', 'do đó', 'các bộ phận chuyên môn').",
        )
        van_phong_status = "khong_dat"
        van_phong_detail = f"Phát hiện từ ngữ khẩu ngữ / viết tắt không phù hợp văn phong hành chính: {', '.join(found_slang)}."
    else:
        van_phong_status = "dat"
        van_phong_detail = "Ngôn ngữ khách quan, lịch sự, chuẩn mực văn phong hành chính công vụ."

    criteria = [
        {
            "id": "bo_cuc",
            "name": "Bố cục & Thể thức NĐ 30/2020",
            "status": bo_cuc_status,
            "detail": bo_cuc_detail,
        },
        {
            "id": "can_cu",
            "name": "Căn cứ pháp lý",
            "status": can_cu_status,
            "detail": can_cu_detail,
        },
        {
            "id": "tham_quyen",
            "name": "Thẩm quyền ban hành & Chữ ký",
            "status": tq_status,
            "detail": tq_detail,
        },
        {
            "id": "logic",
            "name": "Tính logic & Khả thi nghiệp vụ",
            "status": logic_status,
            "detail": logic_detail,
        },
        {
            "id": "van_phong",
            "name": "Chính tả & Văn phong hành chính",
            "status": van_phong_status,
            "detail": van_phong_detail,
        },
    ]

    final_score = max(0, min(100, score))
    issue_count = len(issues)
    return {
        "score": final_score,
        "doc_type": doc_type,
        "department_id": department_id,
        "criteria": criteria,
        "issues": issues,
        "summary": (
            f"Dự thảo đạt {final_score}/100 điểm chuẩn hóa Nghị định 30/2020/NĐ-CP "
            f"(phát hiện {issue_count} điểm lưu ý/cần chỉnh sửa). "
            "Cán bộ tham mưu rà soát kỹ trước khi trình Lãnh đạo UBND ký ban hành."
        ),
    }


ND30_BASE_DOC_TYPE_CATALOG: list[dict[str, str]] = [
    {
        "slug": "cong-van",
        "doc_type": "Công văn",
        "symbol_hint": ".../UBND-VP",
        "category": "Điều hành thường xuyên",
        "description": "Trao đổi nghiệp vụ, đôn đốc tiến độ, phúc đáp cơ quan cấp trên và công dân.",
    },
    {
        "slug": "quyet-dinh",
        "doc_type": "Quyết định",
        "symbol_hint": ".../QĐ-UBND",
        "category": "Áp dụng pháp luật",
        "description": "Thành lập tổ công tác, phê duyệt phương án, khen thưởng, xử lý hành chính.",
    },
    {
        "slug": "thong-bao",
        "doc_type": "Thông báo",
        "symbol_hint": ".../TB-UBND",
        "category": "Điều hành thường xuyên",
        "description": "Thông báo kết luận cuộc họp, lịch tiếp công dân, thời gian nghỉ lễ, niêm yết.",
    },
    {
        "slug": "to-trinh",
        "doc_type": "Tờ trình",
        "symbol_hint": ".../TTr-UBND",
        "category": "Tham mưu trình duyệt",
        "description": "Kính trình HĐND hoặc cấp trên xem xét phê duyệt chủ trương, đề án, dự toán.",
    },
    {
        "slug": "bao-cao",
        "doc_type": "Báo cáo",
        "symbol_hint": ".../BC-UBND",
        "category": "Tổng hợp định kỳ",
        "description": "Báo cáo tình hình KT-XH tháng/quý/năm, báo cáo chuyên đề và kết quả giải quyết.",
    },
    {
        "slug": "giay-moi",
        "doc_type": "Giấy mời",
        "symbol_hint": ".../GM-UBND",
        "category": "Hội họp & Tiếp dân",
        "description": "Mời họp giao ban, hội nghị triển khai nhiệm vụ, buổi đối thoại hoặc hòa giải.",
    },
    {
        "slug": "ke-hoach",
        "doc_type": "Kế hoạch",
        "symbol_hint": ".../KH-UBND",
        "category": "Hoạch định & Chuyên đề",
        "description": "Xác định mục tiêu, chỉ tiêu, phân công phòng ban và tiến độ tổ chức thực hiện.",
    },
    {
        "slug": "bien-ban",
        "doc_type": "Biên bản",
        "symbol_hint": ".../BB-UBND",
        "category": "Hội họp & Kiểm tra",
        "description": "Ghi nhận nội dung cuộc họp, kiểm tra hiện trạng trật tự đô thị, hòa giải cơ sở.",
    },
    {
        "slug": "chuong-trinh",
        "doc_type": "Chương trình",
        "symbol_hint": ".../CTr-UBND",
        "category": "Hoạch định & Chuyên đề",
        "description": "Chương trình công tác trọng tâm năm, quý của UBND và hệ thống chính trị.",
    },
    {
        "slug": "cong-dien",
        "doc_type": "Công điện",
        "symbol_hint": ".../CĐ-UBND",
        "category": "Chỉ đạo khẩn cấp",
        "description": "Chỉ đạo hỏa tốc ứng phó mưa bão, ngập úng, dịch bệnh và tình huống khẩn cấp.",
    },
    {
        "slug": "huong-dan",
        "doc_type": "Hướng dẫn",
        "symbol_hint": ".../HD-UBND",
        "category": "Nghiệp vụ chuyên môn",
        "description": "Hướng dẫn chi tiết quy trình thực hiện thủ tục, biểu mẫu thống kê cho khu phố.",
    },
    {
        "slug": "quy-che",
        "doc_type": "Quy chế",
        "symbol_hint": ".../QC-UBND",
        "category": "Quản trị nội bộ",
        "description": "Quy chế làm việc của cơ quan, quy chế phối hợp liên ngành tại địa phương.",
    },
    {
        "slug": "quy-dinh",
        "doc_type": "Quy định",
        "symbol_hint": ".../QyĐ-UBND",
        "category": "Quản trị nội bộ",
        "description": "Quy định quản lý tài sản công, văn thư lưu trữ, tiếp nhận phản ánh nội bộ.",
    },
    {
        "slug": "phuong-an",
        "doc_type": "Phương án",
        "symbol_hint": ".../PA-UBND",
        "category": "Hoạch định & Chuyên đề",
        "description": "Phương án bảo đảm ANTT, PCCC, cưỡng chế hoặc bố trí lực lượng trực cao điểm.",
    },
    {
        "slug": "giay-gioi-thieu",
        "doc_type": "Giấy giới thiệu",
        "symbol_hint": ".../GGT-UBND",
        "category": "Hành chính văn phòng",
        "description": "Giới thiệu cán bộ, công chức đi liên hệ công tác, xác minh hồ sơ tại đơn vị bạn.",
    },
]

ND124_COMPLAINT_CATALOG: list[dict[str, str]] = [
    {
        "slug": "kn-tb-thu-ly",
        "doc_type": "Thông báo",
        "template_title": "Thông báo thụ lý giải quyết khiếu nại (Mẫu 03)",
        "symbol_hint": ".../TB-UBND",
        "category": "Giải quyết khiếu nại (NĐ 124/2020)",
        "description": "Thông báo thụ lý giải quyết khiếu nại lần đầu (Mẫu số 03 ban hành kèm NĐ 124/2020/NĐ-CP).",
    },
    {
        "slug": "kn-tb-khong-thu-ly",
        "doc_type": "Thông báo",
        "template_title": "Thông báo không thụ lý giải quyết khiếu nại (Mẫu 04)",
        "symbol_hint": ".../TB-UBND",
        "category": "Giải quyết khiếu nại (NĐ 124/2020)",
        "description": "Thông báo không thụ lý giải quyết khiếu nại theo Điều 11 Luật Khiếu nại (Mẫu số 04 — NĐ 124/2020/NĐ-CP).",
    },
    {
        "slug": "kn-qd-xac-minh",
        "doc_type": "Quyết định",
        "template_title": "Quyết định xác minh nội dung khiếu nại (Mẫu 05)",
        "symbol_hint": ".../QĐ-UBND",
        "category": "Giải quyết khiếu nại (NĐ 124/2020)",
        "description": "Quyết định giao nhiệm vụ xác minh nội dung khiếu nại (Mẫu số 05 — NĐ 124/2020/NĐ-CP).",
    },
    {
        "slug": "kn-bb-lam-viec",
        "doc_type": "Biên bản",
        "template_title": "Biên bản làm việc xác minh khiếu nại (Mẫu 06)",
        "symbol_hint": ".../BB-UBND",
        "category": "Giải quyết khiếu nại (NĐ 124/2020)",
        "description": "Biên bản làm việc với người khiếu nại / cơ quan, tổ chức liên quan (Mẫu số 06 — NĐ 124/2020/NĐ-CP).",
    },
    {
        "slug": "kn-bc-xac-minh",
        "doc_type": "Báo cáo",
        "template_title": "Báo cáo kết quả xác minh nội dung khiếu nại (Mẫu 13)",
        "symbol_hint": ".../BC-UBND",
        "category": "Giải quyết khiếu nại (NĐ 124/2020)",
        "description": "Báo cáo kết quả xác minh và kiến nghị hướng giải quyết khiếu nại (Mẫu số 13 — NĐ 124/2020/NĐ-CP).",
    },
    {
        "slug": "kn-bb-doi-thoai",
        "doc_type": "Biên bản",
        "template_title": "Biên bản đối thoại giải quyết khiếu nại (Mẫu 14)",
        "symbol_hint": ".../BB-UBND",
        "category": "Giải quyết khiếu nại (NĐ 124/2020)",
        "description": "Biên bản tổ chức đối thoại bắt buộc trước khi ban hành quyết định (Mẫu số 14 — NĐ 124/2020/NĐ-CP).",
    },
    {
        "slug": "kn-qd-giai-quyet-lan-dau",
        "doc_type": "Quyết định",
        "template_title": "Quyết định giải quyết khiếu nại lần đầu (Mẫu 15)",
        "symbol_hint": ".../QĐ-UBND",
        "category": "Giải quyết khiếu nại (NĐ 124/2020)",
        "description": "Quyết định giải quyết khiếu nại lần đầu của Chủ tịch UBND cấp xã (Mẫu số 15 — NĐ 124/2020/NĐ-CP).",
    },
]

ND30_DOC_TYPE_CATALOG: list[dict[str, str]] = [
    *ND30_BASE_DOC_TYPE_CATALOG,
    *ND124_COMPLAINT_CATALOG,
]

ND30_SLUG_MAP: dict[str, dict[str, str]] = {
    item["slug"]: item for item in ND30_DOC_TYPE_CATALOG
}


def build_nd124_complaint_draft(
    *,
    slug: str,
    department: dict[str, Any],
    title: str,
    key_points: str = "",
    recipient: str = "Ông/Bà người khiếu nại và các cơ quan, đơn vị liên quan",
    db_path: Path | str | None = None,
    agency_id: str = "UBND",
) -> dict[str, Any]:
    """Generate a statutory complaint-resolution document compliant with NĐ 30/2020 & NĐ 124/2020/NĐ-CP."""
    spec = ND30_SLUG_MAP[slug]
    dept_code = str(department.get("code") or "VP").upper()
    commune_raw = get_commune_name(db_path)
    unit_upper, unit_display, place_name = parse_commune_identity(commune_raw)
    # Statutory NĐ 124/2020/NĐ-CP complaint-resolution acts are always issued under UBND authority.
    canonical_type, symbol_code = resolve_doc_symbol_and_kind(spec["doc_type"], dept_code, "UBND")

    def _two_col(left_col: str, right_col: str, min_width: int = 32) -> str:
        pad = max(4, min_width - len(left_col))
        return f"{left_col}{' ' * pad}{right_col}"

    dateline = f"{place_name}, {format_nd30_dateline()}"
    symbol_dateline_row = _two_col(f"Số: .../{symbol_code}", dateline)
    header_block = (
        _two_col("ỦY BAN NHÂN DÂN", "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM")
        + "\n"
        + _two_col(unit_upper, "Độc lập - Tự do - Hạnh phúc")
        + "\n"
    )
    summary_text = (key_points or "").strip() or (
        "Nội dung đơn khiếu nại đối với quyết định hành chính, hành vi hành chính thuộc thẩm quyền giải quyết của Chủ tịch UBND cấp xã."
    )
    clean_title = (title or spec.get("template_title") or "Giải quyết khiếu nại").strip()
    luu_line = f"- Lưu: VT, Hồ sơ KN ({dept_code})."

    if slug == "kn-tb-thu-ly":
        draft_text = (
            f"{header_block}"
            f"{symbol_dateline_row}\n\n"
            f"THÔNG BÁO\n"
            f"Về việc thụ lý giải quyết khiếu nại lần đầu (Mẫu số 03)\n\n"
            f"Kính gửi: {recipient}.\n\n"
            f"Căn cứ Luật Tổ chức chính quyền địa phương số 72/2025/QH15;\n"
            f"Căn cứ Luật Khiếu nại số 02/2011/QH13;\n"
            f"Căn cứ Nghị định số 124/2020/NĐ-CP ngày 19/10/2020 của Chính phủ quy định chi tiết một số điều và biện pháp thi hành Luật Khiếu nại;\n\n"
            f"1. Chủ tịch Ủy ban nhân dân {unit_display} đã tiếp nhận đơn khiếu nại đề ngày .../.../2026 của công dân liên quan đến nội dung: {clean_title}.\n"
            f"2. Tóm tắt nội dung khiếu nại được thụ lý: {summary_text}\n"
            f"3. Sau khi xem xét điều kiện thụ lý theo quy định của Luật Khiếu nại số 02/2011/QH13 và Nghị định số 124/2020/NĐ-CP, đơn khiếu nại đủ điều kiện thụ lý giải quyết lần đầu kể từ ngày ký Thông báo này.\n"
            f"4. Thời hạn giải quyết không quá 30 ngày kể từ ngày thụ lý (đối với vụ việc phức tạp không quá 45 ngày). Đề nghị người khiếu nại phối hợp cung cấp hồ sơ, tài liệu chứng minh khi Tổ xác minh yêu cầu.\n\n"
            f"Nơi nhận:                        CHỦ TỊCH\n"
            f"- Như trên;\n"
            f"- Thanh tra, Văn phòng HĐND và UBND {unit_display};\n"
            f"{luu_line}\n"
            f"                                 (Chữ ký số, đóng dấu)"
        )
    elif slug == "kn-tb-khong-thu-ly":
        draft_text = (
            f"{header_block}"
            f"{symbol_dateline_row}\n\n"
            f"THÔNG BÁO\n"
            f"Về việc không thụ lý giải quyết khiếu nại (Mẫu số 04)\n\n"
            f"Kính gửi: {recipient}.\n\n"
            f"Căn cứ Luật Tổ chức chính quyền địa phương số 72/2025/QH15;\n"
            f"Căn cứ Điều 11 Luật Khiếu nại số 02/2011/QH13;\n"
            f"Căn cứ Nghị định số 124/2020/NĐ-CP ngày 19/10/2020 của Chính phủ quy định chi tiết một số điều và biện pháp thi hành Luật Khiếu nại;\n\n"
            f"1. Chủ tịch Ủy ban nhân dân {unit_display} đã nhận được đơn khiếu nại liên quan đến nội dung: {clean_title}.\n"
            f"2. Qua kiểm tra, rà soát hồ sơ và đối chiếu Điều 11 Luật Khiếu nại số 02/2011/QH13: {summary_text}\n"
            f"3. Do đơn khiếu nại thuộc trường hợp không được thụ lý giải quyết theo quy định pháp luật, Chủ tịch Ủy ban nhân dân {unit_display} thông báo không thụ lý giải quyết đơn nêu trên và hướng dẫn công dân thực hiện quyền, nghĩa vụ đúng trình tự pháp luật.\n\n"
            f"Nơi nhận:                        CHỦ TỊCH\n"
            f"- Như trên;\n"
            f"- Văn phòng HĐND và UBND {unit_display};\n"
            f"{luu_line}\n"
            f"                                 (Chữ ký số, đóng dấu)"
        )
    elif slug == "kn-qd-xac-minh":
        draft_text = (
            f"{header_block}"
            f"{symbol_dateline_row}\n\n"
            f"QUYẾT ĐỊNH\n"
            f"Về việc xác minh nội dung khiếu nại (Mẫu số 05)\n\n"
            f"CHỦ TỊCH ỦY BAN NHÂN DÂN {unit_upper}\n\n"
            f"Căn cứ Luật Tổ chức chính quyền địa phương số 72/2025/QH15;\n"
            f"Căn cứ Luật Khiếu nại số 02/2011/QH13;\n"
            f"Căn cứ Nghị định số 124/2020/NĐ-CP ngày 19/10/2020 của Chính phủ quy định chi tiết một số điều và biện pháp thi hành Luật Khiếu nại;\n"
            f"Xét đề nghị của bộ phận {department['name']};\n\n"
            f"QUYẾT ĐỊNH:\n\n"
            f"Điều 1. Tiến hành xác minh nội dung khiếu nại đối với hồ sơ: {clean_title}. Phạm vi xác minh cụ thể: {summary_text}\n"
            f"Điều 2. Thành lập Tổ xác minh gồm đại diện Văn phòng HĐND và UBND, công chức chuyên môn phụ trách lĩnh vực thuộc {department['name']} để kiểm tra hồ sơ, làm việc với các bên liên quan và báo cáo kết quả xác minh trong thời hạn 15 ngày làm việc.\n"
            f"Điều 3. Chánh Văn phòng HĐND và UBND, Tổ trưởng Tổ xác minh và các cá nhân, tổ chức có liên quan chịu trách nhiệm thi hành Quyết định này.\n\n"
            f"Nơi nhận:                        CHỦ TỊCH\n"
            f"- Như Điều 3;\n"
            f"- Người khiếu nại (để biết);\n"
            f"{luu_line}\n"
            f"                                 (Chữ ký số, đóng dấu)"
        )
    elif slug == "kn-bb-lam-viec":
        draft_text = (
            f"{header_block}"
            f"{symbol_dateline_row}\n\n"
            f"BIÊN BẢN LÀM VIỆC\n"
            f"Về việc xác minh nội dung khiếu nại (Mẫu số 06 — Nghị định 124/2020/NĐ-CP)\n\n"
            f"Hôm nay, vào hồi 08 giờ 30 phút, {dateline}, tại trụ sở Ủy ban nhân dân {unit_display}.\n"
            f"Căn cứ Luật Khiếu nại số 02/2011/QH13 và Nghị định số 124/2020/NĐ-CP ngày 19/10/2020 của Chính phủ.\n\n"
            f"I. THÀNH PHẦN LÀM VIỆC\n"
            f"1. Đại diện Tổ xác minh ({department['name']} — UBND {unit_display}): Tổ trưởng và các thành viên Tổ xác minh.\n"
            f"2. Người khiếu nại / Đại diện cơ quan, tổ chức liên quan: {recipient}.\n\n"
            f"II. NỘI DUNG LÀM VIỆC\n"
            f"1. Chủ đề làm việc: {clean_title}.\n"
            f"2. Trình bày của người khiếu nại và đối chiếu hồ sơ, chứng cứ: {summary_text}\n"
            f"3. Danh mục tài liệu, chứng cứ đã tiếp nhận và yêu cầu bổ sung trong thời hạn 05 ngày làm việc.\n\n"
            f"Biên bản kết thúc vào hồi 10 giờ 30 phút cùng ngày, đã được đọc lại cho những người tham gia cùng nghe, nhất trí ký tên xác nhận.\n\n"
            f"THƯ KÝ                           NGƯỜI CHỦ TRÌ\n"
            f"(Ký, ghi rõ họ tên)              (Ký, ghi rõ họ tên)"
        )
    elif slug == "kn-bc-xac-minh":
        draft_text = (
            f"{header_block}"
            f"{symbol_dateline_row}\n\n"
            f"BÁO CÁO\n"
            f"Kết quả xác minh nội dung khiếu nại (Mẫu số 13 — Nghị định 124/2020/NĐ-CP)\n\n"
            f"Kính gửi: Chủ tịch Ủy ban nhân dân {unit_display}.\n\n"
            f"Căn cứ Luật Khiếu nại số 02/2011/QH13 và Nghị định số 124/2020/NĐ-CP ngày 19/10/2020 của Chính phủ;\n"
            f"Thực hiện Quyết định xác minh nội dung khiếu nại của Chủ tịch Ủy ban nhân dân {unit_display}, Tổ xác minh ({department['name']}) báo cáo kết quả như sau:\n\n"
            f"I. KHÁI QUÁT NỘI DUNG KHIẾU NẠI\n"
            f"1. Vụ việc xác minh: {clean_title}.\n"
            f"2. Nội dung yêu cầu của người khiếu nại: {summary_text}\n\n"
            f"II. KẾT QUẢ KIỂM TRA, XÁC MINH THỰC TẾ\n"
            f"1. Kết quả rà soát hồ sơ quản lý nhà nước, biên bản làm việc và chứng cứ do các bên cung cấp.\n"
            f"2. Đối chiếu căn cứ pháp luật hiện hành để nhận định tính đúng, sai của từng nội dung khiếu nại.\n\n"
            f"III. KẾT LUẬN VÀ KIẾN NGHỊ GIẢI QUYẾT\n"
            f"1. Đề xuất tổ chức đối thoại bắt buộc theo Điều 30 Luật Khiếu nại trước khi ban hành Quyết định giải quyết lần đầu.\n"
            f"2. Kiến nghị giữ nguyên, sửa đổi hoặc hủy bỏ một phần quyết định hành chính bị khiếu nại bảo đảm đúng thẩm quyền và quyền lợi hợp pháp của công dân.\n\n"
            f"Nơi nhận:                        TM. ỦY BAN NHÂN DÂN\n"
            f"- Như trên;                      CHỦ TỊCH\n"
            f"- Thường trực Đảng ủy, HĐND {unit_display} (để b/c);\n"
            f"- Các Phó Chủ tịch UBND {unit_display};\n"
            f"{luu_line}\n"
            f"                                 (Chữ ký số, đóng dấu)"
        )
    elif slug == "kn-bb-doi-thoai":
        draft_text = (
            f"{header_block}"
            f"{symbol_dateline_row}\n\n"
            f"BIÊN BẢN ĐỐI THOẠI\n"
            f"Giải quyết khiếu nại lần đầu (Mẫu số 14 — Nghị định 124/2020/NĐ-CP)\n\n"
            f"Hôm nay, vào hồi 09 giờ 00 phút, {dateline}, tại Hội trường Ủy ban nhân dân {unit_display}.\n"
            f"Căn cứ Điều 30 Luật Khiếu nại số 02/2011/QH13 và Nghị định số 124/2020/NĐ-CP ngày 19/10/2020 của Chính phủ.\n\n"
            f"I. THÀNH PHẦN THAM GIA ĐỐI THOẠI\n"
            f"1. Người chủ trì đối thoại: Chủ tịch Ủy ban nhân dân {unit_display}.\n"
            f"2. Tổ xác minh ({department['name']}) và đại diện Ủy ban MTTQ Việt Nam {unit_display}.\n"
            f"3. Người khiếu nại / Người đại diện hợp pháp: {recipient}.\n\n"
            f"II. DIỄN BIẾN VÀ KẾT QUẢ ĐỐI THOẠI\n"
            f"1. Tổ xác minh công bố tóm tắt Báo cáo kết quả xác minh đối với vụ việc: {clean_title}.\n"
            f"2. Ý kiến phát biểu, tranh luận và tài liệu bổ sung tại buổi đối thoại: {summary_text}\n"
            f"3. Kết luận của Người chủ trì đối thoại về những nội dung đã thống nhất và những nội dung còn ý kiến khác nhau làm căn cứ ban hành Quyết định giải quyết khiếu nại lần đầu.\n\n"
            f"Biên bản kết thúc vào hồi 11 giờ 00 phút cùng ngày, đã thông qua trước toàn thể thành phần dự họp và cùng ký tên xác nhận.\n\n"
            f"THƯ KÝ                           NGƯỜI CHỦ TRÌ\n"
            f"(Ký, ghi rõ họ tên)              (Ký, ghi rõ họ tên)"
        )
    else:  # kn-qd-giai-quyet-lan-dau
        draft_text = (
            f"{header_block}"
            f"{symbol_dateline_row}\n\n"
            f"QUYẾT ĐỊNH\n"
            f"Về việc giải quyết khiếu nại lần đầu (Mẫu số 15)\n\n"
            f"CHỦ TỊCH ỦY BAN NHÂN DÂN {unit_upper}\n\n"
            f"Căn cứ Luật Tổ chức chính quyền địa phương số 72/2025/QH15;\n"
            f"Căn cứ Luật Khiếu nại số 02/2011/QH13;\n"
            f"Căn cứ Nghị định số 124/2020/NĐ-CP ngày 19/10/2020 của Chính phủ quy định chi tiết một số điều và biện pháp thi hành Luật Khiếu nại;\n"
            f"Xét Báo cáo kết quả xác minh và Biên bản đối thoại của Tổ xác minh ({department['name']});\n\n"
            f"QUYẾT ĐỊNH:\n\n"
            f"Điều 1. Kết luận nội dung khiếu nại đối với hồ sơ: {clean_title}. Căn cứ kết quả xác minh và đối thoại: {summary_text}\n"
            f"Điều 2. Trong thời hạn 30 ngày kể từ ngày nhận được Quyết định này, nếu không đồng ý với Quyết định giải quyết khiếu nại lần đầu, người khiếu nại có quyền khiếu nại lần hai đến người có thẩm quyền giải quyết khiếu nại cấp trên hoặc khởi kiện vụ án hành chính tại Tòa án nhân dân theo quy định của Luật Tố tụng hành chính.\n"
            f"Điều 3. Chánh Văn phòng HĐND và UBND, công chức chuyên môn {department['name']}, các cơ quan, đơn vị liên quan và {recipient} chịu trách nhiệm thi hành Quyết định này.\n\n"
            f"Nơi nhận:                        CHỦ TỊCH\n"
            f"- Như Điều 3;\n"
            f"- Thanh tra và UBND cấp trên (để b/c);\n"
            f"{luu_line}\n"
            f"                                 (Chữ ký số, đóng dấu)"
        )

    return {
        "draft_text": draft_text,
        "canonical_type": canonical_type,
        "symbol_code": symbol_code,
        "authority_mode": "chu_tich",
        "template_slug": slug,
    }


def export_nd30_docx_bytes(draft_text: str, title: str = "Du thao van ban") -> bytes:
    """Export an NĐ30/2020/NĐ-CP administrative draft to .docx (Times New Roman 13-14pt, A4 margins)."""
    import io
    import docx
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Mm, Pt

    document = docx.Document()
    for section in document.sections:
        section.page_width = Mm(210)
        section.page_height = Mm(297)
        section.top_margin = Mm(20)
        section.bottom_margin = Mm(20)
        section.left_margin = Mm(30)
        section.right_margin = Mm(15)

    normal_style = document.styles["Normal"]
    normal_style.font.name = "Times New Roman"
    normal_style.font.size = Pt(14)

    lines = (draft_text or "").splitlines()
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

    if header_lines:
        hdr_table = document.add_table(rows=len(header_lines), cols=2)
        for r_idx, raw_ln in enumerate(header_lines):
            parts = re.split(r"\s{3,}", raw_ln.strip(), maxsplit=1)
            left_txt = parts[0] if parts else raw_ln.strip()
            right_txt = parts[1] if len(parts) > 1 else ""
            is_symbol_row = left_txt.upper().startswith(("SỐ:", "SỐ "))
            c0 = hdr_table.cell(r_idx, 0).paragraphs[0]
            c0.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r0 = c0.add_run(left_txt)
            r0.font.name = "Times New Roman"
            r0.font.size = Pt(13)
            r0.bold = not is_symbol_row

            c1 = hdr_table.cell(r_idx, 1).paragraphs[0]
            c1.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r1 = c1.add_run(right_txt)
            r1.font.name = "Times New Roman"
            r1.font.size = Pt(13)
            r1.bold = not is_symbol_row
            r1.italic = is_symbol_row
        document.add_paragraph("")

    footer_start_idx: int | None = None
    for idx in range(body_start_idx, len(lines)):
        st_ln = lines[idx].strip()
        if st_ln.upper().startswith("NƠI NHẬN") or re.match(
            r"^THƯ KÝ\s{3,}NGƯỜI CHỦ TRÌ\s*$", st_ln, flags=re.IGNORECASE
        ):
            footer_start_idx = idx
            break

    body_slice = lines[body_start_idx : (footer_start_idx if footer_start_idx is not None else len(lines))]
    for raw_ln in body_slice:
        stripped = raw_ln.strip()
        if not stripped:
            continue
        p = document.add_paragraph()
        is_centered_heading = (
            stripped.isupper() and len(stripped) <= 80 and not stripped.startswith(("ĐIỀU ", "I.", "II.", "III."))
        ) or stripped.startswith(("Về việc ", "V/v "))
        if is_centered_heading:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(stripped)
        run.font.name = "Times New Roman"
        run.font.size = Pt(14)
        if stripped.isupper() or stripped.startswith("Điều "):
            run.bold = True
        if stripped.startswith(("Căn cứ ", "Theo đề nghị ")):
            run.italic = True

    if footer_start_idx is not None:
        footer_lines = [ln for ln in lines[footer_start_idx:] if ln.strip()]
        is_bien_ban_footer = bool(
            footer_lines and footer_lines[0].strip().upper().startswith("THƯ KÝ")
        )
        ft_table = document.add_table(rows=1, cols=2)
        left_items: list[str] = []
        right_items: list[str] = []
        for fln in footer_lines:
            if re.search(r"\s{3,}", fln.strip()):
                l_part, r_part = re.split(r"\s{3,}", fln.strip(), maxsplit=1)
                if l_part.strip():
                    left_items.append(l_part.strip())
                if r_part.strip():
                    right_items.append(r_part.strip())
            elif fln.startswith("            "):
                right_items.append(fln.strip())
            else:
                left_items.append(fln.strip())
        lp = ft_table.cell(0, 0).paragraphs[0]
        if is_bien_ban_footer:
            lp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        lrun = lp.add_run("\n".join(left_items))
        lrun.font.name = "Times New Roman"
        lrun.font.size = Pt(13 if is_bien_ban_footer else 11)
        if is_bien_ban_footer:
            lrun.bold = True

        rp = ft_table.cell(0, 1).paragraphs[0]
        rp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        rrun = rp.add_run("\n".join(right_items))
        rrun.font.name = "Times New Roman"
        rrun.font.size = Pt(13)
        rrun.bold = True

    if not header_lines and not body_slice and title:
        p = document.add_paragraph(title)
        p.runs[0].font.name = "Times New Roman"

    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()


