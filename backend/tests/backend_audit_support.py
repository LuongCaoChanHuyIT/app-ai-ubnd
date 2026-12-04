"""Isolated real-HTTP fixtures for the backend business audit.

No production behavior is replaced. Only environment and external LLM
credentials are isolated; assertions use literal business expectations.
"""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.db import get_conn, hash_password, init_db, utc_now_iso
from backend.main import app


class AuditCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="ubnd-business-audit-")
        self.addCleanup(self.tmp.cleanup)
        self.db_path = Path(self.tmp.name) / "root.db"
        env = {k: v for k, v in os.environ.items()
               if not any(s in k for s in ("API_KEY", "LLM", "GEMINI", "GOOGLE"))}
        env.update(UBND_DB_PATH=str(self.db_path), UBND_REQUIRE_AUTH_TOKEN="1",
                   UBND_ENV="development", UBND_TRUST_CF_ACCESS="0",
                   UBND_AUTH_SECRET="audit-local-token-secret-not-for-deployment")
        self.env = patch.dict(os.environ, env, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)
        init_db(self.db_path, commune_name="Phường Kiểm Thử")
        self.personas = {
            "admin": ("super_admin", "UBND", "VP"),
            "ward": ("ward_admin", "UBND", "VP"),
            "leader": ("agency_leader", "UBND", "VP"),
            "head": ("dept_head", "UBND", "VP"),
            "clerk": ("clerk", "UBND", "VP"),
            "spec": ("specialist", "UBND", "VP"),
            "peer": ("specialist", "UBND", "VP"),
            "kt": ("specialist", "UBND", "KT"),
            "du": ("agency_leader", "DU", "DU_VP"),
            "duspec": ("specialist", "DU", "DU_VP"),
        }
        self.password_hash = hash_password("AuditFixture@2026")
        self.seed_personas(self.db_path)
        self.client = TestClient(app, raise_server_exceptions=False)
        self.addCleanup(self.client.close)
        self.tokens = {}
        for name in self.personas:
            self.tokens[name] = self.login(name)
        # Prevent cookies from making unauthenticated probes accidentally valid.
        self.client.cookies.clear()

    def seed_personas(self, db_path):
        with get_conn(db_path) as conn:
            for name, (role, agency, dept) in self.personas.items():
                conn.execute(
                    """INSERT INTO users_rbac(email, full_name, position, role,
                    rbac_role, agency_id, department_id, private_repo_access,
                    can_manage_docs, can_approve_doc_requests, can_manage_tasks,
                    password_hash, active, created_at)
                    VALUES (?, ?, 'Cán bộ kiểm thử', 'officer', ?, ?, ?, 1, ?, ?, ?, ?, 1, ?)""",
                    (self.email(name), "Cán bộ " + name, role, agency, dept,
                     int(role != "specialist"), int(role in ("super_admin", "ward_admin", "agency_leader", "dept_head")),
                     int(role != "specialist"), self.password_hash, utc_now_iso()),
                )
            conn.commit()

    def email(self, name):
        return name + "@audit.invalid"

    def login(self, name, tenant="default"):
        self.client.cookies.clear()
        res = self.client.post("/api/auth/login", json={
            "email": self.email(name), "password": "AuditFixture@2026",
            "tenant_slug": tenant,
        })
        self.assertEqual(res.status_code, 200, res.text)
        token = res.json()["token"]
        self.client.cookies.clear()
        return token

    def headers(self, who="admin", tenant="default"):
        return {"Authorization": "Bearer " + self.tokens[who], "X-Tenant-Slug": tenant}

    def req(self, method, path, who="admin", **kwargs):
        self.client.cookies.clear()
        return self.client.request(method, path, headers=self.headers(who), **kwargs)

    def row(self, table, row_id):
        # Table identifiers are test-owned constants, never API input.
        with get_conn(self.db_path) as conn:
            r = conn.execute("SELECT * FROM " + table + " WHERE id = ?", (row_id,)).fetchone()
            return dict(r) if r else None

    def incoming(self, who="clerk", **extra):
        payload = dict(doc_number="AUDIT/2026", issued_date="2026-12-01",
                       issuer="Cơ quan kiểm thử", title="Hồ sơ kiểm tra nghiệp vụ",
                       department_id="VP")
        payload.update(extra)
        res = self.req("POST", "/api/van-ban/den", who, json=payload)
        self.assertEqual(res.status_code, 201, res.text)
        return res.json()["document"]

    def task(self, who="head", **extra):
        payload = dict(title="Kiểm tra hồ sơ công vụ", assignee=self.email("spec"),
                       due_date="2026-12-20", department_id="VP")
        payload.update(extra)
        res = self.req("POST", "/api/van-ban/cong-viec", who, json=payload)
        self.assertEqual(res.status_code, 201, res.text)
        return res.json()["task"]

    def draft(self, who="spec", **extra):
        payload = dict(doc_slug="cong-van", title="Dự thảo trả lời công dân")
        payload.update(extra)
        res = self.req("POST", "/api/soan-thao/drafts", who, json=payload)
        self.assertEqual(res.status_code, 201, res.text)
        return res.json()["draft"]

    def feedback(self):
        res = self.req("POST", "/api/dieu-hanh/phan-anh", json={
            "title": "Phản ánh ô nhiễm kiểm thử", "neighborhood": "Khu phố 1",
            "department_id": "VP",
        })
        self.assertEqual(res.status_code, 201, res.text)
        return res.json()["feedback"]
