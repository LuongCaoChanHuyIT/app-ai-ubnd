from contextlib import asynccontextmanager
from datetime import datetime, timezone
import os
from typing import AsyncIterator

from fastapi import FastAPI, Query, Request
from fastapi.middleware.cors import CORSMiddleware

from backend.db import init_db
from backend.routers.ai_conversations import router as ai_conversations_router
from backend.routers.auth_router import router as auth_router
from backend.routers.dispatches_and_tasks import router as dispatches_and_tasks_router
from backend.routers.docs_and_files import router as docs_and_files_router
from backend.routers.drafting_v2 import router as drafting_v2_router
from backend.routers.executive_ops import router as executive_ops_router
from backend.routers.notebooks_and_kb import router as notebooks_and_kb_router
from backend.routers.ops_and_admin import router as ops_and_admin_router
from backend.routers.org_and_profile import router as org_and_profile_router
from backend.routers.workspace import router as workspace_router

DEFAULT_DEV_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    init_db()
    yield


def _resolve_allowed_origins() -> list[str]:
    raw = os.environ.get("UBND_ALLOWED_ORIGINS", "").strip()
    if not raw:
        return list(DEFAULT_DEV_ORIGINS)
    parsed = [item.strip().rstrip("/") for item in raw.split(",") if item.strip().rstrip("/")]
    return parsed or list(DEFAULT_DEV_ORIGINS)


def _resolve_allow_origin_regex() -> str | None:
    raw = os.environ.get("UBND_ALLOW_ORIGIN_REGEX", "").strip()
    return raw or None


def create_app() -> FastAPI:
    is_prod = os.environ.get("UBND_ENV", "development").strip().lower() == "production"
    application = FastAPI(
        title="Bộ Trợ lý AI UBND Xã, Phường — Backend API",
        version="1.0.0",
        lifespan=lifespan,
        docs_url=None if is_prod else "/docs",
        redoc_url=None if is_prod else "/redoc",
        openapi_url=None if is_prod else "/openapi.json",
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=_resolve_allowed_origins(),
        allow_origin_regex=_resolve_allow_origin_regex(),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.middleware("http")
    async def attach_security_headers(request: Request, call_next):  # type: ignore[no-untyped-def]
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if request.url.path.startswith(
            ("/api/auth", "/api/m07", "/api/org", "/api/me", "/api/ai", "/api/kb", "/api/van-ban", "/api/soan-thao", "/api/dieu-hanh")
        ):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    application.include_router(auth_router)
    application.include_router(workspace_router)
    application.include_router(docs_and_files_router)
    application.include_router(ops_and_admin_router)
    application.include_router(org_and_profile_router)
    application.include_router(ai_conversations_router)
    application.include_router(notebooks_and_kb_router)
    application.include_router(dispatches_and_tasks_router)
    application.include_router(drafting_v2_router)
    application.include_router(executive_ops_router)

    @application.get("/api/health")
    def health_check() -> dict[str, str]:
        return {
            "status": "ok",
            "service": "ubnd-ai-backend",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    @application.get("/api/hello")
    def say_hello(
        name: str | None = Query(default=None, description="Tên đơn vị hoặc cán bộ"),
    ) -> dict[str, str]:
        cleaned = name.strip() if name else ""
        message = (
            f"Xin chào {cleaned} từ Backend Bộ Trợ lý AI!"
            if cleaned
            else "Xin chào từ Backend Bộ Trợ lý AI UBND xã, phường!"
        )
        return {
            "message": message,
            "service": "ubnd-ai-backend",
            "version": "1.0.0",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    return application


app = create_app()
