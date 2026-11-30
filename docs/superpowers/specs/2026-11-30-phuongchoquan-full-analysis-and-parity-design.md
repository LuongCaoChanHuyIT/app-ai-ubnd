# Phân Tích Toàn Diện Tính Năng, Nghiệp Vụ & Giao Diện `phuongchoquan.ivier.vn` — Đối Chiếu & Đặc Tả Đồng Bộ `UBND-AI-Support`

**Ngày lập:** 2026-11-30  
**Đối tượng khảo sát trực tiếp:** `https://phuongchoquan.ivier.vn` (*Nền tảng Chính quyền số Phường Chợ Quán — Workspace Trợ lý cơ sở*)  
**Đối tượng đối chiếu mã nguồn:** Kho dự án local `UBND-AI-Support` (`app/` React Router v8.5 SSR + `backend/` FastAPI Multi-Tenant SQLite)  
**Trạng thái:** Đặc tả Phân tích & Thiết kế Đồng bộ (Chờ phê duyệt thực thi)

---

## 1. Tổng Quan Kiến Trúc & Định Vị Nghiệp Vụ Hệ Thống

### 1.1. Triết lý sản phẩm & Mô hình tổ chức hành chính
`phuongchoquan.ivier.vn` (*Trợ lý cơ sở — Hệ thống Điều hành Thông minh & Trợ lý công vụ*) được thiết kế chuyên biệt cho mô hình **Chính quyền địa phương hai cấp** (Cấp tỉnh/thành phố trực thuộc Trung ương ↔ Cấp cơ sở Phường/Xã/Đặc khu) và vận hành **đa cơ quan trong cùng một địa phương** (`UBND`, `Đảng ủy`, `Ủy ban MTTQVN` và các tổ chức chính trị – xã hội).

Hệ thống hợp nhất **2 mặt vận hành (Dual-Surface Architecture)** trên cùng một nền tảng xác thực và phân quyền:
1. **Không gian Làm việc Cán bộ (`Workspace`):** Đặt `/ai/hoi-dap` làm màn hình trung tâm điều phối công việc hằng ngày, kết nối trực tiếp với Sổ tay nghiên cứu hồ sơ (`/ai/so-tay`), Soạn thảo văn bản hành chính (`/van-ban/soan-thao`), Quản lý Văn bản đến – Văn bản đi – Công việc (`/van-ban/*`), và Bảng điều hành Kinh tế – Xã hội / Trung tâm chỉ huy / Theo dõi cán bộ (`/dashboard/*`, `/dieu-hanh/*`).
2. **Không gian Quản trị Nghiệp vụ, Mini App Công dân & Hệ thống (`/admin/*`):** Quản trị kho dữ liệu nội bộ & rà soát hiệu lực văn bản RAG, sổ chỉ tiêu, tiếp nhận phản ánh – khiếu nại – lịch hẹn tiếp dân – khảo sát – đánh giá, quản trị nội dung Mini App phục vụ người dân (tin tức, thông báo, bản đồ số, chợ dân sinh, hội thoại chatbot người dân), cấu hình trợ lý AI theo module, và phân quyền tổ chức – cơ quan – phòng ban – lĩnh vực – vai trò.

```mermaid
flowchart TB
    subgraph Shell["Khung Workspace Chung (Header Sticky 64px + Sidebar 256px/64px + SSE Notifications)"]
        direction LR
        H["WorkspaceHeader: Đơn vị · Huy hiệu Vai trò · Chuông SSE · Menu Tài khoản (Classic / Desk Grid)"]
    end

    subgraph AI["1. Nhóm AI Trợ Lý"]
        A1["/ai/hoi-dap: ChatShell 3 Cột\n(Lịch sử · Hội thoại SSE · Artifact A4 / Bảng việc)"]
        A2["/ai/so-tay: Sổ tay AI\n(NotebookLM công vụ đóng khung nguồn)"]
        A3["/van-ban/soan-thao: Soạn thảo VB\n(15 mẫu NĐ30 + 11 mẫu Khiếu nại NĐ124)"]
        A4["/admin/ai/kho-du-lieu-noi-bo:\nTrung tâm dữ liệu RAG"]
        A5["/admin/ai/kho-du-lieu-noi-bo/cho-duyet:\nRà soát dữ liệu & Hiệu lực"]
    end

    subgraph OPS["2. Nhóm Điều Hành"]
        O1["/dashboard/kinh-te-xa-hoi:\nChỉ tiêu KT-XH"]
        O2["/dieu-hanh: Trung tâm điều hành\n(Phản ánh · Lịch họp · Bản đồ)"]
        O3["/dieu-hanh/can-bo:\nTheo dõi tải công việc cán bộ"]
    end

    subgraph DOC["3. Nhóm Văn Bản & Công Việc"]
        D1["/van-ban/den/tao: Tiếp nhận VB đến\n(Bóc tách OCR/AI + Kiểm soát độ MẬT)"]
        D2["/van-ban/den: Sổ VB đến\n(Trình LĐ -> Giao phòng -> Giao tiếp CV)"]
        D3["/van-ban/cong-viec: Công việc của tôi\n(11 nhóm ưu tiên · Xin gia hạn · Trả lại · Duyệt)"]
        D4["/van-ban/di: Sổ VB đi\n(AI Tóm tắt chờ ký -> Duyệt -> Cấp số -> Lưu trữ)"]
    end

    subgraph ADM["4. Tổ Chức, RBAC & Mở Rộng Mini App"]
        M1["/admin/can-bo · /vai-tro · /to-chuc · /co-quan · /phong-ban · /linh-vuc"]
        M2["/admin/tich-hop · /ai/cau-hinh · Mini App Công dân (Tin tức, Khảo sát, Lịch hẹn, Chợ dân sinh, Bản đồ)"]
    end

    Shell --> AI
    Shell --> OPS
    Shell --> DOC
    Shell --> ADM
    D1 --> D2 --> D3 --> A3 --> D4
    D3 <-->|"Thẻ việc động & WorkContextPanel"| A1
    A1 <-->|"ArtifactPanel A4 794px"| D4
    A4 --> A5 --> A1
```

### 1.2. Bản đồ toàn bộ các phân hệ và ma trận phân quyền màn hình (`Screen Permission Matrix`)
Trên `phuongchoquan.ivier.vn`, quyền truy cập không chỉ dựa trên tên chức danh cứng mà được ánh xạ thành **26 mã màn hình (`screen`) × 4 cờ hành động (`view`, `write`, `approval`, `decision`)**:

