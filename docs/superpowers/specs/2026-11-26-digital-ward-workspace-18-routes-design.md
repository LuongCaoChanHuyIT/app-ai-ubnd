# Đặc Tả Thiết Kế Kiến Trúc Tổng Thể: Nền Tảng Chính Quyền Số Cấp Phường, Xã (18 Phân Hệ Chuẩn `phuongchoquan.ivier.vn`)

**Ngày lập:** 2026-11-26  
**Trạng thái:** Chờ người dùng phê duyệt (Đã hoàn tất Builder Check)  
**Stack nền tảng:** React 19.3 · React Router v8.5 SSR · Tailwind CSS v4 · `shadcn/ui` · Recharts · FastAPI (Python) · SQLite (Multi-tenant)

---

## 1. Mục Đích & Lý Do Thực Hiện (Intent & Why)

Dự án `UBND-AI-Support` chuyển đổi toàn diện từ nguyên mẫu 7 mô-đun thanh bên tối màu sang **Nền tảng Chính quyền số / Không gian làm việc số Cấp Phường, Xã (Digital Government Workspace)** theo đúng mô hình sản phẩm thực tế tại `phuongchoquan.ivier.vn`.

**Lý do cốt lõi:**
1. **Đặt AI làm trung tâm điều phối công việc hằng ngày của cán bộ:** Màn hình trang chủ mặc định `/ai/hoi-dap` kết hợp hỏi đáp công vụ đa năng, kiểm toán tệp Excel/Word/PDF minh bạch từng bước lệnh, và 4 thẻ công việc thời gian thực nối thẳng với luồng xử lý văn bản – nhiệm vụ.
2. **Tách bạch hỏi đáp đa năng và nghiên cứu hồ sơ đóng khung:** Bổ sung **Sổ tay AI** (`/ai/so-tay`) theo mô hình NotebookLM công vụ (chỉ trả lời dựa trên tài liệu nguồn trong sổ tay, không suy diễn ngoài phạm vi) và **Rà soát dữ liệu** (`/admin/ai/kho-du-lieu-noi-bo/cho-duyet`) để kiểm soát chất lượng và hiệu lực văn bản đầu vào.
3. **Liên thông trọn vẹn chu trình hành chính cơ sở:** Kết nối liền mạch *Tiếp nhận văn bản đến bằng AI* (`/van-ban/den/tao`) → *Giao & xử lý công việc* (`/van-ban/cong-viec`) → *Soạn thảo dự thảo chuẩn Nghị định 30/2020/NĐ-CP có AI Copilot* (`/van-ban/soan-thao`) → *Phát hành văn bản đi* (`/van-ban/di`) → *Theo dõi chỉ tiêu KT-XH, Trung tâm chỉ huy & Tải công việc cán bộ* (`/dashboard/kinh-te-xa-hoi`, `/dieu-hanh`, `/dieu-hanh/can-bo`).
4. **Cân bằng năng suất và bảo mật công vụ (Lưu trữ Hybrid):** Lưu lịch sử nhiều cuộc trò chuyện vào SQLite theo từng tài khoản/đơn vị để cán bộ tra cứu lại, đồng thời cung cấp công tắc **"Phiên nhạy cảm (Chỉ lưu RAM)"** và nút **"Xóa sạch vĩnh viễn"** cho hồ sơ mật/nhạy cảm.

---

## 2. Mục Tiêu, Ngoài Phạm Vi & Điều Cấm Kỵ (Goals, Non-Goals & Anti-Goals)

### 2.1. Mục tiêu (Goals)
- Thay thế toàn bộ cây điều hướng sang **4 nhóm · 18 mục chức năng chuẩn** (17 mục hiển thị chung + mục thứ 18 `Tích hợp & Hệ thống` dành cho Quản trị hệ thống) cùng đầy đủ các trang chi tiết và popovers Header (`/van-ban/thong-bao`, `/trang-ca-nhan`, `/cai-dat`, chế độ *Trang chủ dạng ô*).
- Áp dụng ngôn ngữ thiết kế **Chính quyền số nền sáng `#004B8F`** (`Be Vietnam Pro` `15px`, `JetBrains Mono`, `Noto Serif` / `Times New Roman` cho trang giấy A4 Nghị định 30).
- Nâng cấp parser tài liệu đọc thực tế `.xlsx` nhiều sheet (nhận diện sheet ẩn, đếm dòng chính xác, cảnh báo cộng trùng dòng tháng và dòng lũy kế), `.csv`, `.docx`, `.pdf`, `.txt`, `.md`, `.json`.
- Đảm bảo **100% các phân hệ có CSDL SQLite, dữ liệu mẫu thực tế cấp phường/xã Việt Nam và API nghiệp vụ thật** (tuyệt đối không để trang tĩnh rỗng hay mock cứng trên UI), hoạt động đầy đủ cả khi có khóa Gemini/OpenAI API lẫn khi chạy chế độ nội bộ (Deterministic Administrative Engine).
- Giữ nguyên khả năng xuất sạch sang 2 kho độc lập `ubnd-ai-frontend` và `ubnd-ai-backend` qua `deploy/scripts/split-and-push-repos.sh`.

