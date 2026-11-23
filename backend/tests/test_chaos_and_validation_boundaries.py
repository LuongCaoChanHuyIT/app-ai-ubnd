import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.db import init_db
from backend.main import app


class ChaosAndValidationBoundariesTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "chaos.db"
        os.environ["UBND_DB_PATH"] = str(self.db_path)
        os.environ.pop("UBND_REQUIRE_AUTH_TOKEN", None)
        init_db(self.db_path, commune_name="UBND Phường Hải Châu")
        self.client = TestClient(app)
        self.owner_headers = {"X-Actor-Email": "tsh.co@tshorg.vn"}

    def tearDown(self) -> None:
        os.environ.pop("UBND_REQUIRE_AUTH_TOKEN", None)
        self.tmp.cleanup()

    def test_whitespace_only_strings_are_rejected_with_422_instead_of_inserting_blank_records(
        self,
    ) -> None:
        cases = [
            (
                "/api/m01/chat",
                {
                    "session_id": "   ",
                    "department_id": "VP",
                    "mode": "nghiep_vu",
                    "message": "      ",
                },
            ),
            (
                "/api/m02/analyze",
                {"department_id": "KT", "topic": "     ", "context": "   "},
            ),
            (
                "/api/m03/draft",
                {"department_id": "VP", "doc_type": "Công văn", "title": "     "},
            ),
            (
                "/api/m03/audit",
                {"department_id": "VP", "doc_type": "Công văn", "draft_text": "        "},
            ),
            (
                "/api/m04/documents",
                {
                    "doc_number": "    ",
                    "title": "     ",
                    "tier": "kho_rieng",
                    "department_id": "VP",
                    "content": "         ",
                },
            ),
            (
                "/api/m04/update-requests",
                {
                    "doc_number": "    ",
                    "title": "     ",
                    "tier": "trung_uong",
                    "department_id": "VP",
                    "reason": "       ",
                },
            ),
            (
                "/api/m06/tasks",
                {
                    "title": "     ",
                    "assignee": "    ",
                    "due_date": "          ",
                    "department_id": "VP",
                },
            ),
            (
                "/api/m07/users",
                {
                    "email": "       ",
                    "full_name": "     ",
                    "department_id": "VP",
                },
            ),
        ]
        for path, payload in cases:
            res = self.client.post(path, headers=self.owner_headers, json=payload)
            self.assertEqual(
                res.status_code,
                422,
                msg=f"Whitespace-only payload on {path} must return 422, got {res.status_code}: {res.text}",
            )

    def test_malformed_percent_encoded_cookies_and_garbage_auth_tokens_return_401_never_500(
        self,
    ) -> None:
        os.environ["UBND_REQUIRE_AUTH_TOKEN"] = "1"
        garbage_tokens = [
            "%E0%A4%A",
            ".",
            "...",
            "!!!not-base64!!!.!!!sig!!!",
            "a" * 4096 + "." + "b" * 4096,
        ]
        for bad_tok in garbage_tokens:
            res_cookie = self.client.get(
                "/api/auth/me",
                headers={
                    "Cookie": f"ubnd_auth_token={bad_tok}; ubnd_tenant_slug=%E0%A4%A; ubnd_actor_email=%E0%A4%A"
                },
            )
            self.assertIn(
                res_cookie.status_code,
                (400, 401, 404),
                msg=f"Malformed cookie {bad_tok[:20]!r} caused {res_cookie.status_code}",
            )
            self.assertNotEqual(res_cookie.status_code, 500)

            res_bearer = self.client.get(
                "/api/m04/documents?department_id=VP",
                headers={"Authorization": f"Bearer {bad_tok}"},
            )
            self.assertEqual(res_bearer.status_code, 401)

    def test_non_json_request_body_and_invalid_path_ids_return_clean_4xx(self) -> None:
        bad_json = self.client.post(
            "/api/m01/chat",
            headers={**self.owner_headers, "Content-Type": "application/json"},
            content=b'{"session_id": "s1", truncated...',
        )
        self.assertEqual(bad_json.status_code, 422)

        for bad_id in ("-1", "99999999"):
            r_doc = self.client.get(
                f"/api/m04/documents/{bad_id}", headers=self.owner_headers
            )
            self.assertEqual(r_doc.status_code, 404)
            r_file = self.client.get(
                f"/api/m04/documents/{bad_id}/file", headers=self.owner_headers
            )
            self.assertEqual(r_file.status_code, 404)
            r_task = self.client.patch(
                f"/api/m06/tasks/{bad_id}",
                headers=self.owner_headers,
                json={"progress": 50},
            )
            self.assertEqual(r_task.status_code, 404)


if __name__ == "__main__":
    unittest.main()
