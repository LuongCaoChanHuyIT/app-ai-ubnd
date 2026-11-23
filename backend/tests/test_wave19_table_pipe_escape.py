import unittest

from backend.services.dossier_diff import run_structured_session_processing


class Wave19TablePipeEscapeTests(unittest.TestCase):
    def test_m05_markdown_tables_escape_literal_pipes_in_extracted_fields(self) -> None:
        files = [
            {
                "file_id": "f1",
                "filename": "don_1.txt",
                "size_bytes": 100,
                "parse_note": "Đã đọc tệp văn bản (.txt)",
                "extracted_text": "Địa chỉ: Số 12 | Tổ dân phố 4, Phường Trung Tâm",
            },
            {
                "file_id": "f2",
                "filename": "bien_ban_2.txt",
                "size_bytes": 100,
                "parse_note": "Đã đọc tệp văn bản (.txt)",
                "extracted_text": "Địa chỉ: Số 15 | Tổ dân phố 4, Phường Trung Tâm",
            },
        ]

        for mode in ("trich_xuat", "doi_chieu"):
            res = run_structured_session_processing(
                files=files,
                department={"id": "NNMT", "code": "NNMT", "name": "Phòng NN&MT"},
                action=mode,
                legal_note="Lưu ý pháp lý",
            )
            md = res["result_markdown"]
            dia_chi_row = next(
                ln for ln in md.splitlines() if "Địa chỉ" in ln and ln.strip().startswith("|")
            )
            # Unescaped pipe count must match exact column count (3 cols -> 4 pipes; 4 cols -> 5 pipes)
            expected_pipes = 4 if mode == "trich_xuat" else 5
            unescaped_pipes = len(dia_chi_row.replace("\\|", "").split("|")) - 1
            self.assertEqual(
                unescaped_pipes,
                expected_pipes,
                f"Unescaped '|' inside extracted field corrupted GFM table in {mode}: {dia_chi_row}",
            )


if __name__ == "__main__":
    unittest.main()
