"""가지 4(거시 요약)의 집계. 이미 정한 사고 집합 또는 보고서 집합을 속성별로 묶어 센다.

집합은 이 모듈이 정하지 않는다. 질문의 조건(기간, 화물 탈선 등)으로 집합을 정하는 일은 Text2Cypher가 맡는다.
여기서는 그 집합을 받아 다음 기준으로 묶는다.
- 사고 종류, 노선, 운영기관, 차량 계열: 사고마다 값을 세어 서로 다른 사고 수를 낸다.
- 원인 유형: 원인에 붙은 유형마다 묶고, 그 유형의 원인을 가진 서로 다른 사고 수를 낸다.
  2026-12-08부터 중심 유형(rank 1)만이 아니라 붙은 유형을 모두 센다(유형별 평가: "차량·선로" 원인은 두 유형에 다 든다고
  읽는 것이 사람이 보고서를 읽는 방식이고, 중심 유형만 세면 선로·관리 체계가 적게 나왔다).
  한 사고에 원인이 여럿이면 여러 유형에 들어가므로 유형별 사고 수의 합은 전체 사고 수보다 클 수 있다.
  묶음마다 대표 사례(사고 날짜·제목·원인 짧은 이름)를 몇 개 붙여, 사고 ID 목록만 보고 답하지 않게 한다.

묶음마다 원인 ID와 근거 원문 조각(청크 ID, 쪽)을 붙인다. 다음 단계(나눠 요약)가 묶음마다 원문을 읽고 요약한다.
기준일(as_of)이 있으면 그날까지 공개된 보고서의 원인·차량만 쓴다.
"""
from __future__ import annotations

from collections import defaultdict

ROWS_QUERY = """
MATCH (r:Report)-[:ABOUT]->(i:Incident)
WHERE (($incidents IS NOT NULL AND i.incident_id IN $incidents) OR ($reports IS NOT NULL AND r.report_id IN $reports))
  AND ($as_of IS NULL OR r.published_date <= $as_of)
OPTIONAL MATCH (i)-[:ON_LINE]->(l:Line)
OPTIONAL MATCH (r)-[:INVOLVED]->(:Vehicle)-[:OF_CLASS]->(k:VehicleClass)
OPTIONAL MATCH (r)-[:FOUND_CAUSE]->(c:Cause)-[:OF_TYPE]->(t:CauseType)
WHERE $cause_kind IS NULL OR c.kind = $cause_kind
OPTIONAL MATCH (c)-[:EVIDENCE]->(ch:Chunk)
WITH i, r, l, k, c, t, min(ch.page_start) AS page, head(collect(ch.chunk_id)) AS chunk
RETURN i.incident_id AS incident, r.report_id AS report, i.accident_type AS accident_type, i.operator AS operator,
       l.line_id AS line, k.name AS vehicle_class, c.cause_id AS cause, c.kind AS cause_kind, t.name AS cause_type,
       coalesce(c.short_name, left(c.text, 60)) AS cause_name, i.accident_date AS date, i.title AS title, chunk, page
"""

DIMENSIONS = ("accident_type", "line", "operator", "vehicle_class", "cause_type")
EXAMPLES = 3   # 원인 유형 묶음마다 붙이는 대표 사례 수


def group(rows: list[dict], dims: tuple[str, ...] = DIMENSIONS) -> dict:
    """행(사고·보고서·원인 조합)을 기준별로 묶는다. 순수 함수라 그래프 없이 시험한다."""
    incidents = sorted({r["incident"] for r in rows})
    out: dict = {"incidents": incidents, "reports": sorted({r["report"] for r in rows}), "by": {}}
    for dim in dims:
        groups: dict[str, dict] = defaultdict(lambda: {"incidents": set(), "causes": {}})
        for r in rows:
            value = r.get(dim)
            if value is None:
                continue
            g = groups[value]
            g["incidents"].add(r["incident"])
            if dim == "cause_type" and r.get("cause"):
                g["causes"][r["cause"]] = {"kind": r.get("cause_kind"), "chunk": r.get("chunk"), "page": r.get("page"),
                                           "name": r.get("cause_name"), "incident": r["incident"],
                                           "date": r.get("date"), "title": r.get("title")}
        missing = sorted(set(incidents) - {i for g in groups.values() for i in g["incidents"]})
        out["by"][dim] = {
            "groups": [{"value": v, "count": len(g["incidents"]), "incidents": sorted(g["incidents"]),
                        **({"causes": [{"cause": c, **x} for c, x in sorted(g["causes"].items())],
                            "examples": examples(g["causes"])}
                           if dim == "cause_type" else {})}
                       for v, g in sorted(groups.items(), key=lambda kv: (-len(kv[1]["incidents"]), kv[0]))],
            "no_value": missing,
        }
    return out


def examples(causes: dict[str, dict], n: int = EXAMPLES) -> list[dict]:
    """묶음의 대표 사례: 최근 사고부터 사고마다 원인 하나씩."""
    seen, out = set(), []
    for c in sorted(causes.values(), key=lambda x: x.get("date") or "", reverse=True):
        if c["incident"] in seen:
            continue
        seen.add(c["incident"])
        out.append({k: c.get(k) for k in ("incident", "date", "title", "name", "kind")})
        if len(out) == n:
            break
    return out


def aggregate(drv, incidents: list[str] | None = None, reports: list[str] | None = None, as_of: str | None = None,
              cause_kind: str | None = None, dims: tuple[str, ...] = DIMENSIONS) -> dict:
    """incidents(사고 ID) 또는 reports(보고서 ID)로 정한 집합을 묶어 센다. cause_kind='주원인'이면 주원인만."""
    if incidents is None and reports is None:
        raise ValueError("incidents나 reports 중 하나는 있어야 한다")
    with drv.session() as s:
        rows = s.run(ROWS_QUERY, incidents=incidents, reports=reports, as_of=as_of, cause_kind=cause_kind).data()
    return group(rows, dims)
