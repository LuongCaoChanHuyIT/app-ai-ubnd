from __future__ import annotations

import io
import json
import re
import unicodedata
from urllib.parse import unquote
import xml.etree.ElementTree as ET
import zipfile
import zlib
from pathlib import Path

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_DOCX_XML_BYTES = 15 * 1024 * 1024
MAX_PDF_STREAM_BYTES = 15 * 1024 * 1024
ALLOWED_EXTENSIONS = {".txt", ".md", ".csv", ".json", ".docx", ".pdf"}


class FileTooLargeError(ValueError):
    """Raised when uploaded payload exceeds MAX_UPLOAD_BYTES."""


class UnsupportedFileError(ValueError):
    """Raised when file extension is not permitted."""


def _extract_docx_text(content: bytes) -> tuple[str, str]:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as zf:
            if "word/document.xml" not in zf.namelist():
                return (
                    "",
                    "Tệp DOCX không có cấu trúc word/document.xml chuẩn; đã ghi nhận siêu dữ liệu tệp.",
                )
            info = zf.getinfo("word/document.xml")
            if info.file_size > MAX_DOCX_XML_BYTES:
                raise FileTooLargeError(
                    f"Nội dung giải nén DOCX vượt quá giới hạn an toàn ({info.file_size} bytes)."
                )
            with zf.open("word/document.xml") as xf:
                xml_bytes = xf.read(MAX_DOCX_XML_BYTES + 1)
            if len(xml_bytes) > MAX_DOCX_XML_BYTES:
                raise FileTooLargeError(
                    "Nội dung giải nén DOCX vượt quá giới hạn an toàn 15 MB."
                )
        root = ET.fromstring(xml_bytes)
        paragraphs: list[str] = []
        for para in root.iter("{http://schemas.openxmlformats.org/wordprocessingml/main}p" if False else "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p"):
            runs = [
                node.text
                for node in para.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t")
                if node.text
            ]
            if runs:
                paragraphs.append("".join(runs).strip())
        extracted = "\n".join(p for p in paragraphs if p)
        if not extracted.strip():
            return ("", "Tệp DOCX rỗng hoặc chỉ chứa hình ảnh/biểu mẫu quét.")
        return (extracted, "Đã trích xuất văn bản DOCX")
    except FileTooLargeError:
        raise
    except Exception:
        return (
            "",
            "Không thể giải mã nội dung DOCX (tệp lỗi hoặc định dạng nhị phân cũ); đã lưu thông tin tệp trong phiên.",
        )


def _unescape_pdf_literal(raw_lit: bytes) -> str:
    unescaped = (
        raw_lit.replace(b"\\(", b"(")
        .replace(b"\\)", b")")
        .replace(b"\\n", b"\n")
        .replace(b"\\r", b"\r")
        .replace(b"\\t", b"\t")
        .replace(b"\\\\", b"\\")
    )
    if unescaped.startswith(b"\xfe\xff"):
        return unescaped[2:].decode("utf-16-be", errors="ignore")
    return unescaped.decode("utf-8", errors="ignore")


