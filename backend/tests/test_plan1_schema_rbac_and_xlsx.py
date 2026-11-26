from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from fastapi import HTTPException

from backend.auth import (
    CANONICAL_RBAC_ROLES,
    ActorContext,
    assert_agency_and_security_access,
    resolve_canonical_rbac_role,
)
from backend.db import get_conn, init_db, serialize_rbac_user
from backend.services.doc_parser import FileTooLargeError, parse_document_full
from backend.services.table_inspector import (
    detect_cumulative_row_hazard,
    extract_xlsx_structured,
)

EXPECTED_15_FIELDS = {
    "ANTT",
    "CCHC",
    "CNTT",
    "DD",
    "DT",
    "GD",
    "GT",
    "HC",
    "KHAC",
    "KT",
    "LDTBXH",
    "MT",
    "TP",
    "VHXH",
    "YT",
}


class Plan1SchemaAndAclTests(unittest.TestCase):
    def test_init_db_seeds_three_agencies_fifteen_fields_and_preserves_four_core_departments(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "ward_test.db"
            init_db(db_path, commune_name="Phường Chợ Quán")

            with get_conn(db_path) as conn:
                agencies = {
                    str(r["code"])
                    for r in conn.execute("SELECT code FROM agencies").fetchall()
                }
                self.assertEqual(agencies, {"UBND", "DU", "UBMTTQ"})

                fields = {
                    str(r["code"])
                    for r in conn.execute("SELECT code FROM admin_fields").fetchall()
                }
                self.assertEqual(fields, EXPECTED_15_FIELDS)

                dept_rows = conn.execute(
                    "SELECT id, agency_id FROM departments"
                ).fetchall()
                dept_map = {str(r["id"]): str(r["agency_id"]) for r in dept_rows}
                for core_id in ("VP", "KT", "VHXH", "NNMT"):
                    self.assertEqual(dept_map.get(core_id), "UBND")
                for ext_id in ("DU_XD", "DU_VP", "DU_UBKT", "TTPVHCC"):
                    self.assertIn(ext_id, dept_map)

                ward = conn.execute("SELECT * FROM ward_profile LIMIT 1").fetchone()
                self.assertIsNotNone(ward)
                self.assertEqual(str(ward["unit_type"]), "Phường")

    def test_legacy_owner_and_officer_roles_map_cleanly_to_canonical_six_roles(
        self,
    ) -> None:
        self.assertEqual(
            CANONICAL_RBAC_ROLES,
            (
                "super_admin",
                "ward_admin",
                "agency_leader",
                "dept_head",
                "clerk",
                "specialist",
            ),
        )
        self.assertEqual(resolve_canonical_rbac_role("owner", ""), "super_admin")
        self.assertEqual(resolve_canonical_rbac_role("officer", ""), "specialist")
        self.assertEqual(resolve_canonical_rbac_role("officer", "clerk"), "clerk")

        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "rbac_test.db"
            init_db(db_path)
            with get_conn(db_path) as conn:
                owner_row = conn.execute(
                    "SELECT * FROM users_rbac WHERE role = 'owner' LIMIT 1"
                ).fetchone()
                officer_row = conn.execute(
                    "SELECT * FROM users_rbac WHERE role = 'officer' LIMIT 1"
                ).fetchone()
                serialized_owner = serialize_rbac_user(owner_row)
                serialized_officer = serialize_rbac_user(officer_row)
                self.assertEqual(serialized_owner["rbac_role"], "super_admin")
                self.assertEqual(serialized_owner["agency_id"], "UBND")
                self.assertEqual(serialized_officer["rbac_role"], "specialist")
                self.assertEqual(serialized_officer["agency_id"], "UBND")

    def test_assert_agency_and_security_access_blocks_cross_agency_and_unassigned_secret_docs(
        self,
    ) -> None:
        ubnd_specialist = ActorContext(
            email="cv.vp@ubnd.vn",
            full_name="Nguyễn Văn Chuyên",
            position="Chuyên viên",
            role="officer",
            department_id="VP",
            private_repo_access=True,
            can_manage_docs=False,
            can_approve_doc_requests=False,
            can_manage_tasks=True,
            tenant_slug="default",
            db_path=Path("/tmp/nonexistent.db"),
            commune_name="Phường Chợ Quán",
            rbac_role="specialist",
            agency_id="UBND",
        )
        ubnd_leader = ActorContext(
            email="ct@ubnd.vn",
            full_name="Lê Văn Chủ Tịch",
            position="Chủ tịch UBND",
            role="officer",
            department_id="VP",
            private_repo_access=True,
            can_manage_docs=True,
            can_approve_doc_requests=True,
            can_manage_tasks=True,
            tenant_slug="default",
            db_path=Path("/tmp/nonexistent.db"),
            commune_name="Phường Chợ Quán",
            rbac_role="agency_leader",
            agency_id="UBND",
        )
        ward_admin = ActorContext(
            email="admin@ubnd.vn",
            full_name="Quản Trị Địa Phương",
            position="Quản trị viên",
            role="owner",
            department_id="VP",
            private_repo_access=True,
            can_manage_docs=True,
            can_approve_doc_requests=True,
            can_manage_tasks=True,
            tenant_slug="default",
            db_path=Path("/tmp/nonexistent.db"),
            commune_name="Phường Chợ Quán",
            rbac_role="ward_admin",
            agency_id="UBND",
        )

        # Cross-agency Party (DU) record blocked for UBND specialist
        with self.assertRaises(HTTPException) as ctx_du:
            assert_agency_and_security_access(
                ubnd_specialist,
                resource_agency_id="DU",
                security_level="thuong",
            )
        self.assertEqual(ctx_du.exception.status_code, 403)

        # Allowed when cross-assigned explicitly
        assert_agency_and_security_access(
            ubnd_specialist,
            resource_agency_id="DU",
            security_level="thuong",
            assigned_emails=["cv.vp@ubnd.vn"],
        )

        # Ward admin allowed across agencies
        assert_agency_and_security_access(
            ward_admin,
            resource_agency_id="DU",
            security_level="mat",
        )

        # Confidential ('mat') blocked for unassigned specialist in same agency
        with self.assertRaises(HTTPException) as ctx_mat:
            assert_agency_and_security_access(
                ubnd_specialist,
                resource_agency_id="UBND",
                security_level="mat",
            )
        self.assertEqual(ctx_mat.exception.status_code, 403)

        # Agency leader of same agency allowed on 'mat'
        assert_agency_and_security_access(
            ubnd_leader,
            resource_agency_id="UBND",
            security_level="mat",
        )


def _build_sample_xlsx_bytes(*, big_pad_bytes: int = 0) -> bytes:
    import io
    import zipfile

    buf = io.BytesIO()
    shared_strings = [
        "ỦY BAN NHÂN DÂN PHƯỜNG CHỢ QUÁN - Số: 215/QĐ-UBND ngày 15/11/2026",
        "STT",
        "MÃ TTHC",
        "TÊN THỦ TỤC HÀNH CHÍNH",
        "THẨM QUYỀN",
        "TTHC-01",
        "Đăng ký đất đai lần đầu",
        "Cấp tỉnh",
        "TTHC-02",
        "Cấp giấy phép môi trường",
        "TTHC-03",
        "Thẩm định thiết kế PCCC",
        "TTHC-04",
        "Chấp thuận chủ trương đầu tư",
        "TTHC-05",
        "Công nhận trường chuẩn quốc gia",
        "TTHC-06",
        "Đăng ký khai sinh",
        "Cấp xã",
        "Ghi chú nội bộ ẩn",
    ]
    ss_items = "".join(f"<si><t>{s}</t></si>" for s in shared_strings)
    if big_pad_bytes > 0:
        ss_items += f"<si><t>{'A' * big_pad_bytes}</t></si>"
    ss_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" count="{len(shared_strings)}">{ss_items}</sst>'
    )
    rels_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet2.xml"/>'
        "</Relationships>"
    )
    wb_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        "<sheets>"
        '<sheet name="Danh mục TTHC" sheetId="1" r:id="rId1"/>'
        '<sheet name="Sheet nháp ẩn" sheetId="2" state="hidden" r:id="rId2"/>'
        "</sheets></workbook>"
    )
    sheet1_rows = [
        '<row r="1"><c r="A1" t="s"><v>0</v></c></row>',
        '<row r="2"><c r="A2" t="s"><v>1</v></c><c r="B2" t="s"><v>2</v></c><c r="C2" t="s"><v>3</v></c><c r="D2" t="s"><v>4</v></c></row>',
        '<row r="3"><c r="A3"><v>1</v></c><c r="B3" t="s"><v>5</v></c><c r="C3" t="s"><v>6</v></c><c r="D3" t="s"><v>7</v></c></row>',
        '<row r="4"><c r="A4"><v>2</v></c><c r="B4" t="s"><v>8</v></c><c r="C4" t="s"><v>9</v></c><c r="D4" t="s"><v>7</v></c></row>',
        '<row r="5"><c r="A5"><v>3</v></c><c r="B5" t="s"><v>10</v></c><c r="C5" t="s"><v>11</v></c><c r="D5" t="s"><v>7</v></c></row>',
        '<row r="6"><c r="A6"><v>4</v></c><c r="B6" t="s"><v>12</v></c><c r="C6" t="s"><v>13</v></c><c r="D6" t="s"><v>7</v></c></row>',
        '<row r="7"><c r="A7"><v>5</v></c><c r="B7" t="s"><v>14</v></c><c r="C7" t="s"><v>15</v></c><c r="D7" t="s"><v>7</v></c></row>',
        '<row r="8"><c r="A8"><v>6</v></c><c r="B8" t="s"><v>16</v></c><c r="C8" t="s"><v>17</v></c><c r="D8" t="s"><v>18</v></c></row>',
    ]
    sheet1_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
        + "".join(sheet1_rows)
        + "</sheetData></worksheet>"
    )
    sheet2_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
        '<row r="1"><c r="A1" t="s"><v>19</v></c></row>'
        "</sheetData></worksheet>"
    )
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("xl/_rels/workbook.xml.rels", rels_xml)
        zf.writestr("xl/workbook.xml", wb_xml)
        zf.writestr("xl/sharedStrings.xml", ss_xml)
        zf.writestr("xl/worksheets/sheet1.xml", sheet1_xml)
        zf.writestr("xl/worksheets/sheet2.xml", sheet2_xml)
    return buf.getvalue()


