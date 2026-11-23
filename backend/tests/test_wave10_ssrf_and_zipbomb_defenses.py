import io
import os
import tempfile
import unittest
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

from backend.db import init_db
from backend.main import app
from backend.services.doc_parser import FileTooLargeError, parse_uploaded_bytes


class Wave10SsrfAndZipBombDefensesTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "wave10_sec.db"
        os.environ["UBND_DB_PATH"] = str(self.db_path)
        os.environ.pop("UBND_REQUIRE_AUTH_TOKEN", None)
        init_db(self.db_path, commune_name="UBND Phường Sơn Trà")
        self.client = TestClient(app)
        self.owner_headers = {"X-Actor-Email": "tsh.co@tshorg.vn"}

    def tearDown(self) -> None:
        os.environ.pop("UBND_ENV", None)
        self.tmp.cleanup()

    def test_m07_connector_update_and_probe_block_non_http_schemes_and_cloud_metadata_ssrf(
        self,
    ) -> None:
        conns = self.client.get(
            "/api/m07/api-connectors", headers=self.owner_headers
        ).json()["connectors"]
        cid = conns[0]["id"]

        ssrf_urls = [
            "file:///etc/passwd",
            "gopher://127.0.0.1:6379/_INFO",
            "http://169.254.169.254/latest/meta-data/iam/security-credentials/",
            "https://metadata.google.internal/computeMetadata/v1/",
            "http://100.100.100.200/latest/meta-data/",
            "http://[::ffff:169.254.169.254]/latest/meta-data/",
        ]

        for bad_url in ssrf_urls:
            put_res = self.client.put(
                f"/api/m07/api-connectors/{cid}",
                headers=self.owner_headers,
                json={
                    "name": "SSRF Test Connector",
                    "provider": "openai-compatible",
                    "base_url": bad_url,
                    "model_name": "gpt-4o-mini",
                    "api_key": "sk-testkey1234567890",
                    "active": False,
                },
            )
            self.assertIn(
                put_res.status_code,
                (400, 422),
                msg=f"Expected 400/422 on PUT connector with SSRF URL {bad_url!r}, got {put_res.status_code}",
            )

            probe_res = self.client.post(
                f"/api/m07/api-connectors/{cid}/test",
                headers=self.owner_headers,
                json={
                    "provider": "openai-compatible",
                    "base_url": bad_url,
                    "model_name": "gpt-4o-mini",
                    "api_key": "sk-testkey1234567890",
                },
            )
            if probe_res.status_code == 200:
                self.assertFalse(
                    probe_res.json().get("ok"),
                    msg=f"Probe must fail closed on SSRF URL {bad_url!r}",
                )
            else:
                self.assertIn(probe_res.status_code, (400, 422))

        # In production mode, loopback / RFC1918 private IPs are also blocked for SSRF safety
        os.environ["UBND_ENV"] = "production"
        login_res = self.client.post(
            "/api/auth/login",
            json={"email": "tsh.co@tshorg.vn", "password": "Ubnd@2026"},
        )
        prod_headers = {"Authorization": f"Bearer {login_res.json()['token']}"}
        prod_loopback = self.client.post(
            f"/api/m07/api-connectors/{cid}/test",
            headers=prod_headers,
            json={
                "provider": "openai-compatible",
                "base_url": "http://127.0.0.1:8000/api",
                "model_name": "local",
                "api_key": "sk-testkey1234567890",
            },
        )
        if prod_loopback.status_code == 200:
            self.assertFalse(prod_loopback.json().get("ok"))
            self.assertIn("nội bộ", prod_loopback.json().get("detail", "").lower())
        else:
            self.assertIn(prod_loopback.status_code, (400, 422))

    def test_docx_decompression_bomb_is_rejected_with_413_before_exhausting_ram(
        self,
    ) -> None:
        # Build a highly compressible ~22 KB .docx archive whose word/document.xml inflates to >16 MB
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
            header = b'<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>'
            footer = b"</w:t></w:r></w:p></w:body></w:document>"
            huge_text = b"A" * (17 * 1024 * 1024)
            zf.writestr("word/document.xml", header + huge_text + footer)
        compressed_docx = buf.getvalue()
        # Compressed payload is tiny (< 50 KB), well under MAX_UPLOAD_BYTES (10 MB)
        self.assertLess(len(compressed_docx), 100 * 1024)

        with self.assertRaises(FileTooLargeError):
            parse_uploaded_bytes("bomb.docx", compressed_docx)

        upload_res = self.client.post(
            "/api/m05/sessions/s-bomb/upload?department_id=VP",
            headers=self.owner_headers,
            files={
                "file": (
                    "bomb.docx",
                    compressed_docx,
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
            },
        )
        self.assertEqual(
            upload_res.status_code,
            413,
            msg=f"Expected 413 on DOCX decompression bomb, got {upload_res.status_code}: {upload_res.text}",
        )


if __name__ == "__main__":
    unittest.main()
