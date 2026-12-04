from backend.tests.backend_audit_support import AuditCase


class EndToEndAuditTests(AuditCase):
    def test_organization_profile_and_catalog_crud_roundtrip(self):
        ward = self.req("PATCH", "/api/org/ward", "ward", json={"address": "Địa chỉ kiểm thử"})
        self.assertEqual(ward.status_code, 200, ward.text)
        self.assertEqual(ward.json()["ward"]["address"], "Địa chỉ kiểm thử")
        agency = self.req("POST", "/api/org/agencies", json={
            "code": "TEST", "short_name": "KT", "name": "Cơ quan kiểm thử"}).json()["agency"]
        aid = agency["id"]
        updated = self.req("PATCH", f"/api/org/agencies/{aid}", json={"name": "Cơ quan đã cập nhật"})
        self.assertEqual(updated.json()["agency"]["name"], "Cơ quan đã cập nhật")
        agencies = self.req("GET", "/api/org/agencies").json()["agencies"]
        self.assertTrue(any(a["id"] == aid for a in agencies))
        self.assertEqual(self.req("DELETE", f"/api/org/agencies/{aid}").status_code, 200)
        self.assertFalse(any(a["id"] == aid for a in self.req("GET", "/api/org/agencies").json()["agencies"]))
        dept = self.req("POST", "/api/org/departments", json={
            "id": "AUDIT", "code": "AUDIT", "name": "Phòng kiểm thử", "agency_id": "UBND"})
        self.assertEqual(dept.status_code, 201, dept.text)
        field = self.req("POST", "/api/org/fields", json={
            "code": "AUDIT", "name": "Lĩnh vực kiểm thử", "department_id": "AUDIT"})
        self.assertEqual(field.status_code, 201, field.text)
        patched = self.req("PATCH", "/api/org/fields/AUDIT", json={"name": "Lĩnh vực đã sửa"})
        self.assertEqual(patched.json()["field"]["name"], "Lĩnh vực đã sửa")
        self.assertEqual(self.req("DELETE", "/api/org/fields/AUDIT").status_code, 200)
        self.assertFalse(any(f["code"] == "AUDIT" for f in self.req("GET", "/api/org/fields").json()["fields"]))
        self.assertEqual(self.req("GET", "/api/departments", "spec").status_code, 200)
        self.assertEqual(self.req("GET", "/api/me/profile", "spec").status_code, 200)
        bot = self.req("PATCH", "/api/org/integrations/bot", json={
            "telegram_bot_name": "AUDIT_BOT", "zalo_oa_name": "Kiểm thử", "webhook_enabled": False})
        self.assertEqual(bot.status_code, 200, bot.text)
        self.assertEqual(self.req("GET", "/api/org/integrations").json()["bot"]["telegram_bot_name"], "AUDIT_BOT")
        self.assertEqual(self.req("GET", "/api/dieu-hanh/lich-hop").status_code, 200)

    def test_remaining_document_and_knowledge_crud_roundtrip(self):
        draft = self.draft()
        did = draft["id"]
        self.assertEqual(self.req("GET", f"/api/soan-thao/drafts/{did}", "spec").json()["draft"]["id"], did)
        self.assertEqual(self.req("DELETE", f"/api/soan-thao/drafts/{did}", "spec").status_code, 200)
        self.assertEqual(self.req("GET", f"/api/soan-thao/drafts/{did}", "spec").status_code, 404)
        conv = self.req("POST", "/api/ai/conversations", "spec", json={"title": "Tên gốc"}).json()["conversation"]
        cid = conv["public_id"]
        self.addCleanup(lambda: self.req("DELETE", f"/api/ai/conversations/{cid}", "spec"))
        renamed = self.req("PATCH", f"/api/ai/conversations/{cid}", "spec", json={"title": "Tên đã sửa"})
        self.assertEqual(renamed.status_code, 200, renamed.text)
        self.assertEqual(self.req("GET", f"/api/ai/conversations/{cid}", "spec").json()["conversation"]["title"], "Tên đã sửa")
        uploaded = self.req("POST", f"/api/ai/conversations/{cid}/files", "spec",
                            files={"file": ("audit.txt", b"Audit source", "text/plain")})
        self.assertEqual(uploaded.status_code, 201, uploaded.text)
        fid = uploaded.json()["files"][0]["id"]
        self.assertEqual(self.req("DELETE", f"/api/ai/conversations/{cid}/files/{fid}", "spec").status_code, 200)
        self.assertEqual(self.req("GET", f"/api/ai/conversations/{cid}", "spec").json()["files"], [])
        nb = self.req("POST", "/api/ai/notebooks", "spec", json={"title": "Sổ tay kiểm thử"}).json()["notebook"]
        self.addCleanup(lambda: self.req("DELETE", f"/api/ai/notebooks/{nb['id']}", "spec"))
        self.assertEqual(self.req("PATCH", f"/api/ai/notebooks/{nb['id']}", "spec",
                                 json={"title": "Sổ tay đã sửa"}).status_code, 200)
        folder = self.req("POST", "/api/kb/folders", "head", json={"name": "Thư mục kiểm thử"})
        self.assertEqual(folder.status_code, 201, folder.text)
        folders = self.req("GET", "/api/kb/folders", "head").json()["folders"]
        self.assertTrue(any(f["id"] == folder.json()["folder"]["id"] for f in folders))
        self.assertEqual(self.req("GET", "/api/kb/documents", "head").status_code, 200)
        self.task()
        self.assertEqual(self.req("POST", "/api/me/notifications/read-all", "spec").status_code, 200)
        self.assertEqual(self.req("GET", "/api/me/notifications", "spec").json()["unread_count"], 0)

    def test_intake_assignment_work_approval_draft_publication_and_notification_chain(self):
        doc = self.incoming()
        assigned = self.req("POST", f"/api/van-ban/den/{doc['id']}/assign", "head",
                            json={"assignee_email": self.email("spec"), "department_id": "VP"})
        self.assertEqual(assigned.status_code, 201, assigned.text)
        tid = assigned.json()["task"]["id"]
        for who, stage in (("spec", "dang_xu_ly"), ("spec", "cho_duyet"), ("head", "da_xong")):
            res = self.req("PATCH", f"/api/van-ban/cong-viec/{tid}", who,
                           json={"workflow_stage": stage})
            self.assertEqual(res.status_code, 200, res.text)
        draft = self.draft(incoming_doc_id=doc["id"], task_id=tid)
        published = self.req("POST", f"/api/soan-thao/drafts/{draft['id']}/publish-outgoing", "spec")
        self.assertEqual(published.status_code, 200, published.text)
        oid = published.json()["outgoing_document"]["id"]
        issued = self.req("PATCH", f"/api/van-ban/di/{oid}", "leader",
                          json={"issue_number": "999/UBND-VP", "status": "hoan_thanh"})
        self.assertEqual(issued.status_code, 200, issued.text)
        self.assertEqual(self.row("incoming_documents", doc["id"])["status"], "da_xu_ly")
        self.assertEqual(self.row("tasks", tid)["workflow_stage"], "da_xong")
        self.assertEqual(self.row("tasks", tid)["progress"], 100)
        self.assertIn("999/UBND-VP", self.row("outgoing_documents", oid)["content"])
        notifications = self.req("GET", "/api/me/notifications", "spec").json()
        self.assertGreater(notifications["unread_count"], 0)
