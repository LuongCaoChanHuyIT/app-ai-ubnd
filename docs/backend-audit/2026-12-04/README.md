# Backend audit — 04/12/2026

Đọc [báo cáo](backend-audit-report.md), [backlog](remediation-plan.md), [quy tắc](business-rules.md), [nguồn pháp lý](legal-sources.md) và [coverage](endpoint-coverage.csv).

findings.json liên kết lỗi với endpoint/test; source-index.json là chỉ mục cấu trúc, không chứng minh guard đúng.

Từ root với venv đã cài requirements và Node/npm/rsync trên PATH:

    .venv/bin/python -W error::ResourceWarning docs/backend-audit/2026-12-04/run_audit.py

Exit 1 hiện tại là đúng vì còn regression đỏ; không skip/expectedFailure. Kiểm tra cả stderr về ResourceWarning. Runner ghi đè bằng chứng mới, không dùng log cũ để tuyên bố đã sửa.
