# Báo cáo rà soát nghiệp vụ và logic backend

**Ngày:** 04/12/2026, Asia/Ho_Chi_Minh. **Mốc mã nguồn sản phẩm:** 31f73ed.

**Kết luận:** Backend có lỗi quyền truy cập và vòng đời nghiệp vụ cần khắc phục trước khi xác nhận đạt. Đã xác minh **28 nhóm lỗi: 1 P0, 12 P1, 15 P2**. Audit không sửa code sản phẩm; test tái hiện giữ nguyên kỳ vọng đúng, không đánh dấu skip/expectedFailure.

## Bằng chứng kiểm thử

| Phần kiểm tra | Kết quả |
| --- | --- |
| Bộ test trước audit | **223/223 đạt**, [baseline](evidence/baseline.log) |
| Test bổ sung | **56 test**; 23 đạt, **33 thất bại tái hiện lỗi** |
| Tổng suite sau audit | **279 test, 33 failure, 0 error, 0 skip**; exit code 1 là kết quả thực, không phải đạt |
| Danh mục API | **150 method/path duy nhất**, source AST khớp OpenAPI runtime |
| Endpoint quan sát qua request | **150/150 endpoint** có request ngoài lượt kiểm tra truy cập vô danh, gồm cả API công khai. Kết quả chưa bao phủ mọi nhánh và vai trò |
| Frontend | npm run typecheck exit 0; đã đọc wrapper API, cookie forwarding, SSE và run/cancel |
| Migration/phục hồi | Nâng schema tasks cũ, init lặp, giữ dữ liệu, integrity/FK và đọc bản phục hồi qua API có token: đạt |
| Export/deploy artifact | Test export độc lập, backup đa tenant, systemd/Nginx và standalone CI trong suite cũ đạt |

Suite chạy với -W error::ResourceWarning; kiểm tra cả stderr runner vì warning trong finalizer có thể không làm unittest tự trả lỗi. Không có ResourceWarning ở lần chạy bàn giao sau khi đóng đúng connection trong fixture phục hồi. Các dòng EOF marker not found đến từ fixture PDF lỗi có chủ đích, không phải test error.

Mỗi finding có bằng chứng trong [test-results](evidence/test-results.json), [full log](evidence/full-suite.log) và [findings.json](findings.json). [Coverage API](endpoint-coverage.csv) phân biệt chỉ mục source, request quan sát và finding; cột roles chứa **tên guard khai báo, không phải ma trận quyền đã chứng minh đầy đủ**. [Source index](source-index.json) ghi vị trí, schema, bảng tham chiếu và điểm commit/audit.

## Ưu tiên xử lý

1. **A01 — Nội dung Mật qua M04 cũ:** chuyên viên không được phân công vẫn đọc được. Tái hiện trên fixture security_level=mat; chưa có dữ liệu chứng minh rò rỉ thực tế trên production.
2. **A02–A06 — Quyền không nhất quán:** kho riêng khác cơ quan cùng mã phòng, draft của người khác, task không tham gia, M06 tự hoàn thành và tự dời hạn bỏ duyệt.
3. **A07–A11 — Văn thư/gia hạn:** sửa bản phát hành, đóng hồ sơ khác cơ quan bằng ID, cấp số trùng, bỏ duyệt và quyết định gia hạn cạnh tranh.
4. **A12–A13 — Pháp lý/2FA:** draft Quyết định dùng luật hết hiệu lực; bật cờ 2FA vẫn cho login chỉ bằng mật khẩu.
5. **A14–A28 — Liên thông/dữ liệu:** khoảng ngày hiệu lực, làm lại hồ sơ, ngày sai, orphan, lỗi sau commit, retry, SSE, KPI, upload và năm sổ.

## Danh sách phát hiện

