import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
SPLIT_SCRIPT = REPO_ROOT / "deploy" / "scripts" / "split-and-push-repos.sh"


@unittest.skipUnless(SPLIT_SCRIPT.is_file(), "Monorepo split CI test runs only in monorepo root")
class Wave28StandaloneCiAndCleanBuildTests(unittest.TestCase):
    def test_clean_exported_frontend_runs_ssr_tests_without_preexisting_build_and_backend_runs_wave_tests(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "exported"
            exp = subprocess.run(
                ["bash", str(SPLIT_SCRIPT), "--export-only", str(out_dir)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(exp.returncode, 0, msg=exp.stderr)

            fe_root = out_dir / "ubnd-ai-frontend"
            be_root = out_dir / "ubnd-ai-backend"
            self.assertFalse((fe_root / "build").exists(), "Exported frontend must start without build/")

            # Link node_modules to simulate fresh `git checkout && npm ci` before `npm test`
            (fe_root / "node_modules").symlink_to(REPO_ROOT / "app" / "node_modules")

            fe_test = subprocess.run(
                ["node", "--test", "tests/ssr-loaders-and-revalidation.test.ts"],
                cwd=str(fe_root),
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(
                fe_test.returncode,
                0,
                msg=f"Clean-checkout frontend npm test failed before npm run build:\n{fe_test.stdout}\n{fe_test.stderr}",
            )

            # Verify standalone exported backend runs wave tests cleanly with 0 ResourceWarning
            be_env = os.environ.copy()
            be_env["PYTHONPATH"] = str(be_root)
            be_env["PYTHONWARNINGS"] = "error::ResourceWarning"
            be_test = subprocess.run(
                [
                    sys.executable,
                    "-W",
                    "error::ResourceWarning",
                    "-m",
                    "unittest",
                    "backend/tests/test_wave14_audit_secret_redaction_and_sqlite_backup.py",
                    "backend/tests/test_wave16_pdf_zlib_bomb_and_bom_encoding.py",
                    "backend/tests/test_wave20_attachment_nosniff_and_source_url.py",
                    "backend/tests/test_wave26_shorthand_legal_doc_number_search.py",
                ],
                cwd=str(be_root),
                env=be_env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(
                be_test.returncode,
                0,
                msg=f"Standalone backend wave tests failed:\n{be_test.stdout}\n{be_test.stderr}",
            )
            self.assertNotIn("ResourceWarning", be_test.stdout + be_test.stderr)


if __name__ == "__main__":
    unittest.main()
