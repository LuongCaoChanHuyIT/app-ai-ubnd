import os
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from backend.db import DEFAULT_DEMO_PASSWORD, init_db
from backend.main import app


class Wave26ShorthandLegalDocNumberSearchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp_dir.cleanup)
        self.db_path = Path(self.tmp_dir.name) / "wave26.db"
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

    def test_m04_and_m01_resolve_shorthand_doc_type_plus_number_in_accented_and_unaccented_queries(self) -> None:
        cases = [
            ("NNMT", "Nghị định 101", "101/2024/NĐ-CP"),
            ("NNMT", "nghi dinh so 101", "101/2024/NĐ-CP"),
            ("VP", "Luật 65", "65/2025/QH15"),
            ("VP", "luat 65", "65/2025/QH15"),
            ("KT", "Thông tư 85", "85/2019/TT-BTC"),
            ("KT", "thong tu 85", "85/2019/TT-BTC"),
            ("NNMT", "Quyết định 24", "24/2026/QĐ-UBND"),
            ("VHXH", "Pháp lệnh 02", "02/2020/UBTVQH14"),
            ("NNMT", "101", "101/2024/NĐ-CP"),
        ]
        for dept, query, expected_doc_num in cases:
            with self.subTest(dept=dept, query=query):
                res = self.client.get(
                    f"/api/m04/documents?department_id={dept}&q={query}",
                    headers=self.headers,
                )
                self.assertEqual(res.status_code, 200)
                docs = res.json()["documents"]
                self.assertTrue(
                    len(docs) >= 1,
                    f"Shorthand query '{query}' ({dept}) returned 0 documents (expected {expected_doc_num})!",
                )
                self.assertEqual(
                    docs[0]["doc_number"],
                    expected_doc_num,
                    f"Expected top hit {expected_doc_num} for '{query}', got {[d['doc_number'] for d in docs[:3]]}",
                )


if __name__ == "__main__":
    unittest.main()