| ID | Mức | Phát hiện | Trạng thái |
| --- | --- | --- | --- |
| [A01](#a01) | P0 | API M04 bỏ qua độ mật của văn bản | confirmed, chưa sửa |
| [A02](#a02) | P1 | M04 lộ và cho sửa kho riêng của cơ quan khác cùng mã phòng | confirmed, chưa sửa |
| [A03](#a03) | P1 | Chuyên viên cùng cơ quan ghi đè dự thảo của người khác | confirmed, chưa sửa |
| [A04](#a04) | P1 | Người không tham gia vẫn sửa tiến độ task cùng phòng | confirmed, chưa sửa |
| [A05](#a05) | P1 | API M06 cho chuyên viên hoàn thành task để đi vòng duyệt V2 | confirmed, chưa sửa |
| [A06](#a06) | P1 | Chuyên viên tự dời hạn bằng PATCH để bỏ qua xin gia hạn | confirmed, chưa sửa |
| [A07](#a07) | P1 | Publish lại draft ghi đè nội dung văn bản đã phát hành | confirmed, chưa sửa |
| [A08](#a08) | P1 | Liên kết ID văn bản đến cơ quan khác cho phép đóng hồ sơ trái quyền | confirmed, chưa sửa |
| [A09](#a09) | P1 | Cấp trùng số văn bản khi hai request cùng vượt bước SELECT | confirmed, chưa sửa |
| [A10](#a10) | P1 | Văn thư tạo thẳng văn bản hoàn thành dù thiếu số và phê duyệt | confirmed, chưa sửa |
| [A11](#a11) | P1 | Hai quyết định gia hạn cạnh tranh đều được ghi nhận thành công | confirmed, chưa sửa |
| [A12](#a12) | P1 | Engine tự sinh căn cứ Luật 65/2025 đã hết hiệu lực và sai ngày | confirmed, chưa sửa |
| [A13](#a13) | P1 | Bật 2FA nhưng login bằng mật khẩu vẫn cấp token đầy đủ | confirmed, chưa sửa |
| [A14](#a14) | P2 | Production mặc định vẫn công bố danh sách tài khoản qua bootstrap/accounts | confirmed, chưa sửa |
| [A15](#a15) | P2 | RAG chỉ lọc cờ hết hiệu lực, không kiểm tra khoảng ngày hiệu lực | confirmed, chưa sửa |
| [A16](#a16) | P2 | Làm lại task không mở lại trạng thái văn bản đến và phản ánh | confirmed, chưa sửa |
| [A17](#a17) | P2 | Chấp nhận ngày không tồn tại vào task và lịch họp | confirmed, chưa sửa |
| [A18](#a18) | P2 | Tạo task với incoming_doc_id không tồn tại | confirmed, chưa sửa |
| [A19](#a19) | P2 | Lỗi ghi audit xảy ra sau commit làm API trả 500 dù nghiệp vụ đã lưu | confirmed, chưa sửa |
| [A20](#a20) | P2 | Phân công văn bản đến cho email không có tài khoản | confirmed, chưa sửa |
| [A21](#a21) | P2 | Giao lại phản ánh bằng request trùng tạo thêm task và thay task_id | confirmed, chưa sửa |
| [A22](#a22) | P2 | Retry hủy run chưa tồn tại tạo trùng cặp message | confirmed, chưa sửa |
| [A23](#a23) | P2 | Xóa phiên RAM trong lúc send gây HTTP 500 | confirmed, chưa sửa |
| [A24](#a24) | P2 | Dashboard điền số hài lòng và lịch sử SLA không có dữ liệu nguồn | confirmed, chưa sửa |
| [A25](#a25) | P2 | Giới hạn upload không đồng nhất giữa API cũ, API mới và Nginx | confirmed, chưa sửa |
| [A26](#a26) | P2 | Sổ cấp số lấy năm tạo draft thay vì năm phát hành | confirmed, chưa sửa |
| [A27](#a27) | P2 | Duyệt gia hạn vẫn được sau khi task đã hoàn thành | confirmed, chưa sửa |
| [A28](#a28) | P2 | Cancel với run_id cũ vẫn hủy run mới đang hoạt động | confirmed, chưa sửa |

### A01

**P0 — API M04 bỏ qua độ mật của văn bản**

- Nguồn: backend/routers/docs_and_files.py:102.
- Thực tế: Chuyên viên không được giao đích danh đọc được nội dung security_level=mat bằng GET M04, HTTP 200.
- Kỳ vọng: Áp dụng chính sách độ mật trước khi trả nội dung, metadata và blob; chỉ private_repo_access không đủ quyền đọc văn bản mật.
- Hướng xử lý: Dùng cùng guard tenant/cơ quan/phòng/độ mật cho mọi đường đọc, ghi, tải file và truy xuất AI.
- Test: [test_legacy_m04_detail_denies_confidential_doc_to_unassigned_specialist](../../../backend/tests/test_backend_audit_knowledge.py#L54).

### A02

**P1 — M04 lộ và cho sửa kho riêng của cơ quan khác cùng mã phòng**

- Nguồn: backend/routers/docs_and_files.py:102.
- Thực tế: UBND/VP đọc list, detail và PATCH tài liệu kho_rieng thuộc UBMTTQ/VP: HTTP 200, nội dung/sửa đổi lọt qua kiểm tra phòng.
- Kỳ vọng: Kiểm tra agency_id cùng department_id cho kho riêng trên cả truy vấn lẫn guard object.
- Hướng xử lý: Truyền actor.agency_id tới search; áp dụng guard dùng chung cho detail/write/file và kiểm tra các API M01/M03 cũ.
- Test: [test_legacy_m04_detail_does_not_leak_other_agency_private_content](../../../backend/tests/test_backend_audit_knowledge.py#L41); [test_legacy_m04_list_does_not_leak_other_agency_private_content](../../../backend/tests/test_backend_audit_knowledge.py#L47); [test_legacy_m04_cannot_edit_private_document_of_other_agency](../../../backend/tests/test_backend_audit_knowledge.py#L60).

### A03

**P1 — Chuyên viên cùng cơ quan ghi đè dự thảo của người khác**

- Nguồn: backend/routers/drafting_v2.py:55.
- Thực tế: peer PATCH draft của spec thành công, HTTP 200; loader chỉ kiểm tra agency, thiếu ownership/phòng.
- Kỳ vọng: Danh sách chỉ liệt kê draft của chủ sở hữu; đường object phải bảo vệ cùng chính sách và ngoại lệ lãnh đạo rõ ràng.
- Hướng xử lý: Guard ownership cho read/edit/copilot/export/publish; chỉ cho chia sẻ khi có quyền chia sẻ được mô hình hóa.
- Test: [test_department_peer_cannot_read_or_edit_another_persons_draft](../../../backend/tests/test_backend_audit_access_matrix.py#L28).

### A04

**P1 — Người không tham gia vẫn sửa tiến độ task cùng phòng**

- Nguồn: backend/routers/dispatches_and_tasks.py:1768.
- Thực tế: peer không nằm trong assignee/coordinators PATCH progress=75, HTTP 200.
- Kỳ vọng: Quyền đọc theo phòng không tự tạo quyền chỉnh sửa task; cần người thực hiện hoặc người quản lý có thẩm quyền.
- Hướng xử lý: Kiểm tra quyền theo action và membership, không chỉ kiểm tra quyền nhìn thấy object.
- Test: [test_nonparticipant_cannot_mutate_task_in_same_department](../../../backend/tests/test_backend_audit_access_matrix.py#L35).

### A05

**P1 — API M06 cho chuyên viên hoàn thành task để đi vòng duyệt V2**

- Nguồn: backend/routers/ops_and_admin.py:179.
- Thực tế: PATCH M06 progress=100 trả 200 và status=hoan_thanh, workflow_stage vẫn moi_giao; V2 chặn cùng actor với 403.
- Kỳ vọng: Mọi cổng cập nhật chung task phải tuân thủ quyền duyệt và đồng bộ trạng thái.
- Hướng xử lý: Chuyển cả M06 và V2 qua một service chuyển trạng thái; giữ adapter response cũ.
- Test: [test_legacy_api_cannot_approve_completion_as_specialist](../../../backend/tests/test_backend_audit_task_lifecycle.py#L5).

### A06

**P1 — Chuyên viên tự dời hạn bằng PATCH để bỏ qua xin gia hạn**

- Nguồn: backend/routers/dispatches_and_tasks.py:1837.
- Thực tế: Chuyên viên đổi due_date từ 2026-12-20 sang 2027-12-20 với HTTP 200, không có quyết định gia hạn.
- Kỳ vọng: Người xử lý phải dùng đề nghị gia hạn; sửa hạn quản trị cần quyền và lý do.
- Hướng xử lý: Chặn sửa hạn ở PATCH của người thực hiện, tập trung cập nhật hạn trong service quyết định gia hạn.
- Test: [test_specialist_cannot_bypass_extension_review_by_patching_due_date](../../../backend/tests/test_backend_audit_task_lifecycle.py#L47).

### A07

**P1 — Publish lại draft ghi đè nội dung văn bản đã phát hành**

- Nguồn: backend/routers/drafting_v2.py:423.
- Thực tế: Sau khi PATCH gán số và trạng thái hoan_thanh, chuyên viên sửa draft và publish lại. API trả HTTP 200 với nội dung outgoing đã đổi. Fixture chưa đi qua thao tác duyệt ký riêng.
- Kỳ vọng: Bản đã phát hành phải bất biến; sửa nội dung tạo phiên bản/thay thế đúng quy trình.
- Hướng xử lý: Kiểm tra trạng thái outgoing trong cùng transaction trước publish/edit; chặn mọi đường sửa ngầm.
- Test: [test_publish_again_cannot_overwrite_an_issued_outgoing_document](../../../backend/tests/test_backend_audit_outgoing.py#L11).

### A08

**P1 — Liên kết ID văn bản đến cơ quan khác cho phép đóng hồ sơ trái quyền**

- Nguồn: backend/routers/dispatches_and_tasks.py:942.
- Thực tế: Văn thư UBND tạo outgoing hoan_thanh với incoming_doc_id thuộc DU: HTTP 201, nhánh ghi chuyển parent DU sang da_xu_ly.
- Kỳ vọng: Không được ghi tài nguyên liên kết mà actor không có quyền; mọi ID ngoại phải được xác thực phạm vi trước khi ghi.
- Hướng xử lý: Load và authorize incoming/task liên kết ở create/patch/publish trong cùng transaction.
- Test: [test_cross_agency_incoming_link_cannot_be_used_to_close_foreign_document](../../../backend/tests/test_backend_audit_outgoing.py#L28).

### A09

**P1 — Cấp trùng số văn bản khi hai request cùng vượt bước SELECT**

- Nguồn: backend/routers/dispatches_and_tasks.py:833.
- Thực tế: Barrier sau kiểm tra trùng cho hai request thật: [201,201], SQLite có 2 dòng issue_number=993/UBND-VP.
- Kỳ vọng: Chỉ một lần cấp số thành công, lần còn lại 409; uniqueness không phụ thuộc tốc độ request.
- Hướng xử lý: Tạo normalized_issue_key và năm cấp số, unique index phù hợp sổ; migration phát hiện trùng trước khi áp dụng; map IntegrityError thành 409.
- Test: [test_duplicate_issue_number_is_atomic_under_concurrent_requests](../../../backend/tests/test_backend_audit_outgoing.py#L43).

### A10

**P1 — Văn thư tạo thẳng văn bản hoàn thành dù thiếu số và phê duyệt**

- Nguồn: backend/routers/dispatches_and_tasks.py:942.
- Thực tế: POST outgoing status=hoan_thanh không số, người ký hay approved_by trả 201.
- Kỳ vọng: Quy trình duyệt ký đã có endpoint riêng; phát hành phải kiểm tra approval và dữ liệu phát hành tối thiểu.
- Hướng xử lý: Định nghĩa transition/action service và khóa PATCH/create trạng thái tùy ý; giữ quyền văn thư phát hành sau duyệt.
- Test: [test_outgoing_cannot_skip_approval_and_issue_without_number](../../../backend/tests/test_backend_audit_outgoing.py#L38).

### A11

**P1 — Hai quyết định gia hạn cạnh tranh đều được ghi nhận thành công**

- Nguồn: backend/routers/dispatches_and_tasks.py:2205.
- Thực tế: Hai yêu cầu cạnh tranh cùng đọc một đề nghị cho_duyet và cùng trả HTTP 200 dù quyết định trái nhau. Test xác nhận cả hai được chấp nhận. Chưa kiểm tra độc lập trạng thái cuối và số thông báo.
- Kỳ vọng: Chỉ một quyết định cuối cùng; không thể ghi đè quyết định hoặc phát thông báo mâu thuẫn.
- Hướng xử lý: UPDATE có điều kiện status=cho_duyet và kiểm tra rowcount; quyết định, hạn task và notification cùng transaction.
- Test: [test_concurrent_extension_decisions_are_atomic](../../../backend/tests/test_backend_audit_task_lifecycle.py#L75).

### A12

**P1 — Engine tự sinh căn cứ Luật 65/2025 đã hết hiệu lực và sai ngày**

- Nguồn: backend/services/nd30_engine.py:45.
- Thực tế: Tạo Quyết định trả căn cứ 65/2025/QH15 ngày 19/6/2025. CSDL quốc gia ghi luật này hết hiệu lực 16/6/2025; Luật 72/2025/QH15 có hiệu lực ngày đó.
- Kỳ vọng: Căn cứ phải đúng số, ngày, hiệu lực và thời điểm văn bản; không bắt buộc mọi Công văn có cùng căn cứ.
- Hướng xử lý: Cập nhật registry, seed và prompt theo nguồn chính thức; migration đánh dấu nguồn cũ hết hiệu lực, kiểm tra lại các luật nền khác. Xem legal-sources.md.
- Test: [test_generated_draft_uses_current_local_government_law](../../../backend/tests/test_backend_audit_ai_lifecycle.py#L84).

### A13

**P1 — Bật 2FA nhưng login bằng mật khẩu vẫn cấp token đầy đủ**

- Nguồn: backend/routers/auth_router.py:82.
- Thực tế: PATCH /me/security two_fa_enabled=true thành công; login mới với email/password vẫn trả token mà không có challenge.
- Kỳ vọng: Không trình bày bảo mật 2FA đang hoạt động khi không có bước xác minh thứ hai được server thi hành.
- Hướng xử lý: Chốt cơ chế 2FA thật rồi thiết kế challenge/verify; trước đó trạng thái chức năng phải phản ánh chưa hỗ trợ.
- Test: [test_enabled_two_factor_requires_more_than_password_for_new_token](../../../backend/tests/test_backend_audit_access_matrix.py#L67).

### A14

**P2 — Production mặc định vẫn công bố danh sách tài khoản qua bootstrap/accounts**

- Nguồn: backend/routers/workspace.py:72.
- Thực tế: UBND_ENV=production, bỏ UBND_SHOW_DEMO_ACCOUNTS: GET bootstrap không token trả demo_accounts gồm email, tên, vai trò, cờ quyền.
- Kỳ vọng: Production mặc định ẩn tài khoản; dữ liệu công khai phục vụ login chỉ chứa thông tin cần thiết.
- Hướng xử lý: Mặc định show_demo=false ở production cho cả bootstrap và accounts; giữ opt-in demo rõ ràng, kiểm tra config VPS/Render.
- Test: [test_production_bootstrap_does_not_publish_accounts_by_default](../../../backend/tests/test_backend_audit_access_matrix.py#L58).

### A15

**P2 — RAG chỉ lọc cờ hết hiệu lực, không kiểm tra khoảng ngày hiệu lực**

- Nguồn: backend/services/legal_kb.py:624.
- Thực tế: Search trả cả tài liệu hết hạn 2020 và tài liệu hiệu lực từ 2099 khi validity_status còn con_hieu_luc.
- Kỳ vọng: Khoảng hiệu lực theo ngày nghiệp vụ phải được kiểm tra tại truy xuất, không chờ ai đổi cờ thủ công.
- Hướng xử lý: Một predicate hiệu lực dùng chung cho RAG/list/copilot, hỗ trợ truy vấn lịch sử có as_of rõ ràng.
- Test: [test_search_excludes_expired_by_date_even_if_status_is_stale](../../../backend/tests/test_backend_audit_knowledge.py#L23); [test_search_excludes_not_yet_effective_documents](../../../backend/tests/test_backend_audit_knowledge.py#L28).

### A16

**P2 — Làm lại task không mở lại trạng thái văn bản đến và phản ánh**

- Nguồn: backend/routers/dispatches_and_tasks.py:2366.
- Thực tế: Task da_xong được redo sang dang_xu_ly; incoming và feedback vẫn da_xu_ly.
- Kỳ vọng: Trạng thái liên thông phải phản ánh công việc đang được làm lại; chốt riêng chính sách hồ sơ đã phát hành nếu có.
- Hướng xử lý: Dùng phép tổng hợp trạng thái cha theo tập task; áp dụng đối xứng ở hoàn thành, trả lại, làm lại và thu hồi.
- Test: [test_redo_reopens_incoming_and_feedback](../../../backend/tests/test_backend_audit_task_lifecycle.py#L25).

### A17

**P2 — Chấp nhận ngày không tồn tại vào task và lịch họp**

- Nguồn: backend/schemas.py:552.
- Thực tế: Task due_date=2026-02-30 và meeting starts_at=2026-99-99T25:99:00 đều trả 201 và lưu chuỗi.
- Kỳ vọng: Ngày và timestamp hợp lệ, chuẩn hóa timezone và định dạng trước ghi.
- Hướng xử lý: Dùng date/datetime hoặc validator dùng chung; quy định date-only theo Asia/Ho_Chi_Minh, UTC cho thời điểm lưu.
- Test: [test_task_creation_rejects_impossible_due_date](../../../backend/tests/test_backend_audit_data_integrity.py#L9); [test_meeting_rejects_impossible_timestamp](../../../backend/tests/test_backend_audit_executive_metrics.py#L41).

### A18

**P2 — Tạo task với incoming_doc_id không tồn tại**

- Nguồn: backend/routers/dispatches_and_tasks.py:1696.
- Thực tế: incoming_doc_id=999999 trả 201, tạo quan hệ logic mồ côi; FK check không bắt được cột không khai báo FK.
- Kỳ vọng: ID liên kết phải tồn tại và đúng phạm vi; kiểm tra trước ghi và có ràng buộc DB phù hợp.
- Hướng xử lý: Validate liên kết tại service; khảo sát dữ liệu cũ và migration FK/ràng buộc mà không xóa dữ liệu âm thầm.
- Test: [test_task_creation_rejects_nonexistent_incoming_reference](../../../backend/tests/test_backend_audit_data_integrity.py#L15).

### A19

**P2 — Lỗi ghi audit xảy ra sau commit làm API trả 500 dù nghiệp vụ đã lưu**

- Nguồn: backend/routers/dispatches_and_tasks.py:479.
- Thực tế: Fault injection OSError tại log_audit: HTTP 500 nhưng số incoming tăng một. Retry có thể tạo tiếp hồ sơ.
- Kỳ vọng: Response phải phản ánh commit; audit bắt buộc cùng transaction hoặc được chuyển sang outbox bền vững.
- Hướng xử lý: Chốt atomic audit/outbox; kiểm tra tất cả vị trí log_audit ngoài commit và xử lý retry/idempotency.
- Test: [test_incoming_create_does_not_commit_business_data_then_return_500_when_audit_fails](../../../backend/tests/test_backend_audit_data_integrity.py#L21).

### A20

**P2 — Phân công văn bản đến cho email không có tài khoản**

- Nguồn: backend/routers/dispatches_and_tasks.py:708.
- Thực tế: Email missing@audit.invalid vẫn tạo task, chuyển văn bản da_phan_cong và tạo notification, HTTP 201.
- Kỳ vọng: Người xử lý phải tồn tại, active và tương thích phòng/cơ quan theo chính sách phân công.
- Hướng xử lý: Một resolver assignee dùng chung intake/tasks/feedback/delegation; kiểm tra active, phạm vi và phối hợp.
- Test: [test_unknown_assignee_is_rejected_without_creating_task](../../../backend/tests/test_backend_audit_incoming.py#L5).

### A21

**P2 — Giao lại phản ánh bằng request trùng tạo thêm task và thay task_id**

- Nguồn: backend/routers/executive_ops.py:773.
- Thực tế: Gửi lại payload assign giống nhau trả HTTP 201 với ID task mới trong phản hồi. Test thất bại ở bước kiểm tra mã HTTP, trước bước đọc lại liên kết đã lưu.
- Kỳ vọng: Retry cùng hành động không sinh nhiệm vụ mồ côi; phân công lại thật phải có action/lịch sử rõ.
- Hướng xử lý: Khóa/kiểm tra liên kết task hiện hành trong transaction; thêm idempotency key hoặc trả 409/cùng kết quả.
- Test: [test_assignment_retry_does_not_orphan_first_feedback_task](../../../backend/tests/test_backend_audit_executive_metrics.py#L32).

### A22

**P2 — Retry hủy run chưa tồn tại tạo trùng cặp message**

- Nguồn: backend/routers/ai_conversations.py:1920.
- Thực tế: Hai cancel cùng run_id/prompt trước khi run active tạo 4 message thay vì 2; fallback không đánh dấu completed.
- Kỳ vọng: Một run chỉ lưu tối đa một kết quả hủy; run_id phải thuộc conversation và quyết định hủy là idempotent.
- Hướng xử lý: Ghi nhận cancellation theo khóa tenant/user/conversation/run, kiểm tra saved/completed nguyên tử.
- Test: [test_cancel_retried_with_same_run_id_does_not_duplicate_messages](../../../backend/tests/test_backend_audit_ai_lifecycle.py#L43).

### A23

**P2 — Xóa phiên RAM trong lúc send gây HTTP 500**

- Nguồn: backend/routers/ai_conversations.py:1378.
- Thực tế: Barrier tại synthesis, DELETE phiên, cho send tiếp: HTTP 500 do tra dict bằng key đã xóa.
- Kỳ vọng: Xóa/hủy là kết thúc hợp lệ; send phải trả trạng thái kết thúc an toàn, không phục hồi dữ liệu.
- Hướng xử lý: Kiểm tra tồn tại/generation sau synthesis dưới lock; phối hợp cancel và delete, áp dụng cho cả sync/stream.
- Test: [test_deleting_sensitive_conversation_during_send_does_not_crash_or_resurrect](../../../backend/tests/test_backend_audit_ai_lifecycle.py#L51).

### A24

**P2 — Dashboard điền số hài lòng và lịch sử SLA không có dữ liệu nguồn**

- Nguồn: backend/routers/executive_ops.py:467.
- Thực tế: Không khảo sát vẫn trả 98%; fixture toàn task quá hạn KPI=0% nhưng bảy điểm SLA lịch sử đều 85%. avg_days còn cố định 2.4 nếu có dữ liệu.
- Kỳ vọng: Phân biệt chưa có số liệu với số đo thật; lịch sử, thời gian trung bình và xu hướng phải có dữ liệu thời điểm.
- Hướng xử lý: Bổ sung timestamps/history hoặc snapshot, định nghĩa mẫu số/kỳ lọc; trả null/empty với trạng thái thiếu dữ liệu, đồng bộ frontend type.
- Test: [test_satisfaction_without_surveys_is_unknown_instead_of_98_percent](../../../backend/tests/test_backend_audit_executive_metrics.py#L12); [test_sla_history_does_not_fabricate_85_percent_floor](../../../backend/tests/test_backend_audit_executive_metrics.py#L19).

### A25

**P2 — Giới hạn upload không đồng nhất giữa API cũ, API mới và Nginx**

- Nguồn: backend/routers/docs_and_files.py:761.
- Thực tế: Cùng TXT 11 MiB: extract-reference mới 200, M05 cũ 413 do đọc/trích xuất cứng 10 MiB. Nginx cấu hình 15M so với spec mặc định 25 MB.
- Kỳ vọng: Một giới hạn cấu hình rõ cho toàn chuỗi; proxy phải cho request hợp lệ tới backend.
- Hướng xử lý: Thống nhất bounded reader/parser và proxy kèm multipart overhead, giữ trần giải nén độc lập.
- Test: [test_legacy_upload_between_10_and_25_mb_has_same_default_limit_as_new_api](../../../backend/tests/test_backend_audit_ai_lifecycle.py#L90).

### A26

**P2 — Sổ cấp số lấy năm tạo draft thay vì năm phát hành**

- Nguồn: backend/routers/dispatches_and_tasks.py:1079.
- Thực tế: Nháp created_at năm 2026 được cấp số 50 vào 01/01/2027, next-number năm 2027 vẫn gợi ý 01 thay vì 51.
- Kỳ vọng: Năm sổ phải theo thời điểm cấp/phát hành đã chốt, không theo ngày soạn draft.
- Hướng xử lý: Thêm issuance_year/issued_at rõ ràng, migration hồ sơ đã cấp số và dùng chung khóa uniqueness A09.
- Test: [test_numbering_uses_issuance_year_for_drafts_created_in_previous_year](../../../backend/tests/test_backend_audit_outgoing.py#L66).

### A27

**P2 — Duyệt gia hạn vẫn được sau khi task đã hoàn thành**

- Nguồn: backend/routers/dispatches_and_tasks.py:2205.
- Thực tế: Tạo đề nghị, duyệt xong task, sau đó duyệt đề nghị cũ: HTTP 200 và hạn task hoàn thành bị đổi.
- Kỳ vọng: Đề nghị đang chờ phải được vô hiệu hoặc từ chối quyết định khi task đã kết thúc.
- Hướng xử lý: Kiểm tra lifecycle task trong cùng transaction quyết định; xử lý các đề nghị chờ khi đóng task.
- Test: [test_extension_cannot_be_approved_after_task_completion](../../../backend/tests/test_backend_audit_task_lifecycle.py#L64).

### A28

**P2 — Cancel với run_id cũ vẫn hủy run mới đang hoạt động**

- Nguồn: backend/routers/ai_conversations.py:1942.
- Thực tế: Khi stream mới đang xử lý, yêu cầu hủy mang run_id cũ vẫn trả HTTP 200 và cancelled=true. Đọc code cho thấy handler gán cờ trên run hiện hành. Test chưa kiểm tra sự kiện kết thúc của stream.
- Kỳ vọng: Run ID phải khớp run của conversation trước khi hủy; yêu cầu cũ không can thiệp run mới.
- Hướng xử lý: So khớp run_id dưới cùng lock với trạng thái active; trả 404/409 cho mismatch và chặn stale fallback.
- Test: [test_stale_run_id_cannot_cancel_a_new_active_stream](../../../backend/tests/test_backend_audit_ai_lifecycle.py#L96).

## Đối chiếu nghi vấn từ plan

| Nghi vấn | Kết quả |
| --- | --- |
| S01: M06/V2 lệch quyền | Xác nhận A05 |
| S02: tra_lai + hoan_thanh vượt duyệt | **Không tái hiện**: payload đã nêu trả 403. Không báo lỗi giả từ việc chỉ đọc if/elif; A04/A06 là đường sai khác có test độc lập |
| S03: redo không mở lại cha | Xác nhận A16 cho incoming và feedback |
| S04: cấp số cạnh tranh/năm tạo | Xác nhận A09/A26 |
| S05: publish lại | Xác nhận A07 |
| S06: KPI tạo theo công thức | Xác nhận A24, thêm mặc định hài lòng 98% |
| S07: ngày/múi giờ | Ngày không tồn tại A17, lệch năm A26; fixture đổi năm chưa kiểm tra thời điểm Việt Nam và UTC thuộc hai năm khác nhau |

## Kết quả theo 12 task

| Task | Bằng chứng/kết quả |
| --- | --- |
| 0 — Baseline | Requirements trong venv riêng; Node/rsync sẵn có qua PATH/wrapper cục bộ; 223 test cũ đạt. Versions ở evidence/python-packages.txt và environment.json |
| 1 — API/quy tắc | Source/OpenAPI khớp 150 endpoint; business-rules.md và CSV đầy đủ; phân biệt hành vi và quyết định còn mở |
| 2 — Auth/RBAC | Token thật, 6 vai trò, 2 tenant cùng email; token sai tenant và tài khoản khóa bị từ chối. A01–A06/A13–A14 cho thấy không thể lấy auth thành công làm bằng chứng đủ |
| 3 — Văn bản đến | Nhận/giao/thu hồi và nhiều task; thu hồi chặn giao mới; A20 giao người không tồn tại, A08 đóng hồ sơ khác cơ quan bằng ID |
| 4 — Task | Ma trận vai trò duyệt V2 đạt; M06/sửa hạn/người tham gia sai. Gia hạn tuần tự chặn replay, cạnh tranh không chặn; redo và gia hạn sau đóng có lỗi |
| 5 — Văn bản đi | Chuỗi chuẩn chạy được; A07–A10/A26 chứng minh bất biến bản phát hành, liên kết, duyệt, uniqueness và năm sổ sai |
| 6 — Kho | Cờ hết hiệu lực và agency filter service mới có test đạt; M04 cũ bỏ cơ quan/độ mật; khoảng hiệu lực chưa lọc A15 |
| 7 — AI/tài liệu | Parser, Unicode, zip/PDF bomb, notebook, held file, RAM, SSE và gateway upstream giả lập; thêm cancel retry/stale run/delete race. Không dùng cloud thật |
| 8 — Điều hành | A24 số đo mô phỏng, A21 assign phản ánh tạo thêm task, A17 ngày họp sai; notification không đánh dấu đọc của người khác |
| 9 — Dữ liệu | A18 thiếu FK logic; A19 500 sau commit; migration tối thiểu/đọc backup qua API đạt; stress WAL và backup đa tenant hiện hữu đạt |
| 10 — Chuỗi/contract | Nhận → giao → trình/duyệt → draft → phát hành → thông báo; CRUD tổ chức/KB/notebook/profile được đọc lại. Frontend typecheck đạt |
| 11 — Báo cáo | Báo cáo, CSV, business-rules, findings và remediation-plan; mỗi test đỏ gắn finding, không có failure chưa giải thích |

## Quyết định và giới hạn

- Đây là **audit và tái hiện**, chưa sửa sản phẩm. Suite đỏ vì đã tái hiện lỗi; không coi nhánh audit là bản sửa đã nghiệm thu.
- Bootstrap là đường công khai có chủ đích. A14 xét lộ tài khoản ở production mặc định, không yêu cầu mọi bootstrap phải 401.
- Giao đích danh liên cơ quan là ngoại lệ có chủ đích trong helper/test hiện hữu. Đã mô tả, không gán lỗi cho ngoại lệ này; cần chốt ai được phép giao và trách nhiệm độ mật.
- Test căn cứ dùng Quyết định; không yêu cầu mọi Công văn chèn cùng luật. A12 đối chiếu [nguồn chính thức](legal-sources.md). Quy định 399 thay 66 cần rà tiếp chi tiết thể thức Đảng; chưa kết luận mọi mẫu Đảng sai.
- Không có DB production, cloud key thật hay lịch sử triển khai. Chưa thử production live, throughput/SLO, mọi vai trò × endpoint × trạng thái, mọi phiên bản migration hoặc sự cố hạ tầng thật. 150 endpoint là phạm vi request quan sát, không phải phủ hết nhánh.
- Có test sync/SSE, cancel và race bằng barrier/sự kiện; chưa đo ngắt socket qua reverse proxy thật. TTL RAM/logout, notebook snapshot/live, SLA ngày làm việc và phạm vi sổ là quyết định còn mở.
- AST index nhận guard/SQL trực tiếp trong hàm; helper và SQL động cần đối chiếu riêng. Không dùng số lượng guard làm bằng chứng endpoint an toàn.
- Chưa xử lý thiếu audit ở một số action mới, retention RAM hoặc CVE dependency toàn diện. Không có kết luận hệ thống đạt bảo mật/pháp lý toàn diện.

## Chạy lại

Tạo venv, cài backend/requirements.txt, bảo đảm Node/npm/rsync và frontend dependencies. Từ root repo chạy:

    .venv/bin/python -W error::ResourceWarning docs/backend-audit/2026-12-04/run_audit.py

Runner trả exit 1 khi còn test thất bại. Đọc full-suite.log và stderr; không thay kỳ vọng, skip/expectedFailure để có kết quả xanh. Chạy riêng test theo module/class trong findings.json để tái hiện.

[Backlog khắc phục](remediation-plan.md) ghi thứ tự, file và test nghiệm thu. Chưa push, merge, deploy hoặc sửa dữ liệu thật.
