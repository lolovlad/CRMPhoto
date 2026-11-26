from __future__ import annotations

import logging

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from sqlalchemy import text
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.database.session import SessionLocal, engine
from app.integrations import minio_storage
from app.services.galleries import open_signed

logger = logging.getLogger(__name__)
settings = get_settings()

app = FastAPI(
    title="Photography CRM",
    version="1.0.0",
    description="CRM фотостудии: клиенты, заказы, бронирование, финансы и галереи.",
    docs_url="/docs" if settings.debug else None,
    redoc_url="/redoc" if settings.debug else None,
    openapi_url="/openapi.json" if settings.debug else None,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(api_router, prefix="/api/v1")


@app.get("/health", tags=["health"], summary="Проверка PostgreSQL, Redis и MinIO")
def health() -> JSONResponse:
    checks = {"database": _database(), "redis": _redis(), "minio": _minio()}
    ok = all(value == "ok" for value in checks.values())
    return JSONResponse(status_code=200 if ok else 503, content={"status": "ok" if ok else "degraded", "checks": checks})


@app.get("/", tags=["health"])
def root() -> dict:
    return {"service": "Photography CRM", "health": "/health", "docs": "/docs" if settings.debug else None}


@app.get("/storage/{token}", include_in_schema=False)
def storage(token: str) -> Response:
    db = SessionLocal()
    try:
        data, photo = open_signed(db, token)
        db.commit()
        return Response(content=data, media_type=photo.content_type)
    except AppError as exc:
        db.rollback()
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail, "code": exc.code})
    finally:
        db.close()


@app.exception_handler(AppError)
def handle_app_error(_request, exc: AppError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail, "code": exc.code})


@app.exception_handler(Exception)
def handle_unexpected(_request, exc: Exception) -> JSONResponse:
    if isinstance(exc, (HTTPException, StarletteHTTPException)):
        detail = exc.detail if isinstance(exc.detail, str) else "Ошибка запроса"
        return JSONResponse(status_code=exc.status_code, content={"detail": detail, "code": "http_error"})
    logger.exception("Необработанная ошибка")
    return JSONResponse(status_code=500, content={"detail": "Внутренняя ошибка сервера", "code": "internal"})


def _database() -> str:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return "ok"
    except Exception:
        logger.warning("База данных недоступна")
        return "unavailable"


def _redis() -> str:
    try:
        import redis

        client = redis.Redis.from_url(settings.redis_url, socket_connect_timeout=2, socket_timeout=2)
        client.ping()
        return "ok"
    except Exception:
        logger.warning("Redis недоступен")
        return "unavailable"


def _minio() -> str:
    return "ok" if minio_storage.bucket_ready() else "unavailable"
