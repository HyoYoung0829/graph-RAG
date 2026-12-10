"""문서 인제스트 실행기 (1단계: 문서 계층).

실행 (저장소 루트):
    cd backend && uv run --env-file ../.env python -m app.ingest.run 268424
    --no-load: Neo4j 적재를 건너뛴다(임베딩까지만).

단계 산출물은 data/processed/ingest/{단계}/{sha256}.{버전}.json에 캐시한다.
"""
from __future__ import annotations

import argparse
import csv
import functools
import json
import logging
import sys
import time

from . import cache
from .config import ROOT
from .stages.chunk import VERSION as CHUNK_VERSION, chunk
from .stages.embed import embed
from .stages.fetch import fetch
from .stages.inspect import VERSION as INSPECT_VERSION, inspect
from .stages.load import driver, load
from .stages.parse import parse
from .stages.structure import VERSION as STRUCTURE_VERSION, normalize_report_no, structure


METADATA = ROOT / "data/reference/report_metadata.csv"  # 표지 텍스트에서 뽑은 보고서 번호(예: 2007-3)


@functools.cache
def _metadata_report_no() -> dict[str, str]:
    if not METADATA.exists():
        return {}
    rows = csv.DictReader(open(METADATA, encoding="utf-8-sig"))
    return {r["board_id"]: normalize_report_no(f"ARAIB/R {r['report_no']}") for r in rows if r.get("report_no")}


def run(board_id: str, drv=None) -> dict:
    t0 = time.perf_counter()
    src = fetch(board_id)
    ins = inspect(src.pdf)
    cache.save_json(src.sha256, "inspect", INSPECT_VERSION, ins.to_dict())
    parsed = parse(src.pdf, src.sha256, ins)
    st = structure(parsed.doc, src.sha256, src.title)
    if st.report_no is None and (no := _metadata_report_no().get(board_id)):
        # 2007~2012년 보고서는 머리글에 번호가 없어 구조화가 놓친다. 표지 텍스트로 만든 메타데이터 표로 채운다
        st.report_no = no
        st.notes.append(f"보고서 번호를 머리글에서 찾지 못해 {METADATA.name}의 {no}를 씀")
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
