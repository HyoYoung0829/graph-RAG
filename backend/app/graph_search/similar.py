"""가지 2: 비슷한 사고. Adamic-Adar 점수로 속성 노드를 많이, 그리고 드물게 공유하는 사고를 찾는다.

사고마다 이웃 속성을 모은다: 장소, 노선, 사고 종류, 화물 여부, 차량 계열, 원인 유형.
두 사고의 점수 = 공유하는 속성마다 1/log(그 속성을 가진 사고 수)의 합 (Adamic & Adar, 2003).
"탈선"처럼 사고 100건이 가진 속성은 작게, "8500호대 기관차"처럼 몇 건만 가진 속성은 크게 친다.

출발점은 두 가지다.
- 그래프에 있는 사고: 그 사고의 속성을 쓴다.
- 속성 묶음: 기준일에 그래프에 아직 없는 사고(사고 당일 질문)는 질문에서 찾은 장소·종류·화물 여부로 찾는다.
  이때 출발점도 이웃의 한 사고로 세어 속성의 사고 수에 1을 더한다(공유 사고가 하나뿐이어도 log 1 = 0이 되지 않게).

기준일(as_of)이 있으면 그날까지 공개된 보고서만으로 속성을 만든다. 그날 뒤에 공개된 사고는 후보에 넣지 않는다.
PPR(개인화 PageRank)은 비교하지 않았다. "비슷한 사고"를 묻는 개발용 질문이 거의 없어 고를 근거가 약하기 때문이다.
"""
from __future__ import annotations

import math
from collections import Counter

FEATURE_QUERY = """
MATCH (i:Incident) WHERE $as_of IS NULL OR i.first_published <= $as_of
OPTIONAL MATCH (i)-[:AT]->(p:Place)
WITH i, collect(DISTINCT 'place:' + p.name) AS f1
OPTIONAL MATCH (i)-[:ON_LINE]->(l:Line)
WITH i, f1, collect(DISTINCT 'line:' + l.line_id) AS f2
OPTIONAL MATCH (i)<-[:ABOUT]-(r:Report)-[:INVOLVED]->(:Vehicle)-[:OF_CLASS]->(k:VehicleClass)
WHERE $as_of IS NULL OR r.published_date <= $as_of
WITH i, f1, f2, collect(DISTINCT 'class:' + k.name) AS f3
OPTIONAL MATCH (i)<-[:ABOUT]-(r:Report)-[:FOUND_CAUSE]->(:Cause)-[:OF_TYPE]->(t:CauseType)
WHERE $as_of IS NULL OR r.published_date <= $as_of
WITH i, f1, f2, f3, collect(DISTINCT 'cause_type:' + t.name) AS f4
WITH i, f1 + f2 + f3 + f4 AS features
RETURN i.incident_id AS incident, i.title AS title, i.accident_date AS date, i.accident_type AS type,
       i.freight AS freight, features
"""


def type_features(accident_type: str | None, freight: bool) -> list[str]:
    out = [f"type:{t}" for t in (accident_type or "").split("·") if t]
    return out + (["freight"] if freight else [])


def load_features(drv, as_of: str | None = None) -> dict[str, dict]:
    with drv.session() as s:
        rows = s.run(FEATURE_QUERY, as_of=as_of).data()
    return {r["incident"]: {**r, "features": set(r["features"]) | set(type_features(r["type"], r["freight"]))}
            for r in rows}


def adamic_adar(query: set[str], incidents: dict[str, dict], exclude: set[str] = frozenset(),
                query_in_graph: bool = False, k: int = 10) -> list[dict]:
    """query 속성과 가장 비슷한 사고 k개. 공유한 속성과 속성마다의 가중치를 함께 돌려준다."""
    deg = Counter(f for x in incidents.values() for f in x["features"])
    extra = 0 if query_in_graph else 1
    out = []
    for iid, x in incidents.items():
        if iid in exclude:
            continue
        shared = query & x["features"]
        weights = {f: 1 / math.log(deg[f] + extra) for f in shared if deg[f] + extra > 1}
        if weights:
            out.append({"incident": iid, "title": x["title"], "date": x["date"], "score": round(sum(weights.values()), 4),
                        "shared": dict(sorted(weights.items(), key=lambda kv: -kv[1]))})
    out.sort(key=lambda r: (-r["score"], r["date"] or ""))
    return out[:k]


def similar_to_incident(drv, incident_id: str, as_of: str | None = None, k: int = 10) -> list[dict]:
    inc = load_features(drv, as_of)
    if incident_id not in inc:
        return []
    return adamic_adar(inc[incident_id]["features"], inc, {incident_id}, query_in_graph=True, k=k)


def similar_to_features(drv, places: list[str], accident_types: list[str], freight: bool,
                        lines: list[str] = (), classes: list[str] = (), as_of: str | None = None,
                        k: int = 10) -> list[dict]:
    query = ({f"place:{p}" for p in places} | {f"type:{t}" for t in accident_types}
             | {f"line:{l}" for l in lines} | {f"class:{c}" for c in classes} | ({"freight"} if freight else set()))
    return adamic_adar(query, load_features(drv, as_of), k=k)
