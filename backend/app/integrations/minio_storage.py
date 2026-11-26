from __future__ import annotations

import logging
import sys
import time
from io import BytesIO

from minio import Minio
from urllib3 import PoolManager, Timeout

from app.core.config import get_settings
from app.core.exceptions import AppError

logger = logging.getLogger(__name__)


def _client() -> Minio:
    settings = get_settings()
    http = PoolManager(timeout=Timeout(connect=2.0, read=30.0), retries=1)
    return Minio(
        settings.minio_endpoint,
        access_key=settings.minio_root_user,
        secret_key=settings.minio_root_password,
        secure=settings.minio_secure,
        http_client=http,
    )


def ensure_bucket() -> None:
    settings = get_settings()
    last_error: Exception | None = None
    for attempt in range(1, 16):
        try:
            client = _client()
            if not client.bucket_exists(settings.minio_bucket):
                client.make_bucket(settings.minio_bucket)
            return
        except Exception as exc:
            last_error = exc
            logger.warning("Ожидание MinIO, попытка %s/15", attempt)
            time.sleep(2)
    raise SystemExit(f"MinIO недоступен: {last_error.__class__.__name__ if last_error else 'unknown'}")


def bucket_ready() -> bool:
    settings = get_settings()
    try:
        return _client().bucket_exists(settings.minio_bucket)
    except Exception:
        return False


def put_bytes(key: str, data: bytes, content_type: str) -> None:
    settings = get_settings()
    try:
        _client().put_object(settings.minio_bucket, key, BytesIO(data), length=len(data), content_type=content_type)
    except Exception as exc:
        logger.exception("Ошибка записи объекта")
        raise AppError("Не удалось сохранить файл", 502, "storage_error") from exc


def get_bytes(key: str) -> bytes:
    settings = get_settings()
    response = None
    try:
        response = _client().get_object(settings.minio_bucket, key)
        return response.read()
    except Exception as exc:
        logger.exception("Ошибка чтения объекта")
        raise AppError("Не удалось прочитать файл", 502, "storage_error") from exc
    finally:
        if response is not None:
            response.close()
            response.release_conn()


def remove(key: str) -> None:
    settings = get_settings()
    try:
        _client().remove_object(settings.minio_bucket, key)
    except Exception as exc:
        logger.exception("Ошибка удаления объекта")
        raise AppError("Не удалось удалить файл", 502, "storage_error") from exc


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    if len(sys.argv) > 1 and sys.argv[1] == "ensure":
        ensure_bucket()
        return
    raise SystemExit("usage: python -m app.integrations.minio_storage ensure")


if __name__ == "__main__":
    main()
