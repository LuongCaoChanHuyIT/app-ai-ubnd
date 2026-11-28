from __future__ import annotations

import os
import tempfile
import unittest
from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient

from backend.db import get_conn, hash_password, init_db, utc_now_iso
from backend.main import app
from backend.services.legal_kb import search_official_docs_smart
from backend.services.nd30_engine import (
    audit_nd30_draft,
    export_nd30_docx_bytes,
    format_nd30_dateline,
    resolve_doc_symbol_and_kind,
)


class DomainWorkflowsHardeningTests(unittest.TestCase):
    def setUp(self) -> None:
        self._prev_db = os.environ.get("UBND_DB_PATH")
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "domain_hardening.db"
        os.environ["UBND_DB_PATH"] = str(self.db_path)
        os.environ.pop("UBND_REQUIRE_AUTH_TOKEN", None)
        init_db(self.db_path, commune_name="Phường Chợ Quán")
        self.client = TestClient(app)
        now = utc_now_iso()
        pwd = hash_password("Ubnd@2026")

        with get_conn(self.db_path) as conn:
            personas = [
                ("du.leader@ubnd.vn", "Trần Bí Thư", "Bí thư Đảng ủy", "officer", "agency_leader", "DU", "DU_VP", 1, 1, 1, 1),
                ("du.spec@ubnd.vn", "Lê Đảng Viên", "Chuyên viên Đảng ủy", "officer", "specialist", "DU", "DU_XD", 1, 0, 0, 1),
                ("mttq.leader@ubnd.vn", "Phạm Chủ Tịch MTTQ", "Chủ tịch UBMTTQ", "officer", "agency_leader", "UBMTTQ", "VP", 1, 1, 1, 1),
                ("vp.clerk@ubnd.vn", "Võ Văn Thư", "Văn thư lưu trữ", "officer", "clerk", "UBND", "VP", 1, 1, 0, 1),
                ("vp.head@ubnd.vn", "Đặng Chánh VP", "Chánh Văn phòng", "officer", "dept_head", "UBND", "VP", 1, 1, 1, 1),
            ]
            for email, fname, pos, role, rbac, ag, dept, priv, mdoc, adoc, mtask in personas:
                conn.execute(
                    """
                    INSERT INTO users_rbac(
                        email, full_name, position, role, rbac_role, agency_id, department_id,
                        private_repo_access, can_manage_docs, can_approve_doc_requests,
                        can_manage_tasks, password_hash, active, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                    """,
                    (email, fname, pos, role, rbac, ag, dept, priv, mdoc, adoc, mtask, pwd, now),
                )
            conn.commit()

    def tearDown(self) -> None:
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

    def test_01_nd30_dateline_padding_and_party_mttq_symbols_pass_audit(self) -> None:
        # 1. Phụ lục I Nghị định 30/2020/NĐ-CP dateline zero-padding rules
        self.assertEqual(format_nd30_dateline(date(2026, 2, 5)), "ngày 05 tháng 02 năm 2026")
        self.assertEqual(format_nd30_dateline(date(2026, 1, 15)), "ngày 15 tháng 01 năm 2026")
        self.assertEqual(format_nd30_dateline(date(2026, 4, 8)), "ngày 08 tháng 4 năm 2026")
        self.assertEqual(format_nd30_dateline(date(2026, 11, 28)), "ngày 28 tháng 11 năm 2026")

        # 2. Party (DU - Quy định 66-QĐ/TW) & MTTQ symbol resolution
        self.assertEqual(resolve_doc_symbol_and_kind("Công văn", "DU_VP", "DU"), ("Công văn", "CV/ĐU"))
        self.assertEqual(resolve_doc_symbol_and_kind("Báo cáo", "DU_VP", "DU"), ("Báo cáo", "BC/ĐU"))
        self.assertEqual(resolve_doc_symbol_and_kind("Thông báo", "VP", "UBMTTQ"), ("Thông báo", "TB-MTTQ"))

        du_hdr = self._auth_headers("du.leader@ubnd.vn")
        mttq_hdr = self._auth_headers("mttq.leader@ubnd.vn")

        du_cv = self.client.post(
            "/api/soan-thao/drafts",
            headers=du_hdr,
            json={"doc_slug": "cong-van", "title": "Triển khai sinh hoạt chuyên đề quý IV"},
        )
        self.assertEqual(du_cv.status_code, 201, msg=du_cv.text)
        du_cv_data = du_cv.json()
        self.assertIn("ĐẢNG CỘNG SẢN VIỆT NAM", du_cv_data["draft"]["content"])
        self.assertIn("-CV/ĐU", du_cv_data["draft"]["content"])
        self.assertGreaterEqual(du_cv_data["audit"]["score"], 90, msg=du_cv_data["audit"])
        self.assertEqual(du_cv_data["audit"]["criteria"][0]["status"], "dat")

        mttq_tb = self.client.post(
            "/api/soan-thao/drafts",
            headers=mttq_hdr,
            json={"doc_slug": "thong-bao", "title": "Tổ chức Ngày hội Đại đoàn kết toàn dân tộc"},
        )
        self.assertEqual(mttq_tb.status_code, 201, msg=mttq_tb.text)
        mttq_data = mttq_tb.json()
        self.assertIn("/TB-MTTQ", mttq_data["draft"]["content"])
        self.assertGreaterEqual(mttq_data["audit"]["score"], 90, msg=mttq_data["audit"])

    def test_02_specialized_templates_giay_moi_bien_ban_giay_gioi_thieu_cong_dien_pass_audit(self) -> None:
        owner_hdr = self._auth_headers("tsh.co@tshorg.vn")

        gm = self.client.post(
            "/api/soan-thao/drafts",
            headers=owner_hdr,
            json={"doc_slug": "giay-moi", "title": "Họp giao ban kinh tế – xã hội tháng 12"},
        ).json()
        self.assertIn("Trân trọng kính mời", gm["draft"]["content"])
        self.assertIn("1. Thành phần", gm["draft"]["content"])
        self.assertIn("2. Thời gian", gm["draft"]["content"])
        self.assertIn("3. Địa điểm", gm["draft"]["content"])
        self.assertGreaterEqual(gm["audit"]["score"], 90, msg=gm["audit"])

        bb = self.client.post(
            "/api/soan-thao/drafts",
            headers=owner_hdr,
            json={"doc_slug": "bien-ban", "title": "Hòa giải tranh chấp ranh giới đất đai tại Khu phố 2"},
        ).json()
        self.assertIn("THƯ KÝ", bb["draft"]["content"])
        self.assertIn("NGƯỜI CHỦ TRÌ", bb["draft"]["content"])
        self.assertNotIn("Nơi nhận:", bb["draft"]["content"])
        self.assertGreaterEqual(bb["audit"]["score"], 90, msg=bb["audit"])

        ggt = self.client.post(
            "/api/soan-thao/drafts",
            headers=owner_hdr,
            json={"doc_slug": "giay-gioi-thieu", "title": "Liên hệ trích lục hồ sơ địa chính tại Chi nhánh VPĐKĐĐ"},
        ).json()
        self.assertIn("Trân trọng giới thiệu", ggt["draft"]["content"])
        self.assertIn("Giấy này có giá trị đến hết ngày", ggt["draft"]["content"])
        self.assertGreaterEqual(ggt["audit"]["score"], 90, msg=ggt["audit"])

        cd = self.client.post(
            "/api/soan-thao/drafts",
            headers=owner_hdr,
            json={"doc_slug": "cong-dien", "title": "Chủ động ứng phó triều cường và mưa lớn diện rộng"},
        ).json()
        self.assertIn("ĐIỆN:", cd["draft"]["content"])
        self.assertGreaterEqual(cd["audit"]["score"], 90, msg=cd["audit"])

    def test_03_incoming_task_lifecycle_sync_and_recall(self) -> None:
        clerk_hdr = self._auth_headers("vp.clerk@ubnd.vn")
        head_hdr = self._auth_headers("vp.head@ubnd.vn")
        vp_spec_hdr = self._auth_headers("canbo.vp@ubnd.vn")

        inc = self.client.post(
            "/api/van-ban/den",
            headers=clerk_hdr,
            json={
                "doc_number": "712/UBND-TP",
                "issued_date": "2026-11-25",
                "issuer": "UBND Thành phố",
                "title": "Rà soát danh mục TTHC liên thông điện tử",
                "department_id": "VP",
            },
        ).json()["document"]
        inc_id = inc["id"]

        asg = self.client.post(
            f"/api/van-ban/den/{inc_id}/assign",
            headers=head_hdr,
            json={
                "assignee_email": "canbo.vp@ubnd.vn",
                "department_id": "VP",
                "due_date": "2026-12-05",
                "needs_reply_doc": True,
            },
        ).json()
        task_id = asg["task"]["id"]

        # Officer starts processing -> incoming_documents.status syncs to 'dang_xu_ly'
        r_start = self.client.patch(
            f"/api/van-ban/cong-viec/{task_id}",
            headers=vp_spec_hdr,
            json={"workflow_stage": "dang_xu_ly"},
        )
        self.assertEqual(r_start.status_code, 200)
        inc_mid = self.client.get(f"/api/van-ban/den/{inc_id}", headers=head_hdr).json()["document"]
        self.assertEqual(inc_mid["status"], "dang_xu_ly")

        # Dept head approves da_xong -> incoming_documents.status syncs to 'da_xu_ly'
        r_done = self.client.patch(
            f"/api/van-ban/cong-viec/{task_id}",
            headers=head_hdr,
            json={"workflow_stage": "da_xong"},
        )
        self.assertEqual(r_done.status_code, 200)
        inc_done = self.client.get(f"/api/van-ban/den/{inc_id}", headers=head_hdr).json()["document"]
        self.assertEqual(inc_done["status"], "da_xu_ly")

        # Clerk can explicitly mark thu_hoi via PATCH /api/van-ban/den/{id}, while specialist gets 403
        spec_recall = self.client.patch(
            f"/api/van-ban/den/{inc_id}",
            headers=vp_spec_hdr,
            json={"status": "thu_hoi"},
        )
        self.assertEqual(spec_recall.status_code, 403)

        clerk_recall = self.client.patch(
            f"/api/van-ban/den/{inc_id}",
            headers=clerk_hdr,
            json={"status": "thu_hoi"},
        )
        self.assertEqual(clerk_recall.status_code, 200)
        self.assertEqual(clerk_recall.json()["document"]["status"], "thu_hoi")

    def test_04_outgoing_sequential_numbering_duplicate_409_content_injection_and_incoming_closure(self) -> None:
        clerk_hdr = self._auth_headers("vp.clerk@ubnd.vn")
        vp_spec_hdr = self._auth_headers("canbo.vp@ubnd.vn")

        inc = self.client.post(
            "/api/van-ban/den",
            headers=clerk_hdr,
            json={
                "doc_number": "880/SNV-CCHC",
                "issued_date": "2026-11-26",
                "issuer": "Sở Nội vụ",
                "title": "Báo cáo công tác cải cách hành chính năm 2026",
                "department_id": "VP",
                "assigned_to": "canbo.vp@ubnd.vn",
            },
        ).json()["document"]

        draft_res = self.client.post(
            "/api/soan-thao/drafts",
            headers=vp_spec_hdr,
            json={
                "doc_slug": "cong-van",
                "title": "Báo cáo phúc đáp Sở Nội vụ về CCHC năm 2026",
                "incoming_doc_id": inc["id"],
            },
        )
        self.assertEqual(draft_res.status_code, 201)
        draft_id = draft_res.json()["draft"]["id"]

        pub = self.client.post(
            f"/api/soan-thao/drafts/{draft_id}/publish-outgoing",
            headers=vp_spec_hdr,
        ).json()
        out_id = pub["outgoing_document"]["id"]
        self.assertEqual(pub["outgoing_document"]["incoming_doc_id"], inc["id"])

        # Clerk queries sequential next-number
        nxt = self.client.get(
            "/api/van-ban/di/next-number?doc_type=Công+văn&department_id=VP",
            headers=clerk_hdr,
        )
        self.assertEqual(nxt.status_code, 200, msg=nxt.text)
        suggested_num = nxt.json()["suggested_issue_number"]
        self.assertTrue(suggested_num.endswith("/UBND-VP"), msg=suggested_num)

        # Clerk issues official number -> replaces 'Số: .../UBND-VP' in content & closes incoming doc
        issued = self.client.patch(
            f"/api/van-ban/di/{out_id}",
            headers=clerk_hdr,
            json={"issue_number": suggested_num, "status": "hoan_thanh"},
        )
        self.assertEqual(issued.status_code, 200, msg=issued.text)
        out_doc = issued.json()["document"]
        self.assertIn(f"Số: {suggested_num}", out_doc["content"])
        self.assertNotIn("Số: .../", out_doc["content"])

        inc_after = self.client.get(f"/api/van-ban/den/{inc['id']}", headers=clerk_hdr).json()["document"]
        self.assertEqual(inc_after["status"], "da_xu_ly")

        # Second outgoing doc attempting duplicate issue_number in same agency & year -> 409
        dup_draft = self.client.post(
            "/api/van-ban/di",
            headers=vp_spec_hdr,
            json={
                "issue_number": "",
                "doc_type": "Công văn",
                "title": "Dự thảo công văn thứ hai",
                "department_id": "VP",
                "status": "du_thao",
            },
        ).json()["document"]
        dup_issue = self.client.patch(
            f"/api/van-ban/di/{dup_draft['id']}",
            headers=clerk_hdr,
            json={"issue_number": suggested_num, "status": "hoan_thanh"},
        )
        self.assertEqual(dup_issue.status_code, 409)

    def test_05_binary_docx_copilot_reference_extraction(self) -> None:
        import io
        vp_spec_hdr = self._auth_headers("canbo.vp@ubnd.vn")
        docx_bytes = export_nd30_docx_bytes(
            "ỦY BAN NHÂN DÂN THÀNH PHỐ\nNội dung chỉ đạo kiểm tra trật tự đô thị tuyến đường Trần Hưng Đạo.",
            "Công văn chỉ đạo",
        )
        res = self.client.post(
            "/api/soan-thao/extract-reference",
            headers=vp_spec_hdr,
            files={
                "file": (
                    "chi_dao_tp.docx",
                    io.BytesIO(docx_bytes),
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
            },
        )
        self.assertEqual(res.status_code, 200, msg=res.text)
        self.assertIn("Trần Hưng Đạo", res.json()["extracted_text"])

    def test_06_doc_update_request_preserves_8_depts_enforces_agency_and_auto_expires_replaced_rag_doc(self) -> None:
        now = utc_now_iso()
        with get_conn(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO official_documents(
                    doc_number, title, doc_type, tier, department_id,
                    issuer, issued_date, status, summary, content,
                    agency_id, validity_status, created_at
                ) VALUES (
                    '01-HD/ĐU', 'Hướng dẫn sinh hoạt chi bộ năm 2024', 'Hướng dẫn', 'kho_rieng', 'DU_XD',
                    'Đảng ủy Phường Chợ Quán', '2024-03-10', 'con_hieu_luc',
                    'Quy trình sinh hoạt chi bộ định kỳ cũ năm 2024',
                    'Quy trình sinh hoạt chi bộ định kỳ cũ năm 2024 tại các khu phố trực thuộc Đảng bộ phường.',
                    'DU', 'con_hieu_luc', ?
                )
                """,
                (now,),
            )
            conn.commit()

        before_hits = search_official_docs_smart(
            "sinh hoạt chi bộ",
            "DU_XD",
            db_path=self.db_path,
            agency_id="DU",
        )
        self.assertIn("01-HD/ĐU", [d["doc_number"] for d in before_hits])

        du_spec_hdr = self._auth_headers("du.spec@ubnd.vn")
        du_leader_hdr = self._auth_headers("du.leader@ubnd.vn")
        ubnd_head_hdr = self._auth_headers("vp.head@ubnd.vn")

        create_req = self.client.post(
            "/api/m04/update-requests",
            headers=du_spec_hdr,
            json={
                "doc_number": "12-HD/ĐU",
                "title": "Hướng dẫn sinh hoạt chi bộ điện tử năm 2026",
                "tier": "kho_rieng",
                "department_id": "DU_XD",
                "replaces_doc_number": "01-HD/ĐU",
                "reason": "Thay thế hướng dẫn 01-HD/ĐU đã hết hiệu lực thi hành",
            },
        )
        self.assertEqual(create_req.status_code, 200, msg=create_req.text)
        req_row = create_req.json()
        self.assertEqual(req_row["department_id"], "DU_XD")
        self.assertEqual(req_row["agency_id"], "DU")
        self.assertEqual(req_row["replaces_doc_number"], "01-HD/ĐU")

        # Cross-agency approver (UBND dept_head) must be blocked with 403
        cross_review = self.client.patch(
            f"/api/m04/update-requests/{req_row['id']}/review",
            headers=ubnd_head_hdr,
            json={"status": "da_duyet"},
        )
        self.assertEqual(cross_review.status_code, 403)

        # Same-agency Party leader approves -> inserts DU doc & auto-expires 01-HD/ĐU
        ok_review = self.client.patch(
            f"/api/m04/update-requests/{req_row['id']}/review",
            headers=du_leader_hdr,
            json={
                "status": "da_duyet",
                "issuer": "Đảng ủy Phường Chợ Quán",
                "issued_date": "2026-11-28",
                "doc_type": "Hướng dẫn",
                "summary": "Hướng dẫn sinh hoạt chi bộ trên Sổ tay đảng viên điện tử",
                "content": "Quy trình sinh hoạt chi bộ định kỳ mới năm 2026 trên nền tảng Sổ tay đảng viên điện tử.",
            },
        )
        self.assertEqual(ok_review.status_code, 200, msg=ok_review.text)
        inserted = ok_review.json()["inserted_document"]
        self.assertEqual(inserted["agency_id"], "DU")
        self.assertEqual(inserted["department_id"], "DU_XD")

        with get_conn(self.db_path) as conn:
            old_doc = dict(
                conn.execute(
                    "SELECT status, validity_status, superseded_by FROM official_documents WHERE doc_number = '01-HD/ĐU'"
                ).fetchone()
            )
        self.assertEqual(old_doc["validity_status"], "het_hieu_luc")
        self.assertEqual(old_doc["status"], "het_hieu_luc")
        self.assertEqual(old_doc["superseded_by"], "12-HD/ĐU")

        after_hits = search_official_docs_smart(
            "sinh hoạt chi bộ",
            "DU_XD",
            db_path=self.db_path,
            agency_id="DU",
        )
        hit_nums = [d["doc_number"] for d in after_hits]
        self.assertIn("12-HD/ĐU", hit_nums)
        self.assertNotIn("01-HD/ĐU", hit_nums)

    def test_07_citizen_feedback_assign_creates_sla_task_and_auto_resolves_on_completion(self) -> None:
        vp_spec_hdr = self._auth_headers("canbo.vp@ubnd.vn")
        owner_hdr = self._auth_headers("tsh.co@tshorg.vn")

        fb = self.client.post(
            "/api/dieu-hanh/phan-anh",
            headers=vp_spec_hdr,
            json={
                "title": "Ngập nước cục bộ hẻm 142 Trần Bình Trọng sau mưa lớn",
                "neighborhood": "Khu phố 3",
                "field_code": "DT",
                "severity": "khan",
                "department_id": "NNMT",
            },
        ).json()["feedback"]
        fb_id = fb["id"]

        # Specialist cannot assign SLA task
        forbidden = self.client.post(
            f"/api/dieu-hanh/phan-anh/{fb_id}/assign",
            headers=vp_spec_hdr,
            json={
                "assignee_email": "canbo.nnmt@ubnd.vn",
                "department_id": "NNMT",
                "due_date": "2026-12-01",
            },
        )
        self.assertEqual(forbidden.status_code, 403)

        assigned = self.client.post(
            f"/api/dieu-hanh/phan-anh/{fb_id}/assign",
            headers=owner_hdr,
            json={
                "assignee_email": "canbo.nnmt@ubnd.vn",
                "department_id": "NNMT",
                "due_date": "2026-12-01",
                "note": "Kiểm tra hiện trường và khơi thông miệng thu nước trong 24 giờ",
            },
        )
        self.assertIn(assigned.status_code, {200, 201}, msg=assigned.text)
        payload = assigned.json()
        task_id = payload["task"]["id"]
        self.assertEqual(payload["feedback"]["task_id"], task_id)
        self.assertEqual(payload["feedback"]["status"], "dang_xu_ly")
        self.assertEqual(payload["task"]["ref_doc_number"], fb["code"])

        with get_conn(self.db_path) as conn:
            notif = conn.execute(
                "SELECT title FROM notifications WHERE lower(recipient_email) = 'canbo.nnmt@ubnd.vn' ORDER BY id DESC LIMIT 1"
            ).fetchone()
        self.assertIsNotNone(notif)
        self.assertIn(fb["code"], str(notif["title"]))

        # Completing the linked task automatically resolves the citizen feedback hotspot
        done_res = self.client.patch(
            f"/api/van-ban/cong-viec/{task_id}",
            headers=owner_hdr,
            json={"workflow_stage": "da_xong"},
        )
        self.assertEqual(done_res.status_code, 200, msg=done_res.text)

        fb_list = self.client.get("/api/dieu-hanh/phan-anh", headers=owner_hdr).json()["feedbacks"]
        matched_fb = next(item for item in fb_list if item["id"] == fb_id)
        self.assertEqual(matched_fb["status"], "da_xu_ly")


if __name__ == "__main__":
    unittest.main()
