from backend.tests.backend_audit_support import AuditCase
from backend.db import get_conn
from backend.main import app


class AccessMatrixAuditTests(AuditCase):
    def test_all_routes_reject_anonymous_except_explicit_public_surface(self):
        public = {"/api/auth/login", "/api/auth/logout", "/api/auth/accounts",
                  "/api/health", "/api/hello", "/api/bootstrap"}
        for path, methods in app.openapi()["paths"].items():
            if path in public:
                continue
            import re
            url = re.sub(r"\{[^}]+\}", "999999", path)
            for method in methods:
                if method.upper() not in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
                    continue
                with self.subTest(method=method, path=path):
                    self.client.cookies.clear()
                    res = self.client.request(method.upper(), url, json={})
                    self.assertEqual(res.status_code, 401, res.text[:300])

    def test_cross_agency_document_read_is_denied(self):
        doc = self.incoming()
        res = self.req("GET", f"/api/van-ban/den/{doc['id']}", "duspec")
        self.assertEqual(res.status_code, 403)

    def test_department_peer_cannot_read_or_edit_another_persons_draft(self):
        draft = self.draft("spec")
        res = self.req("PATCH", f"/api/soan-thao/drafts/{draft['id']}", "peer",
                       json={"content": "Nội dung do người không sở hữu ghi đè"})
        self.assertIn(res.status_code, (403, 404), res.text)
        self.assertEqual(self.row("draft_documents", draft["id"])["content"], draft["content"])

    def test_nonparticipant_cannot_mutate_task_in_same_department(self):
        task = self.task()
        res = self.req("PATCH", f"/api/van-ban/cong-viec/{task['id']}", "peer",
                       json={"progress": 75})
        self.assertEqual(res.status_code, 403, res.text)
        self.assertEqual(self.row("tasks", task["id"])["progress"], 0)

    def test_token_cannot_be_replayed_to_other_tenant_with_same_email(self):
        clone = self.req("POST", "/api/m07/clone-tenant", json={
            "commune_name": "Phường Kiểm Thử Hai", "admin_email": "tenant@audit.invalid"})
        self.assertEqual(clone.status_code, 200, clone.text)
        slug = clone.json()["slug"]
        target = self.db_path.parent / "tenants" / (slug + ".db")
        self.seed_personas(target)
        res = self.client.get("/api/auth/me", headers=self.headers("spec", slug))
        self.assertEqual(res.status_code, 403, res.text)

    def test_locked_account_token_is_rejected(self):
        with get_conn(self.db_path) as conn:
            conn.execute("UPDATE users_rbac SET active=0 WHERE email=?", (self.email("spec"),))
            conn.commit()
        self.assertEqual(self.req("GET", "/api/auth/me", "spec").status_code, 403)

    def test_production_bootstrap_does_not_publish_accounts_by_default(self):
        import os
        from unittest.mock import patch
        with patch.dict(os.environ, {"UBND_ENV": "production"}):
            os.environ.pop("UBND_SHOW_DEMO_ACCOUNTS", None)
            res = self.client.get("/api/bootstrap")
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(len(res.json()["demo_accounts"]), 0)

    def test_two_factor_is_not_advertised_when_enrollment_is_unavailable(self):
        enabled = self.req("PATCH", "/api/me/security", "spec", json={"two_fa_enabled": True})
        self.assertEqual(enabled.status_code, 409, enabled.text)
        profile = self.req("GET", "/api/me/profile", "spec")
        self.assertEqual(profile.status_code, 200, profile.text)
        self.assertFalse(profile.json()["user"]["two_fa_enabled"])

    def test_task_completion_role_matrix(self):
        for who, want in (("admin", 200), ("ward", 200), ("leader", 200),
                          ("head", 200), ("clerk", 403), ("spec", 403)):
            with self.subTest(role=self.personas[who][0]):
                task = self.task()
                res = self.req("PATCH", f"/api/van-ban/cong-viec/{task['id']}", who,
                               json={"workflow_stage": "da_xong"})
                self.assertEqual(res.status_code, want, res.text)
