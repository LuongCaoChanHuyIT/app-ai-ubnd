# Phân Tích Thực Địa `phuongchoquan.ivier.vn/ai/hoi-dap` & Thiết Kế Nâng Cấp Hoàn Thiện UX/Tìm Kiếm/Tải Tệp

**Ngày lập:** 2026-12-02  
**Đối tượng khảo sát trực tiếp:** `https://phuongchoquan.ivier.vn/ai/hoi-dap` (phiên đăng nhập thực tế: *Nguyễn Trưởng Tiến Đạt — Chuyên viên · Ủy ban nhân dân — Nền tảng Chính quyền số Phường Chợ Quán*)  
**Đối tượng đối chiếu mã nguồn:** `UBND-AI-Support` tại `HEAD` (`78a8986`, đã hoàn tất Plan 1 & Plan 2 đồng bộ 3 cột)

---

## 1. Tóm Tắt Kết Quả Khảo Sát Trực Tiếp `phuongchoquan.ivier.vn/ai/hoi-dap`

### 1.1. Kiến trúc & tính năng ghi nhận trên bản chạy thực tế
- **Khung ứng dụng (App Shell):** Sidebar trái cố định `256px` (`w-sidebar`), Header dính `64px` (`h-header`), font `Be Vietnam Pro`, màu chính `#004B8F`, Radix UI primitives.
- **Không gian `/ai/hoi-dap`:**
  - Cột lịch sử hội thoại (`~288px`): nút `+ Cuộc trò chuyện mới`, ô tìm kiếm `Tìm cuộc trò chuyện`, phân nhóm thời gian (`7 NGÀY QUA`, `30 NGÀY QUA`, …), mỗi dòng hiển thị tiêu đề + `Bắt đầu DD-MM HH:mm` + menu `⋯` (`Đổi tên`, `Xóa`).
  - Khung hội thoại chính: Sub-header có nút đóng/mở lịch sử, tiêu đề + dòng phụ `Bắt đầu DD-MM HH:mm`, menu `⋯`.
  - Màn hình trống: Lời chào `Xin chào, Hôm nay tôi có thể giúp gì cho bạn?` + 4 thẻ gợi ý theo công việc cá nhân (`Việc mới được giao`, `Đang xử lý`, `Quá hạn, sắp đến hạn`, `Đã nộp, chờ duyệt`).
  - Khay `Tài liệu trong hội thoại (N/20)` trên ô nhập: hiển thị tên tệp, trạng thái `Đã sẵn sàng · N đoạn`, nút **Tải xuống (`↓`)** và **Gỡ (`×`)**.
  - Các hội thoại thực tế của cán bộ (`?id=5360`, `?id=5105`, `?id=5073`) cho thấy 3 nhóm nhu cầu thật: tra cứu công việc được giao, **so sánh 2 văn bản `.docx`**, và **đếm/lập bảng thủ tục hành chính từ tệp đính kèm**.

### 1.2. 6 điểm yếu UX & kỹ thuật phát hiện trực tiếp trên `phuongchoquan.ivier.vn`
1. **Nghẽn chiều rộng khung chat ở `1024px–1280px`:** `main#main-content` bọc `lg:p-8` (`64px` padding ngang) + sidebar `256px` + cột lịch sử `288px` chỉ còn `~416px–480px` cho nội dung chat → bảng Markdown bị bóp nghẹt (mã TTHC `1.010744` bị gãy thành 4 dòng).
2. **Lặp 2 cảnh báo pháp lý gần giống nhau trên màn hình trống:** Hiện đồng thời cả cảnh báo dưới 4 thẻ gợi ý lẫn cảnh báo dưới ô nhập.
3. **Nháy màn hình chào khi chuyển hội thoại (`?id=...`):** Khi bấm đổi hội thoại cũ, màn hình chào `Xin chào…` nháy hiện dưới tiêu đề mới trong lúc chờ tải tin nhắn (thiếu skeleton loader).
4. **Lỗi trợ năng Form (Chrome DevTools Issue `msgid=51`):** 6 phần tử form thiếu thuộc tính `id` hoặc `name` (gồm ô tìm cuộc trò chuyện và ô soạn câu hỏi).
5. **4 thẻ khởi đầu chỉ xoay quanh công việc cá nhân:** Chưa phản ánh nhu cầu dùng thật là so sánh văn bản, tra cứu TTHC, soạn thảo công văn.
6. **Thiếu bộ điều khiển trên tin nhắn & cột 3:** Trên các hội thoại đã kiểm tra chưa thấy thanh hành động tin nhắn / bộ chọn phạm vi dữ liệu.

---

## 2. Đối Chiếu Với Mã Nguồn Local `UBND-AI-Support` (`78a8986`)

