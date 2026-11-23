import os
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from backend.db import DEFAULT_DEMO_PASSWORD, init_db
from backend.main import app


class Wave13AuthorityToggleAuditMatrixTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp_dir.cleanup)
        self.db_path = Path(self.tmp_dir.name) / "ubnd_wave13.db"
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

    def test_m03_all_6_doc_types_and_authority_modes_pass_nd30_audit_without_contradictions(self) -> None:
        doc_types = ["Công văn", "Kế hoạch", "Báo cáo", "Quyết định", "Thông báo", "Tờ trình"]
        for doc_type in doc_types:
            modes = ["ubnd", "chu_tich"] if doc_type in {"Công văn", "Quyết định", "Thông báo"} else ["ubnd", "auto"]
            for mode in modes:
                with self.subTest(doc_type=doc_type, mode=mode):
                    draft_res = self.client.post(
                        "/api/m03/draft",
                        headers=self.headers,
                        json={
                            "department_id": "VP",
                            "doc_type": doc_type,
                            "title": "Tăng cường rà soát kỷ luật hành chính tại Bộ phận Một cửa",
                            "key_points": "Rà soát hồ sơ tồn đọng; Niêm yết công khai thủ tục hành chính",
                            "recipient": "Các bộ phận chuyên môn trực thuộc UBND",
                            "authority_mode": mode,
                        },
                    )
                    self.assertEqual(draft_res.status_code, 200)
                    draft_text = draft_res.json()["draft_text"]

                    audit_res = self.client.post(
                        "/api/m03/audit",
                        headers=self.headers,
                        json={
                            "department_id": "VP",
                            "doc_type": doc_type,
                            "draft_text": draft_text,
                        },
                    )
                    self.assertEqual(audit_res.status_code, 200)
                    report = audit_res.json()
                    issue_codes = {i["code"] for i in report.get("issues", [])}
                    self.assertNotIn("AUTHORITY_SIGNATURE_CONTRADICTION", issue_codes)
                    self.assertNotIn("MISSING_TM_ON_COLLECTIVE_DECISION", issue_codes)
                    self.assertNotIn("MISSING_TM_ON_COLLECTIVE_DOC", issue_codes)
                    for c in report["criteria"]:
                        self.assertNotEqual(
                            c["status"],
                            "khong_dat",
                            f"{doc_type} ({mode}) failed criterion {c['id']}: {c['detail']}",
                        )


if __name__ == "__main__":
    unittest.main()
