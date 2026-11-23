import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from backend.db import init_db
from backend.services.llm_gateway import (
    LlmConfig,
    _call_openai_compatible_text,
    probe_llm_connector,
    resolve_active_llm_config,
)


class Wave21LlmGatewayEdgeResponsesAndEnvSsrfTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp_dir.cleanup)
        self.db_path = Path(self.tmp_dir.name) / "wave21.db"
        init_db(self.db_path)

    def test_openai_compatible_empty_choices_or_null_content_returns_none_without_crashing(self) -> None:
        cfg = LlmConfig(
            provider="openai-compatible",
            base_url="https://api.openai.com/v1",
            model_name="gpt-4o-mini",
            api_key="sk-testvalidkey123456",
        )

        for payload in (
            {"choices": []},
            {"choices": [{"message": {"role": "assistant", "content": None}}]},
            ["unexpected", "list", "root"],
        ):
            with self.subTest(payload=payload):
                mock_resp = MagicMock()
                mock_resp.status_code = 200
                mock_resp.json.return_value = payload
                with patch("backend.services.llm_gateway.httpx.post", return_value=mock_resp) as m_post:
                    out = _call_openai_compatible_text(cfg, "sys", "hello")
                    self.assertIsNone(out)
                    self.assertEqual(m_post.call_args.kwargs.get("follow_redirects"), False)

                with patch("backend.services.llm_gateway.httpx.post", return_value=mock_resp):
                    probe = probe_llm_connector(
                        provider="openai-compatible",
                        base_url="https://api.openai.com/v1",
                        model_name="gpt-4o-mini",
                        api_key="sk-testvalidkey123456",
                    )
                    self.assertFalse(probe["ok"])
                    self.assertNotIn("list index out of range", probe["detail"])
                    self.assertNotIn("NoneType", probe["detail"])

    def test_resolve_active_llm_config_blocks_ssrf_in_env_base_urls(self) -> None:
        with patch.dict(
            os.environ,
            {
                "GEMINI_API_KEY": "",
                "GOOGLE_API_KEY": "",
                "LLM_API_KEY": "sk-envkey123456789",
                "LLM_BASE_URL": "http://169.254.169.254/latest/meta-data",
            },
            clear=False,
        ):
            cfg = resolve_active_llm_config(self.db_path)
            self.assertIsNone(cfg, "Expected SSRF metadata LLM_BASE_URL env var to fail closed!")

        with patch.dict(
            os.environ,
            {
                "GEMINI_API_KEY": "AIzaSyEnvTestKey12345678",
                "GEMINI_BASE_URL": "http://metadata.google.internal/computeMetadata/v1",
            },
            clear=False,
        ):
            cfg_gem = resolve_active_llm_config(self.db_path)
            self.assertIsNone(cfg_gem, "Expected SSRF metadata GEMINI_BASE_URL env var to fail closed!")


if __name__ == "__main__":
    unittest.main()