| Nhóm chức năng | Tên hiển thị trên UI | Đường dẫn (`href`) | Mã quyền (`screen`) | Quyền hiển thị mặc định với `Chuyên viên` |
| :--- | :--- | :--- | :--- | :--- |
| **AI Trợ lý** | Trợ lý công vụ | `/ai/hoi-dap` | `CONVERSATION` | Hiển thị & sử dụng đầy đủ |
| **AI Trợ lý** | Sổ tay AI | `/ai/so-tay` | `CONVERSATION` | Hiển thị & tạo sổ tay cá nhân/chia sẻ |
| **AI Trợ lý** | Soạn thảo văn bản | `/van-ban/soan-thao` | `VAN_BAN` | Hiển thị & soạn thảo, xuất DOCX/PDF |
| **AI Trợ lý** | Trung tâm dữ liệu | `/admin/ai/kho-du-lieu-noi-bo` | `INTERNAL_DATA` | Xem tài liệu; tải lên/sửa theo cờ `write` |
| **AI Trợ lý** | Rà soát dữ liệu | `/admin/ai/kho-du-lieu-noi-bo/cho-duyet` | `INTERNAL_DATA` | Gửi đề nghị; phê duyệt theo cờ `approval` |
| **Điều hành** | Chỉ tiêu kinh tế – xã hội | `/dashboard/kinh-te-xa-hoi` | `KPI` | Xem biểu đồ/chỉ tiêu; nhập liệu theo `write` |
| **Điều hành** | Trung tâm điều hành | `/dieu-hanh` | `REPORT` / `MAP` | Xem tổng hợp điều hành, lịch họp, phản ánh |
| **Điều hành** | Theo dõi cán bộ | `/dieu-hanh/can-bo` | `REPORT` | Theo dõi trong phạm vi phòng/đơn vị |
| **Văn bản** | Công việc của tôi | `/van-ban/cong-viec` | `VAN_BAN` | Tab *Việc của tôi* (+ *Toàn đơn vị* cho LĐ/TP) |
| **Văn bản** | Văn bản đến | `/van-ban/den`, `/van-ban/den/:id` | `VAN_BAN` | Xem văn bản được phân công / thuộc phòng |
| **Văn bản** | Văn bản đi | `/van-ban/di`, `/van-ban/di/:id` | `VAN_BAN` | Xem dự thảo của mình & VB phát hành chung |
| **Văn bản** | Tạo văn bản đến | `/van-ban/den/tao` | `VAN_BAN` (Văn thư/LĐ) | Chuyên viên thấy mục hoặc bị chặn ghi theo vai trò Văn thư |
| **Tài khoản & PQ** | Tài khoản · Vai trò & Quyền | `/admin/can-bo`, `/admin/vai-tro` | `ACCOUNT`, `ROLE` | Khóa ghi với Chuyên viên (Icon `Lock` khi thiếu `view`) |
| **Tài khoản & PQ** | Địa phương · Cơ quan · Phòng · Lĩnh vực | `/admin/to-chuc`, `/co-quan`, `/phong-ban`, `/linh-vuc` | `ORGANIZATION`, `DEPARTMENT`, `SECTOR` | Quản trị theo cấp `ward_admin` / `super_admin` |
| **Mở rộng Admin & Công dân** | Khiếu nại, Phản ánh, Lịch hẹn, Khảo sát, Đánh giá, Tin tức, Thông báo, Bản đồ số, Chợ dân sinh, Quản lý trợ lý AI, Gán trợ lý module, Tích hợp | `/admin/khieu-nai`, `/phan-anh`, `/lich-hen`, `/khao-sat`, `/danh-gia`, `/tin-tuc`, `/ban-do`, `/cho-dan-sinh`, `/ai/cau-hinh`, `/tich-hop` | `COMPLAINT`, `SURVEY`, `RATING`, `NEWS`, `MAP`, `MARKETPLACE`, `ASSISTANT`, `SYSTEM_CONFIG` | Hiển thị cho Quản trị viên nghiệp vụ / Quản trị hệ thống |

**Cơ chế khóa mục Sidebar trực quan:** Khi một mục nằm trong cây menu nhưng người dùng chưa được cấp quyền `view`, giao diện render thẻ `<span aria-disabled="true">` độ mờ `opacity-60`, con trỏ `cursor-not-allowed`, biểu tượng ổ khóa `Lock` bên phải và chú giải trợ năng: *"Bạn chưa được cấp quyền truy cập chức năng này"*.

---

## 2. Phân Tích Giao Diện & Hệ Thống Thiết Kế (UI/UX & Design System)

### 2.1. Bố cục Khung Ứng Dụng (`WorkspaceHeader` & `Sidebar điều hướng`)
1. **Thanh Header trên (`header[role="banner"]`, cao `64px` / `4rem`, `sticky top-0`):**
   - **Skip-link trợ năng:** `Bỏ qua đến nội dung chính` (ẩn trực quan, hiện khi nhấn `Tab`).
   - **Cụm định danh trái:**
     - Với Cán bộ/Chuyên viên: Link logo + tên đơn vị (`Phường Chợ Quán`) trỏ về `/ai/hoi-dap` (khi ở chế độ `classic`) hoặc trang chủ dạng ô (khi cookie `ui-layout=desk`).
     - Với Quản trị hệ thống (`isSystemAdmin`): Bộ chọn chuyển đổi nhanh Tổ chức/Địa phương (`Chọn tổ chức` có dấu tick `Check` ở đơn vị đang chọn).
     - Huy hiệu vai trò tròn `rounded-full bg-primary-100 px-2.5 py-0.5 text-xs font-medium text-primary-700`: **`Chuyên viên · Uỷ ban nhân dân`** (`aria-label="Vai trò hiện tại: ..."`).
   - **Cụm tiện ích phải:**
     - **Chuông Thông báo thời gian thực (`Popover` rộng `26rem`):** Kết nối **SSE** (`/api/admin/v1/notifications/stream`, tự động kết nối lại theo cấp số nhân `2s -> 60s` khi đứt mạng) kết hợp dự phòng polling. Khi có thông báo mới, bật tối đa 3 **Toast thông báo nổi** trong `12 giây` (nếu `>3` thông báo thì hiện thêm toast *"Và N thông báo mới khác — Bấm chuông thông báo để xem đủ."*). Trong Popover có nút `Đánh dấu tất cả đã đọc`, chấm xanh chưa đọc và thời gian tương đối tiếng Việt (`vài phút trước`).
     - **Menu Tài khoản (`aria-label="Tài khoản: [Họ tên]"`):** Avatar tròn `size-8 bg-primary-600 text-white` lấy chữ cái đầu của tên hiển thị, mở menu gồm:
       1. Thông tin Họ tên, Vai trò, Tên tổ chức đang chọn.
       2. `Trang cá nhân` (`/trang-ca-nhan`) — hồ sơ cán bộ, đổi mật khẩu (kiểm tra chặt: `>= 8` ký tự, không chứa dấu cách, có chữ hoa, chữ thường, chữ số, ký tự đặc biệt), xác thực 2 lớp OTP 6 số.
       3. `Cài đặt` (`/cai-dat`).
       4. Nút chuyển chế độ bố cục (`cookie: ui-layout=classic|desk`): **`Dùng giao diện trang chủ dạng ô`** ↔ **`Dùng giao diện menu đầy đủ`**.
       5. `Đăng xuất` (hủy đăng ký thiết bị web push + gọi `POST /api/auth/logout` + xóa cache).
