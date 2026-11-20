# Thiết kế Nâng cấp v1.3: Tích hợp Thế hệ Mô hình Google Gemini 4 (Interactions API v1) Toàn Diện Cho M01, M02, M03, M05 & Cổng Đấu Nối M07

**Ngày lập:** 2026-11-20  
**Trạng thái:** Sẵn sàng triển khai  
**Phạm vi:** Backend FastAPI (`backend/services/llm_gateway.py`, `ai_engine.py`, `nd30_engine.py`, `ops_and_admin.py`) + Frontend React Router v7 (`m07-admin.tsx`, `m01`–`m05`)

---

## 1. Mục tiêu & Nguyên tắc Bảo mật Tài khoản Google

### 1.1. Nguyên tắc sử dụng tài khoản Google / Gemini Ultra an toàn & đúng chuẩn kỹ thuật
- **Tuyệt đối không lưu hoặc đăng nhập tự động bằng mật khẩu Gmail cá nhân trên máy chủ Backend:** Gói **Gemini Ultra** trên giao diện web (`gemini.google.com`) dành cho người dùng tương tác trực tiếp trên trình duyệt; Google không cấp phép (và chặn bằng 2FA/Passkey/OAuth) việc máy chủ ứng dụng dùng mật khẩu Gmail thô để gọi mô hình. Mật khẩu Gmail tuyệt đối không được ghi vào mã nguồn, CSDL hay biến môi trường.
- **Cách kết nối chính thống từ chính tài khoản Google của người dùng:** Dùng tài khoản Google đó đăng nhập **Google AI Studio (`https://aistudio.google.com/apikey`)** để tạo khóa **`GEMINI_API_KEY` (`AIza...`)** chính thức rồi nạp vào **Mô-đun 07 → Cổng API đấu nối** (hoặc biến môi trường `GEMINI_API_KEY` trên Render). Hệ thống sẽ gọi trực tiếp dòng mô hình **Gemini 4** mới nhất thông qua SDK chuẩn `google-genai >= 3.2.0` (`Interactions API v1`).

### 1.2. Mục tiêu nâng cấp chất lượng AI nghiệp vụ
Thay thế cơ chế gọi `gpt-4o-mini` sơ khai (vốn trước đây chỉ gắn ở `M01` với ngữ cảnh bị cắt 400 ký tự) bằng **Cổng LLM Đa Tầng ưu tiên Google Gemini 4 (`llm_gateway.py`)** phủ khắp **4 mô-đun nghiệp vụ cốt lõi (`M01`, `M02`, `M03`, `M05`)** và bảng điều khiển kiểm tra kết nối trực tiếp tại **`M07`**:

1. **Dòng mô hình Gemini 4 chuẩn hiện hành (`gemini-api-dev`):**
   - `gemini-4-carbon`: Mô hình suy luận biên (Frontier Reasoning, 1M tokens) mạnh nhất cho thẩm định pháp lý chuyên sâu, đối chiếu hồ sơ phức tạp và dự thảo văn bản lớn.
   - `gemini-4-argon`: Mô hình suy luận hiệu suất cao (1M tokens) cân bằng tốc độ và chiều sâu phân tích.
   - `gemini-4-hydrogen`: Mô hình mặc định đa năng tốc độ cao (1M tokens), tương thích rộng với mọi hạn mức khóa Google AI Studio.
   - `gemini-3.5-flash-lite`: Mô hình phản hồi siêu tốc, tiết kiệm hạn mức.
   - *(Không sử dụng các mô hình cũ đã ngừng hỗ trợ `gemini-2.5-*`, `gemini-2.0-*`, `gemini-1.5-*` hoặc SDK cũ `google-generativeai`).*
2. **Tự động chuyển tầng thông minh (`Model Cascade Fallback`):** Nếu tài khoản API Key gặp giới hạn tầng/quota (`429` / `403` / `404`) ở `gemini-4-carbon`, hệ thống tự động hạ bậc mượt sang `gemini-4-argon` → `gemini-4-hydrogen` → `gemini-3.5-flash-lite` trước khi lùi về bộ máy quy tắc nội bộ, đảm bảo không bao giờ đứt gãy nghiệp vụ.
3. **Bảo mật Zero-Retention (`store=False`):** Mọi lời gọi `client.interactions.create(...)` đều đặt `store=False` để dữ liệu hồ sơ công dân và dự thảo nội bộ UBND xã/phường không bị lưu giữ 55 ngày trên máy chủ bên ngoài.

---

## 2. Thiết kế Kiến trúc Chi tiết

### 2.1. Tầng Gateway LLM (`backend/services/llm_gateway.py`)
- Bổ sung `google-genai>=3.2.0` vào `backend/requirements.txt`.
- Hàm cấu hình `resolve_active_llm_config(db_path)` ưu tiên:
  1. Bản ghi `api_connectors` đang bật (`active = 1`) có `api_key` hợp lệ trong CSDL của đơn vị (cho phép đổi khóa và đổi mô hình tức thời trên giao diện `M07`).
  2. Biến môi trường `GEMINI_API_KEY` (hoặc `GOOGLE_API_KEY`) với `GEMINI_MODEL` (mặc định `gemini-4-hydrogen`).
  3. Biến môi trường `LLM_API_KEY` + `LLM_BASE_URL` (nhánh `openai-compatible` dự phòng).
