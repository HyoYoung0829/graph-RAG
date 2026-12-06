"""단계 산출물 캐시. 키는 (sha256, 단계, 단계 버전)이다."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .config import WORK


def path(sha256: str, stage: str, version: str, suffix: str = ".json") -> Path:
    p = WORK / stage / f"{sha256}.{version}{suffix}"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def load_json(sha256: str, stage: str, version: str) -> Any | None:
    p = path(sha256, stage, version)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def save_json(sha256: str, stage: str, version: str, data: Any) -> Path:
    p = path(sha256, stage, version)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)  # 쓰다 실패하면 이전 캐시가 남도록
    return p
