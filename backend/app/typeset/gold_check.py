"""③④ 정답 대조(2026-12-08, LLM 없음). 작성자가 표를 읽고 쓴 정답(answer_items의 사고번호·건수)을
질문마다 따로 쓴 Cypher 결과와 맞춘다. Cypher는 Claude가 질문 글만 보고 썼다(작성자 정답을 옮기지 않음).

실행 (저장소 루트):
    cd backend && uv run --env-file ../.env python -m app.typeset.gold_check
출력: evaluation/typeset/gold_check.json
"""
from __future__ import annotations

import json
import re
import sys

from ..ingest.cache import write_text_atomic
from ..ingest.config import ROOT
from ..ingest.stages.load import driver
from .write import RAW

FINAL = "MATCH (i:Incident)<-[:ABOUT]-(r:Report {report_kind: '최종'}) "
FREIGHT_DERAIL = "toLower(toString(i.freight)) = 'true' AND i.accident_type CONTAINS '탈선' "
MAIN_BEARING = ("EXISTS { MATCH (r)-[:FOUND_CAUSE]->(c:Cause {kind: '주원인'}) "
                "WHERE (c.text + c.short_name) CONTAINS '베어링' AND (c.text + c.short_name) CONTAINS '절손' } ")
REC = "(r)-[:ISSUED]->(rec:Recommendation)-[:TO]->(:Organization {name: $org})"
WORK = "EXISTS { MATCH (r)-[:INVOLVED]->(v:Vehicle {role: '사고 열차', train_type: '작업·장비'}) } "
MAIN_TYPE = "EXISTS { MATCH (r)-[:FOUND_CAUSE]->(:Cause {kind: '주원인'})-[:OF_TYPE]->(:CauseType {name: '%s'}) } "
KR, KN = "한국철도공사", "국가철도공단"

