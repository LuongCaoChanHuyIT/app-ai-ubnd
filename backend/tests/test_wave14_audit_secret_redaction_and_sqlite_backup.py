import contextlib
import os
import sqlite3
import subprocess
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from backend.db import DEFAULT_DEMO_PASSWORD, init_db
from backend.main import app


REPO_ROOT = Path(__file__).resolve().parents[2]
BACKUP_SCRIPT = REPO_ROOT / "deploy" / "scripts" / "backup-sqlite.sh"


class Wave14AuditSecretRedactionAndSqliteBackupTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp_dir.cleanup)
        self.data_dir = Path(self.tmp_dir.name) / "data"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.data_dir / "ubnd_ai.db"

        self.prev_db_env = os.environ.get("UBND_DB_PATH")
        os.environ["UBND_DB_PATH"] = str(self.db_path)
        os.environ.pop("GEMINI_API_KEY", None)

        init_db(self.db_path, commune_name="UBND Phường Trung Tâm")
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

        owner_login = self.client.post(
            "/api/auth/login",
            json={"email": "tsh.co@tshorg.vn", "password": DEFAULT_DEMO_PASSWORD},
        )
        self.assertEqual(owner_login.status_code, 200)
        self.owner_headers = {
            "Authorization": f"Bearer {owner_login.json()['token']}",
            "X-Actor-Email": "tsh.co@tshorg.vn",
            "X-Tenant-Slug": "default",
        }

    def tearDown(self) -> None:
        if self.prev_db_env is None:
            os.environ.pop("UBND_DB_PATH", None)
        else:
            os.environ["UBND_DB_PATH"] = self.prev_db_env

    def test_audit_logs_never_persist_raw_api_keys_bearer_tokens_or_passwords(self) -> None:
        gemini_leak = "AIzaSyD9876543210SecretKeyLeakTest"
        openai_leak = "sk-proj-SecretOpenAiKey987654321"
        bearer_leak = "eyJhbGciOiJIUzI1NiJ9.supersecretpayload.signature"
        query_key_leak = "my_raw_url_secret_999"

        r1 = self.client.post(
            "/api/m01/chat",
            headers=self.owner_headers,
            json={
                "session_id": "sess-sec-14",
                "department_id": "VP",
                "mode": "nghiep_vu",
                "message": f"Kiểm tra cấu hình {gemini_leak} và {openai_leak} theo Nghị định 30",
            },
        )
        self.assertEqual(r1.status_code, 200)

        r2 = self.client.post(
            "/api/m02/analyze",
            headers=self.owner_headers,
            json={
                "department_id": "KT",
                "topic": f"Thử nghiệm Bearer {bearer_leak} và ?key={query_key_leak}",
                "context": "Kiểm thử rò rỉ khóa bí mật vào audit_logs",
            },
        )
        self.assertEqual(r2.status_code, 200)

        r3 = self.client.post(
            "/api/m06/tasks",
            headers=self.owner_headers,
            json={
                "title": f"Rà soát khóa {gemini_leak} password=PlainPass!2026",
                "description": "Không được ghi khóa thật vào bảng audit_logs",
                "department_id": "VP",
                "assignee": "Nguyễn Văn An",
                "due_date": "2026-12-01",
                "priority": "cao",
                "ref_doc_number": "30/2020/NĐ-CP",
            },
        )
        self.assertEqual(r3.status_code, 200)

        logs_res = self.client.get("/api/m07/audit-logs?limit=50", headers=self.owner_headers)
        self.assertEqual(logs_res.status_code, 200)
        combined_details = "\n".join(item["detail"] for item in logs_res.json()["logs"])

        for secret in (gemini_leak, openai_leak, bearer_leak, query_key_leak, "PlainPass!2026"):
            self.assertNotIn(
                secret,
                combined_details,
                f"Raw secret leaked into audit_logs.detail: {secret}",
            )
        self.assertIn("REDACTED", combined_details)

    def test_cross_tenant_officer_logout_cannot_spoof_default_tenant_audit_log(self) -> None:
        clone_res = self.client.post(
            "/api/m07/clone-tenant",
            headers=self.owner_headers,
            json={
                "commune_name": "UBND Phường Đa Kao",
                "admin_email": "admin@dakao.gov.vn",
            },
        )
        self.assertEqual(clone_res.status_code, 200)
        cloned_slug = clone_res.json()["slug"]

        # Officer logs into cloned tenant (same email exists in default tenant)
        cloned_login = self.client.post(
            "/api/auth/login",
            json={
                "email": "canbo.vp@ubnd.vn",
                "password": DEFAULT_DEMO_PASSWORD,
                "tenant_slug": cloned_slug,
            },
        )
        self.assertEqual(cloned_login.status_code, 200)
        cloned_officer_token = cloned_login.json()["token"]

        # Count USER_LOGOUT entries in default tenant before cross-tenant spoof attempt
        before_logs = self.client.get("/api/m07/audit-logs?limit=100", headers=self.owner_headers).json()["logs"]
        before_default_logouts = [
            row for row in before_logs if row["action"] == "USER_LOGOUT" and row["actor_email"] == "canbo.vp@ubnd.vn"
        ]

        # Attempt to replay cloned tenant officer token against default tenant /api/auth/logout
        spoof_logout = self.client.post(
            "/api/auth/logout",
            headers={
                "Authorization": f"Bearer {cloned_officer_token}",
                "X-Tenant-Slug": "default",
            },
        )
        self.assertEqual(spoof_logout.status_code, 200)

        after_logs = self.client.get("/api/m07/audit-logs?limit=100", headers=self.owner_headers).json()["logs"]
        after_default_logouts = [
            row for row in after_logs if row["action"] == "USER_LOGOUT" and row["actor_email"] == "canbo.vp@ubnd.vn"
        ]
        self.assertEqual(
            len(after_default_logouts),
            len(before_default_logouts),
            "Cross-tenant officer token forged a USER_LOGOUT audit log in default tenant!",
        )

    def test_online_sqlite_wal_backup_script_preserves_multi_tenant_data_and_prunes_expired_snapshots(self) -> None:
        # Clone two tenants and write custom tasks while holding an open WAL connection
        for commune, admin_mail in (
            ("UBND Phường Bến Nghé", "admin@bennghe.gov.vn"),
            ("UBND Xã Hòa Ninh", "admin@hoaninh.gov.vn"),
        ):
            res = self.client.post(
                "/api/m07/clone-tenant",
                headers=self.owner_headers,
                json={"commune_name": commune, "admin_email": admin_mail},
            )
            self.assertEqual(res.status_code, 200)

        marker_title = "Nhiệm vụ kiểm chứng sao lưu trực tuyến WAL Wave 14"
        t_res = self.client.post(
            "/api/m06/tasks",
            headers=self.owner_headers,
            json={
                "title": marker_title,
                "description": "Đảm bảo không mất frame WAL khi sao lưu nóng",
                "department_id": "VP",
                "assignee": "Lê Thị Bình",
                "due_date": "2026-12-15",
                "priority": "khan",
                "ref_doc_number": "65/2025/QH15",
            },
        )
        self.assertEqual(t_res.status_code, 200)

        backup_root = Path(self.tmp_dir.name) / "backups"
        stale_dir = backup_root / "2020-01-01_000000"
        stale_dir.mkdir(parents=True, exist_ok=True)
        (stale_dir / "old.txt").write_text("expired", encoding="utf-8")
        old_epoch = 1577836800  # 2020-01-01 UTC
        os.utime(stale_dir, (old_epoch, old_epoch))

        env = os.environ.copy()
        env["UBND_DATA_DIR"] = str(self.data_dir)
        env["UBND_BACKUP_DIR"] = str(backup_root)
        env["RETENTION_DAYS"] = "30"
        env["PYTHONWARNINGS"] = "error::ResourceWarning"

        # Keep an open reader connection on ubnd_ai.db during online backup
        with contextlib.closing(sqlite3.connect(str(self.db_path))) as live_reader:
            live_reader.execute("SELECT COUNT(*) FROM tasks").fetchone()
            proc = subprocess.run(
                ["bash", str(BACKUP_SCRIPT)],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )

        self.assertEqual(proc.returncode, 0, msg=f"Backup failed: {proc.stderr}\n{proc.stdout}")
        self.assertNotIn("ResourceWarning", proc.stderr + proc.stdout)
        self.assertFalse(stale_dir.exists(), "Expired backup directory (>30 days) was not pruned")

        snapshots = [p for p in backup_root.iterdir() if p.is_dir()]
        self.assertEqual(len(snapshots), 1)
        snap_dir = snapshots[0]
        backed_root_db = snap_dir / "ubnd_ai.db"
        self.assertTrue(backed_root_db.is_file())

        with contextlib.closing(sqlite3.connect(str(backed_root_db))) as conn:
            integrity = conn.execute("PRAGMA integrity_check;").fetchone()[0]
            self.assertEqual(integrity, "ok")
            titles = [r[0] for r in conn.execute("SELECT title FROM tasks").fetchall()]
            self.assertIn(marker_title, titles)

        backed_tenants = sorted((snap_dir / "tenants").glob("*.db"))
        self.assertEqual(len(backed_tenants), 2)
        for t_db in backed_tenants:
            with contextlib.closing(sqlite3.connect(str(t_db))) as tconn:
                self.assertEqual(tconn.execute("PRAGMA integrity_check;").fetchone()[0], "ok")

        # Invalid RETENTION_DAYS must fail fast instead of executing unsafe find
        bad_env = env.copy()
        bad_env["RETENTION_DAYS"] = "30; echo pwned"
        bad_proc = subprocess.run(
            ["bash", str(BACKUP_SCRIPT)],
            env=bad_env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(bad_proc.returncode, 0)


if __name__ == "__main__":
    unittest.main()
