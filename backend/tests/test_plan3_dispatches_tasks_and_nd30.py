from __future__ import annotations

import io
import os
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

import docx
from fastapi.testclient import TestClient

from backend.db import get_conn, hash_password, init_db, utc_now_iso
from backend.main import app


class Plan3DispatchesTasksAndNd30Tests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "plan3_vanban.db"
        os.environ["UBND_DB_PATH"] = str(self.db_path)
        os.environ.pop("UBND_REQUIRE_AUTH_TOKEN", None)
        init_db(self.db_path, commune_name="Phường Chợ Quán")

        now = utc_now_iso()
        pwd = hash_password("Ubnd@2026")
        with get_conn(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO users_rbac(
                    email, full_name, position, role, department_id,
                    private_repo_access, can_manage_docs, can_approve_doc_requests,
                    can_manage_tasks, password_hash, active, created_at,
                    rbac_role, agency_id, staff_code
                ) VALUES (?, ?, ?, 'officer', 'VP', 1, 1, 0, 1, ?, 1, ?, 'clerk', 'UBND', 'CB-VT01')
                """,
                ("vanthu@ubnd.vn", "Nguyễn Thị Văn Thư", "Văn thư UBND", pwd, now),
            )
            conn.execute(
                """
                INSERT INTO users_rbac(
                    email, full_name, position, role, department_id,
                    private_repo_access, can_manage_docs, can_approve_doc_requests,
                    can_manage_tasks, password_hash, active, created_at,
                    rbac_role, agency_id, staff_code
                ) VALUES (?, ?, ?, 'officer', 'DU_VP', 1, 0, 0, 1, ?, 1, ?, 'specialist', 'DU', 'CB-DU01')
                """,
                ("canbo.du@danguy.vn", "Trần Đảng Ủy", "Chuyên viên Văn phòng Đảng ủy", pwd, now),
            )
            conn.commit()

        self.client = TestClient(app)
        self.clerk_headers = {"X-Actor-Email": "vanthu@ubnd.vn"}
        self.spec_headers = {"X-Actor-Email": "canbo.vhxh@ubnd.vn"}
        self.du_headers = {"X-Actor-Email": "canbo.du@danguy.vn"}
        self.admin_headers = {"X-Actor-Email": "tsh.co@tshorg.vn"}

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_ai_incoming_extract_and_clerk_registration_with_secret_and_agency_isolation(
        self,
    ) -> None:
        raw_text = (
            "SỞ TƯ PHÁP TP. HỒ CHÍ MINH\n"
            "Số: 1729/STP-PBGDPL ngày 15/11/2026 của Sở Tư pháp về tuyên truyền pháp luật Quý IV năm 2026.\n"
            "Đề nghị UBND Phường triển khai trước ngày 05/12/2026.\n"
            "KT. GIÁM ĐỐC - Nguyễn Văn Minh"
        )
        ext_res = self.client.post(
            "/api/van-ban/den/extract",
            headers=self.clerk_headers,
            files={"main_file": ("cong_van_1729.txt", raw_text.encode("utf-8"), "text/plain")},
        )
        self.assertEqual(ext_res.status_code, 200, ext_res.text)
        extracted = ext_res.json()["extracted"]
        self.assertEqual(extracted["doc_number"], "1729/STP-PBGDPL")
        self.assertEqual(extracted["issued_date"], "2026-11-15")
        self.assertIn("Sở Tư pháp", extracted["issuer"])

        # Specialist cannot register incoming dispatches (403)
        forbid_post = self.client.post(
            "/api/van-ban/den",
            headers=self.spec_headers,
            json={
                "doc_number": "1729/STP-PBGDPL",
                "issued_date": "2026-11-15",
                "received_date": "2026-11-16",
                "doc_type": "Công văn",
                "issuer": "Sở Tư pháp",
                "field_code": "TP",
                "title": "Về việc tuyên truyền pháp luật Quý IV/2026",
                "urgency": "thuong",
                "security_level": "thuong",
                "signer": "Nguyễn Văn Minh",
                "due_date": "2026-12-05",
                "assigned_to": "",
            },
        )
        self.assertEqual(forbid_post.status_code, 403)

        # Clerk registers a public ('thuong') dispatch and a secret ('mat') dispatch
        pub_res = self.client.post(
            "/api/van-ban/den",
            headers=self.clerk_headers,
            json={
                "doc_number": "1729/STP-PBGDPL",
                "issued_date": "2026-11-15",
                "received_date": "2026-11-16",
                "doc_type": "Công văn",
                "issuer": "Sở Tư pháp",
                "field_code": "TP",
                "title": "Về việc tuyên truyền pháp luật Quý IV/2026",
                "urgency": "khan",
                "security_level": "thuong",
                "signer": "Nguyễn Văn Minh",
                "due_date": "2026-12-05",
                "department_id": "ALL",
                "assigned_to": "",
            },
        )
        self.assertEqual(pub_res.status_code, 201, pub_res.text)
        pub_id = pub_res.json()["document"]["id"]

        sec_res = self.client.post(
            "/api/van-ban/den",
            headers=self.clerk_headers,
            json={
                "doc_number": "88/BC-CA",
                "issued_date": "2026-11-16",
                "received_date": "2026-11-16",
                "doc_type": "Báo cáo",
                "issuer": "Công an Thành phố",
                "field_code": "ANTT",
                "title": "Báo cáo chuyên đề an ninh cơ sở",
                "urgency": "hoa_toc",
                "security_level": "mat",
                "signer": "Đại tá Lê Quang",
                "due_date": "2026-11-25",
                "department_id": "VP",
                "assigned_to": "canbo.vp@ubnd.vn",
            },
        )
        self.assertEqual(sec_res.status_code, 201, sec_res.text)
        sec_id = sec_res.json()["document"]["id"]

        # Unassigned specialist sees public UBND dispatch, NOT secret 'mat' dispatch
        spec_list = self.client.get("/api/van-ban/den", headers=self.spec_headers)
        self.assertEqual(spec_list.status_code, 200)
        spec_ids = {d["id"] for d in spec_list.json()["documents"]}
        self.assertIn(pub_id, spec_ids)
        self.assertNotIn(sec_id, spec_ids)

        spec_sec_probe = self.client.get(
            f"/api/van-ban/den/{sec_id}", headers=self.spec_headers
        )
        self.assertEqual(spec_sec_probe.status_code, 403)

        # DU officer cannot see UBND dispatches in list or detail
        du_list = self.client.get("/api/van-ban/den", headers=self.du_headers)
        self.assertEqual(du_list.status_code, 200)
        du_ids = {d["id"] for d in du_list.json()["documents"]}
        self.assertNotIn(pub_id, du_ids)
        self.assertNotIn(sec_id, du_ids)

        du_probe = self.client.get(
            f"/api/van-ban/den/{pub_id}", headers=self.du_headers
        )
        self.assertEqual(du_probe.status_code, 403)

        # Outgoing dispatch creation, numbering, and secret ACL
        out_sec = self.client.post(
            "/api/van-ban/di",
            headers=self.clerk_headers,
            json={
                "doc_type": "Công văn",
                "title": "Báo cáo mật gửi UBND Thành phố",
                "recipient": "UBND TP.HCM",
                "urgency": "khan",
                "security_level": "mat",
                "signer": "Chủ tịch UBND",
                "content": "Nội dung mật",
            },
        )
        self.assertEqual(out_sec.status_code, 201, out_sec.text)
        out_id = out_sec.json()["document"]["id"]

        approval = self.client.post(
            f"/api/van-ban/di/{out_id}/leader-approve",
            headers=self.admin_headers,
            json={},
        )
        self.assertEqual(approval.status_code, 200, approval.text)

        issue_res = self.client.patch(
            f"/api/van-ban/di/{out_id}",
            headers=self.clerk_headers,
            json={"issue_number": "412/UBND-VP", "status": "hoan_thanh"},
        )
        self.assertEqual(issue_res.status_code, 200)
        self.assertEqual(issue_res.json()["document"]["issue_number"], "412/UBND-VP")

        spec_out_probe = self.client.get(
            f"/api/van-ban/di/{out_id}", headers=self.spec_headers
        )
        self.assertEqual(spec_out_probe.status_code, 403)

    def test_assigning_incoming_doc_creates_task_notification_and_syncs_five_tabs_with_hoi_dap_cards(
        self,
    ) -> None:
        due_soon = (date.today() + timedelta(days=3)).isoformat()
        today_str = date.today().isoformat()

        inc_res = self.client.post(
            "/api/van-ban/den",
            headers=self.clerk_headers,
            json={
                "doc_number": "901/UBND-VX",
                "issued_date": today_str,
                "received_date": today_str,
                "doc_type": "Công văn",
                "issuer": "UBND Thành phố",
                "field_code": "VHXH",
                "title": "Rà soát danh sách hộ cận nghèo cuối năm",
                "urgency": "khan",
                "security_level": "thuong",
                "signer": "Phó Chủ tịch",
                "due_date": due_soon,
                "department_id": "VHXH",
            },
        )
        self.assertEqual(inc_res.status_code, 201)
        doc_id = inc_res.json()["document"]["id"]

        def _card_map() -> dict[str, int]:
            r = self.client.get("/api/ai/live-task-cards", headers=self.spec_headers)
            self.assertEqual(r.status_code, 200)
            return {c["key"]: c["count"] for c in r.json()["cards"]}

        def _tab_counts() -> dict[str, int]:
            r = self.client.get("/api/van-ban/cong-viec", headers=self.spec_headers)
            self.assertEqual(r.status_code, 200)
            return r.json()["counts"]

        before_cards = _card_map()
        before_tabs = _tab_counts()

        assign_res = self.client.post(
            f"/api/van-ban/den/{doc_id}/assign",
            headers=self.clerk_headers,
            json={
                "assignee_email": "canbo.vhxh@ubnd.vn",
                "department_id": "VHXH",
                "due_date": due_soon,
                "priority": "cao",
                "urgency": "khan",
                "needs_reply_doc": True,
                "note": "Tham mưu công văn phúc đáp trước hạn.",
            },
        )
        self.assertEqual(assign_res.status_code, 201, assign_res.text)
        task_id = assign_res.json()["task"]["id"]
        self.assertEqual(assign_res.json()["document"]["status"], "da_phan_cong")

        # Notification created for canbo.vhxh@ubnd.vn
        notif_res = self.client.get("/api/me/notifications", headers=self.spec_headers)
        self.assertEqual(notif_res.status_code, 200)
        self.assertTrue(
            any("901/UBND-VX" in n["title"] or "901/UBND-VX" in n["body"] for n in notif_res.json()["notifications"])
        )

        # Stage 1: moi_giao -> increments moi_giao card AND can_lam tab
        c1 = _card_map()
        t1 = _tab_counts()
        self.assertEqual(c1["moi_giao"], before_cards["moi_giao"] + 1)
        self.assertEqual(t1["can_lam"], before_tabs["can_lam"] + 1)
        self.assertEqual(t1["can_lam"], c1["moi_giao"] + c1["dang_xu_ly"])
        self.assertEqual(t1["cho_duyet"], c1["cho_duyet"])

        # Exercise all 7 filter dimensions on /api/van-ban/cong-viec
        filtered = self.client.get(
            f"/api/van-ban/cong-viec?tab=can_lam&due_filter=7_ngay_toi&my_role=chu_tri&urgency=khan_tro_len&priority=cao&agency_id=UBND&from_date={today_str}&to_date={today_str}&needs_reply_doc=true",
            headers=self.spec_headers,
        )
        self.assertEqual(filtered.status_code, 200)
        f_ids = [t["id"] for t in filtered.json()["tasks"]]
        self.assertIn(task_id, f_ids)

        # Stage 2: dang_xu_ly
        p2 = self.client.patch(
            f"/api/van-ban/cong-viec/{task_id}",
            headers=self.spec_headers,
            json={"workflow_stage": "dang_xu_ly", "progress": 50},
        )
        self.assertEqual(p2.status_code, 200)
        c2 = _card_map()
        t2 = _tab_counts()
        self.assertEqual(c2["dang_xu_ly"], before_cards["dang_xu_ly"] + 1)
        self.assertEqual(t2["can_lam"], c2["moi_giao"] + c2["dang_xu_ly"])

        # Stage 3: cho_duyet -> increments cho_duyet on BOTH /ai/hoi-dap and /van-ban/cong-viec
        p3 = self.client.patch(
            f"/api/van-ban/cong-viec/{task_id}",
            headers=self.spec_headers,
            json={"workflow_stage": "cho_duyet", "progress": 90},
        )
        self.assertEqual(p3.status_code, 200)
        c3 = _card_map()
        t3 = _tab_counts()
        self.assertEqual(c3["cho_duyet"], before_cards["cho_duyet"] + 1)
        self.assertEqual(t3["cho_duyet"], c3["cho_duyet"])

        # Stage 4: da_xong -> moves to da_xong tab
        p4 = self.client.patch(
            f"/api/van-ban/cong-viec/{task_id}",
            headers=self.admin_headers,
            json={"workflow_stage": "da_xong", "progress": 100},
        )
        self.assertEqual(p4.status_code, 200)
        c4 = _card_map()
        t4 = _tab_counts()
        self.assertEqual(c4["cho_duyet"], before_cards["cho_duyet"])
        self.assertEqual(t4["da_xong"], before_tabs["da_xong"] + 1)

    def test_all_fifteen_nd30_slugs_create_valid_drafts_and_unknown_slug_returns_404(
        self,
    ) -> None:
        expected_slugs = [
            "cong-van",
            "quyet-dinh",
            "thong-bao",
            "to-trinh",
            "bao-cao",
            "giay-moi",
            "ke-hoach",
            "bien-ban",
            "chuong-trinh",
            "cong-dien",
            "huong-dan",
            "quy-che",
            "quy-dinh",
            "phuong-an",
            "giay-gioi-thieu",
        ]
        cat_res = self.client.get("/api/soan-thao/catalog", headers=self.spec_headers)
        self.assertEqual(cat_res.status_code, 200, cat_res.text)
        got_slugs = [item["slug"] for item in cat_res.json()["doc_types"]]
        self.assertEqual(got_slugs, expected_slugs)

        for slug in expected_slugs:
            cr = self.client.post(
                "/api/soan-thao/drafts",
                headers=self.spec_headers,
                json={
                    "doc_slug": slug,
                    "title": f"Triển khai chuyên đề {slug} Quý IV năm 2026",
                },
            )
            self.assertEqual(cr.status_code, 201, f"{slug}: {cr.text}")
            draft = cr.json()["draft"]
            self.assertIn("CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM", draft["content"])
            if slug == "bien-ban":
                self.assertIn("NGƯỜI CHỦ TRÌ", draft["content"])
            else:
                self.assertIn("Nơi nhận:", draft["content"])
            audit_map = {c["id"]: c["status"] for c in cr.json()["audit"]["criteria"]}
            self.assertNotEqual(
                audit_map["bo_cuc"],
                "khong_dat",
                f"bo_cuc failed for {slug}: {cr.json()['audit']}",
            )

        bad_res = self.client.post(
            "/api/soan-thao/drafts",
            headers=self.spec_headers,
            json={"doc_slug": "khong-ton-tai", "title": "Lỗi"},
        )
        self.assertEqual(bad_res.status_code, 404)

    def test_draft_copilot_docx_export_and_publish_to_outgoing_registry(self) -> None:
        cr = self.client.post(
            "/api/soan-thao/drafts",
            headers=self.spec_headers,
            json={
                "doc_slug": "quyet-dinh",
                "title": "Thành lập Tổ công tác kiểm tra an toàn thực phẩm dịp Tết",
            },
        )
        self.assertEqual(cr.status_code, 201)
        draft_id = cr.json()["draft"]["id"]

        cop_res = self.client.post(
            f"/api/soan-thao/drafts/{draft_id}/copilot",
            headers=self.spec_headers,
            json={
                "instruction": "Bổ sung nội dung giao Phòng Văn hóa - Xã hội chủ trì phối hợp Trạm Y tế kiểm tra định kỳ tại 12 khu phố.",
                "reference_file_text": "Kế hoạch 108/KH-UBND về an toàn thực phẩm cuối năm.",
            },
        )
        self.assertEqual(cop_res.status_code, 200, cop_res.text)
        updated_text = cop_res.json()["draft"]["content"]
        self.assertIn("CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM", updated_text)
        self.assertIn("Nơi nhận:", updated_text)
        self.assertEqual(len(cop_res.json()["audit"]["criteria"]), 5)
        audit_map = {c["id"]: c["status"] for c in cop_res.json()["audit"]["criteria"]}
        self.assertNotEqual(audit_map["bo_cuc"], "khong_dat")

        # Export .docx and verify via python-docx
        docx_res = self.client.get(
            f"/api/soan-thao/drafts/{draft_id}/export-docx",
            headers=self.spec_headers,
        )
        self.assertEqual(docx_res.status_code, 200)
        self.assertIn(
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            docx_res.headers.get("content-type", ""),
        )
        parsed_doc = docx.Document(io.BytesIO(docx_res.content))
        all_docx_text = "\n".join(
            [p.text for p in parsed_doc.paragraphs]
            + [
                cell.text
                for tbl in parsed_doc.tables
                for row in tbl.rows
                for cell in row.cells
            ]
        )
        self.assertIn("CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM", all_docx_text)

        # Publish to outgoing registry ("Lưu vào văn bản đi")
        pub_res = self.client.post(
            f"/api/soan-thao/drafts/{draft_id}/publish-outgoing",
            headers=self.spec_headers,
        )
        self.assertEqual(pub_res.status_code, 200, pub_res.text)
        outgoing_id = pub_res.json()["outgoing_document"]["id"]
        self.assertEqual(pub_res.json()["draft"]["outgoing_doc_id"], outgoing_id)

        di_list = self.client.get("/api/van-ban/di", headers=self.spec_headers)
        self.assertEqual(di_list.status_code, 200)
        self.assertIn(outgoing_id, {d["id"] for d in di_list.json()["documents"]})


if __name__ == "__main__":
    unittest.main()
