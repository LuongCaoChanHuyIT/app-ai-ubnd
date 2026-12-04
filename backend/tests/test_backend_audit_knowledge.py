from backend.tests.backend_audit_support import AuditCase
from backend.db import get_conn, utc_now_iso
from backend.services.legal_kb import search_official_docs_smart


class KnowledgeAuditTests(AuditCase):
    def add_doc(self, number, **extra):
        values = dict(doc_number=number, title="Hồ sơ quy tắc audit", doc_type="Quyết định",
                      tier="kho_rieng", department_id="VP", issuer="UBND",
                      issued_date="2026-01-01", status="con_hieu_luc", summary="audit",
                      content="Nội dung chính sách audit", created_at=utc_now_iso(),
                      agency_id="UBND", validity_status="con_hieu_luc",
                      effective_date="2026-01-01", expiry_date="")
        values.update(extra)
        with get_conn(self.db_path) as conn:
            keys = list(values)
            cur = conn.execute("INSERT INTO official_documents (" + ",".join(keys) +
                               ") VALUES (" + ",".join("?" for _ in keys) + ")",
                               [values[k] for k in keys])
            conn.commit()
            return cur.lastrowid

    def test_search_excludes_expired_by_date_even_if_status_is_stale(self):
        doc_id = self.add_doc("AUDIT-EXPIRED", expiry_date="2020-01-01")
        result = search_official_docs_smart("", "VP", db_path=self.db_path, agency_id="UBND")
        self.assertNotIn(doc_id, [doc["id"] for doc in result])

    def test_search_excludes_not_yet_effective_documents(self):
        doc_id = self.add_doc("AUDIT-FUTURE", effective_date="2099-01-01")
        result = search_official_docs_smart("", "VP", db_path=self.db_path, agency_id="UBND")
        self.assertNotIn(doc_id, [doc["id"] for doc in result])

    def test_search_excludes_flagged_expired_and_other_agency_private_docs(self):
        expired = self.add_doc("AUDIT-FLAGGED", validity_status="het_hieu_luc")
        foreign = self.add_doc("AUDIT-FOREIGN", agency_id="DU")
        ids = [d["id"] for d in search_official_docs_smart(
            "", "VP", db_path=self.db_path, agency_id="UBND")]
        self.assertNotIn(expired, ids)
        self.assertNotIn(foreign, ids)

    def test_legacy_m04_detail_does_not_leak_other_agency_private_content(self):
        doc_id = self.add_doc("AUDIT-MTTQ-PRIVATE", agency_id="UBMTTQ",
                              content="AUDIT_FOREIGN_PRIVATE_MARKER")
        detail = self.req("GET", f"/api/m04/documents/{doc_id}", "spec")
        self.assertEqual(detail.status_code, 403, detail.text)

    def test_legacy_m04_list_does_not_leak_other_agency_private_content(self):
        self.add_doc("AUDIT-MTTQ-PRIVATE", agency_id="UBMTTQ",
                     content="AUDIT_FOREIGN_PRIVATE_MARKER")
        listing = self.req("GET", "/api/m04/documents?department_id=VP", "spec")
        self.assertEqual(listing.status_code, 200, listing.text)
        self.assertNotIn("AUDIT_FOREIGN_PRIVATE_MARKER", listing.text)

    def test_legacy_m04_detail_denies_confidential_doc_to_unassigned_specialist(self):
        doc_id = self.add_doc("AUDIT-CLASSIFIED", security_level="mat",
                              content="AUDIT_CLASSIFIED_DOCUMENT_BODY")
        detail = self.req("GET", f"/api/m04/documents/{doc_id}", "spec")
        self.assertEqual(detail.status_code, 403, detail.text)

    def test_legacy_m04_cannot_edit_private_document_of_other_agency(self):
        doc_id = self.add_doc("AUDIT-MTTQ-PRIVATE-WRITE", agency_id="UBMTTQ")
        res = self.req("PATCH", f"/api/m04/documents/{doc_id}", "spec",
                       json={"title": "Ghi đè văn bản cơ quan khác"})
        self.assertEqual(res.status_code, 403, res.text)
