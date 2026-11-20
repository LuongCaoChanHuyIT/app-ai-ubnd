import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.db import init_db
from backend.main import app
from backend.services.llm_gateway import (
    GEMINI_MODEL_CASCADE,
    generate_llm_text,
    normalize_gemini_model,
    scrub_secrets,
)


class GeminiLlmGatewayTask1Tests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.base_dir = Path(self.tmp.name)
        self.db_path = self.base_dir / "main.db"
        self._old_env = {
            k: os.environ.get(k)
            for k in ("UBND_DB_PATH", "GEMINI_API_KEY", "GOOGLE_API_KEY", "GEMINI_MODEL", "LLM_API_KEY")
        }
        os.environ["UBND_DB_PATH"] = str(self.db_path)
        for k in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "GEMINI_MODEL", "LLM_API_KEY"):
            os.environ.pop(k, None)
        init_db()
        self.client = TestClient(app, headers={"X-Actor-Email": "tsh.co@tshorg.vn"})

    def tearDown(self) -> None:
        for k, v in self._old_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def test_deprecated_gemini_model_names_normalize_to_gemini_4_hydrogen(self) -> None:
        self.assertEqual(
            GEMINI_MODEL_CASCADE,
            ("gemini-4-carbon", "gemini-4-argon", "gemini-4-hydrogen", "gemini-3.5-flash-lite"),
        )
        self.assertEqual(normalize_gemini_model("gemini-2.5-pro"), "gemini-4-hydrogen")
        self.assertEqual(normalize_gemini_model("gemini-2.0-flash"), "gemini-4-hydrogen")
        self.assertEqual(normalize_gemini_model("gemini-1.5-pro-latest"), "gemini-4-hydrogen")
        self.assertEqual(normalize_gemini_model("gemini-4-carbon"), "gemini-4-carbon")

    def test_gemini_gateway_enforces_store_false_and_cascades_on_tier_quota_error(self) -> None:
        os.environ["GEMINI_API_KEY"] = "AIzaSyUnitTestKey9876543210"
        os.environ["GEMINI_MODEL"] = "gemini-4-carbon"

        calls: list[dict] = []

        class FakeInteractions:
            def create(self, **kwargs):
                calls.append(kwargs)
                if kwargs.get("model") == "gemini-4-carbon":
                    raise RuntimeError("429 RESOURCE_EXHAUSTED: Quota exceeded for gemini-4-carbon")
                return SimpleNamespace(output_text="Kết quả tham mưu từ Gemini 4 Argon.")

        fake_client = SimpleNamespace(interactions=FakeInteractions())

        with patch("backend.services.llm_gateway.genai.Client", return_value=fake_client) as mock_cls:
            res = generate_llm_text(
                "Chỉ thị hệ thống UBND",
                "Phân tích thẩm quyền Chủ tịch UBND cấp xã",
                temperature=0.15,
                db_path=self.db_path,
            )

        mock_cls.assert_called_once_with(api_key="AIzaSyUnitTestKey9876543210")
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0]["model"], "gemini-4-carbon")
        self.assertIs(calls[0]["store"], False)
        self.assertEqual(calls[1]["model"], "gemini-4-argon")
        self.assertIs(calls[1]["store"], False)
        self.assertEqual(calls[1]["system_instruction"], "Chỉ thị hệ thống UBND")
        self.assertEqual(calls[1]["generation_config"], {"temperature": 0.15})
        self.assertEqual(res.text, "Kết quả tham mưu từ Gemini 4 Argon.")
        self.assertEqual(res.model_used, "gemini-4-argon")
        self.assertEqual(res.provider, "google-gemini")

    def test_m07_connector_defaults_to_google_gemini_and_probe_scrubs_api_keys(self) -> None:
        # Also verify legacy untouched gpt-4o-mini row upgrades on init_db
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                UPDATE api_connectors
                SET name = 'Cổng LLM Nội bộ / OpenAI-Compatible',
                    provider = 'openai-compatible',
                    base_url = 'https://api.openai.com/v1',
                    model_name = 'gpt-4o-mini',
                    api_key = '',
                    active = 0
                """
            )
            conn.commit()
        init_db(self.db_path)

        res_list = self.client.get("/api/m07/api-connectors")
        self.assertEqual(res_list.status_code, 200)
        body = res_list.json()
        self.assertIn("supported_models", body)
        connector = body["connectors"][0]
        self.assertEqual(connector["provider"], "google-gemini")
        self.assertEqual(connector["model_name"], "gemini-4-hydrogen")
        cid = connector["id"]

        # Officer cannot probe connector
        officer_res = self.client.post(
            f"/api/m07/api-connectors/{cid}/test",
            headers={"X-Actor-Email": "canbo.kt@ubnd.vn"},
            json={"api_key": "AIzaSySecretKey1234567890ABCD"},
        )
        self.assertEqual(officer_res.status_code, 403)

        secret_key = "AIzaSySecretKey1234567890ABCD"

        class FailingInteractions:
            def create(self, **kwargs):
                raise RuntimeError(f"403 PERMISSION_DENIED: invalid key {secret_key} on endpoint")

        fake_client = SimpleNamespace(interactions=FailingInteractions())

        with patch("backend.services.llm_gateway.genai.Client", return_value=fake_client):
            probe_res = self.client.post(
                f"/api/m07/api-connectors/{cid}/test",
                json={
                    "provider": "google-gemini",
                    "model_name": "gemini-4-hydrogen",
                    "api_key": secret_key,
                },
            )

        self.assertEqual(probe_res.status_code, 200)
        probe_body = probe_res.json()
        self.assertFalse(probe_body["ok"])
        self.assertNotIn(secret_key, str(probe_body))
        self.assertNotIn(secret_key, scrub_secrets(f"Key={secret_key}", secret_key))

        logs = self.client.get("/api/m07/audit-logs").json()["logs"]
        self.assertNotIn(secret_key, str(logs))


if __name__ == "__main__":
    unittest.main()
