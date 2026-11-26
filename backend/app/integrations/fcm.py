from __future__ import annotations

import json
import logging
import time
from pathlib import Path

import httpx
import jwt

from app.core.config import get_settings

logger = logging.getLogger(__name__)
_token_cache: dict[str, float | str] = {"token": "", "exp": 0}


def _access_token() -> str | None:
    settings = get_settings()
    if not settings.fcm_project_id or not settings.fcm_service_account_file:
        return None
    now = time.time()
    cached = _token_cache.get("token")
    exp = float(_token_cache.get("exp") or 0)
    if isinstance(cached, str) and cached and now < exp - 60:
        return cached
    info = json.loads(Path(settings.fcm_service_account_file).read_text(encoding="utf-8"))
    issued = int(now)
    assertion = jwt.encode(
        {
            "iss": info["client_email"],
            "scope": "https://www.googleapis.com/auth/firebase.messaging",
            "aud": "https://oauth2.googleapis.com/token",
            "iat": issued,
            "exp": issued + 3600,
        },
        info["private_key"],
        algorithm="RS256",
    )
    response = httpx.post(
        "https://oauth2.googleapis.com/token",
        data={"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": assertion},
        timeout=10,
    )
    response.raise_for_status()
    token = response.json()["access_token"]
    _token_cache["token"] = token
    _token_cache["exp"] = now + 3500
    return token


def send_push(*, token: str, title: str, body: str, data: dict | None = None) -> None:
    settings = get_settings()
    access = _access_token()
    if access is None:
        logger.info("FCM не настроен, push-уведомление не отправлено")
        return
    payload = {
        "message": {
            "token": token,
            "notification": {"title": title, "body": body},
            "data": {key: str(value) for key, value in (data or {}).items()},
        }
    }
    response = httpx.post(
        f"https://fcm.googleapis.com/v1/projects/{settings.fcm_project_id}/messages:send",
        headers={"Authorization": f"Bearer {access}"},
        json=payload,
        timeout=10,
    )
    response.raise_for_status()
