import { useEffect, useRef, useState, ViewTransition } from "react";
import { Link, useNavigate, useOutletContext } from "react-router";
import { ArrowLeft, CheckCircle2, Sparkles, Upload } from "lucide-react";
import {
  apiMultipartRequest,
  apiRequest,
  type IncomingDocItem,
  type WorkspaceOutletContext,
} from "~/lib/api";
import { ModuleHeader } from "~/components/workspace/module-surface";
import { Badge } from "~/components/ui/badge";
import { Button } from "~/components/ui/button";
import { Input } from "~/components/ui/input";
import { Textarea } from "~/components/ui/textarea";

export function meta() {
  return [{ title: "Tạo văn bản đến | Workspace - Trợ lý cơ sở" }];
}

export default function VbDenTaoPage() {
  const ctx = useOutletContext<WorkspaceOutletContext>();
  const navigate = useNavigate();
  const mainFileRef = useRef<HTMLInputElement | null>(null);
  const attachFileRef = useRef<HTMLInputElement | null>(null);

  const todayIso = new Date().toISOString().slice(0, 10);
  const [mainFile, setMainFile] = useState<File | null>(null);
  const [extraFiles, setExtraFiles] = useState<File[]>([]);
  const [extracting, setExtracting] = useState(false);
  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [extractBanner, setExtractBanner] = useState("");
  const [recentDocs, setRecentDocs] = useState<IncomingDocItem[]>([]);

  // 13 Clerical Fields
  const [formState, setFormState] = useState({
    arrival_number: "",
    doc_number: "",
    issued_date: todayIso,
    received_date: todayIso,
    doc_type: "Công văn",
    issuer: "",
    field_code: "HC",
    title: "",
    urgency: "thuong" as "thuong" | "khan" | "thuong_khan" | "hoa_toc",
    security_level: "thuong" as "thuong" | "mat" | "toi_mat",
    signer: "",
    due_date: "",
    assigned_to: "",
    department_id: "VP",
    extracted_text: "",
  });

  useEffect(() => {
    apiRequest<{ documents: IncomingDocItem[] }>("/api/van-ban/den")
      .then((res) => setRecentDocs((res.documents || []).slice(0, 6)))
      .catch(() => setRecentDocs([]));
  }, [ctx.currentUser?.email, ctx.activeTenantSlug]);

  async function handleAiExtract() {
    if (!mainFile || extracting) return;
    setExtracting(true);
    setErrorMsg("");
    setExtractBanner("");
    try {
      const fd = new FormData();
      fd.append("main_file", mainFile);
      const res = await apiMultipartRequest<{
        extracted: {
          doc_number: string;
          issued_date: string;
          received_date: string;
          doc_type: string;
          issuer: string;
          field_code: string;
          title: string;
          urgency: "thuong" | "khan" | "thuong_khan" | "hoa_toc";
          security_level: "thuong" | "mat" | "toi_mat";
          signer: string;
          suggested_due_date: string;
          extracted_text: string;
        };
      }>("/api/van-ban/den/extract", fd);
      const ex = res.extracted;
      setFormState((prev) => ({
        ...prev,
        doc_number: ex.doc_number || prev.doc_number,
        issued_date: ex.issued_date || prev.issued_date,
        received_date: ex.received_date || prev.received_date,
        doc_type: ex.doc_type || prev.doc_type,
        issuer: ex.issuer || prev.issuer,
        field_code: ex.field_code || prev.field_code,
        title: ex.title || prev.title,
        urgency: ex.urgency || prev.urgency,
        security_level: ex.security_level || prev.security_level,
        signer: ex.signer || prev.signer,
        due_date: ex.suggested_due_date || prev.due_date,
        extracted_text: ex.extracted_text || "",
      }));
      setExtractBanner(
        "Đã tự động nhận diện số hiệu, ngày ban hành, cơ quan và trích yếu từ tệp đính kèm.",
      );
    } catch (err) {
      setErrorMsg(
        err instanceof Error
          ? err.message
          : "Không thể trích xuất siêu dữ liệu bằng AI.",
      );
    } finally {
      setExtracting(false);
    }
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!formState.doc_number.trim() || !formState.title.trim() || saving) return;
    setSaving(true);
    setErrorMsg("");
    try {
      const res = await apiRequest<{ document: IncomingDocItem }>(
        "/api/van-ban/den",
        {
          method: "POST",
          body: {
            arrival_number: formState.arrival_number
              ? Number(formState.arrival_number)
              : null,
            doc_number: formState.doc_number.trim(),
            issued_date: formState.issued_date,
            received_date: formState.received_date,
            doc_type: formState.doc_type,
            issuer: formState.issuer.trim() || "Cơ quan cấp trên",
            field_code: formState.field_code,
            title: formState.title.trim(),
            urgency: formState.urgency,
            security_level: formState.security_level,
            signer: formState.signer.trim(),
            due_date: formState.due_date,
            assigned_to: formState.assigned_to.trim(),
            department_id: formState.department_id,
            extracted_text: formState.extracted_text,
            attachments: extraFiles.map((f) => ({ name: f.name, size: f.size })),
          },
        },
      );
      navigate(`/van-ban/den/${res.document.id}`);
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Không thể vào sổ văn bản đến.",
      );
    } finally {
      setSaving(false);
    }
  }

  return (
    <ViewTransition>
      <div className="space-y-5">
        <ModuleHeader.Root>
          <ModuleHeader.Content>
            <ModuleHeader.Eyebrow>
              VĂN THƯ LƯU TRỮ · TIẾP NHẬN BÓC TÁCH BẰNG AI
            </ModuleHeader.Eyebrow>
            <ModuleHeader.Title>Tạo văn bản đến</ModuleHeader.Title>
            <ModuleHeader.Description>
              Tải tệp văn bản chính để AI tự động điền 13 trường nghiệp vụ văn thư chuẩn Nghị định 30/2020/NĐ-CP trước khi vào sổ và phân công xử lý.
            </ModuleHeader.Description>
          </ModuleHeader.Content>
          <ModuleHeader.Actions>
            <Link
              to="/van-ban/den"
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#E5E7EB] bg-white px-3 py-2 text-xs font-semibold text-[#111827] hover:bg-[#F3F4F6]"
            >
              <ArrowLeft aria-hidden="true" className="h-4 w-4" />
              Sổ văn bản đến
            </Link>
          </ModuleHeader.Actions>
        </ModuleHeader.Root>

        {errorMsg && (
          <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-[#B91C1C]">
            {errorMsg}
          </div>
        )}
        {extractBanner && (
          <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-medium text-[#15803D] flex items-center gap-2">
            <CheckCircle2 aria-hidden="true" className="h-4 w-4 shrink-0" />
            <span>{extractBanner}</span>
          </div>
        )}

        <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
          {/* Left 8 cols: AI Dropzone + 13-Field Clerical Form */}
          <form
            onSubmit={(e) => void handleSubmit(e)}
            className="xl:col-span-8 space-y-5"
          >
            <section className="rounded-xl border border-[#E5E7EB] bg-white p-4 space-y-3">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                <div className="rounded-xl border border-dashed border-[#004B8F]/40 bg-[#EBF4FC]/40 p-3.5 space-y-2">
                  <label
                    htmlFor="intake-main-file"
                    className="block text-xs font-bold text-[#004B8F]"
                  >
                    Văn bản chính * (.pdf, .docx, .txt)
                  </label>
                  <Input
                    ref={mainFileRef}
                    id="intake-main-file"
                    type="file"
                    accept=".pdf,.docx,.txt,.md"
                    onChange={(e) => setMainFile(e.target.files?.[0] ?? null)}
                    className="bg-white text-xs"
                  />
                </div>
                <div className="rounded-xl border border-dashed border-[#D1D5DB] bg-[#F9FAFB] p-3.5 space-y-2">
                  <label
                    htmlFor="intake-extra-files"
                    className="block text-xs font-bold text-[#374151]"
                  >
                    Tệp đính kèm / phụ lục (.xlsx, .pdf, .docx)
                  </label>
                  <Input
                    ref={attachFileRef}
                    id="intake-extra-files"
                    type="file"
                    multiple
                    accept=".xlsx,.pdf,.docx,.txt,.csv"
                    onChange={(e) =>
                      setExtraFiles(Array.from(e.target.files || []))
                    }
                    className="bg-white text-xs"
                  />
                </div>
              </div>

              <div className="flex items-center justify-between gap-2 pt-1">
                <span className="text-[11px] text-[#6B7280]">
                  Chọn tệp văn bản chính rồi bấm nút bên phải để bóc tách tự động 13 trường.
                </span>
                <Button
                  type="button"
                  disabled={!mainFile || extracting}
                  onClick={() => void handleAiExtract()}
                  className="bg-[#6D28D9] hover:bg-[#5B21B6] text-white text-xs font-semibold"
                >
                  <Sparkles aria-hidden="true" className="h-3.5 w-3.5 mr-1.5" />
                  {extracting ? "Đang phân tích…" : "Trích xuất bằng AI"}
                </Button>
              </div>
            </section>

            {/* 13 Clerical Fields */}
            <section className="rounded-xl border border-[#E5E7EB] bg-white p-4 space-y-4 text-xs">
              <h3 className="text-xs font-bold uppercase tracking-wider text-[#4B5563]">
                Thông tin đăng ký sổ văn thư (13 trường chuẩn)
              </h3>

              <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
                <div className="space-y-1">
                  <label htmlFor="f-arrival-number" className="font-semibold">
                    1. Số đến
                  </label>
                  <Input
                    id="f-arrival-number"
                    name="arrival_number"
                    type="number"
                    value={formState.arrival_number}
                    onChange={(e) =>
                      setFormState({ ...formState, arrival_number: e.target.value })
                    }
                    placeholder="Tự cấp tiếp theo"
                  />
                </div>
                <div className="space-y-1">
                  <label htmlFor="f-doc-number" className="font-semibold">
                    2. Số ký hiệu *
                  </label>
                  <Input
                    id="f-doc-number"
                    name="doc_number"
                    value={formState.doc_number}
                    onChange={(e) =>
                      setFormState({ ...formState, doc_number: e.target.value })
                    }
                    placeholder="1729/STP-PBGDPL"
                    required
                  />
                </div>
                <div className="space-y-1">
                  <label htmlFor="f-issued-date" className="font-semibold">
                    3. Ngày ban hành *
                  </label>
                  <Input
                    id="f-issued-date"
                    name="issued_date"
                    type="date"
                    value={formState.issued_date}
                    onChange={(e) =>
                      setFormState({ ...formState, issued_date: e.target.value })
                    }
                    required
                  />
                </div>
                <div className="space-y-1">
                  <label htmlFor="f-received-date" className="font-semibold">
                    4. Ngày tiếp nhận *
                  </label>
                  <Input
                    id="f-received-date"
                    name="received_date"
                    type="date"
                    value={formState.received_date}
                    onChange={(e) =>
                      setFormState({ ...formState, received_date: e.target.value })
                    }
                    required
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div className="space-y-1">
                  <label htmlFor="f-doc-type" className="font-semibold">
                    5. Loại văn bản
                  </label>
                  <Input
                    id="f-doc-type"
                    name="doc_type"
                    value={formState.doc_type}
                    onChange={(e) =>
                      setFormState({ ...formState, doc_type: e.target.value })
                    }
                  />
                </div>
                <div className="space-y-1">
                  <label htmlFor="f-issuer" className="font-semibold">
                    6. Cơ quan ban hành *
                  </label>
                  <Input
                    id="f-issuer"
                    name="issuer"
                    value={formState.issuer}
                    onChange={(e) =>
                      setFormState({ ...formState, issuer: e.target.value })
                    }
                    placeholder="Sở Tư pháp TP. Hồ Chí Minh"
                    required
                  />
                </div>
                <div className="space-y-1">
                  <label htmlFor="f-field-code" className="font-semibold">
                    7. Lĩnh vực
                  </label>
                  <select
                    id="f-field-code"
                    name="field_code"
                    value={formState.field_code}
                    onChange={(e) =>
                      setFormState({ ...formState, field_code: e.target.value })
                    }
                    className="h-9 w-full rounded-md border border-[#E5E7EB] bg-white px-2.5"
                  >
                    {[
                      "HC",
                      "TP",
                      "KT",
                      "DD",
                      "DT",
                      "MT",
                      "VHXH",
                      "LDTBXH",
                      "GD",
                      "YT",
                      "ANTT",
                      "CCHC",
                      "CNTT",
                      "GT",
                      "KHAC",
                    ].map((fc) => (
                      <option key={fc} value={fc}>
                        {fc}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="space-y-1">
                <label htmlFor="f-title" className="font-semibold">
                  8. Trích yếu nội dung *
                </label>
                <Textarea
                  id="f-title"
                  name="title"
                  rows={2}
                  value={formState.title}
                  onChange={(e) =>
                    setFormState({ ...formState, title: e.target.value })
                  }
                  placeholder="Về việc…"
                  required
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div className="space-y-1">
                  <label htmlFor="f-urgency-sel" className="font-semibold">
                    9. Độ khẩn
                  </label>
                  <select
                    id="f-urgency-sel"
                    name="urgency"
                    value={formState.urgency}
                    onChange={(e) =>
                      setFormState({
                        ...formState,
                        urgency: e.target.value as
                          | "thuong"
                          | "khan"
                          | "thuong_khan"
                          | "hoa_toc",
                      })
                    }
                    className="h-9 w-full rounded-md border border-[#E5E7EB] bg-white px-2.5"
                  >
                    <option value="thuong">Thường</option>
                    <option value="khan">Khẩn</option>
                    <option value="thuong_khan">Thượng khẩn</option>
                    <option value="hoa_toc">Hỏa tốc</option>
                  </select>
                </div>
                <div className="space-y-1">
                  <label htmlFor="f-sec-sel" className="font-semibold">
                    10. Độ mật
                  </label>
                  <select
                    id="f-sec-sel"
                    name="security_level"
                    value={formState.security_level}
                    onChange={(e) =>
                      setFormState({
                        ...formState,
                        security_level: e.target.value as
                          | "thuong"
                          | "mat"
                          | "toi_mat",
                      })
                    }
                    className="h-9 w-full rounded-md border border-[#E5E7EB] bg-white px-2.5"
                  >
                    <option value="thuong">Thường</option>
                    <option value="mat">Mật (Giới hạn truy cập)</option>
                    <option value="toi_mat">Tối mật</option>
                  </select>
                </div>
                <div className="space-y-1">
                  <label htmlFor="f-signer" className="font-semibold">
                    11. Người ký
                  </label>
                  <Input
                    id="f-signer"
                    name="signer"
                    value={formState.signer}
                    onChange={(e) =>
                      setFormState({ ...formState, signer: e.target.value })
                    }
                    placeholder="Họ tên người ký ban hành"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="space-y-1">
                  <label htmlFor="f-due-date" className="font-semibold">
                    12. Hạn xử lý
                  </label>
                  <Input
                    id="f-due-date"
                    name="due_date"
                    type="date"
                    value={formState.due_date}
                    onChange={(e) =>
                      setFormState({ ...formState, due_date: e.target.value })
                    }
                  />
                </div>
                <div className="space-y-1">
                  <label htmlFor="f-assigned-to" className="font-semibold">
                    13. Phân công xử lý (Email cán bộ)
                  </label>
                  <Input
                    id="f-assigned-to"
                    name="assigned_to"
                    value={formState.assigned_to}
                    onChange={(e) =>
                      setFormState({ ...formState, assigned_to: e.target.value })
                    }
                    placeholder="Ví dụ: canbo.vhxh@ubnd.vn"
                  />
                </div>
              </div>

              <div className="pt-2 flex justify-end">
                <Button
                  type="submit"
                  disabled={saving}
                  className="bg-[#004B8F] hover:bg-[#003B73] text-white font-semibold"
                >
                  <Upload aria-hidden="true" className="h-4 w-4 mr-1.5" />
                  {saving ? "Đang ghi sổ…" : "Vào sổ văn bản đến"}
                </Button>
              </div>
            </section>
          </form>

          {/* Right 4 cols: Recent History */}
          <aside
            aria-label="Lịch sử tiếp nhận văn bản đến gần đây"
            className="xl:col-span-4 rounded-xl border border-[#E5E7EB] bg-white p-4 space-y-3 h-fit"
          >
            <h3 className="text-xs font-bold uppercase tracking-wider text-[#4B5563]">
              Lịch sử gần đây
            </h3>
            {recentDocs.length === 0 ? (
              <p className="text-xs text-[#6B7280]">Chưa có văn bản tiếp nhận gần đây.</p>
            ) : (
              <div className="divide-y divide-[#F3F4F6]">
                {recentDocs.map((d) => (
                  <div key={d.id} className="py-2.5 space-y-1 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <Link
                        to={`/van-ban/den/${d.id}`}
                        className="font-mono font-bold text-[#004B8F] hover:underline"
                      >
                        #{d.arrival_number} · {d.doc_number}
                      </Link>
                      <Badge variant="outline" className="text-[10px]">
                        {d.field_code}
                      </Badge>
                    </div>
                    <p className="text-[#111827] line-clamp-2 font-medium">{d.title}</p>
                  </div>
                ))}
              </div>
            )}
          </aside>
        </div>
      </div>
    </ViewTransition>
  );
}
