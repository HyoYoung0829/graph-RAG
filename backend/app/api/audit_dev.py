"""실제 질문 서비스로 개발용 위험 질문을 실행하고 원 응답을 기록한다."""
from __future__ import annotations

import argparse
import json
import sys
import time

from ..ingest.config import ROOT
from ..ingest.stages.load import driver
from .ask import AskService
from .schemas import AskRequest


def main() -> None:
    sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser()
    parser.add_argument('--ids', nargs='*')
    parser.add_argument('--output', help='결과 파일(저장소 루트 기준). 없으면 evaluation/results/chatbot_audit_dev[_subset].jsonl')
    args = parser.parse_args()
    path = ROOT / 'evaluation/datasets/verify_dev_written.jsonl'
    rows = [json.loads(x) for x in path.read_text(encoding='utf-8').splitlines() if x.strip()]
    if args.ids:
        rows = [r for r in rows if r['id'] in args.ids]
    suffix = '_subset' if args.ids is not None else ''
    out = ROOT / (args.output or f'evaluation/results/chatbot_audit_dev{suffix}.jsonl')
    drv = driver()
    try:
        service = AskService(drv)
        with out.open('w', encoding='utf-8') as f:
            for row in rows:
                started = time.perf_counter()
                try:
                    request = AskRequest(question=row['question'], as_of=row['as_of'], context=row.get('context', ''))
                    response = service.ask(request).model_dump()
                    result = {'id': row['id'], 'risk': row['risk'], 'question': row['question'],
                              'as_of': row['as_of'], 'context': row.get('context', ''),
                              'response': response, 'wall_seconds': round(time.perf_counter() - started, 1)}
                except Exception as exc:
                    result = {'id': row['id'], 'risk': row['risk'], 'error_type': type(exc).__name__,
                              'error': str(exc)[:500], 'wall_seconds': round(time.perf_counter() - started, 1)}
                f.write(json.dumps(result, ensure_ascii=False) + '\n')
                f.flush()
                print(row['id'], 'error' if 'error' in result else result['response']['action'],
                      result['wall_seconds'], flush=True)
    finally:
        drv.close()


if __name__ == '__main__':
    main()