2. **Thanh điều hướng trái (`aside[aria-label="Sidebar điều hướng"]`):**
   - Desktop (`lg:flex`): `sticky top-0 h-screen`, rộng `256px` (`w-sidebar`), thu gọn còn `64px` (`w-sidebar-collapsed`, lưu cookie `sidebar-collapsed=true`) qua nút đáy `Thu gọn` / `Mở rộng sidebar`.
   - Mobile (`< 1024px`): Ẩn sidebar tĩnh, mở ngăn kéo modal `role="dialog" aria-label="Menu điều hướng"` có lớp phủ `bg-black/50`.
   - Mục đang chọn (`aria-current="page"`): Nền xanh hành chính đậm **`bg-primary-600 text-white`**, cao tối thiểu `min-h-11` (`44px` đạt chuẩn chạm WCAG).

### 2.2. Đặc tả Ngôn ngữ Thị giác (Typography, Color & Spacing Tokens)
- **Màu sắc ngữ nghĩa:**
  - `primary-600` (`#004B8F` / xanh hành chính công vụ), `primary-700`, `primary-100` (`#EBF4FC`), `primary-50`.
  - Bề mặt: `bg` (nền chính sáng `#FFFFFF` / `#F9FAFB`), `bg-subtle` (`#F3F4F6` cho cột phụ lịch sử/bản thảo), `bg-elevated` / `card` (`#FFFFFF`), `border` (`#E5E7EB`).
  - Trạng thái ngữ nghĩa: Hoàn thành/Sẵn sàng (`emerald-600/700`, nền `emerald-50`), Cảnh báo/Sắp hạn/Gia hạn (`amber-700/800`, nền `amber-50`), Quá hạn/Lỗi/Độ MẬT (`red-600/700`, nền `red-50`).
- **Kiểu chữ & Kích thước thực tế trên `/ai/hoi-dap`:**
  - Màn hình chào `h1` (`Xin chào,`) & dòng phụ (`Hôm nay tôi có thể giúp gì cho bạn?`): `22px` mobile → `28px` tablet → `32px` desktop, `font-bold tracking-tight`.
  - Ô nhập câu hỏi (`textarea[aria-label="Soạn câu hỏi"]`) & nội dung hội thoại: **`15px` (`leading-6` / `1.7`)**, tự co giãn chiều cao, không viền thô, đặt trong hộp bo tròn `rounded-2xl` có bóng đổ tinh tế khi focus (`0 2px 4px rgba(0,0,0,0.06), 0 8px 28px -12px rgba(0,0,0,0.1)`).
  - Thẻ gợi ý công việc: Tiêu đề `13px font-semibold`, mô tả `12.5px leading-relaxed`, huy hiệu số lượng `11.5px font-bold tabular-nums`, biểu tượng mũi tên chéo `ArrowUpRight` hiện mượt khi hover.
  - Dòng cảnh báo pháp lý cố định dưới hộp chat: Desktop `11px` (*"Trợ lý AI có thể mắc lỗi. Vui lòng kiểm tra thông tin quan trọng trước khi sử dụng."*), Mobile rút gọn `10px` (*"Trợ lý AI có thể mắc lỗi — kiểm tra thông tin quan trọng."*).

---

## 3. Giải Phẫu Chuyên Sâu Không Gian `/ai/hoi-dap` (`ChatShell` 3 Cột Hợp Nhất)

Điểm khác biệt lớn nhất làm nên sức mạnh thực chiến của `phuongchoquan.ivier.vn/ai/hoi-dap` là thiết kế **Không gian Làm việc 3 Cột Thích ứng (`ChatSidebar` + `Active Chat Stream` + `ArtifactPanel / WorkContextPanel`)** ngay trên viewport khóa cuộn ngoài (`height: calc(100dvh - 4rem)`):

### 3.1. Cột 1 — Lịch sử cuộc trò chuyện (`ChatSidebar`)
- Nút đầu cột: **`Cuộc trò chuyện mới`** (`h-9 rounded-lg border bg-card text-[13px] font-medium`).
- Ô tìm kiếm: **`Tìm cuộc trò chuyện`** — kết hợp khử dấu tiếng Việt NFD tức thời ở client và truy vấn tìm kiếm sâu từ máy chủ sau `300ms` debounce; hiển thị rõ trạng thái *"Đang tìm..."*, *"Không thấy trong các cuộc đã tải."* hoặc *"Không tìm thấy."*.
- **Phân nhóm tự động 5 mốc thời gian:**
  1. **`Hôm nay`** (`< 24 giờ`)
  2. **`Hôm qua`** (`24 – 48 giờ`)
  3. **`7 ngày qua`** (`2 – 7 ngày`)
  4. **`30 ngày qua`** (`7 – 30 ngày`)
  5. **`Cũ hơn`** (`> 30 ngày`)
- Mỗi mục hội thoại hiển thị: chấm xanh lá nhấp nháy nếu AI đang xử lý ngầm (`runningIds`), tiêu đề hội thoại, dòng phụ `Bắt đầu DD-MM HH:mm`, và nút `Tùy chọn` (`MoreHorizontal`) cho phép **Đổi tên trực tiếp trên dòng** hoặc **Xóa** (có xác nhận không thể hoàn tác). Cuối danh sách hỗ trợ tải phân trang tự động (`50 cuộc/trang`) qua `IntersectionObserver` (`Xem thêm`).

