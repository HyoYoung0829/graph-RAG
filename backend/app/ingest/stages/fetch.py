"""1. 가져오기: Storage의 manifest에서 게시물을 찾아 PDF를 받고 해시를 검증한다."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

import httpx

from ..config import WORK, env

MANIFEST = "manifests/railway_archive.json"


@dataclass(frozen=True)
class Source:
    board_id: str
    title: str
    sha256: str
    storage_path: str
    collected_at: str
    pdf: Path


def _client() -> tuple[httpx.Client, str]:
    key = env("SUPABASE_SECRET_KEY")
    headers = {"apikey": key}
    if not key.startswith("sb_secret_"):
        headers["Authorization"] = "Bearer " + key
    base = env("SUPABASE_URL").rstrip("/") + "/storage/v1/object/" + quote(env("SUPABASE_STORAGE_BUCKET", "railway-reports"))
    return httpx.Client(headers=headers, timeout=180), base


def _manifest(client: httpx.Client, base: str, refresh: bool) -> dict:
    local = WORK / "manifest.json"
    if refresh or not local.exists():
        r = client.get(f"{base}/{MANIFEST}")
        r.raise_for_status()
        local.parent.mkdir(parents=True, exist_ok=True)
        local.write_bytes(r.content)
    return json.loads(local.read_text(encoding="utf-8"))


def _records(manifest: dict) -> list[dict]:
    """manifest의 files는 "게시물ID:해시앞자리" 키로 첨부 파일 기록을 담는다."""
    return list(manifest["files"].values())


def fetch(board_id: str, refresh_manifest: bool = False) -> Source:
    client, base = _client()
    with client:
        rec = next((r for r in _records(_manifest(client, base, refresh_manifest))
                    if str(r.get("board_id")) == board_id), None)
        if rec is None:
            raise KeyError(f"manifest에 게시물 {board_id}가 없다")
        sha = rec["sha256"]
        pdf = WORK / "pdf" / f"{sha}.pdf"
        if not pdf.exists() or hashlib.sha256(pdf.read_bytes()).hexdigest() != sha:
            r = client.get(f"{base}/{rec['object_path']}")
            r.raise_for_status()
            got = hashlib.sha256(r.content).hexdigest()
            if got != sha:
                raise ValueError(f"{board_id}: 해시 불일치 (기대 {sha[:12]}, 받음 {got[:12]})")
            pdf.parent.mkdir(parents=True, exist_ok=True)
            pdf.write_bytes(r.content)
    return Source(board_id=board_id, title=Path(rec.get("filename", "")).stem, sha256=sha,
                  storage_path=rec["object_path"], collected_at=rec.get("verified_at", ""), pdf=pdf)
