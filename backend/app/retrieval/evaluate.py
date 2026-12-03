"""2단계 기준선: Neo4j에 적재한 보고서 전체에서 BM25 단독 · 벡터 단독 · RRF 결합을 같은 조건으로 비교한다.

실행 (저장소 루트):
    cd backend && uv run --env-file ../.env python -m app.retrieval.evaluate

조건
- 세 검색기 모두 같은 청크 집합(Neo4j에 적재된 문서 버전의 청크 JSONL)을 본다.
- 최종 후보 수는 모두 K=10. RRF는 BM25·벡터 상위 CANDIDATES=50씩을 받아 합친다.
- 근거 하나(board_id, pdf_page)는 그 페이지를 포함하는 청크(page_start~page_end)가 후보에 있으면 찾은 것으로 센다.
  순위는 그런 청크 중 가장 높은 것이다.

출력: evaluation/results/retrieval_baseline_{날짜}.jsonl (질문별 순위·후보 청크 ID·지연) 과 요약 표.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import time

from ..ingest import cache
from ..ingest.config import ROOT
from ..ingest.stages.chunk import VERSION as CHUNK_VERSION, Chunk, embed_text
from ..ingest.stages.load import driver
from .hybrid import RRF_K, rrf
from .keyword import TOKENIZER_VERSION, Hit, KeywordIndex, place_names
from .vector import VectorSearch

DEV = ROOT / "evaluation/datasets/rail_survey_dev.jsonl"
OUT = ROOT / "evaluation/results"
K = 10
CANDIDATES = 50
METHODS = ("bm25", "vector", "rrf")
# 근거 페이지를 찾는 것만으로 답할 수 없는 유형(집계·시점 판단). 순위는 기록하되 요약에서 따로 본다.
AGGREGATE = {"count", "count_temporal", "temporal"}


def _corpus(drv) -> tuple[list[Chunk], dict[str, str], dict[str, str], str]:
    """적재된 보고서의 청크, chunk_id→board_id, board_id→제목, 임베딩 모델."""
    with drv.session() as s:
        rows = s.run("""
            MATCH (r:Report)-[:HAS_VERSION]->(v:ReportVersion)
            OPTIONAL MATCH (v)-[:HAS_SECTION|HAS_SUBSECTION|HAS_CHUNK*1..]->(c:Chunk)
            RETURN r.report_id AS board_id, r.title AS title, v.sha256 AS sha,
                   collect(DISTINCT c.embedding_model)[0] AS model
            ORDER BY board_id
        """).data()
    chunks, owner, titles = [], {}, {}
    for r in rows:
        titles[r["board_id"]] = r["title"]
        path = cache.path(r["sha"], "chunk", CHUNK_VERSION, ".jsonl")
        for line in path.read_text(encoding="utf-8").splitlines():
            c = Chunk(**json.loads(line))
            chunks.append(c)
            owner[c.chunk_id] = r["board_id"]
    models = {r["model"] for r in rows}
    return chunks, owner, titles, ",".join(sorted(m for m in models if m))


def _rank(hits: list[Hit], by_id: dict[str, Chunk], owner: dict[str, str], board: str, page: int) -> int | None:
    for h in hits:
        c = by_id[h.chunk_id]
        if owner[h.chunk_id] == board and c.page_start <= page <= c.page_end:
            return h.rank
    return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", help="결과 JSONL 경로(기본: evaluation/results/retrieval_baseline_{날짜}.jsonl)")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    drv = driver()
    try:
        chunks, owner, titles, model = _corpus(drv)
        by_id = {c.chunk_id: c for c in chunks}
        t0 = time.perf_counter()
        kw = KeywordIndex([c.chunk_id for c in chunks],
                          [embed_text(c, titles[owner[c.chunk_id]]) for c in chunks],
                          place_names(list(titles.values())))
        index_seconds = time.perf_counter() - t0
        vec = VectorSearch(drv)

        rows = [json.loads(line) for line in DEV.read_text(encoding="utf-8").splitlines() if line.strip()]
        results = []
        for r in rows:
            evidence = [(e["board_id"], e["pdf_page"]) for e in r["evidence"]]
            missing = sorted({b for b, _ in evidence} - set(titles))
            t = time.perf_counter()
            bm = kw.search(r["question"], CANDIDATES)
            t_bm = time.perf_counter() - t
            t = time.perf_counter()
            ve = vec.search(r["question"], CANDIDATES)
            t_ve = time.perf_counter() - t
            fused = rrf(bm, ve, k=K)
            lists = {"bm25": bm[:K], "vector": ve[:K], "rrf": fused}
            result = {
                "id": r["id"], "category": r["category"], "question": r["question"],
                "missing_reports": missing,
                "evidence": [{"board_id": b, "pdf_page": p,
                              **{m: _rank(lists[m], by_id, owner, b, p) for m in METHODS}}
                             for b, p in evidence],
                "candidates": {m: [h.chunk_id for h in lists[m]] for m in METHODS},
                "candidate_reports": {m: [owner[h.chunk_id] for h in lists[m]] for m in METHODS},
                "latency_ms": {"bm25": round(t_bm * 1000, 1), "vector": round(t_ve * 1000, 1)},
            }
            results.append(result)
    finally:
        drv.close()

    config = {"date": dt.date.today().isoformat(), "reports": sorted(titles), "chunks": len(chunks),
              "chunker_version": CHUNK_VERSION, "tokenizer_version": TOKENIZER_VERSION,
              "embedding_model": model, "k": K, "candidates": CANDIDATES, "rrf_k": RRF_K,
              "bm25_index_seconds": round(index_seconds, 2)}
    out = args.out or OUT / f"retrieval_baseline_{config['date']}.jsonl"
    with open(out, "w", encoding="utf-8") as f:
        f.write(json.dumps({"config": config}, ensure_ascii=False) + "\n")
        for res in results:
            f.write(json.dumps(res, ensure_ascii=False) + "\n")

    _summary(config, results)
    print(f"\n저장: {out}")


def _summary(config: dict, results: list[dict]) -> None:
    print(f"보고서 {len(config['reports'])}건, 청크 {config['chunks']}개, 후보 {config['k']}개\n")
    print("| 질문 | 유형 | 근거 | BM25 | 벡터 | RRF |")
    print("|---|---|---|---|---|---|")
    for r in results:
        for e in r["evidence"]:
            cells = [str(e[m]) if e[m] else "-" for m in METHODS]
            print(f"| {r['id']} | {r['category']} | {e['board_id']} p.{e['pdf_page']} | " + " | ".join(cells) + " |")
    for group, pick in (("검색형", lambda r: r["category"] not in AGGREGATE),
                        ("집계·시점형", lambda r: r["category"] in AGGREGATE)):
        ev = [e for r in results if pick(r) for e in r["evidence"]]
        if not ev:
            continue
        found = {m: sum(1 for e in ev if e[m]) for m in METHODS}
        mrr = {m: sum(1 / e[m] for e in ev if e[m]) / len(ev) for m in METHODS}
        print(f"\n{group} 근거 {len(ev)}개: " + ", ".join(
            f"{m} {found[m]}/{len(ev)} (MRR {mrr[m]:.2f})" for m in METHODS))
    lat = {m: sorted(r["latency_ms"][m] for r in results) for m in ("bm25", "vector")}
    print("지연 중앙값(ms): " + ", ".join(f"{m} {v[len(v) // 2]}" for m, v in lat.items()))


if __name__ == "__main__":
    main()
