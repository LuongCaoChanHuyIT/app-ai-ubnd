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


if __name__ == "__main__":
    unittest.main()
