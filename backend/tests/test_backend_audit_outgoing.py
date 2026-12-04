from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch

from backend.tests.backend_audit_support import AuditCase
from backend.db import get_conn
from backend.routers import dispatches_and_tasks


class OutgoingAuditTests(AuditCase):
    def test_publish_again_cannot_overwrite_an_issued_outgoing_document(self):
        draft = self.draft()
        publish = self.req("POST", f"/api/soan-thao/drafts/{draft['id']}/publish-outgoing", "spec")
        self.assertEqual(publish.status_code, 200, publish.text)
        out = publish.json()["outgoing_document"]
        issued = self.req("PATCH", f"/api/van-ban/di/{out['id']}", "leader",
                          json={"issue_number": "991/UBND-VP", "status": "hoan_thanh"})
        self.assertEqual(issued.status_code, 200, issued.text)
        content = self.row("outgoing_documents", out["id"])["content"]
        edit = self.req("PATCH", f"/api/soan-thao/drafts/{draft['id']}", "spec",
                        json={"content": "Nội dung mới sau khi đã phát hành"})
        # An implementation may either block the edit or retain a separate draft.
        self.assertIn(edit.status_code, (200, 403, 409))
        again = self.req("POST", f"/api/soan-thao/drafts/{draft['id']}/publish-outgoing", "spec")
        self.assertIn(again.status_code, (403, 409), again.text)
        self.assertEqual(self.row("outgoing_documents", out["id"])["content"], content)

    def test_cross_agency_incoming_link_cannot_be_used_to_close_foreign_document(self):
        foreign = self.incoming("du", department_id="DU_VP")
        res = self.req("POST", "/api/van-ban/di", "clerk", json={
            "title": "Phúc đáp liên kết không được phép", "status": "hoan_thanh",
            "incoming_doc_id": foreign["id"], "department_id": "VP",
            "issue_number": "992/UBND-VP"})
        state = self.row("incoming_documents", foreign["id"])["status"]
        self.assertTrue(res.status_code in (400, 403, 404, 422) and state == "tiep_nhan",
                        {"status": res.status_code, "foreign_incoming_status": state})

    def test_outgoing_cannot_skip_approval_and_issue_without_number(self):
        res = self.req("POST", "/api/van-ban/di", "clerk", json={
            "title": "Văn bản chưa trình duyệt", "status": "hoan_thanh"})
        self.assertIn(res.status_code, (400, 403, 409, 422), res.text)

    def test_duplicate_issue_number_is_atomic_under_concurrent_requests(self):
        barrier = Barrier(2)
        original = dispatches_and_tasks._assert_unique_outgoing_issue_number
        def checked_then_wait(*args, **kwargs):
            result = original(*args, **kwargs)
            barrier.wait(timeout=10)
            return result
        headers = self.headers("clerk")
        def issue(_):
            # Independent clients avoid a shared cookie jar.
            from fastapi.testclient import TestClient
            from backend.main import app
            with TestClient(app, raise_server_exceptions=False) as client:
                return client.post("/api/van-ban/di", headers=headers, json={
                    "title": "Cấp cùng số đồng thời", "issue_number": "993/UBND-VP"}).status_code
        with patch.object(dispatches_and_tasks, "_assert_unique_outgoing_issue_number", checked_then_wait):
            with ThreadPoolExecutor(max_workers=2) as executor:
                statuses = list(executor.map(issue, range(2)))
        with get_conn(self.db_path) as conn:
            count = conn.execute("SELECT COUNT(*) FROM outgoing_documents WHERE issue_number='993/UBND-VP'").fetchone()[0]
        self.assertEqual(count, 1, {"statuses": statuses, "duplicates": count})
        self.assertEqual(sorted(statuses), [201, 409])

    def test_numbering_uses_issuance_year_for_drafts_created_in_previous_year(self):
        created = self.req("POST", "/api/van-ban/di", "clerk",
                           json={"title": "Nháp từ năm trước"}).json()["document"]
        with get_conn(self.db_path) as conn:
            conn.execute("UPDATE outgoing_documents SET created_at='2026-12-31T15:00:00+00:00' WHERE id=?", (created["id"],))
            conn.commit()
        # 17:30 UTC is already 00:30 on January 1 in Vietnam.
        with patch.object(dispatches_and_tasks, "utc_now_iso", return_value="2026-12-31T17:30:00+00:00"):
            issued = self.req("PATCH", f"/api/van-ban/di/{created['id']}", "leader",
                              json={"issue_number": "50/UBND-VP", "status": "hoan_thanh", "signer": "Chủ tịch"})
            self.assertEqual(issued.status_code, 200, issued.text)
            next_number = self.req("GET", "/api/van-ban/di/next-number", "clerk").json()
        self.assertEqual(next_number["year"], 2027)
        self.assertEqual(next_number["next_seq"], 51, next_number)
