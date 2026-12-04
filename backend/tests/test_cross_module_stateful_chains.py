import os
import tempfile
import unicodedata
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from backend.db import init_db
from backend.main import app


class CrossModuleStatefulChainsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "chains.db"
        os.environ["UBND_DB_PATH"] = str(self.db_path)
        os.environ["UBND_REQUIRE_AUTH_TOKEN"] = "1"
        os.environ.pop("GEMINI_API_KEY", None)
        init_db(self.db_path, commune_name="UBND Phường Thanh Khê")
        self.client = TestClient(app)

        self.owner_headers = self._login("tsh.co@tshorg.vn")
        self.vp_headers = self._login("canbo.vp@ubnd.vn")
        self.kt_headers = self._login("canbo.kt@ubnd.vn")
        self.nnmt_headers = self._login("canbo.nnmt@ubnd.vn")

    def tearDown(self) -> None:
        os.environ.pop("UBND_REQUIRE_AUTH_TOKEN", None)
        self.tmp.cleanup()

    def _login(self, email: str) -> dict[str, str]:
        res = self.client.post(
            "/api/auth/login",
            json={"email": email, "password": "Ubnd@2026"},
        )
        self.assertEqual(res.status_code, 200)
        return {"Authorization": f"Bearer {res.json()['token']}"}

    def test_chain_a_m05_dossier_to_m01_multiturn_to_m02_to_m03_to_m06_kpi_lifecycle(
        self,
    ) -> None:
        sid = "chain-a-land-dossier"

        # 1. M05: Upload two conflicting land dossier files in NNMT
        f1 = (
            "ĐƠN ĐỀ NGHỊ HÒA GIẢI ĐẤT ĐAI\n"
            "Họ tên: Lê Văn Hải\nSố CCCD: 048085001122\n"
            "Thửa đất số: 215\nTờ bản đồ số: 09\nDiện tích: 1.320,5 m2\n"
            "Ngày lập: 10/11/2026\nĐịa chỉ: Tổ dân phố 7"
        ).encode("utf-8")
        f2 = (
            "BIÊN BẢN ĐO ĐẠC HIỆN TRẠNG\n"
            "Chủ hộ: Lê Văn Hải\nSố CCCD: 048085001122\n"
            "Thửa đất số: 215\nTờ bản đồ số: 09\nDiện tích: 1.410,5 m2\n"
            "Ngày lập: 12/11/2026\nĐịa chỉ: Tổ dân phố 7"
        ).encode("utf-8")

        self.assertEqual(
            self.client.post(
                f"/api/m05/sessions/{sid}/upload?department_id=NNMT",
                headers=self.nnmt_headers,
                files={"file": ("don_hoa_giai.txt", f1, "text/plain")},
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.post(
                f"/api/m05/sessions/{sid}/upload?department_id=NNMT",
                headers=self.nnmt_headers,
                files={"file": ("bien_ban_hien_trang.txt", f2, "text/plain")},
            ).status_code,
            200,
        )

        diff = self.client.post(
            f"/api/m05/sessions/{sid}/process",
            headers=self.nnmt_headers,
            json={"action": "doi_chieu", "department_id": "NNMT"},
        )
        self.assertEqual(diff.status_code, 200)
        self.assertTrue(
            any("Diện tích" in h for h in diff.json()["highlights"]),
            msg=f"Expected area conflict highlight, got {diff.json()['highlights']}",
        )

        # 2. M01: Same session_id carries uploaded dossier context into legal Q&A
        chat1 = self.client.post(
            "/api/m01/chat",
            headers=self.nnmt_headers,
            json={
                "session_id": sid,
                "department_id": "NNMT",
                "mode": "tham_dinh",
                "message": "Thẩm định hồ sơ hòa giải tranh chấp đất đai trong phiên theo Luật Đất đai 2024",
            },
        )
        self.assertEqual(chat1.status_code, 200)
        reply1 = chat1.json()["reply"]
        self.assertTrue(any("31/2024/QH15" in c["doc_number"] for c in reply1["citations"]))
        self.assertIn("don_hoa_giai.txt", reply1["content"])

        # 3. M02: Multi-option policy analysis
        m02 = self.client.post(
            "/api/m02/analyze",
            headers=self.nnmt_headers,
            json={
                "department_id": "NNMT",
                "topic": "Phương án tổ chức hòa giải tranh chấp ranh giới thửa đất số 215",
                "context": "Chênh lệch 90 m2 giữa đơn đề nghị và biên bản đo đạc thực địa",
            },
        )
        self.assertEqual(m02.status_code, 200)
        opt_a = m02.json()["options"][0]

        # 4. M03: Draft Quyết định thành lập Hội đồng hòa giải from M02 option & verify 100/100 audit
        m03_draft = self.client.post(
            "/api/m03/draft",
            headers=self.nnmt_headers,
            json={
                "department_id": "NNMT",
                "doc_type": "Quyết định",
                "title": f"Thành lập Hội đồng hòa giải tranh chấp đất đai ({opt_a['code']})",
                "key_points": "Đo đạc xác minh lại mốc giới thửa đất số 215; lập biên bản hòa giải đúng thời hạn",
                "authority_mode": "chu_tich",
            },
        )
        self.assertEqual(m03_draft.status_code, 200)
        numbered = m03_draft.json()["draft_text"].replace("Số: .../", "Số: 42/", 1)
        m03_audit = self.client.post(
            "/api/m03/audit",
            headers=self.nnmt_headers,
            json={
                "department_id": "NNMT",
                "doc_type": "Quyết định",
                "draft_text": numbered,
            },
        )
        self.assertEqual(m03_audit.status_code, 200)
        self.assertEqual(m03_audit.json()["score"], 100)

        # 5. M06: Create task referencing 42/QĐ-UBND and verify KPI math invariant across all status transitions
        task = self.client.post(
            "/api/m06/tasks",
            headers=self.nnmt_headers,
            json={
                "title": "Niêm yết và tổ chức hòa giải thửa đất 215",
                "description": "Theo Quyết định 42/QĐ-UBND",
                "department_id": "NNMT",
                "assignee": "Phạm Quốc Bảo",
                "due_date": "2026-12-01",
                "priority": "khan",
                "ref_doc_number": "42/QĐ-UBND",
            },
        )
        self.assertEqual(task.status_code, 200)
        tid = task.json()["id"]

        for status_val, prog_val in (
            ("sap_den_han", 50),
            ("hoan_thanh", 100),
        ):
            p = self.client.patch(
                f"/api/m06/tasks/{tid}",
                headers=self.owner_headers if status_val == "hoan_thanh" else self.nnmt_headers,
                json={"status": status_val, "progress": prog_val},
            )
            self.assertEqual(p.status_code, 200)
            listing = self.client.get("/api/m06/tasks", headers=self.nnmt_headers).json()
            kpis = listing["kpis"]
            self.assertEqual(
                kpis["total"],
                kpis["in_progress"] + kpis["due_soon"] + kpis["completed"],
            )

    def test_chain_b_m04_update_request_blocks_cross_dept_kho_rieng_idor_and_indexes_immediately_on_approval(
        self,
    ) -> None:
        # 1. KT officer submits a confidential 'kho_rieng' update request for KT AND a public 'dia_phuong' request
        kt_priv_req = self.client.post(
            "/api/m04/update-requests",
            headers=self.kt_headers,
            json={
                "doc_number": "888/HD-KT-NB",
                "title": "Hướng dẫn nội bộ thẩm tra quyết toán chợ Hòa Cường",
                "tier": "kho_rieng",
                "department_id": "KT",
                "reason": "Tài liệu nghiệp vụ mật riêng của bộ phận Tài chính - Kế toán.",
            },
        )
        self.assertEqual(kt_priv_req.status_code, 200)
        priv_req_id = kt_priv_req.json()["id"]

        kt_pub_req = self.client.post(
            "/api/m04/update-requests",
            headers=self.kt_headers,
            json={
                "doc_number": "777/NQ-HĐND-TX",
                "title": "Nghị quyết về mức thu phí chợ đêm du lịch năm 2027",
                "tier": "dia_phuong",
                "department_id": "KT",
                "reason": "Văn bản địa phương mới ban hành áp dụng toàn phường.",
            },
        )
        self.assertEqual(kt_pub_req.status_code, 200)
        pub_req_id = kt_pub_req.json()["id"]

        # 2. While cho_duyet, M01 MUST NOT retrieve 777/NQ-HĐND-TX or 888/HD-KT-NB
        pre_docs = self.client.get(
            "/api/m04/documents",
            params={"department_id": "KT", "q": "777/NQ-HĐND-TX"},
            headers=self.owner_headers,
        ).json()["documents"]
        self.assertEqual(pre_docs, [])

        # 3. IDOR check: VP officer (can_approve_doc_requests=True, department=VP) MUST NOT see or approve KT's 'kho_rieng' request!
        vp_visible_reqs = self.client.get(
            "/api/m04/update-requests",
            headers=self.vp_headers,
        ).json()["requests"]
        self.assertFalse(
            any(r["id"] == priv_req_id for r in vp_visible_reqs),
            msg="VP officer must not see KT's confidential kho_rieng update request!",
        )

        vp_idor_approve = self.client.patch(
            f"/api/m04/update-requests/{priv_req_id}/review",
            headers=self.vp_headers,
            json={
                "status": "da_duyet",
                "content": "Cố tình duyệt chéo kho riêng phòng KT",
            },
        )
        self.assertEqual(
            vp_idor_approve.status_code,
            403,
            msg=f"VP officer approving KT kho_rieng request must return 403, got {vp_idor_approve.status_code}",
        )

        # 4. VP officer CAN approve KT's public 'dia_phuong' request
        vp_pub_approve = self.client.patch(
            f"/api/m04/update-requests/{pub_req_id}/review",
            headers=self.vp_headers,
            json={
                "status": "da_duyet",
                "issuer": "HĐND Phường Thanh Khê",
                "issued_date": "2026-11-22",
                "summary": "Quy định mức thu phí chợ đêm du lịch năm 2027",
                "content": "Điều 1. Quy định chi tiết mức thu phí chợ đêm du lịch năm 2027 trên địa bàn phường.",
                "source_url": "https://vbpl.vn/nq-777-cho-dem",
            },
        )
        self.assertEqual(vp_pub_approve.status_code, 200)

        # 5. Owner approves KT's 'kho_rieng' request -> KT sees it, VP still cannot see it
        owner_priv_approve = self.client.patch(
            f"/api/m04/update-requests/{priv_req_id}/review",
            headers=self.owner_headers,
            json={
                "status": "da_duyet",
                "content": "Hướng dẫn nội bộ thẩm tra quyết toán chợ Hòa Cường dành riêng cho KT.",
            },
        )
        self.assertEqual(owner_priv_approve.status_code, 200)

        # 6. M01 immediately retrieves 777/NQ-HĐND-TX via NFD decomposed query
        nfd_q = unicodedata.normalize("NFD", "mức thu phí chợ đêm du lịch năm 2027")
        m01_after = self.client.post(
            "/api/m01/chat",
            headers=self.kt_headers,
            json={
                "session_id": "chain-b-rag",
                "department_id": "KT",
                "mode": "nghiep_vu",
                "message": nfd_q,
            },
        )
        self.assertEqual(m01_after.status_code, 200)
        cites_after = [c["doc_number"] for c in m01_after.json()["reply"]["citations"]]
        self.assertIn("777/NQ-HĐND-TX", cites_after)

        # VP cannot see 888/HD-KT-NB in M04
        vp_m04_leak = self.client.get(
            "/api/m04/documents",
            params={"department_id": "VP", "q": "888/HD-KT-NB"},
            headers=self.vp_headers,
        ).json()["documents"]
        self.assertEqual(vp_m04_leak, [])

        # 7. M07 Audit log records the approval trail
        logs = self.client.get("/api/m07/audit-logs", headers=self.owner_headers).json()["logs"]
        actions = {lg["action"] for lg in logs}
        self.assertIn("REQUEST_DOC_UPDATE", actions)
        self.assertIn("APPROVE_DOC_REQUEST", actions)


if __name__ == "__main__":
    unittest.main()
