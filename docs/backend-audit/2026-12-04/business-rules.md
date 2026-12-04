# Quy tắc nghiệp vụ đối chiếu backend

Ngày rà soát: 04/12/2026 (Asia/Ho_Chi_Minh). Nguồn: đặc tả 26/11, 28/11, 30/11 và 02/12 trong `docs/superpowers/specs/`, hợp đồng API frontend và các test hiện hữu. Những chỗ tài liệu không thống nhất được ghi thành quyết định còn mở; không lấy một nhánh code làm chuẩn duy nhất.

## BR-AUTH — Danh tính, tenant và phiên

- Chỉ token đã xác minh mới xác định actor trong cấu hình token bắt buộc. Header email không thay thế token trong production.
- Tenant lấy từ request phải phù hợp token; cùng email/ID ở hai DB không tạo quyền chuyển tenant cho chuyên viên. Ngoại lệ quản trị được kiểm tra theo code và đặc tả hiện có.
- Khóa tài khoản, đổi mật khẩu và hạ quyền phải có hiệu lực theo dữ liệu server, không theo claim vai trò cũ.
- `two_fa_enabled` chỉ được trình bày là đang bảo vệ login khi server thật sự yêu cầu bước hai. Đã xác minh A13 vi phạm.
- Bootstrap/accounts có thể công khai tên đơn vị để chọn đăng nhập. Danh sách tài khoản, liên hệ và cờ quyền không được tự công khai vì bật production nhưng quên một biến môi trường; A14 ghi rõ điều kiện cấu hình.
- `is_sensitive` nghĩa là lưu dữ liệu hội thoại trong RAM. `air_gapped` là chính sách không gửi nội dung tới LLM ngoài. Hai cờ không đồng nghĩa.

## BR-ORG — Vai trò, cơ quan, phòng và tổ chức

| Vai trò | Phạm vi và quyền dùng làm chuẩn kiểm tra |
| --- | --- |
| super_admin | Quản trị hệ thống/tenant theo ngoại lệ được thiết kế; có quyền duyệt task |
| ward_admin | Quản trị địa phương hiện tại, tổ chức và duyệt task; không tự suy ra toàn bộ quyền hệ thống M07 |
| agency_leader | Hồ sơ cơ quan phụ trách, duyệt ký văn bản và duyệt task trong phạm vi |
| dept_head | Giao/duyệt task của phòng; quyền duyệt ký văn bản đi không được suy ra từ quyền duyệt task |
| clerk | Tiếp nhận/phân công và thao tác văn thư trong cơ quan; phát hành sau phê duyệt, không tự duyệt kết quả task |
| specialist | Làm việc được giao, trình kết quả, đề nghị gia hạn và quản lý dự thảo riêng; các cờ quyền có thể mở thêm action được chỉ định |

Token-login fixture kiểm tra đủ sáu vai trò. `private_repo_access`, `can_manage_docs`, `can_approve_doc_requests`, `can_manage_tasks` không được thay cho kiểm tra object hoặc độ mật. Mã phòng `VP` có thể tồn tại trong các cơ quan khác nhau; phải xét cả `agency_id`.

Các danh mục phải tham chiếu cơ quan/phòng/người phụ trách hợp lệ; không xóa quản trị viên hệ thống cuối cùng. Đổi tên, khóa và chuyển cơ quan phải bảo toàn liên kết lịch sử; các ngoại lệ chuyển giao cần có chính sách riêng.

## BR-DOC — Văn bản đến và đi

| Thực thể | Chuỗi chuẩn | Điều kiện/ngoại lệ cần bảo vệ |
| --- | --- | --- |
| Văn bản đến | tiep_nhan → cho_phan_cong/da_phan_cong → dang_xu_ly → da_xu_ly | Có nhiều task thì tổng hợp trên toàn bộ tập task; thu_hoi chặn giao mới |
| Văn bản đi | du_thao → cho_ky → cho_phat_hanh → hoan_thanh → luu_tru | Duyệt ký và cấp số/phát hành là action khác nhau; không bỏ qua approval qua create/PATCH |
| Văn bản trả lại | cho_ky/cho_phat_hanh → tra_lai → sửa/trình lại | Lý do và lịch sử rõ; không cho sửa ngầm bản đã phát hành |
| Văn bản thu hồi | Trạng thái được phép → thu_hoi | Không tự dùng lại số hoặc phát hành lại nếu chưa có quy trình đã chốt |

Người phân công phải chọn người tồn tại và còn hoạt động. Giao đích danh liên cơ quan là **ngoại lệ hiện có** trong `assert_agency_and_security_access`; test đã xác minh người được chỉ định đọc được, người không liên quan bị chặn. Không kết luận ngoại lệ này là lỗ hổng; cần chủ nghiệp vụ xác nhận ai được phép giao liên cơ quan và theo căn cứ nào.

`incoming_doc_id`, `task_id`, `outgoing_doc_id` phải tồn tại và được phép liên kết; quyền tạo outgoing không tạo quyền đóng incoming thuộc cơ quan khác. Số phát hành cần duy nhất theo sổ/cơ quan/năm đã chốt và được bảo vệ bằng transaction/ràng buộc DB. Gợi ý `next-number` không phải đặt chỗ số.

## BR-TASK — Công việc và gia hạn

| workflow_stage | status/tiến độ kỳ vọng | Ai/action |
| --- | --- | --- |
| moi_giao | cho_xu_ly, thường 0 | Người có quyền giao việc |
| dang_xu_ly | dang_thuc_hien, 0–99 theo quy tắc tiến độ | Người thực hiện/quản lý có quyền |
| cho_duyet | Chưa được coi là hoàn thành | Người thực hiện trình kết quả |
| da_xong | hoan_thanh, 100 | Người có thẩm quyền phê duyệt |
| tra_lai | Chưa hoàn thành, có lý do | Theo action trả lại và phạm vi được giao |
| Làm lại | dang_xu_ly, tăng reopen_count | Người có quyền yêu cầu làm lại |