### 2.2. Ngoài phạm vi (Non-Goals)
- Không tích hợp cổng ký số phần cứng USB Token PKI của Ban Cơ yếu Chính phủ hay trục liên thông văn bản quốc gia VDXP thật (hệ thống quản lý trạng thái `Chờ ký` / `Hoàn thành` và xuất tệp `.docx` / bản in PDF chuẩn thể thức để cán bộ đưa vào quy trình ký số hiện hành).
- Không chạy máy chủ gửi SMS/Email OTP bên thứ ba bắt buộc: xác thực 2 lớp (`2FA`) và kết nối bot `Telegram/Zalo` hỗ trợ cấu hình webhook/SMTP thật qua biến môi trường hoặc chạy chế độ mã kiểm thử nội bộ khi triển khai offline/free-tier.
- Không chuyển đổi SQLite sang PostgreSQL ngoài để bảo toàn kiến trúc đa đơn vị (mỗi phường/xã một tệp `.db` cô lập) và triển khai gọn nhẹ trên VPS / Render.

### 2.3. Điều cấm kỵ (Anti-Goals)
- **Không bịa số liệu (Zero Hallucination trên bảng biểu):** Khi hỏi đếm/đối chiếu trên tệp Excel/CSV/báo cáo, AI bắt buộc chạy bước kiểm tra dữ liệu bằng Python trên Backend và trích xuất con số thật vào bước suy luận trước khi tổng hợp câu trả lời.
- **Không tạo màn hình "Coming Soon" / bảng rỗng chết:** Mọi mục trên Sidebar đều phải thực hiện được luồng xem, lọc, tạo/cập nhật đúng vai trò RBAC.
- **Không vi phạm chuẩn hiệu năng & trợ năng đã khóa:** Không dùng `transition: all`, không dùng `autoFocus`, không bỏ `aria-label` trên nút icon, không dùng ba chấm ASCII `...` trong nhãn UI, không nhúng bản đồ tile bên thứ ba dễ bị chặn mạng hoặc gây lỗi SSR (dùng bản đồ SVG/Canvas địa bàn tương tác nội tại cho `/dieu-hanh`).

---

## 3. Các Ràng Buộc Kỹ Thuật & Pháp Lý Toàn Cục (Constraints)

1. **Cảnh báo pháp lý kép bắt buộc trên giao diện AI:**
   - Dưới lưới thẻ gợi ý màn hình chào: *"Trợ lý AI dùng cho mục đích tham khảo. Vui lòng kiểm tra với văn bản gốc trước khi sử dụng."*
   - Cố định dưới chân hộp nhập câu hỏi trong mọi hội thoại: *"Trợ lý AI có thể mắc lỗi. Vui lòng kiểm tra thông tin quan trọng trước khi sử dụng."*
2. **Đơn tiến trình Uvicorn (`--workers 1`):** Giữ nhất quán giữa `EphemeralSessionStore` trong RAM (cho *Phiên nhạy cảm*) và khóa ghi SQLite WAL (`PRAGMA journal_mode=WAL; PRAGMA foreign_keys=ON;`).
3. **Giới hạn tệp an toàn bộ nhớ:** Hỗ trợ tối đa `25 MB/tệp` mặc định (cấu hình qua `UBND_MAX_UPLOAD_MB` lên tới `50 MB` khi hạ tầng đủ RAM), tối đa `20 tệp/hội thoại` tại `/ai/hoi-dap` và `50 nguồn/sổ tay` tại `/ai/so-tay`; giới hạn giải nén XML chống zip-bomb ở mức `50 MB`.
4. **Tương thích ngược Token & Chuyển hướng URL cũ (Quyết định kỹ thuật của Builder):**
   - Các đường dẫn cũ của bản 7 mô-đun (`/kien-thuc-mo-rong`, `/soan-thao-kiem-tra`, `/nguon-van-ban`, `/xu-ly-tai-lieu`, `/dieu-hanh-cong-viec`, `/quan-tri-he-thong`) được giữ loader `redirect(302)` sang route mới tương ứng để không làm hỏng bookmark cũ.
   - Các tài khoản cũ có `role = 'owner'` tự động ánh xạ quyền tương đương `super_admin` (`Quản trị hệ thống`), `role = 'officer'` ánh xạ tương đương `specialist` (`Chuyên viên`) để không làm gãy phiên đăng nhập hiện có.
5. **Tách biệt kho Frontend & Backend:** Mọi thay đổi phát triển tại `app/` và `backend/`, tuân thủ `resolveClientApiBase()` / `resolveServerApiBase()` và đồng bộ sang `ubnd-ai-frontend/` & `ubnd-ai-backend/`.

---

## 4. Các Phương Án Đã Cân Nhắc & Lựa Chọn (Approaches)

1. **Phương án 2 — Đã chọn (do người dùng quyết định):** *Thay thế toàn bộ cây route sang mô hình 18 mục chuẩn Phường Chợ Quán + Lưu trữ Hybrid, triển khai qua 1 Đặc tả Tổng thể và chia thành 4 Implementation Plans tuần tự.*
   - **Ưu điểm:** Đồng nhất 100% trải nghiệm, tên gọi nghiệp vụ và luồng liên thông văn bản – công việc – điều hành – AI như nền tảng thực tế tại UBND phường; phân tách rõ từng chặng triển khai có kiểm thử độc lập.
   - **Đánh đổi:** Cần di trú hệ thống route, cập nhật bộ kiểm thử giao diện cũ sang cây route mới và xây dựng đầy đủ schema nghiệp vụ cho các phân hệ Văn bản & Điều hành.
2. **Phương án 1 — Đã loại:** *Giữ nguyên 7 mô-đun cũ và chỉ thêm Sổ tay AI cùng alias `/ai/*`.* Không đáp ứng mong muốn chuyển đổi trọn vẹn sang mô hình Không gian làm việc số cấp phường của người dùng.
3. **Phương án 3 — Đã loại:** *Gom toàn bộ vào 1 file Implementation Plan nguyên khối duy nhất.* Rủi ro xung đột cao khi thực thi hàng chục bảng DB và gần 25 màn hình trong một lượt không có cổng nghiệm thu trung gian.

