export type PaperViewMode = "paper" | "edit";

export interface Nd30PreviewSections {
  hasStructuredHeader: boolean;
  agencyLines: string[];
  mottoLines: string[];
  symbolLine: string;
  datePlaceLine: string;
  bodyLines: string[];
  recipientLines: string[];
  signerLines: string[];
}

export function resolveEffectivePaperMode(
  mode: PaperViewMode,
  value: string,
): PaperViewMode {
  return (value ?? "").trim().length > 0 ? mode : "edit";
}

export function resolveNextPaperModeOnInput(
  currentMode: PaperViewMode,
  prevValue: string,
  nextValue: string,
): PaperViewMode {
  if ((prevValue ?? "").trim().length === 0 && (nextValue ?? "").trim().length > 0) {
    return "edit";
  }
  return currentMode;
}

function splitTwoColumnLine(line: string): [string, string] | null {
  const trimmed = line.trim();
  if (!trimmed) return null;
  const parts = trimmed.split(/\s{3,}/);
  if (parts.length >= 2) {
    return [parts[0].trim(), parts.slice(1).join(" ").trim()];
  }
  return null;
}

function splitSecondHeaderLine(line: string): [string, string] | null {
  const std = splitTwoColumnLine(line);
  if (std) return std;
  const mottoMatch = line
    .trim()
    .match(/^(.*?)\s+(Độc lập\s*-\s*Tự do\s*-\s*Hạnh phúc)\s*$/i);
  if (mottoMatch && mottoMatch[1].trim()) {
    return [mottoMatch[1].trim(), mottoMatch[2].trim()];
  }
  return null;
}

function splitThirdSymbolDateLine(line: string): [string, string] | null {
  const std = splitTwoColumnLine(line);
  if (
    std &&
    (/^Số:/i.test(std[0]) || /ngày\s+(?:\d+|\.{2,}|…)/i.test(std[1]))
  ) {
    return std;
  }
  const tightMatch = line
    .trim()
    .match(/^(Số:\s*\S+)\s+(.+?,\s*ngày\s+(?:\d+|\.{2,}|…)[\s\S]*)$/i);
  if (tightMatch) {
    return [tightMatch[1].trim(), tightMatch[2].trim()];
  }
  return null;
}

function extractFooterColumns(lines: string[]): {
  bodyLines: string[];
  recipientLines: string[];
  signerLines: string[];
} {
  const footerStart = lines.findIndex(
    (l) =>
      /^Nơi nhận\s*:/i.test(l.trim()) ||
      /^THƯ KÝ\s{3,}NGƯỜI CHỦ TRÌ\s*$/i.test(l.trim()),
  );
  if (footerStart === -1) {
    return { bodyLines: lines, recipientLines: [], signerLines: [] };
  }

  const bodyLines = [...lines.slice(0, footerStart)];
  while (bodyLines.length > 0 && bodyLines[bodyLines.length - 1].trim() === "") {
    bodyLines.pop();
  }

  const recipientLines: string[] = [];
  const signerLines: string[] = [];

  for (const rawLine of lines.slice(footerStart)) {
    if (!rawLine.trim()) continue;
    const cols = splitTwoColumnLine(rawLine);
    if (cols) {
      if (cols[0]) recipientLines.push(cols[0]);
      if (cols[1]) signerLines.push(cols[1]);
    } else if (/^\s{12,}/.test(rawLine)) {
      signerLines.push(rawLine.trim());
    } else {
      recipientLines.push(rawLine.trim());
    }
  }

  return { bodyLines, recipientLines, signerLines };
}

export function parseNd30PreviewSections(rawText: string): Nd30PreviewSections {
  const normalized = (rawText ?? "")
    .replace(/\r\n/g, "\n")
    .replace(/^\n+|\s+$/g, "");
  if (!normalized.trim()) {
    return {
      hasStructuredHeader: false,
      agencyLines: [],
      mottoLines: [],
      symbolLine: "",
      datePlaceLine: "",
      bodyLines: [],
      recipientLines: [],
      signerLines: [],
    };
  }

  const lines = normalized.split("\n");
  const firstSplit = lines[0] ? splitTwoColumnLine(lines[0]) : null;
  const secondSplit = lines[1] ? splitSecondHeaderLine(lines[1]) : null;

  const isPartyHeader =
    firstSplit !== null && /^ĐẢNG CỘNG SẢN VIỆT NAM\s*$/i.test(firstSplit[1]);
  const isQuocHieu =
    firstSplit !== null &&
    (/CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM/i.test(firstSplit[1]) || isPartyHeader);

  if (!isQuocHieu || !firstSplit) {
    const extracted = extractFooterColumns(lines);
    return {
      hasStructuredHeader: false,
      agencyLines: [],
      mottoLines: [],
      symbolLine: "",
      datePlaceLine: "",
      bodyLines: extracted.bodyLines,
      recipientLines: extracted.recipientLines,
      signerLines: extracted.signerLines,
    };
  }

  const agencyLines = [firstSplit[0]];
  const mottoLines = [firstSplit[1]];
  let cursor = 1;

  if (secondSplit) {
    agencyLines.push(secondSplit[0]);
    mottoLines.push(secondSplit[1]);
    cursor = 2;
  } else if (
    isPartyHeader &&
    lines[1] &&
    lines[1].trim() &&
    !/^Số\s*:/i.test(lines[1].trim())
  ) {
    agencyLines.push(lines[1].trim());
    cursor = 2;
  }

  let symbolLine = "";
  let datePlaceLine = "";
  if (cursor < lines.length) {
    const thirdSplit = splitThirdSymbolDateLine(lines[cursor]);
    if (thirdSplit) {
      symbolLine = thirdSplit[0];
      datePlaceLine = thirdSplit[1];
      cursor += 1;
    } else if (/^Số:/i.test(lines[cursor].trim())) {
      symbolLine = lines[cursor].trim();
      cursor += 1;
    }
  }

  while (cursor < lines.length && lines[cursor].trim() === "") {
    cursor += 1;
  }

  const extracted = extractFooterColumns(lines.slice(cursor));

  return {
    hasStructuredHeader: true,
    agencyLines,
    mottoLines,
    symbolLine,
    datePlaceLine,
    bodyLines: extracted.bodyLines,
    recipientLines: extracted.recipientLines,
    signerLines: extracted.signerLines,
  };
}

