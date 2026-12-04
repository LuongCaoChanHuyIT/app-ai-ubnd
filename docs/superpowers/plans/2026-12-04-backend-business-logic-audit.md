# Kế hoạch rà soát toàn bộ nghiệp vụ và logic backend

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to execute this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. Đã được người dùng yêu cầu thực thi audit. Bản này không bao gồm tự sửa code sản phẩm.

**Goal:** Kiểm tra toàn bộ API, quy tắc nghiệp vụ, quyền truy cập, vòng đời dữ liệu và luồng liên thông; tạo danh sách lỗi có bằng chứng cùng kế hoạch khắc phục theo mức độ ảnh hưởng.

**Architecture:** Rà soát theo chuỗi nghiệp vụ xuyên router, đồng thời kiểm kê từng endpoint để tránh bỏ sót. Đối chiếu yêu cầu trong tài liệu với code, kiểm thử API và trạng thái SQLite thực tế; API cũ và mới phải được kiểm tra trên cùng bộ dữ liệu. Tách kết quả khảo sát, giả thuyết cần tái hiện và lỗi đã được kiểm chứng.

**Tech Stack:** Python, FastAPI, Pydantic, SQLite WAL theo tenant, `unittest`, FastAPI `TestClient`, các service xử lý tài liệu và LLM gateway hiện có.

**Spec / nguồn đối chiếu:**

- Yêu cầu ngày 04/12/2026: “kiểm tra lại toàn bộ nghiệp vụ và logic backend — tạo plan”.
- `docs/superpowers/specs/2026-11-26-digital-ward-workspace-18-routes-design.md`.
- `docs/superpowers/specs/2026-11-28-public-admin-domain-hardening-design.md`.
- `docs/superpowers/specs/2026-11-30-phuongchoquan-full-analysis-and-parity-design.md`.
- `docs/superpowers/specs/2026-12-02-ai-hoi-dap-live-audit-and-ux-upgrade-design.md`.
- Các plan và test đã có là bằng chứng về ý định triển khai; không mặc định mọi test hoặc mọi mô tả cũ đều đúng nghiệp vụ.

## Global Constraints

- Giữ nền tảng FastAPI và SQLite, mỗi tenant một tệp DB; chưa đặt yêu cầu chuyển công nghệ.
- Giữ yêu cầu một tiến trình Uvicorn (`--workers 1`) khi dùng phiên nhạy cảm trong RAM.
- Đối chiếu các giới hạn đã ghi trong spec: mặc định `25 MB/tệp`, tối đa `20 tệp/hội thoại`, `50 nguồn/sổ tay`, giới hạn giải nén XML `50 MB`; kiểm tra cả proxy và backend.
- Khảo sát và tái hiện trên dữ liệu tạm hoặc bản sao đã loại thông tin nhạy cảm. Mỗi test phải khôi phục biến môi trường, đóng client/connection và giải phóng trạng thái RAM.
- Chạy chế độ xác thực token bắt buộc cho ma trận quyền; không dùng riêng `X-Actor-Email` để chứng minh production an toàn.
- Không coi HTTP 200 hoặc toàn bộ test cũ xanh là bằng chứng đủ: kiểm tra dữ liệu sau thao tác, tác dụng phụ và khả năng đọc lại qua API liên quan.
- Lần lập plan này chỉ tạo tài liệu. Thay đổi code, schema và quy tắc nghiệp vụ được lập thành các hạng mục sau khi có kết quả kiểm tra.
- Các nhận định về hiệu lực pháp luật/thẩm quyền phải kiểm chứng bằng nguồn chính thức tại thời điểm thực thi; tên văn bản trong tài liệu cũ chưa phải kết luận pháp lý hiện hành.

## Review Focus

1. Cùng một nhiệm vụ được cập nhật qua `/api/m06/tasks/{task_id}` và `/api/van-ban/cong-viec/{task_id}`: không được vượt quyền hoặc bỏ qua quy trình duyệt. Kiểm tra tại Task 2 và 4.
2. Một văn bản đến có nhiều nhiệm vụ, có nhiệm vụ cần văn bản phúc đáp, sau đó bị trả lại/làm lại/thu hồi: trạng thái cha và KPI phải nhất quán. Kiểm tra tại Task 3, 4 và 10.
3. Hai yêu cầu cấp cùng số phát hành hoặc cùng duyệt gia hạn chạy đồng thời: không cấp trùng, ghi đè quyết định hoặc tạo tác dụng phụ hai lần. Kiểm tra tại Task 4, 5 và 10.
4. Tài liệu bị giữ, thu hồi quyền hoặc hết hiệu lực trong khi AI đang xử lý; người dùng xóa phiên hoặc hủy stream: không lộ nội dung, tái xuất hiện dữ liệu hoặc lưu trùng câu trả lời. Kiểm tra tại Task 6 và 7.
5. Hạn công việc và năm cấp số tại ranh giới UTC/ngày Việt Nam, hồ sơ có dữ liệu lịch sử trống: tính đúng theo ngày nghiệp vụ, không tự tạo lịch sử KPI. Kiểm tra tại Task 5, 8 và 9.

## 1. Kết quả khảo sát phục vụ lập plan

**Mốc mã nguồn:** `31f73ed`. Working tree sạch trước khi lập tài liệu. Không thấy `AGENTS.md` trong repo hoặc các thư mục cha đã kiểm tra.

