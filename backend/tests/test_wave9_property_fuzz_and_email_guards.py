import os
import random
import string
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from backend.db import init_db
from backend.main import app
from backend.services.legal_kb import fold_vietnamese, search_official_docs_smart
from backend.services.nd30_engine import audit_nd30_draft, sanitize_llm_nd30_body


class Wave9PropertyFuzzAndEmailGuardsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "wave9_fuzz.db"
        os.environ["UBND_DB_PATH"] = str(self.db_path)
        os.environ.pop("UBND_REQUIRE_AUTH_TOKEN", None)
        init_db(self.db_path, commune_name="UBND Phường Cẩm Lệ")
        self.client = TestClient(app)
        self.owner_headers = {"X-Actor-Email": "tsh.co@tshorg.vn"}

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_m07_user_create_and_clone_tenant_reject_malformed_emails_with_422(
        self,
    ) -> None:
        bad_emails = [
            "not-an-email",
            "missing-domain@",
            "@missing-local.vn",
            "has space@ubnd.vn",
            "no-tld@localhost",
            "double@@ubnd.vn",
        ]
        for bad in bad_emails:
            u_res = self.client.post(
                "/api/m07/users",
                headers=self.owner_headers,
                json={
                    "email": bad,
                    "full_name": "Cán bộ Kiểm thử",
                    "department_id": "VP",
                },
            )
            self.assertEqual(
                u_res.status_code,
                422,
                msg=f"Expected 422 on /api/m07/users for {bad!r}, got {u_res.status_code}",
            )

            c_res = self.client.post(
                "/api/m07/clone-tenant",
                headers=self.owner_headers,
                json={
                    "commune_name": "UBND Xã Thử Nghiệm",
                    "admin_email": bad,
                },
            )
            self.assertEqual(
                c_res.status_code,
                422,
                msg=f"Expected 422 on /api/m07/clone-tenant for {bad!r}, got {c_res.status_code}",
            )

    def test_seeded_property_fuzzing_across_vietnamese_search_nd30_auditor_and_sanitizer(
        self,
    ) -> None:
        rng = random.Random(20261132)
        vn_alphabet = (
            string.ascii_letters
            + string.digits
            + " àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđĐ"
            + "\n\t.,;:!?/-()[]{}*`#|<>~"
        )

        for i in range(60):
            length = rng.choice([0, 1, 5, 32, 180, 900])
            fuzz_str = "".join(rng.choice(vn_alphabet) for _ in range(length))

            # Property 1: fold_vietnamese is idempotent and strictly ASCII lowercase
            folded_once = fold_vietnamese(fuzz_str)
            folded_twice = fold_vietnamese(folded_once)
            self.assertEqual(folded_once, folded_twice)
            self.assertNotIn("đ", folded_once)
            self.assertNotIn("Đ", folded_once)

            # Property 2: search_official_docs_smart never raises on arbitrary strings
            dept = rng.choice(["VP", "KT", "VHXH", "NNMT"])
            docs = search_official_docs_smart(
                fuzz_str, dept, db_path=self.db_path
            )
            self.assertIsInstance(docs, list)

            # Property 3: sanitize_llm_nd30_body caps output at <= 8 lines and >= 12 chars per line
            sanitized = sanitize_llm_nd30_body(fuzz_str)
            self.assertLessEqual(len(sanitized), 8)
            self.assertTrue(all(len(ln) >= 12 for ln in sanitized))

            # Property 4: audit_nd30_draft always bounds score within [0, 100] and returns 5 criteria
            doc_type = rng.choice(
                ["Công văn", "Quyết định", "Tờ trình", "Báo cáo", "Thông báo", "Kế hoạch"]
            )
            audit = audit_nd30_draft(
                dept, doc_type, fuzz_str or "Nội dung rỗng", db_path=self.db_path
            )
            self.assertGreaterEqual(audit["score"], 0)
            self.assertLessEqual(audit["score"], 100)
            self.assertEqual(len(audit["criteria"]), 5)


if __name__ == "__main__":
    unittest.main()