### 3.2. Cột 2 — Màn hình chào & Thuật toán 11 Thẻ Công Việc Động theo 5 Vai Trò (`WorkAssistantCards`)
Thay vì hiển thị cứng 4 thẻ giống nhau cho mọi người dùng, `/ai/hoi-dap` phân loại người dùng thành **5 nhóm vai trò vận hành** (`leader`, `office`, `department`, `clerk`, `staff`) từ danh sách công việc đang mở của chính người đó:

| Mã thẻ | Tiêu đề thẻ | Mô tả hiển thị | Câu lệnh Prompt tự động gửi khi bấm |
| :--- | :--- | :--- | :--- |
| `cho_trinh` | **Văn bản chờ trình** | Văn bản đến đã vào sổ, chờ trình lãnh đạo giao việc. | *Liệt kê các văn bản đến đang chờ tôi trình lãnh đạo.* |
| `cho_giao` | **Văn bản chờ giao việc** | Văn bản đã trình hoặc bị trả lại, chờ Quý vị giao người xử lý. | *Liệt kê các văn bản đang chờ tôi giao việc hoặc giao lại, gợi ý người xử lý.* |
| `duyet_ket_qua` | **Kết quả chờ duyệt** | Kết quả đã nộp, văn bản chờ Quý vị duyệt hoặc chốt hoàn thành. | *Liệt kê các kết quả và văn bản đang chờ tôi duyệt, chốt hoàn thành.* |
| `duyet_gia_han` | **Đề nghị gia hạn** | Cán bộ xin lùi hạn, chờ Quý vị đồng ý hoặc từ chối. | *Liệt kê các đề nghị gia hạn đang chờ tôi duyệt.* |
| `cho_giao_tiep` | **Việc chờ phân công** | Việc phòng chủ trì, chưa giao tiếp cho cán bộ nào trong phòng. | *Liệt kê các việc tôi chủ trì mà chưa giao tiếp cho cán bộ nào trong phòng, gợi ý người xử lý.* |
| `chua_bat_dau` | **Việc mới được giao** | Việc giao cho Quý vị, chưa bắt đầu xử lý. | *Liệt kê các việc được giao cho tôi mà tôi chưa bắt đầu xử lý.* |
| `dang_xu_ly` | **Đang xử lý** | Việc Quý vị đã bắt đầu, hạn và người phối hợp. | *Liệt kê các việc tôi đã bắt đầu và đang xử lý, kèm hạn và người phối hợp.* |
| `can_han` | **Quá hạn, sắp đến hạn** | Việc đã quá hạn hoặc đến hạn trong 7 ngày tới. | *Việc nào tôi đang làm đã quá hạn hoặc đến hạn trong 7 ngày tới?* |
| `da_nop_cho_duyet` | **Đã nộp, chờ duyệt** | Kết quả Quý vị đã nộp, chờ người giao duyệt. | *Các kết quả tôi đã nộp đang chờ duyệt là những việc nào?* |
| `tinh_hinh` | **Tình hình xử lý văn bản** | Việc quá hạn, phòng ban đang chậm trong phạm vi Quý vị phụ trách. | *Tổng hợp tình hình xử lý văn bản đến trong phạm vi tôi phụ trách: việc nào quá hạn, phòng ban nào đang chậm?* |
| `vb_den_gan_day` | **Văn bản đến gần đây** | Văn bản đến trong tuần, cơ quan ban hành và hạn xử lý. | *Tuần này cơ quan nhận những văn bản đến nào? Văn bản nào có hạn xử lý gần nhất?* |

- **5 tổ hợp 4 thẻ mặc định theo vai trò:**
  - **Lãnh đạo cơ quan (`leader`):** `[cho_giao, duyet_ket_qua, duyet_gia_han, tinh_hinh]`
  - **Chánh Văn phòng / Văn phòng kiêm tiếp nhận (`office`):** `[cho_trinh, duyet_ket_qua, duyet_gia_han, can_han]`
  - **Trưởng/Phó phòng chuyên môn (`department`):** `[cho_giao_tiep, duyet_ket_qua, can_han, duyet_gia_han]`
  - **Văn thư (`clerk`):** `[cho_trinh, chua_bat_dau, can_han, vb_den_gan_day]`
  - **Chuyên viên (`staff`):** `[chua_bat_dau, dang_xu_ly, can_han, da_nop_cho_duyet]`
- **Thuật toán Đôn thẻ Động (`Dynamic Promotion`):** Sau khi tính số lượng `count` cho 4 thẻ mặc định, nếu người dùng có bất kỳ nhóm việc ưu tiên nào khác ngoài 4 thẻ mặc định mà `count > 0`, hệ thống tự động thay thế vào các ô đang có `count === 0` từ dưới lên. Nhờ vậy cán bộ không bao giờ bỏ sót việc phát sinh trái lệ (ví dụ chuyên viên được ủy quyền duyệt hoặc nhận việc giao lại). Huy hiệu `count` tô xám khi `0`, vàng hổ phách khi `> 0`, và **đỏ cảnh báo (`urgent`)** trên thẻ `Quá hạn, sắp đến hạn` nếu có ít nhất 1 việc đã quá hạn!
- **Fallback khi không có quyền Văn bản:** Hiển thị lưới `PromptCardGrid` 4 câu hỏi mẫu về *Thủ tục hành chính*, *Chính sách, chế độ*, *Dịch vụ công trực tuyến*, *Tổ chức bộ máy*.

