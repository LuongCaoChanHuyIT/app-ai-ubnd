import os
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from backend.db import DEFAULT_DEMO_PASSWORD, init_db
from backend.main import app


class Wave27StarterPromptsAndSampleTopicsGroundingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp_dir.cleanup)
        self.db_path = Path(self.tmp_dir.name) / "wave27.db"
        self.prev_db_env = os.environ.get("UBND_DB_PATH")
        os.environ["UBND_DB_PATH"] = str(self.db_path)
        os.environ.pop("GEMINI_API_KEY", None)
        init_db(self.db_path)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

        login = self.client.post(
            "/api/auth/login",
            json={"email": "tsh.co@tshorg.vn", "password": DEFAULT_DEMO_PASSWORD},
        )
        self.assertEqual(login.status_code, 200)
        self.headers = {
            "Authorization": f"Bearer {login.json()['token']}",
            "X-Actor-Email": "tsh.co@tshorg.vn",
            "X-Tenant-Slug": "default",
        }

    def tearDown(self) -> None:
        if self.prev_db_env is None:
            os.environ.pop("UBND_DB_PATH", None)
        else:
            os.environ["UBND_DB_PATH"] = self.prev_db_env

    def test_all_12_m01_starter_prompts_and_4_m02_sample_topics_return_grounded_responses(self) -> None:
        starters = [
            (
                "VP",
                "nghiep_vu",
                "Hướng dẫn quy trình tiếp nhận, số hóa hồ sơ hộ tịch và tái sử dụng dữ liệu theo Nghị định 61/2018/NĐ-CP và Nghị định 107/2021/NĐ-CP.",
            ),
            (
                "VP",
                "soan_thao",
                "Soạn thông báo lịch tiếp công dân định kỳ của Chủ tịch UBND phường trong tháng 11/2026.",
            ),
            (
                "VP",
                "tham_dinh",
                "Phân biệt thẩm quyền ban hành văn bản giữa tập thể UBND cấp xã và Chủ tịch UBND cấp xã theo Luật Tổ chức chính quyền địa phương.",
            ),
            (
                "KT",
                "nghiep_vu",
                "Quy trình rà soát chứng từ đề nghị thanh toán chi thường xuyên ngân sách cấp xã cần đối chiếu những tài liệu nào?",
            ),
            (
                "KT",
                "soan_thao",
                "Soạn công văn đôn đốc các bộ phận gửi dự toán kinh phí hoạt động năm 2027.",
            ),
            (
                "KT",
                "tham_dinh",
                "Thẩm định thẩm quyền quyết định điều chỉnh dự toán ngân sách cấp xã trình HĐND cùng cấp.",
            ),
            (
                "VHXH",
                "nghiep_vu",
                "Hướng dẫn rà soát điều kiện, hồ sơ đề nghị hưởng trợ cấp bảo trợ xã hội hàng tháng tại cấp xã.",
            ),
            (
                "VHXH",
                "soan_thao",
                "Soạn kế hoạch tuyên truyền xây dựng đời sống văn hóa khu dân cư cuối năm 2026.",
            ),
            (
                "VHXH",
                "tham_dinh",
                "Thẩm định danh sách rà soát hộ cận nghèo và quy trình niêm yết công khai tại trụ sở UBND.",
            ),
            (
                "NNMT",
                "nghiep_vu",
                "Quy định thời hạn và thành phần hội đồng hòa giải tranh chấp đất đai tại UBND cấp xã theo Luật Đất đai 2024.",
            ),
            (
                "NNMT",
                "soan_thao",
                "Soạn thông báo mời các hộ liền kề tham gia buổi xác minh thực địa ranh giới thửa đất.",
            ),
            (
                "NNMT",
                "tham_dinh",
                "Thẩm định quy trình xác nhận nguồn gốc sử dụng đất và hiện trạng không có tranh chấp tại cấp xã.",
            ),
        ]

        for idx, (dept, mode, prompt) in enumerate(starters):
            with self.subTest(dept=dept, mode=mode):
                r = self.client.post(
                    "/api/m01/chat",
                    headers=self.headers,
                    json={
                        "session_id": f"sess-w27-{idx}",
                        "department_id": dept,
                        "mode": mode,
                        "message": prompt,
                    },
                )
                self.assertEqual(r.status_code, 200)
                reply = r.json()["reply"]
                if mode in {"nghiep_vu", "tham_dinh"}:
                    self.assertTrue(
                        len(reply["citations"]) >= 1,
                        f"{dept}/{mode} starter returned 0 grounded citations!",
                    )
                else:
                    self.assertIn("CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM", reply["content"])

        sample_topics = {
            "VP": "Nâng cao tỷ lệ hồ sơ trực tuyến toàn trình tại Bộ phận Một cửa UBND xã, phường năm 2026",
            "KT": "Giải pháp tăng cường hiệu quả quản lý thu - chi ngân sách và hỗ trợ hộ kinh doanh chuyển đổi số",
            "VHXH": "Mô hình phối hợp chi trả an sinh xã hội không dùng tiền mặt cho người cao tuổi và đối tượng bảo trợ",
            "NNMT": "Giải pháp giám sát trật tự xây dựng và phân loại rác thải sinh hoạt tại nguồn cấp xã, phường",
        }
        for dept, topic in sample_topics.items():
            with self.subTest(m02_dept=dept):
                r = self.client.post(
                    "/api/m02/analyze",
                    headers=self.headers,
                    json={
                        "department_id": dept,
                        "topic": topic,
                        "context": "Địa bàn đông dân cư, cần phương án khả thi.",
                    },
                )
                self.assertEqual(r.status_code, 200)
                opts = r.json()["options"]
                self.assertEqual([o["code"] for o in opts], ["Phương án A", "Phương án B", "Phương án C"])


if __name__ == "__main__":
    unittest.main()
