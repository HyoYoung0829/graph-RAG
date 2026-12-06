"""단계 산출물 캐시. 키는 (sha256, 단계, 단계 버전)이다."""
from __future__ import annotations

import json
import os
import tempfile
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


def write_text_atomic(p: Path, text: str) -> None:
    """같은 폴더의 고유한 임시 파일에 다 쓴 뒤 os.replace로 바꾼다. 여러 작업이 같은 캐시를 동시에 써도
    읽는 쪽은 이전 파일이나 다 쓴 파일만 본다(반쯤 쓴 JSON을 읽지 않는다). 쓰다 실패하면 이전 파일이 남는다."""
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=p.parent, prefix=f".{p.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, p)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def save_json(sha256: str, stage: str, version: str, data: Any) -> Path:
    p = path(sha256, stage, version)
    write_text_atomic(p, json.dumps(data, ensure_ascii=False, indent=1))
    return p
