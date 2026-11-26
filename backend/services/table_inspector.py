from __future__ import annotations

import csv
import io
import os
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

from backend.services.doc_parser import FileTooLargeError

NS_MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
NS_REL_ATTR = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
NS_PKG_REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"

_MONTHLY_ROW_RE = re.compile(
    r"\b(?:tháng\s*(?:0?[1-9]|1[0-2])(?:\s*[/\-]\s*\d{4})?|t(?:0?[1-9]|1[0-2])/\d{4})\b",
    re.IGNORECASE,
)
_CUMULATIVE_ROW_RE = re.compile(
    r"\b(?:lũy\s*kế|luỹ\s*kế|\d+\s*tháng\s*đầu\s*năm|cả\s*năm|quý\s*[i1-4v]+)\b",
    re.IGNORECASE,
)
_DOC_NUMBER_RE = re.compile(
    r"\b(\d{1,5}/(?:QĐ|BC|KH|TTr|TB|CV|GM|BB|CTr|HD|NĐ|TT|NQ)-[A-ZĐ0-9\-]+|\d{1,4}/\d{4}/(?:QH\d+|NĐ-CP|TT-[A-Z0-9]+))\b",
    re.IGNORECASE,
)
_DATE_VN_RE = re.compile(
    r"(?:ngày\s*(\d{1,2})\s*tháng\s*(\d{1,2})\s*năm\s*(\d{4})|\b(\d{1,2}[/\-]\d{1,2}[/\-]\d{4})\b)",
    re.IGNORECASE,
)


def _col_letters_to_index(cell_ref: str) -> int:
    letters = "".join(ch for ch in cell_ref if ch.isalpha()).upper()
    if not letters:
        return 0
    idx = 0
    for ch in letters:
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return max(0, idx - 1)


def _read_zip_member_bounded(zf: zipfile.ZipFile, member: str, max_bytes: int) -> bytes:
    info = zf.getinfo(member)
    if info.file_size > max_bytes:
        raise FileTooLargeError(
            f"Nội dung giải nén bảng tính ({member}) vượt quá giới hạn an toàn ({info.file_size} bytes)."
        )
    with zf.open(member) as fh:
        data = fh.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise FileTooLargeError(
            f"Nội dung giải nén bảng tính ({member}) vượt quá giới hạn an toàn."
        )
    return data


def detect_cumulative_row_hazard(rows: list[list[str]]) -> tuple[bool, str]:
    has_monthly = False
    has_cumulative = False
    sample_monthly = ""
    sample_cumulative = ""

    for row in rows[:200]:
        if not row:
            continue
        label = " ".join(str(c).strip() for c in row[:2] if str(c).strip())
        if not label:
            continue
        if _CUMULATIVE_ROW_RE.search(label):
            has_cumulative = True
            sample_cumulative = sample_cumulative or label[:80]
        elif _MONTHLY_ROW_RE.search(label):
            has_monthly = True
            sample_monthly = sample_monthly or label[:80]

    if has_monthly and has_cumulative:
        return (
            True,
            (
                f"Cảnh báo cộng trùng số liệu: Bảng đồng thời chứa dòng kỳ tháng ('{sample_monthly}') "
                f"và dòng lũy kế ('{sample_cumulative}'). Không cộng gộp trực tiếp toàn cột."
            ),
        )
    return (False, "")


def _rows_to_markdown_table(sheet_name: str, rows: list[list[str]], max_rows: int = 120) -> str:
    non_empty = [r for r in rows if any(cell.strip() for cell in r)]
    if not non_empty:
        return f"### Sheet: {sheet_name}\n*(Không có dữ liệu)*"

    width = max(len(r) for r in non_empty[:max_rows])
    width = min(max(width, 1), 16)

    def _pad(r: list[str]) -> list[str]:
        clipped = [c.replace("|", "\\|").replace("\n", " ").strip() for c in r[:width]]
        return clipped + [""] * (width - len(clipped))

    # Pick first multi-cell row as table header if row 0 is a single-cell title banner
    banner_lines: list[str] = []
    start_idx = 0
    if len(non_empty) >= 2 and sum(1 for c in non_empty[0] if c.strip()) == 1:
        banner_lines.append(non_empty[0][0].strip())
        start_idx = 1

    table_rows = non_empty[start_idx : start_idx + max_rows]
    header = _pad(table_rows[0])
    sep = ["---"] * width
    body = [_pad(r) for r in table_rows[1:]]

    lines = [f"### Sheet: {sheet_name}"]
    if banner_lines:
        lines.extend(banner_lines)
    lines.append("| " + " | ".join(header) + " |")
    lines.append("| " + " | ".join(sep) + " |")
    for b in body:
        lines.append("| " + " | ".join(b) + " |")
    if len(non_empty) - start_idx > max_rows:
        lines.append(
            f"*(Đã hiển thị {max_rows}/{len(non_empty) - start_idx} dòng của sheet {sheet_name})*"
        )
    return "\n".join(lines)


