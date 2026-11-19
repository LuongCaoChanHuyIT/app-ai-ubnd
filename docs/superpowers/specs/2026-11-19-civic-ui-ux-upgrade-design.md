# Nâng Cấp Toàn Diện Giao Diện UI/UX "Hành Chính Công Chuẩn Mực" — Design Spec

## 1. Intent, Audience & Primary Job (`frontend-design` & `theme-factory`)
- **Subject Matter:** Bộ Trợ lý AI Điều hành Hành chính Công cấp Xã, Phường Việt Nam (7 phân hệ nghiệp vụ M01–M07 theo Nghị định `30/2020/NĐ-CP`).
- **Audience:** Lãnh đạo UBND cấp xã/phường (Chủ tịch, Phó Chủ tịch) và công chức 4 phòng chuyên môn (`VP`, `KT`, `VHXH`, `NNMT`) làm việc liên tục nhiều giờ với văn bản quy phạm, hồ sơ địa chính – hộ tịch và tiến độ nhiệm vụ.
- **Primary Job:** Mang lại diện mạo **trang nghiêm, sắc nét, chuẩn mực nhà nước hiện đại** — loại bỏ hoàn toàn cảm giác giao diện SaaS AI đại trà (`bg-blue-600` chói, nhãn ALL-CAPS rải rác, thẻ bo tròn đồng phục), tối ưu khả năng đọc dấu tiếng Việt, hỗ trợ bàn phím/trình đọc màn hình chuẩn WCAG AA và tốc độ hiển thị LCP nhanh.

## 2. Skill Mapping Across the User's Skill Suite
- **Áp dụng trực tiếp vào Web App (`React 19.3` + `React Router v8.5` + `Tailwind v4` + `shadcn/ui`):**
  1. `frontend-design` & `theme-factory`: Định hình bảng màu **Sovereign Navy – Civic Cobalt – Lacquer Bronze – Archival Paper**, hệ chữ tiếng Việt `Be Vietnam Pro` + `Noto Serif` (cho trang giấy văn bản NĐ30), và huy hiệu `CivicCrest` SVG.
  2. `web-design-guidelines` & `a11y-debugging`: Skip-link `#main-workspace`, `aria-label` cho mọi nút chỉ có icon, `aria-current="page"` trên thanh điều hướng, `aria-hidden="true"` trên icon trang trí, `aria-live="polite"` cho thông báo bất đồng bộ, `spellCheck={false}` cho email/mã hiệu/URL, dấu ba chấm chuẩn `…`, `tabular-nums` cho mọi con số thống kê/điểm kiểm định, vùng chạm tối thiểu `44px` trên di động, và `ErrorBoundary` tiếng Việt.
  3. `vercel-react-view-transitions`: Tận dụng `<ViewTransition>` có sẵn trong React `19.3` kết hợp `<Link viewTransition>` của React Router và `@media (prefers-reduced-motion: reduce)` để chuyển trang mượt, trượt thanh chỉ báo phân hệ đang mở và hiển thị kết quả AI có chiều sâu không làm giật khung sidebar.
  4. `vercel-composition-patterns` & `web-artifacts-builder`: Xây dựng bộ Compound Components (`ModuleSurface`, `DocumentPaperSheet`, `CivicCrest`) thay cho việc lặp lại thẻ HTML và truyền nhiều boolean props.
  5. `debug-optimize-lcp` & `webapp-testing`: Gỡ bỏ xung đột nạp kép `@fontsource-variable/geist` + Google `Inter`, tối ưu tải font `display=swap`, đặt `<meta name="theme-color">`, và kiểm chứng giao diện thực tế trên trình duyệt (Desktop `1440×900` & Mobile `390×844`).
- **Ghi chú phạm vi với các skill chuyên biệt ngoài Web App:** `vercel-react-native-skills` (dành cho mobile native Expo), `canvas-design` (ấn phẩm `.png`/`.pdf` tĩnh), `algorithmic-art` (`p5.js` generative canvas) và `generative_ui` (widget HTML nhúng khung chat) không cài thêm thư viện thừa vào bundle Production để bảo vệ LCP; tinh thần đồ họa hành chính được chắt lọc vào huy hiệu vector `CivicCrest` và mẫu giấy văn bản `DocumentPaperSheet` chuẩn Nghị định 30.

