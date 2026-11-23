import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.db import get_conn, init_db
from backend.main import app
from backend.services.ai_engine import get_department_info
from backend.services.dossier_diff import run_structured_session_processing
from backend.services.nd30_engine import (
    audit_nd30_draft,
    build_nd30_draft,
    sanitize_llm_nd30_body,
)


class ExhaustiveNd30AndLlmFuzzTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "nd30_fuzz.db"
        self._saved_env = {
            k: os.environ.get(k)
            for k in ("UBND_DB_PATH", "GEMINI_API_KEY", "GEMINI_MODEL")
        }
        os.environ["UBND_DB_PATH"] = str(self.db_path)
        os.environ.pop("GEMINI_API_KEY", None)
        os.environ.pop("GEMINI_MODEL", None)
        init_db(self.db_path, commune_name="UBND Phường Hòa Xuân")
        self.client = TestClient(app)
        self.owner_headers = {"X-Actor-Email": "tsh.co@tshorg.vn"}

    def tearDown(self) -> None:
        for k, v in self._saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def test_all_72_doc_type_authority_department_combinations_score_100_or_flag_invalid_collective_override(
        self,
    ) -> None:
        doc_types = (
            "Công văn",
            "Quyết định",
            "Tờ trình",
            "Báo cáo",
            "Thông báo",
            "Kế hoạch",
        )
        authority_modes = ("auto", "ubnd", "chu_tich")
        dept_ids = ("VP", "KT", "VHXH", "NNMT")
        edge_topics = {
            "VP": ("Chấn chỉnh kỷ luật hành chính và tiếp công dân", "Rà soát hồ sơ hộ tịch đúng hạn; thực hiện nghiêm quy chế làm việc"),
            "KT": ("Phân bổ dự toán ngân sách địa phương quý IV", "Tổng hợp thu chi ngân sách; công khai tài chính minh bạch"),
            "VHXH": ("Rà soát hộ nghèo và trợ cấp bảo trợ xã hội", "Niêm yết danh sách hộ nghèo tại nhà văn hóa; chi trả trợ cấp kịp thời"),
            "NNMT": ("Tăng cường quản lý đất đai và phân loại rác thải", "Kiểm tra hiện trạng thửa đất; xử lý nghiêm hành vi lấn chiếm hành lang"),
        }

        total_checked = 0
        for dept_id in dept_ids:
            dept_info = get_department_info(dept_id, self.db_path)
            title, key_points = edge_topics[dept_id]
            for doc_type in doc_types:
                for auth_mode in authority_modes:
                    total_checked += 1
                    draft = build_nd30_draft(
                        department=dept_info,
                        doc_type=doc_type,
                        title=title,
                        key_points=key_points,
                        authority_mode=auth_mode,
                        db_path=self.db_path,
                    )
                    numbered_text = draft["draft_text"].replace("Số: .../", "Số: 15/", 1)
                    audit = audit_nd30_draft(
                        department_id=dept_id,
                        doc_type=doc_type,
                        draft_text=numbered_text,
                        db_path=self.db_path,
                    )
                    if auth_mode == "chu_tich" and doc_type in {"Tờ trình", "Báo cáo", "Kế hoạch"}:
                        codes = [iss["code"] for iss in audit["issues"]]
                        self.assertIn(
                            "MISSING_TM_ON_COLLECTIVE_DOC",
                            codes,
                            msg=f"Expected collective signer warning for {doc_type} + chu_tich in {dept_id}",
                        )
                    else:
                        self.assertEqual(
                            audit["score"],
                            100,
                            msg=f"Expected 100 for ({dept_id}, {doc_type}, {auth_mode}), got {audit['score']}: {audit['issues']}",
                        )
                        self.assertEqual(audit["issues"], [])
                        self.assertTrue(
                            all(c["status"] == "dat" for c in audit["criteria"])
                        )

        self.assertEqual(total_checked, 72)

    def test_sanitize_llm_nd30_body_strips_markdown_fences_links_multiline_kinh_gui_and_duplicate_blocks(
        self,
    ) -> None:
        noisy_llm = """```markdown
ỦY BAN NHÂN DÂN                 CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM
PHƯỜNG HÒA XUÂN                 Độc lập - Tự do - Hạnh phúc
Số: .../QĐ-UBND                 Hòa Xuân, ngày 18 tháng 11 năm 2026

QUYẾT ĐỊNH
Về việc thành lập Tổ rà soát đất đai

Kính gửi:
- Phòng Nông nghiệp và Môi trường;
- Văn phòng HĐND và UBND Phường.

Căn cứ Luật Đất đai số 31/2024/QH15;
I. MỤC ĐÍCH, YÊU CẦU
Điều 1. Giao Công chức Địa chính kiểm tra hồ sơ theo [Luật Đất đai số 31/2024/QH15](https://vbpl.vn/datdai) và hoàn thành trước ngày 30/11/2026 [điền tên thôn].
Điều 2. Phối hợp Tổ trưởng tổ dân phố niêm yết công khai kết quả đo đạc trong thời hạn 15 ngày làm việc.
Điều 3. Quyết định này có hiệu lực thi hành kể từ ngày ký.

Nơi nhận:
- Như Điều 3;
- Lưu: VT, NNMT.
TM. ỦY BAN NHÂN DÂN
CHỦ TỊCH
```"""
        cleaned = sanitize_llm_nd30_body(noisy_llm)
        self.assertEqual(len(cleaned), 2, msg=f"Unexpected cleaned lines: {cleaned}")
        self.assertIn("Luật Đất đai số 31/2024/QH15", cleaned[0])
        self.assertNotIn("https://vbpl.vn", cleaned[0])
        self.assertNotIn("[điền", cleaned[0])
        self.assertTrue(all("Phòng Nông nghiệp" not in ln for ln in cleaned))

        dept_info = get_department_info("NNMT", self.db_path)
        draft = build_nd30_draft(
            department=dept_info,
            doc_type="Quyết định",
            title="Thành lập Tổ rà soát đất đai",
            key_points="",
            custom_body_lines=cleaned,
            db_path=self.db_path,
        )
        numbered = draft["draft_text"].replace("Số: .../", "Số: 28/", 1)
        audit = audit_nd30_draft("NNMT", "Quyết định", numbered, db_path=self.db_path)
        self.assertEqual(audit["score"], 100, msg=f"Audit issues: {audit['issues']}")

    def test_gemini_cascade_enforces_store_false_and_scrubs_keys_across_all_4_tiers_exhausted(
        self,
    ) -> None:
        secret = "AIzaSyTestLeak9876543210XYZ"
        os.environ["GEMINI_API_KEY"] = secret
        os.environ["GEMINI_MODEL"] = "gemini-4-carbon"

        recorded_calls: list[dict] = []

        class AllTiersExhaustedInteractions:
            def create(self, **kwargs):
                recorded_calls.append(kwargs)
                raise RuntimeError(
                    f"429 RESOURCE_EXHAUSTED on {kwargs.get('model')} with key={secret}"
                )

        class FakeClient:
            def __init__(self, **_kwargs):
                self.interactions = AllTiersExhaustedInteractions()

        with patch("backend.services.llm_gateway.genai.Client", FakeClient):
            m01 = self.client.post(
                "/api/m01/chat",
                headers=self.owner_headers,
                json={
                    "session_id": "s-cascade-exhaust",
                    "department_id": "VP",
                    "mode": "nghiep_vu",
                    "message": "Nghị định 30/2020/NĐ-CP quy định thể thức văn bản như thế nào?",
                },
            )
            self.assertEqual(m01.status_code, 200)
            self.assertNotIn(secret, m01.text)
            self.assertIsNone(m01.json()["reply"]["model_used"])

            # Verify all 4 cascade models were tried with store=False
            self.assertEqual(
                [c["model"] for c in recorded_calls[:4]],
                [
                    "gemini-4-carbon",
                    "gemini-4-argon",
                    "gemini-4-hydrogen",
                    "gemini-3.5-flash-lite",
                ],
            )
            self.assertTrue(all(c.get("store") is False for c in recorded_calls))

            m02 = self.client.post(
                "/api/m02/analyze",
                headers=self.owner_headers,
                json={
                    "department_id": "KT",
                    "topic": "Phương án thu phí chợ truyền thống",
                    "context": "Đảm bảo cân đối thu chi và đồng thuận tiểu thương",
                },
            )
            self.assertEqual(m02.status_code, 200)
            self.assertEqual(len(m02.json()["options"]), 3)
            self.assertNotIn(secret, m02.text)

            m03 = self.client.post(
                "/api/m03/draft",
                headers=self.owner_headers,
                json={
                    "department_id": "VP",
                    "doc_type": "Công văn",
                    "title": "Đôn đốc báo cáo tháng 11",
                    "key_points": "Nộp báo cáo trước ngày 25/11/2026",
                },
            )
            self.assertEqual(m03.status_code, 200)
            self.assertNotIn(secret, m03.text)

        with get_conn(self.db_path) as conn:
            logs_dump = " ".join(
                str(dict(r)) for r in conn.execute("SELECT * FROM audit_logs").fetchall()
            )
        self.assertNotIn(secret, logs_dump)

    def test_dossier_diff_detects_all_8_field_mismatches_and_handles_thousand_separators_and_date_formats(
        self,
    ) -> None:
        dept_nnmt = get_department_info("NNMT", self.db_path)

        # Case 1: Equivalent representations ("1.250 m2" == "1250 m2", "01/02/2026" == "ngày 1 tháng 2 năm 2026", "15.000.000 đồng" == "15 triệu đồng") MUST MATCH
        eq_files = [
            {
                "filename": "don_xin_cap_gcn.txt",
                "size_bytes": 200,
                "parse_note": "OK",
                "extracted_text": (
                    "Họ và tên: Nguyễn Văn An\n"
                    "Số CCCD: 048090001234\n"
                    "Thửa đất số: 045\n"
                    "Tờ bản đồ số: 08\n"
                    "Diện tích: 1.250,0 m2\n"
                    "Kinh phí: 15.000.000 đồng\n"
                    "Ngày 1 tháng 2 năm 2026\n"
                    "Địa chỉ: Tổ dân phố 4, Phường Hòa Xuân"
                ),
            },
            {
                "filename": "bien_ban_do_dac.txt",
                "size_bytes": 200,
                "parse_note": "OK",
                "extracted_text": (
                    "Chủ hộ: Nguyễn Văn An\n"
                    "Căn cước: 048090001234\n"
                    "Thửa đất: 45\n"
                    "TBĐ số: 8\n"
                    "Diện tích: 1250 m2\n"
                    "Số tiền: 15 triệu đồng\n"
                    "Ngày lập: 01/02/2026\n"
                    "Nơi thường trú: Tổ dân phố 4, Phường Hòa Xuân"
                ),
            },
        ]
        eq_res = run_structured_session_processing(
            eq_files, dept_nnmt, "doi_chieu", "Lưu ý pháp lý."
        )
        self.assertEqual(
            eq_res["highlights"],
            [],
            msg=f"Expected 0 mismatches for equivalent representations, got: {eq_res['highlights']}",
        )
        # Also verify "1.250 m2" == "1250 m2" and "120 m2" == "120,0 m2" without 'm2' digit bleed
        eq_res_int_thousand = run_structured_session_processing(
            [
                {**eq_files[0], "extracted_text": "Diện tích: 1.250 m2"},
                {**eq_files[1], "extracted_text": "Diện tích: 1250 m2"},
            ],
            dept_nnmt,
            "doi_chieu",
            "Lưu ý.",
        )
        self.assertEqual(eq_res_int_thousand["highlights"], [])
        eq_res_dec_zero = run_structured_session_processing(
            [
                {**eq_files[0], "extracted_text": "Diện tích: 120 m2"},
                {**eq_files[1], "extracted_text": "Diện tích: 120,0 m2"},
            ],
            dept_nnmt,
            "doi_chieu",
            "Lưu ý.",
        )
        self.assertEqual(eq_res_dec_zero["highlights"], [])

        # Case 2: Thousand-separator + decimal mismatch ("1.250,5 m2" vs "2.250,5 m2") + all other 7 fields differing MUST flag all 8 fields!
        diff_files = [
            {
                "filename": "ho_so_1.txt",
                "size_bytes": 240,
                "parse_note": "OK",
                "extracted_text": (
                    "Họ tên: Trần Văn Bình\n"
                    "Số CCCD: 048090009991\n"
                    "Thửa đất số: 102\n"
                    "Tờ bản đồ số: 12\n"
                    "Diện tích: 1.250,5 m2\n"
                    "Số tiền: 18.500.000 đồng\n"
                    "Ngày lập: 05/03/2026\n"
                    "Địa chỉ: Thôn Đông Hòa"
                ),
            },
            {
                "filename": "ho_so_2.txt",
                "size_bytes": 240,
                "parse_note": "OK",
                "extracted_text": (
                    "Họ tên: Trần Văn Cường\n"
                    "Số CCCD: 048090009992\n"
                    "Thửa đất số: 109\n"
                    "Tờ bản đồ số: 14\n"
                    "Diện tích: 2.250,5 m2\n"
                    "Số tiền: 28.500.000 đồng\n"
                    "Ngày lập: 19/03/2026\n"
                    "Địa chỉ: Thôn Tây Hòa"
                ),
            },
        ]
        diff_res = run_structured_session_processing(
            diff_files, dept_nnmt, "doi_chieu", "Lưu ý pháp lý."
        )
        self.assertEqual(
            len(diff_res["highlights"]),
            8,
            msg=f"Expected all 8 field mismatches (including 1.250,5 vs 2.250,5 m2), got {len(diff_res['highlights'])}: {diff_res['highlights']}",
        )


if __name__ == "__main__":
    unittest.main()
