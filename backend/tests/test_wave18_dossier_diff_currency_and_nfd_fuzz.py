import unicodedata
import unittest

from backend.services.dossier_diff import (
    _normalize_field_value,
    extract_structured_fields,
    run_structured_session_processing,
)


class Wave18DossierDiffCurrencyAndNfdFuzzTests(unittest.TestCase):
    def test_currency_normalization_distinguishes_thousand_separators_from_decimals(self) -> None:
        # "1.250 triệu đồng" = 1,250,000,000 VND (1.25 billion), NOT 1,250,000 VND!
        self.assertEqual(
            _normalize_field_value("so_tien", "1.250 triệu đồng"),
            "1250000000",
        )
        self.assertEqual(
            _normalize_field_value("so_tien", "1,25 tỷ đồng"),
            "1250000000",
        )
        self.assertEqual(
            _normalize_field_value("so_tien", "1.250.000.000 đồng"),
            "1250000000",
        )
        self.assertEqual(
            _normalize_field_value("so_tien", "1,25 triệu đồng"),
            "1250000",
        )

        # Dossier diff MUST flag 1.250 triệu đồng vs 1,25 triệu đồng (1000x error!)
        files_mismatch = [
            {
                "file_id": "f1",
                "filename": "to_trinh_du_toan.txt",
                "size_bytes": 120,
                "parse_note": "Đã đọc tệp văn bản (.txt)",
                "extracted_text": "Kinh phí đề xuất sửa chữa trường mầm non: 1.250 triệu đồng.",
            },
            {
                "file_id": "f2",
                "filename": "bang_tong_hop_kinh_phi.txt",
                "size_bytes": 120,
                "parse_note": "Đã đọc tệp văn bản (.txt)",
                "extracted_text": "Tổng kinh phí thẩm định: 1,25 triệu đồng.",
            },
        ]
        res = run_structured_session_processing(
            files=files_mismatch,
            department={"id": "KT", "code": "KT", "name": "Phòng Kinh tế"},
            action="doi_chieu",
            legal_note="Lưu ý pháp lý",
        )
        self.assertTrue(
            any("Số tiền" in h or "Kinh phí" in h for h in res["highlights"]),
            f"Missed 1000x budget discrepancy! Highlights: {res['highlights']}",
        )

    def test_extract_structured_fields_handles_nfd_decomposed_vietnamese_and_ascii_vnd(self) -> None:
        nfd_doc = unicodedata.normalize(
            "NFD",
            (
                "Họ và tên: Nguyễn Văn Bình\n"
                "CCCD số: 079088001234\n"
                "Thửa đất số: 108, Tờ bản đồ số: 15\n"
                "Diện tích: 1.250 m²\n"
                "Tổng kinh phí: 85.000.000 VND\n"
                "Địa chỉ: Tổ dân phố 6, Phường Trung Tâm\n"
            ),
        )
        fields = extract_structured_fields(nfd_doc)
        self.assertIn("Nguyễn Văn Bình", fields["ho_ten"])
        self.assertIn("079088001234", fields["cccd"])
        self.assertIn("108", fields["thua_dat"])
        self.assertIn("15", fields["to_ban_do"])
        self.assertEqual(fields["dien_tich"], ["1.250 m2"])
        self.assertEqual(fields["so_tien"], ["85.000.000 VND"])
        self.assertTrue(len(fields["dia_chi"]) >= 1)


if __name__ == "__main__":
    unittest.main()
