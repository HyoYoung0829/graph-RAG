"""문서 인제스트 실행기 (1단계: 문서 계층).

실행 (저장소 루트):
    cd backend && uv run --env-file ../.env python -m app.ingest.run 268424
    --no-load: Neo4j 적재를 건너뛴다(임베딩까지만).

단계 산출물은 data/processed/ingest/{단계}/{sha256}.{버전}.json에 캐시한다.
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
import time

from . import cache
from .stages.chunk import VERSION as CHUNK_VERSION, chunk
from .stages.embed import embed
from .stages.fetch import fetch
from .stages.inspect import VERSION as INSPECT_VERSION, inspect
from .stages.load import driver, load
from .stages.parse import parse
from .stages.structure import VERSION as STRUCTURE_VERSION, structure


def run(board_id: str, drv=None) -> dict:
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
    vectors, model = embed(chunks, src.sha256, st.title)
    graph = None
    if drv is not None:
        graph = load(drv, board_id=board_id, sha256=src.sha256, storage_path=src.storage_path,
                     collected_at=src.collected_at, page_count=ins.page_count,
                     parser_backend=parsed.parser_backend,
                     ocr_pages=list(range(1, ins.page_count + 1)) if parsed.ocr else [],
                     st=st, chunks=chunks, vectors=vectors, embedding_model=model)
    return {
        "board_id": board_id, "sha256": src.sha256, "title": st.title, "report_no": st.report_no,
        "pages": ins.page_count, "image_pdf": ins.is_image_pdf, "ocr": parsed.ocr, "parser_backend": parsed.parser_backend,
        "sections": len(st.sections), "blocks": len(st.blocks), "chunks": len(chunks),
        "warnings": parsed.warnings + st.notes, "seconds": round(time.perf_counter() - t0, 1),
        "embedding_model": model, "graph": graph, "chunks_path": str(out),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("board_ids", nargs="+")
    ap.add_argument("--no-load", action="store_true")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    drv = None if args.no_load else driver()
    try:
        for b in args.board_ids:
            print(json.dumps(run(b, drv), ensure_ascii=False, indent=1))
    finally:
        if drv is not None:
            drv.close()


if __name__ == "__main__":
    main()
