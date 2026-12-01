from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from backend.db import get_conn, hash_password, init_db, utc_now_iso
from backend.main import app


class TestDelegationExtensionsAndRedo(unittest.TestCase):
    def setUp(self) -> None:
        self._prev_db = os.environ.get("UBND_DB_PATH")
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "clerical_delegation.db"
        os.environ["UBND_DB_PATH"] = str(self.db_path)
        os.environ.pop("UBND_REQUIRE_AUTH_TOKEN", None)
        init_db(self.db_path, commune_name="Phường Chợ Quán")
        self.client = TestClient(app)

        now = utc_now_iso()
        pwd = hash_password("Ubnd@2026")
        with get_conn(self.db_path) as conn:
            conn.execute(
                "UPDATE departments SET field_codes_json = '[\"DD\", \"MT\"]' WHERE id = 'NNMT'"
            )
            conn.execute(
                "UPDATE departments SET field_codes_json = '[\"HC\", \"TP\"]' WHERE id = 'VP'"
            )
            personas = [
                ("leader.ubnd@ubnd.vn", "Lê Chủ Tịch", "Chủ tịch UBND", "officer", "agency_leader", "UBND", "VP", 1, 1, 1, 1),
                ("head.nnmt@ubnd.vn", "Trần Trưởng Phòng NNMT", "Trưởng phòng NNMT", "officer", "dept_head", "UBND", "NNMT", 1, 1, 1, 1),
                ("spec.nnmt.a@ubnd.vn", "Nguyễn Chuyên Viên A", "Chuyên viên Địa chính", "officer", "specialist", "UBND", "NNMT", 0, 0, 0, 1),
                ("spec.nnmt.b@ubnd.vn", "Phạm Chuyên Viên B", "Chuyên viên Môi trường", "officer", "specialist", "UBND", "NNMT", 0, 0, 0, 1),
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
            # Give spec.nnmt.a 3 open tasks so spec.nnmt.b (0 open tasks) ranks #1 for field DD
            for idx in range(3):
                conn.execute(
                    """
                    INSERT INTO tasks(
                        title, description, department_id, agency_id, assignee, due_date, priority,
                        status, workflow_stage, progress, created_at, updated_at
                    ) VALUES (?, '', 'NNMT', 'UBND', 'spec.nnmt.a@ubnd.vn', '2026-12-20', 'trung_binh',
                              'dang_thuc_hien', 'dang_xu_ly', 20, ?, ?)
                    """,
                    (f"Hồ sơ địa chính đang xử lý #{idx + 1}", now, now),
                )
            cur_doc = conn.execute(
                """
                INSERT INTO incoming_documents(
                    arrival_number, doc_number, issued_date, received_date, doc_type, issuer,
                    field_code, title, urgency, security_level, due_date, status,
                    agency_id, department_id, assigned_to, created_by, created_at, updated_at
                ) VALUES (501, '125/STNMT-ĐĐ', '2026-11-28', '2026-11-29', 'Công văn', 'Sở TN&MT',
                          'DD', 'Rà soát ranh giới thửa đất Khu phố 4', 'khan', 'thuong', '2026-12-05',
                          'da_phan_cong', 'UBND', 'NNMT', 'head.nnmt@ubnd.vn', 'leader.ubnd@ubnd.vn', ?, ?)
                """,
                (now, now),
            )
            self.doc_id = int(cur_doc.lastrowid)
            cur_task = conn.execute(
                """
                INSERT INTO tasks(
                    title, description, department_id, agency_id, assignee, due_date, priority,
                    status, workflow_stage, progress, incoming_doc_id, ref_doc_number, created_at, updated_at
                ) VALUES (?, ?, 'NNMT', 'UBND', 'head.nnmt@ubnd.vn', '2026-12-05', 'cao',
                          'cho_xu_ly', 'moi_giao', 0, ?, '125/STNMT-ĐĐ', ?, ?)
                """,
                (
                    "Tham mưu rà soát ranh giới thửa đất Khu phố 4",
                    "Kiểm tra hồ sơ địa chính và báo cáo UBND phường.",
                    self.doc_id,
                    now,
                    now,
                ),
            )
            self.task_id = int(cur_task.lastrowid)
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

    def test_delegate_suggestions_ranks_field_match_and_lowest_workload_first(self) -> None:
        head_hdr = self._auth_headers("head.nnmt@ubnd.vn")
        res = self.client.get(
            f"/api/van-ban/den/{self.doc_id}/delegate-suggestions",
            headers=head_hdr,
        )
        self.assertEqual(res.status_code, 200, msg=res.text)
        body = res.json()
        self.assertEqual(body["due_date"], "2026-12-05")
        self.assertLessEqual(body["suggested_internal_due_date"], "2026-12-05")
        cands = body["candidates"]
        self.assertGreaterEqual(len(cands), 2)
        self.assertEqual(cands[0]["email"], "spec.nnmt.b@ubnd.vn")
        self.assertTrue(cands[0]["matches_field"])
        self.assertEqual(cands[0]["open_task_count"], 0)
        idx_a = next(i for i, c in enumerate(cands) if c["email"] == "spec.nnmt.a@ubnd.vn")
        self.assertGreater(idx_a, 0)
        self.assertEqual(cands[idx_a]["open_task_count"], 3)

    def test_delegate_enforces_internal_due_date_guard_and_role_permissions(self) -> None:
        head_hdr = self._auth_headers("head.nnmt@ubnd.vn")
        spec_hdr = self._auth_headers("spec.nnmt.b@ubnd.vn")

        # Specialist cannot delegate
        forb = self.client.post(
            f"/api/van-ban/cong-viec/{self.task_id}/delegate",
            headers=spec_hdr,
            json={"lead_email": "spec.nnmt.a@ubnd.vn", "internal_due_date": "2026-12-04"},
        )
        self.assertEqual(forb.status_code, 403)

        # Internal due date later than task due_date -> 400
        bad = self.client.post(
            f"/api/van-ban/cong-viec/{self.task_id}/delegate",
            headers=head_hdr,
            json={
                "lead_email": "spec.nnmt.b@ubnd.vn",
                "coordinator_emails": ["spec.nnmt.a@ubnd.vn"],
                "internal_due_date": "2026-12-08",
                "note": "Ưu tiên kiểm tra thực địa",
            },
        )
        self.assertEqual(bad.status_code, 400)
        self.assertIn("Hạn nội bộ không được muộn hơn hạn được giao.", bad.json()["detail"])

        # Valid internal due date -> 200
        ok = self.client.post(
            f"/api/van-ban/cong-viec/{self.task_id}/delegate",
            headers=head_hdr,
            json={
                "lead_email": "spec.nnmt.b@ubnd.vn",
                "coordinator_emails": ["spec.nnmt.a@ubnd.vn"],
                "internal_due_date": "2026-12-03",
                "note": "Ưu tiên kiểm tra thực địa trước 15h",
            },
        )
        self.assertEqual(ok.status_code, 200, msg=ok.text)
        task = ok.json()["task"]
        self.assertEqual(task["assignee"], "spec.nnmt.b@ubnd.vn")
        self.assertEqual(task["coordinators"], ["spec.nnmt.a@ubnd.vn"])
        self.assertEqual(task["internal_due_date"], "2026-12-03")
        self.assertEqual(task["delegated_by"], "head.nnmt@ubnd.vn")

    def test_extension_reject_preserves_due_date_and_approve_updates_due_date(self) -> None:
        head_hdr = self._auth_headers("head.nnmt@ubnd.vn")
        leader_hdr = self._auth_headers("leader.ubnd@ubnd.vn")
        spec_hdr = self._auth_headers("spec.nnmt.b@ubnd.vn")

        # Delegate task to spec.nnmt.b first
        self.client.post(
            f"/api/van-ban/cong-viec/{self.task_id}/delegate",
            headers=head_hdr,
            json={"lead_email": "spec.nnmt.b@ubnd.vn", "internal_due_date": "2026-12-04"},
        )

        # Request 1 -> rejected -> due_date unchanged
        ext1_res = self.client.post(
            f"/api/van-ban/cong-viec/{self.task_id}/extensions",
            headers=spec_hdr,
            json={"new_due_date": "2026-12-12", "reason": "Chờ hộ dân cung cấp bản đồ hiện trạng"},
        )
        self.assertEqual(ext1_res.status_code, 201, msg=ext1_res.text)
        ext1 = ext1_res.json()["extension"]
        self.assertEqual(ext1["status"], "cho_duyet")
        self.assertEqual(ext1["old_due_date"], "2026-12-05")

        # Pending extension is embedded in list_tasks_v2 response
        list_res = self.client.get("/api/van-ban/cong-viec?tab=tat_ca", headers=leader_hdr)
        self.assertEqual(list_res.status_code, 200)
        task_row = next(t for t in list_res.json()["tasks"] if t["id"] == self.task_id)
        self.assertEqual(len(task_row["pending_extensions"]), 1)

        rej = self.client.patch(
            f"/api/van-ban/cong-viec/{self.task_id}/extensions/{ext1['id']}",
            headers=leader_hdr,
            json={"approved": False, "review_note": "Cần báo cáo sơ bộ đúng hạn trước"},
        )
        self.assertEqual(rej.status_code, 200, msg=rej.text)
        self.assertEqual(rej.json()["extension"]["status"], "tu_choi")
        self.assertEqual(rej.json()["task"]["due_date"], "2026-12-05")

        # Request 2 -> approved -> due_date updated to 2026-12-12
        ext2_id = self.client.post(
            f"/api/van-ban/cong-viec/{self.task_id}/extensions",
            headers=spec_hdr,
            json={"new_due_date": "2026-12-12", "reason": "Đo đạc thực địa bổ sung theo biên bản"},
        ).json()["extension"]["id"]
        app_res = self.client.patch(
            f"/api/van-ban/cong-viec/{self.task_id}/extensions/{ext2_id}",
            headers=leader_hdr,
            json={"approved": True, "review_note": "Đồng ý gia hạn 07 ngày"},
        )
        self.assertEqual(app_res.status_code, 200, msg=app_res.text)
        self.assertEqual(app_res.json()["extension"]["status"], "da_duyet")
        self.assertEqual(app_res.json()["task"]["due_date"], "2026-12-12")

    def test_redo_increments_reopen_count_and_return_sets_tra_lai_stage(self) -> None:
        head_hdr = self._auth_headers("head.nnmt@ubnd.vn")
        leader_hdr = self._auth_headers("leader.ubnd@ubnd.vn")
        spec_hdr = self._auth_headers("spec.nnmt.b@ubnd.vn")

        self.client.post(
            f"/api/van-ban/cong-viec/{self.task_id}/delegate",
            headers=head_hdr,
            json={"lead_email": "spec.nnmt.b@ubnd.vn", "internal_due_date": "2026-12-04"},
        )

        # Specialist submits result (cho_duyet)
        sub = self.client.patch(
            f"/api/van-ban/cong-viec/{self.task_id}",
            headers=spec_hdr,
            json={"workflow_stage": "cho_duyet", "progress": 95},
        )
        self.assertEqual(sub.status_code, 200)

        # Leader requests redo
        redo = self.client.post(
            f"/api/van-ban/cong-viec/{self.task_id}/redo",
            headers=leader_hdr,
            json={"points_to_fix": "Bổ sung số tờ bản đồ và chữ ký xác nhận của Khu phố 4"},
        )
        self.assertEqual(redo.status_code, 200, msg=redo.text)
        t_redo = redo.json()["task"]
        self.assertEqual(t_redo["reopen_count"], 1)
        self.assertEqual(t_redo["workflow_stage"], "dang_xu_ly")
        self.assertIn("số tờ bản đồ", t_redo["redo_note"])

        # Specialist returns task
        ret = self.client.post(
            f"/api/van-ban/cong-viec/{self.task_id}/return",
            headers=spec_hdr,
            json={"reason": "Hồ sơ thuộc phạm vi phòng Kinh tế, đề nghị chuyển giao đúng thẩm quyền"},
        )
        self.assertEqual(ret.status_code, 200, msg=ret.text)
        t_ret = ret.json()["task"]
        self.assertEqual(t_ret["workflow_stage"], "tra_lai")
        self.assertIn("phòng Kinh tế", t_ret["return_reason"])


class TestOutgoingWorkflowCommentsAndHistory(unittest.TestCase):
    def setUp(self) -> None:
        self._prev_db = os.environ.get("UBND_DB_PATH")
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "clerical_outgoing_comments.db"
        os.environ["UBND_DB_PATH"] = str(self.db_path)
        os.environ.pop("UBND_REQUIRE_AUTH_TOKEN", None)
        init_db(self.db_path, commune_name="Phường Chợ Quán")
        self.client = TestClient(app)

        now = utc_now_iso()
        pwd = hash_password("Ubnd@2026")
        with get_conn(self.db_path) as conn:
            personas = [
                ("leader.ubnd@ubnd.vn", "Lê Chủ Tịch", "Chủ tịch UBND", "officer", "agency_leader", "UBND", "VP", 1, 1, 1, 1),
                ("clerk.vp@ubnd.vn", "Võ Văn Thư", "Văn thư lưu trữ", "officer", "clerk", "UBND", "VP", 1, 1, 0, 1),
                ("spec.a@ubnd.vn", "Nguyễn Chuyên Viên A", "Chuyên viên", "officer", "specialist", "UBND", "VP", 0, 0, 0, 1),
                ("spec.b@ubnd.vn", "Phạm Chuyên Viên B", "Chuyên viên", "officer", "specialist", "UBND", "VP", 0, 0, 0, 1),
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
            cur_inc = conn.execute(
                """
                INSERT INTO incoming_documents(
                    arrival_number, doc_number, issued_date, received_date, doc_type, issuer,
                    field_code, title, urgency, security_level, due_date, status,
                    agency_id, department_id, assigned_to, created_by, created_at, updated_at
                ) VALUES (601, '99/UBND-TP', '2026-11-28', '2026-11-29', 'Công văn', 'UBND Thành phố',
                          'HC', 'Triển khai kế hoạch cải cách hành chính quý IV', 'thuong', 'thuong', '2026-12-10',
                          'da_phan_cong', 'UBND', 'VP', 'spec.a@ubnd.vn', 'clerk.vp@ubnd.vn', ?, ?)
                """,
                (now, now),
            )
            self.inc_id = int(cur_inc.lastrowid)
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
        self.assertEqual(res.status_code, 200)
        tok = res.json()["token"]
        return {
            "Authorization": f"Bearer {tok}",
            "X-Actor-Email": email,
            "X-Tenant-Slug": "default",
        }

    def test_outgoing_ai_summary_extracts_bases_score_and_enforces_mat_403(self) -> None:
        leader_hdr = self._auth_headers("leader.ubnd@ubnd.vn")
        clerk_hdr = self._auth_headers("clerk.vp@ubnd.vn")
        spec_b_hdr = self._auth_headers("spec.b@ubnd.vn")

        draft_content = (
            "ỦY BAN NHÂN DÂN PHƯỜNG CHỢ QUÁN        CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\n"
            "                                       Độc lập - Tự do - Hạnh phúc\n"
            "Số: .../UBND-VP                        Phường Chợ Quán, ngày 30 tháng 11 năm 2026\n\n"
            "V/v tăng cường công tác vệ sinh môi trường đô thị\n\n"
            "Căn cứ Luật Tổ chức chính quyền địa phương số 65/2025/QH15;\n"
            "Căn cứ Luật Bảo vệ môi trường số 72/2020/QH14;\n"
            "1. Đề nghị các khu phố tổ chức ra quân tổng vệ sinh trước ngày 05/12/2026.\n"
            "2. Giao bộ phận NNMT kiểm tra, tổng hợp báo cáo UBND phường.\n\n"
            "Nơi nhận:                              TM. ỦY BAN NHÂN DÂN\n"
            "- Các khu phố;                         CHỦ TỊCH\n"
            "- Lưu: VT.\n"
        )
        res_out = self.client.post(
            "/api/van-ban/di",
            headers=clerk_hdr,
            json={
                "doc_type": "Công văn",
                "title": "V/v tăng cường công tác vệ sinh môi trường đô thị",
                "recipient": "Các khu phố, Phòng NNMT",
                "status": "cho_ky",
                "content": draft_content,
                "department_id": "VP",
            },
        )
        self.assertEqual(res_out.status_code, 201, msg=res_out.text)
        out_id = res_out.json()["document"]["id"]

        sum_res = self.client.get(f"/api/van-ban/di/{out_id}/ai-summary", headers=leader_hdr)
        self.assertEqual(sum_res.status_code, 200, msg=sum_res.text)
        summary = sum_res.json()
        self.assertEqual(summary["doc_id"], out_id)
        self.assertGreaterEqual(len(summary["legal_bases"]), 2)
        self.assertGreaterEqual(len(summary["key_points"]), 1)
        self.assertIn("Các khu phố", summary["recipient_scope"])
        self.assertIsInstance(summary["audit_score"], int)

        # MẬT outgoing doc created by leader -> unrelated spec.b gets 403
        mat_out = self.client.post(
            "/api/van-ban/di",
            headers=leader_hdr,
            json={
                "doc_type": "Báo cáo",
                "title": "Báo cáo mật phương án an ninh trật tự",
                "recipient": "Công an Thành phố",
                "security_level": "mat",
                "status": "cho_ky",
                "content": "Nội dung báo cáo mật an ninh trật tự.",
                "department_id": "VP",
            },
        ).json()["document"]["id"]
        forb = self.client.get(f"/api/van-ban/di/{mat_out}/ai-summary", headers=spec_b_hdr)
        self.assertEqual(forb.status_code, 403)

    def test_outgoing_return_approve_archive_recall_and_full_history_timeline(self) -> None:
        leader_hdr = self._auth_headers("leader.ubnd@ubnd.vn")
        clerk_hdr = self._auth_headers("clerk.vp@ubnd.vn")

        out_id = self.client.post(
            "/api/van-ban/di",
            headers=clerk_hdr,
            json={
                "doc_type": "Công văn",
                "title": "V/v báo cáo cải cách hành chính quý IV",
                "recipient": "UBND Thành phố",
                "status": "cho_ky",
                "content": "Dự thảo lần 1 báo cáo cải cách hành chính.",
                "department_id": "VP",
            },
        ).json()["document"]["id"]

        # 1. Leader returns draft
        ret = self.client.post(
            f"/api/van-ban/di/{out_id}/return",
            headers=leader_hdr,
            json={"reason": "Bổ sung số liệu tỷ lệ giải quyết hồ sơ trực tuyến"},
        )
        self.assertEqual(ret.status_code, 200, msg=ret.text)
        self.assertEqual(ret.json()["document"]["status"], "tra_lai")
        self.assertIn("trực tuyến", ret.json()["document"]["return_reason"])

        # 2. Leader approves draft -> cho_phat_hanh
        app_res = self.client.post(
            f"/api/van-ban/di/{out_id}/leader-approve",
            headers=leader_hdr,
            json={"note": "Thống nhất nội dung, chuyển văn thư cấp số phát hành"},
        )
        self.assertEqual(app_res.status_code, 200, msg=app_res.text)
        self.assertEqual(app_res.json()["document"]["status"], "cho_phat_hanh")

        # 3. Clerk archives
        arch = self.client.post(f"/api/van-ban/di/{out_id}/archive", headers=clerk_hdr)
        self.assertEqual(arch.status_code, 200, msg=arch.text)
        self.assertEqual(arch.json()["document"]["status"], "luu_tru")

        # 4. Leader recalls
        rec = self.client.post(
            f"/api/van-ban/di/{out_id}/recall",
            headers=leader_hdr,
            json={"reason": "Đính chính phụ lục số liệu trước khi gửi lại"},
        )
        self.assertEqual(rec.status_code, 200, msg=rec.text)
        self.assertEqual(rec.json()["document"]["status"], "thu_hoi")
        self.assertIn("phụ lục", rec.json()["document"]["recall_reason"])

        # 5. History timeline captures all transitions in chronological order
        hist = self.client.get(f"/api/van-ban/di/{out_id}/history", headers=leader_hdr)
        self.assertEqual(hist.status_code, 200, msg=hist.text)
        actions = [h["action"] for h in hist.json()["history"]]
        for expected in ("CREATE", "RETURN_DRAFT", "LEADER_APPROVE", "ARCHIVE", "RECALL"):
            self.assertIn(expected, actions)

    def test_document_comments_enforce_author_only_edit_and_delete(self) -> None:
        spec_a_hdr = self._auth_headers("spec.a@ubnd.vn")
        spec_b_hdr = self._auth_headers("spec.b@ubnd.vn")

        c_res = self.client.post(
            f"/api/van-ban/den/{self.inc_id}/comments",
            headers=spec_a_hdr,
            json={"body": "Đã liên hệ Khu phố 1 để lấy số liệu bổ sung."},
        )
        self.assertEqual(c_res.status_code, 201, msg=c_res.text)
        cid = c_res.json()["comment"]["id"]

        # Officer B cannot edit or delete Officer A's comment
        self.assertEqual(
            self.client.patch(
                f"/api/van-ban/den/{self.inc_id}/comments/{cid}",
                headers=spec_b_hdr,
                json={"body": "Sửa hộ trái phép"},
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.delete(
                f"/api/van-ban/den/{self.inc_id}/comments/{cid}",
                headers=spec_b_hdr,
            ).status_code,
            403,
        )

        # Officer A edits and deletes cleanly
        edit_res = self.client.patch(
            f"/api/van-ban/den/{self.inc_id}/comments/{cid}",
            headers=spec_a_hdr,
            json={"body": "Đã nhận đủ số liệu từ Khu phố 1 và Khu phố 2."},
        )
        self.assertEqual(edit_res.status_code, 200, msg=edit_res.text)
        self.assertIn("Khu phố 2", edit_res.json()["comment"]["body"])

        list_res = self.client.get(f"/api/van-ban/den/{self.inc_id}/comments", headers=spec_b_hdr)
        self.assertEqual(list_res.status_code, 200)
        self.assertEqual(len(list_res.json()["comments"]), 1)

        del_res = self.client.delete(
            f"/api/van-ban/den/{self.inc_id}/comments/{cid}",
            headers=spec_a_hdr,
        )
        self.assertEqual(del_res.status_code, 200)
        after_del = self.client.get(f"/api/van-ban/den/{self.inc_id}/comments", headers=spec_a_hdr).json()
        self.assertEqual(len(after_del["comments"]), 0)


class TestNd124ComplaintTemplatesAndSseBell(unittest.TestCase):
    def setUp(self) -> None:
        self._prev_db = os.environ.get("UBND_DB_PATH")
        self._prev_req_auth = os.environ.get("UBND_REQUIRE_AUTH_TOKEN")
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "nd124_sse.db"
        os.environ["UBND_DB_PATH"] = str(self.db_path)
        os.environ.pop("UBND_REQUIRE_AUTH_TOKEN", None)
        init_db(self.db_path, commune_name="Phường Chợ Quán")
        self.client = TestClient(app)

    def tearDown(self) -> None:
        if self._prev_db is None:
            os.environ.pop("UBND_DB_PATH", None)
        else:
            os.environ["UBND_DB_PATH"] = self._prev_db
        if self._prev_req_auth is None:
            os.environ.pop("UBND_REQUIRE_AUTH_TOKEN", None)
        else:
            os.environ["UBND_REQUIRE_AUTH_TOKEN"] = self._prev_req_auth
        self._tmp.cleanup()

    def _auth_headers(self, email: str) -> dict[str, str]:
        res = self.client.post(
            "/api/auth/login",
            json={"email": email, "password": "Ubnd@2026", "tenant_slug": "default"},
        )
        self.assertEqual(res.status_code, 200)
        tok = res.json()["token"]
        return {
            "Authorization": f"Bearer {tok}",
            "X-Actor-Email": email,
            "X-Tenant-Slug": "default",
        }

    def test_all_seven_nd124_complaint_templates_score_at_least_90_and_export_docx(self) -> None:
        hdr = self._auth_headers("canbo.vp@ubnd.vn")
        kn_slugs = [
            "kn-tb-thu-ly",
            "kn-tb-khong-thu-ly",
            "kn-qd-xac-minh",
            "kn-bb-lam-viec",
            "kn-bc-xac-minh",
            "kn-bb-doi-thoai",
            "kn-qd-giai-quyet-lan-dau",
        ]
        cat = self.client.get("/api/soan-thao/catalog", headers=hdr).json()
        all_slugs = {item["slug"] for item in cat.get("all_templates", [])}
        for slug in kn_slugs:
            self.assertIn(slug, all_slugs, f"Missing {slug} in all_templates")
            res = self.client.post(
                "/api/soan-thao/drafts",
                headers=hdr,
                json={
                    "doc_slug": slug,
                    "title": f"Giải quyết đơn khiếu nại của ông Nguyễn Văn Minh ({slug})",
                    "key_points": "Khiếu nại quyết định hành chính về quản lý đất đai tại Khu phố 3.",
                },
            )
            self.assertEqual(res.status_code, 201, f"{slug}: {res.text}")
            body = res.json()
            draft = body["draft"]
            audit = body["audit"]
            self.assertGreaterEqual(audit["score"], 90, f"{slug} audit failed: {audit}")
            self.assertIn("124/2020/NĐ-CP", draft["content"])
            if slug in {"kn-bb-lam-viec", "kn-bb-doi-thoai"}:
                self.assertIn("NGƯỜI CHỦ TRÌ", draft["content"])
                self.assertIn("THƯ KÝ", draft["content"])
            if slug == "kn-qd-giai-quyet-lan-dau":
                self.assertIn("Điều 1.", draft["content"])
                self.assertIn("Điều 2.", draft["content"])
                self.assertIn("Điều 3.", draft["content"])
                self.assertIn("khiếu nại lần hai", draft["content"].lower())
                self.assertIn("khởi kiện vụ án hành chính", draft["content"].lower())

            docx_res = self.client.get(
                f"/api/soan-thao/drafts/{draft['id']}/export-docx",
                headers=hdr,
            )
            self.assertEqual(docx_res.status_code, 200)
            self.assertEqual(docx_res.content[:2], b"PK")

    def test_notifications_sse_stream_emits_ready_frame_and_requires_auth(self) -> None:
        hdr = self._auth_headers("canbo.vp@ubnd.vn")
        with get_conn(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO notifications(recipient_email, agency_id, title, body, link_href, category, is_read, created_at)
                VALUES ('canbo.vp@ubnd.vn', 'UBND', 'Thông báo SSE mới', 'Kiểm tra luồng realtime', '/van-ban/cong-viec', 'cong_viec', 0, ?)
                """,
                (utc_now_iso(),),
            )
            conn.commit()

        with self.client.stream("GET", "/api/me/notifications/stream?once=true", headers=hdr) as resp:
            self.assertEqual(resp.status_code, 200)
            self.assertIn("text/event-stream", resp.headers.get("content-type", ""))
            raw = "".join(resp.iter_text())
        self.assertIn("event: ready", raw)
        self.assertIn("unread_count", raw)

        os.environ["UBND_REQUIRE_AUTH_TOKEN"] = "1"
        unauth = TestClient(app).get("/api/me/notifications/stream?once=true")
        self.assertEqual(unauth.status_code, 401)


class TestClericalReviewHardening(unittest.TestCase):
    def setUp(self) -> None:
        self._prev_db = os.environ.get("UBND_DB_PATH")
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "clerical_review_hardening.db"
        os.environ["UBND_DB_PATH"] = str(self.db_path)
        os.environ.pop("UBND_REQUIRE_AUTH_TOKEN", None)
        init_db(self.db_path, commune_name="Phường Chợ Quán")
        self.client = TestClient(app)
        now = utc_now_iso()
        pwd = hash_password("Ubnd@2026")
        with get_conn(self.db_path) as conn:
            personas = [
                ("leader.ubnd@ubnd.vn", "Lê Chủ Tịch", "Chủ tịch UBND", "officer", "agency_leader", "UBND", "VP", 1, 1, 1, 1),
                ("head.kt@ubnd.vn", "Ngô Trưởng Phòng KT", "Trưởng phòng KT", "officer", "dept_head", "UBND", "KT", 1, 1, 1, 1),
                ("head.nnmt@ubnd.vn", "Trần Trưởng Phòng NNMT", "Trưởng phòng NNMT", "officer", "dept_head", "UBND", "NNMT", 1, 1, 1, 1),
                ("spec.nnmt@ubnd.vn", "Nguyễn Địa Chính", "Chuyên viên NNMT", "officer", "specialist", "UBND", "NNMT", 0, 0, 0, 1),
                ("spec.kt@ubnd.vn", "Phạm Kinh Tế", "Chuyên viên KT", "officer", "specialist", "UBND", "KT", 0, 0, 0, 1),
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
            cur_t = conn.execute(
                """
                INSERT INTO tasks(
                    title, description, department_id, agency_id, assignee, due_date, priority,
                    status, workflow_stage, progress, created_at, updated_at
                ) VALUES ('Xác minh đất đai NNMT', 'Chi tiết', 'NNMT', 'UBND',
                          'Nguyễn Địa Chính (spec.nnmt@ubnd.vn)', '2026-12-10', 'cao',
                          'dang_thuc_hien', 'cho_duyet', 90, ?, ?)
                """,
                (now, now),
            )
            self.nnmt_task_id = int(cur_t.lastrowid)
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
        self.assertEqual(res.status_code, 200)
        tok = res.json()["token"]
        return {
            "Authorization": f"Bearer {tok}",
            "X-Actor-Email": email,
            "X-Tenant-Slug": "default",
        }

    def test_cross_dept_task_idor_blocked_extension_redecide_409_and_redo_notifies_formatted_assignee(self) -> None:
        head_kt = self._auth_headers("head.kt@ubnd.vn")
        head_nnmt = self._auth_headers("head.nnmt@ubnd.vn")
        spec_kt = self._auth_headers("spec.kt@ubnd.vn")
        spec_nnmt = self._auth_headers("spec.nnmt@ubnd.vn")
        leader = self._auth_headers("leader.ubnd@ubnd.vn")

        # 1. Cross-department dept_head cannot delegate or redo NNMT task -> 403
        self.assertEqual(
            self.client.post(
                f"/api/van-ban/cong-viec/{self.nnmt_task_id}/delegate",
                headers=head_kt,
                json={"lead_email": "spec.kt@ubnd.vn", "internal_due_date": "2026-12-08"},
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                f"/api/van-ban/cong-viec/{self.nnmt_task_id}/redo",
                headers=head_kt,
                json={"points_to_fix": "Sửa chéo phòng"},
            ).status_code,
            403,
        )

        # 2. Unrelated specialist cannot return or request extension on another officer's task -> 403
        self.assertEqual(
            self.client.post(
                f"/api/van-ban/cong-viec/{self.nnmt_task_id}/return",
                headers=spec_kt,
                json={"reason": "Phá hoại trái phép"},
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                f"/api/van-ban/cong-viec/{self.nnmt_task_id}/extensions",
                headers=spec_kt,
                json={"new_due_date": "2026-12-20", "reason": "Spam gia hạn chéo phòng"},
            ).status_code,
            403,
        )

        # 3. Assigned specialist requests extension; rejecting once locks it (re-approving -> 409)
        ext_res = self.client.post(
            f"/api/van-ban/cong-viec/{self.nnmt_task_id}/extensions",
            headers=spec_nnmt,
            json={"new_due_date": "2026-12-18", "reason": "Chờ đo đạc"},
        )
        self.assertEqual(ext_res.status_code, 201, msg=ext_res.text)
        ext_id = ext_res.json()["extension"]["id"]
        self.assertEqual(
            self.client.patch(
                f"/api/van-ban/cong-viec/{self.nnmt_task_id}/extensions/{ext_id}",
                headers=head_kt,
                json={"approved": True},
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.patch(
                f"/api/van-ban/cong-viec/{self.nnmt_task_id}/extensions/{ext_id}",
                headers=head_nnmt,
                json={"approved": False, "review_note": "Từ chối"},
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.patch(
                f"/api/van-ban/cong-viec/{self.nnmt_task_id}/extensions/{ext_id}",
                headers=leader,
                json={"approved": True, "review_note": "Duyệt lại trái quy trình"},
            ).status_code,
            409,
        )

        # 4. Redo extracts email from "Full Name (email)" and delivers notification
        redo_res = self.client.post(
            f"/api/van-ban/cong-viec/{self.nnmt_task_id}/redo",
            headers=head_nnmt,
            json={"points_to_fix": "Bổ sung tọa độ VN2000"},
        )
        self.assertEqual(redo_res.status_code, 200, msg=redo_res.text)
        notif_res = self.client.get("/api/me/notifications", headers=spec_nnmt).json()
        self.assertTrue(any("Yêu cầu làm lại" in n["title"] for n in notif_res["notifications"]))

    def test_outgoing_state_guard_and_nd124_copilot_preserves_statutory_citations(self) -> None:
        leader = self._auth_headers("leader.ubnd@ubnd.vn")
        head_kt = self._auth_headers("head.kt@ubnd.vn")

        # Outgoing doc in VP -> KT dept_head cannot return it; recalled doc cannot be leader-approved (409)
        out_id = self.client.post(
            "/api/van-ban/di",
            headers=leader,
            json={
                "doc_type": "Công văn",
                "title": "V/v tổng hợp báo cáo văn phòng",
                "status": "cho_ky",
                "content": "Nội dung báo cáo VP",
                "department_id": "VP",
            },
        ).json()["document"]["id"]
        self.assertEqual(
            self.client.post(
                f"/api/van-ban/di/{out_id}/return",
                headers=head_kt,
                json={"reason": "Trả lại chéo phòng"},
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                f"/api/van-ban/di/{out_id}/recall",
                headers=leader,
                json={"reason": "Thu hồi để điều chỉnh"},
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.post(
                f"/api/van-ban/di/{out_id}/leader-approve",
                headers=leader,
                json={"note": "Duyệt văn bản đã thu hồi"},
            ).status_code,
            409,
        )

        # ND124 copilot preserves statutory complaint resolution structure & citations
        cr = self.client.post(
            "/api/soan-thao/drafts",
            headers=leader,
            json={
                "doc_slug": "kn-qd-giai-quyet-lan-dau",
                "title": "Giải quyết khiếu nại ông Trần Văn Bình",
            },
        )
        self.assertEqual(cr.status_code, 201)
        did = cr.json()["draft"]["id"]
        cop = self.client.post(
            f"/api/soan-thao/drafts/{did}/copilot",
            headers=leader,
            json={"instruction": "Bổ sung nội dung đối chiếu bản đồ địa chính năm 2004."},
        )
        self.assertEqual(cop.status_code, 200, msg=cop.text)
        cop_body = cop.json()
        self.assertIn("124/2020/NĐ-CP", cop_body["draft"]["content"])
        self.assertIn("khiếu nại lần hai", cop_body["draft"]["content"].lower())
        self.assertGreaterEqual(cop_body["audit"]["score"], 90)