class Plan1XlsxAndMetadataParserTests(unittest.TestCase):
    def test_xlsx_parser_extracts_multiple_sheets_flags_hidden_sheet_and_counts_rows(
        self,
    ) -> None:
        raw_xlsx = _build_sample_xlsx_bytes()
        parsed = parse_document_full("Phu_luc_Danh_muc_TTHC.xlsx", raw_xlsx)
        self.assertIn("Đăng ký đất đai lần đầu", parsed["extracted_text"])
        self.assertEqual(len(parsed["toc_segments"]), 2)
        hidden_segs = [s for s in parsed["toc_segments"] if s.get("is_hidden_sheet")]
        self.assertEqual(len(hidden_segs), 1)
        self.assertIn("Sheet nháp ẩn", hidden_segs[0]["title"])
        self.assertTrue(
            any("Sheet nháp ẩn" in w for w in parsed["warnings"]),
            msg=f"Expected hidden sheet warning in {parsed['warnings']}",
        )
        self.assertEqual(parsed["doc_profile"]["doc_number"], "215/QĐ-UBND")
        self.assertIn("UBND", parsed["doc_profile"]["issuer"].upper())

    def test_cumulative_row_detector_flags_mixed_monthly_and_six_month_cumulative_rows(
        self,
    ) -> None:
        rows = [
            ["Chỉ tiêu", "Số liệu", "Đơn vị"],
            ["Thu ngân sách Tháng 6/2026", "45,2", "Tỷ đồng"],
            ["Lũy kế 6 tháng đầu năm 2026", "312,8", "Tỷ đồng"],
        ]
        flagged, detail = detect_cumulative_row_hazard(rows)
        self.assertTrue(flagged)
        self.assertIn("lũy kế", detail.lower())

        clean_rows = [
            ["Chỉ tiêu", "Tháng 5", "Tháng 6"],
            ["Hồ sơ đúng hạn", "120", "135"],
        ]
        flagged_clean, _ = detect_cumulative_row_hazard(clean_rows)
        self.assertFalse(flagged_clean)

    def test_xlsx_oversized_xml_stream_raises_file_too_large_error_before_unbounded_read(
        self,
    ) -> None:
        oversized = _build_sample_xlsx_bytes(big_pad_bytes=64 * 1024)
        with self.assertRaises(FileTooLargeError):
            extract_xlsx_structured(oversized, max_xml_bytes=16 * 1024)


if __name__ == "__main__":
    unittest.main()
