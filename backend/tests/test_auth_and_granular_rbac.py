import os
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from backend.auth import create_auth_token
from backend.db import init_db
from backend.main import app


class AuthAndGranularRbacTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "auth_rbac.db"
        os.environ["UBND_DB_PATH"] = str(self.db_path)
        os.environ.pop("UBND_REQUIRE_AUTH_TOKEN", None)
        init_db(self.db_path, commune_name="UBND Phường Hải Châu I")
        self.client = TestClient(app)
        self.owner = {"X-Actor-Email": "tsh.co@tshorg.vn"}
        self.vp_officer = {"X-Actor-Email": "canbo.vp@ubnd.vn"}
        self.kt_officer = {"X-Actor-Email": "canbo.kt@ubnd.vn"}
        self.vhxh_officer = {"X-Actor-Email": "canbo.vhxh@ubnd.vn"}

    def tearDown(self) -> None:
        os.environ.pop("UBND_REQUIRE_AUTH_TOKEN", None)
        self.tmp.cleanup()

    def test_login_success_wrong_password_and_never_leaks_password_hash(self) -> None:
        accounts_res = self.client.get("/api/auth/accounts")
        self.assertEqual(accounts_res.status_code, 200)
        accounts_body = accounts_res.json()
        self.assertEqual(accounts_body["commune_name"], "UBND Phường Hải Châu I")
        self.assertTrue(all("password_hash" not in acc for acc in accounts_body["demo_accounts"]))

        res = self.client.post(
            "/api/auth/login",
            json={"email": "canbo.vp@ubnd.vn", "password": "Ubnd@2026"},
        )
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertTrue(body["token"])
        self.assertNotIn("password_hash", body["user"])
        self.assertTrue(body["user"]["can_manage_docs"])
        self.assertTrue(body["user"]["can_approve_doc_requests"])
        self.assertTrue(body["user"]["can_manage_tasks"])
        self.assertIn("ubnd_auth_token", res.cookies)

        me_res = self.client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {body['token']}"},
        )
        self.assertEqual(me_res.status_code, 200)
        self.assertEqual(me_res.json()["user"]["email"], "canbo.vp@ubnd.vn")
        self.assertNotIn("password_hash", me_res.json()["user"])

        self.assertEqual(
            self.client.post(
                "/api/auth/login",
                json={"email": "canbo.vp@ubnd.vn", "password": "wrong-password"},
            ).status_code,
            401,
        )

        logout_res = self.client.post(
            "/api/auth/logout",
            headers={"Authorization": f"Bearer {body['token']}"},
        )
        self.assertEqual(logout_res.status_code, 200)
        self.assertTrue(logout_res.json()["logged_out"])

    def test_tampered_expired_or_deactivated_token_never_falls_back_to_actor_header(self) -> None:
        tok = create_auth_token("canbo.kt@ubnd.vn", ttl_seconds=600)
        tampered = tok[:-2] + ("AA" if not tok.endswith("AA") else "BB")
        self.assertEqual(
            self.client.get(
                "/api/m04/documents?department_id=KT",
                headers={
                    "Authorization": f"Bearer {tampered}",
                    "X-Actor-Email": "canbo.kt@ubnd.vn",
                },
            ).status_code,
            401,
        )

        expired = create_auth_token("canbo.kt@ubnd.vn", ttl_seconds=-10)
        self.assertEqual(
            self.client.get(
                "/api/auth/me",
                headers={"Authorization": f"Bearer {expired}"},
            ).status_code,
            401,
        )

        # Strict token mode rejects unsigned X-Actor-Email spoofing
        os.environ["UBND_REQUIRE_AUTH_TOKEN"] = "1"
        self.assertEqual(
            self.client.get(
                "/api/m04/documents?department_id=KT",
                headers={"X-Actor-Email": "canbo.kt@ubnd.vn"},
            ).status_code,
            401,
        )
        self.assertEqual(
            self.client.get(
                "/api/m04/documents?department_id=KT",
                headers={"Authorization": f"Bearer {tok}"},
            ).status_code,
            200,
        )
        os.environ.pop("UBND_REQUIRE_AUTH_TOKEN", None)

        # Lock user via M07 -> existing valid token immediately rejected
        users = self.client.get("/api/m07/users", headers=self.owner).json()["users"]
        self.assertTrue(all("password_hash" not in u for u in users))
        kt_id = next(u["id"] for u in users if u["email"] == "canbo.kt@ubnd.vn")
        patch_res = self.client.patch(
            f"/api/m07/users/{kt_id}",
            headers=self.owner,
            json={"active": False},
        )
        self.assertEqual(patch_res.status_code, 200)
        self.assertFalse(patch_res.json()["active"])
        self.assertIn(
            self.client.get(
                "/api/auth/me",
                headers={"Authorization": f"Bearer {tok}"},
            ).status_code,
            (401, 403),
        )
        self.assertEqual(
            self.client.post(
                "/api/auth/login",
                json={"email": "canbo.kt@ubnd.vn", "password": "Ubnd@2026"},
            ).status_code,
            403,
        )

    def test_granular_permissions_for_doc_management_approvals_and_task_assignment(self) -> None:
        doc_payload = {
            "doc_number": "99/2026/UBND-VP",
            "title": "Quy chế phối hợp văn thư lưu trữ điện tử",
            "doc_type": "Quyết định",
            "tier": "dia_phuong",
            "department_id": "ALL",
            "content": "Nội dung quy chế phối hợp văn thư lưu trữ cấp xã.",
        }
        # KT officer lacks can_manage_docs -> 403; VP officer has can_manage_docs -> 200
        self.assertEqual(
            self.client.post("/api/m04/documents", headers=self.kt_officer, json=doc_payload).status_code,
            403,
        )
        self.assertEqual(
            self.client.post("/api/m04/documents", headers=self.vp_officer, json=doc_payload).status_code,
            200,
        )

        # KT submits update request -> KT cannot review (403), delegated VP officer CAN review (200)
        req_id = self.client.post(
            "/api/m04/update-requests",
            headers=self.kt_officer,
            json={
                "doc_number": "102/2026/TT-BTC",
                "title": "Thông tư hướng dẫn kinh phí",
                "tier": "trung_uong",
                "department_id": "KT",
                "reason": "Bổ sung định mức mới",
            },
        ).json()["id"]
        self.assertEqual(
            self.client.patch(
                f"/api/m04/update-requests/{req_id}/review",
                headers=self.kt_officer,
                json={"status": "da_duyet"},
            ).status_code,
            403,
        )
        # Delegated VP approver can see cross-department requests and approve them
        all_reqs = self.client.get("/api/m04/update-requests", headers=self.vp_officer).json()["requests"]
        self.assertTrue(any(r["id"] == req_id for r in all_reqs))
        self.assertEqual(
            self.client.patch(
                f"/api/m04/update-requests/{req_id}/review",
                headers=self.vp_officer,
                json={"status": "da_duyet"},
            ).status_code,
            200,
        )

        # VHXH officer seeded with can_manage_tasks=False: blocked from creating or reminding tasks (403), allowed to update progress (200)
        self.assertEqual(
            self.client.post(
                "/api/m06/tasks",
                headers=self.vhxh_officer,
                json={
                    "title": "Tự giao việc trái quyền",
                    "department_id": "VHXH",
                    "assignee": "Lê Hoàng Nam",
                    "due_date": "2026-12-01",
                },
            ).status_code,
            403,
        )
        vhxh_task = self.client.get(
            "/api/m06/tasks?department_id=VHXH",
            headers=self.vhxh_officer,
        ).json()["tasks"][0]
        self.assertEqual(
            self.client.patch(
                f"/api/m06/tasks/{vhxh_task['id']}",
                headers=self.vhxh_officer,
                json={"remind": True},
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.patch(
                f"/api/m06/tasks/{vhxh_task['id']}",
                headers=self.vhxh_officer,
                json={"progress": 80},
            ).status_code,
            200,
        )

        # Owner can grant can_manage_docs + reset password via M07
        users = self.client.get("/api/m07/users", headers=self.owner).json()["users"]
        kt_user = next(u for u in users if u["email"] == "canbo.kt@ubnd.vn")
        grant_res = self.client.patch(
            f"/api/m07/users/{kt_user['id']}",
            headers=self.owner,
            json={"can_manage_docs": True, "new_password": "NewPass#2026"},
        )
        self.assertEqual(grant_res.status_code, 200)
        self.assertTrue(grant_res.json()["can_manage_docs"])
        self.assertEqual(
            self.client.post(
                "/api/auth/login",
                json={"email": "canbo.kt@ubnd.vn", "password": "NewPass#2026"},
            ).status_code,
            200,
        )

    def test_owner_cannot_lock_or_demote_own_account_in_m07(self) -> None:
        users = self.client.get("/api/m07/users", headers=self.owner).json()["users"]
        self_user = next(u for u in users if u["email"] == "tsh.co@tshorg.vn")
        self.assertEqual(
            self.client.patch(
                f"/api/m07/users/{self_user['id']}",
                headers=self.owner,
                json={"active": False},
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.patch(
                f"/api/m07/users/{self_user['id']}",
                headers=self.owner,
                json={"role": "officer"},
            ).status_code,
            400,
        )

    def test_production_env_enforces_strict_token_and_rejects_hardcoded_dev_secret(self) -> None:
        import base64
        import hashlib
        import hmac
        import json
        import time

        os.environ["UBND_ENV"] = "production"
        os.environ.pop("UBND_AUTH_SECRET", None)
        os.environ.pop("UBND_REQUIRE_AUTH_TOKEN", None)
        try:
            # 1. Unsigned X-Actor-Email header must be rejected in production
            self.assertEqual(
                self.client.get(
                    "/api/m07/users",
                    headers={"X-Actor-Email": "tsh.co@tshorg.vn"},
                ).status_code,
                401,
            )

            # 2. Token forged with hardcoded dev secret must be rejected in production
            payload_b64 = (
                base64.urlsafe_b64encode(
                    json.dumps(
                        {"sub": "tsh.co@tshorg.vn", "exp": int(time.time()) + 3600},
                        separators=(",", ":"),
                        sort_keys=True,
                    ).encode("utf-8")
                )
                .decode("ascii")
                .rstrip("=")
            )
            forged_sig = (
                base64.urlsafe_b64encode(
                    hmac.new(
                        b"ubnd-civic-dev-hmac-secret-2026",
                        payload_b64.encode("ascii"),
                        hashlib.sha256,
                    ).digest()
                )
                .decode("ascii")
                .rstrip("=")
            )
            forged_tok = f"{payload_b64}.{forged_sig}"
            self.assertEqual(
                self.client.get(
                    "/api/m07/users",
                    headers={"Authorization": f"Bearer {forged_tok}"},
                ).status_code,
                401,
            )

            # 3. Real /api/auth/login token succeeds in production
            login_res = self.client.post(
                "/api/auth/login",
                json={"email": "tsh.co@tshorg.vn", "password": "Ubnd@2026"},
            )
            self.assertEqual(login_res.status_code, 200)
            real_tok = login_res.json()["token"]
            self.assertEqual(
                self.client.get(
                    "/api/m07/users",
                    headers={"Authorization": f"Bearer {real_tok}"},
                ).status_code,
                200,
            )
        finally:
            os.environ.pop("UBND_ENV", None)

    def test_officer_token_bound_to_logged_in_tenant_while_owner_can_switch_tenants(self) -> None:
        clone = self.client.post(
            "/api/m07/clone-tenant",
            headers=self.owner,
            json={
                "commune_name": "UBND Phường Khuê Trung",
                "admin_email": "admin@khuetrung.gov.vn",
            },
        ).json()
        slug = clone["slug"]

        vp_login = self.client.post(
            "/api/auth/login",
            json={"email": "canbo.vp@ubnd.vn", "password": "Ubnd@2026", "tenant_slug": "default"},
        ).json()
        vp_tok = vp_login["token"]

        # Officer token minted for 'default' must be rejected on cloned tenant
        self.assertEqual(
            self.client.get(
                "/api/m04/documents?department_id=VP",
                headers={"Authorization": f"Bearer {vp_tok}", "X-Tenant-Slug": slug},
            ).status_code,
            403,
        )

        # Owner token minted on 'default' can switch to cloned tenant seamlessly
        owner_login = self.client.post(
            "/api/auth/login",
            json={"email": "tsh.co@tshorg.vn", "password": "Ubnd@2026", "tenant_slug": "default"},
        ).json()
        owner_tok = owner_login["token"]
        self.assertEqual(
            self.client.get(
                "/api/m04/documents?department_id=VP",
                headers={"Authorization": f"Bearer {owner_tok}", "X-Tenant-Slug": slug},
            ).status_code,
            200,
        )

    def test_cloned_tenant_caches_migration_and_preserves_intentionally_cleared_source_url(self) -> None:
        from unittest.mock import patch
        import backend.db as db_mod

        clone = self.client.post(
            "/api/m07/clone-tenant",
            headers=self.owner,
            json={
                "commune_name": "UBND Phường An Hải Bắc",
                "admin_email": "admin@anhaibac.gov.vn",
            },
        ).json()
        tenant_headers = {
            "X-Actor-Email": "tsh.co@tshorg.vn",
            "X-Tenant-Slug": clone["slug"],
        }

        docs = self.client.get(
            "/api/m04/documents?department_id=VP",
            headers=tenant_headers,
        ).json()["documents"]
        target_doc_id = docs[0]["id"]

        # Intentionally clear source_url to ""
        cleared = self.client.patch(
            f"/api/m04/documents/{target_doc_id}",
            headers=tenant_headers,
            json={"source_url": ""},
        )
        self.assertEqual(cleared.status_code, 200)
        self.assertEqual(cleared.json()["source_url"], "")

        # Subsequent requests to cloned tenant must NOT run hash_password or overwrite cleared source_url
        with patch.object(db_mod, "hash_password", wraps=db_mod.hash_password) as spy_hash:
            detail = self.client.get(
                f"/api/m04/documents/{target_doc_id}",
                headers=tenant_headers,
            )
            self.assertEqual(detail.status_code, 200)
            self.assertEqual(detail.json()["source_url"], "")
            self.assertEqual(spy_hash.call_count, 0)


if __name__ == "__main__":
    unittest.main()
