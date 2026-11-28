import { useEffect, useState, ViewTransition } from "react";
import { Link, useOutletContext, useParams } from "react-router";
import { ArrowLeft, CheckCircle2, Hash } from "lucide-react";
import {
  apiRequest,
  type OutgoingDocItem,
  type WorkspaceOutletContext,
} from "~/lib/api";
import { ModuleHeader } from "~/components/workspace/module-surface";
import { DocumentPaperSheet } from "~/components/workspace/nd30-paper";
import { Badge } from "~/components/ui/badge";
import { Button } from "~/components/ui/button";
import { Input } from "~/components/ui/input";

export function meta() {
  return [{ title: "Chi tiết Văn bản đi | Workspace - Trợ lý cơ sở" }];
}

export default function VbDiDetailPage() {
  const { docId } = useParams();
  const ctx = useOutletContext<WorkspaceOutletContext>();
  const [doc, setDoc] = useState<OutgoingDocItem | null>(null);
  const [issueNum, setIssueNum] = useState("");
  const [suggestedNum, setSuggestedNum] = useState("");
  const [signer, setSigner] = useState("");
  const [saving, setSaving] = useState(false);
  const [fetchingNext, setFetchingNext] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");

  async function fetchNextIssueNumber(
    docType: string,
    departmentId: string,
    agencyId: string,
    applyImmediately = false,
  ) {
    setFetchingNext(true);
    try {
      const qs = new URLSearchParams({
        doc_type: docType || "Công văn",
        department_id: departmentId || "VP",
        agency_id: agencyId || "UBND",
      });
      const res = await apiRequest<{
        suggested_issue_number: string;
        next_seq: number;
        year: number;
      }>(`/api/van-ban/di/next-number?${qs.toString()}`);
      setSuggestedNum(res.suggested_issue_number);
      if (applyImmediately) {
        setIssueNum(res.suggested_issue_number);
      }
    } catch {
      // ignore suggestion fetch errors
    } finally {
      setFetchingNext(false);
    }
  }

  async function loadDetail() {
    if (!docId) return;
    setErrorMsg("");
    try {
      const res = await apiRequest<{ document: OutgoingDocItem }>(
        `/api/van-ban/di/${docId}`,
      );
      setDoc(res.document);
      setIssueNum(res.document.issue_number || "");
      setSigner(res.document.signer || "");
      if (!res.document.issue_number) {
        void fetchNextIssueNumber(
          res.document.doc_type,
          res.document.department_id,
          res.document.agency_id,
          false,
        );
      }
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Không thể mở văn bản đi.",
      );
    }
  }

  useEffect(() => {
    void loadDetail();
  }, [docId, ctx.currentUser?.email, ctx.activeTenantSlug]);

  async function handleIssueNumber(e: React.FormEvent) {
    e.preventDefault();
    if (!docId || saving) return;
    setSaving(true);
    setErrorMsg("");
    try {
      const res = await apiRequest<{ document: OutgoingDocItem }>(
        `/api/van-ban/di/${docId}`,
        {
          method: "PATCH",
          body: {
            issue_number: issueNum.trim(),
            signer: signer.trim(),
            status: issueNum.trim() ? "hoan_thanh" : "cho_ky",
          },
        },
      );
      setDoc(res.document);
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Không thể cấp số phát hành.",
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
              VĂN BẢN ĐI · TRANG GIẤY NGHỊ ĐỊNH 30 & CẤP SỐ PHÁT HÀNH
            </ModuleHeader.Eyebrow>
            <ModuleHeader.Title>
              {doc ? doc.title : "Chi tiết văn bản đi"}
            </ModuleHeader.Title>
          </ModuleHeader.Content>
          <ModuleHeader.Actions>
            <Link
              to="/van-ban/di"
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#E5E7EB] bg-white px-3 py-2 text-xs font-semibold text-[#111827]"
            >
              <ArrowLeft aria-hidden="true" className="h-4 w-4" />
              Sổ văn bản đi
            </Link>
          </ModuleHeader.Actions>
        </ModuleHeader.Root>

        {errorMsg && (
          <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-[#B91C1C]">
            {errorMsg}
          </div>
        )}

        {doc && (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
            <div className="lg:col-span-8">
              <DocumentPaperSheet.Canvas text={doc.content} />
            </div>

            <form
              onSubmit={(e) => void handleIssueNumber(e)}
              className="lg:col-span-4 rounded-xl border border-[#E5E7EB] bg-white p-4 space-y-3 text-xs h-fit"
            >
              <h3 className="text-sm font-bold text-[#111827]">
                Cấp số phát hành
              </h3>
              {doc.incoming_doc_id && (
                <div className="flex items-center justify-between gap-2 rounded-lg border border-[#E5E7EB] bg-[#F9FAFB] px-2.5 py-2">
                  <span className="text-[#4B5563]">Hồ sơ phúc đáp:</span>
                  <Link
                    to={`/van-ban/den/${doc.incoming_doc_id}`}
                    className="font-mono font-bold tabular-nums text-[#004B8F] hover:underline"
                  >
                    Văn bản đến #{doc.incoming_doc_id}
                  </Link>
                </div>
              )}
              {doc.task_id && (
                <div className="flex items-center justify-between gap-2 rounded-lg border border-[#E5E7EB] bg-[#F9FAFB] px-2.5 py-2">
                  <span className="text-[#4B5563]">Nhiệm vụ liên kết:</span>
                  <Link
                    to="/van-ban/cong-viec"
                    className="font-mono font-bold tabular-nums text-[#004B8F] hover:underline"
                  >
                    Công việc #{doc.task_id}
                  </Link>
                </div>
              )}
              <div className="space-y-1">
                <div className="flex items-center justify-between gap-2">
                  <label htmlFor="di-issue-num" className="font-semibold">
                    Số và ký hiệu chính thức
                  </label>
                  <button
                    type="button"
                    disabled={fetchingNext}
                    onClick={() => {
                      if (suggestedNum && !issueNum) {
                        setIssueNum(suggestedNum);
                      } else if (doc) {
                        void fetchNextIssueNumber(
                          doc.doc_type,
                          doc.department_id,
                          doc.agency_id,
                          true,
                        );
                      }
                    }}
                    className="inline-flex items-center gap-1 rounded border border-[#004B8F]/30 bg-[#EBF4FC] px-2 py-0.5 text-[11px] font-semibold text-[#004B8F] hover:bg-[#CFE3F7] transition-colors"
                  >
                    <Hash aria-hidden="true" className="h-3 w-3" />
                    Lấy số tự động
                  </button>
                </div>
                <Input
                  id="di-issue-num"
                  value={issueNum}
                  onChange={(e) => setIssueNum(e.target.value)}
                  placeholder={
                    suggestedNum
                      ? `Gợi ý số kế tiếp: ${suggestedNum}`
                      : "Ví dụ: 419/UBND-VP"
                  }
                />
                {suggestedNum && !issueNum && (
                  <div className="pt-0.5">
                    <Badge
                      variant="outline"
                      className="font-mono tabular-nums text-[11px] border-[#E5E7EB]"
                    >
                      Số kế tiếp khả dụng: {suggestedNum}
                    </Badge>
                  </div>
                )}
              </div>
              <div className="space-y-1">
                <label htmlFor="di-signer" className="font-semibold">
                  Người ký ban hành
                </label>
                <Input
                  id="di-signer"
                  value={signer}
                  onChange={(e) => setSigner(e.target.value)}
                  placeholder="Chủ tịch UBND Phường"
                />
              </div>
              <Button
                type="submit"
                disabled={saving}
                className="w-full bg-[#15803D] hover:bg-[#166534] text-white font-semibold"
              >
                <CheckCircle2 aria-hidden="true" className="h-3.5 w-3.5 mr-1.5" />
                {saving ? "Đang lưu…" : "Xác nhận cấp số & phát hành"}
              </Button>
            </form>
          </div>
        )}
      </div>
    </ViewTransition>
  );
}