- M06 và V2 ghi cùng bảng `tasks`; phải tuân theo cùng quyền và cùng phép chuyển trạng thái. Progress 100 không được là đường đi vòng duyệt.
- Người nhìn thấy task theo phòng không tự có quyền sửa task không tham gia. `my_role` từ client không phải bằng chứng cấp quyền cho actor.
- Người xử lý đề nghị gia hạn, quản lý quyết định; PATCH hạn trực tiếp cần quyền riêng và truy vết. Một đề nghị chỉ có một quyết định cuối cùng kể cả khi có cạnh tranh.
- Task hoàn thành không nhận quyết định gia hạn đang treo. Làm lại phải cập nhật trạng thái nghiệp vụ liên quan; không để dashboard ghi hồ sơ đã xử lý trong khi task lại đang mở.

## BR-KB — Kho dữ liệu và nguồn pháp lý

- Kho riêng xét tenant/cơ quan/phòng; độ mật xét độc lập. Các API M04, KB, raw file, AI và export phải dùng cùng chính sách.
- Văn bản chưa đến ngày hiệu lực hoặc đã quá ngày hết hiệu lực không được mặc định dùng làm căn cứ hiện hành. Truy vấn lịch sử cần `as_of` rõ ràng.
- Phê duyệt thay thế phải giữ nguồn gốc, cập nhật hiệu lực bản cũ và không thay nhầm văn bản cùng số hiệu của cơ quan khác.
- Quy tắc pháp lý phải theo văn bản gốc được kiểm chứng; xem [nguồn pháp lý](legal-sources.md). Test cũ và engine tự chấm điểm có thể cùng lặp một dữ kiện sai.
- Sổ tay riêng chỉ chủ sở hữu/quản trị phù hợp được đọc; sổ tay chia sẻ vẫn bảo vệ quyền xóa nguồn. Nguồn nhập từ kho là bản sao hay liên kết sống cần được công bố rõ, nhất là sau thu hồi quyền.

## BR-AI / BR-FILE — Hội thoại, tệp, xử lý số liệu và stream

- File held không được dùng trước khi được phép; file mật và air-gapped không gửi cloud. Câu trả lời/số liệu/citations phải có nguồn thuộc phạm vi actor.
- Sync và SSE phải đồng nhất quyền và lưu trữ. Một run chỉ có một kết quả được lưu; run_id cũ không hủy run mới.
- Hủy/xóa trong lúc đang sinh là trạng thái kết thúc hợp lệ; không gây 500, ghi trùng hoặc làm sống lại dữ liệu đã xóa.
- Upload mặc định theo spec 25 MB, 20 file/hội thoại, 50 nguồn/sổ tay; giới hạn giải nén là ranh giới riêng. M05 10 MiB, API mới 25 MiB và proxy 15M hiện chưa đồng nhất (A25).
- Nội dung LLM và tài liệu là dữ liệu không tin cậy: không được mở rộng quyền hoặc thực thi lệnh do tài liệu yêu cầu. Test gateway dùng upstream giả lập; không dùng khóa thật trong audit.

## BR-METRIC / BR-FEEDBACK / BR-NOTIFY / BR-OPS

- Mỗi KPI phải có nguồn, mẫu số, kỳ, phạm vi và thời điểm hoàn thành. Không có khảo sát khác với 98% hài lòng; không có lịch sử khác với chuỗi SLA được tạo theo công thức.
- Task đóng muộn, chờ duyệt, quá hạn và làm lại phải được tính theo định nghĩa nhất quán. `updated_at` không tự chứng minh thời gian hoàn thành.
- Phản ánh → task xử lý → đóng/làm lại phải giữ liên kết rõ; retry assign không tạo thêm task bị bỏ quên.
- Notification chỉ đọc/đánh dấu cho đúng người trong đúng tenant. Cần phân biệt thông báo nghiệp vụ và nhật ký audit bất biến.
- Ngày nghiệp vụ đề xuất dùng Asia/Ho_Chi_Minh; timestamp lưu UTC. Schema phải chặn ngày không tồn tại. Phục hồi backup phải kiểm tra integrity, FK và đọc được luồng nghiệp vụ.

## Quyết định cần chủ nghiệp vụ chốt trước khi sửa

1. Hồ sơ cần phúc đáp đóng khi task được duyệt hay khi văn bản đi phát hành? Làm lại/thu hồi mở lại những trạng thái nào?
2. Phạm vi sổ cấp số có tách theo loại văn bản không; số đã thu hồi có được dùng lại không? Năm cấp số theo ngày cấp hay ngày ban hành chính thức?
3. SLA dùng ngày lịch/ngày làm việc và xử lý thời gian chờ duyệt/gia hạn ra sao?
4. Có chia sẻ draft ngoài owner không; nếu có phải thiết kế quyền chia sẻ cụ thể. Không dùng cùng cơ quan làm quyền ghi mặc định.
5. Ngoại lệ giao đích danh liên cơ quan: ai có quyền giao và ai chịu trách nhiệm độ mật?
6. Nguồn notebook là snapshot hay liên kết sống; hạn lưu/xóa phiên RAM, run cache và chính sách sau logout là gì?
7. Cơ chế 2FA thực tế và cách thể hiện trạng thái tích hợp khi chưa có challenge/verify server.
