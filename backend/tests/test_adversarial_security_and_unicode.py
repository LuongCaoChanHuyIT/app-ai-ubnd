import os
import tempfile
import unicodedata
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from backend.auth import create_auth_token
from backend.db import init_db
from backend.main import app


class AdversarialSecurityAndUnicodeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.base_dir = Path(self.tmp.name)
        self.db_path = self.base_dir / "ubnd_ai.db"
        os.environ["UBND_DB_PATH"] = str(self.db_path)
        os.environ["UBND_REQUIRE_AUTH_TOKEN"] = "1"
        init_db(self.db_path, commune_name="UBND Phường Trung Tâm")
        self.client = TestClient(app)

        owner_login = self.client.post(
            "/api/auth/login",
            json={"email": "tsh.co@tshorg.vn", "password": "Ubnd@2026"},
        )
        self.assertEqual(owner_login.status_code, 200)
        self.owner_token = owner_login.json()["token"]
        self.owner_headers = {"Authorization": f"Bearer {self.owner_token}"}

        vp_login = self.client.post(
            "/api/auth/login",
            json={"email": "canbo.vp@ubnd.vn", "password": "Ubnd@2026"},
        )
        self.assertEqual(vp_login.status_code, 200)
        self.vp_token = vp_login.json()["token"]
        self.vp_user_id = vp_login.json()["user"]["id"]
        self.vp_headers = {"Authorization": f"Bearer {self.vp_token}"}

    def tearDown(self) -> None:
        os.environ.pop("UBND_REQUIRE_AUTH_TOKEN", None)
        self.tmp.cleanup()

    def test_cross_tenant_token_replay_blocked_on_all_modules_and_binary_attachment_stream(
        self,
    ) -> None:
        # Attach a binary PDF to doc #1 in 'default' tenant first
        pdf_default = b"%PDF-1.4\ndefault-tenant-secret-attachment\n%%EOF"
        att_res = self.client.post(
            "/api/m04/documents/1/attachment",
            headers=self.owner_headers,
            files={"file": ("default_doc1.pdf", pdf_default, "application/pdf")},
        )
        self.assertEqual(att_res.status_code, 200)

        clone_res = self.client.post(
            "/api/m07/clone-tenant",
            headers=self.owner_headers,
            json={
                "commune_name": "UBND Phường Đa Kao",
                "admin_email": "admin@dakao.gov.vn",
            },
        )
        self.assertIn(clone_res.status_code, (200, 201))
        cloned_slug = clone_res.json()["slug"]
        self.assertEqual(cloned_slug, "ubnd-phuong-da-kao")

        # 1. Officer token minted for 'default' replayed against 'ubnd-phuong-da-kao' -> 403 across all endpoints
        officer_replay_headers = {
            "Authorization": f"Bearer {self.vp_token}",
            "X-Tenant-Slug": cloned_slug,
        }
        for endpoint in (
            "/api/auth/me",
            "/api/m04/documents?department_id=VP",
            "/api/m04/documents/1/file",
            "/api/m07/users",
        ):
            res = self.client.get(endpoint, headers=officer_replay_headers)
            self.assertIn(
                res.status_code,
                (401, 403),
                msg=f"Expected 401/403 on cross-tenant officer replay for {endpoint}, got {res.status_code}",
            )

        # 2. Cloned-tenant admin token replayed back against 'default' -> 403
        dakao_login = self.client.post(
            "/api/auth/login",
            json={
                "email": "admin@dakao.gov.vn",
                "password": "Ubnd@2026",
                "tenant_slug": cloned_slug,
            },
        )
        self.assertEqual(dakao_login.status_code, 200)
        dakao_tok = dakao_login.json()["token"]
        for endpoint in (
            "/api/auth/me",
            "/api/m04/documents/1/file",
            "/api/m07/users",
        ):
            res_back = self.client.get(
                endpoint,
                headers={"Authorization": f"Bearer {dakao_tok}", "X-Tenant-Slug": "default"},
            )
            self.assertIn(res_back.status_code, (401, 403))
            self.assertNotIn(b"default-tenant-secret-attachment", res_back.content)

        # 3. Binary attachment on doc #1 in 'default' does NOT bleed into 'ubnd-phuong-da-kao'
        isolated_file = self.client.get(
            "/api/m04/documents/1/file",
            headers={"Authorization": f"Bearer {dakao_tok}", "X-Tenant-Slug": cloned_slug},
        )
        self.assertEqual(isolated_file.status_code, 404)

    def test_mid_session_rbac_revocation_immediately_blocks_private_attachment_and_mutations(
        self,
    ) -> None:
        create_doc = self.client.post(
            "/api/m04/documents",
            headers=self.vp_headers,
            json={
                "doc_number": "99/BC-VP",
                "title": "Báo cáo nội bộ mật Văn phòng",
                "doc_type": "Báo cáo",
                "tier": "kho_rieng",
                "department_id": "VP",
                "issuer": "UBND Phường",
                "issued_date": "2026-11-20",
                "status": "Còn hiệu lực",
                "summary": "Tài liệu nội bộ kho riêng VP",
                "content": "Nội dung chi tiết kho riêng Văn phòng.",
            },
        )
        self.assertEqual(create_doc.status_code, 200)
        doc_id = create_doc.json()["id"]

        pdf_bytes = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF"
        attach_res = self.client.post(
            f"/api/m04/documents/{doc_id}/attachment",
            headers=self.vp_headers,
            files={"file": ("bao_cao_noi_bo.pdf", pdf_bytes, "application/pdf")},
        )
        self.assertEqual(attach_res.status_code, 200)

        stream_ok = self.client.get(
            f"/api/m04/documents/{doc_id}/file",
            headers=self.vp_headers,
        )
        self.assertEqual(stream_ok.status_code, 200)
        self.assertEqual(stream_ok.content, pdf_bytes)

        # Revoke private_repo_access -> immediate 403 on binary stream
        revoke_priv = self.client.patch(
            f"/api/m07/users/{self.vp_user_id}",
            headers=self.owner_headers,
            json={"private_repo_access": False},
        )
        self.assertEqual(revoke_priv.status_code, 200)

        stream_denied = self.client.get(
            f"/api/m04/documents/{doc_id}/file",
            headers=self.vp_headers,
        )
        self.assertEqual(stream_denied.status_code, 403)
        self.assertNotIn(b"%PDF-1.4", stream_denied.content)

        # Revoke active=False -> immediate 403/401 even with unexpired Bearer token
        revoke_active = self.client.patch(
            f"/api/m07/users/{self.vp_user_id}",
            headers=self.owner_headers,
            json={"active": False},
        )
        self.assertEqual(revoke_active.status_code, 200)

        me_revoked = self.client.get("/api/auth/me", headers=self.vp_headers)
        self.assertIn(me_revoked.status_code, (401, 403))

    def test_nfd_decomposed_vietnamese_queries_match_identically_to_nfc_in_m04_and_m01(
        self,
    ) -> None:
        cases = [
            ("VP", "Nghị định 30 công tác văn thư"),
            ("NNMT", "Luật Đất đai hòa giải"),
            ("VP", "thẩm quyền hộ tịch chứng thực"),
        ]
        for dept, nfc_query in cases:
            nfd_query = unicodedata.normalize("NFD", nfc_query)
            self.assertNotEqual(nfc_query, nfd_query)

            nfc_docs = self.client.get(
                "/api/m04/documents",
                params={"department_id": dept, "q": nfc_query},
                headers=self.owner_headers,
            ).json()["documents"]
            nfd_docs = self.client.get(
                "/api/m04/documents",
                params={"department_id": dept, "q": nfd_query},
                headers=self.owner_headers,
            ).json()["documents"]

            self.assertGreaterEqual(len(nfc_docs), 1, msg=f"NFC empty for {nfc_query}")
            self.assertEqual(
                [d["id"] for d in nfd_docs],
                [d["id"] for d in nfc_docs],
                msg=f"NFD mismatch for {nfc_query!r}: NFD={[d['doc_number'] for d in nfd_docs]} vs NFC={[d['doc_number'] for d in nfc_docs]}",
            )

            m01_nfc = self.client.post(
                "/api/m01/chat",
                headers=self.owner_headers,
                json={
                    "session_id": f"s-nfc-{dept}",
                    "department_id": dept,
                    "mode": "nghiep_vu",
                    "message": nfc_query,
                },
            ).json()["reply"]["citations"]
            m01_nfd = self.client.post(
                "/api/m01/chat",
                headers=self.owner_headers,
                json={
                    "session_id": f"s-nfd-{dept}",
                    "department_id": dept,
                    "mode": "nghiep_vu",
                    "message": nfd_query,
                },
            ).json()["reply"]["citations"]
            self.assertEqual(
                [c["doc_number"] for c in m01_nfd],
                [c["doc_number"] for c in m01_nfc],
            )

    def test_upload_rejects_null_bytes_path_traversal_filenames_and_corrupt_docx_zip(
        self,
    ) -> None:
        # 1. Null-byte filename injection ("malware.exe\x00.pdf") MUST be rejected with 400
        null_res = self.client.post(
            "/api/m05/sessions/s-sec-1/upload?department_id=VP",
            headers=self.owner_headers,
            files={"file": ("malware.exe\x00.pdf", b"MZ-fake", "application/pdf")},
        )
        self.assertEqual(null_res.status_code, 400)

        # 2. Disguised .exe with PDF MIME type MUST be rejected with 400
        exe_res = self.client.post(
            "/api/m05/sessions/s-sec-1/upload?department_id=VP",
            headers=self.owner_headers,
            files={"file": ("trojan.exe", b"%PDF-1.4 fake", "application/pdf")},
        )
        self.assertEqual(exe_res.status_code, 400)

        # 3. Path traversal filename "../../etc/passwd.txt" is stripped to basename safely
        trav_res = self.client.post(
            "/api/m05/sessions/s-sec-1/upload?department_id=VP",
            headers=self.owner_headers,
            files={"file": ("../../etc/passwd.txt", "Nội dung kiểm thử".encode("utf-8"), "text/plain")},
        )
        self.assertEqual(trav_res.status_code, 200)
        uploaded_names = [f["filename"] for f in trav_res.json()["files"]]
        self.assertEqual(uploaded_names, ["passwd.txt"])

        # 4. Corrupt DOCX zip bytes never cause HTTP 500
        corrupt_docx = self.client.post(
            "/api/m05/sessions/s-sec-1/upload?department_id=VP",
            headers=self.owner_headers,
            files={
                "file": (
                    "broken.docx",
                    b"PK\x03\x04corrupted-zip-stream",
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
            },
        )
        self.assertIn(corrupt_docx.status_code, (200, 400))
        self.assertNotEqual(corrupt_docx.status_code, 500)


if __name__ == "__main__":
    unittest.main()
