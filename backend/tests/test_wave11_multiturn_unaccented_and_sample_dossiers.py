import os
import tempfile
from types import SimpleNamespace
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.db import get_conn, init_db
from backend.main import app
from backend.services.llm_gateway import resolve_active_llm_config


class Wave11MultiturnUnaccentedAndSampleDossiersTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "wave11.db"
        self._saved_env = {
            k: os.environ.get(k)
            for k in ("UBND_DB_PATH", "GEMINI_API_KEY", "GEMINI_MODEL")
        }
        os.environ["UBND_DB_PATH"] = str(self.db_path)
        os.environ.pop("GEMINI_API_KEY", None)
        os.environ.pop("GEMINI_MODEL", None)
        init_db(self.db_path, commune_name="UBND Phường Liên Chiểu")
        self.client = TestClient(app)
        self.owner_headers = {"X-Actor-Email": "tsh.co@tshorg.vn"}

    def tearDown(self) -> None:
        for k, v in self._saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def test_m01_unaccented_followup_turn_preserves_prior_legal_grounding_and_invokes_gemini4(
        self,
    ) -> None:
        os.environ["GEMINI_API_KEY"] = "AIzaSyWave11FollowupKey123456"
        os.environ["GEMINI_MODEL"] = "gemini-4-hydrogen"
        calls: list[dict] = []

        class FollowupInteractions:
            def create(self, **kwargs):
                calls.append(kwargs)
                return SimpleNamespace(
                    output_text="Theo Điều 235 Luật Đất đai 31/2024/QH15, bước xác minh thực địa phải mời đại diện Mặt trận Tổ quốc tham gia."
                )

        with patch(
            "backend.services.llm_gateway.genai.Client",
            return_value=SimpleNamespace(interactions=FollowupInteractions()),
        ):
            t1 = self.client.post(
                "/api/m01/chat",
                headers=self.owner_headers,
                json={
                    "session_id": "s-wave11-unaccent-followup",
                    "department_id": "NNMT",
                    "mode": "nghiep_vu",
                    "message": "Thời hạn hòa giải tranh chấp đất đai tại cấp xã là bao lâu?",
                },
            )
            self.assertEqual(t1.status_code, 200)
            self.assertEqual(len(calls), 1)

            # Fast unaccented Vietnamese follow-up without domain keywords
            t2 = self.client.post(
                "/api/m01/chat",
                headers=self.owner_headers,
                json={
                    "session_id": "s-wave11-unaccent-followup",
                    "department_id": "NNMT",
                    "mode": "nghiep_vu",
                    "message": "cu the hon o buoc thu hai vua neu thi can chu y diem gi",
                },
            )
            self.assertEqual(t2.status_code, 200)
            r2 = t2.json()["reply"]
            self.assertEqual(
                len(calls),
                2,
                msg="Unaccented follow-up must preserve prior grounding and call Gemini 4",
            )
            self.assertEqual(r2["model_used"], "gemini-4-hydrogen")
            self.assertGreaterEqual(len(r2["citations"]), 1)
            self.assertNotIn("chưa tìm thấy văn bản pháp quy", r2["content"].lower())

    def test_all_16_builtin_sample_dossiers_by_4_process_modes_detect_expected_conflicts(
        self,
    ) -> None:
        sample_sets = {
            "VP": (
                (
                    "01_To_khai_dang_ky_ho_tich_VP.txt",
                    "TỜ KHAI ĐĂNG KÝ KHAI SINH / HỘ TỊCH\nHọ và tên: Lê Văn Bình.\nNgày tháng năm sinh: 15/06/1991.\nSố CCCD: 001091012345.\nNơi thường trú: Tổ dân phố số 04, phường Trung Tâm.\nNgày nộp tờ khai: 12/11/2026.",
                ),
                (
                    "02_Ban_sao_giay_to_tuy_than_VP.txt",
                    "BẢN SAO TRÍCH LỤC CĂN CƯỚC CÔNG DÂN & GIẤY TỜ TÙY THÂN\nHọ và tên: Lê Văn Bình.\nNgày tháng năm sinh: 15/06/1992.\nSố CCCD: 001092012349.\nNơi thường trú: Tổ dân phố số 04, phường Trung Tâm.\nNgày đối chiếu bản chính: 15/11/2026.",
                ),
                ("CCCD", "Ngày tháng"),
            ),
            "KT": (
                (
                    "01_Du_toan_sua_chua_nha_van_hoa_KT.txt",
                    "BẢNG DỰ TOÁN KINH PHÍ SỬA CHỮA NHÀ VĂN HÓA THÔN ĐÔNG\nHọ và tên: Trần Quốc Hưng.\nĐịa chỉ: Nhà văn hóa thôn Đông.\nSố lượng hạng mục phê duyệt: 03 hạng mục.\nTổng dự toán được duyệt: 85.000.000 đồng.\nNgày phê duyệt dự toán: 10/11/2026.",
                ),
                (
                    "02_Bien_ban_nghiem_thu_thanh_toan_KT.txt",
                    "BIÊN BẢN NGHIỆM THU KHỐI LƯỢNG & ĐỀ NGHỊ THANH TOÁN\nHọ và tên: Trần Quốc Hưng.\nĐịa chỉ: Nhà văn hóa thôn Đông.\nSố lượng hạng mục kê khai quyết toán: 04 hạng mục.\nTổng giá trị đề nghị thanh toán: 92.500.000 đồng.\nNgày lập biên bản nghiệm thu: 17/11/2026.",
                ),
                ("Số tiền", "Ngày tháng"),
            ),
            "VHXH": (
                (
                    "01_Don_de_nghi_huong_tro_cap_BTXH_VHXH.txt",
                    "ĐƠN ĐỀ NGHỊ HƯỞNG TRỢ CẤP BẢO TRỢ XÃ HỘI HÀNG THÁNG\nNgười đề nghị: Nguyễn Thị Hoa.\nNgày tháng năm sinh: 14/05/1944.\nSố CCCD: 038144005678.\nNơi thường trú: Thôn Bắc Sơn.\nHệ số trợ cấp đề nghị: 1.5 — mức hưởng 750.000 đồng.\nNgày viết đơn: 05/11/2026.",
                ),
                (
                    "02_Bien_ban_hop_xet_duyet_thon_VHXH.txt",
                    "BIÊN BẢN HỌP BÌNH XÉT ĐỐI TƯỢNG BẢO TRỢ XÃ HỘI CẤP THÔN\nHọ và tên: Nguyễn Thị Hoa.\nNgày tháng năm sinh: 14/08/1945.\nSố CCCD: 038145005679.\nNơi thường trú: Thôn Bắc Sơn.\nHệ số trợ cấp đề xuất: 2.0 — mức hưởng 1.000.000 đồng.\nNgày họp xét duyệt: 11/11/2026.",
                ),
                ("CCCD", "Số tiền", "Ngày tháng"),
            ),
            "NNMT": (
                (
                    "01_Don_xac_nhan_nguon_goc_dat_NNMT.txt",
                    "ĐƠN ĐỀ NGHỊ XÁC NHẬN NGUỒN GỐC ĐẤT & HÒA GIẢI RANH GIỚI\nChủ sử dụng đất: Nguyễn Văn An.\nSố CCCD: 001085009876.\nĐịa chỉ: Thôn Nam Tiến.\nTờ bản đồ số: 08 — Thửa đất số: 42.\nDiện tích kê khai trong đơn: 120 m2.\nNgày viết đơn đề nghị: 10/11/2026.",
                ),
                (
                    "02_Bien_ban_do_dac_hien_trang_NNMT.txt",
                    "BIÊN BẢN ĐO ĐẠC HIỆN TRẠNG SỬ DỤNG ĐẤT THỰC ĐỊA\nChủ sử dụng đất: Nguyễn Văn An.\nSố CCCD: 001085009876.\nĐịa chỉ: Thôn Nam Tiến.\nTờ bản đồ số: 08 — Thửa đất số: 45.\nDiện tích đo đạc thực địa: 145 m2.\nNgày đo đạc lập biên bản: 16/11/2026.",
                ),
                ("Thửa đất", "Diện tích", "Ngày tháng"),
            ),
        }

        modes = ("tom_tat", "trich_xuat", "doi_chieu", "tong_hop")
        executed = 0
        for dept, (file_a, file_b, expected_conflict_labels) in sample_sets.items():
            sid = f"s-sample-{dept}"
            for fname, text in (file_a, file_b):
                r_up = self.client.post(
                    f"/api/m05/sessions/{sid}/upload?department_id={dept}",
                    headers=self.owner_headers,
                    files={"file": (fname, text.encode("utf-8"), "text/plain")},
                )
                self.assertEqual(r_up.status_code, 200)

            for mode in modes:
                executed += 1
                res = self.client.post(
                    f"/api/m05/sessions/{sid}/process",
                    headers=self.owner_headers,
                    json={"action": mode, "department_id": dept},
                )
                self.assertEqual(res.status_code, 200)
                body = res.json()
                self.assertEqual(body["file_count"], 2)
                self.assertTrue(body["result_markdown"].strip())
                if mode == "doi_chieu":
                    joined_hl = " | ".join(body["highlights"])
                    for exp_lbl in expected_conflict_labels:
                        self.assertIn(
                            exp_lbl,
                            joined_hl,
                            msg=f"Missing conflict {exp_lbl!r} in {dept} doi_chieu: {body['highlights']}",
                        )

        self.assertEqual(executed, 16)

    def test_db_tampered_ssrf_connector_row_is_ignored_safely_by_resolve_active_llm_config(
        self,
    ) -> None:
        with get_conn(self.db_path) as conn:
            conn.execute(
                """
                UPDATE api_connectors
                SET provider = 'openai-compatible',
                    base_url = 'http://169.254.169.254/latest/meta-data/',
                    api_key = 'sk-tampered1234567890',
                    active = 1
                """
            )
            conn.commit()
        cfg = resolve_active_llm_config(self.db_path)
        self.assertIsNone(cfg)


if __name__ == "__main__":
    unittest.main()
