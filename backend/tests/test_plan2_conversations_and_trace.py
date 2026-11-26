from __future__ import annotations

import io
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.db import get_conn, init_db
from backend.main import app


def _make_tthc_xlsx() -> bytes:
    buf = io.BytesIO()
    strings = [
        "STT",
        "MÃ SỐ TTHC",
        "TÊN THỦ TỤC HÀNH CHÍNH",
        "THẨM QUYỀN",
        "TTHC-01",
        "Đăng ký đất đai lần đầu",
        "Cấp tỉnh",
        "TTHC-02",
        "Cấp giấy phép môi trường",
        "TTHC-03",
        "Thẩm định PCCC",
        "TTHC-04",
        "Chấp thuận chủ trương đầu tư",
        "TTHC-05",
        "Công nhận trường chuẩn quốc gia",
        "TTHC-06",
        "Đăng ký khai sinh",
        "Cấp xã",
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
        '<sheets><sheet name="Danh mục TTHC" sheetId="1"/></sheets></workbook>'
    )
    rows = [
        '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c><c r="C1" t="s"><v>2</v></c><c r="D1" t="s"><v>3</v></c></row>',
        '<row r="2"><c r="A2"><v>1</v></c><c r="B2" t="s"><v>4</v></c><c r="C2" t="s"><v>5</v></c><c r="D2" t="s"><v>6</v></c></row>',
        '<row r="3"><c r="A3"><v>2</v></c><c r="B3" t="s"><v>7</v></c><c r="C3" t="s"><v>8</v></c><c r="D3" t="s"><v>6</v></c></row>',
        '<row r="4"><c r="A4"><v>3</v></c><c r="B4" t="s"><v>9</v></c><c r="C4" t="s"><v>10</v></c><c r="D4" t="s"><v>6</v></c></row>',
        '<row r="5"><c r="A5"><v>4</v></c><c r="B5" t="s"><v>11</v></c><c r="C5" t="s"><v>12</v></c><c r="D5" t="s"><v>6</v></c></row>',
        '<row r="6"><c r="A6"><v>5</v></c><c r="B6" t="s"><v>13</v></c><c r="C6" t="s"><v>14</v></c><c r="D6" t="s"><v>6</v></c></row>',
        '<row r="7"><c r="A7"><v>6</v></c><c r="B7" t="s"><v>15</v></c><c r="C7" t="s"><v>16</v></c><c r="D7" t="s"><v>17</v></c></row>',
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


class Plan2ConversationsAndTraceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "plan2_chat.db"
        os.environ["UBND_DB_PATH"] = str(self.db_path)
        os.environ.pop("UBND_REQUIRE_AUTH_TOKEN", None)
        init_db(self.db_path, commune_name="Phường Chợ Quán")
        self.client = TestClient(app)
        self.headers = {"X-Actor-Email": "canbo.vp@ubnd.vn"}

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_persistent_conversation_uploads_xlsx_emits_verified_tool_steps_and_file_citations(
        self,
    ) -> None:
        create_res = self.client.post(
            "/api/ai/conversations",
            headers=self.headers,
            json={"mode": "nghiep_vu"},
        )
        self.assertEqual(create_res.status_code, 201)
        conv_id = create_res.json()["conversation"]["public_id"]

        up_res = self.client.post(
            f"/api/ai/conversations/{conv_id}/files",
            headers=self.headers,
            files={
                "file": (
                    "Danh_muc_TTHC.xlsx",
                    _make_tthc_xlsx(),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
        )
        self.assertEqual(up_res.status_code, 201)
        uploaded_file = up_res.json()["files"][0]
        self.assertTrue(uploaded_file["file_code"].startswith("tệp#"))

        msg_res = self.client.post(
            f"/api/ai/conversations/{conv_id}/messages",
            headers=self.headers,
            json={"message": "Có bao nhiêu thủ tục hành chính thuộc thẩm quyền cấp tỉnh trong tệp đính kèm?"},
        )
        self.assertEqual(msg_res.status_code, 200)
        messages = msg_res.json()["messages"]
        ai_msg = messages[-1]
        self.assertGreaterEqual(len(ai_msg["tool_steps"]), 2)
        self.assertTrue(all(s["exit_code"] == 0 for s in ai_msg["tool_steps"]))
        self.assertIn("5", ai_msg["content"])
        self.assertIn(f"[doc:{uploaded_file['file_code']}]", ai_msg["content"])

        fb_res = self.client.post(
            f"/api/ai/messages/{ai_msg['id']}/feedback",
            headers=self.headers,
            json={"rating": "helpful", "comment": "Đếm chính xác 5 thủ tục cấp tỉnh"},
        )
        self.assertEqual(fb_res.status_code, 200)

    def test_sensitive_session_writes_zero_sqlite_rows_and_air_gapped_mode_blocks_cloud_llm(
        self,
    ) -> None:
        with get_conn(self.db_path) as conn:
            before_convs = conn.execute("SELECT COUNT(*) AS c FROM conversations").fetchone()["c"]
            before_files = conn.execute("SELECT COUNT(*) AS c FROM conversation_files").fetchone()["c"]

        ephem_res = self.client.post(
            "/api/ai/conversations",
            headers=self.headers,
            json={"is_sensitive": True, "mode": "tham_dinh"},
        )
        self.assertEqual(ephem_res.status_code, 201)
        ephem_id = ephem_res.json()["conversation"]["public_id"]
        self.assertTrue(ephem_id.startswith("ephem_"))

        self.client.post(
            f"/api/ai/conversations/{ephem_id}/files",
            headers=self.headers,
            files={"file": ("du_thao_mat.txt", "Dự thảo báo cáo nội bộ".encode("utf-8"), "text/plain")},
        )

        with patch("backend.services.ai_engine.generate_llm_text") as mock_llm:
            turn_res = self.client.post(
                f"/api/ai/conversations/{ephem_id}/messages",
                headers=self.headers,
                json={
                    "message": "Kiểm tra dự thảo báo cáo nội bộ này",
                    "air_gapped": True,
                },
            )
            self.assertEqual(turn_res.status_code, 200)
            mock_llm.assert_not_called()
            ai_reply = turn_res.json()["messages"][-1]
            self.assertEqual(ai_reply["model_used"], "local-airgapped")

        with get_conn(self.db_path) as conn:
            after_convs = conn.execute("SELECT COUNT(*) AS c FROM conversations").fetchone()["c"]
            after_files = conn.execute("SELECT COUNT(*) AS c FROM conversation_files").fetchone()["c"]
        self.assertEqual(after_convs, before_convs)
        self.assertEqual(after_files, before_files)

        del_res = self.client.delete(f"/api/ai/conversations/{ephem_id}", headers=self.headers)
        self.assertEqual(del_res.status_code, 200)

    def test_edit_and_resend_prunes_subsequent_messages_and_live_task_cards_reflect_actor_tasks(
        self,
    ) -> None:
        cards_res = self.client.get("/api/ai/live-task-cards", headers=self.headers)
        self.assertEqual(cards_res.status_code, 200)
        self.assertEqual(len(cards_res.json()["cards"]), 4)

        conv = self.client.post(
            "/api/ai/conversations", headers=self.headers, json={"mode": "nghiep_vu"}
        ).json()["conversation"]
        cid = conv["public_id"]

        t1 = self.client.post(
            f"/api/ai/conversations/{cid}/messages",
            headers=self.headers,
            json={"message": "Thời hạn cấp giấy xác nhận tình trạng hôn nhân là mấy ngày?"},
        ).json()
        first_user_id = t1["messages"][0]["id"]

        self.client.post(
            f"/api/ai/conversations/{cid}/messages",
            headers=self.headers,
            json={"message": "Trường hợp cư trú nhiều nơi thì sao?"},
        )

        edited = self.client.post(
            f"/api/ai/conversations/{cid}/messages",
            headers=self.headers,
            json={
                "message": "Quy định thể thức công văn theo Nghị định 30/2020/NĐ-CP?",
                "edit_message_id": first_user_id,
            },
        )
        self.assertEqual(edited.status_code, 200)
        self.assertEqual(len(edited.json()["messages"]), 2)
        self.assertIn("Nghị định 30", edited.json()["messages"][0]["content"])


if __name__ == "__main__":
    unittest.main()
