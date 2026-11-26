export function resolveLegacyRedirectTarget(
  pathname: string,
  search: string,
): string {
  const params = new URLSearchParams(search || "");
  const dept = params.get("dept");
  const tab = (params.get("tab") ?? "").trim().toLowerCase();

  switch (pathname) {
    case "/kien-thuc-mo-rong": {
      const out = new URLSearchParams();
      if (dept) out.set("dept", dept);
      out.set("mode", "tham_muu");
      return `/ai/hoi-dap?${out.toString()}`;
    }
    case "/soan-thao-kiem-tra": {
      return search ? `/van-ban/soan-thao${search}` : "/van-ban/soan-thao";
    }
    case "/nguon-van-ban": {
      return search
        ? `/admin/ai/kho-du-lieu-noi-bo${search}`
        : "/admin/ai/kho-du-lieu-noi-bo";
    }
    case "/xu-ly-tai-lieu": {
      return search ? `/ai/hoi-dap${search}` : "/ai/hoi-dap";
    }
    case "/dieu-hanh-cong-viec": {
      return search ? `/van-ban/cong-viec${search}` : "/van-ban/cong-viec";
    }
    case "/quan-tri-he-thong": {
      if (tab === "api" || tab === "connectors" || tab === "nhat-ky" || tab === "logs") {
        return "/admin/tich-hop";
      }
      if (tab === "nhan-ban" || tab === "tenants") {
        return "/admin/to-chuc";
      }
      if (tab === "instruction") {
        return "/admin/phong-ban";
      }
      return "/admin/can-bo";
    }
    default:
      return "/ai/hoi-dap";
  }
}
