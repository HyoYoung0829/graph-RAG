"""그래프 검색 가지 눈으로 확인. 측정(점수 내기)이 아니라 만든 것이 맞게 붙는지 보는 검사다.

1. 출발 노드 연결: 개발용·최종 질문마다 질문 글(사용자 상황 + 앞 질문 + 질문)에서 찾은 값과 후보 사고.
2. 가지 1 회귀: 출발 사고를 주면 메타패스가 Text2Cypher 정답 Cypher와 같은 ID 집합을 내는지.
3. 가지 2·4 예: 용산 사고 당일의 비슷한 사고, s1-5·s3-2 집합의 집계.

실행 (저장소 루트):
    cd backend && uv run --env-file ../.env python -m app.graph_search.check > ../evaluation/results/graph_search_check_<날짜>.txt
"""
from __future__ import annotations

import json
import sys

from ..ingest.stages.load import driver
from ..text2cypher.gold import DATASETS, GOLD, questions
from . import link as lk
from .aggregate import aggregate
from .metapath import expand
from .result import from_hits, from_paths, merge
from .similar import similar_to_features
from .temporal import rec_status, responsible

# (질문 ID, 출발 사고, 메타패스, 끝에서 거꾸로 몇 번째 노드가 정답 종류인지, 거르기: 기관 이름 또는 원인 종류)
REGRESSION = [
    ("dev-01-original", ["I268424"], "recs", -1, "성신양회"),
    ("dev-02-original", ["I258420", "I261010"], "causes", -1, None),
    ("time-01", ["I245743"], "causes", -1, "주원인"), ("time-02", ["I245743"], "causes", -1, "주원인"),
    ("time-03", ["I245181"], "causes", -1, "주원인"), ("time-04", ["I245181"], "causes", -1, "주원인"),
    ("time-05", ["I241417"], "causes", -1, "주원인"), ("time-06", ["I241417"], "causes", -1, "주원인"),
]


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    drv = driver()
    try:
        cat = lk.catalog(drv)
        from ..ingest.stages.embed import Embedder
        emb = Embedder()
        qs = questions()
        for l in (DATASETS / "rail_survey_dev.jsonl").read_text(encoding="utf-8").splitlines():
            if l.strip():
                d = json.loads(l)
                qs.setdefault(d["id"], {"question": d["question"], "as_of": None, "context": "", "previous": []})
        print("## 1. 출발 노드 연결 (질문 글 = 사용자 상황 + 앞 질문 + 질문)")
        for qid, q in qs.items():
            text = " ".join([q.get("context") or "", *q.get("previous", []), q["question"]])
            linked = lk.link(text, cat)
            cands = lk.break_ties(drv, lk.candidate_incidents(drv, linked, q.get("as_of"), 10), text, emb, q.get("as_of"))[:3]
            found = {k: v for k, v in vars(linked).items() if v}
            miss = " · 대상 사고 없음(기준일에 보고서 없음)" if lk.target_missing(linked, cands) else ""
            print(f"{qid:18} 기준일 {q.get('as_of') or '-':10} {found}{miss}")
            for c in cands:
                print(f"{'':20}{c['incident']} {c['score']}점 {c['date']} {c['title'][:40]}")

        print("\n## 2. 가지 1 메타패스 회귀 (출발 사고를 주고 Text2Cypher 정답 ID 집합과 대조)")
        gold = {json.loads(l)["id"]: json.loads(l) for l in GOLD.read_text(encoding="utf-8").splitlines() if l.strip()}
        for qid, starts, mp, pos, org in REGRESSION:
            paths = expand(drv, starts, mp, gold[qid].get("as_of"))
            if org == "주원인":
                with drv.session() as s:
                    main = {r["k"] for r in s.run("MATCH (c:Cause {kind: '주원인'}) RETURN c.cause_id AS k")}
                paths = [p for p in paths if p["path"][-1]["key"] in main]
            elif org:   # 끝 노드가 그 기관이거나, 권고에서 끝난 길이면 받은 기관에 그 기관이 있다
                paths = [p for p in paths if p["path"][-1]["key"] == org or org in p["path"][-1].get("orgs", [])]
            got = sorted({p["path"][pos]["key"] for p in paths})
            want = gold[qid]["expected_ids"]
            print(f"{'O' if got == want else 'X'} {qid:16} {mp:7} 기대 {len(want)} 결과 {len(got)}"
                  + ("" if got == want else f" 빠짐 {sorted(set(want) - set(got))} 더 나옴 {sorted(set(got) - set(want))}"))
        same = sorted({p["path"][-1]["key"] for p in expand(drv, ["용산역"], "same_place", "2025-11-06")})
        print(f"{'O' if same == gold['s1-4']['expected_ids'] else 'X'} s1-4             same_place 용산역 기준일 2025-11-06 → {same}")

        print("\n## 3. 가지 2 비슷한 사고: 용산역 화물열차 탈선 당일(2025-11-06), 질문 속성으로 찾기")
        for r in similar_to_features(drv, ["용산역"], ["탈선"], True, as_of="2025-11-06", k=5):
            print(f"  {r['incident']} {r['score']:.3f} {r['title'][:36]} | " + ", ".join(f"{f} {w:.2f}" for f, w in r["shared"].items()))

        print("\n## 4. 가지 4 집계 (집합은 Text2Cypher 정답 Cypher의 결과를 빌려 씀)")
        for qid, kw in [("s1-5", {"reports": gold["s1-5"]["expected_ids"], "as_of": "2025-11-06"}),
                        ("s3-2", {"reports": ["269328", "269581", "269582"], "cause_kind": "주원인"})]:
            a = aggregate(drv, **kw)
            print(f"{qid}: 사고 {len(a['incidents'])} · 보고서 {len(a['reports'])}")
            for dim, v in a["by"].items():
                print(f"  {dim:14} " + ", ".join(f"{g['value']} {g['count']}" for g in v["groups"])
                      + (f" | 값 없음 {len(v['no_value'])}" if v["no_value"] else ""))

        print("\n## 5. 가지 3 시점 추적 (합성 v0·v1)")
        r = rec_status(drv, reports=["269328", "269581", "269582"], as_of="2026-12-04")
        print(f"s3-4 권고 이행 상태, 기준일 2026-12-04: {r.notes}")
        for c in r.candidates:
            tl = ", ".join(f"{t['date']} {t['kind']}{'(' + t['verdict'] + ')' if t['verdict'] else ''}" for t in c.data["timeline"])
            print(f"  {c.key:10} {c.data['number']:6} {c.data['status']:10} | {tl}")
        for day in ("2024-06-01", "2025-11-06", "2026-12-04"):
            r = responsible(drv, ["용산역"], as_of=day)
            print(f"s1-6 용산역 관할 담당, 기준일 {day}: {r.notes}")
            for c in r.candidates:
                print(f"  {c.data['hq']} {c.data['unit']:10} {c.data['title']} {c.data['name']} (배치 기록 {c.data['since']})")
        print("\n## 6. 공통 형식으로 합치기 (가지 1 원인 + 벡터 검색, 같은 원문은 한 번만)")
        from ..retrieval.vector import VectorSearch
        mp = from_paths(expand(drv, ["I269581"], "causes"))
        vec = from_hits(VectorSearch(drv).search("용산역 화물열차 탈선 원인", k=5), "vector")
        m = merge([mp, vec])
        shared = [ch for ch, src in m["chunks"].items() if len({s["branch"] for s in src}) > 1]
        print(f"후보 {len(m['candidates'])} · 원문 조각 {len(m['chunks'])} · 두 가지가 함께 든 조각 {len(shared)}")
    finally:
        drv.close()


if __name__ == "__main__":
    main()
