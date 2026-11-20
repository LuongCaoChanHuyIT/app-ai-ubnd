# Thiết kế Nâng cấp v1.2: Đăng nhập Xác thực, Phân quyền Chức năng Chi tiết, Xem Văn bản Trực tiếp & Tìm kiếm Tiếng Việt Không Dấu

**Ngày lập:** 2026-11-20  
**Trạng thái:** Sẵn sàng triển khai  
**Phạm vi:** Backend FastAPI (`backend/`) + Frontend React Router v7 SSR (`app/`) + Kiểm thử tự động & Đồng bộ CI/CD (`Render` + `Vercel`)

---

## 1. Mục tiêu

Nâng cấp Hệ thống Trợ lý AI Hành chính Cấp Xã, Phường trên 4 trụ cột nghiệp vụ cốt lõi mà vẫn bảo toàn 100% kiến trúc Zero-Trust đa đơn vị (`Multi-Tenant`), bảo mật phiên RAM (`M01`/`M05`), chuẩn thẩm mỹ **Hành Chính Công Chuẩn Mực** và luồng CI/CD tự động hiện hữu:

1. **Đăng nhập xác thực (`/dang-nhap` & phiên ký số HMAC):** Cán bộ đăng nhập bằng email + mật khẩu (`PBKDF2-HMAC-SHA256`) theo đơn vị UBND xã/phường, nhận token phiên ký số `HMAC-SHA256` (`ubnd_auth_token`), có nút đăng xuất và danh sách tài khoản mẫu một chạm phục vụ đánh giá nhanh.
2. **Phân quyền sâu theo chức năng (`Granular Functional RBAC`):** Tách bạch rõ vai trò quản trị hệ thống (`owner`) với các quyền nghiệp vụ độc lập gán riêng cho từng công chức (`officer`):
   - `can_manage_docs`: Quản lý Kho văn bản chính thức (thêm, cập nhật nguồn, đính kèm tệp gốc, xóa văn bản Trung ương/Địa phương tại `M04`).
   - `can_approve_doc_requests`: Xem toàn bộ và phê duyệt/từ chối Đề nghị cập nhật văn bản tại `M04`.
   - `can_manage_tasks`: Tạo nhiệm vụ mới và phát lệnh đôn đốc/nhắc việc tại `M06` (khi tắt, cán bộ chỉ xem và cập nhật tiến độ công việc được giao).
   - `private_repo_access`: Truy cập và nạp tài liệu vào Kho dữ liệu riêng của phòng chuyên môn (`M04`, `M01`).
3. **Xem văn bản & tệp tải lên trực tiếp (`Direct Document & File Viewer`):**
   - Xem trực tiếp tệp đã tải lên trong phiên làm việc (`M01`, `M05`) và tệp gốc đính kèm văn bản chính thức (`M04`): hiển thị PDF trực tiếp ngay trong trình duyệt (`<iframe>` qua `Blob URL` có xác thực), hiển thị nội dung định dạng chuẩn cho `.docx`, `.md`, `.txt`, `.csv`, `.json`, kèm nút tải tệp gốc.
   - Bổ sung trường dẫn nguồn chính thống (`source_url`) và tệp đính kèm (`attachment_*`) cho văn bản trong `M04`; bấm vào trích dẫn pháp lý tại `M01` hoặc nút **Xem trực tiếp** tại `M04` mở hộp thoại xem toàn văn kèm liên kết **Mở nguồn văn bản gốc**.
4. **Tìm kiếm tiếng Việt không dấu (`Accent-Insensitive Vietnamese Search`):** Hỗ trợ tra cứu không dấu (bao gồm `đ/Đ -> d`) hoặc gõ lẫn có dấu/không dấu trên `M04`, bộ máy RAG pháp lý `M01`/`M03` (`legal_kb.py`) và bộ lọc nhanh tại `M06`/`M07`, đồng thời chặn nhiễu từ đơn âm tiết không dấu (`"bo"`, `"pho"`, `"ban"`) để câu hỏi ngoài lề vẫn trả về `0` kết quả giả.

