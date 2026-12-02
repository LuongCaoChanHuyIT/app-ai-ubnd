from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from backend.db import get_conn, hash_password, init_db, utc_now_iso
from backend.main import app


class TestConversationSearchAndPagination(unittest.TestCase):
    def setUp(self) -> None:
        self._prev_db = os.environ.get("UBND_DB_PATH")
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "ai_hoi_dap_polish.db"
        os.environ["UBND_DB_PATH"] = str(self.db_path)
        os.environ.pop("UBND_REQUIRE_AUTH_TOKEN", None)
        init_db(self.db_path, commune_name="Phường Chợ Quán")
        self.client = TestClient(app)
        now = utc_now_iso()
        pwd = hash_password("Ubnd@2026")
        with get_conn(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO users_rbac(
                    email, full_name, position, role, rbac_role, agency_id, department_id,
                    private_repo_access, can_manage_docs, can_approve_doc_requests,
                    can_manage_tasks, password_hash, active, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 1, 1, 1, 1, ?, 1, ?)
                """,
                (
                    "chuyenvien.polish@ubnd.vn",
                    "Nguyễn Tiến Đạt",
                    "Chuyên viên UBND",
                    "officer",
                    "specialist",
                    "UBND",
                    "VP",
                    pwd,
                    now,
                ),
            )
            conn.execute(
                """
                INSERT INTO users_rbac(
                    email, full_name, position, role, rbac_role, agency_id, department_id,
                    private_repo_access, can_manage_docs, can_approve_doc_requests,
                    can_manage_tasks, password_hash, active, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 1, 1, 1, 1, ?, 1, ?)
                """,
                (
                    "other.officer@ubnd.vn",
                    "Trần Cán Bộ Khác",
                    "Chuyên viên KT",
                    "officer",
                    "specialist",
                    "UBND",
                    "KT",
                    pwd,
                    now,
                ),
            )
            conn.commit()

    def tearDown(self) -> None:
        from backend.routers.ai_conversations import _SENSITIVE_CONVS, _SENSITIVE_LOCK

        with _SENSITIVE_LOCK:
            for k in [k for k in _SENSITIVE_CONVS if "chuyenvien.polish@ubnd.vn" in k or "other.officer@ubnd.vn" in k]:
                _SENSITIVE_CONVS.pop(k, None)
        if self._prev_db is None:
            os.environ.pop("UBND_DB_PATH", None)
        else:
            os.environ["UBND_DB_PATH"] = self._prev_db
        self._tmp.cleanup()

    def _auth_headers(self, email: str) -> dict[str, str]:
        res = self.client.post(
            "/api/auth/login",
            json={"email": email, "password": "Ubnd@2026", "tenant_slug": "default"},
        )
        self.assertEqual(res.status_code, 200, msg=res.text)
        tok = res.json()["token"]
        return {
            "Authorization": f"Bearer {tok}",
            "X-Actor-Email": email,
            "X-Tenant-Slug": "default",
        }

    def test_diacritic_insensitive_search_matches_vietnamese_titles(self) -> None:
        headers = self._auth_headers("chuyenvien.polish@ubnd.vn")
        self.client.post(
            "/api/ai/conversations",
            headers=headers,
            json={"title": "Văn bản đến khẩn cấp", "mode": "nghiep_vu"},
        )
        self.client.post(
            "/api/ai/conversations",
            headers=headers,
            json={"title": "Đơn khiếu nại đất đai", "mode": "nghiep_vu"},
        )
        self.client.post(
            "/api/ai/conversations",
            headers=headers,
            json={"title": "Đề xuất kinh phí quý IV", "mode": "nghiep_vu", "is_sensitive": True},
        )

        res_vb = self.client.get("/api/ai/conversations?q=van%20ban%20den", headers=headers)
        self.assertEqual(res_vb.status_code, 200)
        titles_vb = [c["title"] for c in res_vb.json()["conversations"]]
        self.assertIn("Văn bản đến khẩn cấp", titles_vb)

        res_kn = self.client.get("/api/ai/conversations?q=don%20khieu%20nai", headers=headers)
        self.assertEqual(res_kn.status_code, 200)
        titles_kn = [c["title"] for c in res_kn.json()["conversations"]]
        self.assertIn("Đơn khiếu nại đất đai", titles_kn)

        res_ephem = self.client.get("/api/ai/conversations?q=de%20xuat%20kinh%20phi", headers=headers)
        self.assertEqual(res_ephem.status_code, 200)
        titles_ephem = [c["title"] for c in res_ephem.json()["conversations"]]
        self.assertIn("Đề xuất kinh phí quý IV", titles_ephem)

    def test_pagination_returns_total_and_has_more(self) -> None:
        headers = self._auth_headers("chuyenvien.polish@ubnd.vn")
        for idx in range(4):
            res = self.client.post(
                "/api/ai/conversations",
                headers=headers,
                json={"title": f"Hội thoại số {idx + 1}", "mode": "nghiep_vu"},
            )
            self.assertEqual(res.status_code, 201)

        page1 = self.client.get("/api/ai/conversations?limit=2&offset=0", headers=headers)
        self.assertEqual(page1.status_code, 200)
        body1 = page1.json()
        self.assertEqual(len(body1["conversations"]), 2)
        self.assertEqual(body1["total"], 4)
        self.assertIs(body1["has_more"], True)

        page2 = self.client.get("/api/ai/conversations?limit=2&offset=2", headers=headers)
        self.assertEqual(page2.status_code, 200)
        body2 = page2.json()
        self.assertEqual(len(body2["conversations"]), 2)
        self.assertEqual(body2["total"], 4)
        self.assertIs(body2["has_more"], False)


if __name__ == "__main__":
    unittest.main()
