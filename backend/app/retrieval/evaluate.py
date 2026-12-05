"""2단계 기준선: Neo4j에 적재한 보고서 전체에서 BM25 단독 · 벡터 단독 · RRF 결합을 같은 조건으로 비교한다.

실행 (저장소 루트):
    cd backend && uv run --env-file ../.env python -m app.retrieval.evaluate            # 개발 질문 11개
    cd backend && uv run --env-file ../.env python -m app.retrieval.evaluate --set final  # 최종 평가 질문 21개
    ... --set final --query context  # 사용자 상황 + 앞 질문 + 질문을 검색어로

조건
- 세 검색기 모두 같은 청크 집합(Neo4j에 적재된 문서 버전의 청크 JSONL)을 본다.
- 최종 후보 수는 모두 K=10. RRF는 BM25·벡터 상위 CANDIDATES=50씩을 받아 합친다.
- 근거 하나(board_id, pdf_page)는 그 페이지를 포함하는 청크(page_start~page_end)가 후보에 있으면 찾은 것으로 센다.
  순위는 그런 청크 중 가장 높은 것이다.
- 표기형·풀어 쓴 질문(--set variant): 개발 질문 5개(dev-01·02·03·05·07)를 원래 질문, 보고서 번호를 쓴 질문,
  전문 용어·고유 이름을 풀어 쓴 질문 셋으로 바꿔 같은 근거 쪽을 찾게 한다. 개발용이라 결과를 보고 고쳐도 된다.
- 최종 평가(--set final): 질문의 기준일(as_of) 뒤에 공개된 보고서(unavailable_board_ids)의 청크는 세 검색기 모두
  후보에서 빼고, 남은 청크로 상위 후보를 채운다. 근거 쪽(evidence)과 보조 근거 쪽(supporting_evidence)을 따로 세고,
  건수형 질문의 정답 보고서(expected_reports)는 그 보고서의 청크가 후보에 처음 나온 순위로 센다.
  보류형(C) 질문은 근거가 없어 순위를 세지 않고 후보만 남긴다. 보류를 제대로 하는지는 답변 생성 단계에서 본다.

출력: evaluation/results/retrieval_baseline_{날짜}.jsonl (개발) 또는 retrieval_final_{날짜}.jsonl (최종)
      — 질문별 순위·후보 청크 ID·지연 — 과 요약 표.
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
FINAL = ROOT / "evaluation/datasets/rail_scenario_final.jsonl"
VARIANT = ROOT / "evaluation/datasets/rail_variant_dev.jsonl"
CONTEXT = ROOT / "evaluation/datasets/rail_scenario_final_context.json"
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


def _report_rank(hits: list[Hit], owner: dict[str, str], board: str) -> int | None:
    for h in hits:
        if owner[h.chunk_id] == board:
            return h.rank
    return None


def _pages(items: list[dict], lists, by_id, owner) -> list[dict]:
    return [{"board_id": e["board_id"], "pdf_page": e["pdf_page"],
             **{m: _rank(lists[m], by_id, owner, e["board_id"], e["pdf_page"]) for m in METHODS}}
            for e in items]


def _queries(rows: list[dict], mode: str) -> dict[str, str]:
    """검색어. question: 질문 문장만. context: 사용자 상황 + 같은 대화의 앞 질문들(답은 빼고) + 질문."""
    if mode == "question":
        return {r["id"]: r["question"] for r in rows}
    ctx = json.loads(CONTEXT.read_text(encoding="utf-8"))
    by_id = {r["id"]: r for r in rows}
    out = {}
    for r in rows:
        chain, prev = [], r.get("follows")
        while prev:
            chain.insert(0, by_id[prev]["question"])
            prev = by_id[prev].get("follows")
        out[r["id"]] = " ".join([ctx["contexts"][ctx["questions"][r["id"]]], *chain, r["question"]])
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", choices=("dev", "variant", "final"), default="dev",
                    help="개발 질문(dev), 표기형·풀어 쓴 질문(variant), 최종 평가 질문(final)")
    ap.add_argument("--query", choices=("question", "context"), default="question",
                    help="검색어: 질문 문장만(question) 또는 사용자 상황과 앞 질문을 붙인 것(context, final 전용)")
    ap.add_argument("--out", help="결과 JSONL 경로(기본: evaluation/results/retrieval_{baseline|final}_{날짜}.jsonl)")
    args = ap.parse_args()
    final = args.set == "final"
    if args.query == "context" and not final:
        ap.error("--query context는 --set final에서만 쓴다")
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

        rows = [json.loads(line) for line in {"dev": DEV, "variant": VARIANT, "final": FINAL}[args.set].read_text(encoding="utf-8").splitlines()
                if line.strip()]
        queries = _queries(rows, args.query)
        by_board: dict[str, set[str]] = {}
        for cid, b in owner.items():
            by_board.setdefault(b, set()).add(cid)
        results = []
        for r in rows:
            hidden = sorted(set(r.get("unavailable_board_ids", [])))
            exclude = frozenset(cid for b in hidden for cid in by_board.get(b, ()))
            needed = r["evidence"] + r.get("supporting_evidence", [])
            missing = sorted(({e["board_id"] for e in needed} | set(r.get("expected_reports", []))) - set(titles))
            t = time.perf_counter()
            bm = kw.search(queries[r["id"]], CANDIDATES, exclude)
            t_bm = time.perf_counter() - t
            t = time.perf_counter()
            ve = vec.search(queries[r["id"]], CANDIDATES, exclude)
            t_ve = time.perf_counter() - t
            fused = rrf(bm, ve, k=K)
            lists = {"bm25": bm[:K], "vector": ve[:K], "rrf": fused}
            result = {"id": r["id"], "category": r["answerability"] if final else r["category"],
                      "question": r["question"], "query": queries[r["id"]], "missing_reports": missing,
                      "evidence": _pages(r["evidence"], lists, by_id, owner)}
            if final:
                result.update({
                    "as_of": r["as_of"], "expected_behavior": r["expected_behavior"],
                    "hidden_reports": hidden, "hidden_chunks": len(exclude),
                    "supporting_evidence": _pages(r["supporting_evidence"], lists, by_id, owner),
                    "expected_reports": [{"board_id": b, **{m: _report_rank(lists[m], owner, b) for m in METHODS}}
                                         for b in r["expected_reports"]],
                })
            result.update({
                "candidates": {m: [h.chunk_id for h in lists[m]] for m in METHODS},
                "candidate_reports": {m: [owner[h.chunk_id] for h in lists[m]] for m in METHODS},
                "latency_ms": {"bm25": round(t_bm * 1000, 1), "vector": round(t_ve * 1000, 1)},
            })
            leaked = [cid for m in METHODS for cid in result["candidates"][m] if cid in exclude]
            assert not leaked, (r["id"], leaked)
            results.append(result)
    finally:
        drv.close()

    config = {"date": dt.date.today().isoformat(), "set": args.set, "query": args.query, "reports": sorted(titles), "chunks": len(chunks),
              "chunker_version": CHUNK_VERSION, "tokenizer_version": TOKENIZER_VERSION,
              "embedding_model": model, "k": K, "candidates": CANDIDATES, "rrf_k": RRF_K,
              "bm25_index_seconds": round(index_seconds, 2)}
    name = "final" + ("_context" if args.query == "context" else "") if final else (
        "variant" if args.set == "variant" else "baseline")
    out = args.out or OUT / f"retrieval_{name}_{config['date']}.jsonl"
    with open(out, "w", encoding="utf-8") as f:
        f.write(json.dumps({"config": config}, ensure_ascii=False) + "\n")
        for res in results:
            f.write(json.dumps(res, ensure_ascii=False) + "\n")

    (_summary_final if final else _summary)(config, results)
    print(f"\n저장: {out}")


def _summary(config: dict, results: list[dict]) -> None:
    print(f"보고서 {len(config['reports'])}건, 청크 {config['chunks']}개, 후보 {config['k']}개\n")
    print("| 질문 | 유형 | 근거 | BM25 | 벡터 | RRF |")
    print("|---|---|---|---|---|---|")
    for r in results:
        for e in r["evidence"]:
            cells = [str(e[m]) if e[m] else "-" for m in METHODS]
            print(f"| {r['id']} | {r['category']} | {e['board_id']} p.{e['pdf_page']} | " + " | ".join(cells) + " |")
    groups = ([(k, lambda r, k=k: r["category"] == k) for k in ("original", "notation", "paraphrase")]
              if config["set"] == "variant" else
              [("검색형", lambda r: r["category"] not in AGGREGATE), ("집계·시점형", lambda r: r["category"] in AGGREGATE)])
    for group, pick in groups:
        ev = [e for r in results if pick(r) for e in r["evidence"]]
        if not ev:
            continue
        found = {m: sum(1 for e in ev if e[m]) for m in METHODS}
        mrr = {m: sum(1 / e[m] for e in ev if e[m]) / len(ev) for m in METHODS}
        print(f"\n{group} 근거 {len(ev)}개: " + ", ".join(
            f"{m} {found[m]}/{len(ev)} (MRR {mrr[m]:.2f})" for m in METHODS))
    lat = {m: sorted(r["latency_ms"][m] for r in results) for m in ("bm25", "vector")}
    print("지연 중앙값(ms): " + ", ".join(f"{m} {v[len(v) // 2]}" for m, v in lat.items()))


def _found(items: list[dict], label: str) -> None:
    if not items:
        return
    found = {m: sum(1 for e in items if e[m]) for m in METHODS}
    mrr = {m: sum(1 / e[m] for e in items if e[m]) / len(items) for m in METHODS}
    print(f"{label} {len(items)}개: " + ", ".join(f"{m} {found[m]}/{len(items)} (MRR {mrr[m]:.2f})" for m in METHODS))


def _summary_final(config: dict, results: list[dict]) -> None:
    print(f"보고서 {len(config['reports'])}건, 청크 {config['chunks']}개, 후보 {config['k']}개 (기준일 뒤 보고서 제외)\n")
    print("| 질문 | 답 방식 | 근거 | BM25 | 벡터 | RRF |")
    print("|---|---|---|---|---|---|")
    for r in results:
        rows = ([(f"{e['board_id']} p.{e['pdf_page']}", e) for e in r["evidence"]]
                + [(f"(보조) {e['board_id']} p.{e['pdf_page']}", e) for e in r["supporting_evidence"]]
                + [(f"(보고서) {e['board_id']}", e) for e in r["expected_reports"]])
        if not rows:
            print(f"| {r['id']} | {r['category']} | 없음(보류형) | | | |")
        for label, e in rows:
            cells = [str(e[m]) if e[m] else "-" for m in METHODS]
            print(f"| {r['id']} | {r['category']} | {label} | " + " | ".join(cells) + " |")
    print()
    _found([e for r in results for e in r["evidence"]], "근거 쪽")
    _found([e for r in results for e in r["supporting_evidence"]], "보조 근거 쪽")
    _found([e for r in results for e in r["expected_reports"]], "정답 보고서")
    lat = {m: sorted(r["latency_ms"][m] for r in results) for m in ("bm25", "vector")}
    print("지연 중앙값(ms): " + ", ".join(f"{m} {v[len(v) // 2]}" for m, v in lat.items()))


if __name__ == "__main__":
    main()
