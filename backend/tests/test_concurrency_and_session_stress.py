from concurrent.futures import ThreadPoolExecutor, as_completed
import os
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from backend.db import EphemeralSessionStore, get_conn, init_db
from backend.main import app


class ConcurrencyAndSessionStressTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "stress_main.db"
        os.environ["UBND_DB_PATH"] = str(self.db_path)
        os.environ["UBND_REQUIRE_AUTH_TOKEN"] = "1"
        os.environ.pop("GEMINI_API_KEY", None)
        init_db(self.db_path, commune_name="UBND Phường Trung Tâm")
        self.client = TestClient(app)

    def tearDown(self) -> None:
        os.environ.pop("UBND_REQUIRE_AUTH_TOKEN", None)
        self.tmp.cleanup()

    def test_session_store_returns_deep_isolated_copies_preventing_external_mutation_corruption(
        self,
    ) -> None:
        store = EphemeralSessionStore()
        store.add_file(
            "s-mut",
            {
                "file_id": "f1",
                "filename": "goc.txt",
                "extracted_text": "Nội dung chuẩn ban đầu",
            },
            raw_bytes=b"abc",
            tenant_slug="default",
            actor_email="canbo.vp@ubnd.vn",
            department_id="VP",
        )
        store.append_message(
            "s-mut",
            {
                "role": "assistant",
                "content": "Trả lời chuẩn",
                "citations": [{"doc_number": "30/2020/NĐ-CP"}],
            },
            tenant_slug="default",
            actor_email="canbo.vp@ubnd.vn",
            department_id="VP",
        )

        snap1 = store.get_or_create(
            "s-mut",
            tenant_slug="default",
            actor_email="canbo.vp@ubnd.vn",
            department_id="VP",
        )
        # Mutate nested dicts/lists returned to caller 1
        snap1["files"][0]["extracted_text"] = "BỊ GHI ĐÈ TRÁI PHÉP"
        snap1["messages"][0]["content"] = "BỊ THAY ĐỔI"
        snap1["messages"][0]["citations"].append({"doc_number": "FAKE"})

        snap2 = store.get_or_create(
            "s-mut",
            tenant_slug="default",
            actor_email="canbo.vp@ubnd.vn",
            department_id="VP",
        )
        self.assertEqual(snap2["files"][0]["extracted_text"], "Nội dung chuẩn ban đầu")
        self.assertEqual(snap2["messages"][0]["content"], "Trả lời chuẩn")
        self.assertEqual(len(snap2["messages"][0]["citations"]), 1)

    def test_sqlite_get_conn_enables_wal_journal_mode_and_busy_timeout(self) -> None:
        with get_conn(self.db_path) as conn:
            mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
            timeout_ms = conn.execute("PRAGMA busy_timeout;").fetchone()[0]
        self.assertEqual(str(mode).lower(), "wal")
        self.assertGreaterEqual(int(timeout_ms), 15000)

    def test_16_concurrent_threads_across_tenants_departments_uploads_wipes_and_sqlite_writes(
        self,
    ) -> None:
        owner_login = self.client.post(
            "/api/auth/login",
            json={"email": "tsh.co@tshorg.vn", "password": "Ubnd@2026"},
        )
        self.assertEqual(owner_login.status_code, 200)
        owner_tok = owner_login.json()["token"]
        owner_headers = {"Authorization": f"Bearer {owner_tok}"}

        # Clone a second tenant so concurrent workers hit both DBs simultaneously
        clone = self.client.post(
            "/api/m07/clone-tenant",
            headers=owner_headers,
            json={
                "commune_name": "UBND Phường Đa Kao",
                "admin_email": "admin@dakao.gov.vn",
            },
        )
        self.assertIn(clone.status_code, (200, 201))

        depts = ("VP", "KT", "VHXH", "NNMT")
        tenants = ("default", "ubnd-phuong-da-kao")

        def worker(worker_id: int) -> dict[str, object]:
            dept = depts[worker_id % len(depts)]
            tenant = tenants[worker_id % len(tenants)]
            sid = f"shared-stress-sid-{worker_id % 4}"
            secret_marker = f"MARKER_W{worker_id}_{tenant}_{dept}"
            headers = {
                "Authorization": f"Bearer {owner_tok}",
                "X-Tenant-Slug": tenant,
            }
            # Unique per-worker session for isolation check + shared sid across different tenants/depts
            iso_sid = f"iso-sid-{(worker_id // 2)}"
            # Adjust actor/dept/tenant tuple so every worker_id has a unique (tenant, dept, iso_sid)
            unique_sid = f"u-{worker_id}"

            # 1. Upload file to session
            up = self.client.post(
                f"/api/m05/sessions/{unique_sid}/upload?department_id={dept}",
                headers=headers,
                files={
                    "file": (
                        f"worker_{worker_id}.txt",
                        f"Hồ sơ riêng {secret_marker} diện tích 150 m2".encode("utf-8"),
                        "text/plain",
                    )
                },
            )
            if up.status_code != 200:
                return {"ok": False, "step": "upload", "status": up.status_code, "body": up.text}

            # 2. Run M01 chat turn in same session
            chat = self.client.post(
                "/api/m01/chat",
                headers=headers,
                json={
                    "session_id": unique_sid,
                    "department_id": dept,
                    "mode": "nghiep_vu",
                    "message": f"Tra cứu văn bản Nghị định 30 cho {secret_marker}",
                },
            )
            if chat.status_code != 200:
                return {"ok": False, "step": "chat", "status": chat.status_code, "body": chat.text}

            # 3. Concurrent SQLite write: create M06 task + patch progress
            task_res = self.client.post(
                "/api/m06/tasks",
                headers=headers,
                json={
                    "title": f"Nhiệm vụ đồng thời #{worker_id} ({dept})",
                    "description": f"Kiểm thử chịu tải {secret_marker}",
                    "department_id": dept,
                    "assignee": f"Cán bộ {worker_id}",
                    "due_date": "2026-12-15",
                    "priority": "cao",
                },
            )
            if task_res.status_code != 200:
                return {"ok": False, "step": "create_task", "status": task_res.status_code, "body": task_res.text}
            tid = task_res.json()["id"]

            patch_res = self.client.patch(
                f"/api/m06/tasks/{tid}",
                headers=headers,
                json={"progress": 100, "remind": True},
            )
            if patch_res.status_code != 200 or patch_res.json()["status"] != "hoan_thanh":
                return {"ok": False, "step": "patch_task", "status": patch_res.status_code, "body": patch_res.text}

            # 4. Verify session strictly contains ONLY this worker's file & marker, then wipe odd workers
            sess = self.client.get(
                f"/api/sessions/{unique_sid}?department_id={dept}",
                headers=headers,
            )
            if sess.status_code != 200:
                return {"ok": False, "step": "get_session", "status": sess.status_code}
            s_json = sess.json()
            if len(s_json["files"]) != 1 or secret_marker not in s_json["files"][0]["extracted_text"]:
                return {"ok": False, "step": "isolation_mismatch", "files": s_json["files"]}

            # Verify another department cannot see this session's files
            other_dept = depts[(worker_id + 1) % len(depts)]
            other_sess = self.client.get(
                f"/api/sessions/{unique_sid}?department_id={other_dept}",
                headers=headers,
            ).json()
            if other_sess["files"] != []:
                return {"ok": False, "step": "cross_dept_leak", "other": other_sess}

            if worker_id % 2 == 1:
                wipe = self.client.delete(
                    f"/api/sessions/{unique_sid}?department_id={dept}",
                    headers=headers,
                )
                if wipe.status_code != 200 or not wipe.json()["wiped"]:
                    return {"ok": False, "step": "wipe", "status": wipe.status_code}

            return {"ok": True, "worker_id": worker_id, "iso_sid": iso_sid, "sid": sid}

        results: list[dict[str, object]] = []
        with ThreadPoolExecutor(max_workers=16) as pool:
            futures = [pool.submit(worker, i) for i in range(16)]
            for fut in as_completed(futures):
                results.append(fut.result())

        failures = [r for r in results if not r.get("ok")]
        self.assertEqual(failures, [], msg=f"Concurrent stress failures: {failures}")
        self.assertEqual(len(results), 16)


if __name__ == "__main__":
    unittest.main()
