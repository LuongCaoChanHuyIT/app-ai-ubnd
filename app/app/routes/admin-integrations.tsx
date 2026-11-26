import { useEffect, useState } from "react";
import { Plug, RefreshCw, Sparkles } from "lucide-react";
import {
  apiRequest,
  GEMINI_MODEL_PRESETS,
  type ApiConnector,
  type AuditLogEntry,
  type ConnectorProbeResponse,
} from "~/lib/api";
import { ModuleHeader } from "~/components/workspace/module-surface";
import { Badge } from "~/components/ui/badge";
import { Button } from "~/components/ui/button";
import { Card } from "~/components/ui/card";
import { Input } from "~/components/ui/input";
import { Label } from "~/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "~/components/ui/select";

export default function AdminIntegrationsRoute() {
  const [connector, setConnector] = useState<ApiConnector | null>(null);
  const [modelName, setModelName] = useState("gemini-4-hydrogen");
  const [baseUrl, setBaseUrl] = useState("https://generativelanguage.googleapis.com");
  const [apiKey, setApiKey] = useState("");
  const [active, setActive] = useState(false);
  const [telegramBot, setTelegramBot] = useState("NEXGOV_TROLY_BOT");
  const [zaloOa, setZaloOa] = useState("UBND Phường Số");
  const [webhookEnabled, setWebhookEnabled] = useState(false);
  const [logs, setLogs] = useState<AuditLogEntry[]>([]);
  const [msg, setMsg] = useState<string | null>(null);

  async function loadAll() {
    const [connRes, intRes] = await Promise.all([
      apiRequest<{ connectors: ApiConnector[] }>("/api/m07/api-connectors"),
      apiRequest<{
        bot: { telegram_bot_name: string; zalo_oa_name: string; webhook_enabled: boolean };
        audit_logs: AuditLogEntry[];
      }>("/api/org/integrations"),
    ]);
    const first = connRes.connectors[0] ?? null;
    setConnector(first);
    if (first) {
      setModelName(first.model_name);
      setBaseUrl(first.base_url);
      setActive(first.active);
    }
    setTelegramBot(intRes.bot.telegram_bot_name);
    setZaloOa(intRes.bot.zalo_oa_name);
    setWebhookEnabled(intRes.bot.webhook_enabled);
    setLogs(intRes.audit_logs);
  }

  useEffect(() => {
    void loadAll().catch(() => {});
  }, []);

  async function handleSaveConnector(ev: React.FormEvent) {
    ev.preventDefault();
    if (!connector) return;
    try {
      await apiRequest(`/api/m07/api-connectors/${connector.id}`, {
        method: "PUT",
        body: {
          name: connector.name,
          provider: connector.provider,
          base_url: baseUrl,
          model_name: modelName,
          api_key: apiKey || undefined,
          active,
        },
      });
      setApiKey("");
      setMsg("Đã lưu cấu hình cổng kết nối AI.");
      await loadAll();
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Không thể lưu kết nối AI.");
    }
  }

  async function handleProbeConnector() {
    if (!connector) return;
    try {
      const res = await apiRequest<ConnectorProbeResponse>(
        `/api/m07/api-connectors/${connector.id}/test`,
        {
          method: "POST",
          body: {
            provider: connector.provider,
            base_url: baseUrl,
            model_name: modelName,
            api_key: apiKey || undefined,
          },
        },
      );
      setMsg(
        res.ok
          ? `Kết nối thành công (${res.resolved_model} · ${res.latency_ms} ms)`
          : `Kiểm tra chưa thông: ${res.detail}`,
      );
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Lỗi kiểm tra kết nối.");
    }
  }

  async function handleSaveBot(ev: React.FormEvent) {
    ev.preventDefault();
    try {
      await apiRequest("/api/org/integrations/bot", {
        method: "PATCH",
        body: {
          telegram_bot_name: telegramBot,
          zalo_oa_name: zaloOa,
          webhook_enabled: webhookEnabled,
        },
      });
      setMsg("Đã cập nhật cấu hình Bot Telegram / Zalo.");
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Không thể lưu cấu hình Bot.");
    }
  }

  return (
    <div className="mx-auto max-w-7xl space-y-5">
      <ModuleHeader.Root>
        <ModuleHeader.Content>
          <ModuleHeader.Eyebrow>Tài khoản & Phân quyền · Quản trị hệ thống</ModuleHeader.Eyebrow>
          <ModuleHeader.Title>Tích hợp & Hệ thống</ModuleHeader.Title>
          <ModuleHeader.Description>
            Quản lý cổng mô hình ngôn ngữ lớn (Gemini 4 / OpenAI), kết nối Bot Telegram/Zalo và nhật ký kiểm toán hệ thống.
          </ModuleHeader.Description>
        </ModuleHeader.Content>
        <ModuleHeader.Actions>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => void loadAll()}
            className="gap-1.5 text-xs border-[#E5E7EB] bg-white"
          >
            <RefreshCw aria-hidden="true" className="h-3.5 w-3.5" />
            Làm mới
          </Button>
        </ModuleHeader.Actions>
      </ModuleHeader.Root>

      {msg && (
        <div role="status" aria-live="polite" className="rounded-lg border border-[#CFE3F7] bg-[#EBF4FC] px-4 py-2.5 text-xs font-medium text-[#001E3A]">
          {msg}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Card className="border-[#E5E7EB] bg-white p-4 rounded-xl space-y-3">
          <h2 className="text-sm font-bold text-[#111827] flex items-center gap-1.5">
            <Sparkles aria-hidden="true" className="h-4 w-4 text-[#6D28D9]" />
            Cổng AI Gemini 4 (Zero-Retention)
          </h2>
          <form onSubmit={handleSaveConnector} className="space-y-3 text-xs">
            <div className="space-y-1">
              <Label>Mô hình suy luận</Label>
              <Select value={modelName} onValueChange={setModelName}>
                <SelectTrigger aria-label="Chọn mô hình AI" className="h-9 text-xs">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {GEMINI_MODEL_PRESETS.map((m) => (
                    <SelectItem key={m.id} value={m.id} className="text-xs">
                      {m.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1">
              <Label htmlFor="int-base-url">Địa chỉ API Endpoint</Label>
              <Input id="int-base-url" spellCheck={false} value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} />
            </div>
            <div className="space-y-1">
              <Label htmlFor="int-api-key">Khóa API mới (để trống nếu giữ nguyên: {connector?.api_key_masked || "chưa đặt"})</Label>
              <Input
                id="int-api-key"
                type="password"
                spellCheck={false}
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                placeholder="AIza…"
              />
            </div>
            <div className="flex items-center justify-between pt-1">
              <label className="inline-flex items-center gap-2 text-xs font-medium cursor-pointer">
                <input
                  type="checkbox"
                  checked={active}
                  onChange={(e) => setActive(e.target.checked)}
                />
                Kích hoạt cổng AI đám mây
              </label>
              <div className="flex items-center gap-2">
                <Button type="button" variant="outline" size="sm" onClick={() => void handleProbeConnector()}>
                  Kiểm tra kết nối
                </Button>
                <Button type="submit" size="sm" className="bg-[#004B8F] hover:bg-[#003C73] text-white">
                  Lưu cổng AI
                </Button>
              </div>
            </div>
          </form>
        </Card>

        <Card className="border-[#E5E7EB] bg-white p-4 rounded-xl space-y-3">
          <h2 className="text-sm font-bold text-[#111827] flex items-center gap-1.5">
            <Plug aria-hidden="true" className="h-4 w-4 text-[#004B8F]" />
            Tích hợp Bot Telegram & Zalo điều hành từ xa
          </h2>
          <form onSubmit={handleSaveBot} className="space-y-3 text-xs">
            <div className="space-y-1">
              <Label htmlFor="bot-tg">Tên định danh Bot Telegram</Label>
              <Input id="bot-tg" spellCheck={false} value={telegramBot} onChange={(e) => setTelegramBot(e.target.value)} />
            </div>
            <div className="space-y-1">
              <Label htmlFor="bot-zalo">Tên Official Account Zalo</Label>
              <Input id="bot-zalo" value={zaloOa} onChange={(e) => setZaloOa(e.target.value)} />
            </div>
            <label className="inline-flex items-center gap-2 text-xs font-medium cursor-pointer">
              <input
                type="checkbox"
                checked={webhookEnabled}
                onChange={(e) => setWebhookEnabled(e.target.checked)}
              />
              Bật đẩy thông báo giao việc & nhắc hạn qua Webhook
            </label>
            <div>
              <Button type="submit" size="sm" className="bg-[#004B8F] hover:bg-[#003C73] text-white">
                Lưu tích hợp Bot
              </Button>
            </div>
          </form>
        </Card>
      </div>

      <Card className="border-[#E5E7EB] bg-white p-4 rounded-xl space-y-3">
        <h2 className="text-sm font-bold text-[#111827]">Nhật ký kiểm toán hệ thống gần nhất</h2>
        <div className="overflow-x-auto rounded-lg border border-[#E5E7EB]">
          <table className="w-full text-left border-collapse text-xs">
            <thead className="bg-[#F9FAFB] border-b border-[#E5E7EB] text-[12px] font-semibold uppercase text-[#4B5563]">
              <tr>
                <th className="px-3 py-2 border-r border-[#E5E7EB]">THỜI GIAN</th>
                <th className="px-3 py-2 border-r border-[#E5E7EB]">TÀI KHOẢN</th>
                <th className="px-3 py-2 border-r border-[#E5E7EB]">PHÂN HỆ</th>
                <th className="px-3 py-2 border-r border-[#E5E7EB]">THAO TÁC</th>
                <th className="px-3 py-2">CHI TIẾT</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E5E7EB]">
              {logs.slice(0, 25).map((l) => (
                <tr key={l.id}>
                  <td className="px-3 py-2 border-r border-[#E5E7EB] font-mono tabular-nums text-[11px]">{l.created_at.slice(0, 19).replace("T", " ")}</td>
                  <td className="px-3 py-2 border-r border-[#E5E7EB]" translate="no">{l.actor_email}</td>
                  <td className="px-3 py-2 border-r border-[#E5E7EB]"><Badge variant="outline" className="text-[10px]">{l.module_code}</Badge></td>
                  <td className="px-3 py-2 border-r border-[#E5E7EB] font-mono text-[11px]">{l.action}</td>
                  <td className="px-3 py-2 text-[#4B5563]">{l.detail}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
