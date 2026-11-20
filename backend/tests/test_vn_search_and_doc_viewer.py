import os
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from backend.db import init_db
from backend.main import app


class VietnameseSearchAndDocViewerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "vn_viewer.db"
        os.environ["UBND_DB_PATH"] = str(self.db_path)
        init_db(self.db_path, commune_name="UBND Phường Thanh Bình")
        self.client = TestClient(app)
        self.owner = {"X-Actor-Email": "tsh.co@tshorg.vn"}
        self.vp_officer = {"X-Actor-Email": "canbo.vp@ubnd.vn"}
        self.kt_officer = {"X-Actor-Email": "canbo.kt@ubnd.vn"}
        self.nnmt_officer = {"X-Actor-Email": "canbo.nnmt@ubnd.vn"}

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_unaccented_vietnamese_queries_match_domains_without_off_topic_false_positives(
        self,
    ) -> None:
        nd30 = self.client.get(
            "/api/m04/documents",
            params={"department_id": "VP", "q": "nghi dinh 30 van thu"},
            headers=self.owner,
        ).json()["documents"]
        self.assertTrue(any("30/2020/NĐ-CP" in d["doc_number"] for d in nd30))
        self.assertTrue(all(d.get("source_url", "").startswith("https://") for d in nd30 if d["tier"] != "kho_rieng"))

        land = self.client.get(
            "/api/m04/documents",
            params={"department_id": "NNMT", "q": "luat dat dai hoa giai"},
            headers=self.owner,
        ).json()["documents"]
        self.assertTrue(any("31/2024/QH15" in d["doc_number"] for d in land))

        waste = self.client.get(
            "/api/m04/documents",
            params={"department_id": "NNMT", "q": "phan loai rac thai sinh hoat"},
            headers=self.owner,
        ).json()["documents"]
        self.assertGreaterEqual(len(waste), 1)

        hotich = self.client.get(
            "/api/m04/documents",
            params={"department_id": "VP", "q": "luat ho tich khai sinh"},
            headers=self.owner,
        ).json()["documents"]
        self.assertGreaterEqual(len(hotich), 1)

        # M01 assistant also retrieves citations from unaccented query with id & source_url
        m01_res = self.client.post(
            "/api/m01/chat",
            headers=self.owner,
            json={
                "session_id": "s-unaccent-1",
                "department_id": "VP",
                "mode": "nghiep_vu",
                "message": "nghi dinh 30 ve cong tac van thu quy dinh the thuc nhu the nao",
            },
        )
        self.assertEqual(m01_res.status_code, 200)
        cites = m01_res.json()["reply"]["citations"]
        self.assertGreaterEqual(len(cites), 1)
        self.assertTrue(any("30/2020/NĐ-CP" in c["doc_number"] and c.get("id") for c in cites))

        # Review Focus #1: ambiguous unaccented syllables ("pho", "bo", "ban") must NOT match off-topic queries
        off_topic_1 = self.client.get(
            "/api/m04/documents",
            params={"department_id": "VP", "q": "cach nau pho bo ngon"},
            headers=self.owner,
        ).json()["documents"]
        self.assertEqual(off_topic_1, [])

        off_topic_2 = self.client.get(
            "/api/m04/documents",
            params={"department_id": "KT", "q": "ket qua bong da ngoai hang anh"},
            headers=self.owner,
        ).json()["documents"]
        self.assertEqual(off_topic_2, [])

    def test_mixed_accented_and_unaccented_queries_retrieve_target_domain_laws(
        self,
    ) -> None:
        hotich_mixed = self.client.get(
            "/api/m04/documents",
            params={"department_id": "VP", "q": "thẩm quyền chủ tịch về ho tich"},
            headers=self.owner,
        ).json()["documents"]
        self.assertTrue(any("60/2014/QH13" in d["doc_number"] for d in hotich_mixed))

        waste_mixed = self.client.get(
            "/api/m04/documents",
            params={"department_id": "NNMT", "q": "kiểm tra phân loại rac thai"},
            headers=self.owner,
        ).json()["documents"]
        self.assertTrue(
            any(
                d["doc_number"] in {"72/2020/QH14", "45/2022/NĐ-CP"}
                for d in waste_mixed
            )
        )

    def test_official_doc_source_url_validation_and_attachment_rbac(self) -> None:
        # Review Focus #4: reject javascript: and data: schemes in source_url
        bad = self.client.post(
            "/api/m04/documents",
            headers=self.owner,
            json={
                "doc_number": "12/2026/QĐ",
                "title": "Văn bản kiểm tra URL",
                "tier": "dia_phuong",
                "department_id": "ALL",
                "source_url": "javascript:alert(1)",
                "content": "Nội dung kiểm thử an toàn URL.",
            },
        )
        self.assertIn(bad.status_code, (400, 422))

        # Create private NNMT doc + attach PDF -> NNMT officer without private_repo_access gets 403 on /file & detail
        priv_doc = self.client.post(
            "/api/m04/documents",
            headers=self.owner,
            json={
                "doc_number": "NB-99/NNMT",
                "title": "Sổ địa chính nội bộ",
                "tier": "kho_rieng",
                "department_id": "NNMT",
                "source_url": "https://vbpl.vn/tw/Pages/home.aspx",
                "content": "Tài liệu địa chính lưu hành nội bộ.",
            },
        ).json()
        self.assertEqual(priv_doc["source_url"], "https://vbpl.vn/tw/Pages/home.aspx")
        self.assertFalse(priv_doc["has_attachment"])

        att = self.client.post(
            f"/api/m04/documents/{priv_doc['id']}/attachment",
            headers=self.owner,
            files={"file": ("so_dia_chinh.pdf", b"%PDF-1.4 sample pdf content", "application/pdf")},
        )
        self.assertEqual(att.status_code, 200)
        self.assertTrue(att.json()["has_attachment"])
        self.assertEqual(att.json()["attachment_filename"], "so_dia_chinh.pdf")
        self.assertNotIn("attachment_blob", att.json())

        # Review Focus #3: unauthorized officer blocked from viewing detail or streaming private attachment
        self.assertEqual(
            self.client.get(f"/api/m04/documents/{priv_doc['id']}", headers=self.nnmt_officer).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(f"/api/m04/documents/{priv_doc['id']}/file", headers=self.nnmt_officer).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(f"/api/m04/documents/{priv_doc['id']}/file", headers=self.kt_officer).status_code,
            403,
        )

        ok_file = self.client.get(f"/api/m04/documents/{priv_doc['id']}/file", headers=self.owner)
        self.assertEqual(ok_file.status_code, 200)
        self.assertIn("application/pdf", ok_file.headers["content-type"])
        self.assertTrue(ok_file.content.startswith(b"%PDF-1.4"))

        # Patch & Delete gated by can_manage_docs (VP officer allowed on public doc, KT officer forbidden)
        pub_doc = self.client.post(
            "/api/m04/documents",
            headers=self.vp_officer,
            json={
                "doc_number": "88/2026/UBND-VP",
                "title": "Thông báo lịch tiếp công dân định kỳ",
                "tier": "dia_phuong",
                "department_id": "ALL",
                "source_url": "https://chinhphu.vn",
                "content": "Lịch tiếp công dân định kỳ sáng thứ Năm hằng tuần.",
            },
        ).json()
        self.assertEqual(
            self.client.patch(
                f"/api/m04/documents/{pub_doc['id']}",
                headers=self.kt_officer,
                json={"source_url": "https://vbpl.vn"},
            ).status_code,
            403,
        )
        patch_ok = self.client.patch(
            f"/api/m04/documents/{pub_doc['id']}",
            headers=self.vp_officer,
            json={"source_url": "https://vbpl.vn"},
        )
        self.assertEqual(patch_ok.status_code, 200)
        self.assertEqual(patch_ok.json()["source_url"], "https://vbpl.vn")
        self.assertEqual(
            self.client.delete(f"/api/m04/documents/{pub_doc['id']}", headers=self.kt_officer).status_code,
            403,
        )
        self.assertEqual(
            self.client.delete(f"/api/m04/documents/{pub_doc['id']}", headers=self.vp_officer).status_code,
            200,
        )

    def test_session_raw_file_streaming_isolation_and_ram_wipe(self) -> None:
        up = self.client.post(
            "/api/m05/sessions/sess-view-1/upload?department_id=VP",
            headers=self.owner,
            files={"file": ("to_trinh.pdf", b"%PDF-1.4 session binary bytes", "application/pdf")},
        ).json()
        fid = up["files"][0]["file_id"]
        self.assertTrue(up["files"][0]["has_raw"])

        # Cross-user and cross-dept access denied
        self.assertEqual(
            self.client.get(
                f"/api/m05/sessions/sess-view-1/files/{fid}/raw?department_id=VP",
                headers=self.vp_officer,
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(
                f"/api/m05/sessions/sess-view-1/files/{fid}/raw?department_id=KT",
                headers=self.owner,
            ).status_code,
            404,
        )

        raw_ok = self.client.get(
            f"/api/m05/sessions/sess-view-1/files/{fid}/raw?department_id=VP",
            headers=self.owner,
        )
        self.assertEqual(raw_ok.status_code, 200)
        self.assertIn("application/pdf", raw_ok.headers["content-type"])
        self.assertEqual(raw_ok.content, b"%PDF-1.4 session binary bytes")

        # Wipe session -> binary bytes purged from RAM
        self.client.delete("/api/sessions/sess-view-1?department_id=VP", headers=self.owner)
        self.assertEqual(
            self.client.get(
                f"/api/m05/sessions/sess-view-1/files/{fid}/raw?department_id=VP",
                headers=self.owner,
            ).status_code,
            404,
        )


if __name__ == "__main__":
    unittest.main()
