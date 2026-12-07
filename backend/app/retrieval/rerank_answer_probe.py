"""개발용 리랭킹 결과에서 같은 답변 모델로 두 검색 순서를 비교한다."""
import argparse
import csv
import json
import sys
from concurrent.futures import ThreadPoolExecutor

from ..answer import prompt as P
from ..answer.evaluate import _call
from ..answer.generate import generator
from ..graph.meta import published_dates
from ..ingest.config import ROOT
from ..ingest.stages.load import driver
from .evaluate import _corpus


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser()
    parser.add_argument('--report-numbers', action='store_true')
    args = parser.parse_args()
    path = ROOT / 'evaluation/results/rerank_luna_variant.jsonl'
    rows = [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()][1:]
    rows = [r for r in rows if r['id'] in {'dev-02-notation', 'dev-05-notation', 'dev-07-notation'}]
    drv = driver()
    try:
        chunks, owner, titles, _ = _corpus(drv)
    finally:
        drv.close()
    by_id = {c.chunk_id: c for c in chunks}
    published = published_dates()
    with (ROOT / 'docs/research/report_metadata.csv').open(encoding='utf-8-sig', newline='') as f:
        report_numbers = {r['board_id']: r['report_no'] for r in csv.DictReader(f)}
    gen = generator('codex')

    def job(item):
        row, method = item
        ids = row['candidate_ids'][:10] if method == 'vector' else [row['candidate_ids'][i-1] for i in row['rerank_order']]
        ev = []
        for cid in ids:
            c, board = by_id[cid], owner[cid]
            title = titles[board]
            if args.report_numbers and report_numbers.get(board):
                title = f"{title} (공식 보고서 번호 {report_numbers[board]})"
            ev.append(P.Evidence(cid, board, title, published.get(board, ''),
                                 f'p.{c.page_start}~{c.page_end}', c.section_path, c.text))
        system, user = P.build('2026-12-07', '', [], row['question'], ev)
        rec = _call(gen, system, user)
        out = P.parse(rec['raw'], ev)
        return {'id': row['id'], 'method': method, 'question': row['question'], 'candidate_ids': ids,
                'action': out['action'], 'text': out['text'], 'claims': out.get('claims', []),
                'seconds': rec['seconds']}

    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(job, [(r, m) for r in rows for m in ('vector', 'rerank')]))
    out = ROOT / ('evaluation/results/rerank_answer_report_numbers.jsonl' if args.report_numbers
                  else 'evaluation/results/rerank_answer_probe.jsonl')
    out.write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in results), encoding='utf-8')
    for r in results:
        print(r['id'], r['method'], r['action'], r['text'], '\n')


if __name__ == '__main__':
    main()