| Hạng mục | Số lượng / tình trạng |
| --- | --- |
| Router nghiệp vụ | 10 module, 148 khai báo endpoint |
| Endpoint khai báo trực tiếp ở `backend/main.py` | 2: `/api/health`, `/api/hello` |
| Service nghiệp vụ | 8 module |
| Mã backend, không gồm tests | 19.969 dòng |
| Test hiện có | 52 file `test_*.py`, 223 phương thức test được đếm tĩnh |
| Kiểm thử baseline | Đã thử chạy, chưa có baseline hợp lệ do thiếu môi trường |

Lệnh đã chạy:

```bash
.venv/bin/python -W error::ResourceWarning -m unittest discover -s backend/tests -v
```

Kết quả: `Ran 71 tests in 2.532s`, `FAILED (failures=4, errors=43)`, exit code `1`. Các lỗi được báo gồm thiếu `fastapi`, `httpx`, `docx`; bốn failure ở nhóm export/build đều báo thiếu lệnh `rsync`. Con số 71 có các `_FailedTest` do không import được module, **không phải đã chạy 71/223 test nghiệp vụ**. Log khảo sát ở `/tmp/ubnd-backend-audit-baseline-2026-12-04.log`; khi thực thi phải lưu lại log mới vào bộ bằng chứng có thể bàn giao.

### Điểm cần ưu tiên xác minh

| ID | Bằng chứng đọc code | Ảnh hưởng cần kiểm chứng | Task |
| --- | --- | --- | --- |
| S01 | `backend/routers/ops_and_admin.py:179` chỉ kiểm tra phạm vi phòng khi sửa nhiệm vụ; tự đặt hoàn thành khi progress=100. `dispatches_and_tasks.py:1768` có kiểm tra vai trò duyệt. | Có thể hoàn thành qua API cũ để đi vòng quy trình mới; không đồng bộ trạng thái liên quan. | 2, 4 |
| S02 | `patch_task_v2` xử lý vai trò duyệt trong chuỗi `if/elif`; payload có thể gửi đồng thời `workflow_stage`, `status`, `progress`. | Cần kiểm tra tổ hợp mâu thuẫn, đặc biệt `workflow_stage=tra_lai` + `status=hoan_thanh`, và các nhánh không kiểm tra tư cách người thực hiện. | 4 |
| S03 | `dispatches_and_tasks.py:2366` mở lại task nhưng chỉ ghi lịch sử văn bản đến và thông báo trong nhánh này. | Văn bản đến/phản ánh có thể vẫn ghi đã xử lý sau khi task được làm lại; cần xác định quy tắc tổng hợp. | 3, 4, 8 |
| S04 | `_assert_unique_outgoing_issue_number` kiểm tra bằng SELECT rồi ghi; schema chưa có unique constraint tương ứng. Năm được lấy từ `created_at` tại `dispatches_and_tasks.py:1079`. | Cần tái hiện cấp trùng đồng thời và nháp tạo năm trước nhưng phát hành năm sau. | 5, 9, 10 |
| S05 | `drafting_v2.py:423` cập nhật văn bản đi đã liên kết khi publish lại; nhánh cập nhật chưa kiểm tra trạng thái phát hành. | Có thể sửa nội dung văn bản đã hoàn thành/lưu trữ thông qua draft. | 5 |
| S06 | `executive_ops.py:515–520` tạo chuỗi SLA bằng công thức từ tỷ lệ hiện tại và giới hạn 85–100; có nhãn xu hướng cố định. | Đã thấy dữ liệu chuỗi được tổng hợp theo công thức, chưa chứng minh là lịch sử thật. Phải kiểm tra toàn bộ định nghĩa chỉ số và nguồn dữ liệu. | 8 |
| S07 | Nhiều router dùng `date.today()`; dữ liệu thời điểm dùng UTC từ `utc_now_iso()`. Nhiều trường ngày ở schema là chuỗi. | Cần kiểm tra ngày không tồn tại, so sánh chuỗi, ngày chuyển tháng/năm và múi giờ máy chủ. | 3–5, 8, 9 |

S01–S05 và S07 là đầu mối khảo sát, chưa phải kết luận lỗ hổng đã khai thác được. Không đánh dấu “đã sửa” hoặc gán mức độ cuối cùng trước khi có test tái hiện.

## 2. Phạm vi bao phủ bắt buộc

| Khu vực | File chính | Task phụ trách |
| --- | --- | --- |
| Xác thực và phiên | `auth.py`, `routers/auth_router.py`, `main.py` | 0, 2 |
| Tổ chức, cán bộ, tài khoản, tích hợp, thông báo | `routers/org_and_profile.py`, `routers/ops_and_admin.py` | 2, 8, 10 |
| Văn bản đến, đi, giao việc, bình luận, lịch sử | `routers/dispatches_and_tasks.py` | 3, 4, 5 |
| Soạn thảo, Copilot, xuất DOCX | `routers/drafting_v2.py`, `services/nd30_engine.py` | 5, 7 |
| Kho văn bản, đề nghị cập nhật, tệp, phiên M05 | `routers/docs_and_files.py` | 6, 7 |
| Hội thoại, SSE, feedback, artifact, ngữ cảnh công việc | `routers/ai_conversations.py` | 7, 10 |
| Sổ tay và kho dữ liệu | `routers/notebooks_and_kb.py` | 6, 7 |
| API workspace và các mô-đun cũ | `routers/workspace.py`, phần M06/M07 của `ops_and_admin.py` | 2, 4, 6, 7 |
| Điều hành, KT-XH, phản ánh, lịch họp | `routers/executive_ops.py` | 8 |
| AI, tìm kiếm, LLM, parser, bảng biểu, đối chiếu hồ sơ | Toàn bộ 8 file trong `backend/services/` | 6, 7, 9 |
| Schema, migration, seed, clone tenant, SQLite | `db.py`, `schemas.py`, script backup/export và cấu hình deploy | 0, 9, 10 |
| Hợp đồng với frontend | `app/app/lib/api.ts`, `session.ts`, proxy và loader/action gọi API | 1, 10 |

