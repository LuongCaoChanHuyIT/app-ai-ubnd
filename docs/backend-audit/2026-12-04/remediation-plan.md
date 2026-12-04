# Kế hoạch khắc phục sau audit

Nguồn: [báo cáo](backend-audit-report.md), [findings có test cụ thể](findings.json), [quy tắc](business-rules.md). Audit chưa sửa code sản phẩm.

## Thứ tự

| Đợt | Finding | File/thay đổi | Nghiệm thu |
| --- | --- | --- | --- |
| 1 — Quyền | A01–A06 | auth.py, docs_and_files.py, ai_engine.py, drafting_v2.py, dispatches_and_tasks.py, ops_and_admin.py; quyền object/action dùng chung, adapter API cũ | Test quyền xanh, đủ 6 vai trò/2 tenant; bị chặn không thay DB |
| 2 — Văn thư/quyết định | A07–A11, A26–A27 | dispatches_and_tasks.py, drafting_v2.py, db.py; transition transaction, năm số, normalized unique key và guard liên kết | Không sửa bản phát hành/đóng hồ sơ trái quyền; cạnh tranh một thành công, còn lại 409 |
| 3 — Căn cứ/auth | A12–A15 | nd30_engine.py, legal_kb.py, ai_engine.py, db.py, auth_router.py, org_and_profile.py, workspace.py | Registry/hiệu lực đúng, 2FA có challenge, production mặc định ẩn cán bộ; migration tenant cũ an toàn |
| 4 — Liên thông/dữ liệu | A16–A21 | schemas.py, db.py và service intake/task/feedback; tổng hợp trạng thái cha, date/FK, audit/outbox, retry | Đóng/làm lại nhất quán; chặn ngày/ID sai; không 500 sau commit không rõ; không task mồ côi khi retry |
| 5 — AI/tệp | A22–A23, A25, A28 | ai_conversations.py, docs_and_files.py, doc_parser.py, Nginx; run scoped, idempotency, cancel/delete và size | Không 500/trùng message; run cũ không hủy run mới; size kiểm tra qua proxy thật |
| 6 — Điều hành | A24 | executive_ops.py, db.py và frontend type/hiển thị; lịch sử, thời điểm hoàn thành, null/empty | Fixture tính tay đúng; không số đo giả; đúng kỳ/phạm vi và frontend hiển thị thiếu dữ liệu |

Có thể sửa A12/A14 sớm sau đối chiếu nguồn/phạm vi. Không phát hành khi vẫn còn P0/P1 trên cùng luồng.

## Mỗi bản vá

1. Chạy test đỏ đúng hành vi, loại lỗi môi trường.
2. Đọc invariant; chốt quyết định nghiệp vụ thực sự còn mở.
3. Sửa tối thiểu tại service/guard chung, bảo vệ cả API cũ.
4. Chạy xanh regression, nhóm liên quan và toàn bộ backend; thay contract thì chạy frontend typecheck/tests.
5. Migration cần backup root/tenant, kiểm kê trùng/orphan, dry-run, idempotency và restore. Không xóa dữ liệu âm thầm để tạo constraint.
6. Commit độc lập theo lỗi/luồng, ghi bằng chứng và rollback; chỉ kết luận fixed sau kiểm chứng.

## Hạng mục và test

### A01 — P0

Dùng cùng guard tenant/cơ quan/phòng/độ mật cho mọi đường đọc, ghi, tải file và truy xuất AI.

- [ ] Chạy đỏ → sửa → xanh: backend.tests.test_backend_audit_knowledge.KnowledgeAuditTests.test_legacy_m04_detail_denies_confidential_doc_to_unassigned_specialist.
### A02 — P1

Truyền actor.agency_id tới search; áp dụng guard dùng chung cho detail/write/file và kiểm tra các API M01/M03 cũ.

- [ ] Chạy đỏ → sửa → xanh: backend.tests.test_backend_audit_knowledge.KnowledgeAuditTests.test_legacy_m04_detail_does_not_leak_other_agency_private_content.
- [ ] Chạy đỏ → sửa → xanh: backend.tests.test_backend_audit_knowledge.KnowledgeAuditTests.test_legacy_m04_list_does_not_leak_other_agency_private_content.
- [ ] Chạy đỏ → sửa → xanh: backend.tests.test_backend_audit_knowledge.KnowledgeAuditTests.test_legacy_m04_cannot_edit_private_document_of_other_agency.
### A03 — P1

Guard ownership cho read/edit/copilot/export/publish; chỉ cho chia sẻ khi có quyền chia sẻ được mô hình hóa.

- [ ] Chạy đỏ → sửa → xanh: backend.tests.test_backend_audit_access_matrix.AccessMatrixAuditTests.test_department_peer_cannot_read_or_edit_another_persons_draft.
### A04 — P1

Kiểm tra quyền theo action và membership, không chỉ kiểm tra quyền nhìn thấy object.

- [ ] Chạy đỏ → sửa → xanh: backend.tests.test_backend_audit_access_matrix.AccessMatrixAuditTests.test_nonparticipant_cannot_mutate_task_in_same_department.
### A05 — P1

