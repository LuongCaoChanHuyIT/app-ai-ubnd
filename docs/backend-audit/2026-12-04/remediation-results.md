# Cập nhật backend sau rà soát ngày 04/12/2026

[Báo cáo rà soát](backend-audit-report.md) lưu bằng chứng trước khi sửa. Tệp này ghi hành vi của bản cập nhật.

| Nhóm | Hành vi sau cập nhật |
| --- | --- |
| A01–A06 | M04 xét độ mật và cơ quan khi đọc, sửa và tải tài liệu. API bản nháp kiểm tra chủ sở hữu. API công việc kiểm tra người tham gia, thẩm quyền hoàn thành và quyền sửa hạn. |
| A07–A11, A26–A27 | Chặn ghi đè nội dung sau duyệt hoặc phát hành. Kiểm tra quyền đối với hồ sơ liên kết. Văn thư chỉ phát hành bản đã được duyệt, có số và người ký. SQLite kiểm tra số trùng trong giao dịch ghi. Năm sổ theo giờ Việt Nam. Chỉ một quyết định gia hạn có thể cập nhật trạng thái đang chờ. |
| A12, A14–A15 | Cập nhật căn cứ của Luật Tổ chức chính quyền địa phương, giữ lịch sử văn bản cũ, kiểm tra khoảng hiệu lực trong truy xuất và mặc định ẩn danh sách tài khoản ở production. |
| A16–A21 | Đồng bộ trạng thái khi làm lại, kiểm tra ngày và liên kết, ghi nhật ký tiếp nhận trong cùng giao dịch, chặn giao cho tài khoản không hoạt động và chặn tạo trùng việc xử lý phản ánh. |
| A22–A23, A25, A28 | Giới hạn việc ghi lặp khi hủy cùng run ID, chặn run cũ hủy run mới, xử lý phiên bị xóa và dùng cùng giới hạn upload ở M04/M05. Cấu hình Nginx có khoảng trống cho phần bao ngoài multipart. |
| A24 | Ẩn chuỗi SLA suy diễn và hiển thị chưa có dữ liệu khi thiếu lịch sử, thời điểm hoàn thành hoặc mẫu khảo sát. |
| A13 | Thay nút bật 2FA bằng trạng thái chưa hỗ trợ. API từ chối kích hoạt khi chưa có cơ chế xác minh thứ hai. |

Bản cập nhật giữ khả năng cấp số và phát hành cùng thao tác của lãnh đạo. Văn thư thực hiện cấp số sau khi lãnh đạo duyệt. Điều chỉnh số đã cấp vẫn là thao tác riêng trong luồng hiện có. Nội dung và người ký của bản đã phát hành được bảo vệ.

Việc còn lại gồm triển khai cơ chế xác minh 2FA thật, định nghĩa và thu thập lịch sử SLA, chốt quy tắc hồ sơ cần phúc đáp và đối chiếu dữ liệu cấp số cũ. Số cũ chưa có năm sổ riêng tiếp tục được tra theo năm tạo.

Kiểm chứng trên workspace gồm 279/279 test đạt, trong đó có 56 test của đợt rà soát và bước build, kiểm thử frontend từ thư mục xuất sạch. Kiểm tra kiểu TypeScript đạt. Các test được chạy trên cơ sở dữ liệu kiểm thử.


## Triển khai

Bản frontend commit `28cdd14` đã được Vercel gán vào [tên miền production](https://ubnd-ai-frontend.vercel.app). Bản backend commit `9267b3c` đã qua CI và build Docker. Workflow dùng cơ chế tự triển khai của Render. Kiểm tra công khai xác nhận API backend và proxy frontend trả HTTP 200, nhưng endpoint health chưa cung cấp commit đang chạy.

- [Frontend CI và triển khai Vercel](https://github.com/LuongCaoChanHuyIT/ubnd-ai-frontend/actions/runs/47300957860)
- [Backend CI và build Docker](https://github.com/LuongCaoChanHuyIT/ubnd-ai-backend/actions/runs/47300953348)