def extract_xlsx_structured(
    content: bytes,
    max_xml_bytes: int = 50 * 1024 * 1024,
) -> dict[str, Any]:
    total_xml = 0
    warnings: list[str] = []
    sheets_out: list[dict[str, Any]] = []
    toc_segments: list[dict[str, Any]] = []
    tables_out: list[dict[str, Any]] = []
    md_sections: list[str] = []

    try:
        with zipfile.ZipFile(io.BytesIO(content)) as zf:
            names = set(zf.namelist())
            if "xl/workbook.xml" not in names:
                return {
                    "text": "[Tệp XLSX không có cấu trúc xl/workbook.xml chuẩn]",
                    "sheets": [],
                    "toc_segments": [],
                    "warnings": ["Tệp XLSX thiếu cấu trúc workbook chuẩn."],
                    "tables": [],
                }

            shared_strings: list[str] = []
            if "xl/sharedStrings.xml" in names:
                ss_bytes = _read_zip_member_bounded(
                    zf, "xl/sharedStrings.xml", max_xml_bytes
                )
                total_xml += len(ss_bytes)
                ss_root = ET.fromstring(ss_bytes)
                for si in ss_root.findall(f"{NS_MAIN}si"):
                    texts = [t.text or "" for t in si.iter(f"{NS_MAIN}t")]
                    shared_strings.append("".join(texts))

            rel_map: dict[str, str] = {}
            if "xl/_rels/workbook.xml.rels" in names:
                rel_bytes = _read_zip_member_bounded(
                    zf, "xl/_rels/workbook.xml.rels", max_xml_bytes
                )
                total_xml += len(rel_bytes)
                rel_root = ET.fromstring(rel_bytes)
                for rel in rel_root.findall(f"{NS_PKG_REL}Relationship"):
                    rid = rel.attrib.get("Id", "")
                    target = rel.attrib.get("Target", "").lstrip("/")
                    if rid and target:
                        if not target.startswith("xl/"):
                            target = f"xl/{target.lstrip('./')}"
                        rel_map[rid] = os.path.normpath(target)

            wb_bytes = _read_zip_member_bounded(zf, "xl/workbook.xml", max_xml_bytes)
            total_xml += len(wb_bytes)
            wb_root = ET.fromstring(wb_bytes)

            sheet_nodes = wb_root.findall(f".//{NS_MAIN}sheet")
            for idx, snode in enumerate(sheet_nodes, start=1):
                sname = snode.attrib.get("name", f"Sheet{idx}")
                state = snode.attrib.get("state", "visible").strip().lower()
                is_hidden = state in {"hidden", "veryhidden"}
                rid = snode.attrib.get(NS_REL_ATTR, "")
                sheet_path = rel_map.get(rid, f"xl/worksheets/sheet{idx}.xml")
                if sheet_path not in names:
                    alt_path = f"xl/worksheets/sheet{idx}.xml"
                    sheet_path = alt_path if alt_path in names else ""

                rows: list[list[str]] = []
                if sheet_path:
                    remaining = max(1, max_xml_bytes - total_xml)
                    ws_bytes = _read_zip_member_bounded(zf, sheet_path, remaining)
                    total_xml += len(ws_bytes)
                    if total_xml > max_xml_bytes:
                        raise FileTooLargeError(
                            "Tổng dung lượng XML bảng tính XLSX vượt quá giới hạn an toàn."
                        )
                    ws_root = ET.fromstring(ws_bytes)
                    for rnode in ws_root.findall(f".//{NS_MAIN}row"):
                        row_cells: dict[int, str] = {}
                        max_col = -1
                        for cnode in rnode.findall(f"{NS_MAIN}c"):
                            cref = cnode.attrib.get("r", "")
                            c_idx = (
                                _col_letters_to_index(cref)
                                if cref
                                else (max_col + 1)
                            )
                            max_col = max(max_col, c_idx)
                            ctype = cnode.attrib.get("t", "")
                            val = ""
                            if ctype == "s":
                                vnode = cnode.find(f"{NS_MAIN}v")
                                if vnode is not None and vnode.text is not None:
                                    try:
                                        s_idx = int(vnode.text.strip())
                                        if 0 <= s_idx < len(shared_strings):
                                            val = shared_strings[s_idx]
                                    except ValueError:
                                        val = vnode.text.strip()
                            elif ctype == "inlineStr":
                                texts = [
                                    t.text or "" for t in cnode.iter(f"{NS_MAIN}t")
                                ]
                                val = "".join(texts)
                            else:
                                vnode = cnode.find(f"{NS_MAIN}v")
                                if vnode is not None and vnode.text is not None:
                                    val = vnode.text.strip()
                            row_cells[c_idx] = val.strip()
                        if max_col >= 0:
                            dense = [row_cells.get(ci, "") for ci in range(max_col + 1)]
                            if any(cell for cell in dense):
                                rows.append(dense)

                if is_hidden:
                    warnings.append(
                        f"Phát hiện sheet ẩn '{sname}' ({len(rows)} dòng dữ liệu) — cần kiểm tra trước khi tổng hợp."
                    )

                has_cum, cum_detail = detect_cumulative_row_hazard(rows)
                if has_cum:
                    warnings.append(f"[{sname}] {cum_detail}")

                section_md = _rows_to_markdown_table(sname, rows)
                if not is_hidden:
                    md_sections.append(section_md)
                else:
                    md_sections.append(f"{section_md}\n*(Lưu ý: Sheet '{sname}' đang ở trạng thái ẩn)*")

                headers = rows[1] if len(rows) >= 2 and sum(1 for c in rows[0] if c) == 1 else (rows[0] if rows else [])
                data_rows = rows[2:] if len(rows) >= 2 and sum(1 for c in rows[0] if c) == 1 else rows[1:]

                sheets_out.append(
                    {
                        "index": idx,
                        "name": sname,
                        "is_hidden": is_hidden,
                        "row_count": len(rows),
                        "rows": rows[:500],
                    }
                )
                toc_segments.append(
                    {
                        "id": f"sheet-{idx}",
                        "title": f"{sname}{' (Sheet ẩn)' if is_hidden else ''}",
                        "char_count": len(section_md),
                        "row_count": len(rows),
                        "is_hidden_sheet": is_hidden,
                    }
                )
                if rows:
                    tables_out.append(
                        {
                            "sheet_name": sname,
                            "headers": headers[:16],
                            "rows": data_rows[:200],
                            "row_count": len(data_rows),
                            "is_hidden_sheet": is_hidden,
                            "has_cumulative_warning": has_cum,
                            "warning_detail": cum_detail,
                        }
                    )
    except FileTooLargeError:
        raise
    except Exception:
        return {
            "text": "[Không thể giải mã cấu trúc tệp XLSX]",
            "sheets": [],
            "toc_segments": [],
            "warnings": ["Tệp XLSX không đúng chuẩn Office Open XML hoặc bị hỏng."],
            "tables": [],
        }

    return {
        "text": "\n\n".join(md_sections).strip() or "[Tệp XLSX không có dữ liệu]",
        "sheets": sheets_out,
        "toc_segments": toc_segments,
        "warnings": warnings,
        "tables": tables_out,
    }