## 3. Cách làm và đầu ra

Chọn rà soát theo rủi ro và chuỗi nghiệp vụ, kết hợp kiểm kê toàn bộ endpoint. Chỉ chạy lại test cũ không phát hiện được các quy tắc chưa có test; viết lại kiến trúc ngay từ đầu sẽ làm khó phân biệt lỗi hiện hữu và lỗi mới.

Các artifact được tạo **khi thực thi**, chưa tạo trong lần lập plan này:

- `docs/backend-audit/2026-12-04/backend-audit-report.md`: báo cáo, baseline, phát hiện, quyết định nghiệp vụ và kết quả cuối.
- `docs/backend-audit/2026-12-04/endpoint-coverage.csv`: mỗi cặp method/path một dòng; phân biệt code đã đọc với hành vi đã chạy test.
- `docs/backend-audit/2026-12-04/business-rules.md`: vai trò, trạng thái, bất biến dữ liệu và nguồn yêu cầu.
- `docs/backend-audit/2026-12-04/remediation-plan.md`: backlog khắc phục theo từng lỗi đã xác minh.
- `backend/tests/test_backend_audit_*.py`: chỉ thêm test có giá trị chứng minh hành vi hoặc tái hiện lỗi; tái sử dụng helper/test hiện hữu khi phù hợp.

**Hợp đồng ghi nhận:**

```text
Finding: ID | mức độ | trạng thái | quy tắc/nguồn | file:dòng | actor/tenant
         | dữ liệu đầu vào | bước tái hiện | kỳ vọng | thực tế
         | ảnh hưởng | test/log | hướng khắc phục | phụ thuộc/quyết định còn mở

Coverage CSV: method,path,router,business_rule,roles,tenant_scope,
              test_reference,static_review,runtime_result,finding_ids
```

Mức độ: **P0** lộ dữ liệu khác tenant/mật hoặc mất dữ liệu nghiêm trọng; **P1** vượt quyền duyệt/phát hành, sửa hồ sơ đã ban hành, hỏng luồng chính; **P2** sai trạng thái, SLA/KPI, validation hoặc thiếu truy vết; **P3** bất nhất nhỏ có cách xử lý thay thế. Phân loại theo ảnh hưởng đã tái hiện, không chỉ theo tên module. Trạng thái: `suspected`, `confirmed`, `needs_business_decision`, `fixed`, `verified`, `not_reproduced`, `blocked_environment`.

## 4. Các task thực thi

### Task 0: Thiết lập môi trường và baseline có thể lặp lại

**Files:** đọc `backend/requirements.txt`, `deploy/scripts/continuous_test_loop.py`, `backend/tests/test_production_config.py`, `test_split_repos.py`, `test_wave28_standalone_ci_and_clean_build_test.py`; ghi phần baseline trong báo cáo.

- [ ] Ghi commit, Python/package versions, cấu hình auth/tenant/LLM dùng trong test; chỉ ghi trạng thái có/không của secret.
- [ ] Chuẩn bị môi trường test riêng từ requirements; bảo đảm có `rsync` và công cụ Node cần cho test export. Kiểm tra tương thích Python 3.14.10 đang có trước khi quy lỗi cho ứng dụng.
- [ ] Chạy toàn bộ suite bằng lệnh baseline ở trên; lưu đầy đủ stdout/stderr, exit code, tổng số test, skip và ResourceWarning.
- [ ] Chạy riêng nhóm đang đỏ để tách lỗi môi trường, lỗi test và lỗi backend. Không bỏ test hoặc sửa kỳ vọng chỉ để xanh.

**Nghiệm thu:** toàn bộ module import được; mỗi failure có nguyên nhân và owner rõ ràng. Baseline có thể còn lỗi sản phẩm nhưng không được gọi là hợp lệ nếu vẫn thiếu dependency làm mất phần lớn test.

### Task 1: Lập danh mục API, mô hình nghiệp vụ và quy tắc chuẩn

**Files:** đọc tất cả `backend/routers/*.py`, `backend/main.py`, `backend/schemas.py`, `backend/db.py`, tài liệu spec ở đầu plan và API client/loader/action frontend; tạo CSV và `business-rules.md`.

