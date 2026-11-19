# Bộ Trợ lý AI UBND Xã, Phường — Backend (`ubnd-ai-backend`)

Dịch vụ Backend API phục vụ 7 phân hệ nghiệp vụ UBND cấp xã, phường xây dựng trên **Python 3.12+**, **FastAPI**, **Uvicorn** và **SQLite3**.

## Deploy miễn phí trên Render.com (`plan: free`)

Repo đã tích hợp sẵn [`render.yaml`](./render.yaml) và [`Dockerfile`](./Dockerfile):
1. Vào **Render Dashboard → New → Web Service** (hoặc **New → Blueprint**), chọn repo `LuongCaoChanHuyIT/ubnd-ai-backend` (nhánh `main`).
2. Chọn **Runtime: Docker**, gói **Free**.
3. Khai báo biến môi trường:
   - `UBND_ENV=production`
   - `UBND_DB_PATH=/var/lib/ubnd-ai/ubnd_ai.db`
   - `UBND_ALLOWED_ORIGINS=https://<domain-frontend-vercel>.vercel.app`
   - `UBND_ALLOW_ORIGIN_REGEX=^https://ubnd-ai-frontend(-[a-z0-9-]+)?\.vercel\.app$`

> **Lưu ý trên gói Free của Render:** Container ngủ sau 15 phút không hoạt động; khi thức dậy hàm `init_db()` sẽ tự động khởi tạo lại 36 văn bản pháp luật chuẩn, 4 phòng ban, tài khoản RBAC mẫu và dữ liệu điều hành để sẵn sàng demo ngay.

## Cài đặt & Chạy trực tiếp bằng Python

```bash
python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt

cp .env.example .env
UBND_ENV=production \
UBND_DB_PATH=/var/lib/ubnd-ai/ubnd_ai.db \
UBND_ALLOWED_ORIGINS=https://ubnd-ai-frontend.vercel.app \
.venv/bin/uvicorn backend.main:app --host 0.0.0.0 --port 8000 --workers 1 --proxy-headers
```

## Deploy bằng Docker trên VPS / Server riêng

```bash
docker build -t ubnd-ai-backend .

docker run -d \
  --name ubnd-ai-backend \
  -p 8000:8000 \
  -v ubnd_ai_data:/var/lib/ubnd-ai \
  -e UBND_ENV=production \
  -e UBND_DB_PATH=/var/lib/ubnd-ai/ubnd_ai.db \
  -e UBND_ALLOWED_ORIGINS=https://ubnd-ai-frontend.vercel.app \
  ubnd-ai-backend
```

## Kiểm thử & CI/CD tự động (`.github/workflows/ci-deploy.yml`)

Mỗi lần push hoặc mở Pull Request vào `main`, GitHub Actions tự động chạy toàn bộ kiểm thử Python (`unittest`) và kiểm tra build Docker image. Render tự động deploy khi `main` có commit mới (hoặc có thể cấu hình thêm secret tùy chọn `RENDER_DEPLOY_HOOK_URL`).

```bash
.venv/bin/python -m unittest discover -s backend/tests -v
```
