from backend.tests.backend_audit_support import AuditCase
from backend.db import get_conn


class ExecutiveMetricsAuditTests(AuditCase):
    def clear_operational_data(self):
        with get_conn(self.db_path) as conn:
            for table in ("task_extension_requests", "tasks", "incoming_documents", "citizen_feedbacks"):
                conn.execute("DELETE FROM " + table)
            conn.commit()

    def test_satisfaction_without_surveys_is_unknown_instead_of_98_percent(self):
        self.clear_operational_data()
        res = self.req("GET", "/api/dieu-hanh/trung-tam?period=all")
        self.assertEqual(res.status_code, 200, res.text)
        kpis = {v["key"]: v for v in res.json()["north_star_kpis"]}
        self.assertIsNone(kpis["hai_long_dan"]["numeric_value"], kpis["hai_long_dan"])

    def test_sla_history_does_not_fabricate_85_percent_floor(self):
        self.clear_operational_data()
        self.task(due_date="2000-01-01")
        res = self.req("GET", "/api/dieu-hanh/trung-tam?period=all")
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()
        kpis = {v["key"]: v for v in data["north_star_kpis"]}
        self.assertEqual(kpis["ty_le_dung_han"]["numeric_value"], 0.0)
        # No historical snapshots exist in this fixture. Unknown/empty is honest;
        # an invented 85%+ series contradicts the only known all-overdue data.
        self.assertFalse(any(v["sla_pct"] >= 85 for v in data["sla_trend_30d"]),
                         data["sla_trend_30d"])

    def test_assignment_retry_does_not_orphan_first_feedback_task(self):
        fb = self.feedback()
        payload = {"assignee_email": self.email("spec"), "department_id": "VP"}
        first = self.req("POST", f"/api/dieu-hanh/phan-anh/{fb['id']}/assign", "head", json=payload)
        self.assertEqual(first.status_code, 201, first.text)
        second = self.req("POST", f"/api/dieu-hanh/phan-anh/{fb['id']}/assign", "head", json=payload)
        self.assertIn(second.status_code, (200, 409), second.text)
        self.assertEqual(self.row("citizen_feedbacks", fb["id"])["task_id"], first.json()["task"]["id"])

    def test_meeting_rejects_impossible_timestamp(self):
        res = self.req("POST", "/api/dieu-hanh/lich-hop", "leader", json={
            "title": "Lịch họp kiểm thử", "host_name": "Chủ trì kiểm thử",
            "starts_at": "2026-99-99T25:99:00"})
        self.assertIn(res.status_code, (400, 422), res.text)

    def test_notification_read_cannot_mark_another_users_notification(self):
        self.task()
        mine = self.req("GET", "/api/me/notifications", "spec").json()["notifications"]
        nid = mine[0]["id"]
        self.req("POST", f"/api/me/notifications/{nid}/read", "peer")
        self.assertEqual(self.row("notifications", nid)["is_read"], 0)
