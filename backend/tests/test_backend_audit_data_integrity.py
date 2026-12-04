from unittest.mock import patch
from contextlib import closing

from backend.tests.backend_audit_support import AuditCase
from backend.db import get_conn, init_db


class DataIntegrityAuditTests(AuditCase):
    def test_task_creation_rejects_impossible_due_date(self):
        res = self.req("POST", "/api/van-ban/cong-viec", "head", json={
            "title": "Hạn không có thật", "assignee": self.email("spec"),
            "department_id": "VP", "due_date": "2026-02-30"})
        self.assertIn(res.status_code, (400, 422), res.text)

    def test_task_creation_rejects_nonexistent_incoming_reference(self):
        res = self.req("POST", "/api/van-ban/cong-viec", "head", json={
            "title": "Liên kết không tồn tại", "assignee": self.email("spec"),
            "department_id": "VP", "due_date": "2026-12-20", "incoming_doc_id": 999999})
        self.assertIn(res.status_code, (400, 404, 422), res.text)

    def test_incoming_create_does_not_commit_business_data_then_return_500_when_audit_fails(self):
        with get_conn(self.db_path) as conn:
            before = conn.execute("SELECT COUNT(*) FROM incoming_documents").fetchone()[0]
        with patch("backend.routers.dispatches_and_tasks.log_audit", side_effect=OSError("Audit disk full")):
            res = self.req("POST", "/api/van-ban/den", "clerk", json={
                "doc_number": "AUDIT-FAIL-COMMIT", "issued_date": "2026-12-01",
                "issuer": "Cơ quan kiểm thử", "title": "Kiểm tra transaction",
                "department_id": "VP"})
        with get_conn(self.db_path) as conn:
            after = conn.execute("SELECT COUNT(*) FROM incoming_documents").fetchone()[0]
        self.assertTrue(res.status_code < 500 or after == before,
                        {"http_status": res.status_code, "committed_rows": after - before})

    def test_idempotent_init_preserves_existing_business_changes(self):
        task = self.task()
        with get_conn(self.db_path) as conn:
            conn.execute("UPDATE tasks SET title='Nội dung do cán bộ chỉnh sửa' WHERE id=?", (task["id"],))
            count = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
            conn.commit()
        init_db(self.db_path)
        init_db(self.db_path)
        with get_conn(self.db_path) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0], count)
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
        self.assertEqual(self.row("tasks", task["id"])["title"], "Nội dung do cán bộ chỉnh sửa")

    def test_upgrade_legacy_task_schema_preserves_business_record(self):
        import sqlite3
        legacy = self.db_path.parent / "legacy.db"
        with closing(sqlite3.connect(legacy)) as conn:
            conn.executescript("""
                CREATE TABLE tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL,
                    description TEXT NOT NULL, department_id TEXT NOT NULL,
                    assignee TEXT NOT NULL, due_date TEXT NOT NULL, priority TEXT NOT NULL,
                    status TEXT NOT NULL, progress INTEGER NOT NULL DEFAULT 0,
                    ref_doc_number TEXT NOT NULL DEFAULT '', reminder_count INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                INSERT INTO tasks VALUES (
                    7, 'Hồ sơ đang xử lý trước nâng cấp', 'Giữ nguyên dữ liệu', 'VP',
                    'spec@audit.invalid', '2026-12-20', 'cao', 'dang_thuc_hien',
                    40, 'LEGACY/2026', 2, '2026-10-01', '2026-10-02'
                );
            """)
            conn.commit()
        init_db(legacy)
        init_db(legacy)
        with get_conn(legacy) as conn:
            row = dict(conn.execute("SELECT * FROM tasks WHERE id=7").fetchone())
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0], 1)
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        self.assertEqual(row["title"], "Hồ sơ đang xử lý trước nâng cấp")
        self.assertEqual(row["progress"], 40)
        self.assertEqual(row["reminder_count"], 2)
        self.assertEqual(row["agency_id"], "UBND")

    def test_sqlite_backup_can_be_restored_and_read_through_authenticated_api(self):
        import os
        import sqlite3
        doc = self.incoming()
        restored = self.db_path.parent / "restored.db"
        with get_conn(self.db_path) as source:
            with closing(sqlite3.connect(restored)) as target:
                source.backup(target)
        with get_conn(restored) as conn:
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
        with patch.dict(os.environ, {"UBND_DB_PATH": str(restored)}):
            res = self.req("GET", f"/api/van-ban/den/{doc['id']}", "head")
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(res.json()["document"]["doc_number"], "AUDIT/2026")