Chuyển cả M06 và V2 qua một service chuyển trạng thái; giữ adapter response cũ.

- [ ] Chạy đỏ → sửa → xanh: backend.tests.test_backend_audit_task_lifecycle.TaskLifecycleAuditTests.test_legacy_api_cannot_approve_completion_as_specialist.
### A06 — P1

Chặn sửa hạn ở PATCH của người thực hiện, tập trung cập nhật hạn trong service quyết định gia hạn.

- [ ] Chạy đỏ → sửa → xanh: backend.tests.test_backend_audit_task_lifecycle.TaskLifecycleAuditTests.test_specialist_cannot_bypass_extension_review_by_patching_due_date.
### A07 — P1

Kiểm tra trạng thái outgoing trong cùng transaction trước publish/edit; chặn mọi đường sửa ngầm.

- [ ] Chạy đỏ → sửa → xanh: backend.tests.test_backend_audit_outgoing.OutgoingAuditTests.test_publish_again_cannot_overwrite_an_issued_outgoing_document.
### A08 — P1

Load và authorize incoming/task liên kết ở create/patch/publish trong cùng transaction.

- [ ] Chạy đỏ → sửa → xanh: backend.tests.test_backend_audit_outgoing.OutgoingAuditTests.test_cross_agency_incoming_link_cannot_be_used_to_close_foreign_document.
### A09 — P1

Tạo normalized_issue_key và năm cấp số, unique index phù hợp sổ; migration phát hiện trùng trước khi áp dụng; map IntegrityError thành 409.

- [ ] Chạy đỏ → sửa → xanh: backend.tests.test_backend_audit_outgoing.OutgoingAuditTests.test_duplicate_issue_number_is_atomic_under_concurrent_requests.
### A10 — P1

Định nghĩa transition/action service và khóa PATCH/create trạng thái tùy ý; giữ quyền văn thư phát hành sau duyệt.

- [ ] Chạy đỏ → sửa → xanh: backend.tests.test_backend_audit_outgoing.OutgoingAuditTests.test_outgoing_cannot_skip_approval_and_issue_without_number.
### A11 — P1

UPDATE có điều kiện status=cho_duyet và kiểm tra rowcount; quyết định, hạn task và notification cùng transaction.

- [ ] Chạy đỏ → sửa → xanh: backend.tests.test_backend_audit_task_lifecycle.TaskLifecycleAuditTests.test_concurrent_extension_decisions_are_atomic.
### A12 — P1

Cập nhật registry, seed và prompt theo nguồn chính thức; migration đánh dấu nguồn cũ hết hiệu lực, kiểm tra lại các luật nền khác. Xem legal-sources.md.

- [ ] Chạy đỏ → sửa → xanh: backend.tests.test_backend_audit_ai_lifecycle.AiLifecycleAuditTests.test_generated_draft_uses_current_local_government_law.
### A13 — P1

Chốt cơ chế 2FA thật rồi thiết kế challenge/verify; trước đó trạng thái chức năng phải phản ánh chưa hỗ trợ.

- [ ] Chạy đỏ → sửa → xanh: backend.tests.test_backend_audit_access_matrix.AccessMatrixAuditTests.test_enabled_two_factor_requires_more_than_password_for_new_token.
### A14 — P2

Mặc định show_demo=false ở production cho cả bootstrap và accounts; giữ opt-in demo rõ ràng, kiểm tra config VPS/Render.

- [ ] Chạy đỏ → sửa → xanh: backend.tests.test_backend_audit_access_matrix.AccessMatrixAuditTests.test_production_bootstrap_does_not_publish_accounts_by_default.
### A15 — P2

Một predicate hiệu lực dùng chung cho RAG/list/copilot, hỗ trợ truy vấn lịch sử có as_of rõ ràng.

- [ ] Chạy đỏ → sửa → xanh: backend.tests.test_backend_audit_knowledge.KnowledgeAuditTests.test_search_excludes_expired_by_date_even_if_status_is_stale.
- [ ] Chạy đỏ → sửa → xanh: backend.tests.test_backend_audit_knowledge.KnowledgeAuditTests.test_search_excludes_not_yet_effective_documents.
### A16 — P2

Dùng phép tổng hợp trạng thái cha theo tập task; áp dụng đối xứng ở hoàn thành, trả lại, làm lại và thu hồi.

- [ ] Chạy đỏ → sửa → xanh: backend.tests.test_backend_audit_task_lifecycle.TaskLifecycleAuditTests.test_redo_reopens_incoming_and_feedback.
### A17 — P2

Dùng date/datetime hoặc validator dùng chung; quy định date-only theo Asia/Ho_Chi_Minh, UTC cho thời điểm lưu.

- [ ] Chạy đỏ → sửa → xanh: backend.tests.test_backend_audit_data_integrity.DataIntegrityAuditTests.test_task_creation_rejects_impossible_due_date.
- [ ] Chạy đỏ → sửa → xanh: backend.tests.test_backend_audit_executive_metrics.ExecutiveMetricsAuditTests.test_meeting_rejects_impossible_timestamp.
### A18 — P2

