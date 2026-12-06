"""인제스트 경로·환경 설정."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
WORK = ROOT / "data/processed/ingest"


def env(name: str, default: str | None = None) -> str:
    value = os.environ.get(name, default)
    if value is None:
        raise RuntimeError(f"환경 변수 {name}가 없다. 루트 .env를 --env-file로 넘겼는지 확인")
    return value