---

## 5. Kiến Trúc Chi Tiết Theo Quyết Định Đã Chốt

### 5.1. Hệ Thống Design Tokens & Khung Ứng Dụng (`app/app/app.css` & `WorkspaceShell`)

- **Bảng màu Chính quyền số nền sáng:**
  - Primary Hành chính: `--color-primary-600: #004B8F`, hover `#003C73`, active `#002D57`, dark `#001E3A`, light tint `#EBF4FC` / `#CFE3F7` (độ tương phản với `#FFFFFF` đạt `8.59:1` chuẩn WCAG AAA).
  - Điểm nhấn nghi thức & AI: Đỏ quốc kỳ `#DA251D`, Vàng sao `#FFCD00`, Đồng sơn mài `#B45309` (viền trang văn bản NĐ30), Tím AI `#6D28D9` / nền `#F5F3FF`.
  - Bề mặt (Surfaces): Canvas chính `#F9FAFB`, Sidebar/Header/Card `#FFFFFF`, Cột phụ lịch sử/nguồn `#F3F4F6`, Giấy soạn thảo NĐ30 `#FCFBF7`, Viền `#E5E7EB`.
  - Chữ & Trạng thái: Chữ chính `#111827`, phụ `#4B5563`, mờ `#6B7280`; Trạng thái Đạt/Hoàn thành `#15803D`, Cảnh báo/Sắp hạn `#A16207`, Quá hạn/Lỗi `#B91C1C`.
- **Kiểu chữ (Typography):**
  - `--font-sans`: `"Be Vietnam Pro"` (bật `font-feature-settings: "cv02", "cv03", "cv04", "cv11"`), nội dung hội thoại & ô nhập câu hỏi cỡ **`15px`** (`line-height: 1.7`).
  - `--font-mono`: `"JetBrains Mono"` cho khối lệnh kiểm chứng tệp và mã định danh.
  - `--font-serif`: `"Noto Serif", "Times New Roman", serif` cho trang soạn thảo văn bản Nghị định 30.
- **Khung App Shell (`WorkspaceShell`):**
  - Skip-link đầu trang `Bỏ qua đến nội dung chính` (`#main-workspace`).
  - **Sidebar trái (`<aside>`):** Sticky `h-dvh`, nền `#FFFFFF`, viền phải `#E5E7EB`, rộng `256px` (`16rem`), có nút **`Thu gọn sidebar`** ở đáy thu về `64px` (`4rem` chỉ hiện icon + tooltip, lưu trạng thái vào `localStorage`); dưới `1024px` chuyển sang `<Sheet>` mobile.
  - **Header trên (`<header>`):** Sticky `h-16` (`64px`), nền `#FFFFFF`, gồm: nút menu mobile, định danh **`Nền tảng Chính quyền số [Tên đơn vị]`** (trỏ về `/ai/hoi-dap`), bộ chuyển nhanh đơn vị/phòng khi là Quản trị viên, huy hiệu **`[Chức vụ] · [Cơ quan]`**, nút chuông **`Thông báo`** (Popover kèm badge số chưa đọc + link `/van-ban/thong-bao`), và menu **`Tài khoản: [Họ tên]`** (*Trang cá nhân*, *Cài đặt*, công tắc *Dùng giao diện trang chủ dạng ô*, *Đăng xuất*).
  - **Chế độ vùng `<main id="main-workspace">`:**
    - *Full-Viewport Workspace (`h-[calc(100dvh-4rem)] overflow-hidden`)* cho `/ai/hoi-dap`, `/ai/so-tay/:notebookId`, `/van-ban/soan-thao/:docSlug`.
    - *Scrollable Operational Canvas (`min-h-[calc(100dvh-4rem)] p-4 sm:p-6`)* cho các trang bảng biểu, biểu đồ và quản trị.

### 5.2. Cây Điều Hướng 18 Mục & Bản Đồ Route (`app/app/routes.ts`)

