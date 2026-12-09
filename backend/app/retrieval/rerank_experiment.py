"""개발 질문에서 벡터 후보와 Luna 재정렬을 비교한다. 최종 질문은 사용하지 않는다."""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from ..answer.evaluate import _call
from ..answer.generate import generator
from ..ingest.config import ROOT
from ..ingest.stages.load import driver
from .evaluate import DEV, VARIANT, _corpus
from .vector import VectorSearch

N = 30
K = 10
SYSTEM = """철도 사고 보고서 검색 결과를 질문에 대한 근거 적합성 순서로 정렬한다.
사고 이름, 발생 시점, 기관, 질문이 요구한 내용이 맞는지 살펴라. 다른 사고나 일반 설명은 구분한다.
주어진 후보만 쓴다. 답변하지 말고 가장 유용한 후보 번호 10개를 순서대로 JSON {"ranked": [번호, ...]}로만 낸다."""


def parse_ranking(raw: str, size: int) -> list[int]:
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    try:
        values = json.loads(match.group())['ranked'] if match else None
    except (ValueError, KeyError, TypeError):
        return []
    if not isinstance(values, list) or len(values) != K:
        return []
    if any(type(x) is not int or not 1 <= x <= size for x in values) or len(set(values)) != K:
        return []
    return values


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument('--set', choices=('dev', 'variant'), default='dev')
    args = parser.parse_args()
    dataset = {'dev': DEV, 'variant': VARIANT}[args.set]
    rows = [json.loads(x) for x in dataset.read_text(encoding="utf-8").splitlines() if x.strip()]
    drv = driver()
    try:
        chunks, owner, titles, model = _corpus(drv)
        by_id = {c.chunk_id: c for c in chunks}
        vec = VectorSearch(drv)
        jobs = []
        for row in rows:
            t = time.perf_counter()
            hits = vec.search(row['question'], N)
            jobs.append((row, hits, round(time.perf_counter() - t, 2)))
    finally:
        drv.close()

    gen = generator('codex')
    def run(job):
        row, hits, seconds = job
        blocks = []
        for i, h in enumerate(hits, 1):
            c = by_id[h.chunk_id]
            blocks.append(f"[{i}] 보고서 {owner[h.chunk_id]} {titles[owner[h.chunk_id]]} "
                          f"p.{c.page_start}-{c.page_end} {c.section_path}\n{c.text}")
        rec = _call(gen, SYSTEM, f"질문: {row['question']}\n\n" + '\n\n'.join(blocks))
        ranking = parse_ranking(rec['raw'], len(hits))
        def found(selected):
            return [any(owner[h.chunk_id] == e['board_id'] and
                        by_id[h.chunk_id].page_start <= e['pdf_page'] <= by_id[h.chunk_id].page_end
                        for h in selected) for e in row['evidence']]
        reranked = [hits[i - 1] for i in ranking]
        return {'id': row['id'], 'category': row['category'], 'question': row['question'],
                'evidence': row['evidence'], 'vector_top30': found(hits), 'vector_top10': found(hits[:K]),
                'rerank_top10': found(reranked) if ranking else None, 'valid': bool(ranking),
                'candidate_ids': [h.chunk_id for h in hits], 'candidate_scores': [h.score for h in hits],
                'rerank_order': ranking, 'rerank_raw': rec['raw'], 'vector_seconds': seconds,
                'rerank_seconds': rec['seconds']}

    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(run, jobs))
    out = ROOT / f'evaluation/results/rerank_luna_{args.set}.jsonl'
    config = {'set': dataset.stem, 'n': N, 'k': K, 'embedding_model': model,
              'reranker': 'gpt-6-luna Codex CLI', 'dataset_note': '개발용, 질문만; 기준일 제한 없음'}
    out.write_text('\n'.join(json.dumps(x, ensure_ascii=False) for x in [{'config': config}, *results]) + '\n', encoding='utf-8')
    for name in ('vector_top30', 'vector_top10', 'rerank_top10'):
        scores = [x for r in results if r[name] is not None for x in r[name]]
        print(f"{name}: {sum(scores)}/{len(scores)}")
    print('valid', sum(r['valid'] for r in results), '/', len(results))
    print('rerank seconds median', statistics.median(r['rerank_seconds'] for r in results))
    print(out)


if __name__ == '__main__':
    main()
