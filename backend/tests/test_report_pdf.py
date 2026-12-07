"""원문 PDF 서명 URL 시험. Storage와 그래프 없이 돈다(가짜 전송·가짜 조회)."""
from datetime import datetime, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api import main, pdf, repo

KEY = "sb_secret_test-key-must-not-leak"
NOW = datetime(2026, 12, 7, 3, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def storage_env(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://proj.supabase.co/")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", KEY)
    monkeypatch.setenv("SUPABASE_STORAGE_BUCKET", "railway-reports")


def test_signed_url_builds_full_url_and_expiry(storage_env):
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"], seen["body"], seen["key"] = str(request.url), request.content, request.headers.get("apikey")
        return httpx.Response(200, json={"signedURL": "/object/sign/railway-reports/pdf/a%20b.pdf?token=t"})

    url, expires_at = pdf.signed_url("pdf/a b.pdf", 600, now=NOW, transport=httpx.MockTransport(handler))
    assert seen["url"] == "https://proj.supabase.co/storage/v1/object/sign/railway-reports/pdf/a%20b.pdf"
    assert b'"expiresIn":600' in seen["body"].replace(b" ", b"") and seen["key"] == KEY
    assert url == "https://proj.supabase.co/storage/v1/object/sign/railway-reports/pdf/a%20b.pdf?token=t"
    assert expires_at == "2026-12-07T03:10:00Z"


@pytest.mark.parametrize("response, reason", [
    (httpx.Response(400, json={"message": "Object not found"}), "HTTP 400"),
    (httpx.Response(200, json={"nope": 1}), "서명 URL이 없습니다"),
])
def test_signed_url_failures_hide_key(storage_env, response, reason):
    with pytest.raises(pdf.StorageUnavailable) as e:
        pdf.signed_url("x.pdf", transport=httpx.MockTransport(lambda _: response))
    assert reason in str(e.value) and KEY not in str(e.value)


def test_signed_url_connection_error(storage_env):
    def boom(request):
        raise httpx.ConnectError("down " + KEY, request=request)
    with pytest.raises(pdf.StorageUnavailable) as e:
        pdf.signed_url("x.pdf", transport=httpx.MockTransport(boom))
    assert "연결하지 못했습니다" in str(e.value) and KEY not in str(e.value)


def test_signed_url_without_settings(monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_SECRET_KEY", raising=False)
    with pytest.raises(pdf.StorageUnavailable):
        pdf.signed_url("x.pdf")


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setitem(main.STATE, "drv", object())   # lifespan 없이 돈다(그래프 연결 없음)
    sources = {"R1": (True, "pdf/r1.pdf", 42), "R2": (True, None, 10)}
    monkeypatch.setattr(repo, "report_pdf_source", lambda _drv, rid: sources.get(rid, (False, None, None)))
    return TestClient(main.app)


def test_pdf_endpoint_ok(client, monkeypatch):
    monkeypatch.setattr(pdf, "signed_url", lambda path: (f"https://s/{path}?token=t", "2026-12-07T03:10:00Z"))
    r = client.get("/api/reports/R1/pdf")
    assert r.status_code == 200
    assert r.json() == {"url": "https://s/pdf/r1.pdf?token=t", "expires_at": "2026-12-07T03:10:00Z", "page_count": 42}


def test_pdf_endpoint_404_and_503(client, monkeypatch):
    assert client.get("/api/reports/NOPE/pdf").status_code == 404
    r = client.get("/api/reports/R2/pdf")
    assert r.status_code == 404 and "경로" in r.json()["detail"]

    def down(path):
        raise pdf.StorageUnavailable("Storage에 연결하지 못했습니다 (ConnectError)")
    monkeypatch.setattr(pdf, "signed_url", down)
    r = client.get("/api/reports/R1/pdf")
    assert r.status_code == 503 and r.json()["detail"].startswith("Storage에 연결하지")
