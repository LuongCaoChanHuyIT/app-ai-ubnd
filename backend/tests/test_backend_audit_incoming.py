from backend.tests.backend_audit_support import AuditCase


class IncomingAuditTests(AuditCase):
    def test_unknown_assignee_is_rejected_without_creating_task(self):
        doc = self.incoming()
        res = self.req("POST", f"/api/van-ban/den/{doc['id']}/assign", "head",
                       json={"assignee_email": "missing@audit.invalid", "department_id": "VP"})
        self.assertIn(res.status_code, (400, 404, 422), res.text)
        self.assertEqual(self.row("incoming_documents", doc["id"])["status"], "tiep_nhan")

    def test_explicit_cross_agency_assignment_grants_access_only_to_assignee(self):
        doc = self.incoming()
        res = self.req("POST", f"/api/van-ban/den/{doc['id']}/assign", "head",
                       json={"assignee_email": self.email("duspec"), "department_id": "DU_VP"})
        # The shared access helper explicitly permits named cross-agency assignment.
        # Characterize this existing exception; record the policy decision separately.
        self.assertEqual(res.status_code, 201, res.text)
        self.assertEqual(self.req("GET", f"/api/van-ban/den/{doc['id']}", "duspec").status_code, 200)
        self.assertEqual(self.req("GET", f"/api/van-ban/den/{doc['id']}", "peer").status_code, 403)

    def test_recalled_incoming_cannot_be_assigned(self):
        doc = self.incoming()
        self.assertEqual(self.req("PATCH", f"/api/van-ban/den/{doc['id']}", "head",
                                 json={"status": "thu_hoi"}).status_code, 200)
        res = self.req("POST", f"/api/van-ban/den/{doc['id']}/assign", "head",
                       json={"assignee_email": self.email("spec")})
        self.assertEqual(res.status_code, 409)

    def test_two_children_close_parent_only_after_both_are_approved(self):
        doc = self.incoming()
        a = self.task(incoming_doc_id=doc["id"])
        b = self.task(incoming_doc_id=doc["id"])
        self.req("PATCH", f"/api/van-ban/cong-viec/{a['id']}", "head",
                 json={"workflow_stage": "da_xong"})
        self.assertNotEqual(self.row("incoming_documents", doc["id"])["status"], "da_xu_ly")
        self.req("PATCH", f"/api/van-ban/cong-viec/{b['id']}", "head",
                 json={"workflow_stage": "da_xong"})
        self.assertEqual(self.row("incoming_documents", doc["id"])["status"], "da_xu_ly")
