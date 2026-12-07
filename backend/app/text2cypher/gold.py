"""Text2Cypher 정답 세트. 사람이 짠 정답 Cypher를 실행해 기대하는 ID 집합을 고정한다.

대상: 그래프로 답할 수 있는 질문만. 그래프에 없는 정보(담당자, 정비 날짜, 민원, 이행 기록)를 묻는 질문은 넣지 않는다.
- dev: 프롬프트를 고칠 때 쓴다(기존 개발용 질문 dev-01·02·03과 표기·바꿔 말하기 변형, 시점 질문 time-01~07).
- final: 최종 평가 질문 중 그래프 대상 6개. Text2Cypher 결과를 보기 전에 고정하고 바꾸지 않는다.

모델에 주는 입력은 질문, 기준일, 사용자 쪽 상황(rail_scenario_final_context.json), 같은 대화의 앞 질문 문장이다.
scenario 칸(채점자 메모)은 정답 단서가 있어 넣지 않는다.

채점 단위는 ID 집합이다. kind가 reports면 보고서 ID, incidents면 사고 ID, causes면 원인 ID, recs면 권고 ID.
match가 exact면 집합이 같아야 맞고, recall이면 기대 ID를 모두 포함하면 맞다(해석이 넓은 질문, 더 찾은 것은 따로 센다).

실행 (저장소 루트):
    cd backend && uv run --env-file ../.env python -m app.text2cypher.gold   → evaluation/datasets/t2c_gold.jsonl
"""
from __future__ import annotations

import json
import sys

from ..ingest.config import ROOT
from ..ingest.stages.load import driver

DATASETS = ROOT / "evaluation/datasets"
GOLD = DATASETS / "t2c_gold.jsonl"

# 같은 질문의 변형은 정답 Cypher를 같이 쓴다.
SEONGSIN = """MATCH (rep:Report)-[:ABOUT]->(i:Incident)-[:AT]->(:Place {name: '도담역'})
MATCH (rep)-[:ISSUED]->(x:Recommendation)-[:TO]->(:Organization {name: '성신양회'})
WHERE rep.report_no = 'ARAIB/R 2026-5'
RETURN rep.report_id, x.rec_id, x.number, x.text"""
BUKYEONGCHEON = """MATCH (rep:Report)-[:ABOUT]->(i:Incident)-[:AT]->(:Place {name: '북영천역'})
MATCH (rep)-[:FOUND_CAUSE]->(c:Cause)
WHERE i.freight AND i.accident_type CONTAINS '탈선'
RETURN rep.report_id, i.title, c.cause_id, c.kind, c.text"""
GURO_URGENT = """MATCH (rep:Report)-[:ABOUT]->(:Incident)-[:AT]->(:Place {name: '구로역'})
MATCH (rep)-[:ISSUED]->(x:Recommendation {urgent: true})
WHERE rep.report_kind = '최종'
RETURN rep.report_id, x.rec_id, x.text"""


def final_cause(place: str, as_of: str, main_only: bool = True) -> str:
    """기준일까지 공개된 보고서가 밝힌 주원인. 중간보고서만 있으면 빈 결과(아직 확정 안 됨).

    2026-12-06 고침: 처음에는 기여요인까지 넣었으나, 시점 질문의 기존 정답 문장(rail_temporal_dev)은 모두 주원인만
    말한다. "최종 주원인"(time-06)은 주원인과 같은 집합(exact), "최종 사고원인"(time-02·04)은 주원인을 포함하면
    맞음(recall, 기여요인까지 내도 틀리지 않음)으로 바꿨다. 개발용 정답만 고쳤고 최종 정답은 그대로다.
    """
    kind = " {kind: '주원인'}" if main_only else ""
    return f"""MATCH (rep:Report)-[:ABOUT]->(i:Incident)-[:AT]->(:Place {{name: '{place}'}})
WHERE rep.published_date <= '{as_of}' AND i.accident_date >= '2019-01-01'
MATCH (rep)-[:FOUND_CAUSE]->(c:Cause{kind})
RETURN rep.report_id, rep.report_kind, c.cause_id, c.kind, c.text"""


