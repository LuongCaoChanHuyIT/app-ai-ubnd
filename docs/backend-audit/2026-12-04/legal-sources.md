# Đối chiếu nguồn pháp lý

Kiểm tra ngày 04/12/2026, phục vụ phát hiện dữ liệu pháp lý sai trong phần mềm. Đây là đối chiếu các căn cứ nền đang được engine dùng, không phải chứng nhận đã thẩm định mọi quy tắc pháp luật của hệ thống.

| Nguồn chính thức | Dữ kiện kiểm chứng | Kết quả so với repo |
| --- | --- | --- |
| [CSDL quốc gia: Luật 65/2025/QH15](https://vbpl.moj.gov.vn/boyte/Pages/vbpq-vanbanlienquan.aspx?ItemID=175363&Keyword=&dvid=325) | Ghi hết hiệu lực toàn bộ từ 16/06/2025 | Engine vẫn tự chèn làm căn cứ hiện hành; ngày 19/6/2025 trong constant cũng không khớp dữ liệu luật này |
| [Cổng Chính phủ: Luật 72/2025/QH15](https://vanban.chinhphu.vn/?docid=214553&pageid=27160) | Ban hành và có hiệu lực 16/06/2025 | Repo chưa có registry căn cứ mới thay cho 65 trong nhánh được kiểm tra |
| [Toàn văn trên Cổng Chính phủ](https://xaydungchinhsach.chinhphu.vn/toan-van-luat-so-72-2025-qh15-to-chuc-chinh-quyen-dia-phuong-119250618161434371.htm) | Điều 51 quy định 65/2025/QH15 hết hiệu lực khi luật này có hiệu lực | Chứng minh trực tiếp căn cứ A12; không suy ra bằng việc luật có số mới lớn hơn |
| [CSDL quốc gia: Nghị định 30/2020/NĐ-CP](https://vbpl.moj.gov.vn/bonoivu/Pages/vbpq-toanvan.aspx?ItemID=141142&dvid=320) | Trang thuộc tính ghi còn hiệu lực; nghị định về công tác văn thư | Tiếp tục dùng làm nguồn đối chiếu thể thức hành chính; không đồng nghĩa mọi chi tiết engine đã đúng |
| [Quy định 399-QĐ/TW do EVN đăng tải](https://www.evn.com.vn/d/vi-VN/news/Quy-dinh-so-399-cua-Ban-Bi-thu-ve-the-loai-tham-quyen-ban-hanh-va-the-thuc-van-ban-cua-Dang-60-183-506755) và [bản PDF](https://www.evn.com.vn/userfile/User/giangtcdl/files/2026/2/QD399-20260204160211133.pdf) | Trang đăng tải của doanh nghiệp nhà nước nêu Quy định 399 ngày 09/01/2026 thay 66 và 223, hiệu lực từ ngày ký | Repo còn thông báo/ghi chú dùng 66-QĐ/TW. Cần rà lại quy tắc Đảng theo văn bản thay thế; chưa kết luận tất cả định dạng đang sai |

Cách tái hiện A12: tạo draft `doc_slug=quyet-dinh` bằng API thật trong fixture; đọc nội dung trả về thấy số luật 65 và ngày sai. Không yêu cầu mọi Công văn đều phải tự chèn cùng căn cứ. Khắc phục phải cập nhật seed/registry/prompts và dữ liệu tenant hiện hữu, giữ lịch sử bản cũ thay vì chỉ thay một chuỗi trong output.

Không sửa hàng loạt căn cứ hoặc thẩm quyền theo suy đoán từ một nguồn. Các văn bản chuyên ngành khác trong seed, quyết định địa phương và từng mẫu khiếu nại cần được chủ nghiệp vụ/pháp chế xác nhận theo phiên bản áp dụng.
