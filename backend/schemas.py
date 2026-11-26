import re
from typing import Literal
from urllib.parse import urlparse
from pydantic import BaseModel, ConfigDict, Field, field_validator


class TrimmedModel(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)


def _validate_email_format(val: str) -> str:
    cleaned = (val or "").strip().lower()
    if not re.fullmatch(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", cleaned):
        raise ValueError("Địa chỉ email không đúng định dạng chuẩn (ví dụ: canbo@ubnd.vn).")
    return cleaned


def _validate_safe_source_url(val: str) -> str:
    cleaned = (val or "").strip()
    if not cleaned:
        return ""
    if any(ord(ch) <= 32 or ord(ch) == 127 or ch in {"<", ">", '"', "'"} for ch in cleaned):
        raise ValueError("source_url chứa ký tự khoảng trắng hoặc ký tự không an toàn.")
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("source_url phải là đường dẫn http:// hoặc https:// có tên miền hợp lệ.")
    return cleaned

DepartmentId = Literal["VP", "KT", "VHXH", "NNMT"]
AssistantMode = Literal["soan_thao", "nghiep_vu", "tham_dinh"]
DocTier = Literal["trung_uong", "dia_phuong", "kho_rieng"]
SessionProcessAction = Literal["tom_tat", "trich_xuat", "doi_chieu", "tong_hop"]
TaskStatus = Literal["cho_xu_ly", "dang_thuc_hien", "sap_den_han", "hoan_thanh"]
PriorityLevel = Literal["thap", "trung_binh", "cao", "khan"]


class ChatRequest(TrimmedModel):
    session_id: str = Field(..., min_length=1, max_length=128)
    department_id: DepartmentId = "VP"
    mode: AssistantMode = "nghiep_vu"
    message: str = Field(..., min_length=1, max_length=10000)


class ExtendedAnalyzeRequest(TrimmedModel):
    department_id: DepartmentId = "VP"
    topic: str = Field(..., min_length=3, max_length=1000)
    context: str = Field(default="", max_length=4000)


class M02StructuredOption(BaseModel):
    code: str = Field(..., min_length=1, max_length=60)
    title: str = Field(..., min_length=5, max_length=300)
    summary: str = Field(..., min_length=15, max_length=3000)
    pros: list[str] = Field(..., min_length=1, max_length=6)
    cons: list[str] = Field(..., min_length=1, max_length=6)
    feasibility: str = Field(..., min_length=3, max_length=160)


class M02StructuredResponse(BaseModel):
    options: list[M02StructuredOption] = Field(..., min_length=3, max_length=3)

    @field_validator("options")
    @classmethod
    def validate_three_options(cls, opts: list[M02StructuredOption]) -> list[M02StructuredOption]:
        if len(opts) != 3:
            raise ValueError("Bắt buộc đúng 3 phương án tham mưu.")
        expected_codes = ("Phương án A", "Phương án B", "Phương án C")
        normalized: list[M02StructuredOption] = []
        for idx, opt in enumerate(opts):
            clean_pros = [p.strip() for p in opt.pros if p and p.strip()]
            clean_cons = [c.strip() for c in opt.cons if c and c.strip()]
            if not clean_pros or not clean_cons:
                raise ValueError("Mỗi phương án phải có ưu điểm và hạn chế cụ thể.")
            normalized.append(
                M02StructuredOption(
                    code=expected_codes[idx],
                    title=opt.title.strip(),
                    summary=opt.summary.strip(),
                    pros=clean_pros,
                    cons=clean_cons,
                    feasibility=opt.feasibility.strip(),
                )
            )
        return normalized


AuthorityMode = Literal["auto", "ubnd", "chu_tich"]


class DraftRequest(TrimmedModel):
    department_id: DepartmentId = "VP"
    doc_type: str = Field(default="Công văn", min_length=2, max_length=64)
    title: str = Field(..., min_length=3, max_length=500)
    key_points: str = Field(default="", max_length=6000)
    recipient: str = Field(default="Các bộ phận chuyên môn trực thuộc UBND", max_length=300)
    authority_mode: AuthorityMode = "auto"


class AuditRequest(TrimmedModel):
    department_id: DepartmentId = "VP"
    doc_type: str = Field(default="Công văn", min_length=2, max_length=64)
    draft_text: str = Field(..., min_length=5, max_length=50000)


class CreateDocRequest(TrimmedModel):
    doc_number: str = Field(..., min_length=2, max_length=120)
    title: str = Field(..., min_length=3, max_length=500)
    doc_type: str = Field(default="Văn bản hướng dẫn", max_length=100)
    tier: DocTier = "kho_rieng"
    department_id: Literal["VP", "KT", "VHXH", "NNMT", "ALL"] = "VP"
    issuer: str = Field(default="UBND Xã/Phường", max_length=200)
    issued_date: str = Field(default="2026-11-01", max_length=32)
    status: str = Field(default="con_hieu_luc", max_length=32)
    summary: str = Field(default="", max_length=2000)
    content: str = Field(..., min_length=5, max_length=50000)
    source_url: str = Field(default="", max_length=1000)

    @field_validator("source_url")
    @classmethod
    def check_source_url(cls, v: str) -> str:
        return _validate_safe_source_url(v)


class PatchDocRequest(TrimmedModel):
    title: str | None = Field(default=None, min_length=3, max_length=500)
    doc_type: str | None = Field(default=None, max_length=100)
    issuer: str | None = Field(default=None, max_length=200)
    issued_date: str | None = Field(default=None, max_length=32)
    status: str | None = Field(default=None, max_length=32)
    summary: str | None = Field(default=None, max_length=2000)
    content: str | None = Field(default=None, min_length=5, max_length=50000)
    source_url: str | None = Field(default=None, max_length=1000)

    @field_validator("source_url")
    @classmethod
    def check_source_url(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return _validate_safe_source_url(v)


class DocUpdateRequestCreate(TrimmedModel):
    doc_number: str = Field(..., min_length=2, max_length=120)
    title: str = Field(..., min_length=3, max_length=500)
    tier: DocTier = "trung_uong"
    department_id: DepartmentId = "VP"
    reason: str = Field(..., min_length=3, max_length=2000)
    requested_by: str = Field(default="", max_length=200)


class DocUpdateReviewRequest(BaseModel):
    status: Literal["da_duyet", "tu_choi"]
    issuer: str = Field(default="Cơ quan nhà nước có thẩm quyền", max_length=200)
    issued_date: str = Field(default="2026-11-18", max_length=32)
    doc_type: str = Field(default="Văn bản pháp quy", max_length=100)
    summary: str = Field(default="", max_length=2000)
    content: str = Field(default="", max_length=50000)
    source_url: str = Field(default="", max_length=1000)

    @field_validator("source_url")
    @classmethod
    def check_source_url(cls, v: str) -> str:
        return _validate_safe_source_url(v)


class ProcessSessionRequest(BaseModel):
    action: SessionProcessAction = "tom_tat"
    department_id: DepartmentId = "VP"


class TaskCreateRequest(TrimmedModel):
    title: str = Field(..., min_length=3, max_length=400)
    description: str = Field(default="", max_length=3000)
    department_id: DepartmentId = "VP"
    assignee: str = Field(..., min_length=2, max_length=200)
    due_date: str = Field(..., min_length=8, max_length=32)
    priority: PriorityLevel = "trung_binh"
    ref_doc_number: str = Field(default="", max_length=120)


class TaskPatchRequest(BaseModel):
    progress: int | None = Field(default=None, ge=0, le=100)
    status: TaskStatus | None = None
    remind: bool = False


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=200)
    password: str = Field(..., min_length=1, max_length=200)
    tenant_slug: str = Field(default="default", max_length=120)


class UserCreateRequest(TrimmedModel):
    email: str = Field(..., min_length=5, max_length=200)
    full_name: str = Field(..., min_length=2, max_length=200)
    position: str = Field(default="Công chức chuyên môn", max_length=200)
    role: Literal["owner", "officer"] = "officer"
    department_id: DepartmentId = "VP"
    private_repo_access: bool = True
    can_manage_docs: bool = False
    can_approve_doc_requests: bool = False
    can_manage_tasks: bool = True
    password: str = Field(default="", max_length=200)

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        return _validate_email_format(v)


class UserPatchRequest(BaseModel):
    private_repo_access: bool | None = None
    can_manage_docs: bool | None = None
    can_approve_doc_requests: bool | None = None
    can_manage_tasks: bool | None = None
    role: Literal["owner", "officer"] | None = None
    active: bool | None = None
    new_password: str | None = Field(default=None, max_length=200)


class InstructionUpdateRequest(TrimmedModel):
    instruction: str = Field(..., min_length=5, max_length=8000)


class ConnectorUpdateRequest(TrimmedModel):
    name: str = Field(..., min_length=2, max_length=200)
    provider: str = Field(default="google-gemini", max_length=64)
    base_url: str = Field(
        default="https://generativelanguage.googleapis.com",
        min_length=8,
        max_length=500,
    )
    model_name: str = Field(..., min_length=2, max_length=120)
    api_key: str | None = Field(default=None, max_length=500)
    active: bool = False

    @field_validator("base_url")
    @classmethod
    def check_base_url(cls, v: str) -> str:
        from backend.services.llm_gateway import validate_safe_connector_base_url

        return validate_safe_connector_base_url(v)


class ConnectorProbeRequest(BaseModel):
    provider: str | None = Field(default=None, max_length=64)
    base_url: str | None = Field(default=None, max_length=500)
    model_name: str | None = Field(default=None, max_length=120)
    api_key: str | None = Field(default=None, max_length=500)

    @field_validator("base_url")
    @classmethod
    def check_probe_base_url(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return v
        from backend.services.llm_gateway import validate_safe_connector_base_url

        return validate_safe_connector_base_url(v)


class CloneTenantRequest(TrimmedModel):
    commune_name: str = Field(..., min_length=3, max_length=200)
    admin_email: str = Field(..., min_length=5, max_length=200)

    @field_validator("admin_email")
    @classmethod
    def check_admin_email(cls, v: str) -> str:
        return _validate_email_format(v)


CanonicalRbacRoleLiteral = Literal[
    "super_admin",
    "ward_admin",
    "agency_leader",
    "dept_head",
    "clerk",
    "specialist",
]


class WardProfileUpdate(TrimmedModel):
    code: str | None = Field(default=None, min_length=2, max_length=80)
    name: str | None = Field(default=None, min_length=3, max_length=200)
    unit_type: Literal["Phường", "Xã", "Đặc khu"] | None = None
    province_name: str | None = Field(default=None, max_length=160)
    address: str | None = Field(default=None, max_length=300)
    status: Literal["hoat_dong", "ngung"] | None = None


class AgencyCreate(TrimmedModel):
    code: str = Field(..., min_length=2, max_length=32)
    short_name: str = Field(..., min_length=2, max_length=32)
    name: str = Field(..., min_length=3, max_length=200)
    is_default: bool = False


class AgencyUpdate(TrimmedModel):
    short_name: str | None = Field(default=None, max_length=32)
    name: str | None = Field(default=None, max_length=200)
    status: Literal["hoat_dong", "ngung"] | None = None


class DepartmentOrgCreate(TrimmedModel):
    id: str = Field(..., min_length=2, max_length=32)
    code: str = Field(..., min_length=2, max_length=32)
    name: str = Field(..., min_length=3, max_length=200)
    short_code: str = Field(default="", max_length=32)
    agency_id: str = Field(default="UBND", max_length=32)
    scope_summary: str = Field(default="", max_length=1000)
    instruction: str = Field(default="", max_length=8000)
    leader_email: str = Field(default="", max_length=200)
    field_codes: list[str] = Field(default_factory=list)


class DepartmentOrgPatch(TrimmedModel):
    name: str | None = Field(default=None, max_length=200)
    short_code: str | None = Field(default=None, max_length=32)
    agency_id: str | None = Field(default=None, max_length=32)
    scope_summary: str | None = Field(default=None, max_length=1000)
    instruction: str | None = Field(default=None, max_length=8000)
    leader_email: str | None = Field(default=None, max_length=200)
    field_codes: list[str] | None = None
    active: bool | None = None


class AdminFieldCreate(TrimmedModel):
    code: str = Field(..., min_length=2, max_length=24)
    name: str = Field(..., min_length=2, max_length=160)
    department_id: str = Field(default="VP", max_length=32)
    description: str = Field(default="", max_length=600)


class AdminFieldUpdate(TrimmedModel):
    name: str | None = Field(default=None, max_length=160)
    department_id: str | None = Field(default=None, max_length=32)
    description: str | None = Field(default=None, max_length=600)
    status: Literal["dang_dung", "ngung"] | None = None


class OfficerOrgCreate(TrimmedModel):
    email: str = Field(..., min_length=5, max_length=200)
    full_name: str = Field(..., min_length=2, max_length=200)
    position: str = Field(default="Chuyên viên", max_length=200)
    rbac_role: CanonicalRbacRoleLiteral = "specialist"
    agency_id: str = Field(default="UBND", max_length=32)
    department_id: str = Field(default="VP", max_length=32)
    staff_code: str = Field(default="", max_length=40)
    phone: str = Field(default="", max_length=32)
    password: str = Field(default="", max_length=200)
    private_repo_access: bool = True

    @field_validator("email")
    @classmethod
    def check_officer_email(cls, v: str) -> str:
        return _validate_email_format(v)


class OfficerOrgPatch(TrimmedModel):
    full_name: str | None = Field(default=None, max_length=200)
    position: str | None = Field(default=None, max_length=200)
    rbac_role: CanonicalRbacRoleLiteral | None = None
    agency_id: str | None = Field(default=None, max_length=32)
    department_id: str | None = Field(default=None, max_length=32)
    staff_code: str | None = Field(default=None, max_length=40)
    phone: str | None = Field(default=None, max_length=32)
    active: bool | None = None
    new_password: str | None = Field(default=None, max_length=200)


class ProfileUpdateRequest(TrimmedModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    phone: str | None = Field(default=None, max_length=32)
    position: str | None = Field(default=None, max_length=200)
    home_launcher_mode: bool | None = None


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=200)
    new_password: str = Field(..., min_length=6, max_length=200)


class SecuritySettingsPatch(TrimmedModel):
    two_fa_enabled: bool | None = None
    telegram_linked: bool | None = None
    telegram_handle: str | None = Field(default=None, max_length=100)


class BotIntegrationPatch(TrimmedModel):
    telegram_bot_name: str = Field(default="NEXGOV_BOT", max_length=120)
    zalo_oa_name: str = Field(default="UBND Phường Số", max_length=160)
    webhook_enabled: bool = False


class ConversationCreateRequest(TrimmedModel):
    title: str = Field(default="Cuộc trò chuyện mới", max_length=240)
    mode: str = Field(default="nghiep_vu", max_length=32)
    is_sensitive: bool = False


class ConversationRenameRequest(TrimmedModel):
    title: str = Field(..., min_length=1, max_length=240)


class ConversationMessageSendRequest(TrimmedModel):
    message: str = Field(default="", max_length=12000)
    mode: str | None = Field(default=None, max_length=32)
    air_gapped: bool = False
    edit_message_id: int | None = None
    regenerate_last: bool = False


class MessageFeedbackRequest(TrimmedModel):
    rating: Literal["helpful", "unhelpful"]
    comment: str = Field(default="", max_length=2000)


class NotebookCreateRequest(TrimmedModel):
    title: str = Field(..., min_length=2, max_length=240)
    description: str = Field(default="", max_length=1000)
    is_shared: bool = False


class NotebookPatchRequest(TrimmedModel):
    title: str | None = Field(default=None, min_length=2, max_length=240)
    description: str | None = Field(default=None, max_length=1000)
    is_shared: bool | None = None


class NotebookAskRequest(TrimmedModel):
    question: str = Field(default="", max_length=8000)
    quick_action: Literal[
        "tom_tat", "cau_hoi_thuong_gap", "dong_thoi_gian", "viec_can_lam"
    ] | None = None


class KbFolderCreateRequest(TrimmedModel):
    name: str = Field(..., min_length=2, max_length=160)
    parent_id: int | None = None


class DocValidityPatchRequest(TrimmedModel):
    validity_status: Literal["con_hieu_luc", "sap_het_hieu_luc", "het_hieu_luc"]
    superseded_by: str = Field(default="", max_length=160)
    expiry_date: str = Field(default="", max_length=32)