- [ ] Kiểm kê method/path từ source và `app.routes`; đối chiếu 148 endpoint router + 2 endpoint trực tiếp tại mốc hiện tại, phát hiện trùng route/route bị che.
- [ ] Với mỗi API, ghi actor, tenant/cơ quan/phòng, object ownership, input, output, trạng thái trước/sau, bảng bị ghi và tác dụng phụ.
- [ ] Vẽ bảng chuyển trạng thái văn bản đến, nhiệm vụ, văn bản đi, gia hạn, phản ánh, cuộc hội thoại và đề nghị cập nhật KB; ghi cả các chuyển trạng thái bị cấm.
- [ ] Tìm quy tắc thiếu hoặc mâu thuẫn giữa spec/test/code; ghi `needs_business_decision`, không tự biến code hiện tại thành yêu cầu đúng.
- [ ] Lập bảng tương thích API cũ/mới, xác định dữ liệu chung và quy tắc phải dùng chung.

**Nghiệm thu:** mỗi endpoint có dòng bao phủ và task phụ trách; quy tắc có nguồn hoặc được ghi rõ là đề xuất cần chốt.

### Task 2: Xác thực, RBAC và cô lập tenant/cơ quan/phòng

**Files:** `backend/auth.py`, `routers/auth_router.py`, `routers/org_and_profile.py`, `routers/ops_and_admin.py` và helper quyền ở mọi router.

**Tests:** tái sử dụng `test_auth_and_granular_rbac.py`, `test_zero_trust_rbac_and_tenants.py`, `test_plan1_org_and_profile_api.py`, `test_wave17_token_revocation_stateful_rbac_and_export.py`; bổ sung `test_backend_audit_access_matrix.py`.

- [ ] Tạo fixture hai tenant với cùng email và ID tài nguyên, hai cơ quan, hai phòng; đủ sáu vai trò và các cờ quyền khác nhau. Login lấy token thật, token bắt buộc.
- [ ] Kiểm tra list/detail/search/export/download/upload/mutation: khác tenant, khác cơ quan, khác phòng, người được giao đích danh, người chỉ phối hợp và người không liên quan.
- [ ] Kiểm tra token hết hạn/sai tenant, đổi mật khẩu, khóa/xóa/đổi vai trò, cookie/header xung đột, Cloudflare trust mode và chính sách logout.
- [ ] So sánh quyền qua API M06/M07 cũ với API tổ chức/công việc mới; kiểm tra không tự nâng vai trò, không mất quản trị viên cuối cùng và không gán cán bộ vào phòng/cơ quan không tương thích.
- [ ] Kiểm tra bảo vệ object ở bình luận, history, feedback, artifact, thông báo và file; bảo vệ cả metadata, số đếm và kết quả tổng hợp.
- [ ] Đối chiếu `two_fa_enabled`/Telegram/bot với flow login và trạng thái tích hợp thực tế; ghi rõ cấu hình và chức năng đã được thực thi.

**Chạy:** `.venv/bin/python -m unittest backend.tests.test_backend_audit_access_matrix -v`.

**Nghiệm thu:** từng case bị từ chối không thay đổi DB/tác dụng phụ; quyền đặc biệt và ngoại lệ liên cơ quan có căn cứ, không suy đoán.

### Task 3: Văn bản đến và phân công xử lý

**Files:** `backend/routers/dispatches_and_tasks.py` phần `/den`, `backend/schemas.py`, `backend/db.py`.

**Tests:** `test_plan3_dispatches_tasks_and_nd30.py`, `test_domain_workflows_hardening.py`, `test_clerical_delegation_and_extensions.py`; bổ sung `test_backend_audit_incoming.py`.

- [ ] Kiểm tra tiếp nhận thủ công/extract: số đến, ngày ban hành/tiếp nhận/hạn, metadata tệp, lĩnh vực/phòng/cơ quan, độ khẩn/mật và trường bắt buộc còn thiếu.
- [ ] Kiểm tra giao người không tồn tại/bị khóa/khác phạm vi, phối hợp trùng hoặc sai email, giao lại và bấm assign hai lần.
- [ ] Tạo một văn bản có ít nhất hai task; xác minh đóng văn bản chỉ theo quy tắc đủ điều kiện, bao gồm nhu cầu phúc đáp.
- [ ] Kiểm tra thu hồi trước/trong/sau xử lý; task con còn hoạt động, thông báo và quyền truy cập sau thu hồi.
- [ ] Đối chiếu gợi ý giao việc với lĩnh vực, vai trò, tải công việc và cùng phạm vi; dữ liệu đầu vào thiếu phải trả cảnh báo/cần bổ sung thay vì xác nhận giá trị suy đoán.

**Chạy:** `.venv/bin/python -m unittest backend.tests.test_backend_audit_incoming -v`.

**Nghiệm thu:** mỗi thao tác cho đúng một kết quả nghiệp vụ, người nhận phù hợp và trạng thái cha/con có bằng chứng SQL/API.

### Task 4: Công việc, duyệt kết quả, ủy quyền, gia hạn và làm lại

**Files:** `backend/routers/dispatches_and_tasks.py` phần `/cong-viec`, `backend/routers/ops_and_admin.py` phần M06, `backend/schemas.py`.

**Tests:** `test_clerical_delegation_and_extensions.py`, `test_wave23_reserved_tenant_slug_and_task_kpi_sync.py`; bổ sung `test_backend_audit_task_lifecycle.py`.

