# Đặc Tả Rà Soát & Chuẩn Hóa Nghiệp Vụ Hành Chính Công Cấp Phường, Xã

**Ngày lập:** 2026-11-28  
**Trạng thái:** Chờ người dùng phê duyệt kế hoạch thực thi  
**Tham chiếu gốc:** `docs/superpowers/specs/2026-11-26-digital-ward-workspace-18-routes-design.md`

---

## 1. Mục Đích & Bối Cảnh Rà Soát (Intent & Why)

Sau khi toàn bộ 18 phân hệ Chính quyền số đã chạy ổn định trên Production, đợt rà soát chuyên sâu về **nghiệp vụ hành chính nhà nước, công tác văn thư – lưu trữ và công tác Đảng/Mặt trận tại cấp phường, xã** phát hiện **6 điểm đứt mạch nghiệp vụ thực tế** giữa các phân hệ cần được khép kín để cán bộ, văn thư và lãnh đạo sử dụng đúng quy chuẩn pháp luật hiện hành (*Nghị định 30/2020/NĐ-CP*, *Quy định 66-QĐ/TW về thể thức văn bản của Đảng*, *Luật Tổ chức chính quyền địa phương 65/2025/QH15*).

---

## 2. Sáu Phát Hiện Nghiệp Vụ Cốt Lõi (Domain Audit Findings)

1. **Xung đột thể thức – ký hiệu – chấm điểm giữa Văn bản Đảng (`Quy định 66-QĐ/TW`), Mặt trận (`UBMTTQ`) và Chính quyền (`Nghị định 30/2020/NĐ-CP`):**
   - `build_nd30_draft` đã sinh tiêu đề `ĐẢNG CỘNG SẢN VIỆT NAM` cho cơ quan `DU`, nhưng dòng ký hiệu vẫn xuất sai chuẩn hành chính `Số: .../UBND-VPĐU` (đúng chuẩn Đảng phải là `Số ...-CV/ĐU`, `Số ...-NQ/ĐU`, `Số ...-KH/ĐU`, `Số ...-BC/ĐU`; Mặt trận là `Số: .../MTTQ-BTT`).
   - Nghiêm trọng hơn, hàm chấm điểm `audit_nd30_draft` vẫn kiểm tra cứng Quốc hiệu `CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM`, ký hiệu `/UBND-...` và chữ ký `TM. ỦY BAN NHÂN DÂN / CHỦ TỊCH`, làm 100% văn bản hợp lệ của Đảng ủy và Ủy ban MTTQVN bị chấm trượt thể thức (`< 50/100`).
2. **Bố cục đặc thù của `Giấy mời`, `Biên bản`, `Giấy giới thiệu`, `Công điện` và quy tắc ghi ngày tháng chuẩn Nghị định 30:**
   - `Giấy mời`, `Biên bản`, `Giấy giới thiệu`, `Công điện` đang dùng chung khung `I. NỘI DUNG TRIỂN KHAI TRỌNG TÂM / II. TỔ CHỨC THỰC HIỆN` kèm hàng loạt dòng `Căn cứ Luật...` khô cứng như Kế hoạch. Chuẩn Phụ lục I & III Nghị định `30/2020/NĐ-CP` yêu cầu:
     - *Giấy mời:* `Trân trọng kính mời`, `1. Thành phần`, `2. Thời gian`, `3. Địa điểm`, `4. Nội dung`.
     - *Biên bản:* Thời gian – địa điểm bắt đầu, `I. Thành phần tham dự (Chủ trì, Thư ký)`, `II. Nội dung làm việc`, `III. Kết luận`, giờ kết thúc và **2 cột chữ ký `THƯ KÝ` – `NGƯỜI CHỦ TRÌ`** (không có `Nơi nhận: - Như trên`).
     - *Giấy giới thiệu:* Họ tên, chức vụ cán bộ được cử đi, cơ quan liên hệ, nội dung công tác và dòng bắt buộc **`Giấy này có giá trị đến hết ngày ...`**.
     - *Công điện:* Khối `ĐIỆN:` chỉ đạo khẩn cấp ứng phó sự cố/thiên tai tại địa bàn.
   - Ngày ban hành mặc định đang đóng cứng `"ngày 18 tháng 11 năm 2026"` thay vì lấy ngày thực tế định dạng chuẩn Phụ lục I Nghị định 30 (*thêm số `0` trước ngày `< 10` và tháng `01`, `02`; các tháng `3..9` không thêm số `0`*).
