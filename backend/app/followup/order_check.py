"""새 자료 넣기 점검 (2026-12-08). 합성 후속 문서를 공개(작성) 순서로 넣는다고 볼 때 그래프가 지켜야 할 것을 코드로 잰다.
LLM을 부르지 않는다. 그래프는 읽기만 한다(재입력 점검은 --reload를 줄 때만 followup.load를 두 번 돌린다).

1. 공개 순서: 문서가 이은 권고의 보고서 공개일과 앞 문서의 작성일이 그 문서의 작성일보다 늦지 않은가.
   링크·앞 문서·범위 고르기(link·parent·scope)의 후보가 모두 그 문서 날짜까지로 걸러지므로, 문서를 날짜순으로 하나씩
   넣어도 연결은 같다. 이 성질을 결과에서 확인한다.
2. 미래 정보: 권고마다 사내 문서 날짜들의 전날·당일을 기준일로 시점 추적(rec_status)을 돌려, 타임라인에 기준일 뒤 문서가
   없고 상태가 "그날까지의 문서만으로 계산한 상태"와 같은가.
3. 실제만 vs 실제+합성: 실제 보고서만 보면 모든 권고가 '기록 없음'이다(사내 문서가 없음). 합성 문서를 넣으면 상태가 어떻게
   나뉘는가(권고 117개 정답 대상 + 나머지).
4. 이행 근거 없는 권고: 사내 문서가 없는 권고는 '기록 없음'이고 근거 조각이 없는가.
5. (--reload) 같은 문서를 다시 넣으면 노드·관계 수가 그대로인가(followup.load를 두 번 돌려 비교).

실행: cd backend && uv run --env-file ../.env python -m app.followup.order_check [--reload]
"""
from __future__ import annotations

import argparse
import datetime as dt
import subprocess
import sys
from collections import Counter

from ..graph_search.temporal import SOURCES, rec_status, status
from ..ingest.stages.load import driver

COUNTS = {
    "InternalDoc": "MATCH (n:InternalDoc) RETURN count(n) AS n",
    "내부 청크": "MATCH (:InternalDoc)-[:HAS_CHUNK]->(c) RETURN count(c) AS n",
    "ADDRESSES_REC": "MATCH ()-[e:ADDRESSES_REC]->() RETURN count(e) AS n",
    "FOLLOWS": "MATCH ()-[e:FOLLOWS]->() RETURN count(e) AS n",
    "Unit": "MATCH (n:Unit) RETURN count(n) AS n",
    "Person": "MATCH (n:Person) RETURN count(n) AS n",
    "ASSIGNED": "MATCH ()-[e:ASSIGNED]->() RETURN count(e) AS n",
    "COVERS": "MATCH ()-[e:COVERS]->() RETURN count(e) AS n",
}


def order_violations(s) -> list[dict]:
    rec = s.run("""MATCH (d:InternalDoc)-[:ADDRESSES_REC]->(x)<-[:ISSUED]-(rep:Report)
                   WHERE rep.published_date > d.date
                   RETURN 'rec' AS kind, d.doc_no AS doc, d.date AS date, x.rec_id AS target, rep.published_date AS target_date""").data()
    fol = s.run("""MATCH (d:InternalDoc)-[:FOLLOWS]->(p:InternalDoc) WHERE p.date > d.date
                   RETURN 'follows' AS kind, d.doc_no AS doc, d.date AS date, p.doc_no AS target, p.date AS target_date""").data()
    return rec + fol


def _day_before(d: str) -> str:
    return (dt.date.fromisoformat(d) - dt.timedelta(days=1)).isoformat()


def future_check(drv) -> tuple[int, list[str]]:
    with drv.session() as s:
        rows = s.run("""MATCH (d:InternalDoc)-[:ADDRESSES_REC]->(x:Recommendation)
                        RETURN x.rec_id AS rec, collect(DISTINCT d.date) AS dates""").data()
    n, bad = 0, []
    for r in rows:
        for day in sorted({d for x in r["dates"] for d in (x, _day_before(x))}):
            res = rec_status(drv, recs=[r["rec"]], as_of=day)
            for c in res.candidates:
                n += 1
                tl = c.data["timeline"]
                late = [t for t in tl if t["date"] > day]
                expect = status([t for t in tl if not t["uncertain"] and t["date"] <= day])
                if late or c.data["status"] != expect:
                    bad.append(f"{r['rec']} @ {day}: 기준일 뒤 문서 {[t['doc_no'] for t in late]}, 상태 {c.data['status']} / {expect}")
    return n, bad


def split_check(drv) -> tuple[Counter, Counter, list[str]]:
    with drv.session() as s:
        recs = [r["r"] for r in s.run("MATCH (x:Recommendation) RETURN x.rec_id AS r")]
    real = rec_status(drv, recs=recs, sources=())          # 실제만: 사내 문서를 보지 않는다
    syn = rec_status(drv, recs=recs, sources=SOURCES)
    a = Counter(c.data["status"] for c in real.candidates)
    b = Counter(c.data["status"] for c in syn.candidates)
    # 사내 문서가 없는 권고는 기록 없음이고 근거 조각이 없어야 한다
    bad = [c.key for c in syn.candidates if not c.data["timeline"] and (c.data["status"] != "기록 없음" or c.evidence)]
    return a, b, bad


def snapshot(drv) -> dict:
    with drv.session() as s:
        return {k: s.run(q).single()["n"] for k, q in COUNTS.items()}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reload", action="store_true", help="followup.load를 두 번 돌려 재입력 중복을 본다(그래프를 다시 쓴다)")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    drv = driver()
    try:
        with drv.session() as s:
            v = order_violations(s)
        print(f"1. 공개 순서 위반: {len(v)}건")
        for x in v[:10]:
            print(f"   {x}")
        n, bad = future_check(drv)
        print(f"2. 미래 정보: 기준일 {n}개(권고×문서 날짜·전날) 중 위반 {len(bad)}")
        for b in bad[:10]:
            print(f"   {b}")
        a, b, empty_bad = split_check(drv)
        print(f"3. 실제만: {dict(a)}")
        print(f"   실제+합성: {dict(b)}")
        print(f"4. 사내 문서 없는 권고 중 '기록 없음'이 아니거나 근거가 붙은 것: {len(empty_bad)} {empty_bad[:5]}")
        if args.reload:
            before = snapshot(drv)
            outs = []
            for _ in range(2):
                subprocess.run([sys.executable, "-m", "app.followup.load"], check=True, capture_output=True)
                outs.append(snapshot(drv))
            same = before == outs[0] == outs[1]
            print(f"5. 재입력 두 번: {'같음' if same else '다름'} {before if same else (before, outs)}")
    finally:
        drv.close()


if __name__ == "__main__":
    main()