Validate liên kết tại service; khảo sát dữ liệu cũ và migration FK/ràng buộc mà không xóa dữ liệu âm thầm.

- [ ] Chạy đỏ → sửa → xanh: backend.tests.test_backend_audit_data_integrity.DataIntegrityAuditTests.test_task_creation_rejects_nonexistent_incoming_reference.
### A19 — P2

Chốt atomic audit/outbox; kiểm tra tất cả vị trí log_audit ngoài commit và xử lý retry/idempotency.

- [ ] Chạy đỏ → sửa → xanh: backend.tests.test_backend_audit_data_integrity.DataIntegrityAuditTests.test_incoming_create_does_not_commit_business_data_then_return_500_when_audit_fails.
### A20 — P2

Một resolver assignee dùng chung intake/tasks/feedback/delegation; kiểm tra active, phạm vi và phối hợp.

- [ ] Chạy đỏ → sửa → xanh: backend.tests.test_backend_audit_incoming.IncomingAuditTests.test_unknown_assignee_is_rejected_without_creating_task.
### A21 — P2

Khóa/kiểm tra liên kết task hiện hành trong transaction; thêm idempotency key hoặc trả 409/cùng kết quả.

- [ ] Chạy đỏ → sửa → xanh: backend.tests.test_backend_audit_executive_metrics.ExecutiveMetricsAuditTests.test_assignment_retry_does_not_orphan_first_feedback_task.
### A22 — P2

Ghi nhận cancellation theo khóa tenant/user/conversation/run, kiểm tra saved/completed nguyên tử.

- [ ] Chạy đỏ → sửa → xanh: backend.tests.test_backend_audit_ai_lifecycle.AiLifecycleAuditTests.test_cancel_retried_with_same_run_id_does_not_duplicate_messages.
### A23 — P2

Kiểm tra tồn tại/generation sau synthesis dưới lock; phối hợp cancel và delete, áp dụng cho cả sync/stream.

- [ ] Chạy đỏ → sửa → xanh: backend.tests.test_backend_audit_ai_lifecycle.AiLifecycleAuditTests.test_deleting_sensitive_conversation_during_send_does_not_crash_or_resurrect.
### A24 — P2

Bổ sung timestamps/history hoặc snapshot, định nghĩa mẫu số/kỳ lọc; trả null/empty với trạng thái thiếu dữ liệu, đồng bộ frontend type.

- [ ] Chạy đỏ → sửa → xanh: backend.tests.test_backend_audit_executive_metrics.ExecutiveMetricsAuditTests.test_satisfaction_without_surveys_is_unknown_instead_of_98_percent.
- [ ] Chạy đỏ → sửa → xanh: backend.tests.test_backend_audit_executive_metrics.ExecutiveMetricsAuditTests.test_sla_history_does_not_fabricate_85_percent_floor.
### A25 — P2

Thống nhất bounded reader/parser và proxy kèm multipart overhead, giữ trần giải nén độc lập.

- [ ] Chạy đỏ → sửa → xanh: backend.tests.test_backend_audit_ai_lifecycle.AiLifecycleAuditTests.test_legacy_upload_between_10_and_25_mb_has_same_default_limit_as_new_api.
### A26 — P2

Thêm issuance_year/issued_at rõ ràng, migration hồ sơ đã cấp số và dùng chung khóa uniqueness A09.

- [ ] Chạy đỏ → sửa → xanh: backend.tests.test_backend_audit_outgoing.OutgoingAuditTests.test_numbering_uses_issuance_year_for_drafts_created_in_previous_year.
### A27 — P2

Kiểm tra lifecycle task trong cùng transaction quyết định; xử lý các đề nghị chờ khi đóng task.

- [ ] Chạy đỏ → sửa → xanh: backend.tests.test_backend_audit_task_lifecycle.TaskLifecycleAuditTests.test_extension_cannot_be_approved_after_task_completion.
### A28 — P2

So khớp run_id dưới cùng lock với trạng thái active; trả 404/409 cho mismatch và chặn stale fallback.

- [ ] Chạy đỏ → sửa → xanh: backend.tests.test_backend_audit_ai_lifecycle.AiLifecycleAuditTests.test_stale_run_id_cannot_cancel_a_new_active_stream.

## Quyết định cần chốt

- Chia sẻ draft/quyền sửa task: mặc định tối thiểu, thêm quyền có căn cứ nếu nghiệp vụ yêu cầu.
- Đóng hồ sơ có phúc đáp, duyệt task, làm lại/thu hồi: một bảng chuyển trạng thái chuẩn.
- Sổ số: năm, phạm vi loại/cơ quan, dùng lại số thu hồi, ngày cấp/ngày ban hành.
- SLA: ngày lịch/làm việc, thời gian chờ/gia hạn và dữ liệu lịch sử.
- 2FA: challenge/verify thật, chống replay, phương án offline và trạng thái giao diện.
- Notebook snapshot/live, quyền sau thu hồi, TTL RAM và run cache.

Các quyết định này không chặn sửa guard đã rõ như A01/A02 và race đã tái hiện.
