import os
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from backend.db import DEFAULT_DEMO_PASSWORD, init_db
from backend.main import app


class Wave23ReservedTenantSlugAndTaskKpiSyncTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp_dir.cleanup)
        self.db_path = Path(self.tmp_dir.name) / "wave23.db"
        self.prev_db_env = os.environ.get("UBND_DB_PATH")
        os.environ["UBND_DB_PATH"] = str(self.db_path)
        init_db(self.db_path)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

        login = self.client.post(
            "/api/auth/login",
            json={"email": "tsh.co@tshorg.vn", "password": DEFAULT_DEMO_PASSWORD},
        )
        self.assertEqual(login.status_code, 200)
        self.headers = {
            "Authorization": f"Bearer {login.json()['token']}",
            "X-Actor-Email": "tsh.co@tshorg.vn",
            "X-Tenant-Slug": "default",
        }

    def tearDown(self) -> None:
        if self.prev_db_env is None:
            os.environ.pop("UBND_DB_PATH", None)
        else:
            os.environ["UBND_DB_PATH"] = self.prev_db_env

    def test_clone_tenant_rejects_reserved_default_slug_collision(self) -> None:
        for raw_name in ("default", "Default", "---DEFAULT---"):
            with self.subTest(raw_name=raw_name):
                res = self.client.post(
                    "/api/m07/clone-tenant",
                    headers=self.headers,
                    json={
                        "commune_name": raw_name,
                        "admin_email": "admin.dup@ubnd.gov.vn",
                    },
                )
                self.assertEqual(
                    res.status_code,
                    409,
                    f"Cloning '{raw_name}' should fail with 409 instead of creating duplicate 'default' slug!",
                )

        bootstrap = self.client.get("/api/bootstrap").json()
        slugs = [t["slug"] for t in bootstrap["available_tenants"]]
        self.assertEqual(slugs.count("default"), 1)

    def test_m06_task_patch_keeps_progress_and_hoan_thanh_status_bidirectionally_consistent(self) -> None:
        create_res = self.client.post(
            "/api/m06/tasks",
            headers=self.headers,
            json={
                "title": "Rà soát hồ sơ cấp giấy chứng nhận đợt 4",
                "description": "Kiểm tra đồng bộ KPI hoàn thành",
                "department_id": "NNMT",
                "assignee": "Nguyễn Minh Quân",
                "due_date": "2026-12-10",
                "priority": "cao",
                "ref_doc_number": "101/2024/NĐ-CP",
            },
        )
        self.assertEqual(create_res.status_code, 200)
        tid = create_res.json()["id"]

        # 1. Setting status="hoan_thanh" without progress must auto-advance progress to 100%
        done_res = self.client.patch(
            f"/api/m06/tasks/{tid}",
            headers=self.headers,
            json={"status": "hoan_thanh"},
        )
        self.assertEqual(done_res.status_code, 200)
        self.assertEqual(done_res.json()["status"], "hoan_thanh")
        self.assertEqual(done_res.json()["progress"], 100)

        # 2. Lowering progress from 100 to 60 without explicit status must reopen status to "dang_thuc_hien"
        reopen_res = self.client.patch(
            f"/api/m06/tasks/{tid}",
            headers=self.headers,
            json={"progress": 60},
        )
        self.assertEqual(reopen_res.status_code, 200)
        self.assertEqual(reopen_res.json()["progress"], 60)
        self.assertEqual(reopen_res.json()["status"], "dang_thuc_hien")


if __name__ == "__main__":
    unittest.main()