def _extract_pdf_text(filename: str, content: bytes) -> tuple[str, str]:
    # Lightweight PDF stream inspection & decompression-bomb guard (runs before & alongside pypdf)
    chunks: list[str] = []
    total_decoded = 0
    lit_pattern = re.compile(rb"\(((?:\\.|[^\\()]){1,600})\)")

    for stream_match in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", content, re.DOTALL):
        raw = stream_match.group(1)
        decoded_bytes = raw
        try:
            decomp = zlib.decompressobj()
            inflated = decomp.decompress(raw, MAX_PDF_STREAM_BYTES + 1)
            if len(inflated) > MAX_PDF_STREAM_BYTES or decomp.unconsumed_tail:
                raise FileTooLargeError(
                    "Nội dung giải nén luồng PDF vượt quá giới hạn an toàn 15 MB."
                )
            decoded_bytes = inflated
        except FileTooLargeError:
            raise
        except zlib.error:
            decoded_bytes = raw

        total_decoded += len(decoded_bytes)
        if total_decoded > MAX_PDF_STREAM_BYTES:
            raise FileTooLargeError(
                "Tổng dung lượng giải nén PDF vượt quá giới hạn an toàn 15 MB."
            )

        # Extract kerning array strings [(...) -20 (...)] TJ
        for tj_arr in re.finditer(rb"\[(.*?)\]\s*TJ", decoded_bytes, re.DOTALL):
            parts = [
                _unescape_pdf_literal(m.group(1))
                for m in lit_pattern.finditer(tj_arr.group(1))
            ]
            combined_tj = "".join(parts).strip()
            if combined_tj and any(ch.isalpha() for ch in combined_tj):
                chunks.append(combined_tj)

        # Extract standalone (...) Tj strings
        for tj_single in re.finditer(rb"\(((?:\\.|[^\\()]){2,600})\)\s*Tj", decoded_bytes):
            txt = _unescape_pdf_literal(tj_single.group(1)).strip()
            if txt and any(ch.isalpha() for ch in txt):
                chunks.append(txt)

    try:
        import pypdf  # type: ignore

        reader = pypdf.PdfReader(io.BytesIO(content))
        pages = [(p.extract_text() or "").strip() for p in reader.pages]
        joined = "\n\n".join(p for p in pages if p)
        if joined.strip():
            return (joined, f"Đã trích xuất văn bản PDF ({len(reader.pages)} trang)")
    except FileTooLargeError:
        raise
    except Exception:
        pass

    joined_fallback = " ".join(chunks).strip()
    if len(joined_fallback) >= 12:
        return (joined_fallback, "Đã trích xuất lớp văn bản từ PDF")

    return (
        f"[Tệp PDF quét ảnh / chữ ký số: {filename} — chưa có lớp văn bản OCR trực tiếp]",
        "Tệp PDF dạng bản quét hình ảnh hoặc chưa có lớp text OCR; hệ thống đã ghi nhận siêu dữ liệu tệp để cán bộ đối chiếu.",
    )


def has_unsafe_filename_chars(raw_name: str) -> bool:
    decoded = unquote(raw_name)
    return any(
        ord(ch) < 32 or ord(ch) == 127 for ch in raw_name
    ) or any(ord(ch) < 32 or ord(ch) == 127 for ch in decoded)


def parse_uploaded_bytes(filename: str, content: bytes) -> tuple[str, str]:
    raw_name = filename if filename is not None else "tai_lieu"
    if has_unsafe_filename_chars(raw_name):
        raise UnsupportedFileError(
            "Tên tệp chứa ký tự điều khiển hoặc ký tự rỗng không hợp lệ."
        )
    clean_name = Path(raw_name or "tai_lieu").name
    ext = Path(clean_name).suffix.lower()

    if ext not in ALLOWED_EXTENSIONS:
        raise UnsupportedFileError(
            f"Định dạng '{ext or 'không xác định'}' không được hỗ trợ. Chỉ chấp nhận: {', '.join(sorted(ALLOWED_EXTENSIONS))}."
        )

    if len(content) > MAX_UPLOAD_BYTES:
        raise FileTooLargeError(
            f"Dung lượng tệp vượt quá giới hạn 10 MB ({len(content)} bytes)."
        )

    if ext in {".txt", ".md", ".csv"}:
        text = unicodedata.normalize("NFC", content.decode("utf-8-sig", errors="replace")).strip()
        return (
            text or f"[Tệp {clean_name} không có nội dung văn bản]",
            f"Đã đọc tệp văn bản ({ext})",
        )

    if ext == ".json":
        raw_text = unicodedata.normalize("NFC", content.decode("utf-8-sig", errors="replace")).strip()
        try:
            parsed = json.loads(raw_text)
            pretty = json.dumps(parsed, ensure_ascii=False, indent=2)
            return (pretty, "Đã chuẩn hóa cấu trúc JSON")
        except Exception:
            return (raw_text, "Tệp JSON không đúng cú pháp chuẩn; đã đọc dưới dạng văn bản thô")

    if ext == ".docx":
        text, note = _extract_docx_text(content)
        text = unicodedata.normalize("NFC", text)
        if not text:
            text = f"[Tệp DOCX: {clean_name} — không có đoạn văn bản trích xuất được]"
        return (text, note)

    pdf_text, pdf_note = _extract_pdf_text(clean_name, content)
    return (unicodedata.normalize("NFC", pdf_text), pdf_note)

