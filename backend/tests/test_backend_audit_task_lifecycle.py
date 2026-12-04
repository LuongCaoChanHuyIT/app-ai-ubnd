from backend.tests.backend_audit_support import AuditCase


class TaskLifecycleAuditTests(AuditCase):
    def test_legacy_api_cannot_approve_completion_as_specialist(self):
        task = self.task()
        res = self.req("PATCH", f"/api/m06/tasks/{task['id']}", "spec",
                       json={"progress": 100})
        self.assertEqual(res.status_code, 403, res.text)
        self.assertEqual(self.row("tasks", task["id"])["progress"], 0)

    def test_specialist_cannot_complete_using_conflicting_stage_and_status(self):
        task = self.task()
        res = self.req("PATCH", f"/api/van-ban/cong-viec/{task['id']}", "spec",
                       json={"workflow_stage": "tra_lai", "status": "hoan_thanh", "progress": 100})
        self.assertIn(res.status_code, (400, 403, 409, 422), res.text)
        self.assertNotEqual(self.row("tasks", task["id"])["status"], "hoan_thanh")

    def test_new_api_rejects_specialist_direct_approval(self):
        task = self.task()
        res = self.req("PATCH", f"/api/van-ban/cong-viec/{task['id']}", "spec",
                       json={"workflow_stage": "da_xong"})
        self.assertEqual(res.status_code, 403)

    def test_redo_reopens_incoming_and_feedback(self):
        doc = self.incoming()
        task = self.task(incoming_doc_id=doc["id"])
        fb = self.feedback()
        from backend.db import get_conn
        with get_conn(self.db_path) as conn:
            conn.execute("UPDATE citizen_feedbacks SET task_id=? WHERE id=?", (task["id"], fb["id"]))
            conn.commit()
        done = self.req("PATCH", f"/api/van-ban/cong-viec/{task['id']}", "head",
                        json={"workflow_stage": "da_xong"})
        self.assertEqual(done.status_code, 200, done.text)
        self.assertEqual(self.row("incoming_documents", doc["id"])["status"], "da_xu_ly")
        self.assertEqual(self.row("citizen_feedbacks", fb["id"])["status"], "da_xu_ly")
        redo = self.req("POST", f"/api/van-ban/cong-viec/{task['id']}/redo", "head",
                        json={"points_to_fix": "Bổ sung chứng cứ xử lý hiện trường"})
        self.assertEqual(redo.status_code, 200, redo.text)
        self.assertEqual(self.row("tasks", task["id"])["workflow_stage"], "dang_xu_ly")
        self.assertEqual({
            "incoming": self.row("incoming_documents", doc["id"])["status"],
            "feedback": self.row("citizen_feedbacks", fb["id"])["status"],
        }, {"incoming": "dang_xu_ly", "feedback": "dang_xu_ly"})

    def test_specialist_cannot_bypass_extension_review_by_patching_due_date(self):
        task = self.task()
        res = self.req("PATCH", f"/api/van-ban/cong-viec/{task['id']}", "spec",
                       json={"due_date": "2027-12-20"})
        self.assertIn(res.status_code, (400, 403, 409, 422), res.text)
        self.assertEqual(self.row("tasks", task["id"])["due_date"], "2026-12-20")

    def test_extension_decision_is_not_replayed(self):
        task = self.task()
        ext = self.req("POST", f"/api/van-ban/cong-viec/{task['id']}/extensions", "spec",
                       json={"new_due_date": "2027-01-01", "reason": "Cần xác minh thêm"})
        self.assertEqual(ext.status_code, 201, ext.text)
        path = f"/api/van-ban/cong-viec/{task['id']}/extensions/{ext.json()['extension']['id']}"
        self.assertEqual(self.req("PATCH", path, "head", json={"approved": True}).status_code, 200)
        self.assertEqual(self.req("PATCH", path, "head", json={"approved": False}).status_code, 409)
        self.assertEqual(self.row("tasks", task["id"])["due_date"], "2027-01-01")

    def test_extension_cannot_be_approved_after_task_completion(self):
        task = self.task()
        ext = self.req("POST", f"/api/van-ban/cong-viec/{task['id']}/extensions", "spec",
                       json={"new_due_date": "2027-01-01", "reason": "Cần xác minh thêm"})
        self.assertEqual(ext.status_code, 201, ext.text)
        self.req("PATCH", f"/api/van-ban/cong-viec/{task['id']}", "head",
                 json={"workflow_stage": "da_xong"})
        path = f"/api/van-ban/cong-viec/{task['id']}/extensions/{ext.json()['extension']['id']}"
        res = self.req("PATCH", path, "head", json={"approved": True})
        self.assertEqual(res.status_code, 409, res.text)

    def test_concurrent_extension_decisions_are_atomic(self):
        from concurrent.futures import ThreadPoolExecutor
        from contextlib import contextmanager
        from threading import Barrier
        from unittest.mock import patch
        from backend.routers import dispatches_and_tasks
        from fastapi.testclient import TestClient
        from backend.main import app
        task = self.task()
        ext = self.req("POST", f"/api/van-ban/cong-viec/{task['id']}/extensions", "spec",
                       json={"new_due_date": "2027-01-01", "reason": "Kiểm tra duyệt cạnh tranh"})
        self.assertEqual(ext.status_code, 201, ext.text)
        eid = ext.json()["extension"]["id"]
        barrier = Barrier(2)
        original = dispatches_and_tasks.get_conn
        class PendingRead:
            def __init__(self, cursor):
                self.cursor = cursor
            def fetchone(self):
                result = self.cursor.fetchone()
                barrier.wait(timeout=10)
                return result
        class ObservedConnection:
            def __init__(self, connection):
                self.connection = connection
            def execute(self, sql, *args):
                cursor = self.connection.execute(sql, *args)
                if "SELECT * FROM task_extension_requests WHERE id = ? AND task_id = ?" in sql:
                    return PendingRead(cursor)
                return cursor
            def __getattr__(self, name):
                return getattr(self.connection, name)
        @contextmanager
        def observed_connection(*args, **kwargs):
            with original(*args, **kwargs) as conn:
                yield ObservedConnection(conn)
        def decide(who):
            with TestClient(app, raise_server_exceptions=False) as client:
                return client.patch(f"/api/van-ban/cong-viec/{task['id']}/extensions/{eid}",
                                    headers=self.headers(who),
                                    json={"approved": who == "head"}).status_code
        with patch.object(dispatches_and_tasks, "get_conn", observed_connection):
            with ThreadPoolExecutor(max_workers=2) as executor:
                statuses = list(executor.map(decide, ("head", "leader")))
        self.assertEqual(sorted(statuses), [200, 409], statuses)