ITEMS = [
    # --- dev: 개발용 질문과 변형 (rail_survey_dev, rail_variant_dev) ---
    *[{"id": i, "set": "dev", "kind": "recs", "match": "exact", "cypher": SEONGSIN}
      for i in ("dev-01-original", "dev-01-notation", "dev-01-paraphrase")],
    *[{"id": i, "set": "dev", "kind": "causes", "match": "exact", "cypher": BUKYEONGCHEON}
      for i in ("dev-02-original", "dev-02-notation", "dev-02-paraphrase")],
    *[{"id": i, "set": "dev", "kind": "recs", "match": "exact", "cypher": GURO_URGENT,
       "note": "그래프는 긴급권고까지만 안다. 시행 조치는 각주 원문에만 있어 텍스트 검색이 필요하다."}
      for i in ("dev-03-original", "dev-03-notation", "dev-03-paraphrase")],
    # --- dev: 시점 질문 (rail_temporal_dev). 기준일까지 공개된 보고서만 쓴다 ---
    {"id": "time-01", "set": "dev", "kind": "causes", "match": "exact", "cypher": final_cause("상계역", "2021-07-15"),
     "note": "중간보고서만 공개된 때라 원인이 없어야 한다(빈 집합)."},
    {"id": "time-02", "set": "dev", "kind": "causes", "match": "recall", "cypher": final_cause("상계역", "2021-08-04")},
    {"id": "time-03", "set": "dev", "kind": "causes", "match": "exact", "cypher": final_cause("발산역", "2021-06-15"),
     "note": "중간보고서만 공개된 때라 원인이 없어야 한다(빈 집합)."},
    {"id": "time-04", "set": "dev", "kind": "causes", "match": "recall", "cypher": final_cause("발산역", "2021-08-04")},
    {"id": "time-05", "set": "dev", "kind": "causes", "match": "exact", "cypher": final_cause("수락산역", "2020-04-01"),
     "note": "중간보고서만 공개된 때라 원인이 없어야 한다(빈 집합)."},
    {"id": "time-06", "set": "dev", "kind": "causes", "match": "exact", "cypher": final_cause("수락산역", "2020-11-26")},
    {"id": "time-07", "set": "dev", "kind": "reports", "match": "exact",
     "cypher": """MATCH (rep:Report)-[:ABOUT]->(i:Incident)-[:AT]->(:Place {name: '상계역'})
WHERE rep.published_date <= '2021-08-04' AND i.accident_date >= '2019-01-01'
RETURN i.incident_id, collect(rep.report_id) AS reports""",
     "note": "보고서 2건이 사고 1건을 다룬다."},
    # --- final: 최종 평가 질문 중 그래프 대상 ---
    {"id": "s1-4", "set": "final", "kind": "incidents", "match": "recall",
     "cypher": """MATCH (rep:Report)-[:ABOUT]->(i:Incident)-[:AT]->(:Place {name: '용산역'})
WHERE rep.published_date <= '2025-11-06'
RETURN DISTINCT i.incident_id, i.accident_date, i.title""",
     "note": "같은 장소의 이전 사고. '문제'를 넓게 읽어 다른 장소의 화물열차 탈선을 더 찾는 것은 틀림이 아니므로 recall로 잰다."},
    {"id": "s1-5", "set": "final", "kind": "reports", "match": "exact",
     "cypher": """MATCH (rep:Report)-[:ABOUT]->(i:Incident)
WHERE i.freight AND i.accident_type CONTAINS '탈선'
  AND i.accident_date >= '2020-11-06' AND i.accident_date <= '2025-11-06'
  AND rep.published_date <= '2025-11-06'
RETURN i.incident_id, collect(rep.report_id) AS reports""",
     "note": "정답 해석: 화물열차 탈선, 최근 5년 발생, 기준일까지 공개. 해석이 갈리는 질문이라 다른 해석은 틀림으로 센다."},
    {"id": "s2-4", "set": "final", "kind": "reports", "match": "exact",
     "cypher": """MATCH (rep:Report)-[:ABOUT]->(i:Incident)
WHERE i.freight AND i.accident_type CONTAINS '탈선'
  AND i.accident_date >= '2021-12-04' AND rep.published_date <= '2026-12-04'
RETURN i.incident_id, collect(rep.report_id) AS reports""",
     "note": "정답 해석: 화물열차는 전 노선을 다니므로 최근 5년 화물열차 탈선 전체."},
    {"id": "s3-1", "set": "final", "kind": "reports", "match": "exact",
     "cypher": """MATCH (rep:Report)-[:ABOUT]->(i:Incident)
WHERE rep.published_date >= '2026-07-01' AND rep.published_date <= '2026-09-30'
RETURN rep.report_id, i.accident_type, i.title"""},
    {"id": "s3-2", "set": "final", "kind": "causes", "match": "exact",
     "cypher": """MATCH (rep:Report)-[:FOUND_CAUSE]->(c:Cause {kind: '주원인'})
WHERE rep.published_date >= '2026-07-01' AND rep.published_date <= '2026-09-30'
RETURN rep.report_id, c.cause_id, c.text"""},
    {"id": "s3-4", "set": "final", "kind": "recs", "match": "exact",
     "cypher": """MATCH (rep:Report)-[:ISSUED]->(x:Recommendation)
WHERE rep.published_date >= '2026-07-01' AND rep.published_date <= '2026-09-30'
OPTIONAL MATCH (x)-[:TO]->(o:Organization)
RETURN rep.report_id, x.rec_id, x.number, collect(o.name) AS orgs""",
     "note": "그래프에는 이행 기록이 없다. 269328 각주의 긴급권고 1건도 그래프에 없다(5단계 빈틈)."},
]

