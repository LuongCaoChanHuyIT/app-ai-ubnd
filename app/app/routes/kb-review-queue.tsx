import { useEffect, useState, ViewTransition } from "react";
import {
  Link,
  useOutletContext,
  useSearchParams,
  type ShouldRevalidateFunctionArgs,
} from "react-router";
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Clock,
  FileWarning,
  Plus,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import {
  apiRequest,
  type DocTier,
  type OfficialDoc,
  type WorkspaceOutletContext,
} from "~/lib/api";
import { ModuleHeader } from "~/components/workspace/module-surface";
import { Badge } from "~/components/ui/badge";
import { Button } from "~/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "~/components/ui/dialog";
import { Input } from "~/components/ui/input";
import { Textarea } from "~/components/ui/textarea";

export function meta() {
  return [{ title: "Rà soát dữ liệu | Workspace - Trợ lý cơ sở" }];
}

export function shouldRevalidate({
  currentUrl,
  nextUrl,
  defaultShouldRevalidate,
}: ShouldRevalidateFunctionArgs) {
  if (currentUrl.pathname === nextUrl.pathname) {
    return false;
  }
  return defaultShouldRevalidate;
}

type QueueTab = "cho_duyet" | "hieu_luc" | "da_xu_ly";

interface UpdateRequestRow {
  id: number;
  doc_number: string;
  title: string;
  tier: DocTier;
  department_id: string;
  agency_id?: string;
  replaces_doc_number?: string;
  reason: string;
  requested_by: string;
  status: string;
  created_at: string;
}

type ValidityDocRow = OfficialDoc & {
  validity_status?: string;
  superseded_by?: string;
  expiry_date?: string;
};

