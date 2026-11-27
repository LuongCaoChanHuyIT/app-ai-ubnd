import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
LOOP_SCRIPT = REPO_ROOT / "deploy" / "scripts" / "continuous_test_loop.py"


def _load_loop_module():
    if not LOOP_SCRIPT.is_file():
        raise FileNotFoundError(f"Missing continuous loop script: {LOOP_SCRIPT}")
    spec = importlib.util.spec_from_file_location("continuous_test_loop", LOOP_SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class ContinuousLoopHarnessTests(unittest.TestCase):
    def test_format_wave_markdown_renders_pass_fail_table_and_totals(self) -> None:
        mod = _load_loop_module()
        results = [
            mod.GateStepResult(
                name="Backend Strict Unittest",
                passed=True,
                duration_sec=4.25,
                exit_code=0,
                summary="Ran 95 tests OK (0 ResourceWarning)",
            ),
            mod.GateStepResult(
                name="Frontend Node Tests",
                passed=False,
                duration_sec=1.50,
                exit_code=1,
                summary="1 test failed",
            ),
        ]
        md = mod.format_wave_markdown(
            1,
            "Baseline Gate",
            results,
            notes=["Fixed SQLite handle leak"],
        )
        self.assertIn("## Wave 1 — Baseline Gate", md)
        self.assertIn("Backend Strict Unittest", md)
        self.assertIn("PASS", md)
        self.assertIn("FAIL", md)
        self.assertIn("Fixed SQLite handle leak", md)

    def test_append_wave_log_creates_and_appends_without_clobbering_prior_waves(
        self,
    ) -> None:
        mod = _load_loop_module()
        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "QA_CONTINUOUS_LOOP_LOG.md"
            r1 = [
                mod.GateStepResult(
                    name="Backend",
                    passed=True,
                    duration_sec=1.0,
                    exit_code=0,
                    summary="OK",
                )
            ]
            mod.append_wave_log(
                log_path, mod.format_wave_markdown(1, "First Wave", r1)
            )
            mod.append_wave_log(
                log_path, mod.format_wave_markdown(2, "Second Wave", r1)
            )
            text = log_path.read_text(encoding="utf-8")
            self.assertIn("## Wave 1 — First Wave", text)
            self.assertIn("## Wave 2 — Second Wave", text)

    def test_has_resource_warning_detects_finalizer_stderr(self) -> None:
        mod = _load_loop_module()
        self.assertTrue(
            mod.has_resource_warning(
                "Exception ignored while finalizing database connection:\nResourceWarning: unclosed database"
            )
        )
        self.assertFalse(mod.has_resource_warning("Ran 95 tests in 5.1s\nOK"))


if __name__ == "__main__":
    unittest.main()
