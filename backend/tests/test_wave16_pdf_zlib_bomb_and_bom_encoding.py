import os
import tempfile
import unittest
import zlib
from pathlib import Path

from fastapi.testclient import TestClient

from backend.db import DEFAULT_DEMO_PASSWORD, init_db
from backend.main import app
from backend.services.doc_parser import FileTooLargeError, parse_uploaded_bytes


class Wave16PdfZlibBombAndBomEncodingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp_dir.cleanup)
        self.db_path = Path(self.tmp_dir.name) / "wave16.db"
        self.prev_db_env = os.environ.get("UBND_DB_PATH")
        os.environ["UBND_DB_PATH"] = str(self.db_path)
        os.environ.pop("GEMINI_API_KEY", None)
        init_db(self.db_path)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

        login = self.client.post(
            "/api/auth/login",
            json={"email": "tsh.co@tshorg.vn", "password": DEFAULT_DEMO_PASSWORD},
        )
        self.assertEqual(login.status_code, 200)
        self.headers = {
            "Authorization": f"Bearer {login.json()['token']}",
            "X-Actor-Email": "tsh.co@tshorg.vn",
            "X-Tenant-Slug": "default",
        }

    def tearDown(self) -> None:
        if self.prev_db_env is None:
            os.environ.pop("UBND_DB_PATH", None)
        else:
            os.environ["UBND_DB_PATH"] = self.prev_db_env

    def test_pdf_flatedecode_zlib_bomb_is_rejected_with_413_before_unbounded_inflation(self) -> None:
        # 20 MB of repeated bytes compresses to ~20 KB in zlib (< 10 MB upload cap, > 15 MB stream cap)
        compressed_bomb = zlib.compress(b"A" * (20 * 1024 * 1024), level=9)
        self.assertLess(len(compressed_bomb), 100 * 1024)
        malicious_pdf = (
            b"%PDF-1.4\n1 0 obj\n<< /Length "
            + str(len(compressed_bomb)).encode("ascii")
            + b" /Filter /FlateDecode >>\nstream\n"
            + compressed_bomb
            + b"\nendstream\nendobj\n%%EOF\n"
        )

        with self.assertRaises(FileTooLargeError):
            parse_uploaded_bytes("zlib_bomb.pdf", malicious_pdf)

        up_res = self.client.post(
            "/api/m05/sessions/sess-wave16/upload?department_id=NNMT",
            headers=self.headers,
            files={"file": ("zlib_bomb.pdf", malicious_pdf, "application/pdf")},
        )
        self.assertEqual(up_res.status_code, 413)

    def test_utf8_bom_json_and_csv_files_parse_cleanly_without_bom_corruption(self) -> None:
        bom_json = "\ufeff{\"ho_ten\": \"Nguyễn Văn An\", \"dien_tich\": \"120 m2\"}".encode("utf-8")
        text_json, note_json = parse_uploaded_bytes("ho_so_bom.json", bom_json)
        self.assertEqual(note_json, "Đã chuẩn hóa cấu trúc JSON")
        self.assertFalse(text_json.startswith("\ufeff"))
        self.assertIn("\"Nguyễn Văn An\"", text_json)

        bom_csv = "\ufeffho_ten,dien_tich\nNguyễn Văn An,120 m2\n".encode("utf-8")
        text_csv, _ = parse_uploaded_bytes("bang_ke_bom.csv", bom_csv)
        self.assertFalse(text_csv.startswith("\ufeff"))
        self.assertTrue(text_csv.startswith("ho_ten,dien_tich"))

    def test_pdf_fallback_extracts_tj_arrays_and_escaped_parentheses_and_scan_pdf_triggers_ocr_warning(self) -> None:
        stream_body = zlib.compress(
            "BT [(Bien ban xac minh ) -15 (thua dat \\(to 12\\) dien tich 145 m2)] TJ ET".encode("utf-8")
        )
        tj_pdf = (
            b"%PDF-1.4\n1 0 obj\n<< /Filter /FlateDecode >>\nstream\n"
            + stream_body
            + b"\nendstream\nendobj\n%%EOF\n"
        )
        extracted, note = parse_uploaded_bytes("bien_ban_tj.pdf", tj_pdf)
        self.assertIn("Đã trích xuất", note)
        self.assertIn("Bien ban xac minh", extracted)
        self.assertIn("(to 12)", extracted)
        self.assertIn("145 m2", extracted)

        # Scan-only PDF uploaded to M05 triggers OCR warning banner during processing
        scan_pdf = b"%PDF-1.4\n1 0 obj\n<< /Subtype /Image >>\nendobj\n%%EOF\n"
        up_scan = self.client.post(
            "/api/m05/sessions/sess-scan-16/upload?department_id=NNMT",
            headers=self.headers,
            files={"file": ("ho_so_quet_anh.pdf", scan_pdf, "application/pdf")},
        )
        self.assertEqual(up_scan.status_code, 200)
        proc_res = self.client.post(
            "/api/m05/sessions/sess-scan-16/process",
            headers=self.headers,
            json={"action": "tom_tat", "department_id": "NNMT"},
        )
        self.assertEqual(proc_res.status_code, 200)
        self.assertIn("OCR", proc_res.json()["result_markdown"])


if __name__ == "__main__":
    unittest.main()
