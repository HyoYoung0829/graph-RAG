"""질문 파일(JSONL: id, question, as_of, context)을 실제 질문 서비스에 넣고 원 응답을 기록한다. 재현 사례·새 질문 확인용.

실행 (backend/): uv run --locked --env-file ../.env python -m app.api.audit_probe 질문.jsonl 출력.jsonl
경로는 저장소 루트 기준. 질문 줄의 다른 칸(expect 등)은 그대로 출력에 남긴다.
"""
from __future__ import annotations

import json
import sys
import time

from ..ingest.config import ROOT
from ..ingest.stages.load import driver
from .ask import AskService
from .schemas import AskRequest


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    src, out = ROOT / sys.argv[1], ROOT / sys.argv[2]
    rows = [json.loads(x) for x in src.read_text(encoding="utf-8").splitlines() if x.strip()]
    drv = driver()
    try:
        service = AskService(drv)
        with out.open("w", encoding="utf-8") as f:
            for r in rows:
                t = time.perf_counter()
                resp = service.ask(AskRequest(question=r["question"], as_of=r["as_of"],
                                              context=r.get("context", ""))).model_dump()
                f.write(json.dumps({**r, "response": resp, "wall_seconds": round(time.perf_counter() - t, 1)},
                                   ensure_ascii=False) + "\n")
                f.flush()
                print(r["id"], resp["branches"], resp["action"], round(time.perf_counter() - t, 1), flush=True)
    finally:
        drv.close()


if __name__ == "__main__":
    main()
