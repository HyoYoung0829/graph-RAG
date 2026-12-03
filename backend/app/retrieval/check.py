"""1단계 검색 확인: 적재한 보고서에 대해 개발 질문의 근거 페이지가 벡터·키워드 검색 상위에 오는지 본다.

실행 (저장소 루트):
    cd backend && uv run --env-file ../.env python -m app.retrieval.check 268424
    --no-vector: Neo4j 없이 키워드 검색만 본다.

근거 페이지(evidence.pdf_page)가 청크의 page_start~page_end 안에 있으면 맞은 것으로 센다.
"""
from __future__ import annotations

import argparse
import json
import sys

from ..ingest import cache
from ..ingest.config import ROOT
from ..ingest.stages.chunk import VERSION as CHUNK_VERSION, Chunk, embed_text
from ..ingest.stages.fetch import fetch
from .keyword import KeywordIndex, place_names

DEV = ROOT / "evaluation/datasets/rail_survey_dev.jsonl"
K = 10


def _chunks(sha: str) -> list[Chunk]:
    path = cache.path(sha, "chunk", CHUNK_VERSION, ".jsonl")
    return [Chunk(**json.loads(line)) for line in path.read_text(encoding="utf-8").splitlines()]


def _first_hit(hits, chunks: dict[str, Chunk], pages: set[int]) -> int | None:
    for h in hits:
        c = chunks.get(h.chunk_id)
        if c and any(c.page_start <= p <= c.page_end for p in pages):
            return h.rank
    return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("board_id")
    ap.add_argument("--no-vector", action="store_true")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    src = fetch(args.board_id)
    chunks = _chunks(src.sha256)
    by_id = {c.chunk_id: c for c in chunks}
    kw = KeywordIndex([c.chunk_id for c in chunks], [embed_text(c, src.title) for c in chunks],
                      place_names([src.title]))
    vec = drv = None
    if not args.no_vector:
        from ..ingest.stages.load import driver
        from .vector import VectorSearch
        drv = driver()
        vec = VectorSearch(drv)

    rows = [json.loads(line) for line in DEV.read_text(encoding="utf-8").splitlines() if line.strip()]
    try:
        for r in rows:
            pages = {e["pdf_page"] for e in r["evidence"] if e["board_id"] == args.board_id}
            if not pages:
                continue
            result = {"id": r["id"], "pages": sorted(pages),
                      "keyword_rank": _first_hit(kw.search(r["question"], K), by_id, pages)}
            if vec:
                # 벡터 인덱스는 전체 보고서를 대상으로 하므로 넉넉히 받아 이 보고서 청크만 본다
                hits = [h for h in vec.search(r["question"], K * 5) if h.chunk_id in by_id][:K]
                result["vector_rank"] = _first_hit(
                    [type(h)(h.chunk_id, h.score, i + 1) for i, h in enumerate(hits)], by_id, pages)
            print(json.dumps(result, ensure_ascii=False))
    finally:
        if drv is not None:
            drv.close()


if __name__ == "__main__":
    main()
