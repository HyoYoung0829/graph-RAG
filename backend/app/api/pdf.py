"""원문 PDF 서명 URL. 비공개 Supabase Storage의 PDF를 짧게 열어 보는 주소를 만든다.

키는 요청 헤더에만 쓰고 응답·로그·예외 메시지에 넣지 않는다.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import httpx

EXPIRES_IN = 600  # 초. 화면이 만료 전에 다시 받아 온다. 환경 변수 REPORT_PDF_EXPIRES_IN으로 바꿀 수 있다(만료 확인용).


class StorageUnavailable(Exception):
    """Storage에 닿지 못했거나 서명을 거절당했다. 메시지는 사용자에게 보여도 되는 이유만 담는다."""


def _settings() -> tuple[str, str, str]:
    url, key = os.environ.get("SUPABASE_URL"), os.environ.get("SUPABASE_SECRET_KEY")
    if not url or not key:
        raise StorageUnavailable("Storage 설정(SUPABASE_URL, SUPABASE_SECRET_KEY)이 서버에 없습니다")
    return url.rstrip("/"), key, os.environ.get("SUPABASE_STORAGE_BUCKET", "railway-reports")


def _headers(key: str) -> dict:
    headers = {"apikey": key}
    if not key.startswith("sb_secret_"):
        headers["Authorization"] = "Bearer " + key
    return headers


def signed_url(storage_path: str, expires_in: int | None = None, *, now: datetime | None = None,
               transport: httpx.BaseTransport | None = None) -> tuple[str, str]:
    """(서명 URL, 만료 시각 ISO 8601 UTC). 실패하면 StorageUnavailable."""
    base, key, bucket = _settings()
    expires_in = expires_in or int(os.environ.get("REPORT_PDF_EXPIRES_IN", EXPIRES_IN))
    now = now or datetime.now(timezone.utc)
    endpoint = f"{base}/storage/v1/object/sign/{quote(bucket)}/{quote(storage_path)}"
    try:
        with httpx.Client(headers=_headers(key), timeout=10, transport=transport) as client:
            r = client.post(endpoint, json={"expiresIn": expires_in})
    except httpx.HTTPError as e:
        raise StorageUnavailable(f"Storage에 연결하지 못했습니다 ({type(e).__name__})") from None
    if r.status_code != 200:
        raise StorageUnavailable(f"Storage가 서명 요청을 거절했습니다 (HTTP {r.status_code})")
    try:
        path = r.json()["signedURL"]
    except (ValueError, KeyError, TypeError):
        raise StorageUnavailable("Storage 응답에 서명 URL이 없습니다") from None
    url = path if path.startswith("http") else f"{base}/storage/v1{path if path.startswith('/') else '/' + path}"
    expires_at = (now + timedelta(seconds=expires_in)).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    return url, expires_at