- [ ] Chạy ma trận trạng thái trước × action × actor; tách quyền xem khỏi quyền sửa, chuyển người xử lý, sửa hạn và duyệt hoàn thành.
- [ ] Gửi payload mâu thuẫn qua PATCH: `tra_lai + hoan_thanh`, `dang_xu_ly + hoan_thanh`, progress=100, hoàn thành không đủ progress và PATCH rỗng; kiểm tra cả status/workflow_stage/progress sau ghi.
- [ ] Dùng chuyên viên gọi API M06 và V2 trên cùng task; tái hiện S01/S02, kiểm tra cả đóng task trực tiếp và nhánh tự hoàn thành bằng tiến độ.
- [ ] Kiểm tra đúng người chủ trì/phối hợp/theo dõi; cờ `my_role` do client gửi không được tự tạo quyền cho actor.
- [ ] Kiểm tra delegate và gia hạn: đề nghị đang chờ, đề nghị trùng, duyệt hai lần, người duyệt sai thẩm quyền, hạn mới không hợp lệ, task đã đóng và hai yêu cầu duyệt cạnh tranh.
- [ ] Làm lại task đã hoàn thành; kiểm tra progress, reopen_count, văn bản đến, phản ánh, lịch sử, thông báo và KPI; trả lại rồi giao lại phải đi được tiếp.
- [ ] Với mỗi lỗi xác minh, lưu regression test đỏ và mô tả quy tắc bị vi phạm để đưa vào remediation; chưa sửa trong pha audit.

**Chạy:** `.venv/bin/python -m unittest backend.tests.test_backend_audit_task_lifecycle -v`.

**Nghiệm thu:** không có đường cập nhật phụ bỏ qua duyệt; tổ hợp trạng thái hợp lệ có định nghĩa duy nhất, đồng bộ trên mọi API đọc.

### Task 5: Dự thảo, văn bản đi, cấp số và tính bất biến sau phát hành

**Files:** `backend/routers/drafting_v2.py`, `backend/routers/dispatches_and_tasks.py` phần `/di`, `backend/db.py`.

**Tests:** `test_domain_workflows_hardening.py`, `test_clerical_delegation_and_extensions.py`; bổ sung `test_backend_audit_outgoing.py`.

- [ ] Kiểm tra chuỗi draft → trình ký → lãnh đạo duyệt/trả lại → văn thư cấp số/phát hành → lưu trữ/thu hồi, qua cả action chuyên biệt và PATCH tổng quát.
- [ ] Thử tạo thẳng `hoan_thanh`, bỏ qua duyệt, phát hành thiếu số/người ký, đổi nội dung/số sau phát hành, publish lại draft đã liên kết và sửa draft sau ban hành.
- [ ] Kiểm tra `incoming_doc_id`, `task_id`, `outgoing_doc_id` có tồn tại, được actor phép liên kết và cùng phạm vi nghiệp vụ; thử ID thuộc phòng/cơ quan khác trong cùng DB.
- [ ] Kiểm tra số phát hành theo phạm vi sổ đã xác định: cơ quan, năm nghiệp vụ, loại văn bản; chuẩn hóa số 0 đầu/khoảng trắng/ký hiệu và trường hợp dùng lại số sau thu hồi.
- [ ] Chạy hai request cấp cùng số đồng thời; kiểm tra unique/transaction, không chỉ dựa vào gợi ý next-number. Nháp ngày 31/12 phát hành ngày 01/01 phải thuộc đúng năm theo quy tắc đã chốt.
- [ ] Đối chiếu nội dung trên draft, văn bản đi, artifact liên quan và DOCX sau cấp số; kiểm tra lịch sử bất biến, không lặp notification và trạng thái văn bản đến/task/phản ánh.

**Chạy:** `.venv/bin/python -m unittest backend.tests.test_backend_audit_outgoing -v`.

**Nghiệm thu:** đúng thẩm quyền mỗi bước, không sửa ngầm bản phát hành và không cấp trùng trong phạm vi sổ.

### Task 6: Kho tri thức, hiệu lực, thay thế và phạm vi truy xuất

**Files:** `backend/routers/docs_and_files.py`, `backend/routers/notebooks_and_kb.py`, `backend/services/legal_kb.py`, `backend/services/ai_engine.py`, `backend/db.py`.

**Tests:** `test_plan2_notebooks_and_datacenter.py`, `test_vn_search_and_doc_viewer.py`, `test_domain_workflows_hardening.py`; bổ sung `test_backend_audit_knowledge.py`.

- [ ] Tạo/cập nhật/upload/đề nghị/duyệt/từ chối/thay thế/thu hồi văn bản qua M04 và KB API; đối chiếu status, validity_status, ngày hiệu lực/hết hiệu lực và superseded_by.
- [ ] Kiểm tra văn bản chưa đến ngày hiệu lực, hết hạn theo ngày nhưng chưa đổi cờ, thay thế khác cơ quan, trùng số hiệu khác cơ quan và chuỗi/vòng thay thế.
- [ ] Tìm kiếm có dấu/không dấu/NFD, số hiệu viết tắt, truy vấn nhiều ý; tập kết quả AI phải tuân thủ cùng quyền với detail/download.
- [ ] Sau khi thay thế/xóa/đổi quyền, hỏi lại ở M01, hội thoại, Copilot và sổ tay; phân biệt nguồn notebook là bản sao với liên kết sống theo yêu cầu đã chốt.
- [ ] Kiểm tra folder, bảng trích xuất và hàng chờ duyệt không lộ metadata ngoài phạm vi; xóa tài liệu không để orphan blob/bảng/quan hệ.