- Các hàm giao tiếp thống nhất:
  - `generate_llm_text(system_instruction, user_input, *, history_steps=None, temperature=0.2, db_path=None) -> LlmGenerationResult`
  - `generate_llm_structured(system_instruction, user_input, schema_model, *, temperature=0.25, db_path=None) -> tuple[BaseModel | None, str | None]` — sử dụng `response_format={"type": "text", "mime_type": "application/json", "schema": schema_model.model_json_schema()}` chuẩn Interactions API `v1` và kiểm tra nghiêm ngặt bằng `schema_model.model_validate_json(...)`.
  - `probe_llm_connector(...) -> dict[str, Any]` — kiểm tra kết nối thật (`store=False`), đo độ trễ `latency_ms`, trả tên mô hình thực tế đã phản hồi và che tuyệt đối khóa bí mật trong mọi thông báo lỗi.

### 2.2. Nâng cấp Chất lượng AI trên 4 Mô-đun Nghiệp vụ (`backend/services/ai_engine.py` & `nd30_engine.py`)
- **Mô-đun 01 (`run_assistant_turn`):**
  - Truyền lịch sử hội thoại nhiều lượt gần nhất của phiên (`messages`), nội dung văn bản trích xuất của các tệp trong phiên (tới `12.000` ký tự/tệp thay vì `400` ký tự), toàn văn điều khoản các văn bản pháp quy tìm được trong `M04`, quy tắc phân định thẩm quyền tập thể UBND vs Chủ tịch UBND (`65/2025/QH15`), và `instruction` riêng của phòng.
  - Giữ chốt chặn chống bịa đặt pháp lý: khi ở chế độ `nghiep_vu` mà truy vấn hoàn toàn ngoài lề (`matched_docs == []` và `session_files == []`), trả cảnh báo không có căn cứ trong kho nội bộ thay vì để LLM trả lời lan man ngoài công vụ.
  - Đính kèm trường `model_used` trên tin nhắn phản hồi để giao diện hiển thị nhãn xác thực mô hình (VD: `Gemini 4 Hydrogen` / `Gemini 4 Carbon`).
- **Mô-đun 02 (`analyze_extended_options`):**
  - Gọi `generate_llm_structured` với schema `M02StructuredResponse` (bắt buộc đúng 3 phương án `Phương án A/B/C`, mỗi phương án có `title`, `summary` kèm lộ trình thực hiện & phối hợp MTTQ/đoàn thể, danh sách `pros` >= 2 ý, `cons` >= 1 ý, `feasibility`). Nếu không có khóa hoặc lỗi mạng/JSON, lùi an toàn về bộ phương án chuẩn nội bộ.
- **Mô-đun 03 (`generate_administrative_draft` & `audit_administrative_draft`):**
  - **Kết hợp Lai (Hybrid NĐ30 + Gemini 4):** Giữ nguyên khung Quốc hiệu, Tiêu ngữ, Tên cơ quan ban hành 2 cột, Số/Ký hiệu Phụ lục I, Địa danh - ngày tháng, `Nơi nhận` và khối chữ ký thẩm quyền (`TM. ỦY BAN NHÂN DÂN` / `CHỦ TỊCH`) từ `build_nd30_draft`, đồng thời dùng Gemini 4 biên soạn phần **Căn cứ pháp lý + Nội dung điều khoản/mục lớn** sắc bén, mạch lạc, đúng văn phong hành chính Việt Nam (tự động lọc bỏ tiêu ngữ/chữ ký trùng nếu LLM sinh dư để luôn đạt 5/5 tiêu chí kiểm tra NĐ30).
  - Trong `audit_administrative_draft`, giữ nguyên bảng chấm điểm 5 tiêu chí định lượng NĐ30 và bổ sung nhận xét biên tập chuyên sâu từ Gemini 4 vào `summary`.
- **Mô-đun 05 (`process_session_files`):**
  - Chạy bộ trích xuất trường định lượng & phát hiện mâu thuẫn (`extract_structured_fields` — CCCD, ngày tháng, diện tích, số tiền) trước để giữ nguyên danh sách `highlights` cảnh báo chính xác, sau đó đưa toàn bộ nội dung hồ sơ phiên (`tới 40.000 ký tự`) + các điểm chênh lệch sang Gemini 4 để tổng hợp báo cáo `result_markdown` chuyên sâu theo đúng tác vụ (`tom_tat`, `trich_xuat`, `doi_chieu`, `tong_hop`).

### 2.3. Nâng cấp Quản trị Cổng API tại Mô-đun 07 (`ops_and_admin.py` & `m07-admin.tsx`)
- Khởi tạo mặc định `api_connectors` trong `init_db()` sử dụng nhà cung cấp `google-gemini` với mô hình `gemini-4-hydrogen` (và tự nâng cấp bản ghi mặc định cũ `gpt-4o-mini` nếu chưa cấu hình khóa riêng).
- Thêm endpoint `POST /api/m07/api-connectors/{connector_id}/test` (chỉ dành cho `owner`) cho phép kiểm tra khóa mới nhập ngay trước hoặc sau khi lưu.
- Trên giao diện `m07-admin.tsx` (Tab **Cổng API đấu nối**):
  - Chọn nhà cung cấp (`Google Gemini — Interactions API v1` hoặc `OpenAI-Compatible`).
  - Chọn nhanh 4 mô hình chuẩn (`gemini-4-carbon`, `gemini-4-argon`, `gemini-4-hydrogen`, `gemini-3.5-flash-lite`), nút mở nhanh `https://aistudio.google.com/apikey` để lấy khóa từ tài khoản Google cá nhân, và nút **Kiểm tra kết nối AI** hiển thị độ trễ thực tế cùng câu trả lời thử nghiệm.
