import { type RouteConfig, index, layout, route } from "@react-router/dev/routes";

export default [
  layout("routes/workspace-layout.tsx", [
    index("routes/launcher-home.tsx"),
    route("ai/hoi-dap", "routes/ai-hoi-dap.tsx"),
    route("ai/so-tay", "routes/ai-so-tay-list.tsx"),
    route("ai/so-tay/:notebookId", "routes/ai-so-tay-detail.tsx"),
    route("van-ban/soan-thao", "routes/vb-soan-thao-hub.tsx"),
    route("van-ban/soan-thao/:docSlug", "routes/vb-soan-thao-editor.tsx"),
    route("admin/ai/kho-du-lieu-noi-bo", "routes/kb-data-center.tsx"),
    route("admin/ai/kho-du-lieu-noi-bo/cho-duyet", "routes/kb-review-queue.tsx"),

    // Group 2: Điều hành
    route("dashboard/kinh-te-xa-hoi", "routes/exec-kt-xh.tsx"),
    route("dieu-hanh", "routes/exec-command-center.tsx"),
    route("dieu-hanh/can-bo", "routes/exec-officer-workload.tsx"),
    route("admin/phan-anh", "routes/exec-feedbacks.tsx"),
    route("admin/lich-hop", "routes/exec-meetings.tsx"),

    // Group 3: Văn bản & Công việc
    route("van-ban/cong-viec", "routes/vb-cong-viec.tsx"),
    route("van-ban/den", "routes/vb-den-list.tsx"),
    route("van-ban/den/tao", "routes/vb-den-tao.tsx"),
    route("van-ban/den/:docId", "routes/vb-den-detail.tsx"),
    route("van-ban/di", "routes/vb-di-list.tsx"),
    route("van-ban/di/:docId", "routes/vb-di-detail.tsx"),

    // Group 4: Tài khoản & Phân quyền + Cá nhân / Thông báo
    route("admin/can-bo", "routes/admin-officers.tsx"),
    route("admin/to-chuc", "routes/admin-ward.tsx"),
    route("admin/co-quan", "routes/admin-agencies.tsx"),
    route("admin/phong-ban", "routes/admin-departments.tsx"),
    route("admin/phong-ban/lanh-dao-phu-trach", "routes/admin-departments.tsx", {
      id: "admin-dept-leaders",
    }),
    route("admin/linh-vuc", "routes/admin-fields.tsx"),
    route("admin/tich-hop", "routes/admin-integrations.tsx"),
    route("trang-ca-nhan", "routes/profile-settings.tsx"),
    route("cai-dat", "routes/profile-settings.tsx", { id: "user-settings-tab" }),
    route("van-ban/thong-bao", "routes/notifications-page.tsx"),

    // Legacy 7-module 302 redirects
    route("kien-thuc-mo-rong", "routes/legacy-redirect.tsx", { id: "legacy-m02" }),
    route("soan-thao-kiem-tra", "routes/legacy-redirect.tsx", { id: "legacy-m03" }),
    route("nguon-van-ban", "routes/legacy-redirect.tsx", { id: "legacy-m04" }),
    route("xu-ly-tai-lieu", "routes/legacy-redirect.tsx", { id: "legacy-m05" }),
    route("dieu-hanh-cong-viec", "routes/legacy-redirect.tsx", { id: "legacy-m06" }),
    route("quan-tri-he-thong", "routes/legacy-redirect.tsx", { id: "legacy-m07" }),

    // Keep typegen active for legacy module archives
    route("_archive/m01", "routes/m01-assistant.tsx"),
    route("_archive/m02", "routes/m02-extended.tsx"),
    route("_archive/m03", "routes/m03-drafting.tsx"),
    route("_archive/m04", "routes/m04-official-docs.tsx"),
    route("_archive/m05", "routes/m05-doc-session.tsx"),
    route("_archive/m06", "routes/m06-tasks.tsx"),
    route("_archive/m07", "routes/m07-admin.tsx"),
  ]),
  route("dang-nhap", "routes/login.tsx"),
  route("hello-check", "routes/home.tsx"),
  route("api/*", "routes/api-proxy.ts"),
] satisfies RouteConfig;
