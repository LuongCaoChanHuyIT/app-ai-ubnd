import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.db import DEFAULT_DEMO_PASSWORD, init_db
from backend.main import app


class Wave24LogoutCookieHygieneTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp_dir.cleanup)
        self.db_path = Path(self.tmp_dir.name) / "wave24.db"
        self.prev_db_env = os.environ.get("UBND_DB_PATH")
        os.environ["UBND_DB_PATH"] = str(self.db_path)
        init_db(self.db_path)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def tearDown(self) -> None:
        if self.prev_db_env is None:
            os.environ.pop("UBND_DB_PATH", None)
        else:
            os.environ["UBND_DB_PATH"] = self.prev_db_env

    def test_logout_clears_all_three_session_cookies_and_honors_production_secure_flag(self) -> None:
        with patch.dict(os.environ, {"UBND_ENV": "production"}, clear=False):
            login = self.client.post(
                "/api/auth/login",
                json={"email": "tsh.co@tshorg.vn", "password": DEFAULT_DEMO_PASSWORD},
            )
            self.assertEqual(login.status_code, 200)
            token = login.json()["token"]

            logout = self.client.post(
                "/api/auth/logout",
                headers={"Authorization": f"Bearer {token}"},
            )
            self.assertEqual(logout.status_code, 200)
            set_cookie_list = logout.headers.get_list("set-cookie")
            joined = "\n".join(set_cookie_list)
            for cookie_name in ("ubnd_auth_token=", "ubnd_actor_email=", "ubnd_tenant_slug="):
                self.assertIn(cookie_name, joined, f"Logout failed to clear {cookie_name}")
            for hdr in set_cookie_list:
                self.assertIn("Max-Age=0", hdr)
                self.assertIn("Secure", hdr)


if __name__ == "__main__":
    unittest.main()