| Nhóm Sidebar | STT | Tên mục hiển thị | Đường dẫn chính & Sub-routes | Quyền truy cập tối thiểu |
| :--- | :-: | :--- | :--- | :--- |
| *(Index)* | — | Trang chủ điều phối | `/` → `302` tới `/ai/hoi-dap` (hoặc hiển thị *App Launcher Grid* nếu bật cài đặt dạng ô) | Đã đăng nhập |
| **AI TRỢ LÝ** | 1 | **Trợ lý công vụ** | `/ai/hoi-dap` (`?id=<convId>`) | Mọi cán bộ |
| **AI TRỢ LÝ** | 2 | **Sổ tay AI** | `/ai/so-tay`, `/ai/so-tay/:notebookId` | Mọi cán bộ |
| **AI TRỢ LÝ** | 3 | **Soạn thảo văn bản** | `/van-ban/soan-thao`, `/van-ban/soan-thao/:docSlug` | Mọi cán bộ |
| **AI TRỢ LÝ** | 4 | **Trung tâm dữ liệu** | `/admin/ai/kho-du-lieu-noi-bo` (`?folder=<id>&tab=tai-lieu\|kho-bang`) | Xem: mọi cán bộ; Ghi: `can_manage_docs` / Trưởng phòng trở lên |
| **AI TRỢ LÝ** | 5 | **Rà soát dữ liệu** | `/admin/ai/kho-du-lieu-noi-bo/cho-duyet` (`?tab=cho-duyet\|hieu-luc\|da-xu-ly`) | Xem/Gửi đề nghị: mọi cán bộ; Duyệt: `can_approve_doc_requests` / Lãnh đạo / Admin |
| **ĐIỀU HÀNH** | 6 | **Chỉ tiêu kinh tế – xã hội** | `/dashboard/kinh-te-xa-hoi` | Mọi cán bộ (Cập nhật số liệu: Lãnh đạo / Trưởng phòng / Admin) |
| **ĐIỀU HÀNH** | 7 | **Trung tâm điều hành** | `/dieu-hanh`, `/admin/phan-anh`, `/admin/lich-hop` | Mọi cán bộ |
| **ĐIỀU HÀNH** | 8 | **Theo dõi cán bộ** | `/dieu-hanh/can-bo` | Mọi cán bộ (Phạm vi phòng hoặc toàn đơn vị theo vai trò) |
| **VĂN BẢN** | 9 | **Công việc của tôi** | `/van-ban/cong-viec` | Mọi cán bộ |
| **VĂN BẢN** | 10 | **Văn bản đến** | `/van-ban/den`, `/van-ban/den/:docId` | Mọi cán bộ |
| **VĂN BẢN** | 11 | **Văn bản đi** | `/van-ban/di`, `/van-ban/di/:docId` | Mọi cán bộ |
| **VĂN BẢN** | 12 | **Tạo văn bản đến** | `/van-ban/den/tao` | Văn thư (`clerk`), Trưởng phòng, Lãnh đạo, Admin |
| **TÀI KHOẢN & PHÂN QUYỀN** | 13 | **Tài khoản** | `/admin/can-bo` | Xem danh bạ nội bộ: mọi cán bộ; Tạo/Sửa/Khóa: `ward_admin` / `super_admin` |
| **TÀI KHOẢN & PHÂN QUYỀN** | 14 | **Quản lý địa phương** | `/admin/to-chuc` (kèm chức năng Nhân bản đơn vị mới) | `ward_admin` / `super_admin` |
| **TÀI KHOẢN & PHÂN QUYỀN** | 15 | **Quản lý cơ quan** | `/admin/co-quan` | `ward_admin` / `super_admin` |
| **TÀI KHOẢN & PHÂN QUYỀN** | 16 | **Quản lý phòng ban** | `/admin/phong-ban` (kèm tab/modal *Lãnh đạo phụ trách* & *Instruction AI của phòng*) | `dept_head` (sửa instruction phòng mình), `ward_admin` / `super_admin` |
| **TÀI KHOẢN & PHÂN QUYỀN** | 17 | **Quản lý lĩnh vực** | `/admin/linh-vuc` | `ward_admin` / `super_admin` |
| **TÀI KHOẢN & PHÂN QUYỀN** | 18 | **Tích hợp & Hệ thống** | `/admin/tich-hop` (Cổng LLM API Gemini/OpenAI, Bot Telegram/Zalo, Nhật ký hệ thống) | Chỉ hiển thị & truy cập với `super_admin` / `ward_admin` |
| *(Header & Hệ thống)* | — | Thông báo & Cá nhân | `/van-ban/thong-bao`, `/trang-ca-nhan`, `/cai-dat`, `/dang-nhap`, `/hello-check`, `/api/*` | Theo phiên xác thực |

### 5.3. Kiến Trúc Cơ Sở Dữ Liệu SQLite & Bộ Nhớ Hybrid (`backend/db.py`)

Toàn bộ bảng mới được khởi tạo tự động, an toàn (`CREATE TABLE IF NOT EXISTS` + migration cột thiếu không phá dữ liệu cũ) trên cả DB gốc và mọi DB đơn vị nhân bản (`cloned_tenants`):

1. **Tổ chức & Phân quyền (`TÀI KHOẢN & PHÂN QUYỀN`):**
   - `ward_profile`: thông tin địa phương hiện tại (`code`, `name`, `unit_type` [`Phường`|`Xã`|`Đặc khu`], `province_name`, `address`, `status`).
   - `agencies`: các cơ quan trong địa phương (`id`, `code` [`UBND`, `DU`, `UBMTTQ`], `short_name`, `name`, `is_default`, `status`).
   - `departments` *(mở rộng)*: bổ sung `agency_id`, `short_code`, `leader_user_id`, `status`.
   - `admin_fields`: 15 lĩnh vực hành chính chuẩn (`code` [`ANTT`, `CCHC`, `CNTT`, `DD`, `DT`, `GD`, `GT`, `HC`, `KT`, `LDTBXH`, `MT`, `TP`, `VHXH`, `YT`, `KHAC`], `name`, `department_id`, `description`, `status`).
   - `users_rbac` *(mở rộng tương thích ngược)*: bổ sung `staff_code`, `agency_id`, `phone`, `rbac_role` (`super_admin`, `ward_admin`, `agency_leader`, `dept_head`, `clerk`, `specialist`), `two_fa_enabled`, `telegram_chat_id`, `home_launcher_mode`, `last_login_at`.