# 날짜 경계·기관별 사고 집합·중복 제거·한 질문 속 두 집계 (2026-12-07). 시스템 코드와 결과를 보지 않은 별도 작성자가
# 정답 Cypher와 함께 고정했다. parts가 있으면 질문이 묻는 수마다 정답 Cypher가 따로 있다(첫째 = 최상위 cypher).
EDGE = DATASETS / "t2c_edge_dev.jsonl"
# 위 질문으로 고친 뒤(slots-v6), 고친 것을 보지 않은 다른 작성자가 쓴 확인용 질문. expect가 refuse면 조회하지 않아야 맞다
# (그래프에 없는 이름이 섞인 질문).
HOLDOUT = DATASETS / "t2c_holdout_dev.jsonl"
# 확인용 질문으로 프롬프트를 한 번 더 고친 뒤(없는 이름은 그대로 적기, 별개 두 집합) 다시 다른 작성자가 쓴 확인용 질문.
HOLDOUT2 = DATASETS / "t2c_holdout2_dev.jsonl"
WRITTEN = (EDGE, HOLDOUT, HOLDOUT2)


def edge_items() -> list[dict]:
    keep = ("id", "set", "kind", "match", "cypher", "note", "group", "parts", "expect")
    return [{k: d[k] for k in keep if k in d} for f in WRITTEN if f.exists()
            for d in map(json.loads, f.read_text(encoding="utf-8").splitlines()) if d]


ID_COLUMN = {"reports": "report_id", "incidents": "incident_id", "causes": "cause_id", "recs": "rec_id"}


def questions() -> dict[str, dict]:
    """질문 문장, 기준일, 상황, 앞 질문을 모은다."""
    out = {}
    for name in ("rail_survey_dev", "rail_variant_dev"):
        for l in (DATASETS / f"{name}.jsonl").read_text(encoding="utf-8").splitlines():
            if l.strip():
                d = json.loads(l)
                key = d["id"] if name == "rail_variant_dev" else None
                if key:
                    out[key] = {"question": d["question"], "as_of": None, "context": "", "previous": []}
    for l in (DATASETS / "rail_temporal_dev.jsonl").read_text(encoding="utf-8").splitlines():
        if l.strip():
            d = json.loads(l)
            out[d["id"]] = {"question": d["question"], "as_of": d["as_of"], "context": "", "previous": []}
    for f in (x for x in WRITTEN if x.exists()):
        for l in f.read_text(encoding="utf-8").splitlines():
            if l.strip():
                d = json.loads(l)
                out[d["id"]] = {"question": d["question"], "as_of": d.get("as_of"), "context": d.get("context") or "",
                                "previous": d.get("previous") or []}
    ctx = json.loads((DATASETS / "rail_scenario_final_context.json").read_text(encoding="utf-8"))
    final = {json.loads(l)["id"]: json.loads(l) for l in
             (DATASETS / "rail_scenario_final.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()}
    for qid, d in final.items():
        prev, f = [], d.get("follows")
        while f:
            prev.insert(0, final[f]["question"])
            f = final[f].get("follows")
        out[qid] = {"question": d["question"], "as_of": d["as_of"], "context": ctx["contexts"][ctx["questions"][qid]],
                    "previous": prev}
    return out


def ids_in(value, kind: str) -> set[str]:
    """결과 값 어디에 있든 그 종류의 ID를 모은다(열 이름에 기대지 않는다)."""
    import re
    pat = {"reports": r"^\d{6}$", "incidents": r"^I\d{6}$", "causes": r"^\d{6}:C\d+$", "recs": r"^\d{6}:R\d+$"}[kind]
    out: set[str] = set()
    if isinstance(value, dict):
        for v in value.values():
            out |= ids_in(v, kind)
    elif isinstance(value, (list, tuple)):
        for v in value:
            out |= ids_in(v, kind)
    elif isinstance(value, (str, int)) and re.match(pat, str(value)):
        out.add(str(value))
    return out


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    qs = questions()
    drv = driver()
    rows = []
    try:
        with drv.session() as s:
            for it in ITEMS + edge_items():
                res = s.run(it["cypher"]).data() if it.get("cypher") else []
                exp = sorted(ids_in(res, it["kind"]))
                if it.get("parts"):
                    it = {**it, "parts": [{**pt, "expected_ids": sorted(ids_in(s.run(pt["cypher"]).data(), pt["kind"]))}
                                          for pt in it["parts"]]}
                rows.append({**it, **qs[it["id"]], "expected_ids": exp})
                print(f"{it['id']:18} {it['kind']:9} {len(exp):3}  {exp[:6]}{' …' if len(exp) > 6 else ''}")
    finally:
        drv.close()
    GOLD.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    print(f"저장: {GOLD}")


if __name__ == "__main__":
    main()
