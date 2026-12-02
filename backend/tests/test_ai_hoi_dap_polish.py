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


class TestConversationFileDownload(unittest.TestCase):
    def setUp(self) -> None:
        self._prev_db = os.environ.get("UBND_DB_PATH")
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "ai_hoi_dap_download.db"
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
                    "owner.dl@ubnd.vn",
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
                    "other.dl@ubnd.vn",
                    "Cán bộ Khác",
                    "Chuyên viên KT",
                    "officer",
                    "specialist",
                    "UBND",
                    "KT",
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
                    "du.dl@ubnd.vn",
                    "Cán bộ Đảng ủy",
                    "Chuyên viên ĐU",
                    "officer",
                    "specialist",
                    "DU",
                    "VP",
                    pwd,
                    now,
                ),
            )
            conn.commit()

    def tearDown(self) -> None:
        from backend.routers.ai_conversations import _SENSITIVE_CONVS, _SENSITIVE_LOCK

        with _SENSITIVE_LOCK:
            for k in [k for k in _SENSITIVE_CONVS if "owner.dl@ubnd.vn" in k or "other.dl@ubnd.vn" in k or "du.dl@ubnd.vn" in k]:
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

    def test_upload_and_download_preserves_original_bytes_and_hides_blob_from_json(self) -> None:
        headers = self._auth_headers("owner.dl@ubnd.vn")
        cid = self.client.post(
            "/api/ai/conversations",
            headers=headers,
            json={"title": "So sánh báo cáo quý IV"},
        ).json()["conversation"]["public_id"]

        payload_bytes = b"Bao cao quy IV - 18362 ho so\nDong thu 2"
        up = self.client.post(
            f"/api/ai/conversations/{cid}/files",
            headers=headers,
            files={"file": ("bao_cao_q4.txt", payload_bytes, "text/plain")},
        )
        self.assertEqual(up.status_code, 201, msg=up.text)
        fid = up.json()["files"][0]["id"]
        self.assertNotIn("file_blob", up.json()["files"][0])

        detail = self.client.get(f"/api/ai/conversations/{cid}", headers=headers)
        self.assertEqual(detail.status_code, 200)
        self.assertNotIn("file_blob", detail.json()["files"][0])

        dl = self.client.get(f"/api/ai/conversations/{cid}/files/{fid}/download", headers=headers)
        self.assertEqual(dl.status_code, 200, msg=dl.text)
        self.assertEqual(dl.content, payload_bytes)
        self.assertIn("attachment;", dl.headers.get("content-disposition", ""))

    def test_legacy_null_blob_falls_back_to_extracted_text(self) -> None:
        headers = self._auth_headers("owner.dl@ubnd.vn")
        cid = self.client.post(
            "/api/ai/conversations",
            headers=headers,
            json={"title": "Hồ sơ cũ"},
        ).json()["conversation"]["public_id"]

        up = self.client.post(
            f"/api/ai/conversations/{cid}/files",
            headers=headers,
            files={"file": ("legacy_doc.md", b"Noi dung legacy UTF-8", "text/markdown")},
        )
        fid = up.json()["files"][0]["id"]
        with get_conn(self.db_path) as conn:
            conn.execute("UPDATE conversation_files SET file_blob = NULL WHERE id = ?", (fid,))
            conn.commit()

        dl = self.client.get(f"/api/ai/conversations/{cid}/files/{fid}/download", headers=headers)
        self.assertEqual(dl.status_code, 200, msg=dl.text)
        self.assertIn("Noi dung legacy UTF-8", dl.text)
        self.assertIn("text/plain", dl.headers.get("content-type", ""))

    def test_cross_actor_download_returns_404(self) -> None:
        owner_headers = self._auth_headers("owner.dl@ubnd.vn")
        other_headers = self._auth_headers("other.dl@ubnd.vn")
        du_headers = self._auth_headers("du.dl@ubnd.vn")
        cid = self.client.post(
            "/api/ai/conversations",
            headers=owner_headers,
            json={"title": "Hồ sơ riêng"},
        ).json()["conversation"]["public_id"]
        fid = self.client.post(
            f"/api/ai/conversations/{cid}/files",
            headers=owner_headers,
            files={"file": ("rieng.txt", b"Secret content", "text/plain")},
        ).json()["files"][0]["id"]

        dl = self.client.get(f"/api/ai/conversations/{cid}/files/{fid}/download", headers=other_headers)
        self.assertEqual(dl.status_code, 404)
        dl_du = self.client.get(f"/api/ai/conversations/{cid}/files/{fid}/download", headers=du_headers)
        self.assertEqual(dl_du.status_code, 404)

    def test_ephem_sensitive_file_download_works_for_owner_and_404_for_other(self) -> None:
        owner_headers = self._auth_headers("owner.dl@ubnd.vn")
        other_headers = self._auth_headers("other.dl@ubnd.vn")
        du_headers = self._auth_headers("du.dl@ubnd.vn")
        cid = self.client.post(
            "/api/ai/conversations",
            headers=owner_headers,
            json={"title": "Phiên nhạy cảm", "is_sensitive": True},
        ).json()["conversation"]["public_id"]

        raw_bytes = b"Tai lieu phien RAM"
        fid = self.client.post(
            f"/api/ai/conversations/{cid}/files",
            headers=owner_headers,
            files={"file": ("ram_doc.txt", raw_bytes, "text/plain")},
        ).json()["files"][0]["id"]

        dl_owner = self.client.get(f"/api/ai/conversations/{cid}/files/{fid}/download", headers=owner_headers)
        self.assertEqual(dl_owner.status_code, 200)
        self.assertEqual(dl_owner.content, raw_bytes)

        dl_other = self.client.get(f"/api/ai/conversations/{cid}/files/{fid}/download", headers=other_headers)
        self.assertEqual(dl_other.status_code, 404)
        dl_du = self.client.get(f"/api/ai/conversations/{cid}/files/{fid}/download", headers=du_headers)
        self.assertEqual(dl_du.status_code, 404)

    def test_metadata_and_chat_queries_do_not_select_star_file_blob(self) -> None:
        src = Path("backend/routers/ai_conversations.py").read_text(encoding="utf-8")
        self.assertNotIn("SELECT * FROM conversation_files", src)


if __name__ == "__main__":
    unittest.main()