3. **Đứt mạch Chu trình Văn thư Khép kín (`Văn bản đến` ↔ `Công việc` ↔ `Dự thảo phúc đáp` ↔ `Sổ cấp số Văn bản đi`):**
   - Khi nhiệm vụ gắn `incoming_doc_id` chuyển sang `dang_xu_ly` hoặc được lãnh đạo duyệt `da_xong`, trạng thái `incoming_documents` vẫn đứng yên ở `da_phan_cong`; đồng thời thiếu thao tác `Thu hồi` (`thu_hoi`) / cập nhật trạng thái Văn bản đến.
   - Khi chuyển bản nháp sang Văn bản đi (`publish-outgoing`) và Văn thư cấp số tại `/van-ban/di/:docId`: thiếu gợi ý tự động **số phát hành kế tiếp theo Sổ văn thư năm của từng cơ quan**, chưa chặn trùng `issue_number` trong cùng `(agency_id, năm)`, chưa tự điền số chính thức thay thế `Số: .../` vào nội dung văn bản A4, và chưa tự động khép `da_xu_ly` cho Văn bản đến gốc.
4. **Sai lệch Phòng ban & Cơ quan khi Đề nghị Cập nhật / Thay thế Văn bản Kho RAG (`kb-review-queue.tsx` & `docs_and_files.py`):**
   - `kb-review-queue.tsx` gọi `normalizeDepartmentId` làm đề nghị của cán bộ Đảng ủy (`DU_VP`, `DU_XD`) hoặc `TTPVHCC` bị ép nhầm sang phòng `VP` của UBND.
   - Khi lãnh đạo phê duyệt đề nghị cập nhật có trường `replaces_doc_number` (văn bản mới thay thế văn bản cũ), hệ thống chưa gán đúng `agency_id` của phòng đề xuất và chưa tự động chuyển văn bản cũ sang `validity_status = 'het_hieu_luc'` (`superseded_by`) để thu hồi khỏi RAG.
5. **Phản ánh dân sinh hiện trường (`/admin/phan-anh`) chưa liên thông Giao việc có hạn SLA:**
   - Điểm nóng phản ánh khu phố (`PA-2026-xx`) chưa có bước **Giao cán bộ chuyên môn xử lý hiện trường** (`POST /api/dieu-hanh/phan-anh/{fb_id}/assign` tạo nhiệm vụ kèm mã `PA-2026-xx` + hạn xử lý + thông báo, và tự động khép phản ánh `da_xu_ly` khi nhiệm vụ được duyệt `da_xong`).
6. **Lỗi đọc nhị phân khi đính kèm `.docx`/`.pdf`/`.xlsx` vào AI Copilot Soạn thảo & truyền thiếu số hiệu văn bản khi `Giao việc` từ `/ai/hoi-dap`:**
   - `vb-soan-thao-editor.tsx` dùng `FileReader.readAsText` khiến tệp `.docx`/`.pdf`/`.xlsx` biến thành chuỗi nhị phân hỏng thay vì trích xuất qua `parse_document_full`.
   - Nút `Giao việc` tại `/ai/hoi-dap` chưa đi thẳng tới `/van-ban/cong-viec` kèm trường `ref_doc_number` điền sẵn.

---

## 3. Phương Án Kỹ Thuật (Approaches)

1. **Phương án A — Đề xuất chọn:** *Khép kín trực tiếp trên Schema SQLite bổ sung không phá vỡ (`incoming_doc_id` trên `outgoing_documents`, `task_id` trên `citizen_feedbacks`, `replaces_doc_number` + `agency_id` trên `doc_update_requests`) và chuẩn hóa động cơ thể thức đa cơ quan trong `nd30_engine.py` qua 4 Task TDD độc lập.*
   - **Ưu điểm:** Không phá vỡ bất kỳ API hay dữ liệu hiện hữu nào trên Render/Vercel, giải quyết triệt để cả 6 đứt gãy nghiệp vụ bằng kiểm thử tự động từ Backend tới UI.
2. **Phương án B — Loại bỏ:** *Tách riêng một engine mới cho văn bản Đảng và một bảng sổ cấp số riêng.* Gây trùng lặp logic kiểm định văn bản và phức tạp hóa truy vấn Sổ văn bản đi.
