"""문서 1건 인제스트 실행기 (1단계: 문서 계층).

실행 (저장소 루트):
    cd backend && uv run --env-file ../.env python -m app.ingest.run 268424

단계 산출물은 data/processed/ingest/{단계}/{sha256}.{버전}.json에 캐시한다.
"""
from __future__ import annotations

import argparse
import json
import logging
import time

from . import cache
from .stages.chunk import VERSION as CHUNK_VERSION, chunk
from .stages.fetch import fetch
from .stages.inspect import VERSION as INSPECT_VERSION, inspect
from .stages.parse import parse
from .stages.structure import VERSION as STRUCTURE_VERSION, structure


def run(board_id: str) -> dict:
    t0 = time.perf_counter()
    src = fetch(board_id)
    ins = inspect(src.pdf)
    cache.save_json(src.sha256, "inspect", INSPECT_VERSION, ins.to_dict())
    parsed = parse(src.pdf, src.sha256, ins)
    st = structure(parsed.doc, src.sha256, src.title)
    cache.save_json(src.sha256, "structure", STRUCTURE_VERSION, st.to_dict())
    chunks = chunk(st, src.sha256, from_ocr=parsed.ocr)
    out = cache.path(src.sha256, "chunk", CHUNK_VERSION, ".jsonl")
    out.write_text("".join(json.dumps(c.to_dict(), ensure_ascii=False) + "\n" for c in chunks), encoding="utf-8")
    return {
        "board_id": board_id, "sha256": src.sha256, "title": st.title, "report_no": st.report_no,
        "pages": ins.page_count, "image_pdf": ins.is_image_pdf, "parser_backend": parsed.parser_backend,
        "sections": len(st.sections), "blocks": len(st.blocks), "chunks": len(chunks),
        "warnings": parsed.warnings + st.notes, "seconds": round(time.perf_counter() - t0, 1),
        "chunks_path": str(out),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("board_ids", nargs="+")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    for b in args.board_ids:
        print(json.dumps(run(b), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
