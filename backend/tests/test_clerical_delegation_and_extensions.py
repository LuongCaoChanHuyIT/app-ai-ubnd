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
