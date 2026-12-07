"""실제 질문 서비스의 2턴 조건 이어받기를 개발 대화로 확인한다."""
import json
import sys
import time

from ..ingest.config import ROOT
from ..ingest.stages.load import driver
from .ask import AskService
from .schemas import AskRequest, Turn


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    path = ROOT / 'evaluation/datasets/carry_check_written.jsonl'
    rows = [json.loads(x) for x in path.read_text(encoding='utf-8').splitlines() if x.strip()]
    rows = [r for r in rows if r['id'] in {'cc-01', 'cc-11', 'cc-15', 'cc-16'}]
    out = ROOT / 'evaluation/results/chatbot_audit_dialogue.jsonl'
    drv = driver()
    try:
        service = AskService(drv)
        with out.open('w', encoding='utf-8') as f:
            for row in rows:
                history = []
                for n, turn in enumerate(row['turns'], 1):
                    start = time.perf_counter()
                    request = AskRequest(question=turn['question'], as_of=row['as_of'],
                                         context=row['context'], history=history)
                    response = service.ask(request)
                    result = {'id': row['id'], 'turn': n, 'as_of': row['as_of'], 'question': turn['question'],
                              'expected_basis': turn['date_basis'], 'expected_filters': turn['filters'],
                              'response': response.model_dump(), 'wall_seconds': round(time.perf_counter() - start, 1)}
                    f.write(json.dumps(result, ensure_ascii=False) + '\n')
                    f.flush()
                    print(row['id'], n, response.action, result['wall_seconds'], flush=True)
                    history.append(Turn(question=turn['question'], answer=response.text,
                                        conditions=response.conditions, as_of=row['as_of']))
    finally:
        drv.close()


if __name__ == '__main__':
    main()
