from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import patch

from backend.tests.backend_audit_support import AuditCase
from backend.db import get_conn
from backend.routers import ai_conversations


class AiLifecycleAuditTests(AuditCase):
    def conversation(self, sensitive=False):
        res = self.req("POST", "/api/ai/conversations", "spec",
                       json={"title": "Phiên kiểm thử", "is_sensitive": sensitive})
        self.assertEqual(res.status_code, 201, res.text)
        public_id = res.json()["conversation"]["public_id"]
        self.addCleanup(lambda: self.req("DELETE", f"/api/ai/conversations/{public_id}", "spec"))
        return public_id

    def test_private_conversation_is_not_readable_by_peer(self):
        cid = self.conversation()
        self.assertEqual(self.req("GET", f"/api/ai/conversations/{cid}", "peer").status_code, 404)

    def test_sensitive_messages_are_not_persisted_to_sqlite(self):
        cid = self.conversation(True)
        res = self.req("POST", f"/api/ai/conversations/{cid}/messages", "spec",
                       json={"message": "AUDIT_PRIVATE_BODY_991", "air_gapped": True})
        self.assertEqual(res.status_code, 200, res.text)
        with get_conn(self.db_path) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM conversations WHERE public_id=?", (cid,)).fetchone()[0], 0)
            for table, column in (("conversation_messages", "content"), ("audit_logs", "detail")):
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM " + table + " WHERE " + column + " LIKE '%AUDIT_PRIVATE_BODY_991%'").fetchone()[0], 0)

    def test_airgapped_drafting_does_not_invoke_llm_gateway(self):
        cid = self.conversation()
        # A cloud request while the request says air-gapped is the violation.
        def forbidden_cloud(**kwargs):
            raise AssertionError("Cloud gateway invoked in air-gapped mode")
        with patch("backend.services.ai_engine.generate_llm_text", side_effect=forbidden_cloud):
            res = self.req("POST", f"/api/ai/conversations/{cid}/messages", "spec",
                           json={"message": "Soạn công văn kiểm tra công tác văn thư", "mode": "soan_thao", "air_gapped": True})
        self.assertEqual(res.status_code, 200, res.text[:500])

    def test_cancel_retried_with_same_run_id_does_not_duplicate_messages(self):
        cid = self.conversation()
        payload = {"run_id": "run_audit_cancel_retry", "prompt": "Kiểm tra hủy trước khi run bắt đầu"}
        for _ in range(2):
            self.assertEqual(self.req("POST", f"/api/ai/conversations/{cid}/run/cancel", "spec", json=payload).status_code, 200)
        detail = self.req("GET", f"/api/ai/conversations/{cid}", "spec").json()
        self.assertEqual(len(detail["messages"]), 2, detail["messages"])

    def test_deleting_sensitive_conversation_during_send_does_not_crash_or_resurrect(self):
        cid = self.conversation(True)
        entered, resume = Event(), Event()
        original = ai_conversations.synthesize_hybrid_conversation_turn
        def paused(**kwargs):
            entered.set()
            if not resume.wait(10):
                raise RuntimeError("Audit synchronization timeout")
            return original(**kwargs)
        headers = self.headers("spec")
        def send():
            from fastapi.testclient import TestClient
            from backend.main import app
            with TestClient(app, raise_server_exceptions=False) as client:
                return client.post(f"/api/ai/conversations/{cid}/messages", headers=headers,
                                   json={"message": "Kiểm tra xóa trong khi xử lý", "air_gapped": True})
        with patch.object(ai_conversations, "synthesize_hybrid_conversation_turn", paused):
            with ThreadPoolExecutor(max_workers=1) as executor:
                future = executor.submit(send)
                try:
                    self.assertTrue(entered.wait(10))
                    self.assertEqual(self.req("DELETE", f"/api/ai/conversations/{cid}", "spec").status_code, 200)
                finally:
                    resume.set()
                response = future.result(10)
        self.assertNotEqual(response.status_code, 500, response.text)
        self.assertEqual(self.req("GET", f"/api/ai/conversations/{cid}", "spec").status_code, 404)

    def test_upload_between_10_and_25_mb_obeys_documented_default_limit(self):
        res = self.req("POST", "/api/soan-thao/extract-reference", "spec",
                       files={"file": ("audit.txt", b"a" * (11 * 1024 * 1024), "text/plain")})
        self.assertEqual(res.status_code, 200, res.text[:500])

    def test_generated_draft_uses_current_local_government_law(self):
        # Official law 72/2025/QH15 art. 51 replaced 65/2025/QH15 on 2025-06-16.
        draft = self.draft(doc_slug="quyet-dinh")
        self.assertNotIn("65/2025/QH15", draft["content"])
        self.assertIn("72/2025/QH15", draft["content"])

    def test_legacy_upload_between_10_and_25_mb_has_same_default_limit_as_new_api(self):
        self.addCleanup(lambda: self.req("DELETE", "/api/sessions/audit-large-upload?department_id=VP", "spec"))
        res = self.req("POST", "/api/m05/sessions/audit-large-upload/upload?department_id=VP", "spec",
                       files={"file": ("audit.txt", b"a" * (11 * 1024 * 1024), "text/plain")})
        self.assertEqual(res.status_code, 200, res.text[:500])

    def test_stale_run_id_cannot_cancel_a_new_active_stream(self):
        cid = self.conversation()
        entered, resume = Event(), Event()
        original = ai_conversations.synthesize_hybrid_conversation_turn
        def paused(**kwargs):
            entered.set()
            if not resume.wait(10):
                raise RuntimeError("Audit synchronization timeout")
            return original(**kwargs)
        headers = self.headers("spec")
        def stream():
            from fastapi.testclient import TestClient
            from backend.main import app
            with TestClient(app, raise_server_exceptions=False) as client:
                return client.post(f"/api/ai/conversations/{cid}/messages/stream",
                                   headers=headers, json={"message": "Kiểm tra run mới", "air_gapped": True})
        with patch.object(ai_conversations, "synthesize_hybrid_conversation_turn", paused):
            with ThreadPoolExecutor(max_workers=1) as executor:
                future = executor.submit(stream)
                try:
                    self.assertTrue(entered.wait(10))
                    cancel = self.req("POST", f"/api/ai/conversations/{cid}/run/cancel", "spec",
                                      json={"run_id": "run_previous_unrelated", "prompt": ""})
                finally:
                    resume.set()
                streamed = future.result(10)
        self.assertEqual(streamed.status_code, 200, streamed.text[:500])
        self.assertIn(cancel.status_code, (404, 409), cancel.text)