**Chạy:** `.venv/bin/python -m unittest backend.tests.test_backend_audit_knowledge -v`.

**Nghiệm thu:** nguồn AI có thể truy ngược tới tài liệu được phép dùng và đúng hiệu lực; không có đường truy xuất phụ vượt chính sách kho.

### Task 7: AI, phiên nhạy cảm, SSE, tài liệu và thể thức

**Files:** `backend/routers/ai_conversations.py`, `workspace.py`, `notebooks_and_kb.py`, `drafting_v2.py`, `docs_and_files.py`; toàn bộ `backend/services/*.py`.

**Tests:** `test_plan2_conversations_and_trace.py`, `test_ai_3pane_parity.py`, `test_ai_hoi_dap_polish.py`, `test_gemini_llm_gateway.py`, `test_plan1_schema_rbac_and_xlsx.py`, `test_exhaustive_nd30_and_llm_fuzz.py`; bổ sung `test_backend_audit_ai_lifecycle.py`.

- [ ] Kiểm tra send và stream tương đương về quyền, nguồn, work_context, file được giữ/được duyệt, artifact, citations và lưu trữ; edit/regenerate không xóa hoặc sửa message khác phạm vi.
- [ ] Kiểm tra cancel trước/sau khi sinh/lưu, hủy lặp, run_id cũ, hai run cùng conversation, disconnect, xóa hội thoại lúc LLM đang chạy; không lưu trùng hoặc phục hồi dữ liệu đã xóa.
- [ ] Với phiên nhạy cảm, theo dõi ghi DB/audit/log và mock mọi lời gọi gateway; dữ liệu RAM không được ghi bền ngoài quy tắc cho phép. Kiểm tra TTL/dọn RAM/restart.
- [ ] Phân biệt `sensitive` với `air_gapped`; chế độ air-gapped và tệp bị đánh dấu mật phải bảo đảm không gọi dịch vụ ngoài trên mọi nhánh, gồm artifact và soạn thảo.
- [ ] Kiểm tra sổ tay chỉ dùng nguồn của sổ, nguồn không đủ phải báo thiếu; trích dẫn LLM phải khớp nguồn thật, không chỉ có chuỗi marker.
- [ ] Kiểm tra PDF scan, DOCX, XLSX nhiều sheet/ẩn, CSV sai encoding, BOM/NFC/NFD, dữ liệu tiền/diện tích/ngày, công thức và dòng tổng/lũy kế; số trong câu trả lời và tool trace phải khớp dữ liệu kiểm chứng.
- [ ] Kiểm tra timeout, 429/5xx, response lỗi cấu trúc/rỗng, fallback, cấu hình sai và redact secret; mock upstream trong suite bắt buộc. Live LLM smoke được ghi riêng nếu có môi trường.
- [ ] Đối chiếu tạo/audit/export văn bản cho từng cơ quan và loại văn bản, ngày, ký hiệu, người ký và nguồn căn cứ. Dùng fixture chuẩn độc lập để tránh engine sinh và engine chấm cùng sai.
- [ ] Kiểm tra upload giới hạn tài nguyên, tên tệp/MIME, zip/PDF bomb, URL connector/SSRF và prompt injection từ tài liệu không được mở rộng quyền truy cập.

**Chạy:** `.venv/bin/python -m unittest backend.tests.test_backend_audit_ai_lifecycle -v`, sau đó các nhóm parser/LLM hiện hữu liên quan.

**Nghiệm thu:** riêng tư, nguồn trích dẫn, kết quả tính toán và tác dụng phụ được kiểm tra độc lập; fallback không che lỗi hoặc tạo khẳng định thiếu nguồn.

### Task 8: Điều hành, KPI, phản ánh, lịch họp và thông báo

**Files:** `backend/routers/executive_ops.py`, `org_and_profile.py` phần thông báo, các nhánh tạo notification trong router khác.

**Tests:** `test_plan4_executive_dashboards.py`, `test_domain_workflows_hardening.py`; bổ sung `test_backend_audit_executive_metrics.py`.

- [ ] Viết bảng định nghĩa từng KPI: nguồn bảng/cột, mẫu số, kỳ lọc, phạm vi quyền, thời điểm hoàn thành, trạng thái loại trừ và dữ liệu trống.
- [ ] Tạo fixture biết trước gồm đúng hạn, quá hạn, hoàn thành muộn, chờ duyệt, làm lại, task phối hợp; tính kỳ vọng bằng tay và so sánh mọi dashboard/card/workload.
- [ ] Kiểm tra S06: chuỗi SLA 30 ngày và xu hướng phải có nguồn lịch sử; khi thiếu lịch sử, ghi thiếu dữ liệu thay vì tự tạo số. Kiểm tra không cộng trùng cùng task vào nhiều nhóm nếu hợp đồng yêu cầu các nhóm loại trừ nhau.
- [ ] Kiểm tra phản ánh → giao xử lý → gia hạn → duyệt → đóng → làm lại, SLA theo mức độ, phân công lặp và điểm hài lòng ngoài miền hợp lệ.
- [ ] Kiểm tra lịch họp: ngày giờ có múi giờ, hôm nay/sắp tới/đã qua, phạm vi cơ quan và chính sách xung đột nếu spec có yêu cầu.
- [ ] Kiểm tra thông báo list/count/read/read-all/SSE: đúng người và tenant, không tạo trùng khi retry, truy cập bằng ID người khác, reconnect và đóng stream.

