from __future__ import annotations

import math
import os
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from backend.db import get_conn, hash_password, init_db, utc_now_iso
from backend.main import app


class Plan4ExecutiveDashboardsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "plan4_exec.db"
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
                ) VALUES (?, ?, ?, 'officer', 'DU_VP', 1, 0, 0, 1, ?, 1, ?, 'specialist', 'DU', 'CB-DU09')
                """,
                ("chuyenvien.du@danguy.vn", "Hoàng Văn Đảng Ủy", "Chuyên viên Đảng ủy", pwd, now),
            )
            conn.commit()

        self.client = TestClient(app)
        self.admin_headers = {"X-Actor-Email": "tsh.co@tshorg.vn"}
        self.spec_headers = {"X-Actor-Email": "canbo.vhxh@ubnd.vn"}

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_kt_xh_endpoint_returns_32_indicators_six_groups_six_hero_kpis_and_city_comparison(
        self,
    ) -> None:
        res = self.client.get(
            "/api/dieu-hanh/kinh-te-xa-hoi?scope=dept&direction=received",
            headers=self.spec_headers,
        )
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertEqual(len(body["indicators"]), 32)
        self.assertEqual(len(body["hero_kpis"]), 6)
        self.assertGreaterEqual(len(body["city_comparison"]), 4)

        got_groups = {item["group_slug"] for item in body["indicators"]}
        self.assertEqual(
            got_groups,
            {
                "kinh-te",
                "van-hoa-xa-hoi",
                "moi-truong-do-thi",
                "cai-cach-hanh-chinh",
                "quoc-phong-an-ninh",
                "xay-dung-dang",
            },
        )

        counts = body["status_counts"]
        total_counted = (
            counts["vuot_ke_hoach"]
            + counts["dat_ke_hoach"]
            + counts["dang_thuc_hien"]
            + counts["chua_co_so_lieu"]
        )
        self.assertEqual(total_counted, 32)

        first_id = body["indicators"][0]["id"]
        # Specialist gets 403 on PATCH indicator
        forbid = self.client.patch(
            f"/api/dieu-hanh/kinh-te-xa-hoi/{first_id}",
            headers=self.spec_headers,
            json={"actual_text": "105%", "progress_pct": 105.0, "status": "vuot_ke_hoach"},
        )
        self.assertEqual(forbid.status_code, 403)

        # Admin / Leader updates cleanly
        ok_patch = self.client.patch(
            f"/api/dieu-hanh/kinh-te-xa-hoi/{first_id}",
            headers=self.admin_headers,
            json={"actual_text": "105,2%", "progress_pct": 105.2, "status": "vuot_ke_hoach"},
        )
        self.assertEqual(ok_patch.status_code, 200, ok_patch.text)
        self.assertEqual(ok_patch.json()["indicator"]["status"], "vuot_ke_hoach")

    def test_command_center_and_officer_workload_handle_fresh_cloned_tenant_without_nan_or_zero_division(
        self,
    ) -> None:
        # 1. Verify agency isolation on main DB: UBND specialist only sees UBND officers in /can-bo
        ubnd_wl = self.client.get("/api/dieu-hanh/can-bo", headers=self.spec_headers)
        self.assertEqual(ubnd_wl.status_code, 200, ubnd_wl.text)
        agencies_seen = {o["agency_id"] for o in ubnd_wl.json()["officers"]}
        self.assertEqual(agencies_seen, {"UBND"})

        admin_cc = self.client.get(
            "/api/dieu-hanh/trung-tam?period=30d", headers=self.admin_headers
        )
        self.assertEqual(admin_cc.status_code, 200, admin_cc.text)
        cc_agencies = {a["agency_id"] for a in admin_cc.json()["agency_matrix"]}
        self.assertTrue({"UBND", "DU", "UBMTTQ"}.issubset(cc_agencies))

        # 2. Clone a brand-new ward tenant AND empty operational tables to test zero-row edge case
        clone_res = self.client.post(
            "/api/m07/clone-tenant",
            headers=self.admin_headers,
            json={
                "commune_name": "Phường Tân Định",
                "admin_email": "admin.tandinh@ubnd.vn",
            },
        )
        self.assertEqual(clone_res.status_code, 200, clone_res.text)
        slug = clone_res.json()["slug"]
        cloned_db = self.db_path.parent / "tenants" / f"{slug}.db"
        with get_conn(cloned_db) as conn:
            conn.execute("DELETE FROM tasks")
            conn.execute("DELETE FROM incoming_documents")
            conn.execute("DELETE FROM outgoing_documents")
            conn.execute("DELETE FROM citizen_feedbacks")
            conn.execute("DELETE FROM ward_meetings")
            conn.commit()

        cloned_headers = {
            "X-Actor-Email": "admin.tandinh@ubnd.vn",
            "X-Tenant-Slug": slug,
        }
        cc_empty = self.client.get(
            "/api/dieu-hanh/trung-tam?period=30d", headers=cloned_headers
        )
        self.assertEqual(cc_empty.status_code, 200, cc_empty.text)
        cc_data = cc_empty.json()
        self.assertEqual(len(cc_data["north_star_kpis"]), 6)
        for kpi in cc_data["north_star_kpis"]:
            if kpi["key"] == "thoi_gian_tb":
                self.assertIsNone(kpi["numeric_value"])
            else:
                self.assertTrue(math.isfinite(float(kpi["numeric_value"])))
        self.assertTrue(len(cc_data["ai_briefing"]) > 20)

        wl_empty = self.client.get("/api/dieu-hanh/can-bo", headers=cloned_headers)
        self.assertEqual(wl_empty.status_code, 200, wl_empty.text)
        self.assertTrue(math.isfinite(float(wl_empty.json()["summary"]["avg_sla_pct"])))

        # Refresh AI briefing + create feedback & meeting
        br_res = self.client.post(
            "/api/dieu-hanh/trung-tam/ai-briefing", headers=cloned_headers
        )
        self.assertEqual(br_res.status_code, 200)
        self.assertIn("briefing", br_res.json())

        fb_res = self.client.post(
            "/api/dieu-hanh/phan-anh",
            headers=cloned_headers,
            json={
                "title": "Đọng nước hẻm 42 Trần Quang Khải",
                "neighborhood": "Khu phố 2",
                "field_code": "MT",
                "severity": "cao",
                "svg_x": 45.0,
                "svg_y": 62.0,
            },
        )
        self.assertEqual(fb_res.status_code, 201, fb_res.text)

        mt_res = self.client.post(
            "/api/dieu-hanh/lich-hop",
            headers=cloned_headers,
            json={
                "title": "Họp giao ban tuần đầu tháng 12",
                "host_name": "Chủ tịch UBND",
                "room_name": "Phòng họp A",
                "starts_at": "2026-12-01T08:00:00",
            },
        )
        self.assertEqual(mt_res.status_code, 201, mt_res.text)


if __name__ == "__main__":
    unittest.main()