---

## 2. Thiết kế Kiến trúc & Giao diện Dữ liệu

### 2.1. Di trú Cơ sở dữ liệu Tự động (`backend/db.py`)
Hàm `init_db()` bổ sung cơ chế kiểm tra `PRAGMA table_info(...)` và chạy `ALTER TABLE ... ADD COLUMN` an toàn (idempotent) cho mọi SQLite DB hiện hữu và DB nhân bản (`tenants/*.db`):

- **Bảng `users_rbac`:**
  - `password_hash TEXT NOT NULL DEFAULT ''` — lưu chuỗi băm `pbkdf2_sha256$120000$<salt_hex>$<dk_hex>`. Các bản ghi cũ có `password_hash = ''` được tự động khởi tạo mật khẩu mặc định phục vụ demo (`UBND_DEMO_PASSWORD`, mặc định `Ubnd@2026`).
  - `can_manage_docs INTEGER NOT NULL DEFAULT 0`
  - `can_approve_doc_requests INTEGER NOT NULL DEFAULT 0`
  - `can_manage_tasks INTEGER NOT NULL DEFAULT 1`
  - **Cấu hình tài khoản mẫu mặc định:**
    - `tsh.co@tshorg.vn` (`owner`, `VP`): Toàn quyền (`1, 1, 1, 1`).
    - `canbo.vp@ubnd.vn` (`officer`, `VP` — Văn phòng/Văn thư): Có quyền riêng quản lý kho văn bản & duyệt đề nghị (`private_repo_access=1, can_manage_docs=1, can_approve_doc_requests=1, can_manage_tasks=1`).
    - `canbo.kt@ubnd.vn` (`officer`, `KT`): Chuẩn chuyên viên nghiệp vụ (`private_repo_access=1, can_manage_docs=0, can_approve_doc_requests=0, can_manage_tasks=1`).
    - `canbo.vhxh@ubnd.vn` (`officer`, `VHXH`): Chuyên viên thực thi, không giao việc mới (`private_repo_access=1, can_manage_docs=0, can_approve_doc_requests=0, can_manage_tasks=0`).
    - `canbo.nnmt@ubnd.vn` (`officer`, `NNMT`): Giới hạn kho riêng (`private_repo_access=0, can_manage_docs=0, can_approve_doc_requests=0, can_manage_tasks=1`).
- **Bảng `official_documents`:**
  - `source_url TEXT NOT NULL DEFAULT ''` — chỉ chấp nhận chuỗi rỗng hoặc URL `http://` / `https://`. Văn bản mẫu chưa có `source_url` được điền tự động URL tra cứu theo số hiệu trên Cổng CSDL Quốc gia về VBQPPL (`https://vbpl.vn/...`).
  - `attachment_filename TEXT NOT NULL DEFAULT ''`
  - `attachment_mime TEXT NOT NULL DEFAULT ''`
  - `attachment_size INTEGER NOT NULL DEFAULT 0`
  - `attachment_blob BLOB` — không bao giờ trả trực tiếp trường `BLOB` trong JSON danh sách/chi tiết; chỉ trả cờ `has_attachment: bool` và stream nhị phân qua endpoint riêng.

### 2.2. Xác thực Đăng nhập & Tương thích Ngược (`backend/auth.py` & `backend/routers/auth_router.py`)
- **Token ký số:** `create_auth_token(email: str, ttl_seconds: int = 604800) -> str` ký `HMAC-SHA256` bằng `UBND_AUTH_SECRET` trên payload `{"sub": email, "exp": unix_ts}`.
- **API xác thực (`/api/auth/*`):**
  - `GET /api/auth/accounts?tenant_slug=...`: Trả danh sách đơn vị (`available_tenants`) và gợi ý tài khoản mẫu (không lộ `password_hash`).
  - `POST /api/auth/login`: Kiểm tra mật khẩu `PBKDF2`, kiểm tra `active == 1`, cấp `token`, thiết lập cookie `ubnd_auth_token`, `ubnd_actor_email`, `ubnd_tenant_slug`, ghi nhật ký `USER_LOGIN`.
  - `POST /api/auth/logout`: Xóa cookie `ubnd_auth_token`, ghi nhật ký `USER_LOGOUT`.
  - `GET /api/auth/me`: Trả thông tin người dùng hiện tại + toàn bộ cờ phân quyền thực tế.