**Chạy:** `.venv/bin/python -m unittest backend.tests.test_backend_audit_executive_metrics -v`.

**Nghiệm thu:** mọi số liệu trả về có thể tái tính từ dữ liệu nguồn, đúng kỳ/phạm vi và không trình bày dữ liệu mô phỏng như lịch sử thật.

### Task 9: Validation, dữ liệu, migration, transaction và phục hồi

**Files:** `backend/db.py`, `backend/schemas.py`, phần ghi DB của mọi router, `backend/auth.py` phần tenant migration, `deploy/scripts/backup-sqlite.sh`.

**Tests:** `test_db_and_sessions.py`, `test_concurrency_and_session_stress.py`, `test_chaos_and_validation_boundaries.py`, `test_wave14_audit_secret_redaction_and_sqlite_backup.py`; bổ sung `test_backend_audit_data_integrity.py`.

- [ ] Kiểm tra DB mới, DB schema cũ có dữ liệu, chạy init/migration hai lần, root và cloned tenant; không tự seed lại hoặc ghi đè dữ liệu người dùng.
- [ ] Kiểm kê foreign key/unique/check/index và kiểm tra orphan ID, email đổi/xóa, JSON hỏng, string rỗng/null/whitespace, giá trị số âm/biên và ngày không hợp lệ.
- [ ] Chốt quy tắc ngày nghiệp vụ `Asia/Ho_Chi_Minh`, UTC lưu trữ; test 00:00 Việt Nam, cuối tháng/năm, năm nhuận và date-only so với timestamp. Không phụ thuộc timezone máy chạy test.
- [ ] Chèn lỗi có kiểm soát trước/sau các bước ghi: tạo task, cập nhật cha, thông báo, lịch sử/audit; xác định commit nào làm dữ liệu dở dang hoặc trả 500 sau khi thực tế đã lưu.
- [ ] Kiểm tra ghi cạnh tranh/WAL/busy timeout, thứ tự khóa, mất cập nhật; đối chiếu trạng thái sau lỗi và sau retry.
- [ ] Backup và restore root cùng tenant trong lúc có ghi; chạy `PRAGMA integrity_check` và `PRAGMA foreign_key_check` trên bản phục hồi, rồi thử đọc luồng nghiệp vụ.

**Chạy:** `.venv/bin/python -m unittest backend.tests.test_backend_audit_data_integrity -v`.

**Nghiệm thu:** migration lặp an toàn, không orphan ngoài ngoại lệ đã ghi nhận; thao tác nhiều bảng có ranh giới transaction rõ và phục hồi được.

### Task 10: Kiểm thử chuỗi đầy đủ và hợp đồng frontend/backend

**Files:** test chuỗi hiện hữu `backend/tests/test_cross_module_stateful_chains.py`, `test_e2e_workflow.py`, `test_final_review_fixes.py`; bổ sung `test_backend_audit_end_to_end.py`; đọc `app/app/lib/api.ts`, `session.ts`, proxy và loader/action liên quan.

- [ ] Chạy chuỗi chuẩn: tiếp nhận → giao → xử lý → trình duyệt → soạn phúc đáp → duyệt/cấp số → phát hành → đóng hồ sơ → dashboard/thông báo.
- [ ] Chạy chuỗi ngoại lệ: trả lại, gia hạn từ chối/chấp thuận, làm lại sau hoàn thành, thu hồi, văn bản nhiều task, đổi người phụ trách và khóa tài khoản giữa luồng.
- [ ] Chạy chuỗi kho: đề nghị thay thế → duyệt → tra cứu AI → trích dẫn → tải bản gốc; xác minh nguồn cũ bị xử lý đúng chính sách.
- [ ] Chạy các điểm cạnh tranh đã nêu ở Review Focus bằng barrier/sự kiện đồng bộ, không dùng sleep tùy ý để đoán thứ tự.
- [ ] Đối chiếu frontend payload/response, error envelope, filter/pagination, cookie/token, proxy SSE và tải tệp; ghi rõ chỗ cần thay đổi hợp đồng trước khi đề xuất sửa backend.
- [ ] Kiểm tra cấu hình deploy: single worker, timeout SSE, giới hạn request/upload, CORS/cache và export backend độc lập. Không gọi script push/deploy thật trong audit.

**Chạy:** `.venv/bin/python -m unittest backend.tests.test_backend_audit_end_to_end -v` và toàn bộ backend suite khi môi trường đã đủ.

**Nghiệm thu:** fixture và DB chứng minh đúng kết quả ở cuối từng bước, bao gồm response đọc từ các phân hệ liên quan; không chỉ kiểm tra status code.

### Task 11: Tổng hợp báo cáo và backlog khắc phục

**Files:** hoàn thiện bốn artifact tại `docs/backend-audit/2026-12-04/`; đối chiếu toàn bộ test/log.

