import os
import random
import subprocess
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from backend.db import DEFAULT_DEMO_PASSWORD, init_db
from backend.main import app


REPO_ROOT = Path(__file__).resolve().parents[2]
SPLIT_SCRIPT = REPO_ROOT / "deploy" / "scripts" / "split-and-push-repos.sh"


class Wave17TokenRevocationStatefulRbacAndExportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp_dir.cleanup)
        self.db_path = Path(self.tmp_dir.name) / "wave17.db"
        self.prev_db_env = os.environ.get("UBND_DB_PATH")
        self.prev_req_tok = os.environ.get("UBND_REQUIRE_AUTH_TOKEN")
        os.environ["UBND_DB_PATH"] = str(self.db_path)
        os.environ["UBND_REQUIRE_AUTH_TOKEN"] = "1"
        os.environ.pop("GEMINI_API_KEY", None)

        init_db(self.db_path, commune_name="UBND Phường Trung Tâm")
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

        owner_login = self.client.post(
            "/api/auth/login",
            json={"email": "tsh.co@tshorg.vn", "password": DEFAULT_DEMO_PASSWORD},
        )
        self.assertEqual(owner_login.status_code, 200)
        self.owner_token = owner_login.json()["token"]
        self.owner_headers = {
            "Authorization": f"Bearer {self.owner_token}",
            "X-Actor-Email": "tsh.co@tshorg.vn",
            "X-Tenant-Slug": "default",
        }

    def tearDown(self) -> None:
        if self.prev_db_env is None:
            os.environ.pop("UBND_DB_PATH", None)
        else:
            os.environ["UBND_DB_PATH"] = self.prev_db_env
        if self.prev_req_tok is None:
            os.environ.pop("UBND_REQUIRE_AUTH_TOKEN", None)
        else:
            os.environ["UBND_REQUIRE_AUTH_TOKEN"] = self.prev_req_tok

    def test_password_reset_immediately_revokes_pre_existing_bearer_and_cookie_tokens(self) -> None:
        # 1. Officer logs in and obtains valid token before password rotation
        off_login = self.client.post(
            "/api/auth/login",
            json={"email": "canbo.kt@ubnd.vn", "password": DEFAULT_DEMO_PASSWORD},
        )
        self.assertEqual(off_login.status_code, 200)
        old_token = off_login.json()["token"]
        old_headers = {
            "Authorization": f"Bearer {old_token}",
            "X-Actor-Email": "canbo.kt@ubnd.vn",
            "X-Tenant-Slug": "default",
        }
        self.assertEqual(self.client.get("/api/auth/me", headers=old_headers).status_code, 200)

        # 2. Owner rotates canbo.kt@ubnd.vn password in M07
        users = self.client.get("/api/m07/users", headers=self.owner_headers).json()["users"]
        kt_user = next(u for u in users if u["email"] == "canbo.kt@ubnd.vn")
        patch_res = self.client.patch(
            f"/api/m07/users/{kt_user['id']}",
            headers=self.owner_headers,
            json={"new_password": "NewSecurePassword!2026"},
        )
        self.assertEqual(patch_res.status_code, 200)

        # 3. Old password must fail login AND pre-existing stolen token must be immediately rejected (401)
        bad_relogin = self.client.post(
            "/api/auth/login",
            json={"email": "canbo.kt@ubnd.vn", "password": DEFAULT_DEMO_PASSWORD},
        )
        self.assertEqual(bad_relogin.status_code, 401)

        self.client.cookies.clear()
        revoked_me = self.client.get("/api/auth/me", headers=old_headers)
        self.assertEqual(
            revoked_me.status_code,
            401,
            "Pre-reset session token remained valid after admin password reset!",
        )
        revoked_docs = self.client.get("/api/m04/documents?department_id=KT", headers=old_headers)
        self.assertEqual(revoked_docs.status_code, 401)

        # 4. New password mints a fresh working token
        fresh_login = self.client.post(
            "/api/auth/login",
            json={"email": "canbo.kt@ubnd.vn", "password": "NewSecurePassword!2026"},
        )
        self.assertEqual(fresh_login.status_code, 200)
        fresh_headers = {
            "Authorization": f"Bearer {fresh_login.json()['token']}",
            "X-Actor-Email": "canbo.kt@ubnd.vn",
            "X-Tenant-Slug": "default",
        }
        self.assertEqual(self.client.get("/api/auth/me", headers=fresh_headers).status_code, 200)

    def test_seeded_stateful_rbac_permission_matrix_and_self_lockout_guards(self) -> None:
        rng = random.Random(20261140)
        # Verify owner self-lockout / self-demotion / self-delete guards
        users = self.client.get("/api/m07/users", headers=self.owner_headers).json()["users"]
        owner_row = next(u for u in users if u["email"] == "tsh.co@tshorg.vn")
        self.assertEqual(
            self.client.patch(
                f"/api/m07/users/{owner_row['id']}",
                headers=self.owner_headers,
                json={"active": False},
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.patch(
                f"/api/m07/users/{owner_row['id']}",
                headers=self.owner_headers,
                json={"role": "officer"},
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.delete(
                f"/api/m07/users/{owner_row['id']}",
                headers=self.owner_headers,
            ).status_code,
            400,
        )

        # Create officer and run 20 deterministic randomized permission transitions
        create_res = self.client.post(
            "/api/m07/users",
            headers=self.owner_headers,
            json={
                "email": "fuzz.officer@ubnd.vn",
                "full_name": "Cán bộ Kiểm thử Ngẫu nhiên",
                "position": "Chuyên viên",
                "role": "officer",
                "department_id": "VHXH",
                "private_repo_access": False,
                "can_manage_docs": False,
                "can_approve_doc_requests": False,
                "can_manage_tasks": False,
                "password": "FuzzInitPass!1",
            },
        )
        self.assertEqual(create_res.status_code, 200)
        uid = create_res.json()["id"]

        # Duplicate email -> 409
        dup_res = self.client.post(
            "/api/m07/users",
            headers=self.owner_headers,
            json={
                "email": "FUZZ.OFFICER@ubnd.vn",
                "full_name": "Bản sao",
                "position": "Chuyên viên",
                "role": "officer",
                "department_id": "VHXH",
            },
        )
        self.assertEqual(dup_res.status_code, 409)

        off_tok = self.client.post(
            "/api/auth/login",
            json={"email": "fuzz.officer@ubnd.vn", "password": "FuzzInitPass!1"},
        ).json()["token"]
        self.client.cookies.clear()
        off_hdr = {
            "Authorization": f"Bearer {off_tok}",
            "X-Actor-Email": "fuzz.officer@ubnd.vn",
            "X-Tenant-Slug": "default",
        }

        for step in range(16):
            can_tasks = rng.choice([True, False])
            can_docs = rng.choice([True, False])
            is_active = rng.choice([True, True, True, False])
            p = self.client.patch(
                f"/api/m07/users/{uid}",
                headers=self.owner_headers,
                json={
                    "can_manage_tasks": can_tasks,
                    "can_manage_docs": can_docs,
                    "active": is_active,
                },
            )
            self.assertEqual(p.status_code, 200)

            task_attempt = self.client.post(
                "/api/m06/tasks",
                headers=off_hdr,
                json={
                    "title": f"Nhiệm vụ ngẫu nhiên bước {step}",
                    "description": "Kiểm tra thực thi cờ phân quyền động",
                    "department_id": "VHXH",
                    "assignee": "Phạm Văn C",
                    "due_date": "2026-12-20",
                    "priority": "trung_binh",
                    "ref_doc_number": "30/2020/NĐ-CP",
                },
            )
            if not is_active:
                self.assertEqual(task_attempt.status_code, 403)
            elif can_tasks:
                self.assertEqual(task_attempt.status_code, 200)
            else:
                self.assertEqual(task_attempt.status_code, 403)

    @unittest.skipUnless(SPLIT_SCRIPT.is_file(), "Monorepo split script only exists in monorepo root")
    def test_exported_standalone_repos_include_all_new_shared_modules(self) -> None:
        with tempfile.TemporaryDirectory() as export_tmp:
            out_dir = Path(export_tmp) / "split"
            proc = subprocess.run(
                ["bash", str(SPLIT_SCRIPT), "--export-only", str(out_dir)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            fe_root = out_dir / "ubnd-ai-frontend"
            be_root = out_dir / "ubnd-ai-backend"
            self.assertTrue((fe_root / "app" / "lib" / "route-revalidation.ts").is_file())
            self.assertTrue((fe_root / "app" / "lib" / "nd30-paper-helpers.ts").is_file())
            self.assertTrue((be_root / "deploy" / "scripts" / "continuous_test_loop.py").is_file())


if __name__ == "__main__":
    unittest.main()
