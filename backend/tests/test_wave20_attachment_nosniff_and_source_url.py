import contextlib
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from backend.db import DEFAULT_DEMO_PASSWORD, init_db
from backend.main import app


class Wave20AttachmentNosniffAndSourceUrlTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp_dir.cleanup)
        self.db_path = Path(self.tmp_dir.name) / "wave20.db"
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

    def test_m04_and_m05_raw_file_streams_enforce_nosniff_and_neutralize_html_svg_mime(self) -> None:
        # 1. M05 upload containing HTML/script payload inside .txt must return X-Content-Type-Options: nosniff
        xss_bytes = b"<html><body><script>alert('xss')</script>Noi dung van ban</body></html>"
        up_m05 = self.client.post(
            "/api/m05/sessions/sess-w20/upload?department_id=VP",
            headers=self.headers,
            files={"file": ("bien_ban.txt", xss_bytes, "text/html")},
        )
        self.assertEqual(up_m05.status_code, 200)
        fid = up_m05.json()["files"][0]["file_id"]

        raw_m05 = self.client.get(
            f"/api/m05/sessions/sess-w20/files/{fid}/raw?department_id=VP",
            headers=self.headers,
        )
        self.assertEqual(raw_m05.status_code, 200)
        self.assertEqual(raw_m05.headers.get("x-content-type-options"), "nosniff")
        self.assertNotIn("text/html", raw_m05.headers.get("content-type", ""))

        # 2. M04 attachment with DB-tampered text/html or image/svg+xml MIME must be downgraded safely + nosniff
        docs = self.client.get("/api/m04/documents?department_id=VP", headers=self.headers).json()["documents"]
        doc_id = docs[0]["id"]
        att_res = self.client.post(
            f"/api/m04/documents/{doc_id}/attachment",
            headers=self.headers,
            files={"file": ("dinh_kem.txt", xss_bytes, "text/html")},
        )
        self.assertEqual(att_res.status_code, 200)

        with contextlib.closing(sqlite3.connect(str(self.db_path))) as conn:
            conn.execute(
                "UPDATE official_documents SET attachment_mime = 'text/html' WHERE id = ?",
                (doc_id,),
            )
            conn.commit()

        raw_m04 = self.client.get(f"/api/m04/documents/{doc_id}/file", headers=self.headers)
        self.assertEqual(raw_m04.status_code, 200)
        self.assertEqual(raw_m04.headers.get("x-content-type-options"), "nosniff")
        self.assertNotIn("text/html", raw_m04.headers.get("content-type", ""))

    def test_source_url_rejects_hostless_or_angle_bracket_urls_with_422(self) -> None:
        docs = self.client.get("/api/m04/documents?department_id=VP", headers=self.headers).json()["documents"]
        doc_id = docs[0]["id"]
        for bad_url in (
            "https://",
            "http:///",
            "https://example.com/<script>alert(1)</script>",
            "https://example.com/path with spaces",
        ):
            with self.subTest(bad_url=bad_url):
                r = self.client.patch(
                    f"/api/m04/documents/{doc_id}",
                    headers=self.headers,
                    json={"source_url": bad_url},
                )
                self.assertEqual(r.status_code, 422)


if __name__ == "__main__":
    unittest.main()
