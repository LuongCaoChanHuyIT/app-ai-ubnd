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
    generate_llm_structured,
    generate_llm_text,
    normalize_gemini_model,
    scrub_secrets,
)
from backend.schemas import M02StructuredResponse
from backend.services.nd30_engine import sanitize_llm_nd30_body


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

        mock_cls.assert_called_once_with(
            api_key="AIzaSyUnitTestKey9876543210",
            http_options={"retry_options": {"attempts": 1}},
        )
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
        import contextlib

        # Also verify legacy untouched gpt-4o-mini row upgrades on init_db
        with contextlib.closing(sqlite3.connect(self.db_path)) as conn, conn:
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

    def test_m01_uses_gemini_with_history_and_blocks_off_topic_hallucination(self) -> None:
        os.environ["GEMINI_API_KEY"] = "AIzaSyM01Key1234567890"
        os.environ["GEMINI_MODEL"] = "gemini-4-hydrogen"

        recorded_calls: list[dict] = []

        class FakeM01Interactions:
            def create(self, **kwargs):
                recorded_calls.append(kwargs)
                return SimpleNamespace(
                    output_text="Tham mưu chi tiết theo Điều 235 Luật Đất đai 31/2024/QH15: hòa giải không quá 30 ngày."
                )

        fake_client = SimpleNamespace(interactions=FakeM01Interactions())

        with patch("backend.services.llm_gateway.genai.Client", return_value=fake_client):
            turn1 = self.client.post(
                "/api/m01/chat",
                json={
                    "session_id": "s-gemini-m01",
                    "department_id": "NNMT",
                    "mode": "nghiep_vu",
                    "message": "Thời hạn hòa giải tranh chấp đất đai tại cấp xã là bao lâu?",
                },
            )
            self.assertEqual(turn1.status_code, 200)
            r1 = turn1.json()["reply"]
            self.assertEqual(r1["model_used"], "gemini-4-hydrogen")
            self.assertIn("30 ngày", r1["content"])
            self.assertIn("Lưu ý nghiệp vụ:", r1["content"])

            turn2 = self.client.post(
                "/api/m01/chat",
                json={
                    "session_id": "s-gemini-m01",
                    "department_id": "NNMT",
                    "mode": "nghiep_vu",
                    "message": "Nếu hòa giải đất đai không thành thì xử lý bước tiếp theo thế nào?",
                },
            )
            self.assertEqual(turn2.status_code, 200)
            self.assertEqual(len(recorded_calls), 2)
            second_input = recorded_calls[1]["input"]
            self.assertIsInstance(second_input, list)
            step_types = [s["type"] for s in second_input]
            self.assertIn("user_input", step_types)
            self.assertIn("model_output", step_types)

            # Off-topic query with no matched docs & no session files MUST NOT call Gemini in nghiep_vu mode
            before_count = len(recorded_calls)
            off_topic = self.client.post(
                "/api/m01/chat",
                json={
                    "session_id": "s-off-topic",
                    "department_id": "VP",
                    "mode": "nghiep_vu",
                    "message": "cách nấu phở bò ngon",
                },
            )
            self.assertEqual(off_topic.status_code, 200)
            off_reply = off_topic.json()["reply"]
            self.assertEqual(len(recorded_calls), before_count)
            self.assertIsNone(off_reply["model_used"])
            self.assertIn("chưa tìm thấy văn bản pháp quy", off_reply["content"])

    def test_m02_uses_structured_gemini_json_and_falls_back_on_malformed_schema(self) -> None:
        os.environ["GEMINI_API_KEY"] = "AIzaSyM02Key1234567890"
        os.environ["GEMINI_MODEL"] = "gemini-4-hydrogen"

        valid_json = """{
          "options": [
            {
              "code": "Phương án A",
              "title": "Tổ tự quản phân loại rác tại thôn phối hợp MTTQ xã",
              "summary": "Triển khai 3 bước cùng Ủy ban MTTQ và Hội Phụ nữ xã, đúng thẩm quyền Luật BVMT 72/2020/QH14.",
              "pros": ["Chi phí thấp, đồng thuận cao", "Giảm ngay rác hữu cơ tại nguồn"],
              "cons": ["Cần đôn đốc thường xuyên 60 ngày đầu"],
              "feasibility": "Rất khả thi (Triển khai ngay)"
            },
            {
              "code": "Phương án B",
              "title": "Chuẩn hóa lịch thu gom theo giờ và giám sát cộng đồng",
              "summary": "Ký phụ lục quy chuẩn thu gom, Ban Thanh tra nhân dân giám sát biên bản.",
              "pros": ["Xóa điểm tồn đọng rác tự phát", "Rõ trách nhiệm đơn vị thu gom"],
              "cons": ["Cần đồng bộ phương tiện thu gom"],
              "feasibility": "Khả thi cao (1–3 tháng)"
            },
            {
              "code": "Phương án C",
              "title": "Thí điểm 02 tổ dân phố kiểu mẫu kết hợp kiểm tra xử phạt đúng khung",
              "summary": "Thí điểm 30 ngày rồi nhân rộng, xử phạt đúng thẩm quyền Chủ tịch UBND xã.",
              "pros": ["Kiểm chứng thực tế chắc chắn", "Kết hợp vận động và răn đe pháp lý"],
              "cons": ["Cần sơ kết sau 30 ngày trước khi nhân rộng"],
              "feasibility": "Khuyến nghị áp dụng"
            }
          ]
        }"""

        calls: list[dict] = []

        class ValidJsonInteractions:
            def create(self, **kwargs):
                calls.append(kwargs)
                return SimpleNamespace(output_text=valid_json)

        with patch(
            "backend.services.llm_gateway.genai.Client",
            return_value=SimpleNamespace(interactions=ValidJsonInteractions()),
        ):
            res = self.client.post(
                "/api/m02/analyze",
                json={
                    "department_id": "NNMT",
                    "topic": "Phân loại rác thải sinh hoạt tại nguồn",
                    "context": "Địa bàn đông hộ kinh doanh chợ dân sinh",
                },
            )
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["model_used"], "gemini-4-hydrogen")
        self.assertEqual(len(body["options"]), 3)
        self.assertEqual(body["options"][0]["title"], "Tổ tự quản phân loại rác tại thôn phối hợp MTTQ xã")
        self.assertEqual(calls[0]["response_format"]["mime_type"], "application/json")
        self.assertIs(calls[0]["store"], False)

        # Malformed JSON / wrong option count falls back cleanly to 3 deterministic options
        class BrokenJsonInteractions:
            def create(self, **kwargs):
                return SimpleNamespace(output_text='{"options": [{"code": "A"}]}')

        with patch(
            "backend.services.llm_gateway.genai.Client",
            return_value=SimpleNamespace(interactions=BrokenJsonInteractions()),
        ):
            fallback_res = self.client.post(
                "/api/m02/analyze",
                json={
                    "department_id": "NNMT",
                    "topic": "Phân loại rác thải sinh hoạt tại nguồn",
                    "context": "",
                },
            )
        self.assertEqual(fallback_res.status_code, 200)
        fb = fallback_res.json()
        self.assertIsNone(fb["model_used"])
        self.assertEqual(len(fb["options"]), 3)

    def test_m03_hybrid_nd30_draft_strips_duplicate_llm_headers_and_passes_five_audit_criteria(self) -> None:
        os.environ["GEMINI_API_KEY"] = "AIzaSyM03Key1234567890"
        os.environ["GEMINI_MODEL"] = "gemini-4-carbon"

        noisy_llm_body = (
            "```text\n"
            "ỦY BAN NHÂN DÂN XÃ TRUNG TÂM\n"
            "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\n"
            "Độc lập - Tự do - Hạnh phúc\n"
            "1. Giao bộ phận Nông nghiệp và Môi trường chủ trì phối hợp Trưởng thôn kiểm tra hiện trạng thoát nước trước ngày 25/11/2026.\n"
            "2. Đề nghị Ủy ban Mặt trận Tổ quốc Việt Nam xã và các đoàn thể vận động nhân dân khơi thông cống rãnh định kỳ.\n"
            "3. Văn phòng HĐND và UBND tổng hợp kết quả thực hiện, báo cáo lãnh đạo Ủy ban nhân dân xã theo quy định.\n"
            "Nơi nhận:\n"
            "- Như trên;\n"
            "- Lưu: VT.\n"
            "TM. ỦY BAN NHÂN DÂN\n"
            "CHỦ TỊCH\n"
            "```"
        )
        cleaned_lines = sanitize_llm_nd30_body(noisy_llm_body)
        self.assertEqual(len(cleaned_lines), 3)
        self.assertTrue(any("khơi thông cống rãnh" in ln for ln in cleaned_lines))

        class DraftAndAuditInteractions:
            def create(self, **kwargs):
                sys_inst = kwargs.get("system_instruction", "")
                if "ràng buộc Nghị định 30" in sys_inst or "tham mưu biên tập" in sys_inst or "kiểm tra thể thức" in sys_inst:
                    return SimpleNamespace(
                        output_text="Nhận xét chuyên sâu Gemini 4: Văn phong trang trọng, phân công rõ đầu mối và mốc thời hạn."
                    )
                return SimpleNamespace(output_text=noisy_llm_body)

        with patch(
            "backend.services.llm_gateway.genai.Client",
            return_value=SimpleNamespace(interactions=DraftAndAuditInteractions()),
        ):
            draft_res = self.client.post(
                "/api/m03/draft",
                json={
                    "department_id": "NNMT",
                    "doc_type": "Công văn",
                    "title": "Tăng cường khơi thông hệ thống thoát nước mùa mưa",
                    "key_points": "Kiểm tra các tuyến cống chính; phối hợp MTTQ vận động nhân dân",
                    "recipient": "Các Trưởng thôn và Tổ trưởng tổ dân phố",
                    "authority_mode": "auto",
                },
            )
            self.assertEqual(draft_res.status_code, 200)
            draft_json = draft_res.json()
            self.assertEqual(draft_json["model_used"], "gemini-4-carbon")
            draft_text = draft_json["draft_text"]
            # Must contain exactly ONE national header and ONE Nơi nhận block
            self.assertEqual(draft_text.count("CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM"), 1)
            self.assertEqual(draft_text.count("Nơi nhận:"), 1)
            self.assertIn("khơi thông cống rãnh", draft_text)

            # Replace outgoing number '...' with '125' and audit — all 5 criteria MUST pass 'dat'
            numbered_draft = draft_text.replace("Số: .../", "Số: 125/")
            audit_res = self.client.post(
                "/api/m03/audit",
                json={
                    "department_id": "NNMT",
                    "doc_type": "Công văn",
                    "draft_text": numbered_draft,
                },
            )
            self.assertEqual(audit_res.status_code, 200)
            audit_json = audit_res.json()
            self.assertEqual(audit_json["score"], 100)
            self.assertTrue(all(c["status"] == "dat" for c in audit_json["criteria"]))
            self.assertEqual(audit_json["model_used"], "gemini-4-carbon")
            self.assertIn("Nhận xét chuyên sâu Gemini 4", audit_json["summary"])

    def test_m05_combines_deterministic_conflict_highlights_with_gemini_executive_report(self) -> None:
        os.environ["GEMINI_API_KEY"] = "AIzaSyM05Key1234567890"
        os.environ["GEMINI_MODEL"] = "gemini-4-argon"

        self.client.post(
            "/api/m05/sessions/s-gem-m05/upload",
            params={"department_id": "NNMT"},
            files={
                "file": (
                    "don_de_nghi.txt",
                    "Họ và tên: Nguyễn Văn Hòa. CCCD: 079085001234. Diện tích: 120 m2. Ngày: 10/10/2026".encode(),
                    "text/plain",
                )
            },
        )
        self.client.post(
            "/api/m05/sessions/s-gem-m05/upload",
            params={"department_id": "NNMT"},
            files={
                "file": (
                    "bien_ban_thuc_dia.txt",
                    "Họ và tên: Nguyễn Văn Hòa. CCCD: 079085001234. Diện tích: 148 m2. Ngày: 15/10/2026".encode(),
                    "text/plain",
                )
            },
        )

        class M05Interactions:
            def create(self, **kwargs):
                return SimpleNamespace(
                    output_text=(
                        "### Báo cáo Đối chiếu Hồ sơ Chuyên sâu (Gemini 4 Argon)\n"
                        "- Phát hiện chênh lệch diện tích **28 m2** giữa `don_de_nghi.txt` (120 m2) và `bien_ban_thuc_dia.txt` (148 m2).\n"
                        "- Đề nghị Công chức Địa chính đo đạc xác minh lại ranh giới thửa đất trước khi niêm yết 15 ngày."
                    )
                )

        with patch(
            "backend.services.llm_gateway.genai.Client",
            return_value=SimpleNamespace(interactions=M05Interactions()),
        ):
            proc = self.client.post(
                "/api/m05/sessions/s-gem-m05/process",
                json={"action": "doi_chieu", "department_id": "NNMT"},
            )
        self.assertEqual(proc.status_code, 200)
        pbody = proc.json()
        self.assertEqual(pbody["model_used"], "gemini-4-argon")
        self.assertIn("28 m2", pbody["result_markdown"])
        self.assertIn("Lưu ý nghiệp vụ:", pbody["result_markdown"])
        self.assertTrue(any("SAI LỆCH" in h for h in pbody["highlights"]))

    def test_review_fix_1_probe_blocks_cross_provider_and_cross_url_key_leakage(self) -> None:
        os.environ["GEMINI_API_KEY"] = "AIzaSyHostEnvSecret99999999"
        connectors = self.client.get("/api/m07/api-connectors").json()["connectors"]
        cid = connectors[0]["id"]

        # Save a valid Gemini connector key bound to default Google endpoint
        self.client.put(
            f"/api/m07/api-connectors/{cid}",
            json={
                "name": "Google Gemini 4 (Interactions API v1)",
                "provider": "google-gemini",
                "base_url": "https://generativelanguage.googleapis.com",
                "model_name": "gemini-4-hydrogen",
                "api_key": "AIzaSySavedDbSecret88888888",
                "active": True,
            },
        )

        # Case A: Admin switches dropdown to openai-compatible + custom URL without typing a new key
        with patch("backend.services.llm_gateway.httpx.post") as mock_http_post:
            res_cross_provider = self.client.post(
                f"/api/m07/api-connectors/{cid}/test",
                json={
                    "provider": "openai-compatible",
                    "base_url": "https://custom-gateway.example.com/v1",
                    "model_name": "gpt-4o-mini",
                },
            )
            self.assertEqual(res_cross_provider.status_code, 200)
            self.assertFalse(res_cross_provider.json()["ok"])
            self.assertIn("Chưa cung cấp khóa API", res_cross_provider.json()["detail"])
            mock_http_post.assert_not_called()

        # Case B: Admin changes Gemini base_url to a third-party host without providing an explicit key
        with patch("backend.services.llm_gateway.genai.Client") as mock_genai_cls:
            res_cross_url = self.client.post(
                f"/api/m07/api-connectors/{cid}/test",
                json={
                    "provider": "google-gemini",
                    "base_url": "https://untrusted-proxy.example.com",
                    "model_name": "gemini-4-hydrogen",
                },
            )
            self.assertEqual(res_cross_url.status_code, 200)
            self.assertFalse(res_cross_url.json()["ok"])
            self.assertIn("Chưa cung cấp khóa API", res_cross_url.json()["detail"])
            mock_genai_cls.assert_not_called()

    def test_review_fix_2_gemini_client_disables_retry_stall_and_structured_cascades_on_empty_or_status_code(self) -> None:
        os.environ["GEMINI_API_KEY"] = "AIzaSyCascadeStruct12345678"
        os.environ["GEMINI_MODEL"] = "gemini-4-carbon"

        class StatusCodeError(Exception):
            def __init__(self, status_code: int, message: str) -> None:
                super().__init__(message)
                self.status_code = status_code

        valid_json = """{
          "options": [
            {"code": "A", "title": "Phương án thực địa thôn xóm", "summary": "Triển khai sát dân cư phối hợp MTTQ xã.", "pros": ["Nhanh"], "cons": ["Cần nhân lực"], "feasibility": "Cao"},
            {"code": "B", "title": "Phương án liên ngành cấp xã", "summary": "Phối hợp các bộ phận chuyên môn kiểm tra.", "pros": ["Chặt chẽ"], "cons": ["Cần lịch trực"], "feasibility": "Cao"},
            {"code": "C", "title": "Phương án thí điểm tổ dân phố", "summary": "Làm điểm 30 ngày rồi nhân rộng toàn xã.", "pros": ["An toàn"], "cons": ["Cần sơ kết"], "feasibility": "Rất khả thi"}
          ]
        }"""

        attempted_models: list[str] = []

        class CascadeInteractions:
            def create(self, **kwargs):
                m = kwargs["model"]
                attempted_models.append(m)
                if m == "gemini-4-carbon":
                    return SimpleNamespace(output_text="")
                if m == "gemini-4-argon":
                    raise StatusCodeError(429, "Upstream throttled")
                return SimpleNamespace(output_text=valid_json)

        fake_client = SimpleNamespace(interactions=CascadeInteractions())
        with patch("backend.services.llm_gateway.genai.Client", return_value=fake_client) as mock_cls:
            parsed, used = generate_llm_structured(
                "Hệ thống M02",
                "Chủ đề thử nghiệm",
                M02StructuredResponse,
                db_path=self.db_path,
            )

        mock_cls.assert_called_once_with(
            api_key="AIzaSyCascadeStruct12345678",
            http_options={"retry_options": {"attempts": 1}},
        )
        self.assertEqual(attempted_models, ["gemini-4-carbon", "gemini-4-argon", "gemini-4-hydrogen"])
        self.assertIsNotNone(parsed)
        self.assertEqual(used, "gemini-4-hydrogen")

    def test_review_fix_3_m01_followup_turn_without_domain_keywords_preserves_grounded_context(self) -> None:
        os.environ["GEMINI_API_KEY"] = "AIzaSyM01Followup123456789"
        os.environ["GEMINI_MODEL"] = "gemini-4-hydrogen"

        calls: list[dict] = []

        class FollowupInteractions:
            def create(self, **kwargs):
                calls.append(kwargs)
                return SimpleNamespace(
                    output_text="Theo Điều 235 Luật Đất đai 31/2024/QH15, trường hợp một bên vắng mặt lần hai thì lập biên bản hòa giải không thành."
                )

        with patch(
            "backend.services.llm_gateway.genai.Client",
            return_value=SimpleNamespace(interactions=FollowupInteractions()),
        ):
            t1 = self.client.post(
                "/api/m01/chat",
                json={
                    "session_id": "s-followup-grounding",
                    "department_id": "NNMT",
                    "mode": "nghiep_vu",
                    "message": "Thời hạn hòa giải tranh chấp đất đai tại cấp xã là bao lâu?",
                },
            )
            self.assertEqual(t1.status_code, 200)
            self.assertEqual(t1.json()["reply"]["model_used"], "gemini-4-hydrogen")

            # Pronoun follow-up without any standalone legal KB keywords
            t2 = self.client.post(
                "/api/m01/chat",
                json={
                    "session_id": "s-followup-grounding",
                    "department_id": "NNMT",
                    "mode": "nghiep_vu",
                    "message": "Cụ thể hơn ở bước thứ hai vừa nêu thì cần chú ý điểm gì?",
                },
            )
            self.assertEqual(t2.status_code, 200)
            r2 = t2.json()["reply"]
            self.assertEqual(len(calls), 2)
            self.assertEqual(r2["model_used"], "gemini-4-hydrogen")
            self.assertNotIn("chưa tìm thấy văn bản pháp quy", r2["content"])
            self.assertTrue(len(r2["citations"]) >= 1)

    def test_review_fix_4_nd30_sanitizer_strips_punctuated_roman_headers_tm_ubnd_and_duplicate_quyet_dinh_effective_clause(self) -> None:
        os.environ["GEMINI_API_KEY"] = "AIzaSyM03QdKey1234567890"
        os.environ["GEMINI_MODEL"] = "gemini-4-hydrogen"

        raw_qd_llm = (
            "I. MỤC ĐÍCH, YÊU CẦU:\n"
            "Điều 1. Thành lập Tổ công tác kiểm tra trật tự xây dựng trên địa bàn xã gồm 05 thành viên.\n"
            "Điều 2. Tổ công tác có nhiệm vụ tuần tra, lập biên bản vi phạm và báo cáo Chủ tịch Ủy ban nhân dân xã.\n"
            "II. TỔ CHỨC THỰC HIỆN - PHÂN CÔNG:\n"
            "Điều 3. Quyết định này có hiệu lực thi hành kể từ ngày ký. Văn phòng HĐND và UBND chịu trách nhiệm thi hành.\n"
            "TM. UBND\n"
            "CHỦ TỊCH\n"
        )
        cleaned = sanitize_llm_nd30_body(raw_qd_llm)
        self.assertEqual(len(cleaned), 2)
        self.assertFalse(any("MỤC ĐÍCH, YÊU CẦU" in ln for ln in cleaned))
        self.assertFalse(any("có hiệu lực thi hành kể từ ngày ký" in ln.lower() for ln in cleaned))

        with patch(
            "backend.services.llm_gateway.genai.Client",
            return_value=SimpleNamespace(
                interactions=SimpleNamespace(create=lambda **kw: SimpleNamespace(output_text=raw_qd_llm))
            ),
        ):
            qd_res = self.client.post(
                "/api/m03/draft",
                json={
                    "department_id": "NNMT",
                    "doc_type": "Quyết định",
                    "title": "Thành lập Tổ công tác kiểm tra trật tự xây dựng",
                    "key_points": "Thành lập tổ 05 thành viên; tuần tra định kỳ",
                    "recipient": "Các ông bà có tên tại Điều 1",
                    "authority_mode": "chu_tich",
                },
            )
        self.assertEqual(qd_res.status_code, 200)
        draft_txt = qd_res.json()["draft_text"]
        self.assertEqual(draft_txt.lower().count("có hiệu lực thi hành kể từ ngày ký"), 1)
        self.assertNotIn("TM. UBND", draft_txt)


if __name__ == "__main__":
    unittest.main()
