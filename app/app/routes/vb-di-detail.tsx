import { useEffect, useState, ViewTransition } from "react";
import { Link, useOutletContext, useParams } from "react-router";
import { ArrowLeft, CheckCircle2 } from "lucide-react";
import {
  apiRequest,
  type OutgoingDocItem,
  type WorkspaceOutletContext,
} from "~/lib/api";
import { ModuleHeader } from "~/components/workspace/module-surface";
import { DocumentPaperSheet } from "~/components/workspace/nd30-paper";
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
  const [signer, setSigner] = useState("");
  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");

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
              <div className="space-y-1">
                <label htmlFor="di-issue-num" className="font-semibold">
                  Số và ký hiệu chính thức
                </label>
                <Input
                  id="di-issue-num"
                  value={issueNum}
                  onChange={(e) => setIssueNum(e.target.value)}
                  placeholder="Ví dụ: 418/UBND-VP"
                />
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
