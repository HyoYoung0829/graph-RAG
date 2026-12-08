"""같은 보고서를 다시 넣어도 그래프가 같은지 실제 DB에서 확인한다. 모든 쓰기는 한 트랜잭션 안에서 하고 되돌린다(롤백).

확인하는 것(V2 완료 조건 1, 2026-12-08): 보고서 하나의 원인·권고를 같은 추출 결과로 두 번 다시 쓴 뒤
  - 사고 수, 그 보고서의 원인·권고 수, 권고→기관·근거 청크·원인 연결 수가 처음과 같다.
  - 사내 문서→권고 연결(ADDRESSES_REC, 이행 기록)과 그 how·quotes가 그대로 남는다.
  - 중간에 실패한 경우: 첫 번째 쓰기 뒤 예외를 내 그 트랜잭션을 버려도 처음 상태 그대로다.

실행 (저장소 루트):
    cd backend && uv run --env-file ../.env python -m app.graph.reload_check [보고서 ID ...]
"""
from __future__ import annotations

import json
import sys

from ..ingest.stages.load import driver
from .load import EXTRACTED, _write_report, report_rows

SNAPSHOT = """
MATCH (rep:Report {report_id: $b})
CALL (rep) { MATCH (i:Incident) RETURN count(i) AS incidents }
CALL (rep) { OPTIONAL MATCH (rep)-[:FOUND_CAUSE]->(c) RETURN count(c) AS causes }
CALL (rep) { OPTIONAL MATCH (rep)-[:ISSUED]->(x) RETURN count(x) AS recs, collect(x.rec_id) AS rec_ids }
CALL (rep) { OPTIONAL MATCH (rep)-[:ISSUED]->()-[e:TO]->(o) RETURN count(e) AS to_orgs }
CALL (rep) { OPTIONAL MATCH (rep)-[:ISSUED]->()-[e:EVIDENCE]->() RETURN count(e) AS rec_evidence }
CALL (rep) { OPTIONAL MATCH (rep)-[:ISSUED]->()-[e:ADDRESSES]->() RETURN count(e) AS rec_cause }
CALL (rep) { OPTIONAL MATCH (rep)-[:ISSUED]->(x)<-[e:ADDRESSES_REC]-(d)
             RETURN collect(d.doc_id + '>' + x.rec_id + ':' + coalesce(e.how, '') + ':' + toString(size(coalesce(e.quotes, [])))) AS doc_links }
RETURN incidents, causes, recs, rec_ids, to_orgs, rec_evidence, rec_cause, doc_links
"""


class _Fail(Exception):
    pass


def snapshot(tx, b: str) -> dict:
    r = tx.run(SNAPSHOT, b=b).single().data()
    r["rec_ids"], r["doc_links"] = sorted(r["rec_ids"]), sorted(r["doc_links"])
    return r


def check(drv, b: str, x: dict) -> list[str]:
    causes, recs, links = report_rows(b, x)
    with drv.session() as s:
        tx = s.begin_transaction()
        try:
            before = snapshot(tx, b)
            _write_report(tx, b, causes, recs, links)
            once = snapshot(tx, b)
            _write_report(tx, b, causes, recs, links)
            twice = snapshot(tx, b)
        finally:
            tx.rollback()
        try:
            with s.begin_transaction() as tx2:   # 중간 실패: 쓰고 나서 예외 → 커밋되지 않는다
                _write_report(tx2, b, causes, recs, links)
                raise _Fail
        except _Fail:
            pass
        after_fail = s.execute_read(snapshot, b)
    out = []
    for name, got in (("한 번", once), ("두 번", twice), ("실패 후", after_fail)):
        diff = {k: (before[k], got[k]) for k in before if before[k] != got[k]}
        out.append(f"{b} {name}: {'같음' if not diff else '다름 ' + json.dumps(diff, ensure_ascii=False)[:600]}")
    out.append(f"{b} 권고 {before['recs']} · 사내 문서 연결 {len(before['doc_links'])}")
    return out


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    extracted = {json.loads(l)["board_id"]: json.loads(l) for l in EXTRACTED.read_text(encoding="utf-8").splitlines() if l}
    ids = sys.argv[1:] or ["269582", "261009", "267918"]
    drv = driver()
    try:
        for b in ids:
            for line in check(drv, b, extracted[b]):
                print(line)
    finally:
        drv.close()


if __name__ == "__main__":
    main()
