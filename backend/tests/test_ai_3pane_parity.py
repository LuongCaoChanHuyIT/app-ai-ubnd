from __future__ import annotations

import os
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from backend.db import get_conn, hash_password, init_db, utc_now_iso
from backend.main import app
from backend.services.tool_trace import (
    ROLE_DEFAULT_CARD_KEYS,
    WORK_CARD_CATALOG,
    compute_actor_work_card_buckets,
    resolve_work_card_role_profile,
    select_dynamic_work_cards,
)


class TestDynamicWorkCards(unittest.TestCase):
    def setUp(self) -> None:
        self._prev_db = os.environ.get("UBND_DB_PATH")
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "ai_3pane_parity.db"
        os.environ["UBND_DB_PATH"] = str(self.db_path)
        os.environ.pop("UBND_REQUIRE_AUTH_TOKEN", None)
        init_db(self.db_path, commune_name="Phường Chợ Quán")
        self.client = TestClient(app)
        now = utc_now_iso()
        pwd = hash_password("Ubnd@2026")

        with get_conn(self.db_path) as conn:
            personas = [
                ("leader.ubnd@ubnd.vn", "Lê Chủ Tịch", "Chủ tịch UBND", "officer", "agency_leader", "UBND", "KT", 1, 1, 1, 1),
                ("office.ubnd@ubnd.vn", "Đặng Chánh VP", "Phó Chủ tịch kiêm Chánh VP", "officer", "agency_leader", "UBND", "VP", 1, 1, 1, 1),
                ("dept.kt@ubnd.vn", "Trần Trưởng Phòng KT", "Trưởng phòng Kinh tế", "officer", "dept_head", "UBND", "KT", 1, 1, 1, 1),
                ("clerk.vp@ubnd.vn", "Võ Văn Thư", "Văn thư lưu trữ", "officer", "clerk", "UBND", "VP", 1, 1, 0, 1),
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

    def test_specialist_gets_staff_default_four_cards_and_urgent_overdue_flag(self) -> None:
        overdue_iso = (date.today() - timedelta(days=2)).isoformat()
        with get_conn(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO tasks(
                    title, description, department_id, agency_id, assignee, due_date, priority,
                    status, workflow_stage, progress, created_at, updated_at
                ) VALUES (?, ?, 'VP', 'UBND', 'canbo.vp@ubnd.vn', ?, 'cao', 'dang_thuc_hien', 'dang_xu_ly', 30, ?, ?)
                """,
                ("Xác minh hồ sơ hộ tịch quá hạn", "Kiểm tra ngay", overdue_iso, utc_now_iso(), utc_now_iso()),
            )
            conn.commit()

        res = self.client.get(
            "/api/ai/live-task-cards",
            headers=self._auth_headers("canbo.vp@ubnd.vn"),
        )
        self.assertEqual(res.status_code, 200, msg=res.text)
        body = res.json()
        self.assertEqual(body["role_profile"], "staff")
        cards = body["cards"]
        self.assertEqual(
            [c["key"] for c in cards],
            ["moi_giao", "dang_xu_ly", "qua_han_sap_han", "cho_duyet"],
        )
        self.assertEqual(
            [c["title"] for c in cards],
            ["Việc mới được giao", "Đang xử lý", "Quá hạn, sắp đến hạn", "Đã nộp, chờ duyệt"],
        )
        can_han_card = next(c for c in cards if c["key"] == "qua_han_sap_han")
        self.assertGreaterEqual(can_han_card["count"], 1)
        self.assertTrue(can_han_card["urgent"])

    def test_clerk_department_office_and_leader_receive_distinct_role_cards(self) -> None:
        self.assertEqual(len(WORK_CARD_CATALOG), 11)
        self.assertEqual(set(ROLE_DEFAULT_CARD_KEYS.keys()), {"leader", "office", "department", "clerk", "staff"})

        with get_conn(self.db_path) as conn:
            conn.execute("UPDATE incoming_documents SET status = 'da_xu_ly'")
            conn.commit()

        clerk_res = self.client.get(
            "/api/ai/live-task-cards",
            headers=self._auth_headers("clerk.vp@ubnd.vn"),
        )
        self.assertEqual(clerk_res.status_code, 200)
        self.assertEqual(clerk_res.json()["role_profile"], "clerk")
        self.assertEqual(
            [c["key"] for c in clerk_res.json()["cards"]],
            ["cho_trinh", "moi_giao", "qua_han_sap_han", "vb_den_gan_day"],
        )

        leader_res = self.client.get(
            "/api/ai/live-task-cards",
            headers=self._auth_headers("leader.ubnd@ubnd.vn"),
        )
        self.assertEqual(leader_res.status_code, 200)
        self.assertEqual(leader_res.json()["role_profile"], "leader")
        self.assertEqual(
            [c["key"] for c in leader_res.json()["cards"]],
            ["cho_giao", "duyet_ket_qua", "duyet_gia_han", "tinh_hinh"],
        )

        dept_res = self.client.get(
            "/api/ai/live-task-cards",
            headers=self._auth_headers("dept.kt@ubnd.vn"),
        )
        self.assertEqual(dept_res.status_code, 200)
        self.assertEqual(dept_res.json()["role_profile"], "department")
        self.assertEqual(
            [c["key"] for c in dept_res.json()["cards"]],
            ["cho_giao_tiep", "duyet_ket_qua", "qua_han_sap_han", "duyet_gia_han"],
        )

        office_res = self.client.get(
            "/api/ai/live-task-cards",
            headers=self._auth_headers("office.ubnd@ubnd.vn"),
        )
        self.assertEqual(office_res.status_code, 200)
        self.assertEqual(office_res.json()["role_profile"], "office")
        self.assertEqual(
            [c["key"] for c in office_res.json()["cards"]],
            ["cho_trinh", "duyet_ket_qua", "duyet_gia_han", "qua_han_sap_han"],
        )

    def test_dynamic_promotion_replaces_zero_slot_without_leaking_dept_only_card(self) -> None:
        empty_buckets = {
            key: {"count": 0, "urgent": False, "items": []}
            for key in WORK_CARD_CATALOG
        }
        empty_buckets["moi_giao"]["count"] = 2
        empty_buckets["dang_xu_ly"]["count"] = 1
        empty_buckets["cho_giao"]["count"] = 2
        empty_buckets["cho_giao_tiep"]["count"] = 4

        promoted = select_dynamic_work_cards("staff", empty_buckets)
        promoted_keys = [c["key"] for c in promoted]
        self.assertEqual(len(promoted_keys), 4)
        self.assertIn("cho_giao", promoted_keys)
        self.assertNotIn("cho_giao_tiep", promoted_keys)
        self.assertEqual(promoted_keys[-1], "cho_giao")
