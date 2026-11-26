from __future__ import annotations

import io
import os
import tempfile
import unittest
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

from backend.db import get_conn, init_db, utc_now_iso
from backend.main import app


def _make_cumulative_budget_xlsx() -> bytes:
    buf = io.BytesIO()
    strings = [
        "CHỈ TIÊU",
        "SỐ THU (TỶ ĐỒNG)",
        "Thu ngân sách Tháng 6/2026",
        "45,5",
        "Lũy kế 6 tháng đầu năm 2026",
        "318,2",
    ]
    ss_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        + "".join(f"<si><t>{s}</t></si>" for s in strings)
        + "</sst>"
    )
    wb_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<sheets><sheet name="Thu chi NS" sheetId="1"/></sheets></workbook>'
    )
    rows = [
        '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>',
        '<row r="2"><c r="A2" t="s"><v>2</v></c><c r="B2" t="s"><v>3</v></c></row>',
        '<row r="3"><c r="A3" t="s"><v>4</v></c><c r="B3" t="s"><v>5</v></c></row>',
    ]
    ws_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
        + "".join(rows)
        + "</sheetData></worksheet>"
    )
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("xl/workbook.xml", wb_xml)
        zf.writestr("xl/sharedStrings.xml", ss_xml)
        zf.writestr("xl/worksheets/sheet1.xml", ws_xml)
    return buf.getvalue()


class Plan2NotebooksAndDataCenterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "plan2_nb.db"
        os.environ["UBND_DB_PATH"] = str(self.db_path)
        os.environ.pop("UBND_REQUIRE_AUTH_TOKEN", None)
        init_db(self.db_path, commune_name="Phường Chợ Quán")
        # Create a DU (Party) officer to verify cross-agency isolation
        with get_conn(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO users_rbac(
                    email, full_name, position, role, department_id,
                    private_repo_access, can_manage_docs, can_approve_doc_requests,
                    can_manage_tasks, password_hash, active, created_at,
                    agency_id, rbac_role
                ) VALUES ('canbo.du@phuong.vn', 'Lê Văn Đảng Ủy', 'Chuyên viên VPĐU', 'officer', 'DU_VP', 1, 1, 0, 1, 'x', 1, ?, 'DU', 'specialist')
                """,
                (utc_now_iso(),),
            )
            conn.commit()
        self.client = TestClient(app)
        self.ubnd_vp = {"X-Actor-Email": "canbo.vp@ubnd.vn"}
        self.du_officer = {"X-Actor-Email": "canbo.du@phuong.vn"}
        self.admin = {"X-Actor-Email": "tsh.co@tshorg.vn"}

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_notebook_answers_strictly_from_its_sources_and_refuses_ungrounded_queries(
        self,
    ) -> None:
        nb_res = self.client.post(
            "/api/ai/notebooks",
            headers=self.ubnd_vp,
            json={"title": "Hồ sơ Tiếp công dân Q4", "description": "Chuyên đề lịch tiếp dân"},
        )
        self.assertEqual(nb_res.status_code, 201)
        nb_id = nb_res.json()["notebook"]["id"]

        src_res = self.client.post(
            f"/api/ai/notebooks/{nb_id}/sources",
            headers=self.ubnd_vp,
            files={
                "file": (
                    "lich_tiep_dan.txt",
                    "Chủ tịch UBND phường trực tiếp tiếp công dân định kỳ vào sáng thứ Năm hằng tuần tại Phòng Tiếp công dân số 02.".encode("utf-8"),
                    "text/plain",
                )
            },
        )
        self.assertEqual(src_res.status_code, 201)
        src_code = src_res.json()["sources"][0]["source_code"]
        self.assertTrue(src_code.startswith("nguồn#"))

        # Grounded question present in source
        grounded = self.client.post(
            f"/api/ai/notebooks/{nb_id}/ask",
            headers=self.ubnd_vp,
            json={"question": "Chủ tịch UBND phường tiếp công dân vào ngày nào và tại phòng mấy?"},
        )
        self.assertEqual(grounded.status_code, 200)
        self.assertIn("thứ Năm", grounded.json()["reply"]["content"])
        self.assertIn(f"[doc:{src_code}]", grounded.json()["reply"]["content"])

        # Out-of-notebook question (even though Land Law exists in global KB!)
        ungrounded = self.client.post(
            f"/api/ai/notebooks/{nb_id}/ask",
            headers=self.ubnd_vp,
            json={"question": "Thời hạn hòa giải tranh chấp đất đai theo Luật Đất đai là bao nhiêu ngày?"},
        )
        self.assertEqual(ungrounded.status_code, 200)
        self.assertIn(
            "Không tìm thấy thông tin này trong các tài liệu nguồn của sổ tay",
            ungrounded.json()["reply"]["content"],
        )

        # Quick study action
        study = self.client.post(
            f"/api/ai/notebooks/{nb_id}/ask",
            headers=self.ubnd_vp,
            json={"question": "", "quick_action": "tom_tat"},
        )
        self.assertEqual(study.status_code, 200)
        self.assertIn(src_code, study.json()["reply"]["content"])

    def test_shared_notebook_and_kb_tables_enforce_agency_isolation_and_flag_cumulative_rows(
        self,
    ) -> None:
        # Share UBND notebook -> still invisible/forbidden to DU officer
        nb_id = self.client.post(
            "/api/ai/notebooks",
            headers=self.ubnd_vp,
            json={"title": "Sổ tay nội bộ UBND", "is_shared": True},
        ).json()["notebook"]["id"]

        du_list = self.client.get("/api/ai/notebooks", headers=self.du_officer).json()["notebooks"]
        self.assertFalse(any(n["id"] == nb_id for n in du_list))
        du_get = self.client.get(f"/api/ai/notebooks/{nb_id}", headers=self.du_officer)
        self.assertEqual(du_get.status_code, 403)

        # Upload cumulative budget Excel to KB Data Center
        up_kb = self.client.post(
            "/api/kb/documents/upload",
            headers=self.ubnd_vp,
            data={"doc_number": "631/BC-UBND", "title": "Báo cáo thu chi NS 6 tháng", "tier": "kho_rieng"},
            files={
                "file": (
                    "bao_cao_ns.xlsx",
                    _make_cumulative_budget_xlsx(),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
        )
        self.assertEqual(up_kb.status_code, 201)
        doc_id = up_kb.json()["document"]["id"]

        tables_res = self.client.get("/api/kb/tables", headers=self.ubnd_vp)
        self.assertEqual(tables_res.status_code, 200)
        flagged = [t for t in tables_res.json()["tables"] if t["has_cumulative_warning"]]
        self.assertGreaterEqual(len(flagged), 1)

        # DU officer cannot see UBND extracted tables
        du_tables = self.client.get("/api/kb/tables", headers=self.du_officer).json()["tables"]
        self.assertEqual(len(du_tables), 0)

        # Mark document expiring/expired and verify 3-tab review queue
        val_patch = self.client.patch(
            f"/api/kb/documents/{doc_id}/validity",
            headers=self.admin,
            json={"validity_status": "het_hieu_luc", "superseded_by": "812/BC-UBND"},
        )
        self.assertEqual(val_patch.status_code, 200)

        hieu_luc_q = self.client.get(
            "/api/kb/review-queue?tab=hieu_luc", headers=self.ubnd_vp
        )
        self.assertEqual(hieu_luc_q.status_code, 200)
        self.assertTrue(
            any(d["id"] == doc_id for d in hieu_luc_q.json()["items"])
        )


if __name__ == "__main__":
    unittest.main()