2. **Hội thoại AI Hybrid, Tệp Đính Kèm & Phản Hồi (`/ai/hoi-dap`):**
   - `conversations`: `id`, `public_id`, `actor_email`, `department_id`, `title`, `mode`, `created_at`, `updated_at`.
   - `conversation_files`: `id` (sinh mã `tệp#<id>`), `conversation_id`, `filename`, `mime_type`, `size_bytes`, `extracted_text`, `doc_profile_json` (*Loại tài liệu, Số ký hiệu, Cơ quan, Ngày, Trích yếu, Thực thể*), `toc_segments_json` (*danh sách phân đoạn/sheet + độ dài ký tự*), `warnings_json` (*sheet ẩn, dòng lũy kế*), `created_at`.
   - `conversation_messages`: `id`, `conversation_id`, `role`, `content`, `mode`, `model_used`, `citations_json`, `tool_steps_json` (*danh sách bước thực thi `{title, command, output, exit_code, duration_ms}`*), `attachment_ids_json`, `created_at`.
   - `message_feedback`: `id`, `message_id`, `actor_email`, `rating` (`helpful`|`unhelpful`), `comment`, `created_at`.
   - **Cơ chế *Phiên nhạy cảm*:** Khi công tắc *Phiên nhạy cảm* bật, hội thoại dùng `session_id` tiền tố `ephem_` chỉ lưu trong `EphemeralSessionStore` (RAM) — không ghi bất kỳ bản ghi nào vào 4 bảng trên, hủy sạch 100% khi bấm *"Xóa sạch phiên nhạy cảm"*.

3. **Sổ tay AI, Trung tâm Dữ liệu & Rà soát (`/ai/so-tay`, `/admin/ai/kho-du-lieu-noi-bo*`):**
   - `ai_notebooks`: `id`, `title`, `description`, `owner_email`, `department_id`, `is_shared`, `created_at`, `updated_at`.
   - `notebook_sources`: `id` (sinh mã `nguồn#<id>`), `notebook_id`, `filename`, `mime_type`, `size_bytes`, `extracted_text`, `doc_profile_json`, `toc_segments_json`, `table_count`, `warnings_json`, `created_at`.
   - `notebook_messages`: lịch sử hỏi đáp đóng khung riêng trong từng sổ tay kèm trích dẫn `[doc:nguồn#<id>]`.
   - `kb_folders`: cây thư mục kho tri thức nội bộ (`id`, `parent_id`, `name`, `department_id`).
   - `official_documents` *(mở rộng)*: bổ sung `folder_id`, `effective_date`, `expiry_date`, `superseded_by`, `validity_status` (`con_hieu_luc`, `sap_het_hieu_luc`, `het_hieu_luc`).
   - `extracted_tables`: các bảng số liệu bóc tách từ tài liệu/Excel trong kho nội bộ (`id`, `document_id`, `sheet_name`, `headers_json`, `rows_json`, `has_cumulative_warning`, `warning_detail`, `created_at`).

4. **Văn bản, Công việc, Soạn thảo & Điều hành (`VĂN BẢN` & `ĐIỀU HÀNH`):**
   - `incoming_documents` (`van_ban_den`): đầy đủ 13 trường nghiệp vụ văn thư + danh sách tệp đính kèm + liên kết giao việc.
   - `outgoing_documents` (`van_ban_di`): quản lý dự thảo, chờ ký, hoàn thành cấp số đi.
   - `draft_documents` (`soan_thao`): 15 mẫu Nghị định 30 + lịch sử bản nháp autosave + liên kết `outgoing_doc_id` khi bấm *"Lưu vào văn bản đi"*.
   - `tasks` *(mở rộng)*: bổ sung `workflow_stage` (`moi_giao`, `dang_xu_ly`, `cho_duyet`, `da_xong`), `my_role` (`chu_tri`, `phoi_hop`, `duyet`, `theo_doi`), `urgency`, `agency_id`, `coordinators_json`, `needs_reply_doc`, `incoming_doc_id` — đồng bộ trực tiếp số đếm sang **4 thẻ công việc trên `/ai/hoi-dap`** và **5 tab trên `/van-ban/cong-viec`**.
   - `notifications`: thông báo giao việc, nộp duyệt, cảnh báo hạn hồ sơ cho từng cán bộ.
   - `socio_economic_indicators` (32 chỉ tiêu thuộc 6 nhóm KT-XH + bảng đối chiếu cấp Thành phố/Tỉnh), `citizen_feedbacks` (phản ánh hiện trường có tọa độ chuẩn hóa trên bản đồ địa bàn phường, mức độ khẩn, lĩnh vực), `ward_meetings` (lịch họp UBND/Đảng ủy).

### 5.4. Chi Tiết Hành Vi Các Phân Hệ Trọng Tâm

1. **`/ai/hoi-dap` (Trợ lý công vụ — Dual-Pane Full-Viewport):**
   - **Cột trái (`288px` thu gọn được):** Nút `Cuộc trò chuyện mới`, công tắc `Phiên nhạy cảm (RAM)`, ô `Tìm cuộc trò chuyện`, danh sách hội thoại phân nhóm thời gian (*HÔM NAY, 7 NGÀY QUA, CŨ HƠN*) kèm menu `Đổi tên` / `Xóa`.
   - **Màn hình chào:** `<h1>` *"Xin chào,"* + *"Hôm nay tôi có thể giúp gì cho bạn?"* + lưới 2×2 **4 Thẻ Gợi ý sống**:
     1. `Việc mới được giao [N]` → bấm vào để AI tóm tắt ngay danh sách việc mới giao của cán bộ và đề xuất thứ tự ưu tiên.
     2. `Đang xử lý [N]` → rà soát hạn xử lý & người phối hợp.
     3. `Quá hạn, sắp đến hạn [N]` → cảnh báo việc quá hạn hoặc trong 7 ngày tới, gợi ý soạn báo cáo/đôn đốc.
     4. `Đã nộp, chờ duyệt [N]` → tổng hợp các việc đang chờ lãnh đạo duyệt.
   - **Thanh tài liệu & Composer:** Kéo-thả hoặc dán tệp vào khung chat; thanh `Tài liệu trong hội thoại (N/20)` hiển thị mã `tệp#ID`, trạng thái `Đã sẵn sàng`, số phân đoạn, nút `Xem mục lục` (mở Dialog 2 phần `HỒ SƠ` metadata + `MỤC LỤC` phân đoạn/sheet kèm cảnh báo sheet ẩn) và nút `Gỡ`.
   - **Hiển thị hội thoại:** Bong bóng câu hỏi `#004B8F` (`Sao chép`, `Sửa & gửi lại`); thanh Accordion **`Đã làm việc trên tệp · N bước`** hiển thị lệnh kiểm tra dữ liệu thật & thời gian chạy; câu trả lời Markdown hành chính bảng kẻ ô đầy đủ + trích dẫn bấm được `[doc:tệp#ID]` / `[doc:VB#ID]` + thanh phản hồi (`Sao chép`, `Tạo lại`, `Hữu ích`, `Chưa tốt`, `Nhận xét`, `Giao việc`) + nút nổi `Về cuối`.

