import { type RouteConfig, index, layout, route } from "@react-router/dev/routes";

export default [
  layout("routes/workspace-layout.tsx", [
    index("routes/launcher-home.tsx"),
    route("ai/hoi-dap", "routes/m01-assistant.tsx"),
    route("van-ban/soan-thao", "routes/m03-drafting.tsx"),
    route("admin/ai/kho-du-lieu-noi-bo", "routes/m04-official-docs.tsx"),
    route("van-ban/cong-viec", "routes/m06-tasks.tsx"),

    // Legacy 7-module 302 redirects (preserving auth & dept guards in workspace-layout)
    route("kien-thuc-mo-rong", "routes/legacy-redirect.tsx", { id: "legacy-m02" }),
    route("soan-thao-kiem-tra", "routes/legacy-redirect.tsx", { id: "legacy-m03" }),
    route("nguon-van-ban", "routes/legacy-redirect.tsx", { id: "legacy-m04" }),
    route("xu-ly-tai-lieu", "routes/legacy-redirect.tsx", { id: "legacy-m05" }),
    route("dieu-hanh-cong-viec", "routes/legacy-redirect.tsx", { id: "legacy-m06" }),
    route("quan-tri-he-thong", "routes/legacy-redirect.tsx", { id: "legacy-m07" }),
  ]),
  route("dang-nhap", "routes/login.tsx"),
  route("hello-check", "routes/home.tsx"),
  route("api/*", "routes/api-proxy.ts"),
] satisfies RouteConfig;