- **Thứ tự xác thực trong `get_actor()`:**
  1. Header `CF-Access-Authenticated-User-Email` (nếu `UBND_TRUST_CF_ACCESS=1`).
  2. Header `Authorization: Bearer <token>`, `X-Auth-Token`, hoặc cookie `ubnd_auth_token` -> **bắt buộc** xác minh chữ ký HMAC, hạn `exp`, và trạng thái `active == 1` trong DB của đơn vị đang chọn; nếu token bị sửa đổi/hết hạn/khóa tài khoản thì lập tức trả `401`/`403` (tuyệt đối không fallback sang header cũ).
  3. Header `X-Actor-Email` / cookie `ubnd_actor_email` chỉ được chấp nhận khi biến môi trường `UBND_REQUIRE_AUTH_TOKEN != "1"` nhằm giữ tương thích 100% cho 70 kiểm thử tích hợp hiện có và script kiểm tra nhanh, trong khi giao diện SSR (`workspace-layout.tsx`) bắt buộc có `ubnd_auth_token` mới cho vào không gian làm việc (chưa đăng nhập tự động chuyển hướng `/dang-nhap`).

### 2.3. Ma trận Thực thi Phân quyền Sâu
- **`ActorContext` (`backend/auth.py`):** Bổ sung thuộc tính `can_manage_docs`, `can_approve_doc_requests`, `can_manage_tasks`, `private_repo_access` (nếu `role == "owner"` thì cả 4 cờ luôn là `True`).
- **Bảo vệ an toàn quản trị (`M07`):**
  - `POST /api/m07/users` và `PATCH /api/m07/users/{id}` cho phép Chủ sở hữu cấu hình chi tiết 4 cờ quyền, đổi vai trò `role`, khóa/mở khóa `active`, và đặt/đặt lại mật khẩu (`password` / `new_password`, tối thiểu 6 ký tự).
  - Chặn tự khóa hoặc tự hạ quyền (`400 Bad Request`) khi Chủ sở hữu thao tác khóa/hạ quyền chính tài khoản đang đăng nhập hoặc Chủ sở hữu hoạt động cuối cùng của đơn vị.
- **Thực thi trên `M04` & `M06`:**
  - `POST /api/m04/documents` (tầng `trung_uong`/`dia_phuong`), `PATCH /api/m04/documents/{id}`, `DELETE /api/m04/documents/{id}`, `POST /api/m04/documents/{id}/attachment`: yêu cầu `actor.can_manage_docs` (hoặc quyền kho riêng hợp lệ nếu văn bản thuộc `kho_rieng`).
  - `GET /api/m04/update-requests` (xem toàn cơ quan) và `PATCH /api/m04/update-requests/{id}/review`: yêu cầu `actor.can_approve_doc_requests`.
  - `POST /api/m06/tasks` và `PATCH /api/m06/tasks/{id}` khi `remind=True`: yêu cầu `actor.can_manage_tasks`. Cập nhật `progress`/`status` công việc phòng mình vẫn mở cho công chức cùng phòng.

### 2.4. Xem Văn bản & Tệp Trực tiếp (`M01`, `M04`, `M05`)
- **Lưu trữ nhị phân phiên RAM (`EphemeralSessionStore`):** Lưu thêm `raw_bytes` + `mime_type` trong từ điển RAM tách biệt `_blobs`, xóa sạch hoàn toàn khi gọi `wipe()` (`DELETE /api/sessions/{session_id}`).
- **Streaming nhị phân có kiểm soát quyền:**
  - `GET /api/m05/sessions/{session_id}/files/{file_id}/raw?department_id=...`: kiểm tra `get_actor` + `enforce_dept_scope` + khóa phiên tổ hợp `(tenant, dept, email, session_id)`.
  - `GET /api/m04/documents/{doc_id}` và `GET /api/m04/documents/{doc_id}/file`: kiểm tra `get_actor`; nếu văn bản thuộc `kho_rieng`, kiểm tra `enforce_dept_scope` + `can_access_private_docs`.