export interface Nd30CatalogEntry {
  slug: string;
  doc_type: string;
  template_title?: string;
  symbol_hint: string;
  category: string;
  description: string;
}

export const ND30_BASE_CLIENT_CATALOG: readonly Nd30CatalogEntry[] = [
  {
    slug: "cong-van",
    doc_type: "Công văn",
    symbol_hint: "Số: …/UBND-VP",
    category: "Điều hành thường xuyên",
    description: "Trao đổi nghiệp vụ, đôn đốc tiến độ, phúc đáp cơ quan cấp trên và công dân.",
  },
  {
    slug: "quyet-dinh",
    doc_type: "Quyết định",
    symbol_hint: "Số: …/QĐ-UBND",
    category: "Áp dụng pháp luật",
    description: "Thành lập tổ công tác, phê duyệt phương án, khen thưởng, xử lý hành chính.",
  },
  {
    slug: "thong-bao",
    doc_type: "Thông báo",
    symbol_hint: "Số: …/TB-UBND",
    category: "Điều hành thường xuyên",
    description: "Thông báo kết luận cuộc họp, lịch tiếp công dân, thời gian nghỉ lễ, niêm yết.",
  },
  {
    slug: "to-trinh",
    doc_type: "Tờ trình",
    symbol_hint: "Số: …/TTr-UBND",
    category: "Tham mưu trình duyệt",
    description: "Kính trình HĐND hoặc cấp trên xem xét phê duyệt chủ trương, đề án, dự toán.",
  },
  {
    slug: "bao-cao",
    doc_type: "Báo cáo",
    symbol_hint: "Số: …/BC-UBND",
    category: "Tổng hợp định kỳ",
    description: "Báo cáo tình hình KT-XH tháng/quý/năm, báo cáo chuyên đề và kết quả giải quyết.",
  },
  {
    slug: "giay-moi",
    doc_type: "Giấy mời",
    symbol_hint: "Số: …/GM-UBND",
    category: "Hội họp & Tiếp dân",
    description: "Mời họp giao ban, hội nghị triển khai nhiệm vụ, buổi đối thoại hoặc hòa giải.",
  },
  {
    slug: "ke-hoach",
    doc_type: "Kế hoạch",
    symbol_hint: "Số: …/KH-UBND",
    category: "Hoạch định & Chuyên đề",
    description: "Xác định mục tiêu, chỉ tiêu, phân công phòng ban và tiến độ tổ chức thực hiện.",
  },
  {
    slug: "bien-ban",
    doc_type: "Biên bản",
    symbol_hint: "Số: …/BB-UBND",
    category: "Hội họp & Kiểm tra",
    description: "Ghi nhận nội dung cuộc họp, kiểm tra hiện trạng trật tự đô thị, hòa giải cơ sở.",
  },
  {
    slug: "chuong-trinh",
    doc_type: "Chương trình",
    symbol_hint: "Số: …/CTr-UBND",
    category: "Hoạch định & Chuyên đề",
    description: "Chương trình công tác trọng tâm năm, quý của UBND và hệ thống chính trị.",
  },
  {
    slug: "cong-dien",
    doc_type: "Công điện",
    symbol_hint: "Số: …/CĐ-UBND",
    category: "Chỉ đạo khẩn cấp",
    description: "Chỉ đạo hỏa tốc ứng phó mưa bão, ngập úng, dịch bệnh và tình huống khẩn cấp.",
  },
  {
    slug: "huong-dan",
    doc_type: "Hướng dẫn",
    symbol_hint: "Số: …/HD-UBND",
    category: "Nghiệp vụ chuyên môn",
    description: "Hướng dẫn chi tiết quy trình thực hiện thủ tục, biểu mẫu thống kê cho khu phố.",
  },
  {
    slug: "quy-che",
    doc_type: "Quy chế",
    symbol_hint: "Số: …/QC-UBND",
    category: "Quản trị nội bộ",
    description: "Quy chế làm việc của cơ quan, quy chế phối hợp liên ngành tại địa phương.",
  },
  {
    slug: "quy-dinh",
    doc_type: "Quy định",
    symbol_hint: "Số: …/QyĐ-UBND",
    category: "Quản trị nội bộ",
    description: "Quy định quản lý tài sản công, văn thư lưu trữ, tiếp nhận phản ánh nội bộ.",
  },
  {
    slug: "phuong-an",
    doc_type: "Phương án",
    symbol_hint: "Số: …/PA-UBND",
    category: "Hoạch định & Chuyên đề",
    description: "Phương án bảo đảm ANTT, PCCC, cưỡng chế hoặc bố trí lực lượng trực cao điểm.",
  },
  {
    slug: "giay-gioi-thieu",
    doc_type: "Giấy giới thiệu",
    symbol_hint: "Số: …/GGT-UBND",
    category: "Hành chính văn phòng",
    description: "Giới thiệu cán bộ, công chức đi liên hệ công tác, xác minh hồ sơ tại đơn vị bạn.",
  },
];

