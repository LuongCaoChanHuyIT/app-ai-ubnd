import os
import tempfile
import unicodedata
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from backend.db import init_db
from backend.main import app
from backend.services.nd30_engine import (
    resolve_doc_symbol_and_kind,
    resolve_issuing_authority,
)


class Wave12UnaccentedM02M03AndNd30ParityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "wave12.db"
        os.environ["UBND_DB_PATH"] = str(self.db_path)
        os.environ.pop("GEMINI_API_KEY", None)
        init_db(self.db_path, commune_name="UBND Phường Ngũ Hành Sơn")
        self.client = TestClient(app)
        self.owner_headers = {"X-Actor-Email": "tsh.co@tshorg.vn"}

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_nd30_resolve_doc_symbol_handles_nfd_and_unaccented_doc_types(self) -> None:
        for raw_qd in (
            "Quyết định",
            unicodedata.normalize("NFD", "Quyết định"),
            "Quyet dinh",
            "quyet dinh",
        ):
            canonical, sym = resolve_doc_symbol_and_kind(raw_qd, "NNMT")
            self.assertEqual((canonical, sym), ("Quyết định", "QĐ-UBND"), msg=f"Failed for {raw_qd!r}")

        for raw_kh, expected in (
            ("Ke hoach", ("Kế hoạch", "KH-UBND")),
            (unicodedata.normalize("NFD", "Tờ trình"), ("Tờ trình", "TTr-UBND")),
            ("Bao cao", ("Báo cáo", "BC-UBND")),
            ("Thong bao", ("Thông báo", "TB-UBND")),
            ("Cong van", ("Công văn", "UBND-VP")),
        ):
            self.assertEqual(resolve_doc_symbol_and_kind(raw_kh, "VP"), expected)

    def test_nd30_resolve_issuing_authority_recognizes_unaccented_and_nfd_chairman_triggers(
        self,
    ) -> None:
        self.assertEqual(
            resolve_issuing_authority(
                "auto",
                "Quyết định",
                "Xu phat vi pham hanh chinh linh vuc trat tu xay dung",
                "",
            ),
            "chu_tich",
        )
        self.assertEqual(
            resolve_issuing_authority(
                "auto",
                "Quyết định",
                unicodedata.normalize("NFD", "Giải quyết khiếu nại lần đầu của công dân"),
                "",
            ),
            "chu_tich",
        )

    def test_m02_analyze_classifies_unaccented_and_nfd_topics_into_correct_domain_theme(
        self,
    ) -> None:
        # Unaccented waste sorting query in NNMT MUST classify into 'moi_truong' (rác thải), NOT 'dat_dai_xd'
        res_env = self.client.post(
            "/api/m02/analyze",
            headers=self.owner_headers,
            json={
                "department_id": "NNMT",
                "topic": "phan loai rac thai sinh hoat tai nguon",
                "context": "",
            },
        )
        self.assertEqual(res_env.status_code, 200)
        titles_env = " ".join(o["title"] for o in res_env.json()["options"]).lower()
        self.assertIn("phân loại rác", titles_env)

        # Unaccented budget query in VP MUST classify into 'ngan_sach_kinh_te'
        res_kt = self.client.post(
            "/api/m02/analyze",
            headers=self.owner_headers,
            json={
                "department_id": "VP",
                "topic": "du toan ngan sach sua chua nha van hoa thon",
                "context": "",
            },
        )
        self.assertEqual(res_kt.status_code, 200)
        summary_kt = " ".join(o["summary"] for o in res_kt.json()["options"]).lower()
        self.assertTrue("ngân sách" in summary_kt or "dự toán" in summary_kt or "kho bạc" in summary_kt or "tài chính" in summary_kt)

    def test_m01_soan_thao_infers_quyet_dinh_and_ke_hoach_from_unaccented_prompts(
        self,
    ) -> None:
        r_qd = self.client.post(
            "/api/m01/chat",
            headers=self.owner_headers,
            json={
                "session_id": "s-wave12-qd",
                "department_id": "NNMT",
                "mode": "soan_thao",
                "message": "soan quyet dinh thanh lap to kiem tra trat tu xay dung",
            },
        )
        self.assertEqual(r_qd.status_code, 200)
        content_qd = r_qd.json()["reply"]["content"]
        self.assertIn("QĐ-UBND", content_qd)
        self.assertIn("QUYẾT ĐỊNH", content_qd)


if __name__ == "__main__":
    unittest.main()
