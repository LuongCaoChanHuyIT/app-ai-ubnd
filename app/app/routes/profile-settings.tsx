import { useEffect, useState } from "react";
import { Link, useLocation } from "react-router";
import { ShieldCheck, User } from "lucide-react";
import { apiRequest, type RbacUser } from "~/lib/api";
import { getActiveTenantSlug, setAuthSession } from "~/lib/session";
import { ModuleHeader } from "~/components/workspace/module-surface";
import { Badge } from "~/components/ui/badge";
import { Button } from "~/components/ui/button";
import { Card } from "~/components/ui/card";
import { Input } from "~/components/ui/input";
import { Label } from "~/components/ui/label";
import { cn } from "~/lib/utils";

export default function ProfileSettingsRoute() {
  const location = useLocation();
  const isSettingsTab = location.pathname === "/cai-dat";
  const [profile, setProfile] = useState<RbacUser | null>(null);
  const [fullName, setFullName] = useState("");
  const [phone, setPhone] = useState("");
  const [position, setPosition] = useState("");
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [twoFa, setTwoFa] = useState(false);
  const [telegramLinked, setTelegramLinked] = useState(false);
  const [telegramHandle, setTelegramHandle] = useState("");
  const [msg, setMsg] = useState<string | null>(null);

  async function loadProfile() {
    const res = await apiRequest<{ user: RbacUser }>("/api/me/profile");
    setProfile(res.user);
    setFullName(res.user.full_name);
    setPhone(res.user.phone || "");
    setPosition(res.user.position);
    setTwoFa(Boolean(res.user.two_fa_enabled));
    setTelegramLinked(Boolean(res.user.telegram_linked));
    setTelegramHandle(res.user.telegram_handle || "");
  }

  useEffect(() => {
    void loadProfile().catch(() => {});
  }, []);

  async function handleSaveProfile(ev: React.FormEvent) {
    ev.preventDefault();
    try {
      await apiRequest("/api/me/profile", {
        method: "PATCH",
        body: { full_name: fullName, phone, position },
      });
      setMsg("Đã lưu thông tin hồ sơ cá nhân.");
      await loadProfile();
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Không thể cập nhật hồ sơ.");
    }
  }

  async function handleChangePassword(ev: React.FormEvent) {
    ev.preventDefault();
    if (newPassword !== confirmPassword) {
      setMsg("Mật khẩu xác nhận không khớp.");
      return;
    }
    try {
      const res = await apiRequest<{ ok: boolean; token: string }>("/api/me/password", {
        method: "POST",
        body: { current_password: currentPassword, new_password: newPassword },
      });
      if (res.token && profile) {
        setAuthSession({
          token: res.token,
          actorEmail: profile.email,
          tenantSlug: getActiveTenantSlug(),
        });
      }
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      setMsg("Đã cập nhật mật khẩu thành công.");
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Không thể đổi mật khẩu.");
    }
  }

  async function handleSaveSecurity(ev: React.FormEvent) {
    ev.preventDefault();
    try {
      await apiRequest("/api/me/security", {
        method: "PATCH",
        body: {
          two_fa_enabled: twoFa,
          telegram_linked: telegramLinked,
          telegram_handle: telegramHandle,
        },
      });
      setMsg("Đã cập nhật thiết lập bảo mật & kết nối từ xa.");
      await loadProfile();
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Không thể lưu cài đặt bảo mật.");
    }
  }

  return (
    <div className="mx-auto max-w-4xl space-y-5">
      <ModuleHeader.Root>
        <ModuleHeader.Content>
          <ModuleHeader.Eyebrow>Tài khoản công vụ</ModuleHeader.Eyebrow>
          <ModuleHeader.Title>
            {isSettingsTab ? "Cài đặt tài khoản & Bảo mật" : "Trang cá nhân"}
          </ModuleHeader.Title>
          <ModuleHeader.Description>
            Quản lý hồ sơ cán bộ, mật khẩu đăng nhập, xác thực 2 lớp và liên kết trợ lý làm việc từ xa.
          </ModuleHeader.Description>
        </ModuleHeader.Content>
      </ModuleHeader.Root>

      <div className="flex items-center gap-2 border-b border-[#E5E7EB] pb-2">
        <Link
          to="/trang-ca-nhan"
          className={cn(
            "rounded-lg px-3.5 py-2 text-xs font-semibold transition-colors",
            !isSettingsTab ? "bg-[#004B8F] text-white" : "text-[#4B5563] hover:bg-[#F3F4F6]",
          )}
        >
          Hồ sơ
        </Link>
        <Link
          to="/cai-dat"
          className={cn(
            "rounded-lg px-3.5 py-2 text-xs font-semibold transition-colors",
            isSettingsTab ? "bg-[#004B8F] text-white" : "text-[#4B5563] hover:bg-[#F3F4F6]",
          )}
        >
          Cài đặt
        </Link>
      </div>

      {msg && (
        <div role="status" aria-live="polite" className="rounded-lg border border-[#CFE3F7] bg-[#EBF4FC] px-4 py-2.5 text-xs font-medium text-[#001E3A]">
          {msg}
        </div>
      )}

      {!isSettingsTab ? (
        <div className="space-y-4">
          <Card className="border-[#E5E7EB] bg-white p-5 rounded-xl space-y-4">
            <div className="flex items-center gap-3.5">
              <div className="flex h-12 w-12 items-center justify-center rounded-full bg-[#004B8F] text-base font-bold text-white">
                {(profile?.full_name || "C").slice(0, 1).toUpperCase()}
              </div>
              <div>
                <p className="text-base font-bold text-[#111827]">{profile?.full_name}</p>
                <p className="text-xs text-[#6B7280]" translate="no">{profile?.email}</p>
                <div className="mt-1.5 flex flex-wrap gap-1.5">
                  <Badge className="bg-[#EBF4FC] text-[#004B8F] border border-[#004B8F]/25 text-[11px]">
                    {profile?.position}
                  </Badge>
                  <Badge variant="outline" className="text-[11px]">
                    {profile?.agency_name || profile?.agency_id || "Uỷ ban nhân dân"}
                  </Badge>
                  <Badge variant="outline" className="text-[11px]">
                    {profile?.department_name || profile?.department_id}
                  </Badge>
                </div>
              </div>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 rounded-lg bg-[#F9FAFB] p-3.5 text-xs border border-[#E5E7EB]">
              <div>
                <p className="text-[#6B7280]">Mã cán bộ</p>
                <p className="font-semibold font-mono">{profile?.staff_code || "CB-0001"}</p>
              </div>
              <div>
                <p className="text-[#6B7280]">Lãnh đạo trực tiếp</p>
                <p className="font-semibold">{profile?.direct_leader_email || "Chủ tịch UBND"}</p>
              </div>
              <div>
                <p className="text-[#6B7280]">Đăng nhập gần nhất</p>
                <p className="font-semibold tabular-nums">
                  {profile?.last_login_at ? profile.last_login_at.slice(0, 10) : "Phiên hiện tại"}
                </p>
              </div>
            </div>

            <form onSubmit={handleSaveProfile} className="space-y-3 text-xs pt-1">
              <h2 className="text-sm font-bold text-[#111827] flex items-center gap-1.5">
                <User aria-hidden="true" className="h-4 w-4 text-[#004B8F]" />
                Cập nhật thông tin
              </h2>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div className="space-y-1">
                  <Label htmlFor="prof-fullname">Họ và tên *</Label>
                  <Input id="prof-fullname" value={fullName} onChange={(e) => setFullName(e.target.value)} required />
                </div>
                <div className="space-y-1">
                  <Label htmlFor="prof-phone">Số điện thoại</Label>
                  <Input id="prof-phone" type="tel" spellCheck={false} value={phone} onChange={(e) => setPhone(e.target.value)} />
                </div>
                <div className="space-y-1">
                  <Label htmlFor="prof-pos">Chức vụ</Label>
                  <Input id="prof-pos" value={position} onChange={(e) => setPosition(e.target.value)} />
                </div>
              </div>
              <Button type="submit" size="sm" className="bg-[#004B8F] hover:bg-[#003C73] text-white">
                Lưu thay đổi
              </Button>
            </form>
          </Card>
        </div>
      ) : (
        <div className="space-y-4">
          <Card className="border-[#E5E7EB] bg-white p-5 rounded-xl space-y-3">
            <h2 className="text-sm font-bold text-[#111827]">Đổi mật khẩu</h2>
            <form onSubmit={handleChangePassword} className="grid grid-cols-1 sm:grid-cols-3 gap-3 items-end text-xs">
              <div className="space-y-1">
                <Label htmlFor="pwd-curr">Mật khẩu hiện tại</Label>
                <Input id="pwd-curr" type="password" value={currentPassword} onChange={(e) => setCurrentPassword(e.target.value)} required />
              </div>
              <div className="space-y-1">
                <Label htmlFor="pwd-new">Mật khẩu mới</Label>
                <Input id="pwd-new" type="password" value={newPassword} onChange={(e) => setNewPassword(e.target.value)} required />
              </div>
              <div className="space-y-1">
                <Label htmlFor="pwd-conf">Xác nhận mật khẩu mới</Label>
                <Input id="pwd-conf" type="password" value={confirmPassword} onChange={(e) => setConfirmPassword(e.target.value)} required />
              </div>
              <div>
                <Button type="submit" size="sm" className="bg-[#004B8F] hover:bg-[#003C73] text-white">
                  Cập nhật mật khẩu
                </Button>
              </div>
            </form>
          </Card>

          <Card className="border-[#E5E7EB] bg-white p-5 rounded-xl space-y-3">
            <h2 className="text-sm font-bold text-[#111827] flex items-center gap-1.5">
              <ShieldCheck aria-hidden="true" className="h-4 w-4 text-[#004B8F]" />
              Bảo mật tài khoản & Làm việc từ xa (Telegram / Zalo)
            </h2>
            <form onSubmit={handleSaveSecurity} className="space-y-3 text-xs">
              <label className="flex items-center justify-between rounded-lg border border-[#E5E7EB] p-3 cursor-pointer">
                <span>
                  <span className="block font-semibold text-[#111827]">Bật xác thực 2 lớp</span>
                  <span className="text-[#6B7280]">Yêu cầu mã OTP 6 chữ số qua email công vụ khi đăng nhập trên thiết bị lạ.</span>
                </span>
                <input type="checkbox" checked={twoFa} onChange={(e) => setTwoFa(e.target.checked)} />
              </label>

              <div className="rounded-lg border border-[#E5E7EB] p-3 space-y-2.5">
                <label className="flex items-center justify-between cursor-pointer">
                  <span className="font-semibold text-[#111827]">Liên kết trợ lý Telegram / Zalo nhận nhắc việc từ xa</span>
                  <input type="checkbox" checked={telegramLinked} onChange={(e) => setTelegramLinked(e.target.checked)} />
                </label>
                <div className="space-y-1">
                  <Label htmlFor="tg-handle">Tài khoản Telegram / Số Zalo nhận thông báo</Label>
                  <Input
                    id="tg-handle"
                    spellCheck={false}
                    value={telegramHandle}
                    onChange={(e) => setTelegramHandle(e.target.value)}
                    placeholder="@canbo_ubnd"
                  />
                </div>
              </div>

              <Button type="submit" size="sm" className="bg-[#004B8F] hover:bg-[#003C73] text-white">
                Lưu cài đặt bảo mật
              </Button>
            </form>
          </Card>
        </div>
      )}
    </div>
  );
}