2. **`/ai/so-tay` & `/ai/so-tay/:notebookId` (Sổ tay AI — Grounded NotebookLM):**
   - Danh sách sổ tay của tôi & sổ tay chia sẻ trong phòng/phường.
   - Trong mỗi sổ tay: Cột trái `Nguồn (N/50)` (tải tệp hoặc chọn văn bản từ Kho nội bộ, tự động nhận diện bảng biểu), nút `Chia sẻ`, khung hỏi đáp **chỉ sử dụng ngữ cảnh từ các nguồn đang bật trong sổ tay** (nếu thông tin không có trong nguồn sổ tay, AI trả lời rõ *"Không tìm thấy thông tin này trong các tài liệu nguồn của sổ tay"*), cùng 4 thẻ nghiên cứu nhanh: *Tóm tắt tài liệu · Câu hỏi thường gặp · Dòng thời gian · Việc cần làm*.

3. **`/van-ban/soan-thao` & `/van-ban/soan-thao/:docSlug` (Soạn thảo Nghị định 30 + AI Copilot):**
   - Trang danh mục gồm lưới **15 loại văn bản hành chính** + `Quản lý mẫu` + `Lịch sử soạn thảo` (autosave).
   - Trình soạn thảo chia 2 cột: Cột trái là khung giấy A4 chuẩn Nghị định `30/2020/NĐ-CP` có thanh công cụ định dạng, chỉnh sửa trực tiếp Quốc hiệu – Tiêu ngữ, Số/Ký hiệu, Trích yếu, Nội dung, Nơi nhận, Chữ ký + chấm điểm kiểm định thể thức 5 tiêu chí; Cột phải là **Trợ lý AI soạn thảo** cho phép đính kèm văn bản căn cứ và ra lệnh viết/sửa từng mục; thanh trên cùng có `Xuất PDF (In A4)`, `Xuất DOCX`, và `Lưu vào văn bản đi` (tạo bản ghi sang `/van-ban/di`).

4. **`/admin/ai/kho-du-lieu-noi-bo` & `/cho-duyet` (Trung tâm Dữ liệu & Rà soát):**
   - Cây thư mục bên trái + 2 tab chính: `TÀI LIỆU` (tìm kiếm ngữ nghĩa/số hiệu theo từ viết tắt tiếng Việt không dấu) và `KHO BẢNG` (hiển thị bảng biểu bóc tách từ Excel/Word kèm huy hiệu cảnh báo nếu bảng trộn lẫn dòng tháng và dòng lũy kế).
   - Trang `Rà soát dữ liệu` gồm 3 tab: `Chờ duyệt` (duyệt tài liệu/đề nghị cập nhật mới), `Hiệu lực` (danh sách văn bản sắp hết hiệu lực hoặc đã bị thay thế cần thu hồi khỏi RAG), và `Đã xử lý`.

### 5.5. Danh Mục Chuẩn Hóa Nghiệp Vụ Cố Định (Khóa Theo Trang Mẫu)

- **15 `:docSlug` loại văn bản Nghị định 30/2020/NĐ-CP (`/van-ban/soan-thao/:docSlug`):**
  `cong-van`, `quyet-dinh`, `thong-bao`, `to-trinh`, `bao-cao`, `giay-moi`, `ke-hoach`, `bien-ban`, `chuong-trinh`, `cong-dien`, `huong-dan`, `quy-che`, `quy-dinh`, `phuong-an`, `giay-gioi-thieu`.
- **13 trường Văn bản đến & 6 trạng thái xử lý (`/van-ban/den/tao` & `/van-ban/den`):**
  `arrival_number` (Số đến), `doc_number` (Số ký hiệu), `issued_date` (Ngày ban hành), `received_date` (Ngày tiếp nhận), `doc_type` (Loại văn bản), `issuer` (Cơ quan ban hành), `field_code` (Lĩnh vực), `title` (Trích yếu), `urgency` (`thuong`|`khan`|`thuong_khan`|`hoa_toc`), `security_level` (`thuong`|`mat`|`toi_mat`), `signer` (Người ký), `due_date` (Hạn xử lý), `assigned_to` (Phân công xử lý); trạng thái gồm `tiep_nhan`, `cho_phan_cong`, `da_phan_cong`, `dang_xu_ly`, `da_xu_ly`, `thu_hoi`.
- **5 Tab Công việc & 7 Chiều lọc (`/van-ban/cong-viec` ↔ 4 thẻ `/ai/hoi-dap`):**
  - 5 Tabs: `can_lam`, `cho_duyet`, `theo_doi`, `da_xong`, `tat_ca`.
  - 7 Chiều lọc: *Hạn xử lý* (`tat_ca`, `qua_han`, `hom_nay`, `7_ngay_toi`, `khong_han`), *Vai trò của tôi* (`tat_ca`, `chu_tri`, `phoi_hop`, `duyet`, `giao_viec`), *Độ khẩn* (`tat_ca`, `khan_tro_len`, `thuong`), *Ưu tiên* (`tat_ca`, `cao`, `thuong`, `thap`), *Cơ quan ban hành*, *Khoảng ngày giao* (`from_date`–`to_date`), và cờ `needs_reply_doc`.