export const ND124_COMPLAINT_CATALOG: readonly Nd30CatalogEntry[] = [
  {
    slug: "kn-tb-thu-ly",
    doc_type: "Thông báo",
    template_title: "Thông báo thụ lý giải quyết khiếu nại (Mẫu 03)",
    symbol_hint: "Số: …/TB-UBND",
    category: "Giải quyết khiếu nại (NĐ 124/2020)",
    description: "Thông báo thụ lý giải quyết khiếu nại lần đầu (Mẫu số 03 — NĐ 124/2020/NĐ-CP).",
  },
  {
    slug: "kn-tb-khong-thu-ly",
    doc_type: "Thông báo",
    template_title: "Thông báo không thụ lý giải quyết khiếu nại (Mẫu 04)",
    symbol_hint: "Số: …/TB-UBND",
    category: "Giải quyết khiếu nại (NĐ 124/2020)",
    description: "Thông báo không thụ lý giải quyết khiếu nại theo Điều 11 Luật Khiếu nại (Mẫu số 04).",
  },
  {
    slug: "kn-qd-xac-minh",
    doc_type: "Quyết định",
    template_title: "Quyết định xác minh nội dung khiếu nại (Mẫu 05)",
    symbol_hint: "Số: …/QĐ-UBND",
    category: "Giải quyết khiếu nại (NĐ 124/2020)",
    description: "Quyết định giao nhiệm vụ xác minh nội dung khiếu nại (Mẫu số 05 — NĐ 124/2020/NĐ-CP).",
  },
  {
    slug: "kn-bb-lam-viec",
    doc_type: "Biên bản",
    template_title: "Biên bản làm việc xác minh khiếu nại (Mẫu 06)",
    symbol_hint: "Số: …/BB-UBND",
    category: "Giải quyết khiếu nại (NĐ 124/2020)",
    description: "Biên bản làm việc với người khiếu nại / cơ quan, tổ chức liên quan (Mẫu số 06).",
  },
  {
    slug: "kn-bc-xac-minh",
    doc_type: "Báo cáo",
    template_title: "Báo cáo kết quả xác minh nội dung khiếu nại (Mẫu 13)",
    symbol_hint: "Số: …/BC-UBND",
    category: "Giải quyết khiếu nại (NĐ 124/2020)",
    description: "Báo cáo kết quả xác minh và kiến nghị hướng giải quyết khiếu nại (Mẫu số 13).",
  },
  {
    slug: "kn-bb-doi-thoai",
    doc_type: "Biên bản",
    template_title: "Biên bản đối thoại giải quyết khiếu nại (Mẫu 14)",
    symbol_hint: "Số: …/BB-UBND",
    category: "Giải quyết khiếu nại (NĐ 124/2020)",
    description: "Biên bản tổ chức đối thoại bắt buộc trước khi ban hành quyết định (Mẫu số 14).",
  },
  {
    slug: "kn-qd-giai-quyet-lan-dau",
    doc_type: "Quyết định",
    template_title: "Quyết định giải quyết khiếu nại lần đầu (Mẫu 15)",
    symbol_hint: "Số: …/QĐ-UBND",
    category: "Giải quyết khiếu nại (NĐ 124/2020)",
    description: "Quyết định giải quyết khiếu nại lần đầu của Chủ tịch UBND cấp xã (Mẫu số 15).",
  },
];

export const ND30_CLIENT_CATALOG: readonly Nd30CatalogEntry[] = [
  ...ND30_BASE_CLIENT_CATALOG,
  ...ND124_COMPLAINT_CATALOG,
];

export function validateInternalDueDate(
  internalDue: string,
  parentDue: string,
): string | null {
  const cleanInternal = (internalDue || "").trim().slice(0, 10);
  const cleanParent = (parentDue || "").trim().slice(0, 10);
  if (cleanInternal && cleanParent && cleanInternal > cleanParent) {
    return "Hạn nội bộ không được muộn hơn hạn được giao.";
  }
  return null;
}