Mã nguồn local đã **vượt trội** bản live ở nhiều hạng mục cốt lõi nhờ Plan 1 (`8a4c8ef`): đã có bố cục 3 cột tràn khung không lặp padding (`ChatSidebar` + `Main Chat` + `ChatArtifactPanel` A4 `794px` / `WorkContextPanel` `Bảng việc`), 11 thẻ công việc động 5 vai trò, cách ly tệp `MẬT` (`HELD`), streaming SSE + nút `Dừng tạo phản hồi`, khối suy luận + `cach-tinh`, hộp thoại nhận xét 6 thẻ lỗi và xuất Markdown.

Tuy nhiên, đối chiếu thực địa chỉ ra **4 khoảng trống thực tế vẫn còn tồn tại ngay trong `UBND-AI-Support`**:

| # | Khoảng trống trong `UBND-AI-Support` | Vị trí mã nguồn | Tác động |
| :-: | :--- | :--- | :--- |
| **U1** | **Tìm lịch sử hội thoại không khử dấu tiếng Việt, chưa tìm phía server & chưa phân trang**; ô `Tìm cuộc trò chuyện` thiếu `id`/`name` | `backend/routers/ai_conversations.py:765-813`, `app/app/routes/ai-hoi-dap.tsx:714-717,761` | Gõ `"van ban"` không tìm ra `"Văn bản"`; >100 hội thoại bị cắt; DevTools báo lỗi a11y form. |
| **U2** | **Thiếu nút & API tải tệp đính kèm trong `Tài liệu trong hội thoại`** | `backend/routers/ai_conversations.py:1025-1128`, `app/app/routes/ai-hoi-dap.tsx:1439-1463` | Cột `conversation_files.file_blob` đã có sẵn trong `backend/db.py:344` nhưng chưa lưu khi upload và chưa có endpoint tải lại tệp gốc như `phuongchoquan.ivier.vn`. |
| **U3** | **Nháy màn hình chào khi đổi hội thoại, lặp 2 cảnh báo trên màn hình trống, thiếu dòng phụ `Bắt đầu DD-MM HH:mm` & chấm trạng thái đang chạy** | `app/app/routes/ai-hoi-dap.tsx:257-305,932-934,1054-1098,1549-1551` | Gây giật UI khi bấm lịch sử (y hệt lỗi live); người dùng khó nhận biết phiên đang stream hoặc thời điểm tạo hội thoại. |
| **U4** | **Cột lịch sử chưa tự thu gọn trên mobile/tablet hoặc khi mở Cột 3 (`<1440px`), bảng Markdown hẹp dễ gãy mã số, thiếu lối tắt nghiệp vụ đa dạng** | `app/app/routes/ai-hoi-dap.tsx:746-747,1065-1093`, `app/app/components/ui/formatted-markdown.tsx:134-170` | Mở `ChatArtifactPanel` trên laptop `1280px` khiến cột giữa bị hẹp; bảng TTHC/số liệu dễ bị ngắt ký tự; người dùng mới không thấy nhanh các tác vụ so sánh/tra cứu/soạn thảo. |

---

## 3. Quyết Định Kiến Trúc & Phạm Vi Triển Khai

### Các phương án cân nhắc
1. **Phương án Chọn (Nâng cấp tăng cường 4 hạng mục U1–U4 trực tiếp trên kiến trúc 3 cột hiện hữu):** Giữ nguyên toàn bộ luồng SSE, `HELD` quarantine, `ChatArtifactPanel`, `WorkContextPanel` và 100% kiểm thử hiện có; bổ sung 4 cụm cải tiến độc lập, có kiểm thử TDD cả Backend (`unittest`) lẫn Frontend (`node:test`).
2. **Phương án Loại bỏ:** Thiết kế lại khung `WorkspaceShell` sang dạng thẻ bo góc `lg:p-8` giống `phuongchoquan.ivier.vn`. Loại bỏ vì chính dạng thẻ `lg:p-8` đó là nguyên nhân gây bóp nghẹt chiều rộng chat ở `1024px–1280px` trên bản live.

### Ràng buộc bất biến
- Bảo toàn 100% kiểm thử hiện có (`plan1-shell-and-org.test.ts`, `plan2-ai-workspace.test.ts`, `ai-3pane-parity.test.ts`, toàn bộ `backend/tests`).
- Giữ nguyên cả hai hằng số `EMPTY_STATE_DISCLAIMER` và `COMPOSER_DISCLAIMER` trong `app/app/routes/ai-hoi-dap.tsx`, nhưng hiển thị có điều kiện (`EMPTY_STATE_DISCLAIMER` ở màn hình chào, `COMPOSER_DISCLAIMER` khi đã có tin nhắn) để hết trùng lặp thị giác.
- `file_blob` tuyệt đối **không** được trả về trong các JSON response liệt kê tệp; endpoint tải tệp bắt buộc kiểm tra chặt chủ sở hữu (`actor.email`) và cơ quan (`actor.agency_id`), đồng thời trả `404` nếu truy cập chéo.
- Không dùng `transition-all`, không dùng `...` ASCII trong chuỗi UI (dùng `…`), mọi nút chỉ có icon có `aria-label`, và mọi `<input>`/`<textarea>` đều có `id` và `name`.