# 질문 순서(raw/aggregate.json items) → (Cypher, 매개변수, 무엇을 세나). 결과 행의 key가 센 대상이다.
CHECKS: dict[int, tuple[str, dict, str]] = {
    0: (FINAL + "WHERE i.accident_date STARTS WITH '2023' AND " + FREIGHT_DERAIL + "AND " + MAIN_BEARING +
        "RETURN i.incident_id AS key", {}, "사고"),
    1: (FINAL + "WHERE r.published_date STARTS WITH '2023' AND i.accident_type CONTAINS '탈선' "
        "RETURN i.operator + ':' + i.incident_id AS key", {}, "기관:사고"),
    2: (FINAL + "MATCH " + REC + " WHERE i.accident_date STARTS WITH '2024' AND toLower(toString(rec.urgent)) = 'true' "
        "RETURN rec.rec_id AS key", {"org": KR}, "권고"),
    3: (FINAL + "MATCH " + REC + " WHERE (i.accident_date STARTS WITH '2007-03' AND i.title CONTAINS '왕십리') "
        "OR (i.accident_date STARTS WITH '2009-02' AND i.title CONTAINS '서울역') RETURN rec.rec_id AS key", {"org": KN}, "권고"),
    4: (FINAL + "WHERE i.operator = '부산교통공사' AND i.accident_date >= '2011-01-01' AND i.accident_date <= '2012-12-31' "
        "AND (i.accident_type CONTAINS '화재' OR i.accident_type CONTAINS '충돌') RETURN i.accident_type + ':' + i.incident_id AS key",
        {}, "종류:사고"),
    5: (FINAL + "WHERE i.accident_date >= '2006-01-01' AND i.accident_date <= '2008-12-31' AND " + FREIGHT_DERAIL +
        "AND i.line IN ['중앙선', '영동선'] RETURN i.line + ':' + i.incident_id AS key", {}, "노선:사고"),
    6: (FINAL + "MATCH (r)-[:ISSUED]->(rec:Recommendation) WHERE i.accident_date STARTS WITH '2019' "
        "AND i.accident_type CONTAINS '탈선' AND " + WORK +
        "AND any(w IN ['연결봉', '결박', '수직핀'] WHERE rec.text CONTAINS w) RETURN rec.rec_id AS key", {}, "권고"),
    7: (FINAL + "WHERE i.title CONTAINS '소정리' RETURN i.accident_type + ':' + i.incident_id AS key", {}, "종류:사고"),
    8: (FINAL + "WHERE i.accident_date STARTS WITH '2025' AND r.published_date >= '2026-01-01' AND r.published_date <= '2026-06-30' "
        "RETURN left(r.published_date, 7) + ':' + i.incident_id AS key", {}, "공개월:사고"),
    9: (FINAL + "MATCH " + REC + " WHERE i.accident_date IN ['2024-09-01', '2024-11-18'] AND i.accident_type CONTAINS '화재' "
        "AND EXISTS { MATCH (rec)-[:ADDRESSES]->(:Cause) } RETURN i.accident_date + ':' + rec.rec_id AS key", {"org": KR}, "날짜:권고"),
    10: (FINAL + "WHERE i.accident_date STARTS WITH '2019' AND " + FREIGHT_DERAIL + "AND " + MAIN_BEARING +
         "AND NOT EXISTS { MATCH (r)-[:ISSUED]->(x:Recommendation) WHERE x.text CONTAINS '후부' } RETURN i.incident_id AS key", {}, "사고"),
    11: (FINAL + "WHERE i.accident_date STARTS WITH '2023' AND i.accident_type CONTAINS '탈선' AND " + WORK +
         "AND NOT " + MAIN_TYPE % "운전 취급" + "RETURN i.incident_id AS key", {}, "사고"),
    12: (FINAL + "WHERE i.accident_date STARTS WITH '2024' AND i.operator = $org AND i.accident_type CONTAINS '충돌' "
         "AND NOT EXISTS { MATCH (r)-[:ISSUED]->(x:Recommendation) WHERE toLower(toString(x.urgent)) = 'true' } RETURN i.incident_id AS key",
         {"org": KR}, "사고"),
    13: (FINAL + "WHERE i.accident_date STARTS WITH '2025' AND i.operator = $org AND " + FREIGHT_DERAIL +
         "AND NOT EXISTS { MATCH " + REC + " } RETURN i.incident_id AS key", {"org": KR}, "사고"),
    14: (FINAL + "WHERE i.accident_date STARTS WITH '2020' AND i.operator = '서울교통공사' AND i.accident_type CONTAINS '탈선' AND "
         + MAIN_TYPE % "차량" + "AND " + MAIN_TYPE % "선로" + "AND NOT " + MAIN_TYPE % "운전 취급" + "RETURN i.incident_id AS key", {}, "사고"),
    15: (FINAL + "WHERE i.accident_date STARTS WITH '2024' AND i.accident_type CONTAINS '탈선' AND " + MAIN_BEARING +
         "AND EXISTS { MATCH " + REC + " WHERE rec.text CONTAINS '온도검지' } RETURN i.incident_id AS key", {"org": KN}, "사고"),
    16: (FINAL + "WHERE i.accident_date >= '2010-01-01' AND i.accident_date <= '2012-12-31' AND i.line = '경부선' "
         "AND i.accident_type CONTAINS '탈선' AND EXISTS { MATCH (r)-[:INVOLVED]->(:Vehicle {role: '사고 열차', train_type: '전동'}) } "
         "AND " + MAIN_TYPE % "선로" + "AND EXISTS { MATCH (r)-[:ISSUED]->(x:Recommendation)-[:TO]->(:Organization {name: '한국철도공사'}), "
         "(x)-[:TO]->(:Organization {name: '국가철도공단'}) } RETURN i.incident_id AS key", {}, "사고"),
    17: (FINAL + "WHERE i.accident_date STARTS WITH '2014' AND " + FREIGHT_DERAIL +
         "AND EXISTS { MATCH " + REC + " WHERE toLower(toString(rec.urgent)) = 'true' } RETURN i.incident_id AS key", {"org": KR}, "사고"),
    18: (FINAL + "MATCH " + REC + " WHERE i.accident_date = '2025-11-25' AND i.title CONTAINS '오이도' "
         "AND NOT EXISTS { MATCH (rec)-[:ADDRESSES]->(:Cause) } RETURN rec.rec_id AS key", {"org": KR}, "권고"),
    19: (FINAL + "WHERE i.accident_date STARTS WITH '2016' AND i.accident_type CONTAINS '탈선' AND " + WORK +
         "AND EXISTS { MATCH " + REC + " WHERE rec.text CONTAINS '관통제동' } RETURN i.incident_id AS key", {"org": KR}, "사고"),
}


def writer_ids(x: dict) -> set[str]:
    return {m for s in x["answer_items"] for m in re.findall(r"I\d{5,}", s)}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    items = json.loads((RAW / "aggregate.json").read_text(encoding="utf-8"))["items"]
    out = []
    with driver().session() as s:
        for n, x in enumerate(items):
            cy, params, what = CHECKS[n]
            keys = sorted({row["key"] for row in s.run(cy, **params).data()})
            ids = {k.split(":")[-1] for k in keys if re.fullmatch(r"I\d+", k.split(":")[-1])}
            w = writer_ids(x)
            same_ids = (ids == w) if what.endswith("사고") and w else None
            out.append({"n": n, "type": x["type"], "question": x["question"], "writer_count": x.get("count"),
                        "writer_ids": sorted(w), "db": keys, "db_n": len(keys), "what": what, "ids_match": same_ids})
            flag = "같음" if same_ids else ("확인 필요" if same_ids is False else "건수 직접 비교")
            print(f"{n:2d} {x['type'][:4]} 작성자 {x.get('count')} / DB {len(keys)} ({what}) {flag}: {keys}")
    write_text_atomic(ROOT / "evaluation/typeset/gold_check.json", json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