export default function KbReviewQueuePage() {
  const ctx = useOutletContext<WorkspaceOutletContext>();
  const [searchParams, setSearchParams] = useSearchParams();
  const rawTab = searchParams.get("tab") || "cho_duyet";
  const activeTab: QueueTab =
    rawTab === "hieu_luc" || rawTab === "hieu-luc"
      ? "hieu_luc"
      : rawTab === "da_xu_ly" || rawTab === "da-xu-ly"
        ? "da_xu_ly"
        : "cho_duyet";

  const [counts, setCounts] = useState({
    cho_duyet: 0,
    hieu_luc: 0,
    da_xu_ly: 0,
  });
  const [items, setItems] = useState<(UpdateRequestRow | ValidityDocRow)[]>([]);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState("");
  const [busyId, setBusyId] = useState<number | null>(null);

  // Proposal creation modal
  const [proposeOpen, setProposeOpen] = useState(false);
  const [propNumber, setPropNumber] = useState("");
  const [propTitle, setPropTitle] = useState("");
  const [propTier, setPropTier] = useState<DocTier>("dia_phuong");
  const [propReplacesDoc, setPropReplacesDoc] = useState("");
  const [propReason, setPropReason] = useState("");

  // Validity replacement modal
  const [validityTarget, setValidityTarget] = useState<ValidityDocRow | null>(
    null,
  );
  const [nextValidity, setNextValidity] = useState<
    "con_hieu_luc" | "sap_het_hieu_luc" | "het_hieu_luc"
  >("het_hieu_luc");
  const [supersededBy, setSupersededBy] = useState("");
  const [expiryDate, setExpiryDate] = useState("");

  const canApprove =
    Boolean(ctx.currentUser?.can_approve_doc_requests) ||
    ctx.currentUser?.role === "owner" ||
    ["super_admin", "ward_admin", "agency_leader"].includes(
      ctx.currentUser?.rbac_role || "",
    );

  async function loadQueue(tabToLoad: QueueTab) {
    setLoading(true);
    setErrorMsg("");
    try {
      const res = await apiRequest<{
        tab: string;
        counts: { cho_duyet: number; hieu_luc: number; da_xu_ly: number };
        items: (UpdateRequestRow | ValidityDocRow)[];
      }>(`/api/kb/review-queue?tab=${encodeURIComponent(tabToLoad)}`);
      setCounts(res.counts);
      setItems(res.items || []);
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Không thể tải hàng đợi rà soát dữ liệu.",
      );
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadQueue(activeTab);
  }, [activeTab, ctx.currentUser?.email, ctx.activeTenantSlug]);

  function selectTab(next: QueueTab) {
    const params = new URLSearchParams(searchParams);
    params.set("tab", next);
    setSearchParams(params, { replace: true });
  }

  async function handleReviewDecision(
    reqId: number,
    decision: "da_duyet" | "tu_choi",
  ) {
    setBusyId(reqId);
    setErrorMsg("");
    try {
      await apiRequest(`/api/m04/update-requests/${reqId}/review`, {
        method: "PATCH",
        body: { status: decision },
      });
      await loadQueue(activeTab);
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Không thể phê duyệt đề nghị.",
      );
    } finally {
      setBusyId(null);
    }
  }

  async function handleCreateProposal(e: React.FormEvent) {
    e.preventDefault();
    if (!propNumber.trim() || !propTitle.trim() || !propReason.trim()) return;
    setErrorMsg("");
    try {
      await apiRequest("/api/m04/update-requests", {
        method: "POST",
        body: {
          doc_number: propNumber.trim(),
          title: propTitle.trim(),
          tier: propTier,
          department_id: (
            ctx.currentUser?.org_department_id ||
            ctx.currentUser?.department_id ||
            "VP"
          ).trim(),
          replaces_doc_number: propReplacesDoc.trim(),
          reason: propReason.trim(),
        },
      });
      setProposeOpen(false);
      setPropNumber("");
      setPropTitle("");
      setPropReplacesDoc("");
      setPropReason("");
      selectTab("cho_duyet");
      await loadQueue("cho_duyet");
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Không thể gửi đề nghị cập nhật.",
      );
    }
  }

  function openValidityEditor(doc: ValidityDocRow) {
    setValidityTarget(doc);
    setNextValidity(
      (doc.validity_status as
        | "con_hieu_luc"
        | "sap_het_hieu_luc"
        | "het_hieu_luc") || "het_hieu_luc",
    );
    setSupersededBy(doc.superseded_by || "");
    setExpiryDate(doc.expiry_date || "");
  }

  async function handleSaveValidity(e: React.FormEvent) {
    e.preventDefault();
    if (!validityTarget) return;
    setBusyId(validityTarget.id);
    setErrorMsg("");
    try {
      await apiRequest(`/api/kb/documents/${validityTarget.id}/validity`, {
        method: "PATCH",
        body: {
          validity_status: nextValidity,
          superseded_by: supersededBy.trim(),
          expiry_date: expiryDate.trim(),
        },
      });
      setValidityTarget(null);
      await loadQueue(activeTab);
    } catch (err) {
      setErrorMsg(
        err instanceof Error
          ? err.message
          : "Không thể cập nhật tình trạng hiệu lực văn bản.",
      );
    } finally {
      setBusyId(null);
    }
  }

  return (
    <ViewTransition>
      <div className="space-y-5">
        <ModuleHeader.Root>
          <ModuleHeader.Content>
            <ModuleHeader.Eyebrow>
              AI TRỢ LÝ · KIỂM SOÁT HIỆU LỰC & PHÊ DUYỆT RAG
            </ModuleHeader.Eyebrow>
            <ModuleHeader.Title>Rà soát dữ liệu</ModuleHeader.Title>
            <ModuleHeader.Description>
              Phê duyệt đề nghị nạp mới từ cán bộ chuyên môn, thu hồi các văn bản hết hiệu lực hoặc đã có văn bản thay thế khỏi ngữ cảnh RAG.
            </ModuleHeader.Description>
          </ModuleHeader.Content>
          <ModuleHeader.Actions>
            <Link
              to="/admin/ai/kho-du-lieu-noi-bo"
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#E5E7EB] bg-white px-3 py-2 text-xs font-semibold text-[#111827] hover:bg-[#F3F4F6] transition-colors"
            >
              <ArrowLeft aria-hidden="true" className="h-4 w-4 text-[#4B5563]" />
              Trung tâm dữ liệu
            </Link>
            <Button
              type="button"
              onClick={() => setProposeOpen(true)}
              className="bg-[#004B8F] hover:bg-[#003B73] text-white font-semibold"
            >
              <Plus aria-hidden="true" className="h-4 w-4 mr-1.5" />
              Đề nghị cập nhật văn bản
            </Button>
          </ModuleHeader.Actions>
        </ModuleHeader.Root>

        {errorMsg && (
          <div
            role="alert"
            className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs font-medium text-[#B91C1C]"
          >
            {errorMsg}
          </div>
        )}

        {/* 3 Governance Tabs */}
        <div
          role="tablist"
          aria-label="Ba phân mục rà soát dữ liệu"
          className="inline-flex flex-wrap rounded-xl border border-[#E5E7EB] bg-white p-1.5 gap-1.5"
        >
          {(
            [
              {
                key: "cho_duyet" as const,
                label: "Chờ duyệt",
                count: counts.cho_duyet,
                icon: Clock,
              },
              {
                key: "hieu_luc" as const,
                label: "Hiệu lực",
                count: counts.hieu_luc,
                icon: FileWarning,
              },
              {
                key: "da_xu_ly" as const,
                label: "Đã xử lý",
                count: counts.da_xu_ly,
                icon: ShieldCheck,
              },
            ]
          ).map((tab) => {
            const Icon = tab.icon;
            const selected = activeTab === tab.key;
            return (
              <button
                key={tab.key}
                type="button"
                role="tab"
                aria-selected={selected}
                onClick={() => selectTab(tab.key)}
                className={`inline-flex items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-bold transition-colors ${
                  selected
                    ? "bg-[#EBF4FC] text-[#004B8F]"
                    : "text-[#4B5563] hover:bg-[#F3F4F6]"
                }`}
              >
                <Icon aria-hidden="true" className="h-3.5 w-3.5" />
                <span>{tab.label}</span>
                <Badge
                  variant="outline"
                  className="font-mono tabular-nums text-[11px] bg-white border-[#E5E7EB]"
                >
                  {tab.count}
                </Badge>
              </button>
            );
          })}
        </div>

        {loading ? (
          <div className="rounded-xl border border-[#E5E7EB] bg-white p-8 text-center text-xs text-[#6B7280]">
            Đang đồng bộ danh sách rà soát dữ liệu…
          </div>
        ) : items.length === 0 ? (
          <div className="rounded-xl border border-dashed border-[#D1D5DB] bg-white p-10 text-center text-xs text-[#6B7280]">
            Không có hồ sơ nào trong mục {activeTab === "cho_duyet" ? "Chờ duyệt" : activeTab === "hieu_luc" ? "Hiệu lực" : "Đã xử lý"}.
          </div>
        ) : activeTab === "hieu_luc" ? (
          <div className="divide-y divide-[#E5E7EB] rounded-xl border border-[#E5E7EB] bg-white overflow-hidden">
            {(items as ValidityDocRow[]).map((doc) => (
              <div
                key={doc.id}
                className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-4"
              >
                <div className="space-y-1 min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="font-mono text-xs font-bold text-[#004B8F]">
                      {doc.doc_number}
                    </span>
                    <Badge
                      className={
                        doc.validity_status === "het_hieu_luc"
                          ? "bg-red-100 text-[#B91C1C] border border-red-300 text-[11px]"
                          : "bg-amber-100 text-[#A16207] border border-amber-300 text-[11px]"
                      }
                    >
                      <AlertTriangle aria-hidden="true" className="h-3 w-3 mr-1" />
                      {doc.validity_status === "het_hieu_luc"
                        ? "Đã hết hiệu lực (Đã ngắt khỏi RAG)"
                        : "Sắp hết hiệu lực"}
                    </Badge>
                    {doc.superseded_by && (
                      <Badge variant="outline" className="font-mono text-[11px]">
                        Thay thế bởi: {doc.superseded_by}
                      </Badge>
                    )}
                  </div>
                  <h4 className="text-sm font-semibold text-[#111827]">
                    {doc.title}
                  </h4>
                  {doc.expiry_date && (
                    <p className="text-xs text-[#6B7280] tabular-nums">
                      Ngày hết hiệu lực: {doc.expiry_date}
                    </p>
                  )}
                </div>

                {canApprove && (
                  <div className="shrink-0">
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      onClick={() => openValidityEditor(doc)}
                      className="text-xs border-[#E5E7EB]"
                    >
                      Cập nhật hiệu lực / VB thay thế
                    </Button>
                  </div>
                )}
              </div>
            ))}
          </div>
        ) : (
          <div className="divide-y divide-[#E5E7EB] rounded-xl border border-[#E5E7EB] bg-white overflow-hidden">
            {(items as UpdateRequestRow[]).map((req) => (
              <div
                key={req.id}
                className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-4"
              >
                <div className="space-y-1 min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="font-mono text-xs font-bold text-[#004B8F]">
                      {req.doc_number}
                    </span>
                    <Badge variant="outline" className="text-[11px]">
                      {req.department_id}
                    </Badge>
                    {req.replaces_doc_number && (
                      <Badge
                        variant="outline"
                        className="font-mono text-[11px] border-amber-300 bg-amber-50 text-[#A16207]"
                      >
                        Thay thế: {req.replaces_doc_number}
                      </Badge>
                    )}
                    <span className="text-[11px] text-[#6B7280]">
                      Người gửi: {req.requested_by}
                    </span>
                  </div>
                  <h4 className="text-sm font-semibold text-[#111827]">
                    {req.title}
                  </h4>
                  <p className="text-xs text-[#4B5563]">Lý do: {req.reason}</p>
                </div>

                {activeTab === "cho_duyet" ? (
                  canApprove ? (
                    <div className="shrink-0 flex items-center gap-2">
                      <Button
                        type="button"
                        size="sm"
                        disabled={busyId === req.id}
                        onClick={() =>
                          void handleReviewDecision(req.id, "da_duyet")
                        }
                        className="bg-[#15803D] hover:bg-[#166534] text-white text-xs"
                      >
                        <CheckCircle2
                          aria-hidden="true"
                          className="h-3.5 w-3.5 mr-1"
                        />
                        Duyệt nạp kho
                      </Button>
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        disabled={busyId === req.id}
                        onClick={() =>
                          void handleReviewDecision(req.id, "tu_choi")
                        }
                        className="border-red-200 text-[#B91C1C] hover:bg-red-50 text-xs"
                      >
                        <XCircle
                          aria-hidden="true"
                          className="h-3.5 w-3.5 mr-1"
                        />
                        Từ chối
                      </Button>
                    </div>
                  ) : (
                    <Badge variant="outline" className="text-xs text-[#6B7280]">
                      Đang chờ lãnh đạo duyệt
                    </Badge>
                  )
                ) : (
                  <Badge
                    className={
                      req.status === "da_duyet"
                        ? "bg-emerald-50 text-[#15803D] border border-emerald-200 text-xs"
                        : "bg-red-50 text-[#B91C1C] border border-red-200 text-xs"
                    }
                  >
                    {req.status === "da_duyet" ? "Đã phê duyệt" : "Đã từ chối"}
                  </Badge>
                )}
              </div>
            ))}
          </div>
        )}

        {/* Propose Doc Update Dialog */}
        <Dialog open={proposeOpen} onOpenChange={setProposeOpen}>
          <DialogContent className="sm:max-w-lg bg-white border-[#E5E7EB]">
            <DialogHeader>
              <DialogTitle className="text-base font-bold text-[#111827]">
                Đề nghị bổ sung / cập nhật văn bản vào Kho tri thức
              </DialogTitle>
            </DialogHeader>
            <form
              onSubmit={(e) => void handleCreateProposal(e)}
              className="space-y-4"
            >
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="space-y-1.5">
                  <label
                    htmlFor="prop-doc-num"
                    className="text-xs font-semibold text-[#111827]"
                  >
                    Số ký hiệu văn bản
                  </label>
                  <Input
                    id="prop-doc-num"
                    value={propNumber}
                    onChange={(e) => setPropNumber(e.target.value)}
                    placeholder="Ví dụ: 45/2026/QĐ-UBND"
                    required
                  />
                </div>
                <div className="space-y-1.5">
                  <label
                    htmlFor="prop-doc-tier"
                    className="text-xs font-semibold text-[#111827]"
                  >
                    Tầng dữ liệu
                  </label>
                  <select
                    id="prop-doc-tier"
                    value={propTier}
                    onChange={(e) => setPropTier(e.target.value as DocTier)}
                    className="h-9 w-full rounded-md border border-[#E5E7EB] bg-white px-3 text-xs font-medium text-[#111827]"
                  >
                    <option value="dia_phuong">Văn bản địa phương</option>
                    <option value="trung_uong">Văn bản Trung ương</option>
                    <option value="kho_rieng">Kho riêng cơ quan</option>
                  </select>
                </div>
              </div>
              <div className="space-y-1.5">
                <label
                  htmlFor="prop-doc-title"
                  className="text-xs font-semibold text-[#111827]"
                >
                  Trích yếu văn bản
                </label>
                <Input
                  id="prop-doc-title"
                  value={propTitle}
                  onChange={(e) => setPropTitle(e.target.value)}
                  placeholder="Tên hoặc nội dung chính của văn bản"
                  required
                />
              </div>
              <div className="space-y-1.5">
                <label
                  htmlFor="prop-replaces-doc"
                  className="text-xs font-semibold text-[#111827]"
                >
                  Thay thế văn bản số hiệu (nếu có)
                </label>
                <Input
                  id="prop-replaces-doc"
                  value={propReplacesDoc}
                  onChange={(e) => setPropReplacesDoc(e.target.value)}
                  placeholder="Ví dụ: 01-HD/ĐU hoặc 12/2024/QĐ-UBND (tự động ngắt khỏi RAG khi duyệt)"
                />
              </div>
              <div className="space-y-1.5">
                <label
                  htmlFor="prop-doc-reason"
                  className="text-xs font-semibold text-[#111827]"
                >
                  Lý do đề nghị cập nhật / thay thế
                </label>
                <Textarea
                  id="prop-doc-reason"
                  value={propReason}
                  onChange={(e) => setPropReason(e.target.value)}
                  rows={3}
                  placeholder="Nêu rõ căn cứ ban hành mới hoặc điều khoản sửa đổi…"
                  required
                />
              </div>
              <DialogFooter className="gap-2">
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => setProposeOpen(false)}
                >
                  Hủy
                </Button>
                <Button
                  type="submit"
                  className="bg-[#004B8F] hover:bg-[#003B73] text-white"
                >
                  Gửi đề nghị
                </Button>
              </DialogFooter>
            </form>
          </DialogContent>
        </Dialog>

        {/* Validity & Superseded Replacement Dialog */}
        <Dialog
          open={Boolean(validityTarget)}
          onOpenChange={(open) => {
            if (!open) setValidityTarget(null);
          }}
        >
          <DialogContent className="sm:max-w-md bg-white border-[#E5E7EB]">
            <DialogHeader>
              <DialogTitle className="text-base font-bold text-[#111827]">
                Cập nhật hiệu lực & văn bản thay thế
              </DialogTitle>
            </DialogHeader>
            <form
              onSubmit={(e) => void handleSaveValidity(e)}
              className="space-y-4"
            >
              <div className="space-y-1.5">
                <label
                  htmlFor="val-status-select"
                  className="text-xs font-semibold text-[#111827]"
                >
                  Trạng thái hiệu lực
                </label>
                <select
                  id="val-status-select"
                  value={nextValidity}
                  onChange={(e) =>
                    setNextValidity(
                      e.target.value as
                        | "con_hieu_luc"
                        | "sap_het_hieu_luc"
                        | "het_hieu_luc",
                    )
                  }
                  className="h-9 w-full rounded-md border border-[#E5E7EB] bg-white px-3 text-xs font-medium text-[#111827]"
                >
                  <option value="con_hieu_luc">Còn hiệu lực</option>
                  <option value="sap_het_hieu_luc">Sắp hết hiệu lực</option>
                  <option value="het_hieu_luc">
                    Hết hiệu lực (Thu hồi khỏi RAG)
                  </option>
                </select>
              </div>
              <div className="space-y-1.5">
                <label
                  htmlFor="val-superseded-input"
                  className="text-xs font-semibold text-[#111827]"
                >
                  Số hiệu văn bản thay thế (superseded_by)
                </label>
                <Input
                  id="val-superseded-input"
                  value={supersededBy}
                  onChange={(e) => setSupersededBy(e.target.value)}
                  placeholder="Ví dụ: 102/2026/NĐ-CP"
                />
              </div>
              <div className="space-y-1.5">
                <label
                  htmlFor="val-expiry-input"
                  className="text-xs font-semibold text-[#111827]"
                >
                  Ngày hết hiệu lực
                </label>
                <Input
                  id="val-expiry-input"
                  type="date"
                  value={expiryDate}
                  onChange={(e) => setExpiryDate(e.target.value)}
                />
              </div>
              <DialogFooter className="gap-2">
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => setValidityTarget(null)}
                >
                  Đóng
                </Button>
                <Button
                  type="submit"
                  className="bg-[#004B8F] hover:bg-[#003B73] text-white"
                >
                  Lưu cập nhật
                </Button>
              </DialogFooter>
            </form>
          </DialogContent>
        </Dialog>
      </div>
    </ViewTransition>
  );
}