- [ ] Gán mức độ cho finding đã có bằng chứng; gộp triệu chứng chung gốc lỗi, giữ riêng lỗi môi trường và yêu cầu còn thiếu quyết định.
- [ ] Hoàn tất coverage CSV cho toàn bộ endpoint; mỗi dòng phải có kết quả hoặc lý do chưa kiểm tra, không để ô trống bị hiểu là đã đạt.
- [ ] Với từng lỗi cần sửa, ghi đúng file, regression test, hành vi mong muốn, tác động API/dữ liệu và trình tự migration nếu có. Ưu tiên P0 → P1 → P2 → P3, xử lý phụ thuộc trước.
- [ ] Đề xuất dùng chung quy tắc cho API cũ/mới chỉ tại điểm đã chứng minh bị lệch; tránh gộp refactor lớn vào bản vá nghiệp vụ.
- [ ] Cho mỗi bản vá tương lai: chạy test tái hiện đỏ → sửa tối thiểu → test xanh → nhóm hồi quy → kiểm tra diff và ghi bằng chứng; tách commit theo lỗi/luồng có thể nghiệm thu độc lập.
- [ ] Ghi rõ tổng số confirmed/suspected/needs_business_decision, test chạy/thất bại/skip, phạm vi chưa thể xác minh và tiêu chí còn thiếu trước khi tuyên bố đạt.

**Nghiệm thu audit:** có báo cáo đủ bao phủ, bằng chứng tái hiện và backlog thực thi được. Audit hoàn tất vẫn có thể còn lỗi; không đồng nghĩa backend đã được sửa hoặc sẵn sàng phát hành.

## 5. Thứ tự và các quyết định nghiệp vụ cần xử lý

**Thứ tự:** `0 → 1 → 2 → 3 → 4 → 5 → 6 → 7 → 8 → 9 → 10 → 11`. Khi đọc code ở từng task vẫn kiểm tra validation/transaction tại chỗ; Task 9 tổng hợp kiểm tra toàn cục. Phát hiện P0/P1 được ghi ngay và đưa lên đầu backlog, không chờ cuối báo cáo.

Ưu tiên làm rõ từ tài liệu/test hiện có; chỉ chuyển cho chủ nghiệp vụ khi còn mâu thuẫn thật sự:

| Quyết định | Ảnh hưởng |
| --- | --- |
| Hoàn thành task là kết quả được duyệt hay chỉ là tiến độ 100%? Người phối hợp được sửa những trường nào? | Ma trận quyền và một trạng thái chuẩn giữa M06/V2 |
| Văn bản đến cần phúc đáp được đóng khi task xong hay khi văn bản đi đã phát hành? Khi làm lại/thu hồi có mở lại hồ sơ cha? | Điều kiện khép kín hồ sơ và SLA |
| Năm/sổ cấp số lấy theo ngày phát hành hay ngày tạo? Có tách theo loại văn bản, cho tái dùng số đã thu hồi hay không? | Uniqueness, migration và quy trình văn thư |
| Văn bản đã phát hành được sửa bằng phiên bản thay thế hay chỉ thu hồi/tạo mới? | Khóa sửa draft/outgoing và lịch sử |
| SLA dùng ngày lịch hay ngày làm việc; dừng đồng hồ khi chờ duyệt/gia hạn thế nào? Notebook giữ bản sao nguồn hay cập nhật quyền/hiệu lực theo kho? | Hạn xử lý, KPI và nguồn AI |

## 6. Tiêu chí kết thúc và kiểm tra lại plan

- [ ] 100% endpoint được kiểm kê; mọi dòng có task phụ trách và trạng thái kiểm tra cuối cùng.
- [ ] Toàn bộ sáu vai trò, hai tenant và các ranh giới cơ quan/phòng được đưa vào ma trận quyền.
- [ ] Các chuỗi nghiệp vụ chuẩn, trả lại, làm lại, thu hồi, thay thế, hủy stream và cạnh tranh có kịch bản cụ thể.
- [ ] Năm mục Review Focus có test thuộc task sở hữu hành vi.
- [ ] Mỗi lỗi confirmed có bước tái hiện và kiểm tra DB/tác dụng phụ; không lấy số lượng test xanh làm thay thế cho coverage nghiệp vụ.
- [ ] Chỉ tuyên bố khắc phục sau khi test tái hiện và suite liên quan đã chạy lại thành công. P0/P1 hoặc quyết định nghiệp vụ chưa chốt phải được trình bày rõ trong kết luận.
- [ ] Trong lần lập plan: kiểm tra lại đường dẫn source/test, danh mục router/service, bằng chứng baseline và diff tài liệu; không thay đổi code sản phẩm.

**Trạng thái bàn giao:** Hoàn tất khảo sát sơ bộ và lập plan. Chưa thực thi audit đầy đủ; chưa sửa backend, chưa có kết luận toàn hệ thống đạt nghiệp vụ.

## Kết quả thực thi ngày 04/12/2026

Đã thực thi khảo sát và kiểm chứng theo các nhóm task. Xem [báo cáo](../../backend-audit/2026-12-04/backend-audit-report.md), [coverage](../../backend-audit/2026-12-04/endpoint-coverage.csv) và [backlog](../../backend-audit/2026-12-04/remediation-plan.md). Checklist chi tiết chưa được đánh dấu đạt toàn bộ vì còn test tái hiện lỗi, quyết định nghiệp vụ và giới hạn kiểm chứng đã ghi trong báo cáo. Không hiểu việc chạy audit là đã sửa backend.