def extract_csv_structured(text: str, filename: str) -> tuple[list[dict[str, Any]], list[str]]:
    reader = csv.reader(io.StringIO(text))
    rows = [[c.strip() for c in r] for r in reader if any(c.strip() for c in r)]
    if not rows:
        return ([], [])
    has_cum, cum_detail = detect_cumulative_row_hazard(rows)
    warnings = [cum_detail] if has_cum else []
    table = {
        "sheet_name": Path(filename).stem or "CSV",
        "headers": rows[0][:16],
        "rows": rows[1:200],
        "row_count": max(0, len(rows) - 1),
        "is_hidden_sheet": False,
        "has_cumulative_warning": has_cum,
        "warning_detail": cum_detail,
    }
    return ([table], warnings)


def build_document_profile_and_toc(
    filename: str,
    extracted_text: str,
    prebuilt_segments: list[dict[str, Any]] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    sample = extracted_text[:6000]
    ext = Path(filename).suffix.lower()

    doc_num_match = _DOC_NUMBER_RE.search(sample)
    doc_number = doc_num_match.group(1) if doc_num_match else ""

    date_match = _DATE_VN_RE.search(sample)
    issued_date = ""
    if date_match:
        if date_match.group(1):
            d, m, y = date_match.group(1), date_match.group(2), date_match.group(3)
            issued_date = f"{int(d):02d}/{int(m):02d}/{y}"
        elif date_match.group(4):
            issued_date = date_match.group(4)

    upper_sample = sample.upper()
    if ext in {".xlsx", ".csv"}:
        doc_type = "Bảng biểu / Danh mục"
    elif "QUYẾT ĐỊNH" in upper_sample:
        doc_type = "Quyết định"
    elif "BÁO CÁO" in upper_sample:
        doc_type = "Báo cáo"
    elif "KẾ HOẠCH" in upper_sample:
        doc_type = "Kế hoạch"
    elif "TỜ TRÌNH" in upper_sample:
        doc_type = "Tờ trình"
    elif "THÔNG BÁO" in upper_sample:
        doc_type = "Thông báo"
    else:
        doc_type = "Công văn / Tài liệu hành chính"

    issuer = ""
    for line in sample.splitlines()[:12]:
        clean_l = line.strip()
        if any(
            kw in clean_l.upper()
            for kw in ("ỦY BAN NHÂN DÂN", "UỶ BAN NHÂN DÂN", "ĐẢNG ỦY", "HỘI ĐỒNG NHÂN DÂN", "SỞ ", "BỘ ", "CHÍNH PHỦ")
        ):
            issuer = clean_l[:140]
            break

    non_empty_lines = [ln.strip() for ln in sample.splitlines() if ln.strip() and not ln.strip().startswith("| ---")]
    summary = " · ".join(non_empty_lines[:2])[:260] if non_empty_lines else filename

    entities: list[str] = []
    for kw in ("UBND", "HĐND", "Đảng ủy", "TTHC", "Nghị định", "Thông tư", "Luật"):
        if kw.lower() in sample.lower():
            entities.append(kw)

    profile = {
        "doc_type": doc_type,
        "doc_number": doc_number or "Chưa ghi số hiệu",
        "issuer": issuer or "Cơ quan hành chính",
        "issued_date": issued_date or "Chưa xác định",
        "summary": summary,
        "entities": entities[:8],
    }

    if prebuilt_segments is not None and len(prebuilt_segments) > 0:
        return (profile, prebuilt_segments)

    paragraphs = [p.strip() for p in re.split(r"\n{2,}", extracted_text) if p.strip()]
    segments: list[dict[str, Any]] = []
    chunk_buf: list[str] = []
    chunk_len = 0
    seg_idx = 1
    for para in paragraphs:
        chunk_buf.append(para)
        chunk_len += len(para)
        if chunk_len >= 700:
            joined = "\n\n".join(chunk_buf)
            first_line = joined.splitlines()[0].lstrip("# ").strip()[:90]
            segments.append(
                {
                    "id": f"seg-{seg_idx}",
                    "title": first_line or f"Phân đoạn {seg_idx}",
                    "char_count": len(joined),
                    "row_count": 0,
                    "is_hidden_sheet": False,
                }
            )
            seg_idx += 1
            chunk_buf = []
            chunk_len = 0
    if chunk_buf:
        joined = "\n\n".join(chunk_buf)
        first_line = joined.splitlines()[0].lstrip("# ").strip()[:90]
        segments.append(
            {
                "id": f"seg-{seg_idx}",
                "title": first_line or f"Phân đoạn {seg_idx}",
                "char_count": len(joined),
                "row_count": 0,
                "is_hidden_sheet": False,
            }
        )

    return (profile, segments)