- **6 Nhóm Chỉ tiêu KT-XH & 6 KPI Trọng tâm (`/dashboard/kinh-te-xa-hoi`):**
  - 6 KPI trọng tâm: *Thu ngân sách nhà nước, Giải ngân đầu tư công, Bảo hiểm xã hội, Bảo hiểm y tế, Hồ sơ đúng hạn, Tăng trưởng GRDP*.
  - 6 nhóm neo: `#kinh-te` (I. Kinh tế), `#van-hoa-xa-hoi` (II. Văn hóa – xã hội), `#moi-truong-do-thi` (III. Môi trường – đô thị), `#cai-cach-hanh-chinh` (IV. CCHC – chuyển đổi số), `#quoc-phong-an-ninh` (V. Quốc phòng – an ninh), `#xay-dung-dang` (VI. Xây dựng Đảng – hệ thống chính trị), tổng cộng 32 chỉ tiêu định lượng có kế hoạch và kết quả.
- **6 North Star KPIs & 5 Widget Phân tích tại Trung tâm điều hành (`/dieu-hanh`):**
  - 6 KPIs: *Tổng tiếp nhận, Tỷ lệ đúng hạn, Hồ sơ quá hạn, Thời gian xử lý TB, Hài lòng dân, Phản ánh mở*.
  - 5 Widget: *Bản đồ điểm nóng địa bàn (SVG tương tác), Xu hướng tỷ lệ đúng hạn 30 ngày, Funnel hồ sơ, Khối lượng hồ sơ theo lĩnh vực, Phân bố trạng thái Donut*.

### 5.6. Ma Trận Cô Lập Cơ Quan, Độ Mật & Chính Sách AI Phiên Nhạy Cảm (Do Người Dùng Quyết Định)

1. **Cô lập cứng theo Cơ quan (`agency_id`: `DU` Đảng ủy · `UBND` · `UBMTTQ`) và Độ mật (`security_level`):**
   - Hồ sơ văn bản (`incoming_documents`, `outgoing_documents`, `draft_documents`), kho tri thức nội bộ (`kb_folders`, `official_documents` tầng `kho_rieng`), sổ tay AI chia sẻ nội bộ và truy xuất ngữ cảnh RAG đều lọc bắt buộc theo `agency_id` của cán bộ đăng nhập (cán bộ `UBND` không nhìn thấy hoặc truy xuất được dữ liệu riêng của `Đảng ủy` và ngược lại, trừ khi được phân công phối hợp đích danh trên nhiệm vụ hoặc có vai trò `ward_admin` / `super_admin`).
   - Tại `/van-ban/den`, `/van-ban/di` và `/van-ban/cong-viec`:
     - `specialist` (*Chuyên viên*) & `dept_head` (*Trưởng phòng*) chỉ thấy: (a) văn bản/nhiệm vụ phân công cho cá nhân hoặc phòng ban mình, và (b) văn bản phát hành chung không mật trong cùng cơ quan.
     - Văn bản có `security_level IN ('mat', 'toi_mat')` bị ẩn hoàn toàn khỏi danh sách chung và chỉ mở cho người ký, `agency_leader`, `clerk` được ủy quyền hoặc người được giao xử lý đích danh; đồng thời không tự động nạp vào RAG diện rộng.
2. **Chính sách kết nối AI trong *"Phiên nhạy cảm (Chỉ lưu RAM)"*:**
   - **Mặc định khi bật *Phiên nhạy cảm*:** Vẫn gọi cổng LLM đám mây đang cấu hình (Google Gemini / OpenAI) để đảm bảo chất lượng phân tích cao nhất, nhưng **không ghi bất kỳ tin nhắn, tệp hay mục lục nào xuống SQLite** (100% chỉ nằm trong `EphemeralSessionStore` trên RAM và hủy trắng ngay khi kết thúc phiên).
   - **Tùy chọn Khóa Đám Mây (*"Chế độ Mật — Chỉ xử lý nội bộ"*):** Cung cấp công tắc phụ ngay cạnh *Phiên nhạy cảm* (và tự động kích hoạt nếu đính kèm văn bản gắn nhãn `Mật` / `Tối mật`) để chặn hoàn toàn mọi lệnh gọi HTTP ra API bên ngoài, buộc hệ thống xử lý 100% cục bộ bằng `Deterministic Administrative Engine` trên máy chủ.

---

## 6. Lộ Trình Tách 4 Implementation Plans Độc Lập

> **Quyết định kỹ thuật của Builder về triển khai cuốn chiếu không trang rỗng:**
> - **Dữ liệu gốc tương thích ngược:** Bảo toàn 4 mã phòng cốt lõi (`VP`, `KT`, `VHXH`, `NNMT`) thuộc cơ quan `UBND` để không gãy các kiểm thử nghiệp vụ hiện hữu, đồng thời khởi tạo đầy đủ 3 cơ quan (`UBND`, `DU` Đảng ủy, `UBMTTQ`) + 7 phòng/ban chuyên môn và thông tin `ward_profile` tùy biến được tại `/admin/to-chuc`.
> - **Hiển thị Sidebar theo tiến độ hoàn thành thật:** Ngay ở Plan 1, các phân hệ hiện hữu được gắn vào URL chuẩn mới (`/ai/hoi-dap`, `/van-ban/soan-thao`, `/admin/ai/kho-du-lieu-noi-bo`, `/van-ban/cong-viec`) cùng nhóm Quản trị hoàn chỉnh; các mục phân hệ mới chỉ bật trên Sidebar ngay tại Plan hoàn thiện phân hệ đó (Plan 2 mở `Sổ tay AI` & `Rà soát dữ liệu`; Plan 3 mở `Văn bản đến/đi/tạo`; Plan 4 mở nhóm `Điều hành` đạt trọn 18 mục), đảm bảo ở mọi bản build trung gian không bao giờ có menu bấm vào bị lỗi 404 hay màn hình "Coming Soon".