- **Component `<DirectDocumentViewerDialog>` (`app/app/components/workspace/document-viewer-dialog.tsx`):**
  - Tải nhị phân bằng `fetchBinaryBlob` (gửi kèm `Authorization: Bearer` + `X-Tenant-Slug`) -> tạo `URL.createObjectURL(blob)` để nhúng `<iframe title=...>` xem PDF trực tiếp ổn định ngay cả khi Frontend (`Vercel`) và Backend (`Render`) khác domain, tự động `URL.revokeObjectURL` khi đóng hộp thoại.
  - Hỗ trợ chuyển tab **Tệp gốc (PDF)** / **Nội dung văn bản** / **Văn bản trích xuất AI**, nút **Tải tệp gốc**, và nút **Mở nguồn văn bản gốc ↗** (`source_url` kiểm tra giao thức `^https?://`).

### 2.5. Tìm kiếm Tiếng Việt Không Dấu Chính Xác (`legal_kb.py` & `vietnamese-search.ts`)
- Chuẩn hóa `fold_vietnamese(text)`: chuyển `đ/Đ -> d/D`, tách dấu `NFD`, loại bỏ ký tự tổ hợp `Mn`, chữ thường, gom khoảng trắng.
- Trên Backend (`backend/services/legal_kb.py`):
  - Giữ nguyên thang điểm có dấu cho truy vấn có dấu để bảo toàn độ chính xác pháp lý hiện có.
  - Bổ sung nhánh chấm điểm không dấu trên số hiệu văn bản, cụm từ khóa chuyên ngành (`CONCEPT_TRIGGERS` đã gấp dấu), cụm 2–3 từ (`bigrams`/`trigrams` không dấu) và từ khóa dài chuyên biệt, đồng thời loại bỏ danh sách từ đơn âm tiết đa nghĩa khi mất dấu (`FOLDED_AMBIGUOUS_SYLLABLES`: `"bo"`, `"pho"`, `"ban"`, `"co"`, `"so"`, `"nam"`, `"uy"`, `"an"`, `"vi"`, `"don"`, ...) để câu hỏi ngoài phạm vi công vụ không dấu (VD: `"cach nau pho bo ngon"`) vẫn trả về `[]`.
- Trên Frontend (`app/app/lib/vietnamese-search.ts`): Cung cấp `foldVietnamese` và `matchesVietnameseQuery(haystack, query)` để lọc tức thì không dấu trên bảng nhiệm vụ (`M06`) và danh sách tài khoản/nhật ký kiểm toán (`M07`).

---

## 3. Ràng buộc Toàn cục & Tiêu chuẩn Nghiệm thu

1. Chỉ sử dụng thư viện chuẩn Python (`hashlib`, `hmac`, `secrets`, `unicodedata`, `mimetypes`) — không cài thêm gói phụ thuộc bên ngoài dễ gây lệch môi trường Render/Docker.
2. Màn hình `/dang-nhap` tuân thủ ngôn ngữ thiết kế **Hành Chính Công Chuẩn Mực** (`#0C1E35` Sovereign Navy, quốc huy cách điệu `CivicCrest`, font `Be Vietnam Pro`, tiêu đề chứa cụm `"Trợ lý AI Hành chính"`).
3. Không chỉnh sửa `.github/workflows/ci-deploy.yml` để script `deploy/scripts/split-and-push-repos.sh` đẩy tự động lên `ubnd-ai-backend` (Render) và `ubnd-ai-frontend` (Vercel) trơn tru.
4. Toàn bộ kiểm thử cũ + mới của Backend (`unittest`) và Frontend (`node --test` + `tsc`) phải đạt 100% trước khi đồng bộ Production.
