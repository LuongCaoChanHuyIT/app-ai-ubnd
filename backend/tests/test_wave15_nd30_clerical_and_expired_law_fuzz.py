import tempfile
import unicodedata
import unittest
from pathlib import Path

from backend.db import init_db
from backend.services.nd30_engine import (
    audit_nd30_draft,
    build_nd30_draft,
    clean_subject_title,
    format_legal_basis_line,
    parse_commune_identity,
)


class Wave15Nd30ClericalAndExpiredLawFuzzTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp_dir.cleanup)
        self.db_path = Path(self.tmp_dir.name) / "wave15.db"
        init_db(self.db_path, commune_name="UBND Phường Trung Tâm")
    def test_parse_commune_identity_supports_nfd_dac_khu_and_roman_wards(self) -> None:
        # 1. NFD decomposed commune name must strip "Ủy ban nhân dân" and "Phường" cleanly
        nfd_name = unicodedata.normalize("NFD", "Ủy ban nhân dân Phường Bến Nghé")
        unit_upper, unit_disp, place = parse_commune_identity(nfd_name)
        self.assertEqual(unit_upper, "PHƯỜNG BẾN NGHÉ")
        self.assertEqual(unit_disp, "Phường Bến Nghé")
        self.assertEqual(place, "Bến Nghé")

        # 2. Law 65/2025/QH15 "Đặc khu" administrative unit
        u2, d2, p2 = parse_commune_identity("UBND Đặc khu Phú Quốc")
        self.assertEqual(u2, "ĐẶC KHU PHÚ QUỐC")
        self.assertEqual(d2, "Đặc khu Phú Quốc")
        self.assertEqual(p2, "Phú Quốc")

        # 3. Roman-numeral ward ("Phường IV") must preserve "Phường IV" in dateline just like "Phường 1"
        _, _, p_roman = parse_commune_identity("UBND Phường IV")
        self.assertEqual(p_roman, "Phường IV")

        # 4. Hyphenated place name preserved intact
        _, _, p_hyphen = parse_commune_identity("UBND Phường Phan Rang - Tháp Chàm")
        self.assertEqual(p_hyphen, "Phan Rang - Tháp Chàm")

    def test_clean_subject_title_strips_nfd_and_unaccented_ve_viec_and_doc_type(self) -> None:
        nfd_subj = unicodedata.normalize("NFD", "Về việc: Về việc rà soát hộ nghèo")
        self.assertEqual(
            clean_subject_title(nfd_subj, "Quyết định"),
            "Về việc rà soát hộ nghèo",
        )
        self.assertEqual(
            clean_subject_title("Ve viec ra soat ho ngheo", "Công văn"),
            "V/v ra soat ho ngheo",
        )
        self.assertEqual(
            clean_subject_title("Ke hoach ve viec trien khai chuyen doi so", "Kế hoạch"),
            "Trien khai chuyen doi so",
        )

    def test_format_legal_basis_line_strips_duplicate_doc_number_in_title(self) -> None:
        clause = format_legal_basis_line(
            {
                "doc_number": "102/2026/NĐ-CP",
                "doc_type": "Nghị định",
                "title": "Nghị định số 102/2026/NĐ-CP quy định về quản lý chợ dân sinh",
                "issuer": "Chính phủ",
                "issued_date": "2026-02-05",
            }
        )
        self.assertEqual(
            clause,
            "Căn cứ Nghị định số 102/2026/NĐ-CP ngày 05 tháng 02 năm 2026 của Chính phủ quy định về quản lý chợ dân sinh;",
        )
        self.assertNotIn("về số 102/2026/NĐ-CP", clause)

    def test_audit_nd30_draft_catches_nfd_and_unaccented_expired_laws(self) -> None:
        base_draft = build_nd30_draft(
            department={"id": "NNMT", "code": "NNMT", "name": "Phòng Kinh tế, Hạ tầng và Đô thị"},
            doc_type="Quyết định",
            title="Kiểm tra hiện trạng sử dụng đất",
            key_points="Rà soát hồ sơ địa chính",
            db_path=self.db_path,
        )["draft_text"]

        # Variant A: NFD decomposed "Nghị định 91/2019/NĐ-CP"
        nfd_expired = base_draft.replace(
            "QUYẾT ĐỊNH:",
            unicodedata.normalize("NFD", "Căn cứ Nghị định số 91/2019/NĐ-CP;\nQUYẾT ĐỊNH:"),
        )
        rep_a = audit_nd30_draft("NNMT", "Quyết định", nfd_expired)
        self.assertIn("EXPIRED_LEGAL_BASIS", {i["code"] for i in rep_a["issues"]})

        # Variant B: Unaccented ASCII "91/2019/ND-CP" and "Luat Dat dai nam 2013"
        ascii_expired = base_draft.replace(
            "QUYẾT ĐỊNH:",
            "Căn cứ Nghị định số 91/2019/ND-CP và Luat Dat dai nam 2013;\nQUYẾT ĐỊNH:",
        )
        rep_b = audit_nd30_draft("NNMT", "Quyết định", ascii_expired)
        self.assertIn("EXPIRED_LEGAL_BASIS", {i["code"] for i in rep_b["issues"]})


if __name__ == "__main__":
    unittest.main()
