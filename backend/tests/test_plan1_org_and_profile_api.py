from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from backend.db import get_conn, init_db, utc_now_iso
from backend.main import app


class Plan1OrgAndProfileApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "plan1_org.db"
        os.environ["UBND_DB_PATH"] = str(self.db_path)
        os.environ.pop("UBND_REQUIRE_AUTH_TOKEN", None)
        init_db(self.db_path, commune_name="Phường Chợ Quán")
        self.client = TestClient(app)
        self.admin_headers = {"X-Actor-Email": "tsh.co@tshorg.vn"}
        self.officer_headers = {"X-Actor-Email": "canbo.kt@ubnd.vn"}

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_org_agencies_departments_fields_and_officers_crud_enforce_ward_admin(
        self,
    ) -> None:
        # Specialist can read directory, departments, and fields
        depts_res = self.client.get("/api/org/departments", headers=self.officer_headers)
        self.assertEqual(depts_res.status_code, 200)
        dept_ids = {d["id"] for d in depts_res.json()["departments"]}
        self.assertIn("VP", dept_ids)
        self.assertIn("DU_VP", dept_ids)

        fields_res = self.client.get("/api/org/fields", headers=self.officer_headers)
        self.assertEqual(fields_res.status_code, 200)
        self.assertEqual(len(fields_res.json()["fields"]), 15)

        officers_res = self.client.get(
            "/api/org/officers", headers=self.officer_headers
        )
        self.assertEqual(officers_res.status_code, 200)
        self.assertGreaterEqual(len(officers_res.json()["officers"]), 5)

        # Specialist blocked from mutations
        forbidden_agency = self.client.post(
            "/api/org/agencies",
            headers=self.officer_headers,
            json={
                "code": "CA",
                "short_name": "CA",
                "name": "Công an Phường",
            },
        )
        self.assertEqual(forbidden_agency.status_code, 403)

        forbidden_user = self.client.post(
            "/api/org/officers",
            headers=self.officer_headers,
            json={
                "email": "vanthu@ubnd.vn",
                "full_name": "Ngô Thị Văn Thư",
                "position": "Văn thư - Lưu trữ",
                "rbac_role": "clerk",
                "agency_id": "UBND",
                "department_id": "VP",
            },
        )
        self.assertEqual(forbidden_user.status_code, 403)

        # Super admin creates agency, assigns department leader, and creates clerk officer
        create_agency = self.client.post(
            "/api/org/agencies",
            headers=self.admin_headers,
            json={
                "code": "CAP",
                "short_name": "CAP",
                "name": "Công an Phường Chợ Quán",
            },
        )
        self.assertEqual(create_agency.status_code, 201)

        patch_dept = self.client.patch(
            "/api/org/departments/KT",
            headers=self.admin_headers,
            json={"leader_email": "canbo.kt@ubnd.vn"},
        )
        self.assertEqual(patch_dept.status_code, 200)
        self.assertEqual(patch_dept.json()["department"]["leader_email"], "canbo.kt@ubnd.vn")

        create_clerk = self.client.post(
            "/api/org/officers",
            headers=self.admin_headers,
            json={
                "email": "vanthu@ubnd.vn",
                "full_name": "Ngô Thị Văn Thư",
                "position": "Văn thư - Lưu trữ",
                "rbac_role": "clerk",
                "agency_id": "UBND",
                "department_id": "VP",
                "staff_code": "CB-0019",
            },
        )
        self.assertEqual(create_clerk.status_code, 201)
        self.assertEqual(create_clerk.json()["officer"]["rbac_role"], "clerk")

    def test_personal_profile_password_change_launcher_toggle_and_notifications(
        self,
    ) -> None:
        # Seed a notification for canbo.kt@ubnd.vn
        with get_conn(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO notifications(recipient_email, agency_id, title, body, link_href, category, is_read, created_at)
                VALUES (?, 'UBND', ?, ?, '/van-ban/cong-viec', 'cong_viec', 0, ?)
                """,
                (
                    "canbo.kt@ubnd.vn",
                    "Giao việc mới: Lập dự toán quý IV",
                    "Vui lòng hoàn thành trước hạn.",
                    utc_now_iso(),
                ),
            )
            conn.commit()

        notifs = self.client.get("/api/me/notifications", headers=self.officer_headers)
        self.assertEqual(notifs.status_code, 200)
        self.assertEqual(notifs.json()["unread_count"], 1)
        notif_id = notifs.json()["notifications"][0]["id"]

        mark_read = self.client.post(
            f"/api/me/notifications/{notif_id}/read", headers=self.officer_headers
        )
        self.assertEqual(mark_read.status_code, 200)
        self.assertEqual(mark_read.json()["unread_count"], 0)

        # Update personal profile + launcher mode
        prof_patch = self.client.patch(
            "/api/me/profile",
            headers=self.officer_headers,
            json={
                "full_name": "Trần Thị Mai (KT)",
                "phone": "0909123456",
                "position": "Chuyên viên Tài chính",
                "home_launcher_mode": True,
            },
        )
        self.assertEqual(prof_patch.status_code, 200)
        self.assertTrue(prof_patch.json()["user"]["home_launcher_mode"])
        self.assertEqual(prof_patch.json()["user"]["phone"], "0909123456")

        # Update 2FA & Telegram link
        sec_patch = self.client.patch(
            "/api/me/security",
            headers=self.officer_headers,
            json={
                "two_fa_enabled": False,
                "telegram_linked": True,
                "telegram_handle": "@tranthimai_ubnd",
            },
        )
        self.assertEqual(sec_patch.status_code, 200)
        self.assertFalse(sec_patch.json()["user"]["two_fa_enabled"])

        # Change password and verify login works with new password
        pwd_res = self.client.post(
            "/api/me/password",
            headers=self.officer_headers,
            json={
                "current_password": "Ubnd@2026",
                "new_password": "NewSafe@2026!",
            },
        )
        self.assertEqual(pwd_res.status_code, 200)
        self.assertTrue(pwd_res.json()["ok"])
        self.assertTrue(bool(pwd_res.json().get("token")))

        login_new = self.client.post(
            "/api/auth/login",
            json={"email": "canbo.kt@ubnd.vn", "password": "NewSafe@2026!"},
        )
        self.assertEqual(login_new.status_code, 200)
        self.assertTrue(bool(login_new.json()["user"]["last_login_at"]))


if __name__ == "__main__":
    unittest.main()
