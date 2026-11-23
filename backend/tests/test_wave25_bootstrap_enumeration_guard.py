import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.db import init_db
from backend.main import app


class Wave25BootstrapEnumerationGuardTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp_dir.cleanup)
        self.db_path = Path(self.tmp_dir.name) / "wave25.db"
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

    def test_public_bootstrap_respects_ubnd_show_demo_accounts_off_identically_to_auth_accounts(self) -> None:
        for disable_val in ("0", "false", "no"):
            with self.subTest(disable_val=disable_val):
                with patch.dict(os.environ, {"UBND_SHOW_DEMO_ACCOUNTS": disable_val}, clear=False):
                    acc_res = self.client.get("/api/auth/accounts")
                    boot_res = self.client.get("/api/bootstrap")
                    self.assertEqual(acc_res.status_code, 200)
                    self.assertEqual(boot_res.status_code, 200)
                    self.assertEqual(acc_res.json()["demo_accounts"], [])
                    self.assertEqual(
                        boot_res.json()["demo_accounts"],
                        [],
                        f"/api/bootstrap leaked RBAC user accounts when UBND_SHOW_DEMO_ACCOUNTS={disable_val}!",
                    )
                    # Departments & commune metadata still work normally
                    self.assertEqual(len(boot_res.json()["departments"]), 4)


if __name__ == "__main__":
    unittest.main()