### 3.3. Luồng Streaming AI, Suy luận, Kiểm toán Tệp, Cách ly Độ MẬT & Nhận xét
1. **Streaming SSE Đa Kênh & Hủy Phản hồi:**
   - Gửi câu hỏi tạo/chạy tiến trình stream thời gian thực, nút gửi tự chuyển thành nút vuông **`Dừng tạo phản hồi`** (`aria-label="Dừng tạo phản hồi"`) cho phép ngắt ngay giữa chừng (ghi nhận `*Phản hồi bị gián đoạn.*`); nếu tải lại trang khi tiến trình server vẫn đang chạy, client tự kiểm tra `getAskRunStatus` để nối lại luồng!
   - Hiển thị hộp **`Quá trình suy luận`** co giãn ở đầu câu trả lời (*"Đang suy luận…"* → *"Đã suy luận trong N giây"*), các bước **`Chạy lệnh` (`code_step`)** kèm mã thoát & thời gian chạy, khối **`Cách tính` (` ```cach-tinh `)** tách riêng minh bạch diễn giải công thức số liệu, biểu thức toán học KaTeX, nguồn tìm kiếm web, câu hỏi gợi ý tiếp theo (`suggestions`), và tệp kết xuất bảng biểu (`.xlsx` / `.csv` tải trực tiếp).
2. **Quản lý Đính kèm & Cơ chế Cách ly Tệp MẬT (`ATTACHMENT_HELD`):**
   - Hỗ trợ chọn tệp, **kéo-thả vào khung chat** (hiện lớp phủ *"Thả tệp để đính kèm"*) và **dán trực tiếp từ Clipboard** (`Ctrl+V` ảnh chụp màn hình / tài liệu), tối đa `20 tệp/hội thoại`.
   - Khay **`Tài liệu trong hội thoại (N/20)`** hiển thị mã định danh `tệp#<id>`, icon bảng tính riêng cho `.xlsx/.xls/.csv`, trạng thái xử lý (`Đang đọc`, `Đang lập mục lục`, `Đã sẵn sàng`, `Không đọc được`), số trang · số đoạn, nút **`Xem hồ sơ và mục lục`** (`Loại tài liệu`, `Số ký hiệu`, `Cơ quan`, `Ngày`, `Trích yếu`, `Thực thể` + cây `Mục lục` phân cấp theo `§mucPath`), và nút **`Gỡ khỏi hội thoại`**.
   - **Cảnh báo thông minh:** Tự động gắn nhãn vàng `tệp cần lưu ý` khi tệp scan mờ không trích xuất được chữ (`charCount <= 0`) hoặc tệp dài `> 150.000 ký tự` (`~60 trang`, cảnh báo AI chỉ đọc phần đầu để cán bộ tách tệp).
   - **Chốt chặn Bảo vệ Bí mật Nhà nước (`HELD`):** Khi phát hiện tài liệu có dấu độ **`MẬT`**, hệ thống tự động phong tỏa tệp ở trạng thái **`HELD`** (*"Tệp có dấu MẬT — đang cách ly, AI chưa dùng tệp này"*), không nạp vào prompt AI. Cán bộ phải chủ động chọn **`Bỏ tệp`** hoặc bấm **`Vẫn sử dụng`** và xác nhận qua hộp thoại cảnh báo đỏ (*"Sử dụng tệp có dấu MẬT? ... Chỉ tiếp tục khi bạn chắc chắn việc này đúng quy định bảo vệ bí mật nhà nước"*).
3. **Đánh giá chất lượng AI có Thẻ Phân Loại (`MessageCommentDialog`):**
   - Dưới mỗi câu trả lời AI có: `Sao chép`, `Tạo lại`, `Hữu ích`, `Chưa tốt`, và `Nhận xét` / `Đã nhận xét`.
   - Khi bấm `Chưa tốt` hoặc `Nhận xét`, mở hộp thoại **`Nhận xét câu trả lời`** với **6 thẻ phân loại lỗi nhanh** (*Không chính xác*, *Thiếu thông tin*, *Không đúng câu hỏi*, *Trích dẫn/nguồn chưa đúng*, *Số liệu sai*, *Khó hiểu, dài dòng*; hoặc bộ 6 thẻ cho soạn thảo: *Sai thể thức*, *Căn cứ chưa đúng*, *Thiếu nội dung*, *Số liệu sai*, *Văn phong chưa phù hợp*, *Không đúng yêu cầu*) kèm ô nhập chi tiết và hiển thị thẻ kết quả đánh giá ngay dưới tin nhắn (`Cán bộ đánh giá: ...`).
4. **Menu Tiện ích Hội thoại trên Sub-header:** Cho phép **`Tải Markdown`** (xuất toàn bộ lịch sử hỏi – đáp ra tệp `.md` có tiêu đề và thời gian xuất), **`Đổi tên cuộc trò chuyện`**, **`Xóa cuộc trò chuyện`**, và nút **`Mở bản thảo`** khi có dự thảo văn bản đính kèm.

### 3.4. Cột 3 — Hai Ngăn Kéo Nghiệp Vụ Mở Động Bên Phải `/ai/hoi-dap`
1. **`ArtifactPanel` — Soạn thảo & Xem trước Trang A4 (`794px`) Ngay Trong Chat:**
   - Khi AI soạn dự thảo (*Công văn*, *Quyết định*, *Thông báo*, *Tờ trình*, *Báo cáo*, *Giấy mời*...), cột phải mở rộng `45%` (`max-w-[720px]`) hoặc phóng toàn màn hình (`Mở rộng toàn màn hình`).
   - Liệt kê rõ `Nguồn đã dùng: «tên tệp»`, dựng trang văn bản chuẩn **chiều rộng A4 `794px` (`official-document`)** tự co giãn mượt theo khung nhìn bằng `ResizeObserver`.
   - Cho phép bấm **`Sửa`** để chỉnh sửa trực tiếp nội dung/bảng biểu và **`Lưu`**, hoặc bấm **`Tải DOCX`** xuất tệp Word chuẩn thể thức ngay lập tức.
2. **`WorkContextPanel` (`Bảng việc`) — Điều Hành Công Việc Không Cần Rời Khung Chat:**
   - Khi câu trả lời AI có gắn thẻ tham chiếu công việc/văn bản đến (`work_refs`), bấm vào thẻ sẽ ghim thanh **`Đang nói về: [Số hiệu — Trích yếu]`** ngay phía trên hộp nhập câu hỏi (để các câu hỏi tiếp theo của cán bộ tự động hiểu ngữ cảnh văn bản đó!) đồng thời mở **`Bảng việc`** ở cột phải (`w-2/5 max-w-[560px]`).
   - Ngay trong `Bảng việc`, cán bộ thực hiện trọn vẹn thao tác nghiệp vụ mà không cần chuyển sang trang khác:
     - Xem & xử lý **`Việc của tôi`** (`Bắt đầu`, `Nộp kết quả` / `Xong phần mình` / `Duyệt kết quả` / `Chốt hoàn thành`, `Trả lại`, `Xin gia hạn`, `Yêu cầu làm lại`, `Giao tiếp trong phòng`),
     - Xem danh sách **`Văn bản trả lời`** (nối sang `/van-ban/di/:id`),
     - Xem toàn bộ **`Các việc của văn bản`** kèm người chủ trì và đếm ngược hạn xử lý (`quá N ngày` / `hạn hôm nay` / `còn N ngày`).

---

## 4. Phân Tích Nghiệp Vụ Các Phân Hệ Liên Thông Trên Toàn Nền Tảng

### 4.1. Sổ tay AI (`/ai/so-tay`) & Kho dữ liệu nội bộ (`/admin/ai/kho-du-lieu-noi-bo/*`)
- **Sổ tay AI (`NotebookLM` công vụ):** Tái sử dụng chính nhân `ChatShell` nhưng gắn `sidePane = "Nguồn"` (trên mobile có thanh chuyển tab `Nguồn` | `Hỏi đáp`), câu chào đổi thành tên sổ tay + *"Hỏi bất cứ điều gì về các tài liệu trong sổ tay này."*, hộp nhập nhắc *"Hỏi về tài liệu trong sổ tay, đính kèm mẫu nếu cần…"* và **4 thẻ nghiên cứu chuyên biệt**:
  1. *Tóm tắt tài liệu* — Tóm tắt nội dung chính của các tài liệu trong sổ tay này.
  2. *Câu hỏi thường gặp* — Lập danh sách câu hỏi thường gặp kèm trả lời dựa trên các tài liệu trong sổ tay.
  3. *Dòng thời gian* — Lập dòng thời gian các mốc, sự kiện và thời hạn nêu trong các tài liệu.
  4. *Việc cần làm* — Liệt kê các nhiệm vụ, đơn vị thực hiện và thời hạn được giao trong các tài liệu.
- **Trung tâm dữ liệu & Rà soát dữ liệu:** Quản lý cây thư mục tài liệu nội bộ, kho bảng biểu, trạng thái hiệu lực (`con_hieu_luc` / `het_hieu_luc`) và quy trình đề nghị cập nhật – phê duyệt thay thế văn bản hết hiệu lực để đảm bảo AI không bao giờ viện dẫn căn cứ pháp lý đã hết hiệu lực.

### 4.2. Chu trình Văn bản đến – Phân công 4 Tầng – Công việc (`/van-ban/den`, `/van-ban/cong-viec`)
`phuongchoquan.ivier.vn` mô hình hóa sát thực tế quy chế văn thư – điều hành tại UBND phường, xã:
1. **Tầng 1 — Văn thư vào sổ (`/van-ban/den/tao`):** Tải tệp văn bản chính + phụ lục, AI bóc tách Số hiệu, Cơ quan ban hành, Loại văn bản, Ngày văn bản, Ngày đến, Trích yếu, Độ khẩn, Độ mật; nếu tệp có độ mật cần xác nhận `aiUseConfirmed` trước khi cho phép AI xử lý. Văn bản mới vào trạng thái `CHO_TRINH`.
2. **Tầng 2 — Trình Lãnh đạo & Gợi ý Lãnh đạo phụ trách:** AI phân tích lĩnh vực văn bản để gợi ý đúng Chủ tịch / Phó Chủ tịch phụ trách khối (`fetchSubmissionSuggestion`, kèm lý do phân tích).
3. **Tầng 3 — Lãnh đạo giao việc (`AssignWorkPanel`):** Lãnh đạo giao phòng/người chủ trì, người phối hợp, hạn xử lý hoặc đánh dấu *Để biết*.
4. **Tầng 4 — Trưởng phòng giao tiếp chuyên viên trong phòng (`DelegateTaskForm`):**
   - AI gợi ý **`Đề xuất chuyên viên chủ trì: [Họ tên] · đúng lĩnh vực · N việc đang mở`**.
   - Chọn 1 `Cán bộ chủ trì` (`CHU_TRI`) + nhiều `Phối hợp` (`PHOI_HOP`), đặt **`Hạn nội bộ`** (có gợi ý hạn sớm hơn hạn gốc để Trưởng phòng kịp duyệt, đồng thời **chặn cứng lỗi nếu `Hạn nội bộ > Hạn được giao`**).
5. **Xử lý ngoại lệ thực tế (`HolderActions`, `ExtensionRequests`, `RedoButton`):**
   - **Xin gia hạn (`Xin gia hạn`):** Cán bộ chọn `Hạn mới` + `Lý do xin gia hạn` -> hiển thị thẻ vàng cho người giao bấm **`Đồng ý`** hoặc **`Từ chối`** (kèm lý do từ chối, giữ nguyên hạn cũ).
   - **Trả lại (`Trả lại`):** Khi giao nhầm thẩm quyền/lĩnh vực, người nhận trả lại kèm lý do bắt buộc để người giao phân công lại (`GIAO_LAI`).
   - **Duyệt nhiều cấp & Yêu cầu làm lại:** Chuyên viên bấm `Nộp kết quả` (`CHO_DUYET`) -> Trưởng phòng bấm `Duyệt và nộp kết quả` hoặc Lãnh đạo bấm `Duyệt kết quả` / `Chốt hoàn thành`; nếu chưa đạt thì bấm **`Yêu cầu [Tên cán bộ] làm lại`** kèm các điểm cần sửa (*"Lần nộp cuối quyết định đúng hay trễ hạn"*).
6. **Sắp xếp 11 nhóm ưu tiên thông minh tại `/van-ban/cong-viec`:** Tự động gom danh sách việc theo thứ tự ưu tiên hành động: `Đề nghị gia hạn` → `Chờ giao việc` → `Chờ trình` → `Cần duyệt` → `Chờ giao tiếp trong phòng` → `Quá hạn` → `Hạn hôm nay` → `Tuần này (≤7 ngày)` → `Sắp tới` → `Đã nộp chờ duyệt` → `Đã xong`.

### 4.3. Soạn thảo Văn bản, Mẫu Giải quyết Khiếu nại & Sổ Văn bản đi (`/van-ban/soan-thao`, `/van-ban/di`)
- **Kho 26+ loại hình & biểu mẫu pháp lý:** Ngoài 15 loại văn bản hành chính thông dụng theo Nghị định `30/2020/NĐ-CP` (*Công văn, Quyết định, Thông báo, Tờ trình, Báo cáo, Giấy mời, Kế hoạch, Biên bản, Chương trình, Công điện, Hướng dẫn, Quy chế, Quy định, Phương án, Giấy giới thiệu*), hệ thống tích hợp trọn bộ **Biểu mẫu Giải quyết Khiếu nại chuẩn Nghị định `124/2020/NĐ-CP`** rất thiết thực ở cấp phường/xã (*Mẫu 01 Đơn khiếu nại*, *Mẫu 02 Giấy ủy quyền*, *Mẫu 03 Thông báo thụ lý*, *Mẫu 04 Thông báo không thụ lý*, *Mẫu 05 Quyết định xác minh*, *Mẫu 06 Biên bản làm việc xác minh*, *Mẫu 07 Đề nghị cung cấp thông tin*, *Mẫu 08 Biên bản giao nhận tài liệu*, *Mẫu 09 Quyết định trưng cầu giám định*, *Mẫu 10 Đề nghị gửi kết quả giám định*, *Mẫu 11 Quyết định tạm đình chỉ*, *Mẫu 12 Quyết định hủy bỏ tạm đình chỉ*, *Mẫu 13 Báo cáo kết quả xác minh*, *Mẫu 14 Biên bản đối thoại*, *Mẫu 15 Quyết định giải quyết khiếu nại lần đầu*).
- **Vòng đời Văn bản đi (`/van-ban/di/:id`):**
  - Tính năng **`AI Tóm tắt chờ ký`** (`/ai-tom-tat-cho-ky`): Tóm tắt nhanh bối cảnh, căn cứ, nội dung cốt lõi và tác động để Lãnh đạo rà soát trước khi ký duyệt.
  - Đầy đủ hành động: `Lãnh đạo duyệt`, `Trả lại` (nêu lý do sửa), `Cấp số & phát hành`, `Liên kết văn bản đến / công việc`, `Lưu trữ`, `Thu hồi` (nêu lý do), cùng khung **`Bình luận trao đổi`** và **`Lịch sử xử lý`** xuyên suốt cả Văn bản đến lẫn Văn bản đi.

---

## 5. Bảng Đối Chiếu Khoảng Cách (`Gap Matrix`) Với Codebase Local `UBND-AI-Support`

Kho mã nguồn `UBND-AI-Support` hiện tại đã hoàn thiện vững chắc khung 18 phân hệ, thiết kế nền sáng `#004B8F`, thể thức đa cơ quan (`UBND` / `Đảng ủy` / `UBMTTQ`), Sổ tay AI, cấp số văn bản đi chống trùng và kiểm thử tự động. Tuy nhiên, khi đối chiếu chi tiết từng tính năng – nghiệp vụ – giao diện với bản thực tế `phuongchoquan.ivier.vn`, có **8 khoảng cách cốt lõi** cần nâng cấp để đạt độ tương đương sản phẩm:

| Mã Gap | Hạng mục Tính năng / Nghiệp vụ / Giao diện | Thực tế trên `phuongchoquan.ivier.vn` | Hiện trạng tại `UBND-AI-Support` | Mức ưu tiên |
| :---: | :--- | :--- | :--- | :---: |
| **G1** | **Thẻ công việc động theo 5 vai trò tại `/ai/hoi-dap`** | 11 định nghĩa thẻ × 5 bộ vai trò (`leader`, `office`, `department`, `clerk`, `staff`) + tự động đôn thẻ có `count > 0` thế chỗ thẻ `0` + huy hiệu đỏ `urgent` khi quá hạn. | `get_live_task_cards` chỉ trả cố định 4 thẻ của Chuyên viên cho mọi vai trò, chưa có cờ `urgent` quá hạn và chưa tự đôn thẻ việc chờ trình/chờ duyệt. | **Cao (P0)** |
| **G2** | **Lịch sử 5 mốc thời gian, Đổi tên inline & Xuất `.md`** | Nhóm `Hôm nay`, `Hôm qua`, `7 ngày qua`, `30 ngày qua`, `Cũ hơn`; dòng `"Bắt đầu DD-MM HH:mm"`; đổi tên trực tiếp trên dòng; menu Sub-header có **`Tải Markdown`**. | Chỉ có 3 nhóm (`HÔM NAY`, `7 NGÀY QUA`, `CŨ HƠN`), đổi tên bằng `window.prompt`, thiếu xuất hội thoại ra `.md`. | **Cao (P1)** |
| **G3** | **Cách ly Tệp có dấu `MẬT` (`HELD`) & Cảnh báo OCR/Độ dài** | Tự động cách ly tệp `MẬT` (`HELD` — AI chưa đọc), yêu cầu xác nhận qua `AlertDialog` (*"Sử dụng tệp có dấu MẬT?"*) hoặc `Bỏ tệp`; cảnh báo scan mờ `0 ký tự` & tệp `>150k ký tự`; dán tệp từ Clipboard (`onPaste`). | Chưa có trạng thái cách ly `HELD` kèm hộp thoại phê duyệt sử dụng cho AI; chưa hỗ trợ dán tệp `onPaste` vào ô chat. | **Cao (P0)** |
| **G4** | **Hộp thoại Nhận xét 6 Thẻ Lỗi, Khối `cach-tinh` & Stream/Dừng** | `MessageCommentDialog` với 6 thẻ lỗi nhanh (`QA_COMMENT_TAGS` / `DRAFT_COMMENT_TAGS`) + banner `Cán bộ đánh giá`; tách khối ```` ```cach-tinh ````; streaming câu trả lời có nút `Dừng tạo phản hồi` & hộp `Quá trình suy luận`. | Góp ý chỉ là 1 ô input thô inline không có thẻ phân loại lỗi; chưa render khối `cach-tinh`; gửi tin chờ JSON đồng bộ chưa có nút `Dừng tạo phản hồi`. | **Cao (P0)** |
| **G5** | **Khung 3 Cột tại `/ai/hoi-dap`: `ArtifactPanel` A4 `794px` & `WorkContextPanel` (`Bảng việc`)** | Soạn dự thảo mở ngay `ArtifactPanel` A4 `794px` bên phải (Sửa, Lưu, Tải DOCX, Toàn màn hình); bấm việc tham chiếu ghim thanh `Đang nói về:` + mở `Bảng việc` xử lý ngay trong chat. | Chưa có cột thứ 3 bên phải trong `/ai/hoi-dap` (phải rời sang trang `/van-ban/soan-thao` hoặc `/van-ban/cong-viec`). | **Cao (P0)** |
| **G6** | **Giao tiếp trong phòng (`Hạn nội bộ`), Xin gia hạn, Trả lại & Yêu cầu làm lại** | Đầy đủ luồng Trưởng phòng giao tiếp (`CHU_TRI` + `PHOI_HOP`, kiểm tra `Hạn nội bộ <= Hạn gốc`, AI gợi ý người xử lý), Cán bộ `Xin gia hạn` (`Đồng ý`/`Từ chối`), `Trả lại` và `Yêu cầu làm lại`. | Mới có chuyển trạng thái đơn giản (`dang_xu_ly` -> `cho_duyet` -> `da_xong`), thiếu quy trình Xin gia hạn, Trả lại, Yêu cầu làm lại và kiểm tra Hạn nội bộ. | **Cao (P1)** |
| **G7** | **Văn bản đi `AI Tóm tắt chờ ký`, Trả lại/Thu hồi/Lưu trữ & Bình luận – Lịch sử** | Có thẻ `AI Tóm tắt chờ ký` cho Lãnh đạo, nút `Lãnh đạo duyệt`, `Trả lại`, `Lưu trữ`, `Thu hồi` kèm lý do, và tab/khối `Bình luận` + `Lịch sử` trên chi tiết VB đến/đi. | Chi tiết VB đi mới có cấp số phát hành cơ bản; thiếu `AI Tóm tắt chờ ký`, thiếu `Bình luận` và `Dòng thời gian lịch sử` trên chi tiết văn bản. | **Trung bình – Cao (P1)** |
| **G8** | **Bộ Biểu mẫu Khiếu nại Nghị định `124/2020/NĐ-CP` & Thông báo SSE** | Tích hợp các biểu mẫu giải quyết khiếu nại cấp cơ sở (Thụ lý, Xác minh, Đối thoại, Quyết định giải quyết KN lần đầu) và luồng SSE thông báo đẩy + Toast. | Mới có 15 mẫu hành chính NĐ30, thiếu bộ mẫu giải quyết khiếu nại NĐ 124/2020 và luồng SSE thông báo thời gian thực. | **Trung bình (P2)** |

---

## 6. Quyết Định Kiến Trúc & Phân Rã Kế Hoạch Triển Khai

### 6.1. Các phương án kỹ thuật đã cân nhắc
1. **Phương án Đề xuất (Chọn):** *Giữ nguyên nền tảng kiến trúc sạch hiện hữu của `UBND-AI-Support` (React Router v8.5 SSR + FastAPI + Multi-Tenant SQLite WAL) và triển khai nâng cấp khép kín cả 8 khoảng cách (`G1`–`G8`) qua **2 Kế hoạch Triển khai (`Implementation Plans`) độc lập theo phân hệ**, đảm bảo tương thích ngược 100% với toàn bộ kiểm thử hiện có.*
   - **Plan 1 (`docs/superpowers/plans/2026-11-30-plan-1-ai-hoi-dap-3pane-parity.md`):** Nâng cấp toàn diện **Không gian `/ai/hoi-dap` 3 Cột** — giải quyết trọn vẹn **`G1`, `G2`, `G3`, `G4`, `G5`** (11 thẻ công việc động 5 vai trò, lịch sử 5 mốc + xuất `.md` + đổi tên inline, cách ly tệp `MẬT` `HELD` + dán tệp clipboard, SSE streaming + nút hủy + khối suy luận/`cach-tinh` + hộp thoại nhận xét 6 thẻ lỗi, `ArtifactPanel` A4 `794px` & `WorkContextPanel` `Bảng việc` ngay trong chat).
   - **Plan 2 (`docs/superpowers/plans/2026-11-30-plan-2-clerical-delegation-extensions-and-templates.md`):** Nâng cấp **Nghiệp vụ Điều hành Văn bản – Công việc Chuyên sâu & Mẫu Khiếu nại** — giải quyết trọn vẹn **`G6`, `G7`, `G8`** (Giao tiếp trong phòng có AI gợi ý & khóa `Hạn nội bộ <= Hạn gốc`, Xin gia hạn / Trả lại / Yêu cầu làm lại, Văn bản đi `AI Tóm tắt chờ ký` + Duyệt/Trả lại/Lưu trữ/Thu hồi, Bình luận & Lịch sử văn bản, Bộ mẫu Giải quyết Khiếu nại NĐ `124/2020/NĐ-CP` và SSE Thông báo thời gian thực).
2. **Phương án Loại bỏ 1:** *Chuyển đổi toàn bộ Frontend từ React Router v8.5 sang Next.js App Router chỉ để giống framework build của `phuongchoquan.ivier.vn`.* Loại bỏ vì tốn chi phí viết lại toàn bộ 18 route, phá vỡ pipeline CI/CD và tách kho `ubnd-ai-frontend` / `ubnd-ai-backend` đang chạy ổn định mà không mang lại thêm giá trị nghiệp vụ cho cán bộ.
3. **Phương án Loại bỏ 2:** *Dồn cả 8 khoảng cách của 2 phân hệ lớn vào một kế hoạch duy nhất.* Loại bỏ theo nguyên tắc tách phân hệ độc lập (`Scope Check`), giúp từng đợt triển khai có thể kiểm thử, nghiệm thu và đưa lên môi trường chạy thật an toàn.

### 6.2. Ràng buộc kỹ thuật & pháp lý bất biến
- Bảo toàn 100% các bài kiểm thử Backend & Frontend hiện hữu, cơ chế cô lập đa đơn vị (`tenant_slug`) và phân quyền đa cơ quan (`UBND`, `DU`, `UBMTTQ`).
- Mọi thao tác tải tệp tiếp tục đi qua `read_upload_bounded` chống tràn bộ nhớ; tệp mang dấu `MẬT` / `TỐI MẬT` bắt buộc ở trạng thái cách ly `held` cho tới khi người dùng xác nhận tường minh (ghi nhận vào `audit_logs`).
- Tuân thủ nghiêm chuẩn giao diện Chính quyền số: không dùng `transition-all`, không dùng dấu ba chấm ASCII `...` trong chuỗi hiển thị UI (dùng `…`), mọi nút chỉ có icon đều có `aria-label`, bộ đếm số liệu dùng `tabular-nums`, và đồng bộ sạch sang hai kho độc lập khi phát hành.