## 3. Visual Token System & Layout (`frontend-design` Pass 1 & Self-Critique)
- **Color Palette (5 core hex tokens):**
  1. **Sovereign Navy (`#0C1E35`)** — Nền thanh điều hướng điều hành & thanh trạng thái thể chế.
  2. **Civic Cobalt (`#1B4D89`, hover `#153E70`)** — Màu hành động chính, đạt tương phản `>7.5:1` (WCAG AAA) với chữ trắng.
  3. **Lacquer Bronze (`#B45309` / viền nhấn `#D97706`)** — Điểm nhấn duy nhất mang bản sắc con dấu/quốc huy hành chính Việt Nam (dùng tiết chế ở huy hiệu `CivicCrest`, đường kẻ đầu tờ văn bản NĐ30 và huy hiệu Chủ sở hữu).
  4. **Archival Paper (`#F6F7F9` nền bàn làm việc, `#FFFFFF` mặt thẻ hồ sơ, `#FCFBF7` mặt giấy A4 soạn thảo NĐ30)** — Phân tách rõ vùng điều khiển và tờ văn bản hành chính.
  5. **Ink Slate (`#0F172A` mực chính, `#475569` mực phụ, `#CBD5E1` đường kẻ biên)** — Đảm bảo độ tương phản chữ phụ luôn `>= 4.6:1`.
- **Typography:**
  - `--font-sans`: `"Be Vietnam Pro"`, hệ dấu tiếng Việt thoáng, rõ nét ở cỡ `13px–16px`.
  - `--font-serif`: `"Noto Serif"`, `"Times New Roman"`, dùng riêng trong tờ xem trước văn bản hành chính (`DocumentPaperSheet`) tại Mô-đun 03 & hộp đọc toàn văn Mô-đun 04.
- **ASCII Layout Wireframe (Left-aligned executive hierarchy):**
  ```text
  +--------------------+--------------------------------------------------------+
  | [Crest] Trợ lý AI  | [SkipLink] Đơn vị: UBND xã, phường   [Tải tệp] [Soạn]  |
  | UBND xã, phường    +--------------------------------------------------------+
  | [Đơn vị vận hành]  | Tiêu đề Phân hệ (Sentence case, rõ vai trò)  [Metrics] |
  | [Phòng chuyên môn] |--------------------------------------------------------|
  |                    | +------------------------+ +-------------------------+ |
  | > Tư vấn công việc | | Khung cấu hình / Nhập  | | Tờ văn bản A4 NĐ30      | |
  |   Kiến thức mở rộng| | (Label rõ, focus nét)  | | Quốc hiệu - Tiêu ngữ    | |
  |   Soạn thảo & KT   | +------------------------+ | Nội dung Noto Serif     | |
  |   Nguồn văn bản    |                            | Chữ ký & Nơi nhận       | |
  |   Tải & xử lý tệp  |                            +-------------------------+ |
  |   Điều hành việc   +--------------------------------------------------------+
  | [Tài khoản RBAC]   | Nguyên tắc sử dụng: AI là công cụ hỗ trợ nghiệp vụ…    |
  +--------------------+--------------------------------------------------------+
  ```

## 4. Goals, Non-Goals & Anti-Goals
- **Goals:** Nâng cấp đồng bộ `app.css`, `root.tsx`, `WorkspaceShell`, `/hello-check` và toàn bộ 7 phân hệ `M01`–`M07`; giữ nguyên 100% logic nghiệp vụ, API contracts và các test hiện hữu; bổ sung bộ test kiểm định chuẩn Web Interface Guidelines & Accessibility; cập nhật lên repo và bản Production Vercel.
- **Non-Goals:** Không thay đổi schema cơ sở dữ liệu hay API Backend.
- **Anti-Goals:** Không dùng `transition: all`, không dùng `outline-none` thiếu `focus-visible:ring`, không thêm thư viện nặng làm chậm LCP, không vi phạm `prefers-reduced-motion`.

