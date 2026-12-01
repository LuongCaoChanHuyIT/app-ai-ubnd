from __future__ import annotations

import os
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from backend.db import get_conn, hash_password, init_db, utc_now_iso
from backend.main import app
from backend.services.tool_trace import (
    ROLE_DEFAULT_CARD_KEYS,
    WORK_CARD_CATALOG,
    compute_actor_work_card_buckets,
    resolve_work_card_role_profile,
    select_dynamic_work_cards,
)
from backend.routers.ai_conversations import (
    HELD_ATTACHMENT_NOTICE,
    compute_file_attention_warning,
    detect_confidential_marker,
)


class TestDynamicWorkCards(unittest.TestCase):
    def setUp(self) -> None:
        self._prev_db = os.environ.get("UBND_DB_PATH")
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "ai_3pane_parity.db"
        os.environ["UBND_DB_PATH"] = str(self.db_path)
        os.environ.pop("UBND_REQUIRE_AUTH_TOKEN", None)
        init_db(self.db_path, commune_name="Phường Chợ Quán")
        self.client = TestClient(app)
        now = utc_now_iso()
        pwd = hash_password("Ubnd@2026")

        with get_conn(self.db_path) as conn:
            personas = [
                ("leader.ubnd@ubnd.vn", "Lê Chủ Tịch", "Chủ tịch UBND", "officer", "agency_leader", "UBND", "KT", 1, 1, 1, 1),
                ("office.ubnd@ubnd.vn", "Đặng Chánh VP", "Phó Chủ tịch kiêm Chánh VP", "officer", "agency_leader", "UBND", "VP", 1, 1, 1, 1),
                ("dept.kt@ubnd.vn", "Trần Trưởng Phòng KT", "Trưởng phòng Kinh tế", "officer", "dept_head", "UBND", "KT", 1, 1, 1, 1),
                ("clerk.vp@ubnd.vn", "Võ Văn Thư", "Văn thư lưu trữ", "officer", "clerk", "UBND", "VP", 1, 1, 0, 1),
            ]
            for email, fname, pos, role, rbac, ag, dept, priv, mdoc, adoc, mtask in personas:
                conn.execute(
                    """
                    INSERT INTO users_rbac(
                        email, full_name, position, role, rbac_role, agency_id, department_id,
                        private_repo_access, can_manage_docs, can_approve_doc_requests,
                        can_manage_tasks, password_hash, active, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                    """,
                    (email, fname, pos, role, rbac, ag, dept, priv, mdoc, adoc, mtask, pwd, now),
                )
            conn.commit()

    def tearDown(self) -> None:
        if self._prev_db is None:
            os.environ.pop("UBND_DB_PATH", None)
        else:
            os.environ["UBND_DB_PATH"] = self._prev_db
        self._tmp.cleanup()

    def _auth_headers(self, email: str) -> dict[str, str]:
        res = self.client.post(
            "/api/auth/login",
            json={"email": email, "password": "Ubnd@2026", "tenant_slug": "default"},
        )
        self.assertEqual(res.status_code, 200, msg=res.text)
        tok = res.json()["token"]
        return {
            "Authorization": f"Bearer {tok}",
            "X-Actor-Email": email,
            "X-Tenant-Slug": "default",
        }

    def test_specialist_gets_staff_default_four_cards_and_urgent_overdue_flag(self) -> None:
        overdue_iso = (date.today() - timedelta(days=2)).isoformat()
        with get_conn(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO tasks(
                    title, description, department_id, agency_id, assignee, due_date, priority,
                    status, workflow_stage, progress, created_at, updated_at
                ) VALUES (?, ?, 'VP', 'UBND', 'canbo.vp@ubnd.vn', ?, 'cao', 'dang_thuc_hien', 'dang_xu_ly', 30, ?, ?)
                """,
                ("Xác minh hồ sơ hộ tịch quá hạn", "Kiểm tra ngay", overdue_iso, utc_now_iso(), utc_now_iso()),
            )
            conn.commit()

        res = self.client.get(
            "/api/ai/live-task-cards",
            headers=self._auth_headers("canbo.vp@ubnd.vn"),
        )
        self.assertEqual(res.status_code, 200, msg=res.text)
        body = res.json()
        self.assertEqual(body["role_profile"], "staff")
        cards = body["cards"]
        self.assertEqual(
            [c["key"] for c in cards],
            ["moi_giao", "dang_xu_ly", "qua_han_sap_han", "cho_duyet"],
        )
        self.assertEqual(
            [c["title"] for c in cards],
            ["Việc mới được giao", "Đang xử lý", "Quá hạn, sắp đến hạn", "Đã nộp, chờ duyệt"],
        )
        can_han_card = next(c for c in cards if c["key"] == "qua_han_sap_han")
        self.assertGreaterEqual(can_han_card["count"], 1)
        self.assertTrue(can_han_card["urgent"])

    def test_clerk_department_office_and_leader_receive_distinct_role_cards(self) -> None:
        self.assertEqual(len(WORK_CARD_CATALOG), 11)
        self.assertEqual(set(ROLE_DEFAULT_CARD_KEYS.keys()), {"leader", "office", "department", "clerk", "staff"})

        with get_conn(self.db_path) as conn:
            conn.execute("UPDATE incoming_documents SET status = 'da_xu_ly'")
            conn.commit()

        clerk_res = self.client.get(
            "/api/ai/live-task-cards",
            headers=self._auth_headers("clerk.vp@ubnd.vn"),
        )
        self.assertEqual(clerk_res.status_code, 200)
        self.assertEqual(clerk_res.json()["role_profile"], "clerk")
        self.assertEqual(
            [c["key"] for c in clerk_res.json()["cards"]],
            ["cho_trinh", "moi_giao", "qua_han_sap_han", "vb_den_gan_day"],
        )

        leader_res = self.client.get(
            "/api/ai/live-task-cards",
            headers=self._auth_headers("leader.ubnd@ubnd.vn"),
        )
        self.assertEqual(leader_res.status_code, 200)
        self.assertEqual(leader_res.json()["role_profile"], "leader")
        self.assertEqual(
            [c["key"] for c in leader_res.json()["cards"]],
            ["cho_giao", "duyet_ket_qua", "duyet_gia_han", "tinh_hinh"],
        )

        dept_res = self.client.get(
            "/api/ai/live-task-cards",
            headers=self._auth_headers("dept.kt@ubnd.vn"),
        )
        self.assertEqual(dept_res.status_code, 200)
        self.assertEqual(dept_res.json()["role_profile"], "department")
        self.assertEqual(
            [c["key"] for c in dept_res.json()["cards"]],
            ["cho_giao_tiep", "duyet_ket_qua", "qua_han_sap_han", "duyet_gia_han"],
        )

        office_res = self.client.get(
            "/api/ai/live-task-cards",
            headers=self._auth_headers("office.ubnd@ubnd.vn"),
        )
        self.assertEqual(office_res.status_code, 200)
        self.assertEqual(office_res.json()["role_profile"], "office")
        self.assertEqual(
            [c["key"] for c in office_res.json()["cards"]],
            ["cho_trinh", "duyet_ket_qua", "duyet_gia_han", "qua_han_sap_han"],
        )

    def test_dynamic_promotion_replaces_zero_slot_without_leaking_dept_only_card(self) -> None:
        empty_buckets = {
            key: {"count": 0, "urgent": False, "items": []}
            for key in WORK_CARD_CATALOG
        }
        empty_buckets["moi_giao"]["count"] = 2
        empty_buckets["dang_xu_ly"]["count"] = 1
        empty_buckets["cho_giao"]["count"] = 2
        empty_buckets["cho_giao_tiep"]["count"] = 4

        promoted = select_dynamic_work_cards("staff", empty_buckets)
        promoted_keys = [c["key"] for c in promoted]
        self.assertEqual(len(promoted_keys), 4)
        self.assertIn("cho_giao", promoted_keys)
        self.assertNotIn("cho_giao_tiep", promoted_keys)
        self.assertEqual(promoted_keys[-1], "cho_giao")


class TestConfidentialFileQuarantine(unittest.TestCase):
    def setUp(self) -> None:
        self._prev_db = os.environ.get("UBND_DB_PATH")
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "ai_3pane_quarantine.db"
        os.environ["UBND_DB_PATH"] = str(self.db_path)
        os.environ.pop("UBND_REQUIRE_AUTH_TOKEN", None)
        init_db(self.db_path, commune_name="Phường Chợ Quán")
        self.client = TestClient(app)

    def tearDown(self) -> None:
        if self._prev_db is None:
            os.environ.pop("UBND_DB_PATH", None)
        else:
            os.environ["UBND_DB_PATH"] = self._prev_db
        self._tmp.cleanup()

    def _auth_headers(self, email: str) -> dict[str, str]:
        res = self.client.post(
            "/api/auth/login",
            json={"email": email, "password": "Ubnd@2026", "tenant_slug": "default"},
        )
        self.assertEqual(res.status_code, 200, msg=res.text)
        tok = res.json()["token"]
        return {
            "Authorization": f"Bearer {tok}",
            "X-Actor-Email": email,
            "X-Tenant-Slug": "default",
        }

    def test_mat_stamped_upload_is_quarantined_and_excluded_from_ai_until_approved(self) -> None:
        vp_hdr = self._auth_headers("canbo.vp@ubnd.vn")
        conv_res = self.client.post("/api/ai/conversations", headers=vp_hdr, json={"mode": "nghiep_vu"})
        self.assertEqual(conv_res.status_code, 201)
        cid = conv_res.json()["conversation"]["public_id"]

        secret_payload = "UBND PHƯỜNG CHỢ QUÁN\nMẬT\nMã ngân sách dự phòng đặc biệt: 987654\n".encode("utf-8")
        up_res = self.client.post(
            f"/api/ai/conversations/{cid}/files",
            headers=vp_hdr,
            files={"file": ("bao_cao_ngan_sach.txt", secret_payload, "text/plain")},
        )
        self.assertEqual(up_res.status_code, 201, msg=up_res.text)
        f_item = up_res.json()["files"][0]
        self.assertEqual(f_item["hold_status"], "held")
        self.assertEqual(f_item["status"], HELD_ATTACHMENT_NOTICE)

        # While quarantined, AI must NOT see or leak "987654"
        turn_before = self.client.post(
            f"/api/ai/conversations/{cid}/messages",
            headers=vp_hdr,
            json={"message": "Mã ngân sách dự phòng đặc biệt trong tệp đính kèm là bao nhiêu?"},
        )
        self.assertEqual(turn_before.status_code, 200)
        reply_before = turn_before.json()["messages"][-1]["content"]
        self.assertNotIn("987654", reply_before)

        # Officer explicitly approves held file
        app_res = self.client.post(
            f"/api/ai/conversations/{cid}/files/{f_item['id']}/approve-held",
            headers=vp_hdr,
        )
        self.assertEqual(app_res.status_code, 200, msg=app_res.text)
        self.assertEqual(app_res.json()["file"]["hold_status"], "ready")

        with get_conn(self.db_path) as conn:
            audit_row = conn.execute(
                "SELECT * FROM audit_logs WHERE action = 'APPROVE_HELD_FILE' ORDER BY id DESC LIMIT 1"
            ).fetchone()
            self.assertIsNotNone(audit_row)

        turn_after = self.client.post(
            f"/api/ai/conversations/{cid}/messages",
            headers=vp_hdr,
            json={"message": "Tóm tắt nội dung và mã ngân sách dự phòng đặc biệt trong tệp đính kèm."},
        )
        self.assertEqual(turn_after.status_code, 200)
        reply_after = turn_after.json()["messages"][-1]["content"]
        self.assertIn("987654", reply_after)

    def test_cross_actor_cannot_approve_other_officer_held_file(self) -> None:
        vp_hdr = self._auth_headers("canbo.vp@ubnd.vn")
        kt_hdr = self._auth_headers("canbo.kt@ubnd.vn")
        cid = self.client.post("/api/ai/conversations", headers=vp_hdr, json={}).json()["conversation"]["public_id"]
        up = self.client.post(
            f"/api/ai/conversations/{cid}/files",
            headers=vp_hdr,
            files={"file": ("tai_lieu.txt", "TỐI MẬT\nNội dung mật".encode("utf-8"), "text/plain")},
        )
        fid = up.json()["files"][0]["id"]

        res_other = self.client.post(
            f"/api/ai/conversations/{cid}/files/{fid}/approve-held",
            headers=kt_hdr,
        )
        self.assertEqual(res_other.status_code, 404)

    def test_zero_char_and_over_150k_char_attention_warnings(self) -> None:
        self.assertFalse(detect_confidential_marker("quy_hoach_mat_bang.xlsx", "Bảng quy hoạch sử dụng đất", "thuong"))
        self.assertTrue(detect_confidential_marker("bao_cao_[MẬT].docx", "Nội dung bình thường", "thuong"))
        w_empty = compute_file_attention_warning(0, "ready")
        self.assertIsNotNone(w_empty)
        self.assertEqual(w_empty["short"], "không trích được chữ")
        w_long = compute_file_attention_warning(160_000, "ready")
        self.assertIsNotNone(w_long)
        self.assertEqual(w_long["short"], "dài, AI chỉ đọc ~60 trang đầu")
        self.assertIsNone(compute_file_attention_warning(2_500, "ready"))
        self.assertIsNone(compute_file_attention_warning(0, "held"))


class TestStreamingAndTaggedFeedback(unittest.TestCase):
    def setUp(self) -> None:
        self._prev_db = os.environ.get("UBND_DB_PATH")
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "ai_3pane_stream.db"
        os.environ["UBND_DB_PATH"] = str(self.db_path)
        os.environ.pop("UBND_REQUIRE_AUTH_TOKEN", None)
        init_db(self.db_path, commune_name="Phường Chợ Quán")
        self.client = TestClient(app)

    def tearDown(self) -> None:
        if self._prev_db is None:
            os.environ.pop("UBND_DB_PATH", None)
        else:
            os.environ["UBND_DB_PATH"] = self._prev_db
        self._tmp.cleanup()

    def _auth_headers(self, email: str) -> dict[str, str]:
        res = self.client.post(
            "/api/auth/login",
            json={"email": email, "password": "Ubnd@2026", "tenant_slug": "default"},
        )
        self.assertEqual(res.status_code, 200)
        tok = res.json()["token"]
        return {
            "Authorization": f"Bearer {tok}",
            "X-Actor-Email": email,
            "X-Tenant-Slug": "default",
        }

    def test_sse_stream_emits_reasoning_delta_done_and_persists_message(self) -> None:
        hdr = self._auth_headers("canbo.vp@ubnd.vn")
        cid = self.client.post("/api/ai/conversations", headers=hdr, json={}).json()["conversation"]["public_id"]

        with self.client.stream(
            "POST",
            f"/api/ai/conversations/{cid}/messages/stream",
            headers=hdr,
            json={"message": "Quy định chứng thực bản sao từ bản chính tại UBND cấp xã?"},
        ) as resp:
            self.assertEqual(resp.status_code, 200)
            self.assertIn("text/event-stream", resp.headers.get("content-type", ""))
            raw_sse = "".join(resp.iter_text())

        self.assertIn("event: reasoning", raw_sse)
        self.assertIn("event: delta", raw_sse)
        self.assertIn("event: done", raw_sse)

        detail = self.client.get(f"/api/ai/conversations/{cid}", headers=hdr).json()
        self.assertEqual(len(detail["messages"]), 2)
        self.assertEqual(detail["messages"][-1]["role"], "assistant")
        self.assertGreater(len(detail["messages"][-1]["content"]), 20)

    def test_tagged_feedback_persists_tags_and_cancel_endpoint_records_interrupted_reply(self) -> None:
        hdr = self._auth_headers("canbo.vp@ubnd.vn")
        cid = self.client.post("/api/ai/conversations", headers=hdr, json={}).json()["conversation"]["public_id"]
        msg_res = self.client.post(
            f"/api/ai/conversations/{cid}/messages",
            headers=hdr,
            json={"message": "Thời hạn giải quyết hộ tịch?"},
        )
        ai_id = msg_res.json()["messages"][-1]["id"]

        fb_res = self.client.post(
            f"/api/ai/messages/{ai_id}/feedback",
            headers=hdr,
            json={
                "rating": "unhelpful",
                "tags": ["Số liệu sai", "Trích dẫn/nguồn chưa đúng"],
                "comment": "Cần nêu rõ Điều khoản Nghị định 123/2015/NĐ-CP",
            },
        )
        self.assertEqual(fb_res.status_code, 200, msg=fb_res.text)
        detail = self.client.get(f"/api/ai/conversations/{cid}", headers=hdr).json()
        saved_fb = detail["messages"][-1]["feedback"][0]
        self.assertEqual(saved_fb["tags"], ["Số liệu sai", "Trích dẫn/nguồn chưa đúng"])

        # Pre-cancel active conversation run and verify interrupted fallback
        cancel_res = self.client.post(
            f"/api/ai/conversations/{cid}/run/cancel",
            headers=hdr,
            json={"prompt": "Câu hỏi bị dừng giữa chừng"},
        )
        self.assertEqual(cancel_res.status_code, 200, msg=cancel_res.text)
        self.assertTrue(cancel_res.json()["cancelled"])
        after_cancel = self.client.get(f"/api/ai/conversations/{cid}", headers=hdr).json()
        self.assertEqual(after_cancel["messages"][-1]["content"], "*Phản hồi bị gián đoạn.*")


class TestChatArtifacts(unittest.TestCase):
    def setUp(self) -> None:
        self._prev_db = os.environ.get("UBND_DB_PATH")
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "ai_3pane_artifacts.db"
        os.environ["UBND_DB_PATH"] = str(self.db_path)
        os.environ.pop("UBND_REQUIRE_AUTH_TOKEN", None)
        init_db(self.db_path, commune_name="Phường Chợ Quán")
        self.client = TestClient(app)

    def tearDown(self) -> None:
        if self._prev_db is None:
            os.environ.pop("UBND_DB_PATH", None)
        else:
            os.environ["UBND_DB_PATH"] = self._prev_db
        self._tmp.cleanup()

    def _auth_headers(self, email: str) -> dict[str, str]:
        res = self.client.post(
            "/api/auth/login",
            json={"email": email, "password": "Ubnd@2026", "tenant_slug": "default"},
        )
        self.assertEqual(res.status_code, 200)
        tok = res.json()["token"]
        return {
            "Authorization": f"Bearer {tok}",
            "X-Actor-Email": email,
            "X-Tenant-Slug": "default",
        }

    def test_draft_prompt_emits_artifact_supports_patch_versioning_docx_and_isolation(self) -> None:
        vp_hdr = self._auth_headers("canbo.vp@ubnd.vn")
        kt_hdr = self._auth_headers("canbo.kt@ubnd.vn")
        cid = self.client.post("/api/ai/conversations", headers=vp_hdr, json={}).json()["conversation"]["public_id"]

        msg_res = self.client.post(
            f"/api/ai/conversations/{cid}/messages",
            headers=vp_hdr,
            json={"message": "Soạn công văn đôn đốc vệ sinh môi trường khu phố 3"},
        )
        self.assertEqual(msg_res.status_code, 200, msg=msg_res.text)
        ai_msg = msg_res.json()["messages"][-1]
        self.assertGreaterEqual(len(ai_msg["artifacts"]), 1)
        art0 = ai_msg["artifacts"][0]
        art_id = art0["artifact_id"]
        self.assertEqual(art0["version_no"], 1)
        self.assertIn("official-document", art0["html_preview"])

        # Fetch detail as owner
        get_res = self.client.get(f"/api/ai/artifacts/{art_id}", headers=vp_hdr)
        self.assertEqual(get_res.status_code, 200)
        self.assertEqual(get_res.json()["artifact"]["artifact_id"], art_id)

        # Patch content with XSS attempt -> version increments and HTML is escaped
        updated_body = art0["content"] + "\nĐề nghị Khu phố 3 báo cáo trước 16h00 <script>alert(1)</script>."
        patch_res = self.client.patch(
            f"/api/ai/artifacts/{art_id}",
            headers=vp_hdr,
            json={"title": "Công văn đôn đốc VSMT Khu phố 3", "content": updated_body},
        )
        self.assertEqual(patch_res.status_code, 200, msg=patch_res.text)
        patched = patch_res.json()["artifact"]
        self.assertEqual(patched["version_no"], 2)
        self.assertEqual(patched["title"], "Công văn đôn đốc VSMT Khu phố 3")
        self.assertNotIn("<script>", patched["html_preview"])
        self.assertIn("&lt;script&gt;", patched["html_preview"])

        # Export .docx binary
        docx_res = self.client.get(f"/api/ai/artifacts/{art_id}/docx", headers=vp_hdr)
        self.assertEqual(docx_res.status_code, 200)
        self.assertIn(
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            docx_res.headers.get("content-type", ""),
        )
        self.assertEqual(docx_res.content[:2], b"PK")

        # Cross-actor isolation -> 404
        self.assertEqual(self.client.get(f"/api/ai/artifacts/{art_id}", headers=kt_hdr).status_code, 404)
        self.assertEqual(
            self.client.patch(
                f"/api/ai/artifacts/{art_id}",
                headers=kt_hdr,
                json={"content": "Sửa trái phép"},
            ).status_code,
            404,
        )
        self.assertEqual(self.client.get(f"/api/ai/artifacts/{art_id}/docx", headers=kt_hdr).status_code, 404)


class TestWorkRefsAndWorkContext(unittest.TestCase):
    def setUp(self) -> None:
        self._prev_db = os.environ.get("UBND_DB_PATH")
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "ai_3pane_work_refs.db"
        os.environ["UBND_DB_PATH"] = str(self.db_path)
        os.environ.pop("UBND_REQUIRE_AUTH_TOKEN", None)
        init_db(self.db_path, commune_name="Phường Chợ Quán")
        self.client = TestClient(app)

    def tearDown(self) -> None:
        if self._prev_db is None:
            os.environ.pop("UBND_DB_PATH", None)
        else:
            os.environ["UBND_DB_PATH"] = self._prev_db
        self._tmp.cleanup()

    def _auth_headers(self, email: str) -> dict[str, str]:
        res = self.client.post(
            "/api/auth/login",
            json={"email": email, "password": "Ubnd@2026", "tenant_slug": "default"},
        )
        self.assertEqual(res.status_code, 200)
        tok = res.json()["token"]
        return {
            "Authorization": f"Bearer {tok}",
            "X-Actor-Email": email,
            "X-Tenant-Slug": "default",
        }

    def test_task_query_emits_work_refs_and_work_context_grounds_followup(self) -> None:
        vp_hdr = self._auth_headers("canbo.vp@ubnd.vn")
        due_iso = (date.today() + timedelta(days=3)).isoformat()
        with get_conn(self.db_path) as conn:
            cur = conn.execute(
                """
                INSERT INTO tasks(
                    title, description, department_id, agency_id, assignee, due_date, priority,
                    status, workflow_stage, progress, created_at, updated_at
                ) VALUES (?, ?, 'VP', 'UBND', 'canbo.vp@ubnd.vn', ?, 'cao', 'cho_xu_ly', 'moi_giao', 0, ?, ?)
                """,
                (
                    "Kiểm tra PCCC chợ dân sinh Khu phố 2",
                    "Phối hợp Công an phường lập biên bản kiểm tra lối thoát nạn.",
                    due_iso,
                    utc_now_iso(),
                    utc_now_iso(),
                ),
            )
            tid = int(cur.lastrowid)
            conn.commit()

        cid = self.client.post("/api/ai/conversations", headers=vp_hdr, json={}).json()["conversation"]["public_id"]
        list_res = self.client.post(
            f"/api/ai/conversations/{cid}/messages",
            headers=vp_hdr,
            json={"message": "Liệt kê các việc được giao cho tôi mà tôi chưa bắt đầu xử lý."},
        )
        self.assertEqual(list_res.status_code, 200, msg=list_res.text)
        ai_msg = list_res.json()["messages"][-1]
        self.assertGreaterEqual(len(ai_msg["work_refs"]), 1)
        matched_ref = next((r for r in ai_msg["work_refs"] if r["task_id"] == tid), None)
        self.assertIsNotNone(matched_ref)
        self.assertIn("Kiểm tra PCCC", matched_ref["title"])

        ctx_res = self.client.get(f"/api/ai/work-context?task_id={tid}", headers=vp_hdr)
        self.assertEqual(ctx_res.status_code, 200, msg=ctx_res.text)
        self.assertEqual(ctx_res.json()["task"]["id"], tid)

        followup_res = self.client.post(
            f"/api/ai/conversations/{cid}/messages",
            headers=vp_hdr,
            json={
                "message": "Tóm tắt hạn xử lý và yêu cầu phối hợp của việc này",
                "work_context": {
                    "task_id": tid,
                    "incoming_doc_id": None,
                    "code": f"CV#{tid}",
                    "title": "Kiểm tra PCCC chợ dân sinh Khu phố 2",
                },
            },
        )
        self.assertEqual(followup_res.status_code, 200, msg=followup_res.text)
        followup_reply = followup_res.json()["messages"][-1]["content"]
        self.assertIn("Kiểm tra PCCC chợ dân sinh Khu phố 2", followup_reply)
        self.assertIn(due_iso, followup_reply)


class TestSecurityAndReviewHardening(unittest.TestCase):
    def setUp(self) -> None:
        self._prev_db = os.environ.get("UBND_DB_PATH")
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "ai_3pane_review_hardening.db"
        os.environ["UBND_DB_PATH"] = str(self.db_path)
        os.environ.pop("UBND_REQUIRE_AUTH_TOKEN", None)
        init_db(self.db_path, commune_name="Phường Chợ Quán")
        self.client = TestClient(app)

    def tearDown(self) -> None:
        if self._prev_db is None:
            os.environ.pop("UBND_DB_PATH", None)
        else:
            os.environ["UBND_DB_PATH"] = self._prev_db
        self._tmp.cleanup()

    def _auth_headers(self, email: str) -> dict[str, str]:
        res = self.client.post(
            "/api/auth/login",
            json={"email": email, "password": "Ubnd@2026", "tenant_slug": "default"},
        )
        self.assertEqual(res.status_code, 200)
        tok = res.json()["token"]
        return {
            "Authorization": f"Bearer {tok}",
            "X-Actor-Email": email,
            "X-Tenant-Slug": "default",
        }

    def test_mat_incoming_doc_never_leaks_via_work_context_or_vb_den_query(self) -> None:
        now = utc_now_iso()
        with get_conn(self.db_path) as conn:
            cur = conn.execute(
                """
                INSERT INTO incoming_documents(
                    arrival_number, doc_number, issued_date, received_date, doc_type, issuer,
                    field_code, title, urgency, security_level, due_date, status,
                    agency_id, department_id, assigned_to, extracted_text, created_by, created_at, updated_at
                ) VALUES (901, '77/CATP-MẬT', '2026-11-29', ?, 'Công văn', 'Công an TP',
                          'AN', 'Phương án mật bảo vệ mục tiêu trọng điểm', 'hoa_toc', 'mat', '2026-12-10',
                          'da_phan_cong', 'UBND', 'KT', 'canbo.kt@ubnd.vn', 'MÃ BÍ MẬT 554433 TUYỆT ĐỐI KHÔNG TIẾT LỘ',
                          'tsh.co@tshorg.vn', ?, ?)
                """,
                (date.today().isoformat(), now, now),
            )
            mat_doc_id = int(cur.lastrowid)
            conn.commit()

        vp_hdr = self._auth_headers("canbo.vp@ubnd.vn")
        cid = self.client.post("/api/ai/conversations", headers=vp_hdr, json={}).json()["conversation"]["public_id"]

        # 1. Direct work_context injection must NOT leak secret text
        r_ctx = self.client.post(
            f"/api/ai/conversations/{cid}/messages",
            headers=vp_hdr,
            json={
                "message": "Tóm tắt nội dung văn bản này giúp tôi",
                "work_context": {"incoming_doc_id": mat_doc_id, "task_id": None, "code": "77/CATP-MẬT"},
            },
        )
        self.assertEqual(r_ctx.status_code, 200)
        self.assertNotIn("554433", r_ctx.json()["messages"][-1]["content"])
        self.assertNotIn("77/CATP-MẬT", r_ctx.json()["messages"][-1]["content"])

        # 2. Querying "văn bản đến" must NOT leak MẬT doc in work_refs or content
        r_list = self.client.post(
            f"/api/ai/conversations/{cid}/messages",
            headers=vp_hdr,
            json={"message": "Liệt kê văn bản đến gần đây"},
        )
        self.assertEqual(r_list.status_code, 200)
        ai_m = r_list.json()["messages"][-1]
        self.assertFalse(any(w.get("incoming_doc_id") == mat_doc_id for w in ai_m.get("work_refs", [])))
        self.assertNotIn("77/CATP-MẬT", ai_m["content"])

        # 3. Direct /api/ai/work-context returns 403
        wc = self.client.get(f"/api/ai/work-context?incoming_doc_id={mat_doc_id}", headers=vp_hdr)
        self.assertEqual(wc.status_code, 403)

    def test_ephemeral_sensitive_artifact_crud_docx_and_ram_wipe(self) -> None:
        vp_hdr = self._auth_headers("canbo.vp@ubnd.vn")
        cid = self.client.post(
            "/api/ai/conversations",
            headers=vp_hdr,
            json={"is_sensitive": True},
        ).json()["conversation"]["public_id"]
        self.assertTrue(cid.startswith("ephem_"))

        msg_res = self.client.post(
            f"/api/ai/conversations/{cid}/messages",
            headers=vp_hdr,
            json={"message": "Soạn giấy mời họp giao ban tuần tới tại UBND phường"},
        )
        self.assertEqual(msg_res.status_code, 200, msg=msg_res.text)
        arts = msg_res.json()["messages"][-1]["artifacts"]
        self.assertEqual(len(arts), 1)
        art_id = arts[0]["artifact_id"]
        self.assertEqual(arts[0]["doc_type"], "Giấy mời")

        # GET, PATCH, DOCX must succeed on ephemeral artifact (previously 404 due to duplicate route)
        self.assertEqual(self.client.get(f"/api/ai/artifacts/{art_id}", headers=vp_hdr).status_code, 200)
        p_res = self.client.patch(
            f"/api/ai/artifacts/{art_id}",
            headers=vp_hdr,
            json={"content": arts[0]["content"] + "\nBổ sung phòng họp số 2."},
        )
        self.assertEqual(p_res.status_code, 200, msg=p_res.text)
        self.assertEqual(p_res.json()["artifact"]["version_no"], 2)
        d_res = self.client.get(f"/api/ai/artifacts/{art_id}/docx", headers=vp_hdr)
        self.assertEqual(d_res.status_code, 200)
        self.assertEqual(d_res.content[:2], b"PK")

        # Wiping ephemeral session must also purge its RAM artifacts
        self.assertEqual(self.client.delete(f"/api/ai/conversations/{cid}", headers=vp_hdr).status_code, 200)
        self.assertEqual(self.client.get(f"/api/ai/artifacts/{art_id}", headers=vp_hdr).status_code, 404)

    def test_nfd_unicode_mat_filename_quarantined_and_ephemeral_approve_logged(self) -> None:
        import unicodedata

        nfd_name = unicodedata.normalize("NFD", "bao_cao_MẬT_2026.txt")
        self.assertTrue(detect_confidential_marker(nfd_name, "Nội dung bình thường", "thuong"))

        vp_hdr = self._auth_headers("canbo.vp@ubnd.vn")
        cid = self.client.post(
            "/api/ai/conversations",
            headers=vp_hdr,
            json={"is_sensitive": True},
        ).json()["conversation"]["public_id"]
        up = self.client.post(
            f"/api/ai/conversations/{cid}/files",
            headers=vp_hdr,
            files={"file": (nfd_name, "Nội dung mật nhạy cảm".encode("utf-8"), "text/plain")},
        )
        self.assertEqual(up.status_code, 201)
        f_item = up.json()["files"][0]
        self.assertEqual(f_item["hold_status"], "held")

        app_res = self.client.post(
            f"/api/ai/conversations/{cid}/files/{f_item['id']}/approve-held",
            headers=vp_hdr,
        )
        self.assertEqual(app_res.status_code, 200)
        with get_conn(self.db_path) as conn:
            audit_row = conn.execute(
                "SELECT * FROM audit_logs WHERE action = 'APPROVE_HELD_FILE' ORDER BY id DESC LIMIT 1"
            ).fetchone()
            self.assertIsNotNone(audit_row)
