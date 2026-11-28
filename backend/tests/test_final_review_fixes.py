from __future__ import annotations

import importlib.util
import io
import os
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.db import can_access_private_docs, get_conn, hash_password, init_db, utc_now_iso
from backend.main import app

REPO_ROOT = Path(__file__).resolve().parents[2]
VERIFIER_PATH = REPO_ROOT / "deploy" / "scripts" / "verify-live-deployment.py"


def _load_verifier():
    spec = importlib.util.spec_from_file_location("verify_live_deployment", VERIFIER_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    import sys as _sys
    _sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


class FinalReviewFixesBackendTests(unittest.TestCase):
    def setUp(self) -> None:
        self._prev_db = os.environ.get("UBND_DB_PATH")
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "ubnd_review_fixes.db"
        os.environ["UBND_DB_PATH"] = str(self.db_path)
        os.environ.pop("UBND_REQUIRE_AUTH_TOKEN", None)
        init_db(self.db_path, commune_name="Phường Chợ Quán")
        self.client = TestClient(app)
        now = utc_now_iso()
        pwd_hash = hash_password("Ubnd@2026")

        with get_conn(self.db_path) as conn:
            # Create extra test personas across agencies & roles
            personas = [
                ("ward.admin@ubnd.vn", "Quản trị Phường", "Quản trị viên đơn vị", "officer", "ward_admin", "UBND", "VP", 1, 1, 1, 1),
                ("du.leader@ubnd.vn", "Trần Bí Thư", "Bí thư Đảng ủy", "officer", "agency_leader", "DU", "DU_VP", 1, 1, 1, 1),
                ("du.spec@ubnd.vn", "Lê Đảng Viên", "Chuyên viên Đảng ủy", "officer", "specialist", "DU", "DU_XD", 1, 0, 0, 1),
                ("mttq.leader@ubnd.vn", "Phạm Chủ Tịch MTTQ", "Chủ tịch UBMTTQ", "officer", "agency_leader", "UBMTTQ", "VP", 1, 1, 1, 1),
                ("kt.second@ubnd.vn", "Hoàng Kế Toán 2", "Công chức Kế toán", "officer", "specialist", "UBND", "KT", 1, 0, 0, 1),
                ("vp.head@ubnd.vn", "Đặng Chánh VP", "Chánh Văn phòng", "officer", "dept_head", "UBND", "VP", 1, 1, 1, 1),
                ("vp.clerk@ubnd.vn", "Võ Văn Thư", "Văn thư lưu trữ", "officer", "clerk", "UBND", "VP", 1, 1, 0, 1),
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
                    (email, fname, pos, role, rbac, ag, dept, priv, mdoc, adoc, mtask, pwd_hash, now),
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

    def test_01_live_verifier_digital_ward_matches_real_backend_contracts(self) -> None:
        mod = _load_verifier()

        def fake_request(url: str, *, method: str = "GET", headers=None, data=None, **kwargs):
            hdrs = dict(headers or {})
            if url.startswith("http://be"):
                path = url[len("http://be") :]
                if method == "OPTIONS":
                    return 200, {"access-control-allow-origin": "http://fe"}, ""
                resp = self.client.request(method, path, headers=hdrs, content=data)
                return resp.status_code, {k.lower(): v for k, v in resp.headers.items()}, resp.text
            if url.startswith("http://fe"):
                path = url[len("http://fe") :]
                if path == "/api/health":
                    return 200, {"content-type": "application/json"}, '{"status":"ok"}'
                if path == "/hello-check":
                    return 200, {"content-type": "text/html"}, "<span>Đã kết nối FastAPI</span>"
                return (
                    200,
                    {"content-type": "text/html"},
                    '<meta content="#0C1E35"/><link href="Be+Vietnam+Pro"/><main id="main-workspace">Trợ lý AI Hành chính</main>',
                )
            raise AssertionError(f"Unexpected URL: {url}")

        with patch.object(mod, "_request_with_retry", side_effect=fake_request):
            summary = mod.verify_deployment("http://be", "http://fe", verify_digital_ward=True)
            self.assertEqual(summary["backend_digital_ward_ktxh_32"], "PASS")
            self.assertEqual(summary["backend_digital_ward_command_center"], "PASS")
            self.assertEqual(summary["backend_digital_ward_nd30_15_templates"], "PASS")

    def test_02_kb_review_queue_and_validity_enforce_agency_and_kho_rieng_acls(self) -> None:
        now = utc_now_iso()
        with get_conn(self.db_path) as conn:
            cur_du = conn.execute(
                """
                INSERT INTO official_documents(
                    doc_number, title, doc_type, tier, department_id, issuer, issued_date,
                    status, summary, content, agency_id, validity_status, security_level, created_at
                ) VALUES ('09-NQ/ĐU', 'Nghị quyết nội bộ Đảng ủy', 'Nghị quyết', 'kho_rieng', 'DU_VP', 'Đảng ủy', '2026-11-01',
                          'sap_het_hieu_luc', 'Tóm tắt ĐU', 'Nội dung ĐU', 'DU', 'sap_het_hieu_luc', 'thuong', ?)
                """,
                (now,),
            )
            du_doc_id = int(cur_du.lastrowid)
            conn.execute(
                """
                INSERT INTO official_documents(
                    doc_number, title, doc_type, tier, department_id, issuer, issued_date,
                    status, summary, content, agency_id, validity_status, security_level, created_at
                ) VALUES ('11/BC-KT', 'Báo cáo kho riêng Kế toán', 'Báo cáo', 'kho_rieng', 'KT', 'Phòng KT', '2026-11-01',
                          'sap_het_hieu_luc', 'Tóm tắt KT', 'Nội dung KT', 'UBND', 'sap_het_hieu_luc', 'thuong', ?)
                """,
                (now,),
            )
            conn.execute(
                """
                INSERT INTO doc_update_requests(
                    doc_number, title, tier, department_id, reason, requested_by, status, created_at
                ) VALUES ('12-HD/ĐU', 'Đề nghị bổ sung văn bản Đảng ủy', 'kho_rieng', 'DU_VP', 'Bổ sung hướng dẫn', 'du.spec@ubnd.vn', 'cho_duyet', ?)
                """,
                (now,),
            )
            conn.commit()

        vhxh_hdr = self._auth_headers("canbo.vhxh@ubnd.vn")
        q_cho = self.client.get("/api/kb/review-queue?tab=cho_duyet", headers=vhxh_hdr)
        self.assertEqual(q_cho.status_code, 200)
        titles_cho = [it["title"] for it in q_cho.json()["items"]]
        self.assertNotIn("Đề nghị bổ sung văn bản Đảng ủy", titles_cho)

        q_hl = self.client.get("/api/kb/review-queue?tab=hieu_luc", headers=vhxh_hdr)
        self.assertEqual(q_hl.status_code, 200)
        nums_hl = [it["doc_number"] for it in q_hl.json()["items"]]
        self.assertNotIn("09-NQ/ĐU", nums_hl)
        self.assertNotIn("11/BC-KT", nums_hl)

        # UBND doc approver (canbo.vp@ubnd.vn) cannot mutate DU document validity
        vp_hdr = self._auth_headers("canbo.vp@ubnd.vn")
        patch_du = self.client.patch(
            f"/api/kb/documents/{du_doc_id}/validity",
            headers=vp_hdr,
            json={"validity_status": "het_hieu_luc", "superseded_by": "10-NQ/ĐU"},
        )
        self.assertEqual(patch_du.status_code, 403)

    def test_03_dispatches_and_tasks_rbac_dept_isolation_and_dynamic_approver_notification(self) -> None:
        du_leader_hdr = self._auth_headers("du.leader@ubnd.vn")
        du_spec_hdr = self._auth_headers("du.spec@ubnd.vn")
        vhxh_hdr = self._auth_headers("canbo.vhxh@ubnd.vn")
        kt_hdr = self._auth_headers("canbo.kt@ubnd.vn")
        vp_head_hdr = self._auth_headers("vp.head@ubnd.vn")
        vp_clerk_hdr = self._auth_headers("vp.clerk@ubnd.vn")

        # 1. Officer without can_manage_tasks (canbo.vhxh@ubnd.vn has can_manage_tasks=0) cannot create task
        no_mgr = self.client.post(
            "/api/van-ban/cong-viec",
            headers=vhxh_hdr,
            json={
                "title": "Tự tạo việc trái phép",
                "assignee": "canbo.vhxh@ubnd.vn",
                "due_date": "2026-12-01",
            },
        )
        self.assertEqual(no_mgr.status_code, 403)

        # 2. DU leader creates a DU task for du.spec; du.spec CANNOT self-approve da_xong, CAN submit cho_duyet -> notifies du.leader@ubnd.vn
        created_t = self.client.post(
            "/api/van-ban/cong-viec",
            headers=du_leader_hdr,
            json={
                "title": "Chuẩn bị báo cáo kiểm điểm Đảng ủy",
                "department_id": "DU_XD",
                "assignee": "Lê Đảng Viên (du.spec@ubnd.vn)",
                "due_date": "2026-12-05",
            },
        )
        self.assertEqual(created_t.status_code, 201, msg=created_t.text)
        tid = created_t.json()["task"]["id"]

        self_approve = self.client.patch(
            f"/api/van-ban/cong-viec/{tid}",
            headers=du_spec_hdr,
            json={"workflow_stage": "da_xong"},
        )
        self.assertEqual(self_approve.status_code, 403)

        submit_review = self.client.patch(
            f"/api/van-ban/cong-viec/{tid}",
            headers=du_spec_hdr,
            json={"workflow_stage": "cho_duyet"},
        )
        self.assertEqual(submit_review.status_code, 200)

        leader_notifs = self.client.get("/api/me/notifications", headers=du_leader_hdr).json()["notifications"]
        self.assertTrue(
            any(f"#{tid}" in n["title"] for n in leader_notifs),
            msg=f"Expected DU leader to receive cho_duyet notification, got: {leader_notifs}",
        )

        # 3. Specialist cannot mint issued outgoing dispatch (status='hoan_thanh' or issue_number)
        mint_out = self.client.post(
            "/api/van-ban/di",
            headers=kt_hdr,
            json={
                "issue_number": "999/UBND-KT",
                "doc_type": "Công văn",
                "title": "Tự cấp số phát hành",
                "status": "hoan_thanh",
            },
        )
        self.assertEqual(mint_out.status_code, 403)

        # Specialist CAN create a draft outgoing doc in own dept, and VHXH specialist CANNOT patch it
        draft_out = self.client.post(
            "/api/van-ban/di",
            headers=kt_hdr,
            json={
                "issue_number": "",
                "doc_type": "Công văn",
                "title": "Dự thảo công văn tài chính",
                "department_id": "KT",
                "status": "du_thao",
            },
        )
        self.assertEqual(draft_out.status_code, 201, msg=draft_out.text)
        out_id = draft_out.json()["document"]["id"]

        cross_dept_patch = self.client.patch(
            f"/api/van-ban/di/{out_id}",
            headers=vhxh_hdr,
            json={"title": "Sửa trộm dự thảo phòng KT"},
        )
        self.assertEqual(cross_dept_patch.status_code, 403)

        # 4. Clerk registers incoming dispatch for KT; VP dept_head cannot reassign KT's incoming dispatch
        inc_res = self.client.post(
            "/api/van-ban/den",
            headers=vp_clerk_hdr,
            json={
                "doc_number": "555/STC-NS",
                "issued_date": "2026-11-20",
                "issuer": "Sở Tài chính",
                "title": "Hướng dẫn khóa sổ ngân sách",
                "department_id": "KT",
            },
        )
        self.assertEqual(inc_res.status_code, 201)
        inc_id = inc_res.json()["document"]["id"]

        wrong_head_assign = self.client.post(
            f"/api/van-ban/den/{inc_id}/assign",
            headers=vp_head_hdr,
            json={"assignee_email": "canbo.vp@ubnd.vn", "department_id": "VP"},
        )
        self.assertEqual(wrong_head_assign.status_code, 403)

    def test_04_citizen_feedback_patch_enforces_leader_role_and_agency_scope(self) -> None:
        vhxh_hdr = self._auth_headers("canbo.vhxh@ubnd.vn")
        du_leader_hdr = self._auth_headers("du.leader@ubnd.vn")
        vp_head_hdr = self._auth_headers("vp.head@ubnd.vn")

        fbs = self.client.get("/api/dieu-hanh/phan-anh", headers=vp_head_hdr).json()["feedbacks"]
        self.assertTrue(len(fbs) >= 1)
        fb_id = fbs[0]["id"]

        # Specialist blocked
        r_spec = self.client.patch(
            f"/api/dieu-hanh/phan-anh/{fb_id}",
            headers=vhxh_hdr,
            json={"status": "da_xu_ly", "satisfaction_score": 100},
        )
        self.assertEqual(r_spec.status_code, 403)

        # DU leader blocked on UBND feedback
        r_du = self.client.patch(
            f"/api/dieu-hanh/phan-anh/{fb_id}",
            headers=du_leader_hdr,
            json={"status": "da_xu_ly"},
        )
        self.assertEqual(r_du.status_code, 403)

        # UBND dept_head allowed
        r_ok = self.client.patch(
            f"/api/dieu-hanh/phan-anh/{fb_id}",
            headers=vp_head_hdr,
            json={"status": "da_xu_ly", "satisfaction_score": 96},
        )
        self.assertEqual(r_ok.status_code, 200)

    def test_05_shared_notebook_protects_sources_allows_ward_admin_delete_and_honors_air_gapped(self) -> None:
        kt_hdr = self._auth_headers("canbo.kt@ubnd.vn")
        vhxh_hdr = self._auth_headers("canbo.vhxh@ubnd.vn")
        ward_admin_hdr = self._auth_headers("ward.admin@ubnd.vn")

        nb_res = self.client.post(
            "/api/ai/notebooks",
            headers=kt_hdr,
            json={"title": "Sổ tay Dự toán 2027", "description": "Chia sẻ nội bộ UBND", "is_shared": True},
        )
        self.assertEqual(nb_res.status_code, 201)
        nb_id = nb_res.json()["notebook"]["id"]

        src_res = self.client.post(
            f"/api/ai/notebooks/{nb_id}/sources",
            headers=kt_hdr,
            files={"file": ("du_toan.txt", b"Chi thuong xuyen ngan sach phuong nam 2027 la 18 ty dong.", "text/plain")},
        )
        self.assertEqual(src_res.status_code, 201)
        src_id = src_res.json()["sources"][0]["id"]

        # Colleague in same agency can read & ask, but CANNOT add or delete sources
        inject_res = self.client.post(
            f"/api/ai/notebooks/{nb_id}/sources",
            headers=vhxh_hdr,
            files={"file": ("fake.txt", b"Du lieu gia mao", "text/plain")},
        )
        self.assertEqual(inject_res.status_code, 403)

        del_src_res = self.client.delete(
            f"/api/ai/notebooks/{nb_id}/sources/{src_id}",
            headers=vhxh_hdr,
        )
        self.assertEqual(del_src_res.status_code, 403)

        # Air-gapped ask never calls cloud generate_llm_text
        with patch("backend.routers.notebooks_and_kb.generate_llm_text", side_effect=AssertionError("Cloud LLM called in air_gapped mode!")):
            ask_res = self.client.post(
                f"/api/ai/notebooks/{nb_id}/ask",
                headers=vhxh_hdr,
                json={"question": "Chi thường xuyên ngân sách phường năm 2027 là bao nhiêu?", "air_gapped": True},
            )
            self.assertEqual(ask_res.status_code, 200, msg=ask_res.text)
            self.assertEqual(ask_res.json()["reply"]["model_used"], "local-airgapped")

        # ward_admin can delete shared notebook
        del_nb = self.client.delete(f"/api/ai/notebooks/{nb_id}", headers=ward_admin_hdr)
        self.assertEqual(del_nb.status_code, 200)

    def test_06_bounded_upload_reader_rejects_oversized_payload_with_413(self) -> None:
        from starlette.datastructures import UploadFile as StarletteUploadFile

        read_calls: list[int] = []
        orig_read = StarletteUploadFile.read

        async def tracked_read(self_uf, size: int = -1) -> bytes:
            read_calls.append(size)
            return await orig_read(self_uf, size)

        owner_hdr = self._auth_headers("tsh.co@tshorg.vn")
        conv_id = self.client.post(
            "/api/ai/conversations",
            headers=owner_hdr,
            json={"title": "Test giới hạn tải lên"},
        ).json()["conversation"]["public_id"]

        with patch.object(StarletteUploadFile, "read", tracked_read), patch(
            "backend.services.doc_parser.get_max_upload_bytes", return_value=512
        ):
            r1 = self.client.post(
                f"/api/ai/conversations/{conv_id}/files",
                headers=owner_hdr,
                files={"file": ("big.txt", io.BytesIO(b"A" * 4096), "text/plain")},
            )
            self.assertEqual(r1.status_code, 413)

            r2 = self.client.post(
                "/api/kb/documents/upload",
                headers=owner_hdr,
                data={"doc_number": "01/TB", "title": "Quá dung lượng"},
                files={"file": ("big.txt", io.BytesIO(b"B" * 4096), "text/plain")},
            )
            self.assertEqual(r2.status_code, 413)

            r3 = self.client.post(
                "/api/van-ban/den/extract",
                headers=owner_hdr,
                files={"main_file": ("big.txt", io.BytesIO(b"C" * 4096), "text/plain")},
            )
            self.assertEqual(r3.status_code, 413)

        self.assertTrue(read_calls, "Expected UploadFile.read to be called")
        self.assertNotIn(
            -1,
            read_calls,
            msg=f"Upload handlers must read bounded max_bytes+1 chunks instead of unbounded read(-1): {read_calls}",
        )

    def test_07_ward_admin_private_docs_officer_patch_guards_and_demo_account_rbac_fields(self) -> None:
        # 1. ward_admin can access private docs across departments
        self.assertTrue(can_access_private_docs("ward.admin@ubnd.vn", "KT", self.db_path))

        # 2. /api/auth/accounts & /api/bootstrap preserve rbac_role and agency_id
        acc_res = self.client.get("/api/auth/accounts").json()["demo_accounts"]
        du_acc = next(a for a in acc_res if a["email"] == "du.leader@ubnd.vn")
        self.assertEqual(du_acc["agency_id"], "DU")
        self.assertEqual(du_acc["rbac_role"], "agency_leader")

        owner_hdr = self._auth_headers("tsh.co@tshorg.vn")
        boot_acc = self.client.get("/api/bootstrap", headers=owner_hdr).json()["demo_accounts"]
        du_boot = next(a for a in boot_acc if a["email"] == "du.leader@ubnd.vn")
        self.assertEqual(du_boot["agency_id"], "DU")
        self.assertEqual(du_boot["rbac_role"], "agency_leader")

        # 3. Promoting specialist -> dept_head syncs can_manage_docs & can_approve_doc_requests; self-deactivation & sole super_admin demotion blocked
        officers = self.client.get("/api/org/officers", headers=owner_hdr).json()["officers"]
        vhxh_user = next(o for o in officers if o["email"] == "canbo.vhxh@ubnd.vn")
        owner_user = next(o for o in officers if o["email"] == "tsh.co@tshorg.vn")

        promo = self.client.patch(
            f"/api/org/officers/{vhxh_user['id']}",
            headers=owner_hdr,
            json={"rbac_role": "dept_head"},
        )
        self.assertEqual(promo.status_code, 200)
        self.assertTrue(promo.json()["officer"]["can_manage_docs"])
        self.assertTrue(promo.json()["officer"]["can_approve_doc_requests"])

        self_deact = self.client.patch(
            f"/api/org/officers/{owner_user['id']}",
            headers=owner_hdr,
            json={"active": False},
        )
        self.assertEqual(self_deact.status_code, 400)

        sole_super_demote = self.client.patch(
            f"/api/org/officers/{owner_user['id']}",
            headers=owner_hdr,
            json={"rbac_role": "specialist"},
        )
        self.assertEqual(sole_super_demote.status_code, 400)

    def test_08_dashboard_filters_officer_workload_dedup_and_cross_agency_task_buckets(self) -> None:
        owner_hdr = self._auth_headers("tsh.co@tshorg.vn")
        old_iso = (date.today() - timedelta(days=20)).isoformat() + "T08:00:00+00:00"
        today_iso = utc_now_iso()

        with get_conn(self.db_path) as conn:
            conn.execute("DELETE FROM tasks")
            conn.execute("DELETE FROM incoming_documents")
            # Insert 1 old task (20 days ago, phoi_hop) and 1 today task (chu_tri) assigned specifically to canbo.kt@ubnd.vn
            conn.execute(
                """
                INSERT INTO tasks(
                    title, description, department_id, assignee, due_date, priority, status,
                    progress, ref_doc_number, reminder_count, created_at, updated_at,
                    agency_id, workflow_stage, my_role, urgency
                ) VALUES ('Việc phối hợp 20 ngày trước', 'Mô tả', 'KT', 'Trần Thị Mai (canbo.kt@ubnd.vn)', '2026-12-20',
                          'trung_binh', 'dang_thuc_hien', 30, '', 0, ?, ?, 'UBND', 'dang_xu_ly', 'phoi_hop', 'thuong')
                """,
                (old_iso, old_iso),
            )
            conn.execute(
                """
                INSERT INTO tasks(
                    title, description, department_id, assignee, due_date, priority, status,
                    progress, ref_doc_number, reminder_count, created_at, updated_at,
                    agency_id, workflow_stage, my_role, urgency
                ) VALUES ('Việc chủ trì hôm nay', 'Mô tả', 'KT', 'Trần Thị Mai (canbo.kt@ubnd.vn)', '2026-12-25',
                          'cao', 'cho_xu_ly', 0, '', 0, ?, ?, 'UBND', 'moi_giao', 'chu_tri', 'khan')
                """,
                (today_iso, today_iso),
            )
            # Cross-agency task from DU assigned to canbo.vp@ubnd.vn
            conn.execute(
                """
                INSERT INTO tasks(
                    title, description, department_id, assignee, due_date, priority, status,
                    progress, ref_doc_number, reminder_count, created_at, updated_at,
                    agency_id, workflow_stage, my_role, urgency
                ) VALUES ('Phối hợp liên cơ quan ĐU-UBND', 'Mô tả', 'DU_VP', 'Nguyễn Minh Tuấn (canbo.vp@ubnd.vn)', '2026-12-15',
                          'cao', 'cho_xu_ly', 0, '', 0, ?, ?, 'DU', 'moi_giao', 'phoi_hop', 'thuong')
                """,
                (today_iso, today_iso),
            )
            conn.commit()

        # 1. Officer workload: kt.second@ubnd.vn (also in KT) must have 0 active_tasks while canbo.kt@ubnd.vn has 2
        wl = self.client.get("/api/dieu-hanh/can-bo?department_id=KT", headers=owner_hdr).json()["officers"]
        kt_mai = next(o for o in wl if o["email"] == "canbo.kt@ubnd.vn")
        kt_sec = next(o for o in wl if o["email"] == "kt.second@ubnd.vn")
        self.assertEqual(kt_mai["active_tasks"], 2)
        self.assertEqual(kt_sec["active_tasks"], 0)

        # 2. Command center period filter: today=2 tasks (today_iso), 30d=3 tasks
        snap_today = self.client.get("/api/dieu-hanh/trung-tam?period=today", headers=owner_hdr).json()
        snap_30d = self.client.get("/api/dieu-hanh/trung-tam?period=30d", headers=owner_hdr).json()
        intake_today = next(k["numeric_value"] for k in snap_today["north_star_kpis"] if k["key"] == "tong_tiep_nhan")
        intake_30d = next(k["numeric_value"] for k in snap_30d["north_star_kpis"] if k["key"] == "tong_tiep_nhan")
        self.assertLess(intake_today, intake_30d)

        # 3. KT-XH direction filter: received (chu_tri) vs follow (phoi_hop/theo_doi)
        ktxh_rec = self.client.get("/api/dieu-hanh/kinh-te-xa-hoi?direction=received", headers=owner_hdr).json()
        ktxh_fol = self.client.get("/api/dieu-hanh/kinh-te-xa-hoi?direction=follow", headers=owner_hdr).json()
        rec_titles = [t["title"] for t in ktxh_rec["directive_tasks"]]
        fol_titles = [t["title"] for t in ktxh_fol["directive_tasks"]]
        self.assertIn("Việc chủ trì hôm nay", rec_titles)
        self.assertNotIn("Việc phối hợp 20 ngày trước", rec_titles)
        self.assertIn("Việc phối hợp 20 ngày trước", fol_titles)

        # 4. Cross-agency assigned task appears in canbo.vp@ubnd.vn buckets
        vp_hdr = self._auth_headers("canbo.vp@ubnd.vn")
        vp_cards = self.client.get("/api/ai/live-task-cards", headers=vp_hdr).json()["cards"]
        moi_card = next(c for c in vp_cards if c["key"] == "moi_giao")
        self.assertGreaterEqual(moi_card["count"], 1)

    def test_09_nd30_draft_and_publish_outgoing_use_agency_specific_header_and_signer(self) -> None:
        du_hdr = self._auth_headers("du.leader@ubnd.vn")
        mttq_hdr = self._auth_headers("mttq.leader@ubnd.vn")

        du_draft = self.client.post(
            "/api/soan-thao/drafts",
            headers=du_hdr,
            json={"doc_slug": "cong-van", "title": "Triển khai sinh hoạt chi bộ định kỳ"},
        )
        self.assertEqual(du_draft.status_code, 201, msg=du_draft.text)
        d_body = du_draft.json()["draft"]
        self.assertIn("ĐẢNG ỦY", d_body["content"])
        self.assertNotIn("ỦY BAN NHÂN DÂN                 CỘNG HÒA", d_body["content"])

        du_pub = self.client.post(
            f"/api/soan-thao/drafts/{d_body['id']}/publish-outgoing",
            headers=du_hdr,
        )
        self.assertEqual(du_pub.status_code, 200)
        self.assertIn("Đảng ủy", du_pub.json()["outgoing_document"]["signer"])

        mttq_draft = self.client.post(
            "/api/soan-thao/drafts",
            headers=mttq_hdr,
            json={"doc_slug": "thong-bao", "title": "Hội nghị đại đoàn kết toàn dân tộc"},
        )
        self.assertEqual(mttq_draft.status_code, 201)
        m_id = mttq_draft.json()["draft"]["id"]
        m_pub = self.client.post(f"/api/soan-thao/drafts/{m_id}/publish-outgoing", headers=mttq_hdr)
        self.assertEqual(m_pub.status_code, 200)
        self.assertIn("MTTQ", m_pub.json()["outgoing_document"]["signer"])

    def test_10_ward_overview_returns_distinct_per_tenant_officer_counts(self) -> None:
        owner_hdr = self._auth_headers("tsh.co@tshorg.vn")
        clone_res = self.client.post(
            "/api/m07/clone-tenant",
            headers=owner_hdr,
            json={
                "commune_name": "UBND Phường Đa Kao",
                "admin_email": "admin.dakao@ubnd.vn",
            },
        )
        self.assertEqual(clone_res.status_code, 200, msg=clone_res.text)
        cloned_slug = clone_res.json()["slug"]

        ward_res = self.client.get("/api/org/ward", headers=owner_hdr)
        self.assertEqual(ward_res.status_code, 200)
        wards = ward_res.json()["wards"]
        default_item = next(w for w in wards if w["slug"] == "default")
        cloned_item = next(w for w in wards if w["slug"] == cloned_slug)
        self.assertIn("officer_count", default_item)
        self.assertIn("officer_count", cloned_item)
        # Default ward has extra test personas seeded in setUp (> cloned ward's default 6 accounts)
        self.assertGreater(default_item["officer_count"], cloned_item["officer_count"])


if __name__ == "__main__":
    unittest.main()