Sau khi Đặc tả này được phê duyệt, công việc triển khai được tách thành **4 bản kế hoạch thực thi tuần tự**, mỗi bản hoàn chỉnh từ DB → Backend API → Frontend UI → Bộ test tự động:

1. **Plan 1 — Hạ tầng CSDL Mở rộng, Parser Excel Đa Sheet, Khung App Shell `#004B8F` & Nhóm Quản trị Tổ chức (`TÀI KHOẢN & PHÂN QUYỀN` + Cá nhân/Thông báo):**
   - Thiết lập toàn bộ migration SQLite & seed dữ liệu phường mẫu, RBAC 6 vai trò tương thích ngược, nâng cấp `doc_parser.py` đọc `.xlsx` (sheet ẩn, mục lục, cảnh báo lũy kế), làm mới `app.css` + `WorkspaceShell` nền sáng 18 mục thu gọn được, chuyển hướng URL cũ, và hoàn thiện 6 phân hệ Quản trị (`/admin/can-bo`, `/admin/to-chuc`, `/admin/co-quan`, `/admin/phong-ban`, `/admin/linh-vuc`, `/admin/tich-hop`) cùng `/trang-ca-nhan`, `/cai-dat`, `/van-ban/thong-bao`.
2. **Plan 2 — Hệ Sinh Thái AI Cốt Lõi (`AI TRỢ LÝ`: `/ai/hoi-dap`, `/ai/so-tay`, `/admin/ai/kho-du-lieu-noi-bo`, `/admin/ai/kho-du-lieu-noi-bo/cho-duyet`):**
   - Xây dựng khung chat 2 cột `/ai/hoi-dap` (lịch sử Hybrid SQLite + Phiên nhạy cảm RAM, 4 thẻ công việc sống, kéo-thả tệp, Modal `Hồ sơ & Mục lục`, Accordion kiểm chứng tệp `N bước`, trích dẫn `[doc:tệp#...]`, thanh thao tác & đánh giá tin nhắn), phân hệ `Sổ tay AI` (`/ai/so-tay` & `/ai/so-tay/:notebookId`), `Trung tâm dữ liệu` (cây thư mục + `KHO BẢNG`) và `Rà soát dữ liệu` 3 tab.
3. **Plan 3 — Chu Trình Văn Bản, Công Việc & Soạn Thảo Nghị Định 30 (`VĂN BẢN` + `/van-ban/soan-thao`):**
   - Xây dựng `/van-ban/den/tao` (AI bóc tách văn bản đến từ tệp tải lên), `/van-ban/den` & trang chi tiết phân công xử lý, `/van-ban/cong-viec` (5 tab + hộp thoại Bộ lọc 7 chiều đồng bộ số liệu với `/ai/hoi-dap`), `/van-ban/soan-thao` & `/van-ban/soan-thao/:docSlug` (15 loại văn bản NĐ30, trình soạn thảo 2 cột có AI Copilot, xuất `.docx`/A4, lưu sang văn bản đi), và `/van-ban/di`.
4. **Plan 4 — Bảng Điều Khiển Kinh Tế – Xã Hội, Trung Tâm Chỉ Huy, Kiểm Định Toàn Diện & Đồng Bộ Đa Kho (`ĐIỀU HÀNH` + QA Release):**
   - Xây dựng `/dashboard/kinh-te-xa-hoi` (32 chỉ tiêu 6 nhóm + đối chiếu Thành phố), `/dieu-hanh` (AI Tóm tắt điều hành, cảnh báo trực tiếp, 6 KPIs, bản đồ điểm nóng địa bàn phường SVG tương tác, bộ biểu đồ Recharts, ma trận cơ quan/phòng ban, `/admin/phan-anh`, `/admin/lich-hop`), `/dieu-hanh/can-bo` (chế độ Thẻ & Bảng), cập nhật toàn bộ test E2E/trợ năng và đồng bộ sang `ubnd-ai-frontend` & `ubnd-ai-backend`.

---

## 7. Những Chi Tiết Giao Cho Lập Trình Viên Tự Quyết (Left to the Builder)

- Cách chia nhỏ các component con trong `app/app/components/` và các router FastAPI mới trong `backend/routers/` sao cho mỗi tệp gọn, đơn trách nhiệm và không phá vỡ cấu trúc import `from backend.*`.
- Chi tiết tọa độ hình học trên bản đồ SVG ranh giới khu phố của phường mẫu tại `/dieu-hanh` và cách bố trí responsive của các bảng nhiều cột trên màn hình di động (`overflow-x-auto` kết hợp cột cố định hợp lý).
- Định dạng chuỗi câu lệnh Python nội bộ hiển thị trong khối `LỆNH` của Accordion kiểm chứng tệp (ví dụ `ubnd_ai.kiem_tra_sheet(...)`, `ubnd_ai.dem_dong_theo_dieu_kien(...)`) miễn là phản ánh trung thực hàm Python thực tế đã chạy trên Backend.
