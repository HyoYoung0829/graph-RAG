"""OpenAPI 계약을 파일로 쓴다. 프론트 타입(frontend/src/api/schema.d.ts)은 이 파일에서 생성한다.

    cd backend && uv run python -m app.api.export_openapi
출력: docs/api/openapi.json
"""
from __future__ import annotations

import json

from ..ingest.config import ROOT
from .main import app


def main() -> None:
    out = ROOT / "docs/api/openapi.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(app.openapi(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"저장: {out}")


if __name__ == "__main__":
    main()
